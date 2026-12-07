"""HTTP API for the Monthly IN-OUT Report Generator (mounted under /api/inout)."""
from __future__ import annotations

import asyncio
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import engine, pdf, sheet
from .store import (REPORT_ROLES, Store, centre_ids, company_of, ensure_indexes, is_super,
                    may_use_centre, new_id, now_ist, now_iso, scope)

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PDF_MIME = "application/pdf"
MAX_ROWS = 1000


class RowIn(BaseModel):
    code: str = ""
    name: str = ""
    absent_days: int | None = None


class ReportIn(BaseModel):
    config: dict = Field(default_factory=dict)
    rows: List[RowIn] = Field(default_factory=list)
    source: str = "Manual entry"


class CorrectionIn(BaseModel):
    row_id: str
    date: str
    status: str
    in_time: str = ""
    out_time: str = ""
    remark: str = ""


def build(deps: dict):
    db = deps["db"]
    store = Store(deps)
    r = APIRouter(prefix="/api/inout", tags=["inout-report"])

    async def report_user(request: Request) -> dict:
        user = await deps["get_current_user"](request)
        user = await deps["enrich_user"](user)
        if user.get("role") not in REPORT_ROLES:
            raise HTTPException(403, "The IN-OUT Report Generator is open to administrators, "
                                     "managers and centre staff only.")
        return user

    U = Depends(report_user)

    async def centres_for(user: dict, company_id: str = "") -> list:
        q: dict = {}
        if is_super(user):
            if company_id:
                q["company_id"] = company_id
        else:
            q["company_id"] = company_of(user) or "__none__"
            if user.get("role") == "center_manager":
                q["id"] = {"$in": centre_ids(user) or ["__none__"]}
        rows = await db.centers.find(q, {"_id": 0, "id": 1, "name": 1, "center_code": 1,
                                         "company_id": 1, "address": 1, "city": 1, "state": 1,
                                         "pincode": 1}).sort("name", 1).to_list(500)
        return [c for c in rows if (c.get("name") or c.get("center_code"))]

    # ------------------------------------------------------------------ meta & masters
    @r.get("/meta")
    async def meta(user: dict = U):
        companies = []
        if is_super(user):
            companies = await db.companies.find({}, {"_id": 0, "id": 1, "name": 1,
                                                     "company_code": 1}).sort("name",
                                                                              1).to_list(300)
        else:
            cur = await db.companies.find_one({"id": company_of(user)},
                                              {"_id": 0, "id": 1, "name": 1, "company_code": 1})
            companies = [cur] if cur else []
        return {"role": user.get("role"), "is_super": is_super(user),
                "company_id": company_of(user), "companies": companies,
                "defaults": engine.DEFAULTS, "statuses": engine.STATUSES,
                "weekdays": engine.WEEK_LABELS, "max_rows": MAX_ROWS,
                "papers": ["A4", "A3", "LEGAL"]}

    @r.get("/masters/centers")
    async def masters_centers(company_id: str = "", user: dict = U):
        return await centres_for(user, company_id)

    @r.get("/masters/batches")
    async def masters_batches(center_id: str = "", user: dict = U):
        if center_id and not may_use_centre(user, center_id):
            raise HTTPException(403, "That centre is not mapped to you.")
        q: dict = {}
        if center_id:
            q["center_id"] = center_id
        else:
            allowed = [c["id"] for c in await centres_for(user)]
            q["center_id"] = {"$in": allowed or ["__none__"]}
        rows = await db.batches.find(q, {"_id": 0, "id": 1, "name": 1, "project_id": 1,
                                         "center_id": 1, "start_date": 1, "end_date": 1,
                                         "job_roles": 1,
                                         "total_beneficiaries": 1}).sort("created_at",
                                                                         -1).to_list(400)
        pids = {b.get("project_id") for b in rows if b.get("project_id")}
        projects = {}
        async for p in db.projects.find({"id": {"$in": list(pids)}},
                                        {"_id": 0, "id": 1, "name": 1, "entity_uid": 1}):
            projects[p["id"]] = p
        for b in rows:
            proj = projects.get(b.get("project_id")) or {}
            b["project_name"] = proj.get("name", "")
            b["project_code"] = proj.get("entity_uid", "")
            b["job_role_names"] = [j.get("job_role") for j in (b.get("job_roles") or [])
                                   if j.get("job_role")]
        return rows

    @r.get("/masters/batch/{bid}")
    async def master_batch(bid: str, user: dict = U):
        batch = await db.batches.find_one({"id": bid}, {"_id": 0})
        if not batch:
            raise HTTPException(404, "Batch not found")
        if not may_use_centre(user, batch.get("center_id") or ""):
            raise HTTPException(403, "That batch belongs to a centre you are not mapped to.")
        centre = await db.centers.find_one({"id": batch.get("center_id")}, {"_id": 0}) or {}
        if not is_super(user) and centre.get("company_id") not in (company_of(user), None, ""):
            raise HTTPException(403, "That batch belongs to another company.")
        project = await db.projects.find_one({"id": batch.get("project_id")}, {"_id": 0}) or {}
        company = await db.companies.find_one({"id": centre.get("company_id")}, {"_id": 0}) or {}
        candidates = await db.candidates.count_documents({"batch_id": bid,
                                                          "is_deleted": {"$ne": True}})
        address = ", ".join([p for p in [centre.get("address"), centre.get("city"),
                                         centre.get("pincode")] if p])
        return {"batch": {"id": batch["id"], "name": batch.get("name", ""),
                          "start_date": batch.get("start_date", ""),
                          "end_date": batch.get("end_date", ""),
                          "job_role_names": [j.get("job_role") for j in (batch.get("job_roles")
                                                                         or []) if j.get("job_role")],
                          "candidates": candidates},
                "prefill": {"company_id": centre.get("company_id", ""),
                            "company_name": company.get("name", ""),
                            "department": project.get("name", ""),
                            "center_id": centre.get("id", ""),
                            "center_name": centre.get("name", ""),
                            "center_address": address,
                            "district": centre.get("city", ""), "state": centre.get("state", ""),
                            "course_name": (batch.get("job_roles") or [{}])[0].get("job_role", ""),
                            "batch_id": batch["id"], "batch_label": batch.get("name", "")}}

    @r.get("/masters/candidates")
    async def masters_candidates(batch_id: str, user: dict = U):
        batch = await db.batches.find_one({"id": batch_id}, {"_id": 0, "center_id": 1})
        if not batch:
            raise HTTPException(404, "Batch not found")
        if not may_use_centre(user, batch.get("center_id") or ""):
            raise HTTPException(403, "That batch belongs to a centre you are not mapped to.")
        rows = await db.candidates.find({"batch_id": batch_id, "is_deleted": {"$ne": True}},
                                        {"_id": 0, "candidate_id": 1, "name": 1}).sort("name",
                                                                                       1).to_list(2000)
        return sheet.normalise([{"code": c.get("candidate_id", ""), "name": c.get("name", "")}
                                for c in rows])

    # ------------------------------------------------------------------ candidate input
    @r.get("/candidate-template.xlsx")
    async def candidate_template(user: dict = U):
        data = await asyncio.to_thread(sheet.blank_template)
        return Response(data, media_type=XLSX_MIME, headers={
            "Content-Disposition": 'attachment; filename="Mashara_IN_OUT_Candidates.xlsx"'})

    @r.post("/candidates/parse")
    async def parse_candidates(file: UploadFile = File(...), user: dict = U):
        raw = await file.read()
        try:
            rows = await asyncio.to_thread(sheet.read_candidates, raw, file.filename or "")
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        if not rows:
            raise HTTPException(400, "No trainee row was found in that file.")
        if len(rows) > MAX_ROWS:
            raise HTTPException(400, f"That sheet has {len(rows)} rows — the limit for one report "
                                     f"is {MAX_ROWS}.")
        return {**sheet.normalise(rows), "source": f"Excel import · {file.filename}"}

    # ------------------------------------------------------------------ reports
    async def _resolve_scope(body_cfg: dict, user: dict) -> dict:
        cfg = dict(body_cfg or {})
        center_id = cfg.get("center_id") or ""
        if center_id:
            centre = await db.centers.find_one({"id": center_id}, {"_id": 0}) or {}
            if not centre:
                raise HTTPException(400, "That centre no longer exists.")
            if not may_use_centre(user, center_id):
                raise HTTPException(403, "That centre is not mapped to you.")
            if not is_super(user) and centre.get("company_id") != company_of(user):
                raise HTTPException(403, "That centre belongs to another company.")
            cfg.setdefault("center_name", centre.get("name", ""))
            cfg["company_id"] = centre.get("company_id") or cfg.get("company_id") or ""
        if not is_super(user):
            cfg["company_id"] = company_of(user)
        if not cfg.get("company_id"):
            raise HTTPException(400, "Choose the company the report belongs to.")
        if user.get("role") == "center_manager" and not cfg.get("center_id"):
            raise HTTPException(400, "Choose the centre this report belongs to.")
        return cfg

    @r.post("/reports", status_code=201)
    async def create_report(body: ReportIn, user: dict = U):
        cfg = await _resolve_scope(body.config, user)
        rows = sheet.normalise([row.model_dump() for row in body.rows])
        if len(rows["rows"]) > MAX_ROWS:
            raise HTTPException(400, f"A report can hold up to {MAX_ROWS} trainees.")
        try:
            days = engine.period(cfg)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        doc = {"id": new_id(), "report_no": f"IOR/{now_ist()[6:10]}/{new_id()[:6].upper()}",
               "company_id": cfg["company_id"], "center_id": cfg.get("center_id", ""),
               "batch_id": cfg.get("batch_id", ""), "month": int(cfg.get("month") or 0),
               "year": int(cfg.get("year") or 0), "config": cfg, "status": "draft",
               "source": body.source, "version": 0, "verification_status": "unverified",
               "candidate_count": len(rows["rows"]), "days": [d.isoformat() for d in days],
               "labels": [engine.day_label(d) for d in days],
               "counters": {}, "exceptions": [], "duplicates": rows["duplicates"],
               "created_at": now_iso(), "created_at_ist": now_ist(),
               "created_by": user["id"],
               "created_by_name": user.get("name") or user.get("email"),
               "generated_at": "", "generated_at_ist": "", "generated_by_name": ""}
        await db.ior_reports.insert_one(dict(doc))
        await _save_rows(doc["id"], rows["rows"])
        await store.audit(user, "draft_saved", doc["id"],
                          f"{len(rows['rows'])} trainee(s), {len(days)} day(s)")
        doc.pop("_id", None)
        return {**doc, "row_check": rows}

    async def _save_rows(report_id: str, rows: list, scheduled: list | None = None):
        await db.ior_rows.delete_many({"report_id": report_id})
        if scheduled is None:
            payload = [{"id": new_id(), "report_id": report_id, "sr": row["sr"],
                        "code": row["code"], "name": row["name"],
                        "absent_days": row.get("absent_days"), "days": {}} for row in rows]
        else:
            payload = [{"id": new_id(), "report_id": report_id, "sr": row["sr"],
                        "code": row["code"], "name": row["name"],
                        "absent_days": row.get("absent_days"), "days": row.get("days") or {}}
                       for row in scheduled]
        if payload:
            await db.ior_rows.insert_many(payload)

    @r.put("/reports/{rid}")
    async def update_report(rid: str, body: ReportIn, user: dict = U):
        doc = await store.report(rid, user)
        if doc["status"] == "generated":
            raise HTTPException(400, "This report is already generated — start a new one or use "
                                     "a correction with a remark.")
        cfg = await _resolve_scope(body.config, user)
        rows = sheet.normalise([row.model_dump() for row in body.rows])
        try:
            days = engine.period(cfg)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        await db.ior_reports.update_one({"id": rid}, {"$set": {
            "config": cfg, "company_id": cfg["company_id"], "center_id": cfg.get("center_id", ""),
            "batch_id": cfg.get("batch_id", ""), "month": int(cfg.get("month") or 0),
            "year": int(cfg.get("year") or 0), "candidate_count": len(rows["rows"]),
            "days": [d.isoformat() for d in days],
            "labels": [engine.day_label(d) for d in days], "duplicates": rows["duplicates"],
            "source": body.source, "updated_at": now_iso()}})
        await _save_rows(rid, rows["rows"])
        await store.audit(user, "draft_updated", rid, f"{len(rows['rows'])} trainee(s)")
        return {**await store.report(rid, user), "row_check": rows}

    @r.post("/reports/{rid}/generate")
    async def generate_report(rid: str, user: dict = U):
        doc = await store.report(rid, user)
        rows = await db.ior_rows.find({"report_id": rid}, {"_id": 0}).sort("sr", 1).to_list(MAX_ROWS)
        if not rows:
            raise HTTPException(400, "Add the trainee list before generating the report.")
        incomplete = [r for r in rows if not r.get("code") or not r.get("name")]
        if incomplete:
            raise HTTPException(400, f"{len(incomplete)} row(s) still need a beneficiary code and "
                                     f"a name.")
        cfg = doc["config"]
        try:
            built = await asyncio.to_thread(engine.build, rows, cfg, None)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        exceptions = engine.validate(built["days"], built["rows"], cfg)
        dup = engine.duplicate_report(built["days"], built["rows"])
        version = int(doc.get("version") or 0) + 1
        report = {**doc, "days": built["days"], "labels": built["labels"], "version": version,
                  "generated_at_ist": now_ist()}
        data = await asyncio.to_thread(pdf.render, report, built["days"], built["labels"],
                                       built["rows"])
        xls = await asyncio.to_thread(sheet.report_xlsx, report, built["days"], built["labels"],
                                      built["rows"])
        stem = f"IN-OUT-{(cfg.get('batch_label') or cfg.get('center_name') or 'report')}"
        stem = stem.replace(" ", "_")[:60]
        pdf_ref = await store.put("pdf", f"{stem}.pdf", data, PDF_MIME)
        xls_ref = await store.put("xlsx", f"{stem}.xlsx", xls, XLSX_MIME)
        await _save_rows(rid, [], built["rows"])
        patch = {"status": "generated", "version": version, "days": built["days"],
                 "labels": built["labels"], "seed": built["seed"],
                 "counters": {"candidates": len(rows), "total_days": built["total_days"],
                              "working_days": built["working_days"],
                              "exceptions": len(exceptions),
                              "max_repeat_pct": dup["max_repeat_pct"]},
                 "exceptions": exceptions[:300], "duplicate_check": dup,
                 "pdf": pdf_ref, "xlsx": xls_ref, "generated_at": now_iso(),
                 "generated_at_ist": now_ist(), "generated_by": user["id"],
                 "generated_by_name": user.get("name") or user.get("email")}
        await db.ior_reports.update_one({"id": rid}, {"$set": patch})
        await store.audit(user, "report_generated", rid,
                          f"Version {version} · {len(rows)} trainee(s) · "
                          f"{built['working_days']} working day(s) · "
                          f"{len(exceptions)} exception(s) · busiest repeat "
                          f"{dup['max_repeat_pct']}%")
        return {**doc, **patch}

    @r.get("/reports")
    async def list_reports(center_id: str = "", batch_id: str = "", month: int = 0, year: int = 0,
                           status: str = "", limit: int = 50, user: dict = U):
        q = {**scope(user), "deleted": {"$ne": True}}
        if center_id:
            q["center_id"] = center_id
        if batch_id:
            q["batch_id"] = batch_id
        if month:
            q["month"] = month
        if year:
            q["year"] = year
        if status:
            q["status"] = status
        return await db.ior_reports.find(q, {"_id": 0, "exceptions": 0}).sort(
            "created_at", -1).to_list(min(limit, 200))

    @r.get("/reports/{rid}")
    async def get_report(rid: str, user: dict = U):
        doc = await store.report(rid, user)
        rows = await db.ior_rows.find({"report_id": rid}, {"_id": 0}).sort("sr", 1).to_list(MAX_ROWS)
        return {**doc, "rows": rows}

    @r.get("/reports/{rid}/pdf")
    async def report_pdf(rid: str, download: bool = False, user: dict = U):
        doc = await store.report(rid, user)
        if not (doc.get("pdf") or {}).get("path"):
            raise HTTPException(404, "This report has not been generated yet.")
        data, _ = await store.get(doc["pdf"]["path"])
        if download:
            await store.audit(user, "pdf_downloaded", rid, doc["pdf"]["filename"])
        return Response(data, media_type=PDF_MIME, headers={
            "Content-Disposition": f'{"attachment" if download else "inline"}; '
                                   f'filename="{doc["pdf"]["filename"]}"'})

    @r.get("/reports/{rid}/excel")
    async def report_excel(rid: str, user: dict = U):
        doc = await store.report(rid, user)
        if not (doc.get("xlsx") or {}).get("path"):
            raise HTTPException(404, "This report has not been generated yet.")
        data, _ = await store.get(doc["xlsx"]["path"])
        await store.audit(user, "excel_downloaded", rid, doc["xlsx"]["filename"])
        return Response(data, media_type=XLSX_MIME, headers={
            "Content-Disposition": f'attachment; filename="{doc["xlsx"]["filename"]}"'})

    @r.post("/reports/{rid}/corrections")
    async def correct_cell(rid: str, body: CorrectionIn, user: dict = U):
        doc = await store.report(rid, user)
        if doc["status"] != "generated":
            raise HTTPException(400, "Generate the report before correcting a cell.")
        if not body.remark.strip():
            raise HTTPException(400, "A correction needs a remark saying why it was made.")
        if body.status not in engine.STATUSES:
            raise HTTPException(400, "Unknown attendance status.")
        if body.date not in (doc.get("days") or []):
            raise HTTPException(400, "That date is outside this report.")
        row = await db.ior_rows.find_one({"id": body.row_id, "report_id": rid}, {"_id": 0})
        if not row:
            raise HTTPException(404, "Trainee row not found")
        before = (row.get("days") or {}).get(body.date) or {}
        cell = {"status": body.status,
                "in": body.in_time if body.status == "P" else "",
                "out": body.out_time if body.status == "P" else "",
                "corrected": True, "remark": body.remark.strip(),
                "corrected_by": user.get("name") or user.get("email"), "corrected_at": now_ist()}
        if body.status == "P" and not (body.in_time and body.out_time):
            raise HTTPException(400, "A present day needs both an IN and an OUT time.")
        await db.ior_rows.update_one({"id": body.row_id}, {"$set": {f"days.{body.date}": cell}})
        await store.audit(user, "cell_corrected", rid,
                          f"{row.get('code')} on {body.date}: "
                          f"{before.get('status', '—')} {before.get('in', '')}-"
                          f"{before.get('out', '')} → {body.status} {cell['in']}-{cell['out']} "
                          f"({body.remark.strip()})")
        return {"ok": True, "cell": cell,
                "note": "Press Generate again to rebuild the PDF with this correction."}

    @r.post("/reports/{rid}/rebuild")
    async def rebuild_pdf(rid: str, user: dict = U):
        """Re-render the PDF and Excel from the stored (and corrected) attendance."""
        doc = await store.report(rid, user)
        if doc["status"] != "generated":
            raise HTTPException(400, "Generate the report first.")
        rows = await db.ior_rows.find({"report_id": rid}, {"_id": 0}).sort("sr", 1).to_list(MAX_ROWS)
        cfg = doc["config"]
        exceptions = engine.validate(doc["days"], rows, cfg)
        dup = engine.duplicate_report(doc["days"], rows)
        version = int(doc.get("version") or 0) + 1
        report = {**doc, "version": version, "generated_at_ist": now_ist()}
        data = await asyncio.to_thread(pdf.render, report, doc["days"], doc["labels"], rows)
        xls = await asyncio.to_thread(sheet.report_xlsx, report, doc["days"], doc["labels"], rows)
        stem = (doc.get("pdf") or {}).get("filename", "IN-OUT-report.pdf").rsplit(".", 1)[0]
        pdf_ref = await store.put("pdf", f"{stem}.pdf", data, PDF_MIME)
        xls_ref = await store.put("xlsx", f"{stem}.xlsx", xls, XLSX_MIME)
        patch = {"version": version, "pdf": pdf_ref, "xlsx": xls_ref,
                 "exceptions": exceptions[:300], "duplicate_check": dup,
                 "counters": {**(doc.get("counters") or {}), "exceptions": len(exceptions),
                              "max_repeat_pct": dup["max_repeat_pct"]},
                 "generated_at": now_iso(), "generated_at_ist": now_ist(),
                 "generated_by": user["id"],
                 "generated_by_name": user.get("name") or user.get("email")}
        await db.ior_reports.update_one({"id": rid}, {"$set": patch})
        await store.audit(user, "report_rebuilt", rid, f"Version {version} after corrections")
        return {**doc, **patch}

    @r.post("/reports/{rid}/verify")
    async def verify_report(rid: str, user: dict = U):
        doc = await store.report(rid, user)
        if doc["status"] != "generated":
            raise HTTPException(400, "Generate the report before verifying it.")
        await db.ior_reports.update_one({"id": rid}, {"$set": {
            "verification_status": "verified", "verified_by": user["id"],
            "verified_by_name": user.get("name") or user.get("email"),
            "verified_at_ist": now_ist()}})
        await store.audit(user, "report_verified", rid, "Marked as verified")
        return await store.report(rid, user)

    @r.delete("/reports/{rid}")
    async def delete_report(rid: str, user: dict = U):
        doc = await store.report(rid, user)
        if doc["status"] == "generated":
            raise HTTPException(400, "A generated report is kept for the record. Create a new one "
                                     "instead.")
        await db.ior_reports.update_one({"id": rid}, {"$set": {"deleted": True,
                                                               "deleted_at": now_iso()}})
        await store.audit(user, "draft_deleted", rid, "Draft removed")
        return {"ok": True}

    @r.get("/audit")
    async def audit_log(report_id: str = "", limit: int = 100, user: dict = U):
        q: dict = {} if is_super(user) else {"company_id": company_of(user)}
        if report_id:
            await store.report(report_id, user)
            q = {"report_id": report_id}
        return await db.ior_audit.find(q, {"_id": 0}).sort("at", -1).to_list(min(limit, 300))

    async def startup():
        await ensure_indexes(db)

    return r, startup
