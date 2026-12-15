"""Reporting hierarchy — primary, secondary, functional, department head,
escalation manager, temporary delegation, bulk mapping and change history.

The primary manager stays on the existing `staff.reports_to_id` field, so every
approval chain that already resolves "Direct Manager" keeps working unchanged.
"""
from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from .core import (D, HR_READ_ROLES, HR_WRITE_ROLES, assert_staff_access, audit, company_filter,
                   is_super, new_id, now_iso, pdf_response, require_roles, staff_company_id,
                   staff_scope_filter, today_str, xlsx_response)

MANAGER_FIELDS = {
    "reports_to_id": "Primary Reporting Manager",
    "secondary_reports_to_id": "Secondary Reporting Manager",
    "functional_reports_to_id": "Functional Reporting Manager",
    "escalation_staff_id": "Escalation Manager",
}


class ReportingIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    reports_to_id: Optional[str] = None
    secondary_reports_to_id: Optional[str] = None
    functional_reports_to_id: Optional[str] = None
    escalation_staff_id: Optional[str] = None
    effective_from: Optional[str] = None     # YYYY-MM-DD
    effective_to: Optional[str] = None
    reason: str = ""


class BulkReportingIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    staff_ids: List[str] = Field(min_length=1)
    reports_to_id: Optional[str] = None
    secondary_reports_to_id: Optional[str] = None
    functional_reports_to_id: Optional[str] = None
    escalation_staff_id: Optional[str] = None
    effective_from: Optional[str] = None
    reason: str = ""


class DelegationIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    delegate_to_staff_id: str
    delegate_from: str                       # YYYY-MM-DD
    delegate_to: str
    reason: str = ""


