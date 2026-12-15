"""Resignation & Exit Management — the full separation lifecycle.

Resignation / termination / retirement / contract completion, notice period,
handover, department clearance, exit interview and the hand-off to the Full &
Final Settlement. An employee record is never deleted: the approved last working
day drives the login lockout and attendance eligibility.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from .core import (D, FINANCE_ROLES, HR_READ_ROLES, HR_WRITE_ROLES, assert_record_scope,
                   assert_staff_access, audit,
                   company_filter, history_entry, is_super, money, new_id, next_code, now_iso,
                   pdf_response, require_roles, resolve_company, stamp_create, stamp_update,
                   staff_scope_filter, today_str, xlsx_response)
from .letters import generate_letter
from .settings import company_policy

SEPARATION_TYPES = ("resignation", "termination", "retirement", "contract_completion", "other")
STATUSES = ("submitted", "manager_review", "hr_review", "management_approval", "notice_period",
            "handover", "clearance", "exit_interview", "settlement_initiated", "completed",
            "withdrawn", "rejected")
STATUS_LABELS = {
    "submitted": "Submitted", "manager_review": "Reporting manager review", "hr_review": "HR review",
    "management_approval": "Management approval", "notice_period": "Notice period",
    "handover": "Handover", "clearance": "Department clearance", "exit_interview": "Exit interview",
    "settlement_initiated": "Settlement initiated", "completed": "Completed",
    "withdrawn": "Withdrawn", "rejected": "Rejected",
}
CLEARANCE_ITEMS = [
    ("reporting_manager", "Reporting Manager Clearance"),
    ("hr", "HR Clearance"),
    ("finance", "Finance Clearance"),
    ("it", "IT Clearance"),
    ("center_manager", "Center Manager Clearance"),
    ("asset_return", "Company Asset Return"),
    ("advance_verification", "Pending Advance Verification"),
    ("reimbursement_verification", "Pending Reimbursement Verification"),
    ("work_handover", "Work Handover"),
    ("account_access", "Official Account Access Review"),
]
MANAGEMENT_ROLES = {"admin", "super_admin", "company_admin"}


class ResignationIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    staff_id: Optional[str] = None          # HR may file on behalf of an employee
    separation_type: str = "resignation"
    submitted_date: Optional[str] = None
    reason: str = Field(min_length=3)
    reason_category: str = ""
    proposed_lwd: str
    documents: List[dict] = Field(default_factory=list)
    remarks: str = ""


class StageIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    remarks: str = Field(min_length=3)
    recommended_lwd: Optional[str] = None


class ApproveIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    approved_lwd: str
    notice_period_days: Optional[int] = Field(default=None, ge=0, le=365)
    notice_waived_days: int = Field(default=0, ge=0, le=365)
    waiver_remarks: str = ""
    rehire_eligible: bool = True
    remarks: str = Field(min_length=3)


class HandoverIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    to_staff_id: Optional[str] = None
    notes: str = Field(min_length=3)
    attachments: List[dict] = Field(default_factory=list)


class ClearanceIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    status: str = "cleared"                 # cleared | blocked | pending
    remarks: str = ""
    recovery_amount: float = Field(default=0, ge=0)


class ExitInterviewIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    conducted_by: str = ""
    reason_for_leaving: str = ""
    experience_rating: Optional[float] = Field(default=None, ge=0, le=5)
    would_recommend: Optional[bool] = None
    feedback: str = ""
    improvement_suggestions: str = ""
    rehire_eligible: Optional[bool] = None


class RemarksIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    remarks: str = Field(min_length=3)


class ReviseLwdIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    approved_lwd: str
    remarks: str = Field(min_length=3)


def _days_between(a: str, b: str) -> int:
    try:
        return (date.fromisoformat(b) - date.fromisoformat(a)).days
    except ValueError:
        return 0


def mount(router: APIRouter, d: D) -> None:

    async def _res_or_404(rid: str) -> dict:
        row = await d.db.resignations.find_one({"id": rid}, {"_id": 0})
        if not row:
            raise HTTPException(404, "Resignation not found")
        return row

    async def _is_owner(row: dict, user: dict) -> bool:
        staff = await d.db.staff.find_one({"id": row["staff_id"]}, {"_id": 0, "user_id": 1})
        return bool(staff and staff.get("user_id") == user.get("id"))

    async def _is_manager_of(staff_id: str, user: dict) -> bool:
        me = await d.db.staff.find_one({"user_id": user.get("id")}, {"_id": 0, "id": 1})
        if not me:
            return False
        staff = await d.db.staff.find_one({"id": staff_id}, {
            "_id": 0, "reports_to_id": 1, "secondary_reports_to_id": 1})
        return bool(staff and me["id"] in {staff.get("reports_to_id"), staff.get("secondary_reports_to_id")})

    async def _notify_staff(staff_id: str, message: str, ref: Optional[str] = None) -> None:
        staff = await d.db.staff.find_one({"id": staff_id}, {"_id": 0, "user_id": 1})
        if staff and staff.get("user_id"):
            await d.notify([staff["user_id"]], message, "info", ref, "/hrms/exit")

    async def _notify_roles(company_id: Optional[str], roles: List[str], message: str,
                            ref: Optional[str] = None) -> None:
        q: dict = {"role": {"$in": roles}}
        if company_id:
            q["$or"] = [{"company_id": company_id}, {"company_id": {"$exists": False}}]
        users = await d.db.users.find(q, {"_id": 0, "id": 1}).to_list(200)
        if users:
            await d.notify([u["id"] for u in users], message, "info", ref, "/hrms/exit")

    async def _set_exit_date(staff_id: str, lwd: Optional[str]) -> None:
        """The approved last working day drives attendance eligibility and the login."""
        await d.db.staff.update_one({"id": staff_id}, {"$set": {"exit_date": lwd}})
        staff = await d.db.staff.find_one({"id": staff_id}, {"_id": 0})
        if staff and d.sync_exit:
            await d.sync_exit(staff)

    # ---------------- Register ----------------
    @router.get("/resignations")
    async def list_resignations(company_id: Optional[str] = None, status: Optional[str] = None,
                                separation_type: Optional[str] = None, mine: Optional[str] = None,
                                q: Optional[str] = None, limit: int = Query(300, le=1000),
                                user=Depends(d.user)):
        flt: dict = {}
        me = await d.db.staff.find_one({"user_id": user.get("id")}, {"_id": 0, "id": 1})
        if mine == "true":
            flt["staff_id"] = (me or {}).get("id", "__none__")
        elif mine == "team":
            if not me:
                return []
            team = await d.db.staff.find({"$or": [{"reports_to_id": me["id"]},
                                                  {"secondary_reports_to_id": me["id"]}]},
                                         {"_id": 0, "id": 1}).to_list(2000)
            flt["staff_id"] = {"$in": [t["id"] for t in team] or ["__none__"]}
        else:
            require_roles(user, HR_READ_ROLES | FINANCE_ROLES, "the exit register")
            flt.update(await company_filter(d, user, company_id))
        if status:
            flt["status"] = status
        if separation_type:
            flt["separation_type"] = separation_type
        if q:
            flt["$or"] = [{"staff_name": {"$regex": q, "$options": "i"}},
                          {"employee_code": {"$regex": q, "$options": "i"}},
                          {"code": {"$regex": q, "$options": "i"}}]
        rows = await d.db.resignations.find(flt, {"_id": 0}).sort([("created_at", -1)]).to_list(limit)
        for r in rows:
            r["status_label"] = STATUS_LABELS.get(r.get("status"), r.get("status"))
            items = r.get("clearance") or []
            r["clearance_done"] = len([i for i in items if i.get("status") == "cleared"])
            r["clearance_total"] = len(items)
        return rows

    @router.get("/resignations/summary")
    async def resignation_summary(company_id: Optional[str] = None, user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES | FINANCE_ROLES, "the exit dashboard")
        flt = await company_filter(d, user, company_id)
        rows = await d.db.resignations.find(flt, {"_id": 0, "status": 1, "approved_lwd": 1,
                                                  "separation_type": 1, "clearance": 1}).to_list(3000)
        by_status: dict = {}
        for r in rows:
            by_status[r.get("status")] = by_status.get(r.get("status"), 0) + 1
        serving = [r for r in rows if r.get("status") in ("notice_period", "handover", "clearance", "exit_interview")]
        pending_clear = [r for r in rows if r.get("status") == "clearance"]
        return {
            "total": len(rows), "by_status": by_status, "status_labels": STATUS_LABELS,
            "serving_notice": len(serving),
            "pending_clearance": len(pending_clear),
            "pending_approval": by_status.get("management_approval", 0) + by_status.get("hr_review", 0),
            "exits_this_month": len([r for r in rows if (r.get("approved_lwd") or "").startswith(today_str()[:7])]),
        }

    @router.get("/resignations/export.xlsx")
    async def export_resignations(company_id: Optional[str] = None, status: Optional[str] = None,
                                  q: Optional[str] = None, user=Depends(d.user)):
        rows = await list_resignations(company_id=company_id, status=status, q=q, limit=1000, user=user)
        return xlsx_response("exits.xlsx",
                             ["Code", "Employee", "Employee Code", "Type", "Submitted", "Proposed LWD",
                              "Approved LWD", "Notice Days", "Clearance", "Status", "Rehire Eligible"],
                             [[r.get("code"), r.get("staff_name"), r.get("employee_code"),
                               r.get("separation_type"), r.get("submitted_date"), r.get("proposed_lwd"),
                               r.get("approved_lwd"), r.get("notice_period_days"),
                               f"{r.get('clearance_done', 0)}/{r.get('clearance_total', 0)}",
                               r.get("status_label"), "Yes" if r.get("rehire_eligible") else "No"]
                              for r in rows], "Exits")

    @router.get("/resignations/export.pdf")
    async def export_resignations_pdf(company_id: Optional[str] = None, status: Optional[str] = None,
                                      q: Optional[str] = None, user=Depends(d.user)):
        rows = await list_resignations(company_id=company_id, status=status, q=q, limit=1000, user=user)
        return pdf_response("exits.pdf", "Resignation & Exit Register",
                            ["Code", "Employee", "Type", "Submitted", "Approved LWD", "Clearance", "Status"],
                            [[r.get("code"), r.get("staff_name"), r.get("separation_type"),
                              r.get("submitted_date"), r.get("approved_lwd"),
                              f"{r.get('clearance_done', 0)}/{r.get('clearance_total', 0)}",
                              r.get("status_label")] for r in rows], f"{len(rows)} record(s)")

    @router.get("/resignations/clearance-items")
    async def clearance_items(user=Depends(d.user)):
        return [{"key": k, "label": label} for k, label in CLEARANCE_ITEMS]

    # ---------------- Submit ----------------
    @router.post("/resignations")
    async def submit_resignation(body: ResignationIn, user=Depends(d.user)):
        me = await d.db.staff.find_one({"user_id": user.get("id")}, {"_id": 0})
        staff = None
        if body.staff_id and (not me or body.staff_id != me.get("id")):
            require_roles(user, HR_WRITE_ROLES, "filing a separation for another employee")
            staff = await d.db.staff.find_one({"id": body.staff_id}, {"_id": 0})
            if not staff:
                raise HTTPException(404, "Employee not found")
            await assert_staff_access(d, user, staff)
        else:
            staff = me
            if not staff:
                raise HTTPException(400, "Your login is not linked to an employee record")
        if body.separation_type not in SEPARATION_TYPES:
            raise HTTPException(400, f"Separation type must be one of {', '.join(SEPARATION_TYPES)}")
        open_row = await d.db.resignations.find_one(
            {"staff_id": staff["id"], "status": {"$nin": ["withdrawn", "rejected", "completed"]}},
            {"_id": 0, "code": 1})
        if open_row:
            raise HTTPException(409, f"A separation ({open_row['code']}) is already in progress for this employee")
        cid = staff.get("company_id")
        if not cid and staff.get("center_id"):
            c = await d.db.centers.find_one({"id": staff["center_id"]}, {"_id": 0, "company_id": 1, "mappings": 1})
            cid = (c or {}).get("company_id") or next(
                (m.get("company_id") for m in ((c or {}).get("mappings") or []) if m.get("company_id")), None)
        policy = await company_policy(d, cid)
        submitted = body.submitted_date or today_str()
        notice_days = int(policy.get("notice_period_days") or 30)
        doc = stamp_create(user, {
            "code": await next_code(d, "RES", cid), "company_id": cid, "staff_id": staff["id"],
            "staff_name": staff.get("name"), "employee_code": staff.get("employee_code"),
            "center_id": staff.get("center_id"), "department_id": staff.get("department_id"),
            "designation": staff.get("designation"), "joining_date": staff.get("joining_date"),
            "manager_id": staff.get("reports_to_id"),
            "separation_type": body.separation_type, "submitted_date": submitted,
            "reason": body.reason, "reason_category": body.reason_category,
            "notice_period_days": notice_days, "proposed_lwd": body.proposed_lwd,
            "approved_lwd": None, "notice_served_days": _days_between(submitted, body.proposed_lwd),
            "notice_waived_days": 0, "waiver_remarks": "", "documents": body.documents,
            "status": "submitted", "rehire_eligible": True, "exit_interview": None,
            "handover": None, "settlement_id": None,
            "clearance": [{"key": k, "label": label, "status": "pending", "remarks": "",
                           "recovery_amount": 0, "by_name": None, "at": None} for k, label in CLEARANCE_ITEMS],
            "history": [history_entry(user, "submitted", body.remarks or body.reason)],
        })
        await d.db.resignations.insert_one(doc)
        if staff.get("reports_to_id"):
            await _notify_staff(staff["reports_to_id"],
                                f"{staff.get('name')} submitted a separation request ({doc['code']})", doc["id"])
        await _notify_roles(cid, ["hr"], f"Separation request {doc['code']} from {staff.get('name')}", doc["id"])
        await audit(d, user, "resignation", doc["id"], "submitted", cid, None, doc, body.reason)
        doc.pop("_id", None)
        return doc

    # ---------------- Workflow ----------------
    @router.post("/resignations/{rid}/manager-review")
    async def manager_review(rid: str, body: StageIn, user=Depends(d.user)):
        row = await _res_or_404(rid)
        if not await _is_manager_of(row["staff_id"], user):
            if user.get("role") not in HR_WRITE_ROLES:
                raise HTTPException(403, "Only the reporting manager or HR can review this request")
            await assert_record_scope(d, user, row)
        if row.get("status") != "submitted":
            raise HTTPException(400, f"This request is at: {STATUS_LABELS.get(row.get('status'))}")
        patch = {"status": "hr_review", "manager_remarks": body.remarks,
                 "manager_recommended_lwd": body.recommended_lwd, "manager_reviewed_at": now_iso(),
                 "history": [*row.get("history", []), history_entry(user, "manager_reviewed", body.remarks)]}
        await d.db.resignations.update_one({"id": rid}, {"$set": patch})
        await _notify_roles(row.get("company_id"), ["hr"], f"{row.get('code')} is ready for HR review", rid)
        await audit(d, user, "resignation", rid, "manager_reviewed", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return {**row, **patch}

    @router.post("/resignations/{rid}/hr-review")
    async def hr_review(rid: str, body: StageIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "HR review of a separation")
        row = await _res_or_404(rid)
        await assert_record_scope(d, user, row)
        if row.get("status") not in ("submitted", "hr_review"):
            raise HTTPException(400, f"This request is at: {STATUS_LABELS.get(row.get('status'))}")
        patch = {"status": "management_approval", "hr_remarks": body.remarks,
                 "hr_recommended_lwd": body.recommended_lwd, "hr_reviewed_at": now_iso(),
                 "history": [*row.get("history", []), history_entry(user, "hr_reviewed", body.remarks)]}
        await d.db.resignations.update_one({"id": rid}, {"$set": patch})
        await _notify_roles(row.get("company_id"), ["admin", "company_admin"],
                            f"{row.get('code')} awaits management approval", rid)
        await audit(d, user, "resignation", rid, "hr_reviewed", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return {**row, **patch}

    @router.post("/resignations/{rid}/approve")
    async def approve_resignation(rid: str, body: ApproveIn, user=Depends(d.user)):
        """Management approval — fixes the last working day and starts the notice period."""
        require_roles(user, MANAGEMENT_ROLES, "approving a separation")
        row = await _res_or_404(rid)
        if row.get("status") != "management_approval":
            raise HTTPException(400, f"This request is at: {STATUS_LABELS.get(row.get('status'))}")
        staff = await d.db.staff.find_one({"id": row["staff_id"]}, {"_id": 0})
        if staff:
            await assert_staff_access(d, user, staff)
        served = _days_between(row.get("submitted_date") or today_str(), body.approved_lwd)
        notice_days = body.notice_period_days if body.notice_period_days is not None else row.get("notice_period_days", 30)
        patch = {"status": "notice_period", "approved_lwd": body.approved_lwd,
                 "notice_period_days": notice_days, "notice_served_days": served,
                 "notice_waived_days": body.notice_waived_days, "waiver_remarks": body.waiver_remarks,
                 "notice_shortfall_days": max(0, notice_days - served - body.notice_waived_days),
                 "rehire_eligible": body.rehire_eligible, "approved_at": now_iso(),
                 "approved_by": user.get("id"), "approved_by_name": user.get("name"),
                 "history": [*row.get("history", []), history_entry(user, "approved", body.remarks,
                                                                   {"approved_lwd": body.approved_lwd})]}
        await d.db.resignations.update_one({"id": rid}, {"$set": patch})
        await _set_exit_date(row["staff_id"], body.approved_lwd)
        await _notify_staff(row["staff_id"],
                            f"Your separation is approved — last working day {body.approved_lwd}", rid)
        await audit(d, user, "resignation", rid, "approved", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return {**row, **patch}

    @router.post("/resignations/{rid}/handover")
    async def record_handover(rid: str, body: HandoverIn, user=Depends(d.user)):
        row = await _res_or_404(rid)
        if not (await _is_owner(row, user) or await _is_manager_of(row["staff_id"], user)):
            if user.get("role") not in HR_WRITE_ROLES:
                raise HTTPException(403, "Only the employee, their manager or HR can record the handover")
            await assert_record_scope(d, user, row)
        if row.get("status") not in ("notice_period", "handover"):
            raise HTTPException(400, f"This request is at: {STATUS_LABELS.get(row.get('status'))}")
        to_name = None
        if body.to_staff_id:
            to = await d.db.staff.find_one({"id": body.to_staff_id}, {"_id": 0, "name": 1})
            if not to:
                raise HTTPException(404, "Handover employee not found")
            to_name = to.get("name")
        patch = {"status": "clearance",
                 "handover": {"to_staff_id": body.to_staff_id, "to_name": to_name, "notes": body.notes,
                              "attachments": body.attachments, "recorded_at": now_iso(),
                              "recorded_by_name": user.get("name")},
                 "history": [*row.get("history", []), history_entry(user, "handover_recorded", body.notes)]}
        await d.db.resignations.update_one({"id": rid}, {"$set": patch})
        await _notify_roles(row.get("company_id"), ["hr", "accountant"],
                            f"{row.get('code')} is ready for department clearance", rid)
        await audit(d, user, "resignation", rid, "handover_recorded", row.get("company_id"), row,
                    {**row, **patch}, body.notes)
        return {**row, **patch}

    @router.put("/resignations/{rid}/clearance/{item_key}")
    async def update_clearance(rid: str, item_key: str, body: ClearanceIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES | FINANCE_ROLES | {"manager", "senior_manager", "center_manager"},
                      "updating an exit clearance")
        row = await _res_or_404(rid)
        await assert_record_scope(d, user, row)
        if row.get("status") in ("withdrawn", "rejected", "completed"):
            raise HTTPException(400, f"This request is {STATUS_LABELS.get(row.get('status'))}")
        if body.status not in ("cleared", "blocked", "pending"):
            raise HTTPException(400, "Clearance status must be cleared, blocked or pending")
        if body.status == "blocked" and len(body.remarks.strip()) < 3:
            raise HTTPException(400, "Remarks are required when a clearance is blocked")
        items = row.get("clearance") or []
        if not any(i.get("key") == item_key for i in items):
            raise HTTPException(404, "Unknown clearance item")
        items = [{**i, **({"status": body.status, "remarks": body.remarks,
                           "recovery_amount": money(body.recovery_amount),
                           "by_name": user.get("name"), "at": now_iso()} if i.get("key") == item_key else {})}
                 for i in items]
        patch: dict = {"clearance": items}
        all_cleared = all(i.get("status") == "cleared" for i in items)
        if all_cleared and row.get("status") in ("notice_period", "handover", "clearance"):
            patch["status"] = "exit_interview"
            await _notify_roles(row.get("company_id"), ["hr"],
                                f"{row.get('code')} clearance complete — exit interview pending", rid)
        patch["history"] = [*row.get("history", []),
                            history_entry(user, f"clearance_{body.status}", body.remarks, {"item": item_key})]
        await d.db.resignations.update_one({"id": rid}, {"$set": patch})
        await audit(d, user, "resignation", rid, "clearance_updated", row.get("company_id"), row,
                    {**row, **patch}, f"{item_key}: {body.status}")
        return {**row, **patch}

    @router.post("/resignations/{rid}/exit-interview")
    async def exit_interview(rid: str, body: ExitInterviewIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "recording an exit interview")
        row = await _res_or_404(rid)
        await assert_record_scope(d, user, row)
        if row.get("status") not in ("clearance", "exit_interview", "notice_period", "handover"):
            raise HTTPException(400, f"This request is at: {STATUS_LABELS.get(row.get('status'))}")
        patch = {"status": "exit_interview",
                 "exit_interview": {**body.model_dump(), "recorded_at": now_iso(),
                                    "recorded_by_name": user.get("name")},
                 "history": [*row.get("history", []), history_entry(user, "exit_interview_recorded",
                                                                    body.feedback[:200])]}
        if body.rehire_eligible is not None:
            patch["rehire_eligible"] = body.rehire_eligible
        await d.db.resignations.update_one({"id": rid}, {"$set": patch})
        await audit(d, user, "resignation", rid, "exit_interview", row.get("company_id"), row,
                    {**row, **patch}, body.feedback[:200])
        return {**row, **patch}

    @router.post("/resignations/{rid}/revise-lwd")
    async def revise_lwd(rid: str, body: ReviseLwdIn, user=Depends(d.user)):
        require_roles(user, MANAGEMENT_ROLES | HR_WRITE_ROLES, "revising a last working day")
        row = await _res_or_404(rid)
        await assert_record_scope(d, user, row)
        if row.get("status") in ("withdrawn", "rejected", "completed"):
            raise HTTPException(400, "This separation is already closed")
        served = _days_between(row.get("submitted_date") or today_str(), body.approved_lwd)
        patch = {"approved_lwd": body.approved_lwd, "notice_served_days": served,
                 "notice_shortfall_days": max(0, (row.get("notice_period_days") or 0) - served
                                              - (row.get("notice_waived_days") or 0)),
                 "history": [*row.get("history", []),
                             history_entry(user, "lwd_revised", body.remarks,
                                           {"from": row.get("approved_lwd"), "to": body.approved_lwd})]}
        await d.db.resignations.update_one({"id": rid}, {"$set": patch})
        if row.get("approved_lwd"):
            await _set_exit_date(row["staff_id"], body.approved_lwd)
        await _notify_staff(row["staff_id"], f"Your last working day is revised to {body.approved_lwd}", rid)
        await audit(d, user, "resignation", rid, "lwd_revised", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return {**row, **patch}

    @router.post("/resignations/{rid}/withdraw")
    async def withdraw(rid: str, body: RemarksIn, user=Depends(d.user)):
        """Authorised withdrawal — the employee stays, the exit date is cleared."""
        row = await _res_or_404(rid)
        if not await _is_owner(row, user):
            if user.get("role") not in (HR_WRITE_ROLES | MANAGEMENT_ROLES):
                raise HTTPException(403, "Only the employee, HR or management can withdraw this request")
            await assert_record_scope(d, user, row)
        if row.get("status") in ("completed", "withdrawn", "rejected"):
            raise HTTPException(400, "This separation is already closed")
        if row.get("settlement_id"):
            raise HTTPException(400, "The settlement has already started — withdraw it from Full & Final first")
        patch = {"status": "withdrawn", "withdrawn_at": now_iso(), "withdraw_remarks": body.remarks,
                 "history": [*row.get("history", []), history_entry(user, "withdrawn", body.remarks)]}
        await d.db.resignations.update_one({"id": rid}, {"$set": patch})
        await _set_exit_date(row["staff_id"], None)
        await _notify_staff(row["staff_id"], "Your separation request has been withdrawn", rid)
        await audit(d, user, "resignation", rid, "withdrawn", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return {**row, **patch}

    @router.post("/resignations/{rid}/reject")
    async def reject(rid: str, body: RemarksIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES | MANAGEMENT_ROLES, "rejecting a separation")
        row = await _res_or_404(rid)
        await assert_record_scope(d, user, row)
        if row.get("status") in ("completed", "withdrawn", "rejected"):
            raise HTTPException(400, "This separation is already closed")
        patch = {"status": "rejected", "rejected_at": now_iso(), "rejection_remarks": body.remarks,
                 "history": [*row.get("history", []), history_entry(user, "rejected", body.remarks)]}
        await d.db.resignations.update_one({"id": rid}, {"$set": patch})
        await _set_exit_date(row["staff_id"], None)
        await _notify_staff(row["staff_id"], f"Your separation request was rejected: {body.remarks[:80]}", rid)
        await audit(d, user, "resignation", rid, "rejected", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return {**row, **patch}

    @router.post("/resignations/{rid}/letters")
    async def issue_letters(rid: str, kind: str = Query(..., pattern="^(relieving|experience)$"),
                            user=Depends(d.user)):
        """Relieving letter / experience certificate from the company template."""
        require_roles(user, HR_WRITE_ROLES, "issuing exit letters")
        row = await _res_or_404(rid)
        if not row.get("approved_lwd"):
            raise HTTPException(400, "Approve the last working day before issuing letters")
        staff = await d.db.staff.find_one({"id": row["staff_id"]}, {"_id": 0})
        if not staff:
            raise HTTPException(404, "Employee record not found")
        await assert_staff_access(d, user, staff)
        tenure_days = _days_between(staff.get("joining_date") or row.get("approved_lwd"), row["approved_lwd"])
        letter = await generate_letter(d, user, kind, staff, rid, {
            "last_working_day": row["approved_lwd"], "separation_type": row.get("separation_type"),
            "tenure_years": round(tenure_days / 365.0, 1), "tenure_days": tenure_days,
            "relieving_date": row["approved_lwd"],
        })
        if letter.get("generated"):
            await d.db.resignations.update_one({"id": rid}, {"$set": {
                f"{kind}_letter_id": letter["letter_id"],
                "history": [*row.get("history", []), history_entry(user, f"{kind}_letter_issued", "")]}})
            await audit(d, user, "resignation", rid, f"{kind}_letter_issued", row.get("company_id"), None, None)
        return letter

    @router.get("/resignations/{rid}")
    async def get_resignation(rid: str, user=Depends(d.user)):
        row = await _res_or_404(rid)
        if not (await _is_owner(row, user) or await _is_manager_of(row["staff_id"], user)):
            require_roles(user, HR_READ_ROLES | FINANCE_ROLES, "this separation")
            staff = await d.db.staff.find_one({"id": row["staff_id"]}, {"_id": 0})
            if staff:
                await assert_staff_access(d, user, staff)
        row["status_label"] = STATUS_LABELS.get(row.get("status"), row.get("status"))
        row["can"] = {
            "manager_review": row.get("status") == "submitted" and (
                await _is_manager_of(row["staff_id"], user) or user.get("role") in HR_WRITE_ROLES),
            "hr_review": row.get("status") in ("submitted", "hr_review") and user.get("role") in HR_WRITE_ROLES,
            "approve": row.get("status") == "management_approval" and user.get("role") in MANAGEMENT_ROLES,
            "handover": row.get("status") in ("notice_period", "handover"),
            "clearance": row.get("status") in ("notice_period", "handover", "clearance"),
            "exit_interview": row.get("status") in ("clearance", "exit_interview"),
            "settlement": row.get("status") in ("exit_interview", "clearance") and not row.get("settlement_id"),
            "withdraw": row.get("status") not in ("completed", "withdrawn", "rejected"),
        }
        letters = await d.db.hrms_letters.find({"ref_id": rid}, {"_id": 0}).to_list(20)
        row["letters"] = letters
        return row
