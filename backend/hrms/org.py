"""Department Master, Designation Master and the organisation chart.

Both masters are company-scoped. An employee keeps its existing free-text
`department` / `designation` on the staff record (so old data stays readable)
and gains `department_id` / `designation_id` pointing at these masters.
"""
from __future__ import annotations

import re

from typing import List, Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from .core import (D, HR_READ_ROLES, HR_WRITE_ROLES, assert_staff_access, audit, company_filter,
                   is_super, next_code,
                   parse_table_upload, pdf_response, require_roles, resolve_company, stamp_create,
                   stamp_update, staff_scope_filter, xlsx_response)


class DepartmentIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str = Field(min_length=2)
    company_id: Optional[str] = None
    parent_department_id: Optional[str] = None
    head_staff_id: Optional[str] = None
    description: str = ""
    active: bool = True


class DesignationIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str = Field(min_length=2)
    company_id: Optional[str] = None
    department_id: Optional[str] = None
    grade: str = ""
    level: int = Field(default=1, ge=1, le=20)
    reports_to_designation_id: Optional[str] = None
    responsibilities: str = ""
    active: bool = True


class ReassignIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    to_id: Optional[str] = None       # move employees here (None → clear the mapping)
    deactivate: bool = True           # deactivate the emptied master afterwards
    remarks: str = ""


async def _staff_counts(d: D, field: str, ids: List[str], company_id: Optional[str]) -> dict:
    """Active employees per department / designation id."""
    if not ids:
        return {}
    match: dict = {field: {"$in": ids}, "$or": [{"exit_date": None}, {"exit_date": ""},
                                                {"exit_date": {"$exists": False}}]}
    rows = await d.db.staff.aggregate([
        {"$match": match}, {"$group": {"_id": f"${field}", "n": {"$sum": 1}}}]).to_list(5000)
    return {r["_id"]: r["n"] for r in rows}


def _norm(name: str) -> str:
    return " ".join((name or "").split()).strip()


async def _assert_head_in_scope(d: D, user: dict, head_staff_id: Optional[str]) -> None:
    """A department head must be an employee the caller can already see."""
    if not head_staff_id:
        return
    staff = await d.db.staff.find_one({"id": head_staff_id}, {"_id": 0, "id": 1})
    if not staff:
        raise HTTPException(404, "Department head not found")
    await assert_staff_access(d, user, staff)


