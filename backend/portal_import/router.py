"""HTTP API for Multi-Portal Excel / CSV Import (mounted by server.py)."""
import asyncio
import csv
import io
import re
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from portal_sync.common import PORTALS

from . import catalog, jobs, masters as masters_mod, parsing, templates, validate
from .commit import rollback as do_rollback
from .mapping import norm
from .masters import KIND_LABEL

SUPER = {"admin", "super_admin"}
CONFIG_ROLES = SUPER | {"company_admin"}
VIEW_ROLES = CONFIG_ROLES | {"manager", "senior_manager", "accountant", "center_manager",
                             "center_staff", "hr"}
UPLOAD_ROLES = CONFIG_ROLES | {"manager", "senior_manager", "center_manager", "center_staff", "hr"}
APPROVE_ROLES = CONFIG_ROLES | {"manager", "senior_manager", "center_manager"}
FINANCE_UPLOAD = CONFIG_ROLES | {"accountant", "senior_manager"}
FINANCE_APPROVE = CONFIG_ROLES | {"accountant"}
MAX_FILES = 25
MAX_TOTAL = 120 * 1024 * 1024


class MapIn(BaseModel):
    report_key: str = ""
    overrides: dict = Field(default_factory=dict)
    save_as_rule: bool = False
    rule_name: str = ""


class RowsIn(BaseModel):
    row_ids: List[str] = Field(default_factory=list)
    all_valid: bool = False
    reason: str = ""


class AddRowIn(BaseModel):
    report_key: str
    data: dict = Field(default_factory=dict)


class CreateMasterIn(BaseModel):
    kind: str
    source_value: str
    portal: str = ""
    report_key: str = ""
    fields: dict = Field(default_factory=dict)


class LinkIn(BaseModel):
    kind: str
    report_key: str = ""
    source_value: str
    internal_id: str
    portal: str = ""


class SettingsIn(BaseModel):
    portal_priority: List[str] = Field(default_factory=lambda: ["jsdms", "sidh", "sankalp"])
    field_priority: dict = Field(default_factory=dict)
    auto_approve_reports: List[str] = Field(default_factory=list)
    import_mode: str = "auto"


