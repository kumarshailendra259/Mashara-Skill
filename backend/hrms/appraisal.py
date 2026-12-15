"""Performance & Appraisal — cycles, KPI / KRA master, self-appraisal, manager
and HR review, management approval, employee acknowledgement, and the salary
revision that an approved increment or promotion produces.

A revision never rewrites a finalised payroll: it updates the employee master
from its effective date, so the next payroll run picks it up.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from .core import (D, HR_READ_ROLES, HR_WRITE_ROLES, assert_record_scope, assert_staff_access, audit,
                   company_filter,
                   company_match, history_entry, is_super, money, new_id, next_code, now_iso,
                   pdf_response, require_roles, resolve_company, stamp_create, stamp_update,
                   staff_scope_filter, today_str, xlsx_response)
from .letters import generate_letter

REVIEW_TYPES = ("monthly", "quarterly", "half_yearly", "annual")
STATUSES = ("draft", "self_appraisal", "manager_review", "hr_review", "management_approval",
            "employee_ack", "closed", "rejected")
STATUS_LABELS = {
    "draft": "Draft", "self_appraisal": "Self-appraisal pending", "manager_review": "Manager review",
    "hr_review": "HR review", "management_approval": "Management approval",
    "employee_ack": "Employee acknowledgement", "closed": "Closed", "rejected": "Rejected",
}
OUTCOMES = ("no_change", "increment", "promotion", "designation_change", "bonus",
            "training", "pip", "rating_only")
MANAGEMENT_ROLES = {"admin", "super_admin", "company_admin"}


class CycleIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str = Field(min_length=3)
    company_id: Optional[str] = None
    fy: Optional[str] = None
    review_type: str = "annual"
    period_from: str
    period_to: str
    self_appraisal_due: Optional[str] = None
    manager_review_due: Optional[str] = None
    department_ids: List[str] = Field(default_factory=list)
    designation_ids: List[str] = Field(default_factory=list)
    center_ids: List[str] = Field(default_factory=list)
    rating_scale: int = Field(default=5, ge=3, le=10)
    description: str = ""


class KpiIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str = Field(min_length=2)
    company_id: Optional[str] = None
    kind: str = "kpi"                      # kpi | kra
    description: str = ""
    unit: str = ""                         # %, nos, ₹, days …
    department_id: Optional[str] = None
    designation_id: Optional[str] = None
    default_target: str = ""
    default_weightage: float = Field(default=10, ge=0, le=100)
    active: bool = True


class SelfItemIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kpi_id: Optional[str] = None
    achieved: str = ""
    self_rating: Optional[float] = Field(default=None, ge=0, le=10)
    self_remarks: str = ""
    evidence: List[dict] = Field(default_factory=list)


class SelfAppraisalIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    items: List[SelfItemIn] = Field(default_factory=list)
    overall_remarks: str = ""
    submit: bool = False


class ReviewItemIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kpi_id: Optional[str] = None
    manager_rating: Optional[float] = Field(default=None, ge=0, le=10)
    manager_remarks: str = ""


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    items: List[ReviewItemIn] = Field(default_factory=list)
    remarks: str = ""
    recommended_outcome: Optional[str] = None
    recommended_increment_pct: Optional[float] = Field(default=None, ge=0, le=200)


class OutcomeIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    outcome: str = "no_change"
    final_rating: Optional[float] = Field(default=None, ge=0, le=10)
    increment_amount: float = Field(default=0, ge=0)
    increment_pct: float = Field(default=0, ge=0, le=200)
    new_monthly_salary: Optional[float] = Field(default=None, ge=0)
    new_designation_id: Optional[str] = None
    bonus_amount: float = Field(default=0, ge=0)
    training_requirement: str = ""
    pip_notes: str = ""
    effective_from: Optional[str] = None
    remarks: str = ""


class RemarksIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    remarks: str = Field(min_length=3)


def _weighted_rating(items: List[dict], field: str) -> Optional[float]:
    total_w = sum(money(i.get("weightage")) for i in items if i.get(field) is not None)
    if not total_w:
        return None
    score = sum(money(i.get("weightage")) * money(i.get(field)) for i in items if i.get(field) is not None)
    return round(score / total_w, 2)


def mount(router: APIRouter, d: D) -> None:

    async def _cycle_or_404(cid: str) -> dict:
        row = await d.db.appraisal_cycles.find_one({"id": cid}, {"_id": 0})
        if not row:
            raise HTTPException(404, "Appraisal cycle not found")
        return row

    async def _appraisal_or_404(aid: str) -> dict:
        row = await d.db.appraisals.find_one({"id": aid}, {"_id": 0})
        if not row:
            raise HTTPException(404, "Appraisal not found")
        return row

    async def _is_owner(appraisal: dict, user: dict) -> bool:
        staff = await d.db.staff.find_one({"id": appraisal["staff_id"]}, {"_id": 0, "user_id": 1})
        return bool(staff and staff.get("user_id") == user.get("id"))

    async def _is_manager_of(appraisal: dict, user: dict) -> bool:
        me = await d.db.staff.find_one({"user_id": user.get("id")}, {"_id": 0, "id": 1})
        if not me:
            return False
        staff = await d.db.staff.find_one({"id": appraisal["staff_id"]}, {
            "_id": 0, "reports_to_id": 1, "secondary_reports_to_id": 1, "functional_reports_to_id": 1,
            "delegate_to_staff_id": 1})
        if not staff:
            return False
        if me["id"] in {staff.get("reports_to_id"), staff.get("secondary_reports_to_id"),
                        staff.get("functional_reports_to_id")}:
            return True
        delegators = await d.db.staff.find(
            {"delegate_to_staff_id": me["id"], "delegate_from": {"$lte": today_str()},
             "delegate_to": {"$gte": today_str()}}, {"_id": 0, "id": 1}).to_list(50)
        return any(x["id"] in {staff.get("reports_to_id"), staff.get("secondary_reports_to_id")}
                   for x in delegators)

    async def _notify_staff(staff_id: str, message: str, link: str, ref: Optional[str] = None) -> None:
        staff = await d.db.staff.find_one({"id": staff_id}, {"_id": 0, "user_id": 1})
        if staff and staff.get("user_id"):
            await d.notify([staff["user_id"]], message, "info", ref, link)

    async def _notify_role(company_id: Optional[str], roles: List[str], message: str,
                           link: str, ref: Optional[str] = None) -> None:
        q: dict = {"role": {"$in": roles}}
        if company_id:
            q["$or"] = [{"company_id": company_id}, {"company_id": {"$exists": False}}]
        users = await d.db.users.find(q, {"_id": 0, "id": 1}).to_list(200)
        if users:
            await d.notify([u["id"] for u in users], message, "info", ref, link)

    # ---------------- KPI / KRA master ----------------
    @router.get("/kpis")
    async def list_kpis(company_id: Optional[str] = None, department_id: Optional[str] = None,
                        active: Optional[str] = None, user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES, "the KPI / KRA master")
        flt = await company_filter(d, user, company_id)
        if department_id:
            flt["department_id"] = department_id
        if active in ("true", "false"):
            flt["active"] = active == "true"
        rows = await d.db.kpi_master.find(flt, {"_id": 0}).sort([("kind", 1), ("name", 1)]).to_list(1000)
        names = {x["id"]: x.get("name") for x in await d.db.departments.find(
            {"id": {"$in": [r.get("department_id") for r in rows if r.get("department_id")]}},
            {"_id": 0, "id": 1, "name": 1}).to_list(500)}
        desigs = {x["id"]: x.get("name") for x in await d.db.designations.find(
            {"id": {"$in": [r.get("designation_id") for r in rows if r.get("designation_id")]}},
            {"_id": 0, "id": 1, "name": 1}).to_list(500)}
        for r in rows:
            r["department_name"] = names.get(r.get("department_id"))
            r["designation_name"] = desigs.get(r.get("designation_id"))
        return rows

    @router.post("/kpis")
    async def create_kpi(body: KpiIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "creating a KPI / KRA")
        cid = await resolve_company(d, user, body.company_id)
        if body.kind not in ("kpi", "kra"):
            raise HTTPException(400, "Type must be kpi or kra")
        doc = stamp_create(user, {"code": await next_code(d, "KPI", cid), "company_id": cid,
                                  **body.model_dump(exclude={"company_id"})})
        await d.db.kpi_master.insert_one(doc)
        await audit(d, user, "kpi", doc["id"], "created", cid, None, doc)
        doc.pop("_id", None)
        return doc

    @router.put("/kpis/{kpi_id}")
    async def update_kpi(kpi_id: str, body: KpiIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "editing a KPI / KRA")
        existing = await d.db.kpi_master.find_one({"id": kpi_id}, {"_id": 0})
        if not existing:
            raise HTTPException(404, "KPI not found")
        cid = await resolve_company(d, user, existing.get("company_id"))
        patch = stamp_update(user, body.model_dump(exclude={"company_id"}))
        await d.db.kpi_master.update_one({"id": kpi_id}, {"$set": patch})
        await audit(d, user, "kpi", kpi_id, "updated", cid, existing, {**existing, **patch})
        return {**existing, **patch}

    @router.delete("/kpis/{kpi_id}")
    async def delete_kpi(kpi_id: str, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "deleting a KPI / KRA")
        existing = await d.db.kpi_master.find_one({"id": kpi_id}, {"_id": 0})
        if not existing:
            raise HTTPException(404, "KPI not found")
        await resolve_company(d, user, existing.get("company_id"))
        used = await d.db.appraisals.count_documents({"items.kpi_id": kpi_id})
        if used:
            await d.db.kpi_master.update_one({"id": kpi_id}, {"$set": stamp_update(user, {"active": False})})
            await audit(d, user, "kpi", kpi_id, "deactivated", existing.get("company_id"), existing, None,
                        f"used by {used} appraisal(s)")
            return {"deactivated": True, "reason": f"Used by {used} appraisal(s) — deactivated instead of deleted"}
        await d.db.kpi_master.delete_one({"id": kpi_id})
        await audit(d, user, "kpi", kpi_id, "deleted", existing.get("company_id"), existing, None)
        return {"deleted": True}

    # ---------------- Appraisal cycles ----------------
    @router.get("/appraisal-cycles")
    async def list_cycles(company_id: Optional[str] = None, status: Optional[str] = None,
                          user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES, "appraisal cycles")
        flt = await company_filter(d, user, company_id)
        if status:
            flt["status"] = status
        rows = await d.db.appraisal_cycles.find(flt, {"_id": 0}).sort([("period_from", -1)]).to_list(300)
        for r in rows:
            counts = await d.db.appraisals.aggregate([
                {"$match": {"cycle_id": r["id"]}},
                {"$group": {"_id": "$status", "n": {"$sum": 1}}}]).to_list(20)
            r["appraisal_counts"] = {c["_id"]: c["n"] for c in counts}
            r["appraisals"] = sum(c["n"] for c in counts)
        return rows

    @router.post("/appraisal-cycles")
    async def create_cycle(body: CycleIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "creating an appraisal cycle")
        cid = await resolve_company(d, user, body.company_id)
        if body.review_type not in REVIEW_TYPES:
            raise HTTPException(400, f"Review type must be one of {', '.join(REVIEW_TYPES)}")
        if body.period_to < body.period_from:
            raise HTTPException(400, "Period end cannot be before period start")
        doc = stamp_create(user, {"code": await next_code(d, "APC", cid), "company_id": cid,
                                  "status": "draft", **body.model_dump(exclude={"company_id"})})
        await d.db.appraisal_cycles.insert_one(doc)
        await audit(d, user, "appraisal_cycle", doc["id"], "created", cid, None, doc)
        doc.pop("_id", None)
        return doc

    @router.put("/appraisal-cycles/{cycle_id}")
    async def update_cycle(cycle_id: str, body: CycleIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "editing an appraisal cycle")
        existing = await _cycle_or_404(cycle_id)
        cid = await resolve_company(d, user, existing.get("company_id"))
        if existing.get("status") == "closed":
            raise HTTPException(400, "A closed cycle cannot be edited")
        patch = stamp_update(user, body.model_dump(exclude={"company_id"}))
        await d.db.appraisal_cycles.update_one({"id": cycle_id}, {"$set": patch})
        await audit(d, user, "appraisal_cycle", cycle_id, "updated", cid, existing, {**existing, **patch})
        return {**existing, **patch}

    @router.post("/appraisal-cycles/{cycle_id}/launch")
    async def launch_cycle(cycle_id: str, user=Depends(d.user)):
        """Create one appraisal per eligible employee and open self-appraisal."""
        require_roles(user, HR_WRITE_ROLES, "launching an appraisal cycle")
        cycle = await _cycle_or_404(cycle_id)
        cid = await resolve_company(d, user, cycle.get("company_id"))
        flt = await staff_scope_filter(d, user, cid)
        flt["$and"] = [*(flt.get("$and") or []),
                       {"$or": [{"exit_date": None}, {"exit_date": ""}, {"exit_date": {"$exists": False}}]}]
        if cycle.get("department_ids"):
            flt["department_id"] = {"$in": cycle["department_ids"]}
        if cycle.get("designation_ids"):
            flt["designation_id"] = {"$in": cycle["designation_ids"]}
        if cycle.get("center_ids"):
            flt["center_id"] = {"$in": cycle["center_ids"]}
        staff_rows = await d.db.staff.find(flt, {"_id": 0}).to_list(5000)
        kpis = await d.db.kpi_master.find({"company_id": cid, "active": True}, {"_id": 0}).to_list(500)
        created, skipped = 0, 0
        for s in staff_rows:
            if await d.db.appraisals.find_one({"cycle_id": cycle_id, "staff_id": s["id"]}, {"_id": 0, "id": 1}):
                skipped += 1
                continue
            picked = [k for k in kpis
                      if (not k.get("department_id") or k["department_id"] == s.get("department_id"))
                      and (not k.get("designation_id") or k["designation_id"] == s.get("designation_id"))]
            items = [{"kpi_id": k["id"], "name": k["name"], "kind": k.get("kind", "kpi"),
                      "unit": k.get("unit", ""), "weightage": money(k.get("default_weightage")),
                      "target": k.get("default_target", ""), "achieved": "", "self_rating": None,
                      "self_remarks": "", "manager_rating": None, "manager_remarks": "", "evidence": []}
                     for k in picked]
            doc = stamp_create(user, {
                "code": await next_code(d, "APR", cid), "company_id": cid, "cycle_id": cycle_id,
                "cycle_name": cycle.get("name"), "fy": cycle.get("fy"), "staff_id": s["id"],
                "staff_name": s.get("name"), "employee_code": s.get("employee_code"),
                "center_id": s.get("center_id"), "department_id": s.get("department_id"),
                "designation_id": s.get("designation_id"), "designation": s.get("designation"),
                "manager_id": s.get("reports_to_id"), "rating_scale": cycle.get("rating_scale", 5),
                "status": "self_appraisal", "items": items, "overall_remarks": "",
                "self_rating_overall": None, "manager_rating_overall": None, "final_rating": None,
                "outcome": None, "history": [history_entry(user, "launched", cycle.get("name", ""))],
            })
            await d.db.appraisals.insert_one(doc)
            await _notify_staff(s["id"], f"Your self-appraisal for {cycle.get('name')} is open",
                                "/hrms/appraisal", doc["id"])
            created += 1
        await d.db.appraisal_cycles.update_one(
            {"id": cycle_id}, {"$set": stamp_update(user, {"status": "active", "launched_at": now_iso()})})
        await audit(d, user, "appraisal_cycle", cycle_id, "launched", cid, cycle,
                    {**cycle, "status": "active"}, f"{created} appraisal(s) created")
        return {"created": created, "already_present": skipped, "employees": len(staff_rows)}

    @router.post("/appraisal-cycles/{cycle_id}/close")
    async def close_cycle(cycle_id: str, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "closing an appraisal cycle")
        cycle = await _cycle_or_404(cycle_id)
        cid = await resolve_company(d, user, cycle.get("company_id"))
        pending = await d.db.appraisals.count_documents(
            {"cycle_id": cycle_id, "status": {"$nin": ["closed", "rejected"]}})
        await d.db.appraisal_cycles.update_one(
            {"id": cycle_id}, {"$set": stamp_update(user, {"status": "closed", "closed_at": now_iso()})})
        await audit(d, user, "appraisal_cycle", cycle_id, "closed", cid, cycle, {**cycle, "status": "closed"},
                    f"{pending} appraisal(s) still open")
        return {"closed": True, "open_appraisals": pending}

    # ---------------- Appraisals ----------------
    @router.get("/appraisals")
    async def list_appraisals(company_id: Optional[str] = None, cycle_id: Optional[str] = None,
                              status: Optional[str] = None, staff_id: Optional[str] = None,
                              department_id: Optional[str] = None, mine: Optional[str] = None,
                              q: Optional[str] = None, limit: int = Query(300, le=1000),
                              user=Depends(d.user)):
        flt: dict = {}
        me = await d.db.staff.find_one({"user_id": user.get("id")}, {"_id": 0, "id": 1})
        if mine == "true":
            flt["staff_id"] = (me or {}).get("id", "__none__")
        elif mine == "team":
            if not me:
                return []
            team = await d.db.staff.find({"$or": [
                {"reports_to_id": me["id"]}, {"secondary_reports_to_id": me["id"]},
                {"functional_reports_to_id": me["id"]}]}, {"_id": 0, "id": 1}).to_list(2000)
            flt["staff_id"] = {"$in": [t["id"] for t in team] or ["__none__"]}
        else:
            require_roles(user, HR_READ_ROLES, "the appraisal register")
            scope = await company_filter(d, user, company_id)
            flt.update(scope)
            if staff_id:
                flt["staff_id"] = staff_id
        if cycle_id:
            flt["cycle_id"] = cycle_id
        if status:
            flt["status"] = status
        if department_id:
            flt["department_id"] = department_id
        if q:
            flt["$or"] = [{"staff_name": {"$regex": q, "$options": "i"}},
                          {"employee_code": {"$regex": q, "$options": "i"}},
                          {"code": {"$regex": q, "$options": "i"}}]
        rows = await d.db.appraisals.find(flt, {"_id": 0}).sort([("created_at", -1)]).to_list(limit)
        mgr = {x["id"]: x.get("name") for x in await d.db.staff.find(
            {"id": {"$in": [r.get("manager_id") for r in rows if r.get("manager_id")]}},
            {"_id": 0, "id": 1, "name": 1}).to_list(2000)}
        depts = {x["id"]: x.get("name") for x in await d.db.departments.find(
            {"id": {"$in": [r.get("department_id") for r in rows if r.get("department_id")]}},
            {"_id": 0, "id": 1, "name": 1}).to_list(1000)}
        for r in rows:
            r["manager_name"] = mgr.get(r.get("manager_id"))
            r["department_name"] = depts.get(r.get("department_id"))
            r["status_label"] = STATUS_LABELS.get(r.get("status"), r.get("status"))
        return rows

    @router.get("/appraisals/summary")
    async def appraisal_summary(company_id: Optional[str] = None, cycle_id: Optional[str] = None,
                                user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES, "the appraisal dashboard")
        flt = await company_filter(d, user, company_id)
        if cycle_id:
            flt["cycle_id"] = cycle_id
        rows = await d.db.appraisals.find(flt, {
            "_id": 0, "status": 1, "final_rating": 1, "department_id": 1, "outcome": 1}).to_list(5000)
        by_status: dict = {}
        by_dept: dict = {}
        ratings = []
        outcomes: dict = {}
        for r in rows:
            by_status[r.get("status")] = by_status.get(r.get("status"), 0) + 1
            by_dept[r.get("department_id") or "unmapped"] = by_dept.get(r.get("department_id") or "unmapped", 0) + 1
            if r.get("final_rating") is not None:
                ratings.append(money(r["final_rating"]))
            otype = (r.get("outcome") or {}).get("outcome")
            if otype:
                outcomes[otype] = outcomes.get(otype, 0) + 1
        depts = {x["id"]: x.get("name") for x in await d.db.departments.find(
            {"id": {"$in": [k for k in by_dept if k != "unmapped"]}}, {"_id": 0, "id": 1, "name": 1}).to_list(500)}
        pending_mine = 0
        me = await d.db.staff.find_one({"user_id": user.get("id")}, {"_id": 0, "id": 1})
        if me:
            pending_mine = await d.db.appraisals.count_documents(
                {"staff_id": me["id"], "status": {"$in": ["self_appraisal", "employee_ack"]}})
        return {
            "total": len(rows), "by_status": by_status,
            "status_labels": STATUS_LABELS,
            "by_department": [{"department": depts.get(k, "Unmapped"), "count": v} for k, v in by_dept.items()],
            "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
            "outcomes": outcomes, "pending_with_me": pending_mine,
            "pending_approval": by_status.get("management_approval", 0),
        }

    # ---------------- Exports ----------------
    @router.get("/appraisals/export.xlsx")
    async def export_appraisals(company_id: Optional[str] = None, cycle_id: Optional[str] = None,
                                status: Optional[str] = None, q: Optional[str] = None,
                                user=Depends(d.user)):
        rows = await list_appraisals(company_id=company_id, cycle_id=cycle_id, status=status, q=q,
                                     limit=1000, user=user)
        return xlsx_response("appraisals.xlsx",
                             ["Code", "Employee", "Employee Code", "Cycle", "Department", "Manager",
                              "Self Rating", "Manager Rating", "Final Rating", "Outcome", "Status"],
                             [[r.get("code"), r.get("staff_name"), r.get("employee_code"), r.get("cycle_name"),
                               r.get("department_name"), r.get("manager_name"), r.get("self_rating_overall"),
                               r.get("manager_rating_overall"), r.get("final_rating"),
                               (r.get("outcome") or {}).get("outcome"), r.get("status_label")] for r in rows],
                             "Appraisals")

    @router.get("/appraisals/export.pdf")
    async def export_appraisals_pdf(company_id: Optional[str] = None, cycle_id: Optional[str] = None,
                                    status: Optional[str] = None, q: Optional[str] = None,
                                    user=Depends(d.user)):
        rows = await list_appraisals(company_id=company_id, cycle_id=cycle_id, status=status, q=q,
                                     limit=1000, user=user)
        return pdf_response("appraisals.pdf", "Performance & Appraisal",
                            ["Code", "Employee", "Cycle", "Department", "Manager Rating", "Final", "Outcome", "Status"],
                            [[r.get("code"), r.get("staff_name"), r.get("cycle_name"), r.get("department_name"),
                              r.get("manager_rating_overall"), r.get("final_rating"),
                              (r.get("outcome") or {}).get("outcome"), r.get("status_label")] for r in rows],
                            f"{len(rows)} appraisal(s)")

    @router.get("/appraisals/{appraisal_id}")
    async def get_appraisal(appraisal_id: str, user=Depends(d.user)):
        row = await _appraisal_or_404(appraisal_id)
        if not (await _is_owner(row, user) or await _is_manager_of(row, user)):
            require_roles(user, HR_READ_ROLES, "this appraisal")
            staff = await d.db.staff.find_one({"id": row["staff_id"]}, {"_id": 0})
            if staff:
                await assert_staff_access(d, user, staff)
        row["status_label"] = STATUS_LABELS.get(row.get("status"), row.get("status"))
        row["can"] = {
            "self": row.get("status") == "self_appraisal" and (await _is_owner(row, user)
                                                               or user.get("role") in MANAGEMENT_ROLES),
            "manager_review": row.get("status") == "manager_review" and (await _is_manager_of(row, user)
                                                                         or user.get("role") in HR_WRITE_ROLES),
            "hr_review": row.get("status") == "hr_review" and user.get("role") in HR_WRITE_ROLES,
            "approve": row.get("status") == "management_approval" and user.get("role") in MANAGEMENT_ROLES,
            "acknowledge": row.get("status") == "employee_ack" and await _is_owner(row, user),
        }
        return row

    @router.put("/appraisals/{appraisal_id}/self")
    async def save_self_appraisal(appraisal_id: str, body: SelfAppraisalIn, user=Depends(d.user)):
        row = await _appraisal_or_404(appraisal_id)
        if not await _is_owner(row, user):
            if user.get("role") not in MANAGEMENT_ROLES:
                raise HTTPException(403, "Only the employee can fill their own self-appraisal")
            await assert_record_scope(d, user, row)
        if row.get("status") != "self_appraisal":
            raise HTTPException(400, f"Self-appraisal is not open ({STATUS_LABELS.get(row.get('status'))})")
        by_kpi = {i.kpi_id: i for i in body.items if i.kpi_id}
        items = []
        for it in row.get("items", []):
            src = by_kpi.get(it.get("kpi_id"))
            if src:
                it = {**it, "achieved": src.achieved, "self_rating": src.self_rating,
                      "self_remarks": src.self_remarks, "evidence": src.evidence or it.get("evidence", [])}
            items.append(it)
        patch = {"items": items, "overall_remarks": body.overall_remarks,
                 "self_rating_overall": _weighted_rating(items, "self_rating"), "updated_at": now_iso()}
        if body.submit:
            missing = [i["name"] for i in items if i.get("self_rating") is None]
            if missing:
                raise HTTPException(400, f"Rate every KPI before submitting — pending: {', '.join(missing[:5])}")
            patch["status"] = "manager_review"
            patch["self_submitted_at"] = now_iso()
            patch["history"] = [*row.get("history", []), history_entry(user, "self_submitted", body.overall_remarks)]
            if row.get("manager_id"):
                await _notify_staff(row["manager_id"], f"{row.get('staff_name')} submitted their self-appraisal",
                                    "/hrms/appraisal", appraisal_id)
        await d.db.appraisals.update_one({"id": appraisal_id}, {"$set": patch})
        await audit(d, user, "appraisal", appraisal_id, "self_submitted" if body.submit else "self_saved",
                    row.get("company_id"), row, {**row, **patch}, body.overall_remarks)
        return {**row, **patch}

    @router.post("/appraisals/{appraisal_id}/manager-review")
    async def manager_review(appraisal_id: str, body: ReviewIn, user=Depends(d.user)):
        row = await _appraisal_or_404(appraisal_id)
        if not await _is_manager_of(row, user):
            if user.get("role") not in HR_WRITE_ROLES:
                raise HTTPException(403, "Only the reporting manager or HR can review this appraisal")
            await assert_record_scope(d, user, row)
        if row.get("status") != "manager_review":
            raise HTTPException(400, f"This appraisal is at: {STATUS_LABELS.get(row.get('status'))}")
        by_kpi = {i.kpi_id: i for i in body.items if i.kpi_id}
        items = [{**it, **({"manager_rating": by_kpi[it["kpi_id"]].manager_rating,
                            "manager_remarks": by_kpi[it["kpi_id"]].manager_remarks}
                           if it.get("kpi_id") in by_kpi else {})} for it in row.get("items", [])]
        missing = [i["name"] for i in items if i.get("manager_rating") is None]
        if missing:
            raise HTTPException(400, f"Rate every KPI — pending: {', '.join(missing[:5])}")
        patch = {"items": items, "manager_rating_overall": _weighted_rating(items, "manager_rating"),
                 "manager_remarks": body.remarks, "recommended_outcome": body.recommended_outcome,
                 "recommended_increment_pct": body.recommended_increment_pct,
                 "status": "hr_review", "manager_reviewed_at": now_iso(),
                 "history": [*row.get("history", []), history_entry(user, "manager_reviewed", body.remarks)]}
        await d.db.appraisals.update_one({"id": appraisal_id}, {"$set": patch})
        await _notify_role(row.get("company_id"), ["hr"], f"Appraisal {row.get('code')} is ready for HR review",
                           "/hrms/appraisal", appraisal_id)
        await audit(d, user, "appraisal", appraisal_id, "manager_reviewed", row.get("company_id"),
                    row, {**row, **patch}, body.remarks)
        return {**row, **patch}

    @router.post("/appraisals/{appraisal_id}/hr-review")
    async def hr_review(appraisal_id: str, body: RemarksIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "HR review of an appraisal")
        row = await _appraisal_or_404(appraisal_id)
        await assert_record_scope(d, user, row)
        if row.get("status") != "hr_review":
            raise HTTPException(400, f"This appraisal is at: {STATUS_LABELS.get(row.get('status'))}")
        patch = {"status": "management_approval", "hr_remarks": body.remarks, "hr_reviewed_at": now_iso(),
                 "history": [*row.get("history", []), history_entry(user, "hr_reviewed", body.remarks)]}
        await d.db.appraisals.update_one({"id": appraisal_id}, {"$set": patch})
        await _notify_role(row.get("company_id"), ["admin", "company_admin"],
                           f"Appraisal {row.get('code')} awaits management approval", "/hrms/appraisal", appraisal_id)
        await audit(d, user, "appraisal", appraisal_id, "hr_reviewed", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return {**row, **patch}

    @router.post("/appraisals/{appraisal_id}/approve")
    async def approve_appraisal(appraisal_id: str, body: OutcomeIn, user=Depends(d.user)):
        """Management approval — records the outcome and schedules the salary revision."""
        require_roles(user, MANAGEMENT_ROLES, "approving an appraisal")
        row = await _appraisal_or_404(appraisal_id)
        if row.get("status") != "management_approval":
            raise HTTPException(400, f"This appraisal is at: {STATUS_LABELS.get(row.get('status'))}")
        if body.outcome not in OUTCOMES:
            raise HTTPException(400, f"Outcome must be one of {', '.join(OUTCOMES)}")
        staff = await d.db.staff.find_one({"id": row["staff_id"]}, {"_id": 0})
        if not staff:
            raise HTTPException(404, "Employee record not found")
        await assert_staff_access(d, user, staff)
        current = money(staff.get("monthly_salary"))
        new_salary = None
        if body.outcome in ("increment", "promotion"):
            new_salary = money(body.new_monthly_salary) if body.new_monthly_salary else (
                current + money(body.increment_amount) if body.increment_amount
                else round(current * (1 + money(body.increment_pct) / 100), 2))
            if new_salary <= 0:
                raise HTTPException(400, "A revised salary, increment amount or increment % is required")
        if body.outcome in ("promotion", "designation_change") and not body.new_designation_id:
            raise HTTPException(400, "Select the new designation for a promotion / designation change")
        effective = body.effective_from or today_str()
        outcome = {**body.model_dump(), "effective_from": effective,
                   "previous_monthly_salary": current, "new_monthly_salary": new_salary}
        patch = {"status": "employee_ack", "outcome": outcome,
                 "final_rating": body.final_rating if body.final_rating is not None else row.get("manager_rating_overall"),
                 "approved_at": now_iso(), "approved_by": user.get("id"), "approved_by_name": user.get("name"),
                 "history": [*row.get("history", []), history_entry(user, "approved", body.remarks,
                                                                   {"outcome": body.outcome})]}
        revision_id = None
        if body.outcome in ("increment", "promotion", "designation_change"):
            revision_id = new_id()
            await d.db.salary_revisions.insert_one(stamp_create(user, {
                "id": revision_id, "company_id": row.get("company_id"), "staff_id": row["staff_id"],
                "staff_name": row.get("staff_name"), "appraisal_id": appraisal_id,
                "type": body.outcome, "previous_monthly_salary": current, "new_monthly_salary": new_salary,
                "previous_designation_id": staff.get("designation_id"),
                "new_designation_id": body.new_designation_id,
                "effective_from": effective, "bonus_amount": money(body.bonus_amount),
                "status": "pending", "remarks": body.remarks,
                "approved_by": user.get("id"), "approved_by_name": user.get("name"), "approved_at": now_iso(),
            }))
            patch["salary_revision_id"] = revision_id
            if effective <= today_str():
                await _apply_revision(revision_id, user)
        await d.db.appraisals.update_one({"id": appraisal_id}, {"$set": patch})
        # Increment / promotion letter from the company template
        letter = {"generated": False, "reason": "not_applicable"}
        if body.outcome in ("increment", "promotion"):
            kind = "increment" if body.outcome == "increment" else "promotion"
            fresh = await d.db.staff.find_one({"id": row["staff_id"]}, {"_id": 0})
            new_desig = await d.db.designations.find_one({"id": body.new_designation_id},
                                                         {"_id": 0, "name": 1}) if body.new_designation_id else None
            letter = await generate_letter(d, user, kind, fresh or staff, appraisal_id, {
                "previous_salary": current, "new_salary": new_salary or current,
                "increment_amount": (new_salary or current) - current,
                "increment_pct": round(((new_salary or current) - current) / current * 100, 2) if current else 0,
                "effective_from": effective, "new_designation": (new_desig or {}).get("name", ""),
                "final_rating": patch.get("final_rating") or "", "cycle_name": row.get("cycle_name", ""),
            })
            if letter.get("generated"):
                patch["letter_id"] = letter["letter_id"]
                await d.db.appraisals.update_one({"id": appraisal_id}, {"$set": {"letter_id": letter["letter_id"]}})
        await _notify_staff(row["staff_id"],
                            f"Your appraisal {row.get('code')} is approved — please acknowledge",
                            "/hrms/appraisal", appraisal_id)
        await audit(d, user, "appraisal", appraisal_id, "approved", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return {**row, **patch, "letter": letter, "salary_revision_id": revision_id}

    @router.post("/appraisals/{appraisal_id}/acknowledge")
    async def acknowledge(appraisal_id: str, body: RemarksIn = Body(default=RemarksIn(remarks="Acknowledged")),
                          user=Depends(d.user)):
        row = await _appraisal_or_404(appraisal_id)
        if not await _is_owner(row, user):
            raise HTTPException(403, "Only the employee can acknowledge their appraisal")
        if row.get("status") != "employee_ack":
            raise HTTPException(400, f"This appraisal is at: {STATUS_LABELS.get(row.get('status'))}")
        patch = {"status": "closed", "acknowledged_at": now_iso(), "employee_remarks": body.remarks,
                 "history": [*row.get("history", []), history_entry(user, "acknowledged", body.remarks)]}
        await d.db.appraisals.update_one({"id": appraisal_id}, {"$set": patch})
        await audit(d, user, "appraisal", appraisal_id, "acknowledged", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return {**row, **patch}

    @router.post("/appraisals/{appraisal_id}/reject")
    async def reject_appraisal(appraisal_id: str, body: RemarksIn, user=Depends(d.user)):
        """Send back with mandatory remarks — the employee can resubmit."""
        row = await _appraisal_or_404(appraisal_id)
        stage = row.get("status")
        allowed = ((stage == "manager_review" and (await _is_manager_of(row, user) or user.get("role") in HR_WRITE_ROLES))
                   or (stage == "hr_review" and user.get("role") in HR_WRITE_ROLES)
                   or (stage == "management_approval" and user.get("role") in MANAGEMENT_ROLES))
        if not allowed:
            raise HTTPException(403, "You cannot send back this appraisal at its current stage")
        if not await _is_manager_of(row, user):
            await assert_record_scope(d, user, row)
        back_to = {"manager_review": "self_appraisal", "hr_review": "manager_review",
                   "management_approval": "hr_review"}[stage]
        patch = {"status": back_to, "last_rejection_remarks": body.remarks,
                 "history": [*row.get("history", []), history_entry(user, f"sent_back_from_{stage}", body.remarks)]}
        await d.db.appraisals.update_one({"id": appraisal_id}, {"$set": patch})
        if back_to == "self_appraisal":
            await _notify_staff(row["staff_id"], f"Your appraisal was sent back: {body.remarks[:80]}",
                                "/hrms/appraisal", appraisal_id)
        await audit(d, user, "appraisal", appraisal_id, "sent_back", row.get("company_id"), row,
                    {**row, **patch}, body.remarks)
        return {**row, **patch}

    # ---------------- Salary revisions ----------------
    async def _apply_revision(revision_id: str, user: dict) -> bool:
        rev = await d.db.salary_revisions.find_one({"id": revision_id}, {"_id": 0})
        if not rev or rev.get("status") != "pending":
            return False
        staff = await d.db.staff.find_one({"id": rev["staff_id"]}, {"_id": 0})
        if not staff:
            return False
        patch: dict = {}
        if rev.get("new_monthly_salary"):
            patch["monthly_salary"] = money(rev["new_monthly_salary"])
            divisor = 30.0
            if money(staff.get("per_day_rate")):
                patch["per_day_rate"] = round(money(rev["new_monthly_salary"]) / divisor, 2)
        if rev.get("new_designation_id"):
            desig = await d.db.designations.find_one({"id": rev["new_designation_id"]}, {"_id": 0, "name": 1})
            patch["designation_id"] = rev["new_designation_id"]
            if desig:
                patch["designation"] = desig["name"]
        if patch:
            await d.db.staff.update_one({"id": rev["staff_id"]}, {"$set": patch})
        await d.db.salary_revisions.update_one(
            {"id": revision_id}, {"$set": {"status": "applied", "applied_at": now_iso(),
                                           "applied_patch": patch}})
        await audit(d, user, "salary_revision", revision_id, "applied", rev.get("company_id"), staff,
                    {**staff, **patch}, f"effective {rev.get('effective_from')}")
        await _notify_staff(rev["staff_id"],
                            f"Your revised salary is effective from {rev.get('effective_from')}",
                            "/hrms/appraisal", revision_id)
        return True

    d.apply_revision = _apply_revision  # used by the daily cron

    @router.get("/salary-revisions")
    async def list_revisions(company_id: Optional[str] = None, staff_id: Optional[str] = None,
                             status: Optional[str] = None, user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES, "salary revisions")
        flt = await company_filter(d, user, company_id)
        if staff_id:
            flt["staff_id"] = staff_id
        if status:
            flt["status"] = status
        return await d.db.salary_revisions.find(flt, {"_id": 0}).sort([("effective_from", -1)]).to_list(500)

    @router.post("/salary-revisions/apply-due")
    async def apply_due(company_id: Optional[str] = Query(None), user=Depends(d.user)):
        """Apply every approved revision whose effective date has arrived."""
        require_roles(user, HR_WRITE_ROLES, "applying salary revisions")
        flt = await company_filter(d, user, company_id)
        rows = await d.db.salary_revisions.find(
            {**flt, "status": "pending", "effective_from": {"$lte": today_str()}},
            {"_id": 0, "id": 1}).to_list(1000)
        applied = 0
        for r in rows:
            if await _apply_revision(r["id"], user):
                applied += 1
        return {"applied": applied, "due": len(rows)}