def mount(router: APIRouter, d: D) -> None:

    # ---------------- Department Master ----------------
    @router.get("/departments")
    async def list_departments(company_id: Optional[str] = None, q: Optional[str] = None,
                               active: Optional[str] = None, user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES, "the Department Master")
        flt = await company_filter(d, user, company_id)
        if active in ("true", "false"):
            flt["active"] = active == "true"
        if q:
            flt["$or"] = [{"name": {"$regex": q, "$options": "i"}},
                          {"code": {"$regex": q, "$options": "i"}}]
        rows = await d.db.departments.find(flt, {"_id": 0}).sort([("name", 1)]).to_list(2000)
        ids = [r["id"] for r in rows]
        counts = await _staff_counts(d, "department_id", ids, company_id)
        desig = await d.db.designations.aggregate([
            {"$match": {"department_id": {"$in": ids}}},
            {"$group": {"_id": "$department_id", "n": {"$sum": 1}}}]).to_list(5000)
        dmap = {r["_id"]: r["n"] for r in desig}
        heads = {s["id"]: s.get("name") for s in await d.db.staff.find(
            {"id": {"$in": [r["head_staff_id"] for r in rows if r.get("head_staff_id")]}},
            {"_id": 0, "id": 1, "name": 1}).to_list(2000)}
        companies = {c["id"]: c.get("name") for c in await d.db.companies.find(
            {"id": {"$in": list({r.get("company_id") for r in rows if r.get("company_id")})}},
            {"_id": 0, "id": 1, "name": 1}).to_list(2000)}
        by_id = {r["id"]: r for r in rows}
        for r in rows:
            r["employee_count"] = counts.get(r["id"], 0)
            r["designation_count"] = dmap.get(r["id"], 0)
            r["head_name"] = heads.get(r.get("head_staff_id"))
            r["company_name"] = companies.get(r.get("company_id"))
            parent = by_id.get(r.get("parent_department_id"))
            r["parent_name"] = parent.get("name") if parent else None
        return rows

    @router.post("/departments")
    async def create_department(body: DepartmentIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "creating a department")
        cid = await resolve_company(d, user, body.company_id)
        name = _norm(body.name)
        if await d.db.departments.find_one({"company_id": cid, "name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}}):
            raise HTTPException(409, "A department with this name already exists for the company")
        if body.parent_department_id:
            parent = await d.db.departments.find_one({"id": body.parent_department_id}, {"_id": 0, "company_id": 1})
            if not parent or parent.get("company_id") != cid:
                raise HTTPException(400, "Parent department must belong to the same company")
        await _assert_head_in_scope(d, user, body.head_staff_id)
        doc = stamp_create(user, {
            "code": await next_code(d, "DEPT", cid), "name": name, "company_id": cid,
            "parent_department_id": body.parent_department_id, "head_staff_id": body.head_staff_id,
            "description": body.description, "active": body.active,
        })
        await d.db.departments.insert_one(doc)
        await audit(d, user, "department", doc["id"], "created", cid, None, doc)
        doc.pop("_id", None)
        return doc

    @router.put("/departments/{dept_id}")
    async def update_department(dept_id: str, body: DepartmentIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "editing a department")
        existing = await d.db.departments.find_one({"id": dept_id}, {"_id": 0})
        if not existing:
            raise HTTPException(404, "Department not found")
        cid = await resolve_company(d, user, existing.get("company_id"))
        name = _norm(body.name)
        clash = await d.db.departments.find_one({
            "company_id": cid, "id": {"$ne": dept_id},
            "name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}})
        if clash:
            raise HTTPException(409, "Another department already uses this name")
        if body.parent_department_id == dept_id:
            raise HTTPException(400, "A department cannot be its own parent")
        if body.parent_department_id:
            seen, cur = {dept_id}, body.parent_department_id
            while cur:
                if cur in seen:
                    raise HTTPException(400, "This parent creates a circular department structure")
                seen.add(cur)
                nxt = await d.db.departments.find_one({"id": cur}, {"_id": 0, "parent_department_id": 1})
                cur = (nxt or {}).get("parent_department_id")
        await _assert_head_in_scope(d, user, body.head_staff_id)
        patch = stamp_update(user, {
            "name": name, "parent_department_id": body.parent_department_id,
            "head_staff_id": body.head_staff_id, "description": body.description, "active": body.active})
        await d.db.departments.update_one({"id": dept_id}, {"$set": patch})
        await audit(d, user, "department", dept_id, "updated", cid, existing, {**existing, **patch})
        if existing.get("active") and not body.active:
            await d.db.staff.update_many({"department_id": dept_id}, {"$set": {"department_inactive": True}})
        elif body.active and not existing.get("active"):
            await d.db.staff.update_many({"department_id": dept_id}, {"$unset": {"department_inactive": ""}})
        return {**existing, **patch}

    @router.post("/departments/{dept_id}/reassign")
    async def reassign_department(dept_id: str, body: ReassignIn, user=Depends(d.user)):
        """Move every employee of a department to another one, then deactivate it."""
        require_roles(user, HR_WRITE_ROLES, "reassigning a department")
        existing = await d.db.departments.find_one({"id": dept_id}, {"_id": 0})
        if not existing:
            raise HTTPException(404, "Department not found")
        cid = await resolve_company(d, user, existing.get("company_id"))
        target = None
        if body.to_id:
            target = await d.db.departments.find_one({"id": body.to_id}, {"_id": 0})
            if not target or target.get("company_id") != cid:
                raise HTTPException(400, "The target department must belong to the same company")
        res = await d.db.staff.update_many(
            {"department_id": dept_id},
            {"$set": {"department_id": body.to_id, "department": (target or {}).get("name", "")}})
        await d.db.designations.update_many({"department_id": dept_id}, {"$set": {"department_id": body.to_id}})
        if body.deactivate:
            await d.db.departments.update_one({"id": dept_id}, {"$set": stamp_update(user, {"active": False})})
        await audit(d, user, "department", dept_id, "reassigned", cid, existing,
                    {**existing, "active": not body.deactivate},
                    body.remarks or f"{res.modified_count} employees moved to {(target or {}).get('name', 'no department')}")
        return {"moved": res.modified_count, "deactivated": body.deactivate}

    @router.delete("/departments/{dept_id}")
    async def delete_department(dept_id: str, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "deleting a department")
        existing = await d.db.departments.find_one({"id": dept_id}, {"_id": 0})
        if not existing:
            raise HTTPException(404, "Department not found")
        await resolve_company(d, user, existing.get("company_id"))
        emp = await d.db.staff.count_documents({"department_id": dept_id})
        des = await d.db.designations.count_documents({"department_id": dept_id})
        child = await d.db.departments.count_documents({"parent_department_id": dept_id})
        if emp or des or child:
            raise HTTPException(409, f"In use — {emp} employee(s), {des} designation(s) and {child} sub-department(s) "
                                     "are linked. Reassign them or deactivate the department instead.")
        await d.db.departments.delete_one({"id": dept_id})
        await audit(d, user, "department", dept_id, "deleted", existing.get("company_id"), existing, None)
        return {"deleted": True}

    # ---------------- Designation Master ----------------
    @router.get("/designations")
    async def list_designations(company_id: Optional[str] = None, department_id: Optional[str] = None,
                                q: Optional[str] = None, active: Optional[str] = None,
                                user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES, "the Designation Master")
        flt = await company_filter(d, user, company_id)
        if department_id:
            flt["department_id"] = department_id
        if active in ("true", "false"):
            flt["active"] = active == "true"
        if q:
            flt["$or"] = [{"name": {"$regex": q, "$options": "i"}},
                          {"code": {"$regex": q, "$options": "i"}},
                          {"grade": {"$regex": q, "$options": "i"}}]
        rows = await d.db.designations.find(flt, {"_id": 0}).sort([("level", 1), ("name", 1)]).to_list(3000)
        counts = await _staff_counts(d, "designation_id", [r["id"] for r in rows], company_id)
        depts = {x["id"]: x.get("name") for x in await d.db.departments.find(
            {"id": {"$in": list({r.get("department_id") for r in rows if r.get("department_id")})}},
            {"_id": 0, "id": 1, "name": 1}).to_list(2000)}
        by_id = {r["id"]: r for r in rows}
        for r in rows:
            r["employee_count"] = counts.get(r["id"], 0)
            r["department_name"] = depts.get(r.get("department_id"))
            parent = by_id.get(r.get("reports_to_designation_id"))
            r["reports_to_name"] = parent.get("name") if parent else None
        return rows

    @router.post("/designations")
    async def create_designation(body: DesignationIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "creating a designation")
        cid = await resolve_company(d, user, body.company_id)
        name = _norm(body.name)
        if await d.db.designations.find_one({
                "company_id": cid, "department_id": body.department_id,
                "name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}}):
            raise HTTPException(409, "This designation already exists in the selected department")
        if body.department_id:
            dept = await d.db.departments.find_one({"id": body.department_id}, {"_id": 0, "company_id": 1})
            if not dept or dept.get("company_id") != cid:
                raise HTTPException(400, "The department must belong to the same company")
        doc = stamp_create(user, {
            "code": await next_code(d, "DESG", cid), "name": name, "company_id": cid,
            "department_id": body.department_id, "grade": body.grade, "level": body.level,
            "reports_to_designation_id": body.reports_to_designation_id,
            "responsibilities": body.responsibilities, "active": body.active,
        })
        await d.db.designations.insert_one(doc)
        await audit(d, user, "designation", doc["id"], "created", cid, None, doc)
        doc.pop("_id", None)
        return doc

    @router.put("/designations/{desig_id}")
    async def update_designation(desig_id: str, body: DesignationIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "editing a designation")
        existing = await d.db.designations.find_one({"id": desig_id}, {"_id": 0})
        if not existing:
            raise HTTPException(404, "Designation not found")
        cid = await resolve_company(d, user, existing.get("company_id"))
        name = _norm(body.name)
        clash = await d.db.designations.find_one({
            "company_id": cid, "department_id": body.department_id, "id": {"$ne": desig_id},
            "name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}})
        if clash:
            raise HTTPException(409, "Another designation in this department already uses this name")
        if body.reports_to_designation_id == desig_id:
            raise HTTPException(400, "A designation cannot report to itself")
        patch = stamp_update(user, {
            "name": name, "department_id": body.department_id, "grade": body.grade,
            "level": body.level, "reports_to_designation_id": body.reports_to_designation_id,
            "responsibilities": body.responsibilities, "active": body.active})
        await d.db.designations.update_one({"id": desig_id}, {"$set": patch})
        await audit(d, user, "designation", desig_id, "updated", cid, existing, {**existing, **patch})
        return {**existing, **patch}

    @router.post("/designations/{desig_id}/reassign")
    async def reassign_designation(desig_id: str, body: ReassignIn, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "reassigning a designation")
        existing = await d.db.designations.find_one({"id": desig_id}, {"_id": 0})
        if not existing:
            raise HTTPException(404, "Designation not found")
        cid = await resolve_company(d, user, existing.get("company_id"))
        target = None
        if body.to_id:
            target = await d.db.designations.find_one({"id": body.to_id}, {"_id": 0})
            if not target or target.get("company_id") != cid:
                raise HTTPException(400, "The target designation must belong to the same company")
        res = await d.db.staff.update_many(
            {"designation_id": desig_id},
            {"$set": {"designation_id": body.to_id, "designation": (target or {}).get("name", "")}})
        if body.deactivate:
            await d.db.designations.update_one({"id": desig_id}, {"$set": stamp_update(user, {"active": False})})
        await audit(d, user, "designation", desig_id, "reassigned", cid, existing, None,
                    body.remarks or f"{res.modified_count} employees moved to {(target or {}).get('name', 'no designation')}")
        return {"moved": res.modified_count, "deactivated": body.deactivate}

    @router.delete("/designations/{desig_id}")
    async def delete_designation(desig_id: str, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "deleting a designation")
        existing = await d.db.designations.find_one({"id": desig_id}, {"_id": 0})
        if not existing:
            raise HTTPException(404, "Designation not found")
        await resolve_company(d, user, existing.get("company_id"))
        emp = await d.db.staff.count_documents({"designation_id": desig_id})
        if emp:
            raise HTTPException(409, f"In use — {emp} employee(s) hold this designation. "
                                     "Reassign them or deactivate the designation instead.")
        await d.db.designations.delete_one({"id": desig_id})
        await audit(d, user, "designation", desig_id, "deleted", existing.get("company_id"), existing, None)
        return {"deleted": True}

    # ---------------- Organisation chart & summary ----------------
    @router.get("/org-summary")
    async def org_summary(company_id: Optional[str] = None, user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES, "the organisation structure")
        flt = await company_filter(d, user, company_id)
        depts = await d.db.departments.find(flt, {"_id": 0, "id": 1, "active": 1}).to_list(3000)
        desigs = await d.db.designations.find(flt, {"_id": 0, "id": 1, "active": 1}).to_list(5000)
        sflt = await staff_scope_filter(d, user, company_id)
        active_only = {"$and": [*(sflt.get("$and") or []),
                                {"$or": [{"exit_date": None}, {"exit_date": ""}, {"exit_date": {"$exists": False}}]}],
                       **{k: v for k, v in sflt.items() if k != "$and"}}
        total = await d.db.staff.count_documents(active_only)
        no_dept = await d.db.staff.count_documents({**active_only, "$and": [*(active_only.get("$and") or []), {"$or": [
            {"department_id": None}, {"department_id": ""}, {"department_id": {"$exists": False}}]}]})
        no_desig = await d.db.staff.count_documents({**active_only, "$and": [*(active_only.get("$and") or []), {"$or": [
            {"designation_id": None}, {"designation_id": ""}, {"designation_id": {"$exists": False}}]}]})
        return {
            "departments": len(depts), "departments_active": len([x for x in depts if x.get("active", True)]),
            "designations": len(desigs), "designations_active": len([x for x in desigs if x.get("active", True)]),
            "employees": total, "unmapped_department": no_dept, "unmapped_designation": no_desig,
        }

    @router.get("/org-chart")
    async def org_chart(company_id: Optional[str] = None, user=Depends(d.user)):
        """Department tree with designations and head-count on every node."""
        require_roles(user, HR_READ_ROLES, "the organisation chart")
        flt = await company_filter(d, user, company_id)
        depts = await d.db.departments.find(flt, {"_id": 0}).sort([("name", 1)]).to_list(2000)
        desigs = await d.db.designations.find(flt, {"_id": 0}).sort([("level", 1), ("name", 1)]).to_list(5000)
        counts = await _staff_counts(d, "department_id", [x["id"] for x in depts], company_id)
        dcounts = await _staff_counts(d, "designation_id", [x["id"] for x in desigs], company_id)
        heads = {s["id"]: s.get("name") for s in await d.db.staff.find(
            {"id": {"$in": [x["head_staff_id"] for x in depts if x.get("head_staff_id")]}},
            {"_id": 0, "id": 1, "name": 1}).to_list(2000)}
        nodes = {}
        for x in depts:
            nodes[x["id"]] = {
                "id": x["id"], "code": x.get("code"), "name": x["name"], "active": x.get("active", True),
                "head_name": heads.get(x.get("head_staff_id")), "employee_count": counts.get(x["id"], 0),
                "designations": [], "children": [],
            }
        for x in desigs:
            node = nodes.get(x.get("department_id"))
            if node:
                node["designations"].append({"id": x["id"], "name": x["name"], "grade": x.get("grade"),
                                             "level": x.get("level"), "active": x.get("active", True),
                                             "employee_count": dcounts.get(x["id"], 0)})
        roots = []
        for x in depts:
            parent = nodes.get(x.get("parent_department_id"))
            (parent["children"] if parent else roots).append(nodes[x["id"]])
        unassigned = [{"id": x["id"], "name": x["name"], "grade": x.get("grade"), "level": x.get("level"),
                       "active": x.get("active", True), "employee_count": dcounts.get(x["id"], 0)}
                      for x in desigs if not x.get("department_id")]
        return {"roots": roots, "designations_without_department": unassigned}

    # ---------------- Excel / PDF / import ----------------
    @router.get("/departments/export.xlsx")
    async def export_departments(company_id: Optional[str] = None, user=Depends(d.user)):
        rows = await list_departments(company_id=company_id, user=user)
        return xlsx_response("departments.xlsx",
                             ["Code", "Department", "Company", "Parent", "Head", "Employees",
                              "Designations", "Status", "Description"],
                             [[r.get("code"), r.get("name"), r.get("company_name"), r.get("parent_name"),
                               r.get("head_name"), r.get("employee_count"), r.get("designation_count"),
                               "Active" if r.get("active", True) else "Inactive", r.get("description")]
                              for r in rows], "Departments")

    @router.get("/departments/export.pdf")
    async def export_departments_pdf(company_id: Optional[str] = None, user=Depends(d.user)):
        rows = await list_departments(company_id=company_id, user=user)
        return pdf_response("departments.pdf", "Department Master",
                            ["Code", "Department", "Parent", "Head", "Employees", "Designations", "Status"],
                            [[r.get("code"), r.get("name"), r.get("parent_name"), r.get("head_name"),
                              r.get("employee_count"), r.get("designation_count"),
                              "Active" if r.get("active", True) else "Inactive"] for r in rows],
                            f"{len(rows)} department(s)")

    @router.get("/designations/export.xlsx")
    async def export_designations(company_id: Optional[str] = None, user=Depends(d.user)):
        rows = await list_designations(company_id=company_id, user=user)
        return xlsx_response("designations.xlsx",
                             ["Code", "Designation", "Department", "Grade", "Level", "Reports To",
                              "Employees", "Status", "Responsibilities"],
                             [[r.get("code"), r.get("name"), r.get("department_name"), r.get("grade"),
                               r.get("level"), r.get("reports_to_name"), r.get("employee_count"),
                               "Active" if r.get("active", True) else "Inactive", r.get("responsibilities")]
                              for r in rows], "Designations")

    @router.get("/designations/export.pdf")
    async def export_designations_pdf(company_id: Optional[str] = None, user=Depends(d.user)):
        rows = await list_designations(company_id=company_id, user=user)
        return pdf_response("designations.pdf", "Designation Master",
                            ["Code", "Designation", "Department", "Grade", "Level", "Employees", "Status"],
                            [[r.get("code"), r.get("name"), r.get("department_name"), r.get("grade"),
                              r.get("level"), r.get("employee_count"),
                              "Active" if r.get("active", True) else "Inactive"] for r in rows],
                            f"{len(rows)} designation(s)")

    @router.post("/departments/import")
    async def import_departments(company_id: Optional[str] = Query(None),
                                 file: UploadFile = File(...), user=Depends(d.user)):
        """Columns: name (required), parent, head_employee_code, description, active."""
        require_roles(user, HR_WRITE_ROLES, "importing departments")
        cid = await resolve_company(d, user, company_id)
        rows = parse_table_upload(await file.read(), file.filename or "")
        created, skipped, errors = 0, 0, []
        for i, r in enumerate(rows, start=2):
            name = _norm(r.get("name") or r.get("department") or "")
            if not name:
                errors.append(f"Row {i}: name is required")
                continue
            if await d.db.departments.find_one({"company_id": cid, "name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}}):
                skipped += 1
                continue
            parent = None
            if r.get("parent"):
                p = await d.db.departments.find_one(
                    {"company_id": cid, "name": {"$regex": f"^{re.escape(_norm(r['parent']))}$", "$options": "i"}}, {"_id": 0, "id": 1})
                parent = (p or {}).get("id")
            head = None
            if r.get("head_employee_code"):
                scope = await staff_scope_filter(d, user, cid)
                s = await d.db.staff.find_one({**scope, "employee_code": r["head_employee_code"]},
                                              {"_id": 0, "id": 1})
                head = (s or {}).get("id")
                if not head:
                    errors.append(f"Row {i}: employee {r['head_employee_code']} is not in this company")
            doc = stamp_create(user, {
                "code": await next_code(d, "DEPT", cid), "name": name, "company_id": cid,
                "parent_department_id": parent, "head_staff_id": head,
                "description": r.get("description", ""),
                "active": (r.get("active", "").lower() or "true") not in ("false", "0", "no", "inactive")})
            await d.db.departments.insert_one(doc)
            await audit(d, user, "department", doc["id"], "imported", cid, None, doc)
            created += 1
        return {"created": created, "skipped_existing": skipped, "errors": errors}

    @router.post("/designations/import")
    async def import_designations(company_id: Optional[str] = Query(None),
                                  file: UploadFile = File(...), user=Depends(d.user)):
        """Columns: name (required), department, grade, level, responsibilities, active."""
        require_roles(user, HR_WRITE_ROLES, "importing designations")
        cid = await resolve_company(d, user, company_id)
        rows = parse_table_upload(await file.read(), file.filename or "")
        created, skipped, errors = 0, 0, []
        for i, r in enumerate(rows, start=2):
            name = _norm(r.get("name") or r.get("designation") or "")
            if not name:
                errors.append(f"Row {i}: name is required")
                continue
            dept_id = None
            if r.get("department"):
                dep = await d.db.departments.find_one(
                    {"company_id": cid, "name": {"$regex": f"^{re.escape(_norm(r['department']))}$", "$options": "i"}}, {"_id": 0, "id": 1})
                if not dep:
                    errors.append(f"Row {i}: department '{r['department']}' not found")
                    continue
                dept_id = dep["id"]
            if await d.db.designations.find_one({"company_id": cid, "department_id": dept_id,
                                                 "name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}}):
                skipped += 1
                continue
            try:
                level = max(1, min(20, int(float(r.get("level") or 1))))
            except (TypeError, ValueError):
                level = 1
            doc = stamp_create(user, {
                "code": await next_code(d, "DESG", cid), "name": name, "company_id": cid,
                "department_id": dept_id, "grade": r.get("grade", ""), "level": level,
                "reports_to_designation_id": None, "responsibilities": r.get("responsibilities", ""),
                "active": (r.get("active", "").lower() or "true") not in ("false", "0", "no", "inactive")})
            await d.db.designations.insert_one(doc)
            await audit(d, user, "designation", doc["id"], "imported", cid, None, doc)
            created += 1
        return {"created": created, "skipped_existing": skipped, "errors": errors}

    # ---------------- Migration from the free-text fields ----------------
    @router.post("/org-backfill")
    async def org_backfill(company_id: Optional[str] = Query(None), user=Depends(d.user)):
        """Create masters from the department / designation text already on the
        staff records and link every employee to them. Safe to run repeatedly."""
        require_roles(user, HR_WRITE_ROLES, "the organisation backfill")
        cid = await resolve_company(d, user, company_id)
        staff_q = await staff_scope_filter(d, user, cid)
        rows = await d.db.staff.find(staff_q, {"_id": 0, "id": 1, "department": 1, "designation": 1,
                                               "department_id": 1, "designation_id": 1}).to_list(20000)
        made_d, made_g, linked = 0, 0, 0
        dept_cache, desig_cache = {}, {}
        for s in rows:
            dept_id = s.get("department_id")
            dname = _norm(s.get("department") or "")
            if not dept_id and dname:
                key = dname.lower()
                if key not in dept_cache:
                    found = await d.db.departments.find_one(
                        {"company_id": cid, "name": {"$regex": f"^{re.escape(dname)}$", "$options": "i"}}, {"_id": 0, "id": 1})
                    if not found:
                        doc = stamp_create(user, {"code": await next_code(d, "DEPT", cid), "name": dname,
                                                  "company_id": cid, "parent_department_id": None,
                                                  "head_staff_id": None, "description": "", "active": True})
                        await d.db.departments.insert_one(doc)
                        made_d += 1
                        found = doc
                    dept_cache[key] = found["id"]
                dept_id = dept_cache[key]
            desig_id = s.get("designation_id")
            gname = _norm(s.get("designation") or "")
            if not desig_id and gname:
                key = (gname.lower(), dept_id or "")
                if key not in desig_cache:
                    found = await d.db.designations.find_one(
                        {"company_id": cid, "department_id": dept_id,
                         "name": {"$regex": f"^{re.escape(gname)}$", "$options": "i"}}, {"_id": 0, "id": 1})
                    if not found:
                        doc = stamp_create(user, {"code": await next_code(d, "DESG", cid), "name": gname,
                                                  "company_id": cid, "department_id": dept_id, "grade": "",
                                                  "level": 1, "reports_to_designation_id": None,
                                                  "responsibilities": "", "active": True})
                        await d.db.designations.insert_one(doc)
                        made_g += 1
                        found = doc
                    desig_cache[key] = found["id"]
                desig_id = desig_cache[key]
            patch = {}
            if dept_id and dept_id != s.get("department_id"):
                patch["department_id"] = dept_id
            if desig_id and desig_id != s.get("designation_id"):
                patch["designation_id"] = desig_id
            if patch:
                await d.db.staff.update_one({"id": s["id"]}, {"$set": patch})
                linked += 1
        return {"departments_created": made_d, "designations_created": made_g, "employees_linked": linked}

    # ---------------- Audit trail ----------------
    @router.get("/audit")
    async def hrms_audit(entity: Optional[str] = None, entity_id: Optional[str] = None,
                         company_id: Optional[str] = None, limit: int = Query(100, le=500),
                         user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES, "the HR audit trail")
        flt = await company_filter(d, user, company_id)
        if entity:
            flt["entity"] = entity
        if entity_id:
            flt["entity_id"] = entity_id
        if not is_super(user):
            flt = {"$and": [flt, {"$or": [{"company_id": flt.get("company_id")},
                                          {"company_id": {"$exists": False}}]}]} if flt.get("company_id") else flt
        return await d.db.hrms_audit.find(flt, {"_id": 0}).sort([("at", -1)]).to_list(limit)