def build_router(deps: dict):
    db = deps["db"]
    get_current_user = deps["get_current_user"]
    r = APIRouter(prefix="/api/portal-import")

    # ------------------------------------------------------------ access
    async def viewer(user: dict = Depends(get_current_user)) -> dict:
        if user.get("role") not in VIEW_ROLES:
            raise HTTPException(403, "You do not have access to portal imports.")
        await deps["enrich_user"](user)
        return user

    def is_super(u: dict) -> bool:
        return u.get("role") in SUPER

    def cq(u: dict) -> dict:
        return {} if is_super(u) else {"company_id": u.get("company_id") or "__none__"}

    def company_of(u: dict, requested: str = "") -> str:
        if is_super(u):
            # A Super Admin works inside the company picked in the header selector.
            return requested or u.get("active_company_id") or u.get("company_id") or ""
        return u.get("company_id") or ""

    def scope_of(u: dict, requested: str = "") -> list:
        """Companies whose master records this user's import may resolve against.

        A Super Admin has platform-level access, so an empty list (= every company) is
        correct unless one is asked for; every other role stays inside its own company.
        """
        if is_super(u):
            return [requested] if requested else []
        return [u.get("company_id") or "__none__"]

    def can_upload(u: dict, report_key: str) -> bool:
        rep = catalog.BY_KEY.get(report_key)
        role = u.get("role")
        if rep and rep["entity"] in (catalog.FINANCIAL_ENTITIES | {"bank_guarantee"}):
            return role in FINANCE_UPLOAD
        return role in UPLOAD_ROLES

    def can_approve(u: dict, report_key: str) -> bool:
        rep = catalog.BY_KEY.get(report_key)
        role = u.get("role")
        if role == "center_staff":
            return False
        if rep and rep["entity"] in (catalog.FINANCIAL_ENTITIES | {"bank_guarantee"}):
            return role in FINANCE_APPROVE
        return role in APPROVE_ROLES

    async def get_job(jid: str, user: dict) -> dict:
        j = await db.pi_jobs.find_one({"id": jid, **cq(user)}, {"_id": 0})
        if not j:
            raise HTTPException(404, "Import job not found")
        return j

    async def masters_for(user: dict, company_ids=None, portal: str = ""):
        if isinstance(company_ids, str):
            company_ids = [company_ids] if company_ids else []
        m = masters_mod.Masters(db, list(company_ids or []),
                                deps["scoped_center_ids"](user), deps["fy_values"]())
        await m.load(portal)
        return m

    # ------------------------------------------------------------ meta + dashboard
    @r.get("/meta")
    async def meta(user: dict = Depends(viewer)):
        settings = await db.pi_settings.find_one({"company_id": company_of(user)}, {"_id": 0}) or {}
        return {
            "portals": [{"key": k, "label": v["label"], "name": v["name"]} for k, v in PORTALS.items()],
            "reports": [{**c, "can_upload": can_upload(user, c["key"]),
                         "can_approve": can_approve(user, c["key"])} for c in catalog.catalog_view()],
            "masters": [{"kind": k, "label": v} for k, v in KIND_LABEL.items()],
            "settings": {"portal_priority": settings.get("portal_priority")
                         or ["jsdms", "sidh", "sankalp"],
                         "field_priority": settings.get("field_priority") or {},
                         "auto_approve_reports": settings.get("auto_approve_reports") or [],
                         "import_mode": settings.get("import_mode") or "auto"},
            "can_configure": user.get("role") in CONFIG_ROLES,
            "can_rollback": user.get("role") in CONFIG_ROLES,
            "accepted": ["xlsx", "xls", "csv", "zip"],
            "max_file_mb": parsing.MAX_FILE // (1024 * 1024),
        }

    @r.get("/overview")
    async def overview(user: dict = Depends(viewer)):
        base = cq(user)
        live = {**base, "decision": "committed"}
        out = {"portals": [], "totals": {}}
        for key, info in PORTALS.items():
            last = await db.pi_jobs.find_one(
                {**base, "files.portal": key, "status": {"$in": ["committed", "partial"]}},
                {"_id": 0, "id": 1, "finished_at": 1}, sort=[("finished_at", -1)])
            created = updated = 0
            async for g in db.pi_rows.aggregate([
                    {"$match": {**live, "portal": key}},
                    {"$group": {"_id": "$commit.created", "n": {"$sum": 1}}}]):
                if g["_id"]:
                    created = g["n"]
                else:
                    updated = g["n"]
            pend = await db.pi_rows.count_documents({**base, "portal": key,
                                                     "status": "pending_mapping",
                                                     "decision": "pending"})
            failed = await db.pi_rows.count_documents({**base, "portal": key,
                                                       "status": {"$in": ["invalid", "conflict"]},
                                                       "decision": "pending"})
            out["portals"].append({
                "key": key, "label": info["label"], "name": info["name"],
                "reports": len(catalog.for_portal(key)),
                "last_import_at": (last or {}).get("finished_at"),
                "last_job_id": (last or {}).get("id"),
                "imported_records": created + updated, "created": created, "updated": updated,
                "pending_mapping": pend, "failed": failed,
            })
        out["totals"] = {
            "jobs": await db.pi_jobs.count_documents(base),
            "committed": await db.pi_jobs.count_documents({**base, "status": "committed"}),
            "failed": await db.pi_jobs.count_documents({**base, "status": {"$in": ["failed",
                                                                                   "partial"]}}),
            "pending_mapping": await db.pi_rows.count_documents({**base, "status": "pending_mapping",
                                                                 "decision": "pending"}),
            "awaiting_review": await db.pi_jobs.count_documents({**base, "status": {
                "$in": ["preview", "needs_mapping", "ready"]}}),
            "recon_differences": await db.pi_recon.count_documents({**base, "status": "difference"}),
        }
        return out

    @r.get("/dashboard")
    async def dashboard(user: dict = Depends(viewer)):
        base = cq(user)
        agg = {}
        async for g in db.pi_jobs.aggregate([
                {"$match": {**base, "status": {"$nin": ["rolled_back", "cancelled"]}}},
                {"$group": {"_id": None,
                            "files": {"$sum": "$counters.files"},
                            "rows": {"$sum": "$counters.rows"},
                            "duplicate": {"$sum": "$counters.duplicate"},
                            "unchanged": {"$sum": "$counters.unchanged"},
                            "failed": {"$sum": "$counters.failed"}}}]):
            agg = {k: int(v or 0) for k, v in g.items() if k != "_id"}
        created = await db.pi_rows.count_documents({**base, "decision": "committed",
                                                    "commit.created": True})
        updated = await db.pi_rows.count_documents({**base, "decision": "committed",
                                                    "commit.created": False})
        ok = await db.pi_jobs.count_documents({**base, "status": "committed"})
        bad = await db.pi_jobs.count_documents({**base, "status": {"$in": ["failed", "partial"]}})
        m = await masters_for(user, scope_of(user))

        async def group(field: str, label_kind: str = ""):
            rows = []
            async for g in db.pi_rows.aggregate([
                    {"$match": {**base, "decision": "committed"}},
                    {"$group": {"_id": f"${field}", "n": {"$sum": 1}}},
                    {"$sort": {"n": -1}}, {"$limit": 15}]):
                if not g["_id"]:
                    continue
                rows.append({"key": g["_id"], "label": m.label(label_kind, g["_id"])
                             if label_kind else g["_id"], "records": g["n"]})
            return rows

        return {
            "files": agg.get("files", 0), "rows": agg.get("rows", 0),
            "successful_imports": ok, "failed_imports": bad,
            "records_created": created, "records_updated": updated,
            "duplicates_prevented": agg.get("duplicate", 0) + agg.get("unchanged", 0),
            "pending_mapping": await db.pi_rows.count_documents(
                {**base, "status": "pending_mapping", "decision": "pending"}),
            "by_portal": await group("portal"),
            "by_center": await group("refs.center_id", "center"),
            "by_work_order": await group("refs.work_order_id", "work_order"),
            "by_report": [{"key": k["key"], "label": catalog.BY_KEY[k["key"]]["label"]
                           if k["key"] in catalog.BY_KEY else k["key"], "records": k["records"]}
                          for k in await group("report_key")],
        }

    # ------------------------------------------------------------ templates
    async def _template_ctx(user: dict, company_id: str):
        """Master references for a template: everything a Super Admin may use, or the
        company that was asked for / is selected in the header."""
        scope = scope_of(user, company_id) if (company_id or not is_super(user)) \
            else ([user["active_company_id"]] if user.get("active_company_id") else [])
        m = await masters_for(user, scope)
        cid = scope[0] if scope else ""
        comp = next((c for c in m.data.get("company", []) if c["id"] == cid), None)
        return m, {"id": cid, "name": (comp or {}).get("name") or ""}

    @r.get("/templates/{report_key}.xlsx")
    async def template(report_key: str, with_data: bool = True, company_id: str = "",
                       user: dict = Depends(viewer)):
        if report_key not in catalog.BY_KEY:
            raise HTTPException(404, "Unknown report")
        m, comp = await _template_ctx(user, company_id)
        data = await run_in_threadpool(templates.build_template, report_key, m, comp, with_data)
        return Response(content=data,
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition":
                                 f'attachment; filename="{templates.filename_for(report_key, with_data)}"'})

    @r.get("/templates.zip")
    async def template_zip(portal: str = "", with_data: bool = True, company_id: str = "",
                           user: dict = Depends(viewer)):
        keys = [x["key"] for x in catalog.REPORTS if not portal or x["portal"] == portal]
        if not keys:
            raise HTTPException(404, "Unknown portal")
        m, comp = await _template_ctx(user, company_id)
        data = await run_in_threadpool(templates.build_zip, keys, m, comp, with_data)
        name = f"Mashara_{portal.upper() + '_' if portal else ''}Import_Templates.zip"
        return Response(content=data, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    # ------------------------------------------------------------ jobs
    @r.post("/jobs", status_code=201)
    async def create_job(files: List[UploadFile] = File(...), portal: str = Form(""),
                         company_id: str = Form(""), user: dict = Depends(viewer)):
        if user.get("role") not in UPLOAD_ROLES | FINANCE_UPLOAD:
            raise HTTPException(403, "You are not allowed to upload portal reports.")
        if portal and portal not in PORTALS:
            raise HTTPException(400, "Choose SIDH, Sankalp or JSDMS, or leave it for auto-detection.")
        if len(files) > MAX_FILES:
            raise HTTPException(400, f"Upload at most {MAX_FILES} files at a time.")
        cid = company_of(user, company_id)
        if not cid and not is_super(user):
            raise HTTPException(400, "Your account is not linked to a company.")
        uploads, total = [], 0
        for f in files:
            data = await f.read()
            total += len(data)
            if total > MAX_TOTAL:
                raise HTTPException(413, "That is more data than one upload accepts. "
                                         "Please split it into a few uploads.")
            uploads.append((f.filename or "report.xlsx", data))
        job = {"id": jobs.new_id(), "company_id": cid, "scope_company_ids": scope_of(user),
               "portal_hint": portal,
               "created_by": user["id"], "created_by_name": user.get("name") or user.get("email"),
               "created_by_role": user.get("role"), "created_at": jobs.now_iso(),
               "status": "parsing", "files": [], "errors": [], "counters": dict(jobs.EMPTY),
               "financial_impact": {"gross": 0, "tds": 0, "net": 0},
               "progress": {"stage": "parsing", "message": "Reading the files", "done": 0,
                            "total": len(uploads), "pct": 0}}
        await db.pi_jobs.insert_one(dict(job))
        job = await jobs.ingest_upload(db, user, job, uploads, portal)
        blocked = [f["report_label"] or f["filename"] for f in job["files"]
                   if f["report_key"] and not can_upload(user, f["report_key"])]
        if blocked:
            await db.pi_jobs.update_one({"id": job["id"]}, {"$set": {
                "status": "failed",
                "progress": {"stage": "failed", "message": "Not allowed for your role",
                             "done": 0, "total": 0, "pct": 0}}})
            raise HTTPException(403, f"Your role may not import: {', '.join(sorted(set(blocked)))}.")
        if job["status"] == "ready":
            asyncio.create_task(jobs.analyze(db, deps, user, job["id"]))
        return job

    @r.get("/jobs")
    async def list_jobs(status: Optional[str] = None, portal: Optional[str] = None,
                        q: Optional[str] = None, skip: int = 0, limit: int = 40,
                        user: dict = Depends(viewer)):
        qry = dict(cq(user))
        if status and status != "all":
            qry["status"] = status
        if portal:
            qry["portal_hint"] = portal
        if q and q.strip():
            rx = {"$regex": re.escape(q.strip()), "$options": "i"}
            qry["$or"] = [{"files.filename": rx}, {"created_by_name": rx}, {"id": rx}]
        total = await db.pi_jobs.count_documents(qry)
        rows = await db.pi_jobs.find(qry, {"_id": 0, "files.headers": 0, "files.mapping": 0}).sort(
            "created_at", -1).skip(max(0, skip)).limit(max(1, min(limit, 100))).to_list(100)
        return {"total": total, "rows": rows}

    @r.get("/jobs/{jid}")
    async def job_detail(jid: str, user: dict = Depends(viewer)):
        job = await get_job(jid, user)
        job["can_approve"] = all(can_approve(user, f["report_key"]) for f in job["files"]
                                 if f.get("report_key")) and bool(job["files"])
        return job

    @r.post("/jobs/{jid}/files/{idx}/mapping")
    async def remap(jid: str, idx: int, body: MapIn, user: dict = Depends(viewer)):
        job = await get_job(jid, user)
        if job["status"] in ("committing", "committed"):
            raise HTTPException(400, "This import has already been saved.")
        if body.report_key and not can_upload(user, body.report_key):
            raise HTTPException(403, "Your role may not import this report.")
        try:
            job = await jobs.remap_file(db, job, idx, body.report_key, body.overrides)
        except (StopIteration, ValueError) as e:
            raise HTTPException(400, str(e) or "That sheet is no longer part of this import.")
        f = next(x for x in job["files"] if x["idx"] == idx)
        if body.save_as_rule and f["state"] == "ready":
            if user.get("role") not in CONFIG_ROLES:
                raise HTTPException(403, "Only an Admin can save a mapping rule.")
            await _save_profile(job, f, user, body.rule_name)
        return job

    @r.post("/jobs/{jid}/files/{idx}/skip")
    async def skip_file(jid: str, idx: int, user: dict = Depends(viewer)):
        job = await get_job(jid, user)
        await db.pi_jobs.update_one({"id": jid, "files.idx": idx},
                                    {"$set": {"files.$.state": "skipped"}})
        fresh = await get_job(jid, user)
        await db.pi_jobs.update_one({"id": jid}, {"$set": {
            "status": "needs_mapping" if any(f["state"] == "needs_mapping" for f in fresh["files"])
            else "ready"}})
        return await get_job(jid, user)

    @r.post("/jobs/{jid}/analyze")
    async def analyze(jid: str, user: dict = Depends(viewer)):
        job = await get_job(jid, user)
        if not [f for f in job["files"] if f["state"] == "ready"]:
            raise HTTPException(400, "No sheet is ready yet. Confirm the report type and the "
                                     "mandatory columns first.")
        asyncio.create_task(jobs.analyze(db, deps, user, jid))
        return {"started": True}

    @r.get("/jobs/{jid}/rows")
    async def job_rows(jid: str, status: Optional[str] = None, report_key: Optional[str] = None,
                       q: Optional[str] = None, skip: int = 0, limit: int = 50,
                       user: dict = Depends(viewer)):
        await get_job(jid, user)
        qry = {"job_id": jid}
        if status and status != "all":
            qry["status"] = status
        if report_key:
            qry["report_key"] = report_key
        if q and q.strip():
            rx = {"$regex": re.escape(q.strip()), "$options": "i"}
            qry["$or"] = [{"ext_key": rx}, {"existing_label": rx},
                          {"data.candidate_name": rx}, {"data.batch_name": rx},
                          {"data.wo_number": rx}, {"data.bg_number": rx}]
        total = await db.pi_rows.count_documents(qry)
        rows = await db.pi_rows.find(qry, {"_id": 0}).sort([("dep_order", 1), ("row_no", 1)]).skip(
            max(0, skip)).limit(max(1, min(limit, 200))).to_list(200)
        counts = {}
        async for g in db.pi_rows.aggregate([{"$match": {"job_id": jid}},
                                             {"$group": {"_id": "$status", "n": {"$sum": 1}}}]):
            counts[g["_id"]] = g["n"]
        pending = {}
        async for g in db.pi_rows.aggregate([{"$match": {"job_id": jid, "decision": "pending"}},
                                             {"$group": {"_id": "$status", "n": {"$sum": 1}}}]):
            pending[g["_id"]] = g["n"]
        return {"total": total, "rows": rows, "counts": counts, "pending_counts": pending}

    @r.post("/jobs/{jid}/approve")
    async def approve(jid: str, body: RowsIn, user: dict = Depends(viewer)):
        job = await get_job(jid, user)
        pending = await db.pi_rows.count_documents({"job_id": jid, "decision": "pending",
                                                    "status": {"$in": ["new", "update"]}})
        if job["status"] in ("committing", "validating", "parsing"):
            raise HTTPException(400, "This import is still being processed.")
        if not pending:
            raise HTTPException(400, "There is nothing left to approve in this import.")
        keys = {f["report_key"] for f in job["files"] if f.get("report_key")}
        denied = [k for k in keys if not can_approve(user, k)]
        if denied:
            raise HTTPException(403, "Your role may not approve: "
                                     + ", ".join(catalog.BY_KEY[k]["label"] for k in denied))
        if not body.all_valid and not body.row_ids:
            raise HTTPException(400, "Choose the rows to approve, or use “Approve all valid rows”.")
        picked = list(body.row_ids or [])
        added_parents = []
        if not body.all_valid and picked:
            # a child row cannot be saved without the parent it points at in this import
            seen = set(picked)
            frontier = picked
            for _ in range(4):
                parents = []
                async for x in db.pi_rows.find({"job_id": jid, "id": {"$in": frontier}},
                                               {"_id": 0, "linked_in_import": 1}):
                    parents += [lk["row_id"] for lk in (x.get("linked_in_import") or [])
                                if lk.get("row_id") and lk["row_id"] not in seen]
                if not parents:
                    break
                ok = await db.pi_rows.find({"job_id": jid, "id": {"$in": parents},
                                            "decision": "pending",
                                            "status": {"$in": ["new", "update"]}},
                                           {"_id": 0, "id": 1, "ext_key": 1}).to_list(5000)
                frontier = [x["id"] for x in ok]
                seen.update(frontier)
                picked += frontier
                added_parents += [x["ext_key"] for x in ok]
        asyncio.create_task(jobs.run_commit(db, deps, user, jid,
                                            None if body.all_valid else picked,
                                            all_valid=body.all_valid))
        return {"started": True, "parents_included": added_parents}

    @r.post("/jobs/{jid}/rows/reject")
    async def reject_rows(jid: str, body: RowsIn, user: dict = Depends(viewer)):
        await get_job(jid, user)
        res = await db.pi_rows.update_many(
            {"job_id": jid, "id": {"$in": body.row_ids[:5000]}, "decision": "pending"},
            {"$set": {"decision": "rejected", "reject_reason": body.reason[:300],
                      "decided_by": user["id"], "decided_at": jobs.now_iso()}})
        await jobs.revalidate(db, deps, user, [jid])
        return {"rejected": res.modified_count}

    @r.post("/jobs/{jid}/rows/skip")
    async def skip_rows(jid: str, body: RowsIn, user: dict = Depends(viewer)):
        await get_job(jid, user)
        res = await db.pi_rows.update_many(
            {"job_id": jid, "id": {"$in": body.row_ids[:5000]}, "decision": "pending"},
            {"$set": {"decision": "skipped", "decided_by": user["id"],
                      "decided_at": jobs.now_iso()}})
        await jobs.revalidate(db, deps, user, [jid])
        return {"skipped": res.modified_count}

    @r.post("/jobs/{jid}/revalidate")
    async def revalidate_job(jid: str, user: dict = Depends(viewer)):
        await get_job(jid, user)
        res = await jobs.revalidate(db, deps, user, [jid])
        await jobs.recount(db, jid)
        return res

    @r.post("/jobs/{jid}/rows/add")
    async def add_row(jid: str, body: AddRowIn, user: dict = Depends(viewer)):
        """Type a missing parent record straight into the import, so the rows that point at
        it can be approved in the same go."""
        job = await get_job(jid, user)
        if job["status"] in ("committing", "validating", "parsing", "cancelled", "rolled_back"):
            raise HTTPException(400, "This import is being processed — try again in a moment.")
        rep = catalog.BY_KEY.get(body.report_key)
        if not rep:
            raise HTTPException(400, "Unknown report")
        if not can_upload(user, body.report_key):
            raise HTTPException(403, f"Your role may not import {rep['label']}.")
        m = await masters_for(user, jobs._scope(job), rep["portal"])
        settings = await db.pi_settings.find_one({"company_id": job.get("company_id")},
                                                 {"_id": 0}) or {}
        ctx = validate.Context(db, m, user, settings, rep["portal"],
                               staged=await validate.load_staged(db, [jid]), job_id=jid)
        fidx = next((f["idx"] for f in job["files"] if f.get("report_key") == body.report_key), None)
        if fidx is None:
            base = dict(job["files"][0]) if job.get("files") else {}
            fidx = max([f["idx"] for f in job["files"]], default=-1) + 1
            base.update({"idx": fidx, "filename": "Added in the import preview",
                         "sheet": rep["label"], "headers": [], "n_rows": 0, "sha256": "",
                         "portal": rep["portal"], "report_key": rep["key"],
                         "report_label": rep["label"], "entity": rep["entity"],
                         "dep_order": rep["dep_order"],
                         "module": catalog.MODULES.get(rep["entity"], ""), "mapping": [],
                         "missing_required": [], "wide_dates": [], "unused_columns": [],
                         "state": "ready", "mode": "manual", "profile_id": None,
                         "detection": {"report_key": rep["key"], "portal": rep["portal"],
                                       "confidence": 1.0, "reason": "Added by hand in the preview",
                                       "alternatives": [], "profile_id": None, "mode": "manual"}})
            await db.pi_jobs.update_one({"id": jid}, {"$push": {"files": base},
                                                     "$inc": {"counters.files": 1}})
        last = await db.pi_rows.find_one({"job_id": jid, "report_key": body.report_key},
                                         {"_id": 0, "row_no": 1}, sort=[("row_no", -1)])
        row_no = int((last or {}).get("row_no") or 0) + 1
        values = {f["key"]: body.data.get(f["key"]) for f in rep["fields"]}
        row = await validate.validate_row(ctx, rep, {k: v for k, v in body.data.items() if v != ""},
                                          values, row_no, fidx)
        row.update(id=jobs.new_id(), job_id=jid, company_id=job.get("company_id"),
                   created_at=jobs.now_iso(), added_by_hand=True,
                   added_by_name=user.get("name") or user.get("email"))
        await db.pi_rows.insert_one(dict(row))
        await db.pi_jobs.update_one({"id": jid}, {"$inc": {"counters.rows": 1}})
        res = await jobs.revalidate(db, deps, user, [jid])
        await jobs.recount(db, jid)
        await jobs.auto_commit_cleared(db, deps, user, [jid])
        fresh = await db.pi_jobs.find_one({"id": jid}, {"_id": 0})
        return {"row": {k: v for k, v in row.items() if k != "_id"}, "job": fresh, **res}

    @r.post("/jobs/{jid}/cancel")
    async def cancel(jid: str, user: dict = Depends(viewer)):
        job = await get_job(jid, user)
        if job["status"] in ("committed", "committing"):
            raise HTTPException(400, "This import has already been saved and cannot be cancelled. "
                                     "Use Roll back instead.")
        await db.pi_rows.update_many({"job_id": jid, "decision": "pending"},
                                     {"$set": {"decision": "cancelled"}})
        await db.pi_jobs.update_one({"id": jid}, {"$set": {
            "status": "cancelled", "finished_at": jobs.now_iso(), "cancelled_by": user["id"]}})
        return {"ok": True}

    @r.post("/jobs/{jid}/rollback")
    async def rollback(jid: str, body: RowsIn, user: dict = Depends(viewer)):
        if user.get("role") not in CONFIG_ROLES:
            raise HTTPException(403, "Only an Admin can roll an import back.")
        job = await get_job(jid, user)
        if job["status"] not in ("committed", "partial"):
            raise HTTPException(400, "Only a saved import can be rolled back.")
        if not body.reason.strip():
            raise HTTPException(400, "A reason is required to roll an import back.")
        res = await do_rollback(db, deps, user, job, body.reason.strip())
        await db.pi_jobs.update_one({"id": jid}, {"$set": {
            "status": "rolled_back", "rolled_back_at": jobs.now_iso(),
            "rolled_back_by": user["id"], "rollback_reason": body.reason.strip(),
            "rollback_result": res}})
        return res

    @r.get("/jobs/{jid}/errors.csv")
    async def errors_csv(jid: str, user: dict = Depends(viewer)):
        await get_job(jid, user)
        rows = await db.pi_rows.find(
            {"job_id": jid, "status": {"$in": ["invalid", "conflict", "pending_mapping"]}},
            {"_id": 0}).sort("row_no", 1).to_list(20000)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Sheet row", "Report", "Portal", "Portal ID", "Status", "What to fix",
                    "Waiting on"])
        for x in rows:
            w.writerow([x["row_no"], catalog.BY_KEY.get(x["report_key"], {}).get("label", ""),
                        x["portal"].upper(), x["ext_key"], x["status"],
                        " | ".join(x.get("errors") or []),
                        " | ".join(f"{KIND_LABEL.get(u['kind'], u['kind'])}: {u['value']}"
                                   for u in x.get("unresolved") or [])])
        return Response(content=buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition":
                                 f'attachment; filename="import-errors-{jid[:8]}.csv"'})

    @r.get("/jobs/{jid}/report.xlsx")
    async def job_report(jid: str, user: dict = Depends(viewer)):
        job = await get_job(jid, user)
        rows = await db.pi_rows.find({"job_id": jid}, {"_id": 0}).sort("row_no", 1).to_list(30000)

        def build() -> bytes:
            import openpyxl
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Summary"
            c = job.get("counters") or {}
            for k, v in [("Import Job ID", job["id"]), ("Company", job.get("company_id")),
                         ("Uploaded by", job.get("created_by_name")),
                         ("Uploaded at", job.get("created_at")),
                         ("Approved by", job.get("approved_by_name")),
                         ("Approved at", job.get("approved_at")), ("Status", job.get("status")),
                         ("", ""), ("Files", c.get("files", 0)), ("Rows", c.get("rows", 0)),
                         ("New", c.get("new", 0)), ("To update", c.get("update", 0)),
                         ("Unchanged", c.get("unchanged", 0)), ("Duplicate", c.get("duplicate", 0)),
                         ("Conflicting", c.get("conflict", 0)), ("Invalid", c.get("invalid", 0)),
                         ("Pending mapping", c.get("pending_mapping", 0)),
                         ("Records created", c.get("created", 0)),
                         ("Records updated", c.get("updated", 0)),
                         ("Reconciled", c.get("reconciled", 0)), ("Failed", c.get("failed", 0))]:
                ws.append([k, v])
            wf = wb.create_sheet("Files")
            wf.append(["File", "Sheet", "Portal", "Report", "Module", "Rows", "Recognised by",
                       "Confidence", "State", "File hash"])
            for f in job.get("files") or []:
                wf.append([f["filename"], f["sheet"], f["portal"].upper(), f.get("report_label"),
                           f.get("module"), f["n_rows"], (f.get("detection") or {}).get("reason"),
                           (f.get("detection") or {}).get("confidence"), f["state"], f["sha256"]])
            wr = wb.create_sheet("Rows")
            wr.append(["Sheet row", "Report", "Portal ID", "Status", "Decision", "Matched record",
                       "Differences", "Problems", "Waiting on"])
            for x in rows:
                wr.append([x["row_no"], catalog.BY_KEY.get(x["report_key"], {}).get("label", ""),
                           x["ext_key"], x["status"], x.get("decision"), x.get("existing_label"),
                           "; ".join(f"{d['label']}: {d['existing']} → {d['imported']}"
                                     for d in x.get("diffs") or []),
                           " | ".join(x.get("errors") or []),
                           " | ".join(f"{u['kind']}: {u['value']}" for u in x.get("unresolved") or [])])
            buf = io.BytesIO()
            wb.save(buf)
            return buf.getvalue()

        data = await run_in_threadpool(build)
        return Response(content=data,
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition":
                                 f'attachment; filename="import-{jid[:8]}.xlsx"'})

    # ------------------------------------------------------------ saved mapping rules
    async def _save_profile(job: dict, f: dict, user: dict, name: str = ""):
        cols = {m["field"]: m["source"] for m in f["mapping"] if m["source_idx"] is not None}
        doc = {"company_id": job.get("company_id") or "", "portal": f["portal"],
               "report_key": f["report_key"], "format_version": f["format_version"],
               "header_signature": f["headers"], "map": cols,
               "name": name.strip() or f"{f['portal'].upper()} · {f['report_label']}",
               "confirmed_by": user["id"],
               "confirmed_by_name": user.get("name") or user.get("email"),
               "confirmed_at": jobs.now_iso(), "verified": True}
        await db.pi_profiles.update_one(
            {"company_id": doc["company_id"], "report_key": doc["report_key"],
             "format_version": doc["format_version"]},
            {"$set": doc, "$setOnInsert": {"id": jobs.new_id(), "uses": 0}}, upsert=True)

    @r.get("/profiles")
    async def list_profiles(portal: Optional[str] = None, user: dict = Depends(viewer)):
        q = {"company_id": {"$in": [company_of(user), ""]}} if not is_super(user) else {}
        if portal:
            q["portal"] = portal
        rows = await db.pi_profiles.find(q, {"_id": 0, "header_signature": 0}).sort(
            "confirmed_at", -1).to_list(300)
        for x in rows:
            x["report_label"] = catalog.BY_KEY.get(x["report_key"], {}).get("label", x["report_key"])
            x["fields_mapped"] = len(x.get("map") or {})
        return rows

    @r.delete("/profiles/{pid}")
    async def delete_profile(pid: str, user: dict = Depends(viewer)):
        if user.get("role") not in CONFIG_ROLES:
            raise HTTPException(403, "Only an Admin can remove a mapping rule.")
        q = {"id": pid}
        if not is_super(user):
            q["company_id"] = company_of(user)
        res = await db.pi_profiles.delete_one(q)
        if not res.deleted_count:
            raise HTTPException(404, "Mapping rule not found")
        return {"ok": True}

    # ------------------------------------------------------------ pending mapping
    @r.get("/pending")
    async def pending(kind: Optional[str] = None, portal: Optional[str] = None,
                      user: dict = Depends(viewer)):
        match = {**cq(user), "status": "pending_mapping", "decision": "pending"}
        if portal:
            match["portal"] = portal
        groups: dict = {}
        async for x in db.pi_rows.find(match, {"_id": 0, "unresolved": 1, "portal": 1,
                                               "report_key": 1, "job_id": 1, "ext_key": 1,
                                               "row_no": 1}).limit(20000):
            for u in x.get("unresolved") or []:
                if kind and u["kind"] != kind:
                    continue
                key = (u["kind"], u["portal"] if "portal" in u else x["portal"], norm(u["value"]))
                g = groups.setdefault(key, {
                    "kind": u["kind"], "kind_label": KIND_LABEL.get(u["kind"], u["kind"]),
                    "portal": x["portal"], "value": u["value"], "field_label": u.get("label") or "",
                    "reason": u.get("reason") or "not_found",
                    "rows": 0, "reports": set(), "job_ids": set(), "examples": []})
                g["rows"] += 1
                g["reports"].add(catalog.BY_KEY.get(x["report_key"], {}).get("label",
                                                                            x["report_key"]))
                g["job_ids"].add(x["job_id"])
                if len(g["examples"]) < 3:
                    g["examples"].append(f"row {x['row_no']} · {x['ext_key']}")
        out = [{**g, "reports": sorted(g["reports"]), "job_ids": sorted(g["job_ids"])}
               for g in groups.values()]
        out.sort(key=lambda g: -g["rows"])
        return {"total": len(out), "rows": out[:300]}

    @r.get("/pending/options")
    async def pending_options(kind: str, q: str = "", portal: str = "",
                              user: dict = Depends(viewer)):
        if kind not in KIND_LABEL:
            raise HTTPException(400, "Unknown kind of master record")
        m = await masters_for(user, scope_of(user), portal)
        if kind in ("batch", "candidate"):
            return await m.big_options(kind, q)
        return m.options(kind, q)

    @r.get("/pending/suggest")
    async def pending_suggest(kind: str, value: str, portal: str = "",
                              user: dict = Depends(viewer)):
        """Close matches for a value that did not resolve. Never applied automatically."""
        if kind not in KIND_LABEL:
            raise HTTPException(400, "Unknown kind of master record")
        m = await masters_for(user, scope_of(user), portal)
        if kind in ("batch", "candidate"):
            return {"reason": "not_found", "suggestions": await m.big_options(kind, value, 5)}
        return {"reason": m.why(kind, value), "suggestions": m.suggest(kind, value)}

    @r.post("/pending/link")
    async def pending_link(body: LinkIn, user: dict = Depends(viewer)):
        if user.get("role") not in CONFIG_ROLES | {"manager", "senior_manager", "center_manager"}:
            raise HTTPException(403, "You are not allowed to confirm master mappings.")
        if body.kind not in KIND_LABEL:
            raise HTTPException(400, "Unknown kind of master record")
        m = await masters_for(user, scope_of(user), body.portal)
        if body.kind in ("batch", "candidate"):
            doc = await m.verify_big(body.kind, body.internal_id)
            if not doc:
                raise HTTPException(400, f"That {KIND_LABEL[body.kind].lower()} is not one you are "
                                         "allowed to map to.")
            label = doc.get("name") or body.internal_id
            centre = doc.get("center_id") or ""
        else:
            if not m.row(body.kind, body.internal_id):
                raise HTTPException(400, f"That {KIND_LABEL[body.kind].lower()} is not one you are "
                                         "allowed to map to.")
            label = m.label(body.kind, body.internal_id)
            centre = (m.row(body.kind, body.internal_id) or {}).get("center_id", "")
        doc = {"company_id": company_of(user), "kind": body.kind, "portal": body.portal or "",
               "source_value": body.source_value, "source_norm": norm(body.source_value),
               "internal_id": body.internal_id,
               "internal_label": label,
               "center_id": centre, "report_key": body.report_key or "",
               "status": "verified", "last_used_at": jobs.now_iso(),
               "created_by": user["id"], "created_by_name": user.get("name") or user.get("email"),
               "created_at": jobs.now_iso()}
        await db.pi_master_links.update_one(
            {"company_id": doc["company_id"], "kind": doc["kind"], "portal": doc["portal"],
             "source_norm": doc["source_norm"]},
            {"$set": doc, "$setOnInsert": {"id": jobs.new_id()}}, upsert=True)
        await db.portal_sync_audit.insert_one({
            "id": f"imp-link-{jobs.new_id()}", "at": jobs.now_iso(), "by": user["id"],
            "by_name": user.get("name") or user.get("email"), "source": "import",
            "action": "import_map", "entity": body.kind, "internal_id": body.internal_id,
            "portal": body.portal or "", "company_id": doc["company_id"],
            "ext_key": body.source_value, "record_id": "", "changes": [],
            "note": f"Linked {KIND_LABEL[body.kind]} “{body.source_value}” to {doc['internal_label']}"})
        res = await jobs.revalidate(db, deps, user)
        await jobs.auto_commit_cleared(db, deps, user, res.get("job_ids") or [])
        return {"linked": doc["internal_label"], **res}

    @r.post("/pending/ignore")
    async def pending_ignore(body: LinkIn, user: dict = Depends(viewer)):
        """“Import these rows without this value” — allowed only for optional columns."""
        if user.get("role") not in CONFIG_ROLES | {"manager", "senior_manager", "center_manager"}:
            raise HTTPException(403, "You are not allowed to confirm master mappings.")
        if body.kind not in KIND_LABEL:
            raise HTTPException(400, "Unknown kind of master record")
        required_for = [rep["label"] for rep in catalog.REPORTS for f in rep["fields"]
                        if f["master"] == body.kind and f["required"]]
        if body.kind in ("center", "batch", "candidate", "work_order") or required_for:
            raise HTTPException(400, f"{KIND_LABEL[body.kind]} is mandatory for "
                                     f"{', '.join(sorted(set(required_for))) or 'these reports'} — "
                                     "it has to be linked to a Mashara record.")
        doc = {"company_id": company_of(user), "kind": body.kind, "portal": body.portal or "",
               "source_value": body.source_value, "source_norm": norm(body.source_value),
               "internal_id": masters_mod.IGNORE, "internal_label": "(imported without this value)",
               "created_by": user["id"], "created_by_name": user.get("name") or user.get("email"),
               "created_at": jobs.now_iso()}
        await db.pi_master_links.update_one(
            {"company_id": doc["company_id"], "kind": doc["kind"], "portal": doc["portal"],
             "source_norm": doc["source_norm"]},
            {"$set": doc, "$setOnInsert": {"id": jobs.new_id()}}, upsert=True)
        res = await jobs.revalidate(db, deps, user)
        await jobs.auto_commit_cleared(db, deps, user, res.get("job_ids") or [])
        return {"linked": doc["internal_label"], **res}

    @r.post("/pending/create-master")
    async def create_master(body: CreateMasterIn, user: dict = Depends(viewer)):
        """Create a master record that the file refers to but Mashara does not have yet, then
        link the value to it. Uses the ERP's own create APIs, so its rules and roles apply."""
        if body.kind not in ("job_role", "center", "project"):
            raise HTTPException(400, "Only job roles, training centres and projects can be added "
                                     "from an import.")
        fields = {k: v for k, v in (body.fields or {}).items() if v not in (None, "")}
        if not fields.get("name"):
            raise HTTPException(400, "A name is required.")
        if body.kind == "job_role":
            made = await deps["create_job_role"](deps["JobRoleMasterIn"](**fields), user=user)
            internal_id = made["id"] if isinstance(made, dict) else made.id
        else:
            made = await deps["create_entity"](body.kind, deps["EntityIn"](**fields), user=user)
            internal_id = made.id if hasattr(made, "id") else made["id"]
        await db.pi_master_links.update_one(
            {"company_id": company_of(user), "kind": body.kind, "portal": body.portal or "",
             "source_norm": norm(body.source_value)},
            {"$set": {"company_id": company_of(user), "kind": body.kind,
                      "portal": body.portal or "", "source_value": body.source_value,
                      "source_norm": norm(body.source_value), "internal_id": internal_id,
                      "internal_label": fields["name"], "report_key": body.report_key or "",
                      "center_id": "", "status": "verified", "last_used_at": jobs.now_iso(),
                      "created_by": user["id"],
                      "created_by_name": user.get("name") or user.get("email"),
                      "created_at": jobs.now_iso(), "created_from_import": True}},
            upsert=True)
        await db.portal_sync_audit.insert_one({
            "id": jobs.new_id(), "at": jobs.now_iso(), "portal": body.portal or "",
            "action": "import_master_created", "entity": body.kind,
            "company_id": company_of(user), "by": user["id"],
            "by_name": user.get("name") or user.get("email"),
            "detail": f"Created {KIND_LABEL.get(body.kind, body.kind)} “{fields['name']}” from an "
                      f"import and linked “{body.source_value}” to it"})
        res = await jobs.revalidate(db, deps, user, None, [body.kind])
        await jobs.auto_commit_cleared(db, deps, user, res.get("job_ids") or [])
        return {"internal_id": internal_id, "label": fields["name"], **res}

    @r.post("/pending/revalidate")
    async def pending_revalidate(body: RowsIn, user: dict = Depends(viewer)):
        return await jobs.revalidate(db, deps, user, body.row_ids or None)

    @r.get("/master-links")
    async def master_links(user: dict = Depends(viewer)):
        q = {} if is_super(user) else {"company_id": {"$in": [company_of(user), ""]}}
        rows = await db.pi_master_links.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
        m = await masters_for(user, scope_of(user))
        for x in rows:
            x["kind_label"] = KIND_LABEL.get(x["kind"], x["kind"])
            x["valid"] = (x["internal_id"] == masters_mod.IGNORE
                          or x["kind"] in ("batch", "candidate")
                          or bool(m.row(x["kind"], x["internal_id"])))
        return rows

    @r.delete("/master-links/{lid}")
    async def delete_master_link(lid: str, user: dict = Depends(viewer)):
        if user.get("role") not in CONFIG_ROLES:
            raise HTTPException(403, "Only an Admin can remove a saved master mapping.")
        q = {"id": lid}
        if not is_super(user):
            q["company_id"] = company_of(user)
        res = await db.pi_master_links.delete_one(q)
        if not res.deleted_count:
            raise HTTPException(404, "Saved mapping not found")
        return {"ok": True}

    # ------------------------------------------------------------ reconciliation
    @r.get("/reconciliation")
    async def reconciliation(status: Optional[str] = None, entity: Optional[str] = None,
                             skip: int = 0, limit: int = 50, user: dict = Depends(viewer)):
        if user.get("role") not in FINANCE_UPLOAD | {"manager", "senior_manager"}:
            raise HTTPException(403, "Only finance roles can see the import reconciliation.")
        q = dict(cq(user))
        if status and status != "all":
            q["status"] = status
        if entity:
            q["entity"] = entity
        total = await db.pi_recon.count_documents(q)
        rows = await db.pi_recon.find(q, {"_id": 0}).sort("created_at", -1).skip(
            max(0, skip)).limit(max(1, min(limit, 200))).to_list(200)
        sums = {"portal": 0.0, "mashara": 0.0, "difference": 0.0}
        async for g in db.pi_recon.aggregate([{"$match": q}, {"$group": {
                "_id": None, "p": {"$sum": "$portal_amount"}, "m": {"$sum": "$mashara_amount"},
                "d": {"$sum": "$difference"}}}]):
            sums = {"portal": round(g["p"] or 0, 2), "mashara": round(g["m"] or 0, 2),
                    "difference": round(g["d"] or 0, 2)}
        return {"total": total, "rows": rows, "sums": sums}

    @r.get("/reconciliation.csv")
    async def reconciliation_csv(user: dict = Depends(viewer)):
        if user.get("role") not in FINANCE_UPLOAD | {"manager", "senior_manager"}:
            raise HTTPException(403, "Only finance roles can export the import reconciliation.")
        rows = await db.pi_recon.find(cq(user), {"_id": 0}).sort("created_at", -1).to_list(20000)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Portal", "Type", "Reference", "Milestone", "Portal amount", "Mashara amount",
                    "Difference", "Mashara reference", "TDS", "Status", "Date"])
        for x in rows:
            w.writerow([x["portal"].upper(), x["entity"], x.get("portal_reference"),
                        x.get("milestone"), x["portal_amount"], x["mashara_amount"],
                        x["difference"], x.get("mashara_reference"), x.get("tds_deducted"),
                        x["status"], x.get("portal_date")])
        return Response(content=buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition":
                                 'attachment; filename="import-reconciliation.csv"'})

    # ------------------------------------------------------------ settings
    @r.put("/settings")
    async def save_settings(body: SettingsIn, user: dict = Depends(viewer)):
        if user.get("role") not in CONFIG_ROLES:
            raise HTTPException(403, "Only an Admin can change import settings.")
        if body.import_mode not in ("auto", "review"):
            raise HTTPException(400, "Import mode must be Automatic or Review before import.")
        bad = [p for p in body.portal_priority if p not in PORTALS]
        if bad:
            raise HTTPException(400, f"Unknown portal: {', '.join(bad)}")
        bad = [k for k in body.auto_approve_reports if k not in catalog.BY_KEY]
        if bad:
            raise HTTPException(400, f"Unknown report: {', '.join(bad)}")
        risky = [k for k in body.auto_approve_reports
                 if catalog.BY_KEY[k]["entity"] in (catalog.FINANCIAL_ENTITIES | {"bank_guarantee"})]
        if risky:
            raise HTTPException(400, "Financial reports always need a person to approve them: "
                                     + ", ".join(catalog.BY_KEY[k]["label"] for k in risky))
        await db.pi_settings.update_one({"company_id": company_of(user)}, {"$set": {
            **body.model_dump(), "updated_at": jobs.now_iso(), "updated_by": user["id"]}},
            upsert=True)
        return {"ok": True}

    async def startup():
        await jobs.ensure_indexes(db)

    return r, startup
