"""Background generation: one run turns a validated sheet into finished PDFs."""
from __future__ import annotations

import asyncio
import io
import logging
import zipfile

from . import render, sheets
from .store import new_id, now_iso, safe_name

log = logging.getLogger("docstudio")
BATCH = 25
DRAFT_NOTE = "DRAFT - NOT FOR ISSUE"


def file_name_for(pattern: str, rec: dict, employer: str, category: str) -> str:
    out = (pattern or "{candidate_id}_{candidate_name}_{employer}_{document_type}")
    for token, value in (("candidate_id", rec.get("candidate_id")),
                         ("candidate_name", rec.get("candidate_name")),
                         ("employee_id", rec.get("employee_id")),
                         ("employer", employer), ("document_type", category),
                         ("salary_month", rec.get("salary_month"))):
        out = out.replace("{" + token + "}", safe_name(value, ""))
    out = "_".join(p for p in out.split("_") if p)
    return f"{out or 'document'}.pdf"


class Generator:
    def __init__(self, store, user: dict, run: dict):
        self.s = store
        self.db = store.db
        self.user = user
        self.run = run
        self._bg: dict = {}        # letterhead path -> bytes
        self._tpl: dict = {}       # template id -> doc
        self._photos: dict = {}    # match key -> bytes

    async def background(self, path: str) -> bytes:
        if path not in self._bg:
            data, _ = await self.s.get(path)
            self._bg[path] = data
        return self._bg[path]

    async def template_for(self, employer_id: str, category_key: str, forced: str = "") -> dict:
        key = forced or f"{employer_id}|{category_key}"
        if key in self._tpl:
            return self._tpl[key]
        q = {"company_id": self.run["company_id"], "status": "published"}
        if forced:
            q["id"] = forced
        else:
            q.update({"employer_id": employer_id, "category_key": category_key})
        doc = await self.db.ds_templates.find_one(
            q, {"_id": 0}, sort=[("is_default", -1), ("published_at", -1)])
        self._tpl[key] = doc or {}
        return self._tpl[key]

    async def photo_for(self, rec: dict) -> bytes | None:
        for field in ("candidate_id", "employee_id"):
            k = str(rec.get(field) or "").strip().lower()
            if not k:
                continue
            if k in self._photos:
                return self._photos[k]
            doc = await self.db.ds_photos.find_one(
                {"company_id": self.run["company_id"], "match_key": k}, {"_id": 0, "path": 1})
            if doc:
                data, _ = await self.s.get(doc["path"])
                self._photos[k] = data
                return data
        return None

    async def one(self, row: dict, employers: dict, categories: dict, settings: dict) -> dict:
        rec = row["data"]
        run = self.run
        if run["mode"] == "auto":
            key = str(rec.get("employer_id") or "").strip().lower() \
                or str(rec.get("employer_name") or "").strip().lower()
            employer = employers.get(key)
            if not employer:
                raise ValueError(f"Employer “{rec.get('employer_id') or rec.get('employer_name')}” "
                                 "is not in the Employer Master — nothing was substituted.")
            cat_key = sheets.norm_header(rec.get("document_category")) or run["category_key"]
            if cat_key not in categories:
                raise ValueError(f"Document category “{rec.get('document_category')}” does not exist.")
            tpl = await self.template_for(employer["id"], cat_key)
            if not tpl:
                raise ValueError(f"{employer['name']} has no published {categories[cat_key]['label']} "
                                 "template — publish one and run this row again.")
        else:
            employer = employers.get(str(run["employer_id"]).lower()) or \
                await self.db.ds_employers.find_one({"id": run["employer_id"]}, {"_id": 0})
            cat_key = run["category_key"]
            tpl = await self.template_for(run["employer_id"], cat_key, run.get("template_id") or "")
            if not tpl:
                raise ValueError("That template is no longer published.")
        if employer.get("status") == "inactive":
            raise ValueError(f"{employer['name']} is inactive, so no document is issued on its name.")

        images = {}
        layout = tpl.get("published_placeholders") or tpl.get("placeholders") or []
        if any((p.get("kind") == "image") for p in layout):
            blob = await self.photo_for(rec)
            if blob:
                for p in layout:
                    if p.get("kind") == "image":
                        images[p.get("field")] = blob

        values = dict(rec)
        values.setdefault("employer_name", employer.get("name", ""))
        values.setdefault("employer_address", employer.get("address", ""))
        values.setdefault("signatory_name", employer.get("signatory_name", ""))
        values.setdefault("signatory_designation", employer.get("signatory_designation", ""))

        background = await self.background(tpl["letterhead_path"])
        draft = DRAFT_NOTE if run.get("draft") else ""
        pdf, warnings = await asyncio.to_thread(
            render.render, background, layout, values, images, draft)
        name = file_name_for(settings["file_name_pattern"], rec, employer.get("name", ""),
                             categories.get(cat_key, {}).get("label", cat_key))
        stored = await self.s.put("generated", name, pdf, "application/pdf")
        return {"employer_id": employer["id"], "employer_name": employer.get("name", ""),
                "category_key": cat_key,
                "category_label": categories.get(cat_key, {}).get("label", cat_key),
                "template_id": tpl["id"], "template_name": tpl.get("name", ""),
                "template_version": tpl.get("version", 1), "file_name": name,
                "path": stored["path"], "size": stored["size"], "warnings": warnings,
                "draft": bool(run.get("draft"))}