def mount(router: APIRouter, d: D) -> None:

    async def _staff_or_404(staff_id: str) -> dict:
        s = await d.db.staff.find_one({"id": staff_id}, {"_id": 0})
        if not s:
            raise HTTPException(404, "Employee not found")
        return s

    async def _validate_manager(user: dict, staff: dict, mgr_id: Optional[str], field: str) -> None:
        if not mgr_id:
            return
        if mgr_id == staff["id"]:
            raise HTTPException(400, f"An employee cannot be their own {MANAGER_FIELDS[field]}")
        mgr = await d.db.staff.find_one({"id": mgr_id}, {"_id": 0})
        if not mgr:
            raise HTTPException(404, f"{MANAGER_FIELDS[field]} not found")
        if mgr.get("exit_date"):
            raise HTTPException(400, f"{mgr.get('name')} has exited and cannot be a reporting manager")
        own = await staff_company_id(d, staff)
        other = await staff_company_id(d, mgr)
        if own and other and own != other:
            raise HTTPException(400, "A reporting manager must belong to the same company")
        await assert_staff_access(d, user, mgr)
        if field == "reports_to_id":
            seen, cur, hops = {staff["id"]}, mgr_id, 0
            while cur and hops < 50:
                if cur in seen:
                    raise HTTPException(400, "This mapping creates a circular reporting relationship")
                seen.add(cur)
                nxt = await d.db.staff.find_one({"id": cur}, {"_id": 0, "reports_to_id": 1})
                cur = (nxt or {}).get("reports_to_id")
                hops += 1

    async def _names(ids: List[Optional[str]]) -> Dict[str, dict]:
        ids = [i for i in {*ids} if i]
        if not ids:
            return {}
        rows = await d.db.staff.find({"id": {"$in": ids}},
                                     {"_id": 0, "id": 1, "name": 1, "employee_code": 1,
                                      "designation": 1, "exit_date": 1}).to_list(5000)
        return {r["id"]: r for r in rows}

    async def _history(staff_id: str, field: str, old: Optional[str], new: Optional[str],
                       user: dict, company_id: Optional[str], reason: str,
                       effective_from: Optional[str], effective_to: Optional[str]) -> None:
        await d.db.reporting_history.insert_one({
            "id": new_id(), "staff_id": staff_id, "company_id": company_id, "field": field,
            "field_label": MANAGER_FIELDS.get(field, field), "from_staff_id": old, "to_staff_id": new,
            "effective_from": effective_from or today_str(), "effective_to": effective_to,
            "reason": reason or "", "changed_by": user.get("id"), "changed_by_name": user.get("name"),
            "changed_at": now_iso(),
        })

    # ---------------- Employee list with their hierarchy ----------------
    @router.get("/reporting")
    async def list_reporting(company_id: Optional[str] = None, center_id: Optional[str] = None,
                             department_id: Optional[str] = None, q: Optional[str] = None,
                             unmapped: Optional[str] = None, include_exited: Optional[str] = None,
                             limit: int = Query(300, le=1000), user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES, "the reporting hierarchy")
        flt = await staff_scope_filter(d, user, company_id)
        if center_id:
            allowed = d.scoped_center_ids(user)
            if allowed is not None and center_id not in set(allowed):
                raise HTTPException(403, "This center is not mapped to you")
            flt["$and"] = [*(flt.get("$and") or []), {"center_id": center_id}]
        if department_id:
            flt["department_id"] = department_id
        if include_exited != "true":
            flt["$and"] = [*(flt.get("$and") or []),
                           {"$or": [{"exit_date": None}, {"exit_date": ""}, {"exit_date": {"$exists": False}}]}]
        if unmapped == "true":
            flt["$and"] = [*(flt.get("$and") or []),
                           {"$or": [{"reports_to_id": None}, {"reports_to_id": ""},
                                    {"reports_to_id": {"$exists": False}}]}]
        if q:
            flt["$and"] = [*(flt.get("$and") or []),
                           {"$or": [{"name": {"$regex": q, "$options": "i"}},
                                    {"employee_code": {"$regex": q, "$options": "i"}},
                                    {"designation": {"$regex": q, "$options": "i"}}]}]
        rows = await d.db.staff.find(flt, {
            "_id": 0, "id": 1, "name": 1, "employee_code": 1, "designation": 1, "department": 1,
            "department_id": 1, "center_id": 1, "exit_date": 1, "reports_to_id": 1,
            "secondary_reports_to_id": 1, "functional_reports_to_id": 1, "escalation_staff_id": 1,
            "reporting_effective_from": 1, "reporting_effective_to": 1, "delegate_to_staff_id": 1,
            "delegate_from": 1, "delegate_to": 1,
        }).sort([("name", 1)]).to_list(limit)
        people = await _names([r.get(f) for r in rows for f in MANAGER_FIELDS] +
                              [r.get("delegate_to_staff_id") for r in rows])
        dept_ids = list({r.get("department_id") for r in rows if r.get("department_id")})
        depts = {x["id"]: x for x in await d.db.departments.find(
            {"id": {"$in": dept_ids}}, {"_id": 0, "id": 1, "name": 1, "head_staff_id": 1}).to_list(2000)}
        heads = await _names([x.get("head_staff_id") for x in depts.values()])
        centers = {c["id"]: c.get("name") for c in await d.db.centers.find(
            {"id": {"$in": list({r.get("center_id") for r in rows if r.get("center_id")})}},
            {"_id": 0, "id": 1, "name": 1}).to_list(3000)}
        for r in rows:
            for f in MANAGER_FIELDS:
                r[f"{f}_name"] = (people.get(r.get(f)) or {}).get("name")
            dept = depts.get(r.get("department_id")) or {}
            r["department_name"] = dept.get("name") or r.get("department")
            r["department_head_id"] = dept.get("head_staff_id")
            r["department_head_name"] = (heads.get(dept.get("head_staff_id")) or {}).get("name")
            r["center_name"] = centers.get(r.get("center_id"))
            r["delegate_to_name"] = (people.get(r.get("delegate_to_staff_id")) or {}).get("name")
            r["delegation_active"] = bool(
                r.get("delegate_to_staff_id") and (r.get("delegate_from") or "9999") <= today_str()
                <= (r.get("delegate_to") or "0000"))
        return rows

    @router.get("/reporting/summary")
    async def reporting_summary(company_id: Optional[str] = None, user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES, "the reporting hierarchy")
        rows = await list_reporting(company_id=company_id, limit=1000, user=user)
        return {
            "employees": len(rows),
            "mapped": len([r for r in rows if r.get("reports_to_id")]),
            "unmapped": len([r for r in rows if not r.get("reports_to_id")]),
            "with_secondary": len([r for r in rows if r.get("secondary_reports_to_id")]),
            "delegations_active": len([r for r in rows if r.get("delegation_active")]),
            "managers": len({r["reports_to_id"] for r in rows if r.get("reports_to_id")}),
        }

    @router.get("/reporting/options")
    async def manager_options(company_id: Optional[str] = None, q: Optional[str] = None,
                              user=Depends(d.user)):
        """Employees the caller may pick as a manager (same company + center scope)."""
        require_roles(user, HR_READ_ROLES, "the reporting hierarchy")
        flt = await staff_scope_filter(d, user, company_id)
        flt["$and"] = [*(flt.get("$and") or []),
                       {"$or": [{"exit_date": None}, {"exit_date": ""}, {"exit_date": {"$exists": False}}]}]
        if q:
            flt["$and"].append({"$or": [{"name": {"$regex": q, "$options": "i"}},
                                        {"employee_code": {"$regex": q, "$options": "i"}}]})
        rows = await d.db.staff.find(flt, {"_id": 0, "id": 1, "name": 1, "employee_code": 1,
                                           "designation": 1, "department": 1, "center_id": 1}
                                     ).sort([("name", 1)]).to_list(1000)
        return rows

    # ---------------- Mapping ----------------
    @router.put("/reporting/{staff_id}")
    async def set_reporting(staff_id: str, body: ReportingIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "changing a reporting manager")
        staff = await _staff_or_404(staff_id)
        await assert_staff_access(d, user, staff)
        cid = await staff_company_id(d, staff)
        patch: dict = {}
        for field in MANAGER_FIELDS:
            value = getattr(body, field)
            await _validate_manager(user, staff, value, field)
            if (staff.get(field) or None) != (value or None):
                patch[field] = value or None
                await _history(staff_id, field, staff.get(field), value, user, cid, body.reason,
                               body.effective_from, body.effective_to)
        patch["reporting_effective_from"] = body.effective_from or staff.get("reporting_effective_from") or today_str()
        patch["reporting_effective_to"] = body.effective_to
        patch["updated_at"] = now_iso()
        patch["updated_by"] = user.get("id")
        await d.db.staff.update_one({"id": staff_id}, {"$set": patch})
        await audit(d, user, "reporting", staff_id, "updated", cid, staff, {**staff, **patch}, body.reason)
        for field, value in patch.items():
            if field in MANAGER_FIELDS and value:
                mgr = await d.db.staff.find_one({"id": value}, {"_id": 0, "user_id": 1})
                if mgr and mgr.get("user_id"):
                    await d.notify([mgr["user_id"]],
                                   f"{staff.get('name')} now reports to you ({MANAGER_FIELDS[field]})",
                                   "info", staff_id, "/hrms/reporting")
        if staff.get("user_id"):
            await d.notify([staff["user_id"]], "Your reporting manager has been updated",
                           "info", staff_id, "/hrms/reporting")
        return {**staff, **patch}

    @router.post("/reporting/bulk")
    async def bulk_reporting(body: BulkReportingIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "bulk reporting mapping")
        done, failed = 0, []
        for sid in body.staff_ids:
            try:
                staff = await _staff_or_404(sid)
                await assert_staff_access(d, user, staff)
                cid = await staff_company_id(d, staff)
                patch: dict = {}
                for field in MANAGER_FIELDS:
                    value = getattr(body, field)
                    if value is None:
                        continue
                    await _validate_manager(user, staff, value, field)
                    if (staff.get(field) or None) != value:
                        patch[field] = value
                        await _history(sid, field, staff.get(field), value, user, cid,
                                       body.reason or "Bulk mapping", body.effective_from, None)
                if patch:
                    patch["reporting_effective_from"] = body.effective_from or today_str()
                    patch["updated_at"] = now_iso()
                    patch["updated_by"] = user.get("id")
                    await d.db.staff.update_one({"id": sid}, {"$set": patch})
                    await audit(d, user, "reporting", sid, "bulk_updated", cid, staff,
                                {**staff, **patch}, body.reason or "Bulk mapping")
                done += 1
            except HTTPException as e:
                failed.append({"staff_id": sid, "error": e.detail})
        return {"updated": done, "failed": failed}

    @router.get("/reporting/{staff_id}/history")
    async def reporting_history(staff_id: str, user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES, "the reporting history")
        staff = await _staff_or_404(staff_id)
        await assert_staff_access(d, user, staff)
        rows = await d.db.reporting_history.find({"staff_id": staff_id}, {"_id": 0}).sort(
            [("changed_at", -1)]).to_list(300)
        people = await _names([r.get("from_staff_id") for r in rows] + [r.get("to_staff_id") for r in rows])
        for r in rows:
            r["from_name"] = (people.get(r.get("from_staff_id")) or {}).get("name")
            r["to_name"] = (people.get(r.get("to_staff_id")) or {}).get("name")
        return rows

    # ---------------- Temporary delegation ----------------
    @router.post("/reporting/{staff_id}/delegate")
    async def set_delegation(staff_id: str, body: DelegationIn, user=Depends(d.user)):
        """A manager hands their approvals to someone else for a date range."""
        require_roles(user, HR_WRITE_ROLES, "delegating a reporting manager")
        staff = await _staff_or_404(staff_id)
        await assert_staff_access(d, user, staff)
        if body.delegate_to_staff_id == staff_id:
            raise HTTPException(400, "A manager cannot delegate to themselves")
        if body.delegate_to < body.delegate_from:
            raise HTTPException(400, "The delegation end date cannot be before the start date")
        await _validate_manager(user, staff, body.delegate_to_staff_id, "reports_to_id")
        cid = await staff_company_id(d, staff)
        patch = {"delegate_to_staff_id": body.delegate_to_staff_id, "delegate_from": body.delegate_from,
                 "delegate_to": body.delegate_to, "delegate_reason": body.reason, "updated_at": now_iso()}
        await d.db.staff.update_one({"id": staff_id}, {"$set": patch})
        await audit(d, user, "reporting", staff_id, "delegated", cid, staff, {**staff, **patch}, body.reason)
        delegate = await d.db.staff.find_one({"id": body.delegate_to_staff_id}, {"_id": 0, "user_id": 1, "name": 1})
        if delegate and delegate.get("user_id"):
            await d.notify([delegate["user_id"]],
                           f"You are covering {staff.get('name')}'s approvals from {body.delegate_from} to {body.delegate_to}",
                           "info", staff_id, "/hrms/reporting")
        return {**staff, **patch}

    @router.delete("/reporting/{staff_id}/delegate")
    async def clear_delegation(staff_id: str, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "delegating a reporting manager")
        staff = await _staff_or_404(staff_id)
        await assert_staff_access(d, user, staff)
        await d.db.staff.update_one({"id": staff_id}, {"$unset": {
            "delegate_to_staff_id": "", "delegate_from": "", "delegate_to": "", "delegate_reason": ""}})
        await audit(d, user, "reporting", staff_id, "delegation_cleared",
                    await staff_company_id(d, staff), staff, None)
        return {"cleared": True}

    # ---------------- Team / hierarchy ----------------
    async def _descendants(root_ids: List[str], depth: int = 6) -> List[dict]:
        out, frontier, seen = [], list(root_ids), set(root_ids)
        for level in range(depth):
            if not frontier:
                break
            rows = await d.db.staff.find(
                {"$or": [{"reports_to_id": {"$in": frontier}},
                         {"secondary_reports_to_id": {"$in": frontier}},
                         {"functional_reports_to_id": {"$in": frontier}}],
                 "$and": [{"$or": [{"exit_date": None}, {"exit_date": ""}, {"exit_date": {"$exists": False}}]}]},
                {"_id": 0, "id": 1, "name": 1, "employee_code": 1, "designation": 1, "department": 1,
                 "center_id": 1, "reports_to_id": 1, "secondary_reports_to_id": 1,
                 "functional_reports_to_id": 1, "user_id": 1}).to_list(5000)
            nxt = []
            for r in rows:
                if r["id"] in seen:
                    continue
                seen.add(r["id"])
                r["level"] = level + 1
                out.append(r)
                nxt.append(r["id"])
            frontier = nxt
        return out

    @router.get("/reporting/team")
    async def my_team(staff_id: Optional[str] = None, user=Depends(d.user)):
        """The employees inside the caller's authorized reporting hierarchy."""
        root = None
        if staff_id:
            require_roles(user, HR_READ_ROLES, "another employee's team")
            root = await _staff_or_404(staff_id)
            await assert_staff_access(d, user, root)
        else:
            root = await d.db.staff.find_one({"user_id": user.get("id")}, {"_id": 0})
            if not root:
                return {"root": None, "team": [], "delegated_for": []}
        team = await _descendants([root["id"]])
        delegated = await d.db.staff.find(
            {"delegate_to_staff_id": root["id"], "delegate_from": {"$lte": today_str()},
             "delegate_to": {"$gte": today_str()}},
            {"_id": 0, "id": 1, "name": 1}).to_list(100)
        extra = await _descendants([x["id"] for x in delegated]) if delegated else []
        return {
            "root": {"id": root["id"], "name": root.get("name"), "employee_code": root.get("employee_code"),
                     "designation": root.get("designation")},
            "team": team, "delegated_for": delegated, "delegated_team": extra,
        }

    @router.get("/reporting/chart")
    async def reporting_chart(company_id: Optional[str] = None, root_staff_id: Optional[str] = None,
                              user=Depends(d.user)):
        """Nested reporting tree for the company (or below one employee)."""
        require_roles(user, HR_READ_ROLES, "the reporting chart")
        flt = await staff_scope_filter(d, user, company_id)
        flt["$and"] = [*(flt.get("$and") or []),
                       {"$or": [{"exit_date": None}, {"exit_date": ""}, {"exit_date": {"$exists": False}}]}]
        rows = await d.db.staff.find(flt, {"_id": 0, "id": 1, "name": 1, "employee_code": 1,
                                           "designation": 1, "department": 1, "reports_to_id": 1}
                                     ).sort([("name", 1)]).to_list(3000)
        nodes = {r["id"]: {**r, "children": []} for r in rows}
        roots = []
        for r in rows:
            parent = nodes.get(r.get("reports_to_id"))
            (parent["children"] if parent else roots).append(nodes[r["id"]])
        if root_staff_id:
            return {"roots": [nodes[root_staff_id]] if root_staff_id in nodes else []}
        return {"roots": roots, "count": len(rows)}

    # ---------------- Exports ----------------
    @router.get("/reporting/export.xlsx")
    async def export_reporting(company_id: Optional[str] = None, user=Depends(d.user)):
        rows = await list_reporting(company_id=company_id, limit=1000, user=user)
        return xlsx_response("reporting-hierarchy.xlsx",
                             ["Employee Code", "Employee", "Designation", "Department", "Center",
                              "Primary Manager", "Secondary Manager", "Functional Manager",
                              "Department Head", "Escalation Manager", "Effective From"],
                             [[r.get("employee_code"), r.get("name"), r.get("designation"),
                               r.get("department_name"), r.get("center_name"), r.get("reports_to_id_name"),
                               r.get("secondary_reports_to_id_name"), r.get("functional_reports_to_id_name"),
                               r.get("department_head_name"), r.get("escalation_staff_id_name"),
                               r.get("reporting_effective_from")] for r in rows], "Reporting")

    @router.get("/reporting/export.pdf")
    async def export_reporting_pdf(company_id: Optional[str] = None, user=Depends(d.user)):
        rows = await list_reporting(company_id=company_id, limit=1000, user=user)
        return pdf_response("reporting-hierarchy.pdf", "Reporting Hierarchy",
                            ["Code", "Employee", "Designation", "Department", "Primary Manager",
                             "Secondary", "Escalation"],
                            [[r.get("employee_code"), r.get("name"), r.get("designation"),
                              r.get("department_name"), r.get("reports_to_id_name"),
                              r.get("secondary_reports_to_id_name"), r.get("escalation_staff_id_name")]
                             for r in rows], f"{len(rows)} employee(s)")
