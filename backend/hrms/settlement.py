"""Full & Final Settlement — computed from payroll, attendance, leave, advances,
reimbursements and assets, then verified by HR and Finance, approved by
management and paid against a bank reference.

Amounts already processed through payroll or reimbursements are excluded from
the calculation and marked settled on payment, so nothing is paid or recovered
twice.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from .core import (D, FINANCE_ROLES, HR_READ_ROLES, HR_WRITE_ROLES, assert_record_scope,
                   assert_staff_access, audit,
                   company_filter, history_entry, is_super, money, new_id, next_code, now_iso,
                   pdf_response, require_roles, stamp_create, today_str, xlsx_response)
from .letters import generate_letter
from .settings import company_policy

STATUSES = ("calculated", "hr_verified", "finance_verified", "approved", "payment_processing",
            "paid", "closed", "rejected")
STATUS_LABELS = {
    "calculated": "Calculated", "hr_verified": "HR verified", "finance_verified": "Finance verified",
    "approved": "Management approved", "payment_processing": "Payment processing",
    "paid": "Paid", "closed": "Closed", "rejected": "Rejected",
}
MANAGEMENT_ROLES = {"admin", "super_admin", "company_admin"}
EARNING_KEYS = ["pending_salary", "final_month_salary", "leave_encashment", "reimbursements",
                "incentives", "bonus", "gratuity", "arrears", "other_earnings"]
DEDUCTION_KEYS = ["salary_advance", "loan_recovery", "notice_recovery", "asset_recovery",
                  "pf", "esi", "tds", "other_deductions"]


class SettlementIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    resignation_id: Optional[str] = None
    staff_id: Optional[str] = None
    fy: Optional[str] = None
    work_order_id: Optional[str] = None
    remarks: str = ""


class AdjustIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    overrides: Dict[str, float] = Field(default_factory=dict)
    notes: Dict[str, str] = Field(default_factory=dict)
    remarks: str = Field(min_length=3)


class RemarksIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    remarks: str = Field(min_length=3)


class PaymentIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    amount: float = Field(gt=0)
    payment_date: str
    payment_mode: str = "bank_transfer"
    bank_txn_ref: str = Field(min_length=2)
    bank_account_id: Optional[str] = None
    proof: List[dict] = Field(default_factory=list)
    remarks: str = ""


def _line(key: str, label: str, amount: float, source: str = "", note: str = "") -> dict:
    return {"key": key, "label": label, "amount": money(amount), "source": source, "note": note}


def mount(router: APIRouter, d: D) -> None:

    async def _settlement_or_404(sid: str) -> dict:
        row = await d.db.settlements.find_one({"id": sid}, {"_id": 0})
        if not row:
            raise HTTPException(404, "Settlement not found")
        return row

    async def _compute(staff: dict, resignation: Optional[dict], policy: dict) -> dict:
        """Every rupee with the record it came from."""
        sid = staff["id"]
        monthly = money(staff.get("monthly_salary"))
        divisor = float(policy.get("monthly_days_divisor") or 30)
        per_day = money(staff.get("per_day_rate")) or round(monthly / divisor, 2)
        lwd = (resignation or {}).get("approved_lwd") or staff.get("exit_date") or today_str()

        # --- Earnings -------------------------------------------------------
        payroll_rows = await d.db.payroll.find(
            {"staff_id": sid, "status": {"$in": ["draft", "finalised"]}},
            {"_id": 0, "id": 1, "net": 1, "month": 1, "year": 1}).to_list(60)
        pending_salary = sum(money(p.get("net")) for p in payroll_rows)

        final_month = lwd[:7]
        has_final_payroll = any(f"{p.get('year')}-{str(p.get('month')).zfill(2)}" == final_month
                                for p in payroll_rows)
        final_month_salary, final_days = 0.0, 0
        if not has_final_payroll:
            att = await d.db.attendance.find(
                {"staff_id": sid, "date": {"$gte": f"{final_month}-01", "$lte": lwd}},
                {"_id": 0, "status": 1}).to_list(40)
            final_days = sum(1 for a in att if a.get("status") == "present") + \
                0.5 * sum(1 for a in att if a.get("status") == "half")
            final_month_salary = round(final_days * per_day, 2)

        balances = await d.db.leave_balances.find(
            {"staff_id": sid, "year": date.today().year}, {"_id": 0, "balance": 1, "leave_type_code": 1}).to_list(30)
        leave_days = sum(money(b.get("balance")) for b in balances if money(b.get("balance")) > 0)
        if policy.get("leave_encashment_max_days"):
            leave_days = min(leave_days, float(policy["leave_encashment_max_days"]))
        leave_encashment = round(leave_days * per_day, 2) if policy.get("leave_encashment_enabled") else 0.0

        reimb_rows = await d.db.reimbursements.find(
            {"staff_id": sid, "status": "accountant_approved"},
            {"_id": 0, "id": 1, "amount": 1, "category": 1}).to_list(100)
        reimbursements = sum(money(r.get("amount")) for r in reimb_rows)

        years = 0.0
        if staff.get("joining_date"):
            try:
                years = round((date.fromisoformat(lwd) - date.fromisoformat(staff["joining_date"][:10])).days / 365.25, 2)
            except ValueError:
                years = 0.0
        gratuity = 0.0
        if policy.get("gratuity_enabled") and years >= float(policy.get("gratuity_min_years") or 5):
            gratuity = round(monthly * float(policy.get("gratuity_days") or 15)
                             / float(policy.get("gratuity_divisor") or 26) * years, 2)
            gratuity = min(gratuity, float(policy.get("gratuity_cap") or 2000000))

        earnings = [
            _line("pending_salary", "Pending Salary", pending_salary,
                  f"{len(payroll_rows)} unpaid payroll row(s)"),
            _line("final_month_salary", "Salary for Eligible Working Days", final_month_salary,
                  f"{final_days} day(s) in {final_month} × ₹{per_day}/day" if not has_final_payroll
                  else "already in payroll"),
            _line("leave_encashment", "Leave Encashment", leave_encashment, f"{leave_days} day(s) balance"),
            _line("reimbursements", "Approved Reimbursements", reimbursements,
                  f"{len(reimb_rows)} approved claim(s)"),
            _line("incentives", "Pending Incentives", 0, "entered by HR"),
            _line("bonus", "Applicable Bonus", 0, "entered by HR"),
            _line("gratuity", "Gratuity", gratuity, f"{years} year(s) of service"),
            _line("arrears", "Arrears", 0, "entered by HR"),
            _line("other_earnings", "Other Approved Payables", 0, "entered by HR"),
        ]

        # --- Deductions -----------------------------------------------------
        adv_rows = await d.db.advance_requests.find(
            {"employee_staff_id": sid, "status": {"$in": ["released", "adjusting", "approved"]}},
            {"_id": 0, "id": 1, "amount": 1, "balance_amount": 1, "adjusted_amount": 1}).to_list(100)
        advance_due = sum(money(a.get("balance_amount") if a.get("balance_amount") is not None
                                else money(a.get("amount")) - money(a.get("adjusted_amount")))
                          for a in adv_rows)

        shortfall = int((resignation or {}).get("notice_shortfall_days") or 0)
        basis = policy.get("notice_recovery_basis", "gross")
        notice_base = monthly if basis == "gross" else round(monthly * float(policy.get("basic_pct_of_gross") or 50) / 100, 2)
        notice_recovery = round(shortfall * (notice_base / divisor), 2) if shortfall else 0.0

        asset_recovery = sum(money(i.get("recovery_amount")) for i in ((resignation or {}).get("clearance") or []))
        assets_held = await d.db.assets.count_documents({"assigned_to_staff_id": sid, "status": "active"})

        gross = sum(e["amount"] for e in earnings)
        basic_wage = round((pending_salary + final_month_salary) * float(policy.get("basic_pct_of_gross") or 50) / 100, 2)
        pf = round(min(basic_wage, float(policy.get("pf_wage_ceiling") or 15000))
                   * float(policy.get("pf_employee_pct") or 12) / 100, 2) if policy.get("pf_enabled") else 0.0
        esi = round((pending_salary + final_month_salary) * float(policy.get("esi_employee_pct") or 0.75) / 100, 2) \
            if policy.get("esi_enabled") and (pending_salary + final_month_salary) <= float(policy.get("esi_wage_limit") or 21000) else 0.0
        tds = round(gross * float(policy.get("tds_pct") or 0) / 100, 2)

        deductions = [
            _line("salary_advance", "Pending Salary Advance", advance_due, f"{len(adv_rows)} open advance(s)"),
            _line("loan_recovery", "Employee Loan Recovery", 0, "entered by HR"),
            _line("notice_recovery", "Notice Period Recovery", notice_recovery,
                  f"{shortfall} day(s) short × {basis} per-day"),
            _line("asset_recovery", "Approved Asset Recovery", asset_recovery,
                  f"{assets_held} asset(s) still assigned"),
            _line("pf", "Provident Fund (employee)", pf, f"{policy.get('pf_employee_pct')}% of basic"),
            _line("esi", "ESI (employee)", esi, f"{policy.get('esi_employee_pct')}% of wages"),
            _line("tds", "TDS", tds, f"{policy.get('tds_pct')}% of gross"),
            _line("other_deductions", "Other Deductions", 0, "entered by HR"),
        ]
        total_ded = sum(x["amount"] for x in deductions)
        return {
            "earnings": earnings, "deductions": deductions,
            "gross": money(gross), "total_deductions": money(total_ded), "net": money(gross - total_ded),
            "basis": {"monthly_salary": monthly, "per_day_rate": per_day, "service_years": years,
                      "last_working_day": lwd, "notice_shortfall_days": shortfall,
                      "leave_days": leave_days, "assets_assigned": assets_held},
            "sources": {"payroll_ids": [p["id"] for p in payroll_rows],
                        "reimbursement_ids": [r["id"] for r in reimb_rows],
                        "advance_ids": [a["id"] for a in adv_rows]},
            "computed_at": now_iso(),
        }

    def _effective(row: dict) -> dict:
        """Computed figures with the HR/Finance overrides applied."""
        comp = row.get("computed") or {}
        overrides = row.get("overrides") or {}
        notes = row.get("override_notes") or {}
        earnings = [{**e, "amount": money(overrides.get(e["key"], e["amount"])),
                     "overridden": e["key"] in overrides, "note": notes.get(e["key"], e.get("note", ""))}
                    for e in comp.get("earnings", [])]
        deductions = [{**x, "amount": money(overrides.get(x["key"], x["amount"])),
                       "overridden": x["key"] in overrides, "note": notes.get(x["key"], x.get("note", ""))}
                      for x in comp.get("deductions", [])]
        gross = money(sum(e["amount"] for e in earnings))
        total_ded = money(sum(x["amount"] for x in deductions))
        return {"earnings": earnings, "deductions": deductions, "gross": gross,
                "total_deductions": total_ded, "net": money(gross - total_ded)}

    def _decorate(row: dict) -> dict:
        eff = _effective(row)
        paid = money(row.get("paid_amount"))
        row["effective"] = eff
        row["net_payable"] = eff["net"]
        row["outstanding"] = money(eff["net"] - paid)
        row["status_label"] = STATUS_LABELS.get(row.get("status"), row.get("status"))
        return row

    async def _notify_roles(company_id: Optional[str], roles: List[str], message: str,
                            ref: Optional[str] = None) -> None:
        q: dict = {"role": {"$in": roles}}
        if company_id:
            q["$or"] = [{"company_id": company_id}, {"company_id": {"$exists": False}}]
        users = await d.db.users.find(q, {"_id": 0, "id": 1}).to_list(200)
        if users:
            await d.notify([u["id"] for u in users], message, "info", ref, "/hrms/settlement")

    async def _notify_staff(staff_id: str, message: str, ref: Optional[str] = None) -> None:
        staff = await d.db.staff.find_one({"id": staff_id}, {"_id": 0, "user_id": 1})
        if staff and staff.get("user_id"):
            await d.notify([staff["user_id"]], message, "info", ref, "/hrms/settlement")

    # ---------------- Register ----------------
    @router.get("/settlements")
    async def list_settlements(company_id: Optional[str] = None, status: Optional[str] = None,
                               mine: Optional[str] = None, q: Optional[str] = None,
                               limit: int = Query(300, le=1000), user=Depends(d.user)):
        flt: dict = {}
        if mine == "true":
            me = await d.db.staff.find_one({"user_id": user.get("id")}, {"_id": 0, "id": 1})
            flt["staff_id"] = (me or {}).get("id", "__none__")
        else:
            require_roles(user, HR_READ_ROLES | FINANCE_ROLES, "the settlement register")
            flt.update(await company_filter(d, user, company_id))
        if status:
            flt["status"] = status
        if q:
            flt["$or"] = [{"staff_name": {"$regex": q, "$options": "i"}},
                          {"employee_code": {"$regex": q, "$options": "i"}},
                          {"code": {"$regex": q, "$options": "i"}}]
        rows = await d.db.settlements.find(flt, {"_id": 0}).sort([("created_at", -1)]).to_list(limit)
        return [_decorate(r) for r in rows]

    @router.get("/settlements/summary")
    async def settlement_summary(company_id: Optional[str] = None, user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES | FINANCE_ROLES, "the settlement dashboard")
        flt = await company_filter(d, user, company_id)
        rows = [_decorate(r) for r in await d.db.settlements.find(flt, {"_id": 0}).to_list(3000)]
        by_status: dict = {}
        for r in rows:
            by_status[r.get("status")] = by_status.get(r.get("status"), 0) + 1
        open_rows = [r for r in rows if r.get("status") not in ("paid", "closed", "rejected")]
        return {
            "total": len(rows), "by_status": by_status, "status_labels": STATUS_LABELS,
            "pending": len(open_rows),
            "pending_approval": by_status.get("finance_verified", 0) + by_status.get("hr_verified", 0),
            "outstanding_amount": money(sum(r["outstanding"] for r in open_rows)),
            "paid_amount": money(sum(money(r.get("paid_amount")) for r in rows)),
            "paid_this_month": money(sum(money(r.get("paid_amount")) for r in rows
                                         if (r.get("last_payment_date") or "").startswith(today_str()[:7]))),
        }

    @router.get("/settlements/export.xlsx")
    async def export_settlements(company_id: Optional[str] = None, status: Optional[str] = None,
                                 q: Optional[str] = None, user=Depends(d.user)):
        rows = await list_settlements(company_id=company_id, status=status, q=q, limit=1000, user=user)
        return xlsx_response("settlements.xlsx",
                             ["Code", "Employee", "Employee Code", "LWD", "Gross", "Deductions",
                              "Net Payable", "Paid", "Outstanding", "Status", "Bank Reference"],
                             [[r.get("code"), r.get("staff_name"), r.get("employee_code"),
                               (r.get("computed") or {}).get("basis", {}).get("last_working_day"),
                               r["effective"]["gross"], r["effective"]["total_deductions"],
                               r["net_payable"], money(r.get("paid_amount")), r["outstanding"],
                               r.get("status_label"), r.get("last_bank_txn_ref")] for r in rows],
                             "Settlements")

    @router.get("/settlements/export.pdf")
    async def export_settlements_pdf(company_id: Optional[str] = None, status: Optional[str] = None,
                                     q: Optional[str] = None, user=Depends(d.user)):
        rows = await list_settlements(company_id=company_id, status=status, q=q, limit=1000, user=user)
        return pdf_response("settlements.pdf", "Full & Final Settlements",
                            ["Code", "Employee", "Gross", "Deductions", "Net", "Paid", "Outstanding", "Status"],
                            [[r.get("code"), r.get("staff_name"), r["effective"]["gross"],
                              r["effective"]["total_deductions"], r["net_payable"],
                              money(r.get("paid_amount")), r["outstanding"], r.get("status_label")]
                             for r in rows], f"{len(rows)} settlement(s)")

    # ---------------- Create / recalculate ----------------
    @router.post("/settlements")
    async def create_settlement(body: SettlementIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES | FINANCE_ROLES, "initiating a settlement")
        resignation = None
        staff_id = body.staff_id
        if body.resignation_id:
            resignation = await d.db.resignations.find_one({"id": body.resignation_id}, {"_id": 0})
            if not resignation:
                raise HTTPException(404, "Separation record not found")
            staff_id = resignation["staff_id"]
        if not staff_id:
            raise HTTPException(400, "Select the employee or the separation record")
        staff = await d.db.staff.find_one({"id": staff_id}, {"_id": 0})
        if not staff:
            raise HTTPException(404, "Employee not found")
        await assert_staff_access(d, user, staff)
        existing = await d.db.settlements.find_one(
            {"staff_id": staff_id, "status": {"$nin": ["rejected"]}}, {"_id": 0, "code": 1})
        if existing:
            raise HTTPException(409, f"Settlement {existing['code']} already exists for this employee")
        cid = staff.get("company_id") or (resignation or {}).get("company_id")
        if not cid and staff.get("center_id"):
            c = await d.db.centers.find_one({"id": staff["center_id"]}, {"_id": 0, "company_id": 1, "mappings": 1})
            cid = (c or {}).get("company_id") or next(
                (m.get("company_id") for m in ((c or {}).get("mappings") or []) if m.get("company_id")), None)
        if not cid:
            raise HTTPException(400, "This employee is not mapped to a company — map the centre first")
        lwd = (resignation or {}).get("approved_lwd") or staff.get("exit_date")
        if not lwd:
            raise HTTPException(400, "Approve the last working day before starting the settlement")
        policy = await company_policy(d, cid)
        computed = await _compute(staff, resignation, policy)
        fy = body.fy or (d.fy_for_date(lwd) if d.fy_for_date else None)
        doc = stamp_create(user, {
            "code": await next_code(d, "FNF", cid), "company_id": cid, "staff_id": staff_id,
            "staff_name": staff.get("name"), "employee_code": staff.get("employee_code"),
            "center_id": staff.get("center_id"), "work_order_id": body.work_order_id,
            "resignation_id": (resignation or {}).get("id"), "fy": fy,
            "separation_type": (resignation or {}).get("separation_type", "resignation"),
            "status": "calculated", "computed": computed, "overrides": {}, "override_notes": {},
            "policy_snapshot": policy, "paid_amount": 0, "payments": [],
            "history": [history_entry(user, "initiated", body.remarks)],
        })
        await d.db.settlements.insert_one(doc)
        if resignation:
            await d.db.resignations.update_one({"id": resignation["id"]}, {"$set": {
                "settlement_id": doc["id"], "status": "settlement_initiated",
                "history": [*resignation.get("history", []),
                            history_entry(user, "settlement_initiated", doc["code"])]}})
        await _notify_roles(cid, ["hr", "accountant"],
                            f"Settlement {doc['code']} initiated for {staff.get('name')}", doc["id"])
        await audit(d, user, "settlement", doc["id"], "initiated", cid, None, doc, body.remarks)
        doc.pop("_id", None)
        return _decorate(doc)

    @router.post("/settlements/{sid}/recalculate")
    async def recalculate(sid: str, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES | FINANCE_ROLES, "recalculating a settlement")
        row = await _settlement_or_404(sid)
        if row.get("status") in ("paid", "closed"):
            raise HTTPException(400, "A paid settlement cannot be recalculated")
        staff = await d.db.staff.find_one({"id": row["staff_id"]}, {"_id": 0})
        await assert_staff_access(d, user, staff or {})
        resignation = await d.db.resignations.find_one({"id": row.get("resignation_id")}, {"_id": 0}) \
            if row.get("resignation_id") else None
        policy = await company_policy(d, row.get("company_id"))
        computed = await _compute(staff, resignation, policy)
        patch = {"computed": computed, "policy_snapshot": policy,
                 "history": [*row.get("history", []), history_entry(user, "recalculated", "")]}
        await d.db.settlements.update_one({"id": sid}, {"$set": patch})
        await audit(d, user, "settlement", sid, "recalculated", row.get("company_id"), row, {**row, **patch})
        return _decorate({**row, **patch})

    @router.put("/settlements/{sid}/adjust")
    async def adjust(sid: str, body: AdjustIn, user=Depends(d.user)):
        """HR / Finance enter the manual components and corrections."""
        require_roles(user, HR_WRITE_ROLES | FINANCE_ROLES, "adjusting a settlement")
        row = await _settlement_or_404(sid)
        await assert_record_scope(d, user, row)
        if row.get("status") in ("approved", "payment_processing", "paid", "closed"):
            raise HTTPException(400, "Approved settlements cannot be adjusted — reject it first")
        unknown = [k for k in body.overrides if k not in EARNING_KEYS + DEDUCTION_KEYS]
        if unknown:
            raise HTTPException(400, f"Unknown component(s): {', '.join(unknown)}")
        if any(v < 0 for v in body.overrides.values()):
            raise HTTPException(400, "Amounts cannot be negative")
        overrides = {**(row.get("overrides") or {}), **{k: money(v) for k, v in body.overrides.items()}}
        notes = {**(row.get("override_notes") or {}), **body.notes}
        patch = {"overrides": overrides, "override_notes": notes, "status": "calculated",
                 "history": [*row.get("history", []), history_entry(user, "adjusted", body.remarks,
                                                                    {"components": list(body.overrides)})]}
        await d.db.settlements.update_one({"id": sid}, {"$set": patch})
        await audit(d, user, "settlement", sid, "adjusted", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return _decorate({**row, **patch})

    # ---------------- Verification workflow ----------------
    @router.post("/settlements/{sid}/hr-verify")
    async def hr_verify(sid: str, body: RemarksIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "HR verification of a settlement")
        row = await _settlement_or_404(sid)
        await assert_record_scope(d, user, row)
        if row.get("status") != "calculated":
            raise HTTPException(400, f"This settlement is at: {STATUS_LABELS.get(row.get('status'))}")
        patch = {"status": "hr_verified", "hr_remarks": body.remarks, "hr_verified_at": now_iso(),
                 "hr_verified_by_name": user.get("name"),
                 "history": [*row.get("history", []), history_entry(user, "hr_verified", body.remarks)]}
        await d.db.settlements.update_one({"id": sid}, {"$set": patch})
        await _notify_roles(row.get("company_id"), ["accountant"],
                            f"Settlement {row.get('code')} is ready for finance verification", sid)
        await audit(d, user, "settlement", sid, "hr_verified", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return _decorate({**row, **patch})

    @router.post("/settlements/{sid}/finance-verify")
    async def finance_verify(sid: str, body: RemarksIn, user=Depends(d.user)):
        require_roles(user, FINANCE_ROLES, "finance verification of a settlement")
        row = await _settlement_or_404(sid)
        await assert_record_scope(d, user, row)
        if row.get("status") != "hr_verified":
            raise HTTPException(400, f"This settlement is at: {STATUS_LABELS.get(row.get('status'))}")
        patch = {"status": "finance_verified", "finance_remarks": body.remarks,
                 "finance_verified_at": now_iso(), "finance_verified_by_name": user.get("name"),
                 "history": [*row.get("history", []), history_entry(user, "finance_verified", body.remarks)]}
        await d.db.settlements.update_one({"id": sid}, {"$set": patch})
        await _notify_roles(row.get("company_id"), ["admin", "company_admin"],
                            f"Settlement {row.get('code')} awaits management approval", sid)
        await audit(d, user, "settlement", sid, "finance_verified", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return _decorate({**row, **patch})

    @router.post("/settlements/{sid}/approve")
    async def approve(sid: str, body: RemarksIn, user=Depends(d.user)):
        require_roles(user, MANAGEMENT_ROLES, "approving a settlement")
        row = await _settlement_or_404(sid)
        await assert_record_scope(d, user, row)
        if row.get("status") != "finance_verified":
            raise HTTPException(400, f"This settlement is at: {STATUS_LABELS.get(row.get('status'))}")
        eff = _effective(row)
        patch = {"status": "approved", "approval_remarks": body.remarks, "approved_at": now_iso(),
                 "approved_by": user.get("id"), "approved_by_name": user.get("name"),
                 "approved_net": eff["net"],
                 "history": [*row.get("history", []), history_entry(user, "approved", body.remarks,
                                                                    {"net": eff["net"]})]}
        await d.db.settlements.update_one({"id": sid}, {"$set": patch})
        await _notify_staff(row["staff_id"],
                            f"Your full & final settlement is approved (₹{eff['net']})", sid)
        await audit(d, user, "settlement", sid, "approved", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return _decorate({**row, **patch})

    @router.post("/settlements/{sid}/reject")
    async def reject(sid: str, body: RemarksIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES | FINANCE_ROLES | MANAGEMENT_ROLES, "rejecting a settlement")
        row = await _settlement_or_404(sid)
        await assert_record_scope(d, user, row)
        if row.get("status") in ("paid", "closed"):
            raise HTTPException(400, "A paid settlement cannot be rejected")
        patch = {"status": "rejected", "rejection_remarks": body.remarks, "rejected_at": now_iso(),
                 "history": [*row.get("history", []), history_entry(user, "rejected", body.remarks)]}
        await d.db.settlements.update_one({"id": sid}, {"$set": patch})
        if row.get("resignation_id"):
            await d.db.resignations.update_one({"id": row["resignation_id"]},
                                               {"$set": {"settlement_id": None, "status": "exit_interview"}})
        await audit(d, user, "settlement", sid, "rejected", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return _decorate({**row, **patch})

    # ---------------- Payment ----------------
    @router.post("/settlements/{sid}/pay")
    async def record_payment(sid: str, body: PaymentIn, user=Depends(d.user)):
        """Record the bank payment, settle the source records and post the expense."""
        require_roles(user, FINANCE_ROLES, "recording a settlement payment")
        row = await _settlement_or_404(sid)
        await assert_record_scope(d, user, row)
        if row.get("status") not in ("approved", "payment_processing"):
            raise HTTPException(400, f"This settlement is at: {STATUS_LABELS.get(row.get('status'))}")
        eff = _effective(row)
        already = money(row.get("paid_amount"))
        if money(body.amount) + already > eff["net"] + 0.01:
            raise HTTPException(400, f"Amount exceeds the approved net payable — outstanding is ₹{money(eff['net'] - already)}")
        if any(p.get("bank_txn_ref") == body.bank_txn_ref for p in (row.get("payments") or [])):
            raise HTTPException(409, "This bank reference is already recorded against this settlement")
        payment = {"id": new_id(), "amount": money(body.amount), "payment_date": body.payment_date,
                   "payment_mode": body.payment_mode, "bank_txn_ref": body.bank_txn_ref,
                   "bank_account_id": body.bank_account_id, "proof": body.proof,
                   "remarks": body.remarks, "recorded_at": now_iso(), "recorded_by": user.get("id"),
                   "recorded_by_name": user.get("name")}
        paid_total = money(already + money(body.amount))
        fully_paid = paid_total >= eff["net"] - 0.01
        patch = {"payments": [*(row.get("payments") or []), payment], "paid_amount": paid_total,
                 "last_payment_date": body.payment_date, "last_bank_txn_ref": body.bank_txn_ref,
                 "status": "paid" if fully_paid else "payment_processing",
                 "history": [*row.get("history", []),
                             history_entry(user, "payment_recorded", body.remarks,
                                           {"amount": money(body.amount), "ref": body.bank_txn_ref})]}
        # Finance ledger — one expense transaction per payment.
        if d.txn_insert_one:
            try:
                txn = {"id": new_id(), "type": "expense", "amount": money(body.amount),
                       "date": body.payment_date,
                       "description": f"Full & Final settlement {row.get('code')} — {row.get('staff_name')}",
                       "company_id": row.get("company_id"), "center_id": row.get("center_id"),
                       "work_order_id": row.get("work_order_id"), "source": "fnf_settlement",
                       "attachments": body.proof, "status": "approved",
                       "created_by": user.get("id"), "created_at": now_iso(),
                       "approved_by": user.get("id"), "approved_at": now_iso()}
                await d.txn_insert_one(txn)
                patch["txn_ids"] = [*(row.get("txn_ids") or []), txn["id"]]
            except Exception:  # ledger posting must not block the payment record
                patch["ledger_warning"] = "Transaction could not be posted automatically"
        if fully_paid:
            await _settle_sources(row, sid, user)
            if row.get("resignation_id"):
                res = await d.db.resignations.find_one({"id": row["resignation_id"]}, {"_id": 0})
                if res:
                    await d.db.resignations.update_one({"id": res["id"]}, {"$set": {
                        "status": "completed", "completed_at": now_iso(),
                        "history": [*res.get("history", []),
                                    history_entry(user, "completed", "settlement paid")]}})
        await d.db.settlements.update_one({"id": sid}, {"$set": patch})
        await _notify_staff(row["staff_id"],
                            f"Settlement payment of ₹{money(body.amount)} recorded (ref {body.bank_txn_ref})", sid)
        await audit(d, user, "settlement", sid, "payment_recorded", row.get("company_id"), row,
                    {**row, **patch}, f"₹{money(body.amount)} · {body.bank_txn_ref}")
        return _decorate({**row, **patch})

    async def _settle_sources(row: dict, sid: str, user: dict) -> None:
        """Mark everything included in the settlement as settled so the same
        amount can never be paid again through payroll or reimbursements."""
        sources = (row.get("computed") or {}).get("sources") or {}
        overrides = row.get("overrides") or {}
        stamp = {"settlement_id": sid, "settled_at": now_iso(), "settled_by": user.get("id")}
        if sources.get("payroll_ids") and "pending_salary" not in overrides:
            await d.db.payroll.update_many({"id": {"$in": sources["payroll_ids"]}},
                                           {"$set": {"status": "paid", "paid_at": now_iso(), **stamp}})
        if sources.get("reimbursement_ids") and "reimbursements" not in overrides:
            await d.db.reimbursements.update_many({"id": {"$in": sources["reimbursement_ids"]}},
                                                  {"$set": {"status": "paid", "paid_at": now_iso(),
                                                            "paid_by": user.get("id"), **stamp}})
        if sources.get("advance_ids"):
            await d.db.advance_requests.update_many({"id": {"$in": sources["advance_ids"]}},
                                                    {"$set": {"status": "settled", "balance_amount": 0, **stamp}})

    @router.post("/settlements/{sid}/close")
    async def close_settlement(sid: str, body: RemarksIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES | FINANCE_ROLES, "closing a settlement")
        row = await _settlement_or_404(sid)
        await assert_record_scope(d, user, row)
        if row.get("status") != "paid":
            raise HTTPException(400, "Only a fully paid settlement can be closed")
        patch = {"status": "closed", "closed_at": now_iso(),
                 "history": [*row.get("history", []), history_entry(user, "closed", body.remarks)]}
        await d.db.settlements.update_one({"id": sid}, {"$set": patch})
        await audit(d, user, "settlement", sid, "closed", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return _decorate({**row, **patch})

    @router.post("/settlements/{sid}/statement")
    async def issue_statement(sid: str, user=Depends(d.user)):
        """Full & Final Settlement statement from the company template."""
        require_roles(user, HR_WRITE_ROLES | FINANCE_ROLES, "issuing a settlement statement")
        row = await _settlement_or_404(sid)
        staff = await d.db.staff.find_one({"id": row["staff_id"]}, {"_id": 0})
        if not staff:
            raise HTTPException(404, "Employee record not found")
        await assert_staff_access(d, user, staff)
        eff = _effective(row)
        basis = (row.get("computed") or {}).get("basis", {})
        letter = await generate_letter(d, user, "fnf_statement", staff, sid, {
            "settlement_code": row.get("code"), "last_working_day": basis.get("last_working_day"),
            "service_years": basis.get("service_years"),
            "gross_settlement": eff["gross"], "total_deductions": eff["total_deductions"],
            "net_settlement": eff["net"], "paid_amount": money(row.get("paid_amount")),
            "outstanding": money(eff["net"] - money(row.get("paid_amount"))),
            "earnings_lines": [{"label": e["label"], "amount": e["amount"]} for e in eff["earnings"]],
            "deduction_lines": [{"label": x["label"], "amount": x["amount"]} for x in eff["deductions"]],
            "bank_txn_ref": row.get("last_bank_txn_ref", ""), "payment_date": row.get("last_payment_date", ""),
        })
        if letter.get("generated"):
            await d.db.settlements.update_one({"id": sid}, {"$set": {"statement_letter_id": letter["letter_id"]}})
            await audit(d, user, "settlement", sid, "statement_issued", row.get("company_id"), None, None)
        return letter

    @router.get("/settlements/{sid}")
    async def get_settlement(sid: str, user=Depends(d.user)):
        row = await _settlement_or_404(sid)
        staff = await d.db.staff.find_one({"id": row["staff_id"]}, {"_id": 0, "user_id": 1})
        if not (staff and staff.get("user_id") == user.get("id")):
            require_roles(user, HR_READ_ROLES | FINANCE_ROLES, "this settlement")
            full = await d.db.staff.find_one({"id": row["staff_id"]}, {"_id": 0})
            if full:
                await assert_staff_access(d, user, full)
        row = _decorate(row)
        row["can"] = {
            "adjust": row.get("status") in ("calculated",) and user.get("role") in (HR_WRITE_ROLES | FINANCE_ROLES),
            "hr_verify": row.get("status") == "calculated" and user.get("role") in HR_WRITE_ROLES,
            "finance_verify": row.get("status") == "hr_verified" and user.get("role") in FINANCE_ROLES,
            "approve": row.get("status") == "finance_verified" and user.get("role") in MANAGEMENT_ROLES,
            "pay": row.get("status") in ("approved", "payment_processing") and user.get("role") in FINANCE_ROLES,
            "close": row.get("status") == "paid" and user.get("role") in (HR_WRITE_ROLES | FINANCE_ROLES),
        }
        row["letters"] = await d.db.hrms_letters.find({"ref_id": sid}, {"_id": 0}).to_list(20)
        return row