async def execute(store, deps, user: dict, run_id: str, row_nos: list | None = None):
    """Generate (or regenerate) the documents of a run. Safe to call again for retries."""
    db = store.db
    run = await db.ds_runs.find_one({"id": run_id}, {"_id": 0})
    if not run:
        return
    try:
        await db.ds_runs.update_one({"id": run_id}, {"$set": {
            "status": "running", "started_at": now_iso(),
            "progress": {"done": 0, "total": run["counters"].get("rows", 0), "message": "Starting"}}})
        settings = await store.settings_for(user)
        employers = {}
        async for e in db.ds_employers.find({"company_id": run["company_id"]}, {"_id": 0}):
            for k in (e.get("employer_code"), e.get("name"), e["id"]):
                if k:
                    employers[str(k).strip().lower()] = e
        categories = {}
        async for c in db.ds_categories.find({"company_id": run["company_id"]}, {"_id": 0}):
            categories[c["key"]] = c

        q = {"sheet_id": run["sheet_id"], "excluded": {"$ne": True}}
        if row_nos:
            q["row_no"] = {"$in": list(row_nos)}
        rows = await db.ds_sheet_rows.find(q, {"_id": 0}).sort("row_no", 1).to_list(5000)
        gen = Generator(store, user, run)
        done = ok = failed = 0
        for start in range(0, len(rows), BATCH):
            for row in rows[start:start + BATCH]:
                base = {"id": new_id(), "company_id": run["company_id"], "run_id": run_id,
                        "row_no": row["row_no"], "candidate_id": row["data"].get("candidate_id", ""),
                        "candidate_name": row["data"].get("candidate_name", ""),
                        "created_at": now_iso(), "created_by": user["id"]}
                try:
                    made = await gen.one(row, employers, categories, settings)
                    doc = {**base, **made, "status": "generated", "error": ""}
                    ok += 1
                except Exception as exc:  # noqa: BLE001
                    doc = {**base, "status": "failed", "error": str(exc)[:400],
                           "employer_id": "", "employer_name": "",
                           "category_key": run["category_key"], "file_name": "", "path": ""}
                    failed += 1
                await db.ds_documents.update_one({"run_id": run_id, "row_no": row["row_no"]},
                                                 {"$set": doc}, upsert=True)
                done += 1
            await db.ds_runs.update_one({"id": run_id}, {"$set": {
                "progress": {"done": done, "total": len(rows),
                             "message": f"{done} of {len(rows)} prepared"}}})
            await asyncio.sleep(0)

        total_ok = await db.ds_documents.count_documents({"run_id": run_id, "status": "generated"})
        total_bad = await db.ds_documents.count_documents({"run_id": run_id, "status": "failed"})
        await db.ds_runs.update_one({"id": run_id}, {"$set": {
            "status": "done" if not total_bad else "partial",
            "counters.generated": total_ok, "counters.failed": total_bad,
            "finished_at": now_iso(),
            "progress": {"done": done, "total": len(rows), "message": "Finished"}}})
        await store.audit(user, "run_generated", "run", run_id,
                          f"Generated {ok} document(s), {failed} failed")
    except Exception as exc:  # noqa: BLE001
        log.exception("docstudio run failed")
        await db.ds_runs.update_one({"id": run_id}, {"$set": {
            "status": "failed", "error": str(exc)[:400],
            "progress": {"done": 0, "total": 0, "message": str(exc)[:200]}}})


async def build_zip(store, docs: list, label: str) -> dict:
    """Pack finished PDFs into one ZIP and keep it in storage for download."""
    buf = io.BytesIO()
    used: dict = {}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for d in docs:
            if d.get("status") != "generated" or not d.get("path"):
                continue
            data, _ = await store.get(d["path"])
            name = d.get("file_name") or f"{d['id']}.pdf"
            if name in used:
                used[name] += 1
                stem, _, ext = name.rpartition(".")
                name = f"{stem}_{used[name]}.{ext}"
            else:
                used[name] = 1
            folder = safe_name(d.get("employer_name"), "employer")
            zf.writestr(f"{folder}/{name}", data)
    return await store.put("zips", f"{safe_name(label, 'documents')}.zip", buf.getvalue(),
                           "application/zip")
