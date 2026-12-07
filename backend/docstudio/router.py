"""HTTP API for Mashara Documents Studio (mounted by server.py under /api/docstudio)."""
from __future__ import annotations

import asyncio
import csv
import io
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import catalog, render, runs, sheets
from .store import (STUDIO_ROLES, Store, company_of, ensure_indexes, is_super, new_id, now_iso,
                    safe_name, scope)

PDF = "application/pdf"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class EmployerIn(BaseModel):
    employer_code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    address: str = ""
    city: str = ""
    state: str = ""
    pincode: str = ""
    contact_person: str = ""
    contact_email: str = ""
    contact_phone: str = ""
    signatory_name: str = ""
    signatory_designation: str = ""
    gstin: str = ""
    status: str = "active"


class CategoryIn(BaseModel):
    label: str = Field(min_length=1)
    key: str = ""
    fields: List[str] = Field(default_factory=list)
    financial: bool = False
    status: str = "active"


class TemplateIn(BaseModel):
    employer_id: str
    category_key: str
    name: str = Field(min_length=1)
    letterhead_id: str


class DesignIn(BaseModel):
    name: str = ""
    placeholders: List[dict] = Field(default_factory=list)
    notes: str = ""


class MappingIn(BaseModel):
    mapping: List[dict]


class AuthoriseIn(BaseModel):
    confirmed: bool = False
    authorised_by: str = ""


class RunIn(BaseModel):
    sheet_id: str
    category_key: str
    mode: str = "manual"            # manual | auto
    employer_id: str = ""
    template_id: str = ""
    row_nos: List[int] = Field(default_factory=list)


class DecisionIn(BaseModel):
    reason: str = ""


class SettingsIn(BaseModel):
    require_approval: bool = True
    retention_days: int = 90
    file_name_pattern: str = "{candidate_id}_{candidate_name}_{employer}_{document_type}"
    max_rows_per_run: int = 1000


class ZipIn(BaseModel):
    document_ids: List[str] = Field(default_factory=list)
    run_id: str = ""
    employer_id: str = ""
    category_key: str = ""
    candidate_id: str = ""


class AttachIn(BaseModel):
    match_key: str


def build(deps: dict):
    db = deps["db"]
    store = Store(deps)
    r = APIRouter(prefix="/api/docstudio", tags=["documents-studio"])

    async def studio_user(request: Request) -> dict:
        user = await deps["get_current_user"](request)
        user = await deps["enrich_user"](user)
        if user.get("role") not in STUDIO_ROLES:
            raise HTTPException(403, "Documents Studio is open to Super Admins and Company Admins "
                                     "only.")
        return user

    U = Depends(studio_user)

    async def own(coll: str, oid: str, user: dict, label: str) -> dict:
        return await store.one(coll, oid, user, label)

    async def categories_map(user: dict) -> dict:
        cid = company_of(user)
        if not await db.ds_categories.count_documents({"company_id": cid}):
            await db.ds_categories.insert_many(catalog.seed_docs(cid, user["id"]))
        out = {}
        async for c in db.ds_categories.find({"company_id": cid}, {"_id": 0}):
            out[c["key"]] = c
        return out

    # ------------------------------------------------------------------ meta
    @r.get("/meta")
    async def meta(user: dict = U):
        cats = await categories_map(user)
        return {
            "can_configure": True, "is_super": is_super(user), "company_id": company_of(user),
            "settings": await store.settings_for(user),
            "placeholders": list(catalog.BY_KEY.values())
                            + [catalog.field_meta(k) for k in catalog.EXTRA_LABELS],
            "categories": sorted(cats.values(), key=lambda c: c["label"]),
            "employers": await db.ds_employers.count_documents(scope(user)),
            "templates": await db.ds_templates.count_documents({**scope(user),
                                                                "status": "published"}),
        }

    @r.get("/dashboard")
    async def dashboard(user: dict = U):
        s = scope(user)
        runs_total = await db.ds_runs.count_documents(s)
        docs = await db.ds_documents.count_documents(s)
        generated = await db.ds_documents.count_documents({**s, "status": "generated"})
        failed = await db.ds_documents.count_documents({**s, "status": "failed"})
        pending = await db.ds_runs.count_documents({**s, "approval.status": "pending",
                                                    "status": {"$in": ["done", "partial"]}})
        by_employer = []
        async for g in db.ds_documents.aggregate([
                {"$match": {**s, "status": "generated"}},
                {"$group": {"_id": "$employer_name", "n": {"$sum": 1}}},
                {"$sort": {"n": -1}}, {"$limit": 8}]):
            by_employer.append({"employer": g["_id"] or "—", "documents": g["n"]})
        by_category = []
        async for g in db.ds_documents.aggregate([
                {"$match": {**s, "status": "generated"}},
                {"$group": {"_id": "$category_label", "n": {"$sum": 1}}},
                {"$sort": {"n": -1}}, {"$limit": 8}]):
            by_category.append({"category": g["_id"] or "—", "documents": g["n"]})
        recent = await db.ds_runs.find(s, {"_id": 0}).sort("created_at", -1).to_list(5)
        return {"employers": await db.ds_employers.count_documents(s),
                "active_employers": await db.ds_employers.count_documents({**s,
                                                                           "status": "active"}),
                "templates": await db.ds_templates.count_documents({**s, "status": "published"}),
                "runs": runs_total, "documents": docs, "generated": generated, "failed": failed,
                "pending_approval": pending, "photos": await db.ds_photos.count_documents(s),
                "vault": await db.ds_vault.count_documents(s),
                "by_employer": by_employer, "by_category": by_category, "recent_runs": recent}

    # ------------------------------------------------------------------ employers
    @r.get("/employers")
    async def list_employers(q: str = "", status: str = "", user: dict = U):
        query = scope(user)
        if status:
            query["status"] = status
        if q:
            rx = {"$regex": q.strip(), "$options": "i"}
            query["$or"] = [{"name": rx}, {"employer_code": rx}, {"contact_person": rx}]
        rows = await db.ds_employers.find(query, {"_id": 0}).sort("name", 1).to_list(500)
        ids = [e["id"] for e in rows]
        counts = {}
        async for g in db.ds_templates.aggregate([
                {"$match": {"employer_id": {"$in": ids}, "status": "published"}},
                {"$group": {"_id": "$employer_id", "n": {"$sum": 1}}}]):
            counts[g["_id"]] = g["n"]
        sheets_count = {}
        async for g in db.ds_letterheads.aggregate([
                {"$match": {"employer_id": {"$in": ids}}},
                {"$group": {"_id": "$employer_id", "n": {"$sum": 1}}}]):
            sheets_count[g["_id"]] = g["n"]
        for e in rows:
            e["templates"] = counts.get(e["id"], 0)
            e["letterheads"] = sheets_count.get(e["id"], 0)
        return rows

    @r.post("/employers", status_code=201)
    async def create_employer(body: EmployerIn, user: dict = U):
        cid = company_of(user)
        code = body.employer_code.strip()
        if await db.ds_employers.find_one({"company_id": cid,
                                           "employer_code": {"$regex": f"^{code}$",
                                                              "$options": "i"}}):
            raise HTTPException(409, f"Employer ID “{code}” is already in your list.")
        doc = {"id": new_id(), "company_id": cid, **body.model_dump(),
               "employer_code": code, "logo": None, "created_at": now_iso(),
               "created_by": user["id"],
               "created_by_name": user.get("name") or user.get("email")}
        await db.ds_employers.insert_one(dict(doc))
        await store.audit(user, "employer_created", "employer", doc["id"],
                          f"Added employer {doc['name']} ({code})")
        doc.pop("_id", None)
        return doc

    @r.put("/employers/{eid}")
    async def update_employer(eid: str, body: EmployerIn, user: dict = U):
        await own("ds_employers", eid, user, "Employer")
        await db.ds_employers.update_one({"id": eid}, {"$set": {
            **body.model_dump(), "employer_code": body.employer_code.strip(),
            "updated_at": now_iso(), "updated_by": user["id"]}})
        await store.audit(user, "employer_updated", "employer", eid, f"Updated {body.name}")
        return await db.ds_employers.find_one({"id": eid}, {"_id": 0})

    @r.delete("/employers/{eid}")
    async def delete_employer(eid: str, user: dict = U):
        emp = await own("ds_employers", eid, user, "Employer")
        if await db.ds_documents.count_documents({"employer_id": eid}):
            raise HTTPException(400, "Documents have already been issued on this employer — "
                                     "deactivate it instead so the history is kept.")
        await db.ds_employers.update_one({"id": eid}, {"$set": {
            "status": "archived", "archived_at": now_iso(), "archived_by": user["id"]}})
        await store.audit(user, "employer_archived", "employer", eid,
                          f"Archived {emp['name']} — its templates and letterheads are kept")
        return {"ok": True, "status": "archived"}

    @r.post("/employers/{eid}/logo")
    async def employer_logo(eid: str, file: UploadFile = File(...), user: dict = U):
        await own("ds_employers", eid, user, "Employer")
        data = await file.read()
        if len(data) > 4 * 1024 * 1024:
            raise HTTPException(413, "A logo must be under 4 MB.")
        ref = await store.put("logos", file.filename or "logo.png", data,
                              file.content_type or "image/png")
        await db.ds_employers.update_one({"id": eid}, {"$set": {"logo": ref}})
        await store.audit(user, "employer_logo", "employer", eid, "Uploaded a logo")
        return ref

    @r.get("/employers/{eid}/letterheads")
    async def list_letterheads(eid: str, user: dict = U):
        await own("ds_employers", eid, user, "Employer")
        return await db.ds_letterheads.find({"employer_id": eid, **scope(user)},
                                            {"_id": 0}).sort("created_at", -1).to_list(100)

    @r.post("/employers/{eid}/letterheads", status_code=201)
    async def add_letterhead(eid: str, file: UploadFile = File(...), name: str = Form(""),
                             authorised: bool = Form(False), user: dict = U):
        emp = await own("ds_employers", eid, user, "Employer")
        if not authorised:
            raise HTTPException(400, "Confirm that you are authorised to use this letterhead "
                                     "before uploading it.")
        data = await file.read()
        if not data[:5].startswith(b"%PDF"):
            raise HTTPException(400, "The blank template must be a PDF of the employer's own "
                                     "letterhead.")
        if len(data) > 25 * 1024 * 1024:
            raise HTTPException(413, "That PDF is larger than 25 MB.")
        try:
            pages = await asyncio.to_thread(render.pdf_pages, data)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(400, f"That PDF could not be read: {exc}")
        ref = await store.put("letterheads", file.filename or "letterhead.pdf", data, PDF)
        doc = {"id": new_id(), "company_id": company_of(user), "employer_id": eid,
               "name": (name or file.filename or "Letterhead").strip(),
               "filename": file.filename, "path": ref["path"], "size": ref["size"],
               "pages": pages, "page_count": len(pages), "authorised": True,
               "created_at": now_iso(), "created_by": user["id"],
               "created_by_name": user.get("name") or user.get("email")}
        await db.ds_letterheads.insert_one(dict(doc))
        await store.audit(user, "letterhead_uploaded", "letterhead", doc["id"],
                          f"{emp['name']} · {doc['name']} ({len(pages)} page(s))")
        doc.pop("_id", None)
        return doc

    @r.delete("/letterheads/{lid}")
    async def delete_letterhead(lid: str, user: dict = U):
        await own("ds_letterheads", lid, user, "Letterhead")
        if await db.ds_templates.count_documents({"letterhead_id": lid}):
            raise HTTPException(400, "A template is built on this letterhead — delete the template "
                                     "first.")
        await db.ds_letterheads.delete_one({"id": lid})
        await store.audit(user, "letterhead_deleted", "letterhead", lid, "Removed a letterhead")
        return {"ok": True}

    @r.get("/letterheads/{lid}/page/{page_no}.png")
    async def letterhead_page(lid: str, page_no: int, zoom: float = 1.5, user: dict = U):
        doc = await own("ds_letterheads", lid, user, "Letterhead")
        data, _ = await store.get(doc["path"])
        png = await asyncio.to_thread(render.page_image, data, page_no, min(max(zoom, 0.4), 3.0))
        return Response(png, media_type="image/png",
                        headers={"Cache-Control": "private, max-age=900"})

    # ------------------------------------------------------------------ categories
    @r.get("/categories")
    async def list_categories(user: dict = U):
        cats = await categories_map(user)
        out = sorted(cats.values(), key=lambda c: (not c.get("builtin"), c["label"]))
        for c in out:
            c["columns"] = catalog.columns_for(c)
            c["templates"] = await db.ds_templates.count_documents(
                {**scope(user), "category_key": c["key"], "status": "published"})
        return out

    @r.post("/categories", status_code=201)
    async def create_category(body: CategoryIn, user: dict = U):
        cid = company_of(user)
        await categories_map(user)
        key = sheets.norm_header(body.key or body.label)
        if not key:
            raise HTTPException(400, "Give the category a name.")
        if await db.ds_categories.find_one({"company_id": cid, "key": key}):
            raise HTTPException(409, "A category with that name already exists.")
        doc = {"id": new_id(), "company_id": cid, "key": key, "label": body.label.strip(),
               "fields": body.fields or list(catalog.BASE_FIELDS), "financial": body.financial,
               "builtin": False, "status": "active", "created_at": now_iso(),
               "created_by": user["id"]}
        await db.ds_categories.insert_one(dict(doc))
        await store.audit(user, "category_created", "category", doc["id"],
                          f"Added category {doc['label']}")
        doc.pop("_id", None)
        return doc

    @r.put("/categories/{cid_}")
    async def update_category(cid_: str, body: CategoryIn, user: dict = U):
        cat = await own("ds_categories", cid_, user, "Category")
        patch = {"label": body.label.strip(), "fields": body.fields, "status": body.status,
                 "financial": body.financial, "updated_at": now_iso(), "updated_by": user["id"]}
        if cat.get("builtin"):
            patch.pop("financial", None)
        await db.ds_categories.update_one({"id": cid_}, {"$set": patch})
        await store.audit(user, "category_updated", "category", cid_,
                          f"Updated category {body.label}")
        return await db.ds_categories.find_one({"id": cid_}, {"_id": 0})

    @r.delete("/categories/{cid_}")
    async def delete_category(cid_: str, user: dict = U):
        cat = await own("ds_categories", cid_, user, "Category")
        if cat.get("builtin"):
            raise HTTPException(400, "A built-in category can be deactivated but not deleted.")
        if await db.ds_templates.count_documents({"category_key": cat["key"]}):
            raise HTTPException(400, "Templates use this category — deactivate it instead.")
        await db.ds_categories.delete_one({"id": cid_})
        await store.audit(user, "category_deleted", "category", cid_, f"Removed {cat['label']}")
        return {"ok": True}

    # ------------------------------------------------------------------ templates
    @r.get("/templates")
    async def list_templates(employer_id: str = "", category_key: str = "", status: str = "",
                             user: dict = U):
        q = scope(user)
        if employer_id:
            q["employer_id"] = employer_id
        if category_key:
            q["category_key"] = category_key
        if status:
            q["status"] = status
        rows = await db.ds_templates.find(q, {"_id": 0}).sort([("employer_name", 1),
                                                               ("name", 1)]).to_list(500)
        for t in rows:
            t["placeholder_count"] = len(t.get("placeholders") or [])
            t["documents"] = await db.ds_documents.count_documents({"template_id": t["id"]})
        return rows

    @r.post("/templates", status_code=201)
    async def create_template(body: TemplateIn, user: dict = U):
        emp = await own("ds_employers", body.employer_id, user, "Employer")
        head = await own("ds_letterheads", body.letterhead_id, user, "Letterhead")
        cats = await categories_map(user)
        if body.category_key not in cats:
            raise HTTPException(400, "Unknown document category")
        if head["employer_id"] != emp["id"]:
            raise HTTPException(400, "That letterhead belongs to a different employer.")
        doc = {"id": new_id(), "company_id": company_of(user), "employer_id": emp["id"],
               "employer_name": emp["name"], "category_key": body.category_key,
               "category_label": cats[body.category_key]["label"], "name": body.name.strip(),
               "letterhead_id": head["id"], "letterhead_path": head["path"],
               "letterhead_name": head["name"], "pages": head["pages"],
               "placeholders": [], "status": "draft", "version": 0, "is_default": False,
               "created_at": now_iso(), "created_by": user["id"],
               "created_by_name": user.get("name") or user.get("email")}
        await db.ds_templates.insert_one(dict(doc))
        await store.audit(user, "template_created", "template", doc["id"],
                          f"{emp['name']} · {doc['category_label']} · {doc['name']}")
        doc.pop("_id", None)
        return doc

    @r.get("/templates/{tid}")
    async def get_template(tid: str, user: dict = U):
        return await own("ds_templates", tid, user, "Template")

    @r.put("/templates/{tid}")
    async def save_design(tid: str, body: DesignIn, user: dict = U):
        tpl = await own("ds_templates", tid, user, "Template")
        patch = {"placeholders": body.placeholders, "notes": body.notes,
                 "updated_at": now_iso(), "updated_by": user["id"],
                 "updated_by_name": user.get("name") or user.get("email")}
        if body.name:
            patch["name"] = body.name.strip()
        # A published template keeps printing its published layout; edits sit beside it
        # until they are published in turn.
        patch["has_draft_changes"] = tpl["status"] == "published"
        await db.ds_templates.update_one({"id": tid}, {"$set": patch})
        await store.audit(user, "template_saved", "template", tid,
                          f"Saved {len(body.placeholders)} placeholder(s) on {tpl['name']}")
        return await db.ds_templates.find_one({"id": tid}, {"_id": 0})

    @r.post("/templates/{tid}/publish")
    async def publish_template(tid: str, user: dict = U):
        tpl = await own("ds_templates", tid, user, "Template")
        if not tpl.get("placeholders"):
            raise HTTPException(400, "Place at least one placeholder before publishing.")
        version = int(tpl.get("version") or 0) + 1
        snapshot = {**tpl, "_version_of": tid, "id": new_id(), "version": version,
                    "snapshot_at": now_iso(), "snapshot_by": user["id"],
                    "snapshot_by_name": user.get("name") or user.get("email")}
        snapshot.pop("_id", None)
        await db.ds_template_versions.insert_one(snapshot)
        await db.ds_templates.update_one({"id": tid}, {"$set": {
            "status": "published", "version": version, "published_at": now_iso(),
            "published_placeholders": tpl["placeholders"], "has_draft_changes": False,
            "published_by": user["id"],
            "published_by_name": user.get("name") or user.get("email")}})
        if not await db.ds_templates.count_documents({"company_id": tpl["company_id"],
                                                      "employer_id": tpl["employer_id"],
                                                      "category_key": tpl["category_key"],
                                                      "is_default": True}):
            await db.ds_templates.update_one({"id": tid}, {"$set": {"is_default": True}})
        await store.audit(user, "template_published", "template", tid,
                          f"Published version {version} of {tpl['name']}")
        return await db.ds_templates.find_one({"id": tid}, {"_id": 0})

    @r.post("/templates/{tid}/default")
    async def make_default(tid: str, user: dict = U):
        tpl = await own("ds_templates", tid, user, "Template")
        if tpl["status"] != "published":
            raise HTTPException(400, "Publish the template before making it the default.")
        await db.ds_templates.update_many({"company_id": tpl["company_id"],
                                           "employer_id": tpl["employer_id"],
                                           "category_key": tpl["category_key"]},
                                          {"$set": {"is_default": False}})
        await db.ds_templates.update_one({"id": tid}, {"$set": {"is_default": True}})
        await store.audit(user, "template_default", "template", tid,
                          f"{tpl['name']} is now the default for {tpl['category_label']}")
        return {"ok": True}

    @r.post("/templates/{tid}/duplicate", status_code=201)
    async def duplicate_template(tid: str, user: dict = U):
        tpl = await own("ds_templates", tid, user, "Template")
        copy = {**tpl, "id": new_id(), "name": f"{tpl['name']} (copy)", "status": "draft",
                "version": 0, "is_default": False, "created_at": now_iso(),
                "created_by": user["id"]}
        copy.pop("_id", None)
        await db.ds_templates.insert_one(dict(copy))
        copy.pop("_id", None)
        return copy

    @r.delete("/templates/{tid}")
    async def delete_template(tid: str, user: dict = U):
        tpl = await own("ds_templates", tid, user, "Template")
        if await db.ds_documents.count_documents({"template_id": tid}):
            raise HTTPException(400, "Documents were issued from this template — it is kept for "
                                     "the record. Publish a new version instead.")
        await db.ds_templates.delete_one({"id": tid})
        await store.audit(user, "template_deleted", "template", tid, f"Removed {tpl['name']}")
        return {"ok": True}

    @r.get("/templates/{tid}/versions")
    async def template_versions(tid: str, user: dict = U):
        await own("ds_templates", tid, user, "Template")
        return await db.ds_template_versions.find({"_version_of": tid},
                                                  {"_id": 0}).sort("version", -1).to_list(50)

    @r.get("/templates/{tid}/page/{page_no}.png")
    async def template_page(tid: str, page_no: int, zoom: float = 1.5, user: dict = U):
        tpl = await own("ds_templates", tid, user, "Template")
        data, _ = await store.get(tpl["letterhead_path"])
        png = await asyncio.to_thread(render.page_image, data, page_no, min(max(zoom, 0.4), 3.0))
        return Response(png, media_type="image/png",
                        headers={"Cache-Control": "private, max-age=900"})

    @r.get("/templates/{tid}/preview.pdf")
    async def template_preview(tid: str, sheet_id: str = "", row_no: int = 1, user: dict = U):
        tpl = await own("ds_templates", tid, user, "Template")
        values = {k: f"{catalog.field_meta(k)['label']}" for k in catalog.BY_KEY}
        values.update({"candidate_id": "CAND-0001", "candidate_name": "Sample Candidate",
                       "joining_date": "01-04-2026", "offer_date": "01-03-2026",
                       "monthly_salary": "25000", "basic_salary": "12500", "hra": "5000",
                       "gross_salary": "25000", "total_deductions": "1800",
                       "net_salary": "23200", "salary_month": "March 2026",
                       "employer_name": tpl["employer_name"]})
        images = {}
        if sheet_id:
            row = await db.ds_sheet_rows.find_one({"sheet_id": sheet_id, "row_no": row_no},
                                                  {"_id": 0})
            sheet = await db.ds_sheets.find_one({"id": sheet_id, **scope(user)}, {"_id": 0, "id": 1})
            if row and sheet:
                values = dict(row["data"])
                values.setdefault("employer_name", tpl["employer_name"])
                gen = runs.Generator(store, user, {"company_id": tpl["company_id"], "mode": "manual",
                                                    "employer_id": tpl["employer_id"]})
                blob = await gen.photo_for(row["data"])
                if blob:
                    for p in tpl.get("placeholders") or []:
                        if p.get("kind") == "image":
                            images[p.get("field")] = blob
        data, _ = await store.get(tpl["letterhead_path"])
        pdf, warnings = await asyncio.to_thread(render.render, data, tpl.get("placeholders") or [],
                                                values, images, "PREVIEW - NOT FOR ISSUE")
        return Response(pdf, media_type=PDF, headers={
            "Content-Disposition": f'inline; filename="preview-{safe_name(tpl["name"])}.pdf"',
            "X-Preview-Warnings": "; ".join(warnings)[:300]})

    # ------------------------------------------------------------------ excel templates
    @r.get("/excel-template.xlsx")
    async def excel_template(category_key: str = "", employer_id: str = "", user: dict = U):
        cats = await categories_map(user)
        if category_key and category_key not in cats:
            raise HTTPException(400, "Unknown document category")
        if employer_id:
            emp = await own("ds_employers", employer_id, user, "Employer")
            q = {**scope(user), "employer_id": employer_id, "status": "published"}
            if category_key:
                q["category_key"] = category_key
            used, titles = set(), []
            async for t in db.ds_templates.find(q, {"_id": 0, "placeholders": 1, "name": 1,
                                                    "published_placeholders": 1}):
                titles.append(t["name"])
                for p in (t.get("published_placeholders") or t.get("placeholders") or []):
                    if p.get("field") and p.get("kind") != "table":
                        used.add(p["field"])
                    for row in p.get("table_rows") or []:
                        if row.get("field"):
                            used.add(row["field"])
            if not used:
                raise HTTPException(400, f"{emp['name']} has no published template with placeholders "
                                         "yet, so there is nothing to build a sheet from.")
            columns = list(dict.fromkeys(list(catalog.BASE_FIELDS) + list(catalog.EMPLOYER_FIELDS)
                                         + sorted(used)))
            title = f"{emp['name']} — only the columns its templates use"
            note = "Templates covered: " + ", ".join(titles)
            name = f"Mashara_{safe_name(emp['name'])}_Data_Template.xlsx"
        elif category_key:
            cat = cats[category_key]
            columns = catalog.columns_for(cat)
            title = f"{cat['label']} — data template"
            note = ("Employer ID decides which employer's letterhead each row is printed on in "
                    "automatic mode.")
            name = f"Mashara_{safe_name(cat['label'])}_Template.xlsx"
        else:
            columns = list(dict.fromkeys(list(catalog.BASE_FIELDS) + list(catalog.EMPLOYER_FIELDS)
                                         + ["document_category"]
                                         + [p[0] for p in catalog.PLACEHOLDERS
                                            if p[0] not in catalog.BASE_FIELDS]
                                         + ["relieving_date"]))
            title = "Mashara Documents Studio — master data template"
            note = ("Covers every built-in placeholder. Delete the columns you do not need; a "
                    "template only prints the ones it was given a position for.")
            name = "Mashara_Documents_Master_Template.xlsx"
        data = await asyncio.to_thread(
            sheets.build_excel, columns, title, note,
            {"candidate_id": "CAND-0001", "candidate_name": "Sample Candidate",
             "employer_id": "PUNIT", "employer_name": "Punit Creation",
             "designation": "Tailor", "joining_date": "01-04-2026"})
        return Response(data, media_type=XLSX_MIME,
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    # ------------------------------------------------------------------ sheets
    @r.post("/sheets", status_code=201)
    async def upload_sheet(file: UploadFile = File(...), category_key: str = Form(""),
                           mode: str = Form("manual"), employer_id: str = Form(""),
                           user: dict = U):
        cats = await categories_map(user)
        if category_key and category_key not in cats:
            raise HTTPException(400, "Unknown document category")
        raw = await file.read()
        try:
            headers, rows = await asyncio.to_thread(sheets.read_table, raw, file.filename or "")
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        settings = await store.settings_for(user)
        ref = await store.put("sheets", file.filename or "data.xlsx", raw,
                              file.content_type or XLSX_MIME)
        mapping = sheets.map_columns(headers)
        records = sheets.to_records(headers, rows, mapping)
        doc = {"id": new_id(), "company_id": company_of(user), "filename": file.filename,
               "path": ref["path"], "size": ref["size"], "headers": headers,
               "mapping": mapping, "row_count": len(records), "category_key": category_key,
               "mode": mode, "employer_id": employer_id,
               "over_limit": len(records) > int(settings["max_rows_per_run"]),
               "authorisation": {"confirmed": False, "authorised_by": ""},
               "created_at": now_iso(), "created_by": user["id"],
               "created_by_name": user.get("name") or user.get("email")}
        await db.ds_sheets.insert_one(dict(doc))
        if records:
            await db.ds_sheet_rows.insert_many([
                {"id": new_id(), "sheet_id": doc["id"], "company_id": doc["company_id"],
                 "row_no": rec["row_no"], "data": rec["data"]} for rec in records])
        await store.audit(user, "sheet_uploaded", "sheet", doc["id"],
                          f"{file.filename} · {len(records)} row(s)")
        doc.pop("_id", None)
        return {**doc, "validation": await _validate_sheet(doc, user)}

    async def _validate_sheet(sheet: dict, user: dict) -> dict:
        cats = await categories_map(user)
        cat = cats.get(sheet.get("category_key") or "", {"fields": [], "label": "—"})
        employers = {}
        async for e in db.ds_employers.find({"company_id": sheet["company_id"]}, {"_id": 0}):
            for k in (e.get("employer_code"), e.get("name"), e["id"]):
                if k:
                    employers[str(k).strip().lower()] = e
        rows = await db.ds_sheet_rows.find({"sheet_id": sheet["id"]},
                                            {"_id": 0}).sort("row_no", 1).to_list(5000)
        issues = sheets.validate([{"row_no": r["row_no"], "data": r["data"]} for r in rows],
                                 cat, employers, sheet.get("mode") or "manual", cats)
        bad = [i for i in issues if i["errors"]]
        return {"rows": len(rows), "ready": len(rows) - len(bad), "blocked": len(bad),
                "issues": bad[:200], "sample": [r["data"] for r in rows[:5]],
                "columns": sheet["headers"]}

    @r.get("/sheets")
    async def list_sheets(user: dict = U):
        return await db.ds_sheets.find(scope(user), {"_id": 0}).sort("created_at",
                                                                     -1).to_list(100)

    @r.get("/sheets/{sid}")
    async def get_sheet(sid: str, user: dict = U):
        sheet = await own("ds_sheets", sid, user, "Sheet")
        return {**sheet, "validation": await _validate_sheet(sheet, user)}

    @r.put("/sheets/{sid}/mapping")
    async def remap_sheet(sid: str, body: MappingIn, user: dict = U):
        sheet = await own("ds_sheets", sid, user, "Sheet")
        data, _ = await store.get(sheet["path"])
        headers, rows = await asyncio.to_thread(sheets.read_table, data, sheet["filename"] or "")
        records = sheets.to_records(headers, rows, body.mapping)
        await db.ds_sheet_rows.delete_many({"sheet_id": sid})
        if records:
            await db.ds_sheet_rows.insert_many([
                {"id": new_id(), "sheet_id": sid, "company_id": sheet["company_id"],
                 "row_no": rec["row_no"], "data": rec["data"]} for rec in records])
        await db.ds_sheets.update_one({"id": sid}, {"$set": {
            "mapping": body.mapping, "row_count": len(records), "updated_at": now_iso()}})
        await store.audit(user, "sheet_remapped", "sheet", sid, "Column mapping corrected by hand")
        fresh = await db.ds_sheets.find_one({"id": sid}, {"_id": 0})
        return {**fresh, "validation": await _validate_sheet(fresh, user)}

    @r.put("/sheets/{sid}/context")
    async def sheet_context(sid: str, category_key: str = "", mode: str = "manual",
                            employer_id: str = "", user: dict = U):
        sheet = await own("ds_sheets", sid, user, "Sheet")
        await db.ds_sheets.update_one({"id": sid}, {"$set": {
            "category_key": category_key or sheet.get("category_key"), "mode": mode,
            "employer_id": employer_id}})
        fresh = await db.ds_sheets.find_one({"id": sid}, {"_id": 0})
        return {**fresh, "validation": await _validate_sheet(fresh, user)}

    @r.post("/sheets/{sid}/authorise")
    async def authorise_sheet(sid: str, body: AuthoriseIn, user: dict = U):
        await own("ds_sheets", sid, user, "Sheet")
        if body.confirmed and not body.authorised_by.strip():
            raise HTTPException(400, "Name the employer contact who approved these figures.")
        await db.ds_sheets.update_one({"id": sid}, {"$set": {"authorisation": {
            "confirmed": bool(body.confirmed), "authorised_by": body.authorised_by.strip(),
            "ticked_by": user["id"], "ticked_by_name": user.get("name") or user.get("email"),
            "ticked_at": now_iso()}}})
        await store.audit(user, "salary_authorised" if body.confirmed else "salary_unauthorised",
                          "sheet", sid,
                          f"Figures confirmed as approved by {body.authorised_by}" if body.confirmed
                          else "Authorisation removed — slips will carry the DRAFT watermark")
        return await db.ds_sheets.find_one({"id": sid}, {"_id": 0})

    @r.get("/sheets/{sid}/validation.csv")
    async def validation_csv(sid: str, user: dict = U):
        sheet = await own("ds_sheets", sid, user, "Sheet")
        report = await _validate_sheet(sheet, user)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Row", "Candidate ID", "Candidate Name", "Employer", "What needs fixing"])
        for i in report["issues"]:
            w.writerow([i["row_no"], i["candidate_id"], i["candidate_name"], i["employer"],
                        " | ".join(i["errors"])])
        return Response(buf.getvalue(), media_type="text/csv", headers={
            "Content-Disposition": f'attachment; filename="validation-{safe_name(sheet["filename"])}.csv"'})

    @r.delete("/sheets/{sid}")
    async def delete_sheet(sid: str, user: dict = U):
        await own("ds_sheets", sid, user, "Sheet")
        if await db.ds_runs.count_documents({"sheet_id": sid}):
            raise HTTPException(400, "A generation run used this sheet, so it is kept with the "
                                     "history.")
        await db.ds_sheet_rows.delete_many({"sheet_id": sid})
        await db.ds_sheets.delete_one({"id": sid})
        return {"ok": True}

    # ------------------------------------------------------------------ runs
    @r.post("/runs", status_code=201)
    async def start_run(body: RunIn, user: dict = U):
        sheet = await own("ds_sheets", body.sheet_id, user, "Sheet")
        cats = await categories_map(user)
        if body.category_key not in cats:
            raise HTTPException(400, "Choose a document category.")
        cat = cats[body.category_key]
        if cat.get("status") != "active":
            raise HTTPException(400, f"{cat['label']} is deactivated.")
        settings = await store.settings_for(user)
        employer = None
        template = None
        if body.mode == "manual":
            if not body.employer_id:
                raise HTTPException(400, "Choose the employer whose template should be used.")
            employer = await own("ds_employers", body.employer_id, user, "Employer")
            if employer.get("status") != "active":
                raise HTTPException(400, f"{employer['name']} is inactive, so no document can be "
                                         "issued on its name.")
            q = {**scope(user), "employer_id": body.employer_id,
                 "category_key": body.category_key, "status": "published"}
            if body.template_id:
                q["id"] = body.template_id
            template = await db.ds_templates.find_one(q, {"_id": 0},
                                                      sort=[("is_default", -1),
                                                            ("published_at", -1)])
            if not template:
                raise HTTPException(400, f"{employer['name']} has no published {cat['label']} "
                                         "template yet.")
        await db.ds_sheets.update_one({"id": sheet["id"]}, {"$set": {
            "category_key": body.category_key, "mode": body.mode,
            "employer_id": body.employer_id}})
        sheet = await db.ds_sheets.find_one({"id": sheet["id"]}, {"_id": 0})
        report = await _validate_sheet(sheet, user)
        blocked = {i["row_no"] for i in report["issues"]}
        wanted = [n for n in (body.row_nos or []) if n not in blocked] if body.row_nos else None
        total = (len(wanted) if wanted is not None
                 else report["rows"] - len(blocked))
        if total <= 0:
            raise HTTPException(400, "Every row still has something to fix — nothing was generated.")
        await db.ds_sheet_rows.update_many({"sheet_id": sheet["id"]},
                                           {"$set": {"excluded": False}})
        if blocked:
            await db.ds_sheet_rows.update_many(
                {"sheet_id": sheet["id"], "row_no": {"$in": sorted(blocked)}},
                {"$set": {"excluded": True}})
        if wanted is not None:
            await db.ds_sheet_rows.update_many(
                {"sheet_id": sheet["id"], "row_no": {"$nin": wanted}}, {"$set": {"excluded": True}})
        auth = sheet.get("authorisation") or {}
        draft = bool(cat.get("financial")) and not auth.get("confirmed")
        run = {"id": new_id(), "company_id": company_of(user), "sheet_id": sheet["id"],
               "sheet_name": sheet["filename"], "category_key": body.category_key,
               "category_label": cat["label"], "mode": body.mode,
               "employer_id": body.employer_id, "employer_name": (employer or {}).get("name", ""),
               "template_id": (template or {}).get("id", ""),
               "template_name": (template or {}).get("name", ""),
               "draft": draft, "authorisation": auth,
               "status": "queued", "error": "",
               "counters": {"rows": total, "generated": 0, "failed": 0},
               "progress": {"done": 0, "total": total, "message": "Queued"},
               "approval": {"status": "pending" if settings["require_approval"] else "not_required",
                            "by": "", "by_name": "", "at": "", "reason": ""},
               "require_approval": settings["require_approval"],
               "created_at": now_iso(), "created_by": user["id"],
               "created_by_name": user.get("name") or user.get("email")}
        await db.ds_runs.insert_one(dict(run))
        await store.audit(user, "run_started", "run", run["id"],
                          f"{cat['label']} · {total} row(s) · {body.mode} employer selection"
                          + (" · DRAFT watermark" if draft else ""))
        asyncio.create_task(runs.execute(store, deps, user, run["id"]))
        run.pop("_id", None)
        return run

    @r.get("/runs")
    async def list_runs(limit: int = 30, employer_id: str = "", category_key: str = "",
                        status: str = "", user: dict = U):
        q = scope(user)
        if employer_id:
            q["employer_id"] = employer_id
        if category_key:
            q["category_key"] = category_key
        if status:
            q["status"] = status
        return await db.ds_runs.find(q, {"_id": 0}).sort("created_at",
                                                          -1).to_list(min(limit, 100))

    @r.get("/runs/{rid}")
    async def get_run(rid: str, user: dict = U):
        return await own("ds_runs", rid, user, "Run")

    @r.get("/runs/{rid}/documents")
    async def run_documents(rid: str, q: str = "", employer_id: str = "", status: str = "",
                            page: int = 1, limit: int = 25, user: dict = U):
        await own("ds_runs", rid, user, "Run")
        query: dict = {"run_id": rid}
        if employer_id:
            query["employer_id"] = employer_id
        if status:
            query["status"] = status
        if q:
            rx = {"$regex": q.strip(), "$options": "i"}
            query["$or"] = [{"candidate_name": rx}, {"candidate_id": rx}, {"file_name": rx}]
        total = await db.ds_documents.count_documents(query)
        rows = await db.ds_documents.find(query, {"_id": 0}).sort("row_no", 1) \
            .skip(max(0, (page - 1) * limit)).limit(min(limit, 100)).to_list(100)
        counts = {}
        async for g in db.ds_documents.aggregate([{"$match": {"run_id": rid}},
                                                  {"$group": {"_id": "$status",
                                                              "n": {"$sum": 1}}}]):
            counts[g["_id"]] = g["n"]
        return {"total": total, "rows": rows, "counts": counts, "page": page}

    @r.post("/runs/{rid}/retry")
    async def retry_run(rid: str, user: dict = U):
        run = await own("ds_runs", rid, user, "Run")
        failed = await db.ds_documents.find({"run_id": rid, "status": "failed"},
                                            {"_id": 0, "row_no": 1}).to_list(5000)
        if not failed:
            raise HTTPException(400, "Nothing failed in this run.")
        await store.audit(user, "run_retried", "run", rid,
                          f"Retrying {len(failed)} failed row(s)")
        asyncio.create_task(runs.execute(store, deps, user, rid,
                                         [f["row_no"] for f in failed]))
        return {"retrying": len(failed), "run": run["id"]}

    @r.post("/runs/{rid}/approve")
    async def approve_run(rid: str, body: DecisionIn, user: dict = U):
        run = await own("ds_runs", rid, user, "Run")
        if run["status"] not in ("done", "partial"):
            raise HTTPException(400, "Wait for the run to finish before approving it.")
        if run.get("draft"):
            raise HTTPException(400, "These are DRAFT documents — tick the authorisation on the "
                                     "sheet and generate them again before approving.")
        await db.ds_runs.update_one({"id": rid}, {"$set": {"approval": {
            "status": "approved", "by": user["id"],
            "by_name": user.get("name") or user.get("email"), "at": now_iso(),
            "reason": body.reason}}})
        await store.audit(user, "run_approved", "run", rid,
                          f"Approved {run['counters'].get('generated', 0)} document(s)")
        return await db.ds_runs.find_one({"id": rid}, {"_id": 0})

    @r.post("/runs/{rid}/reject")
    async def reject_run(rid: str, body: DecisionIn, user: dict = U):
        await own("ds_runs", rid, user, "Run")
        if not body.reason.strip():
            raise HTTPException(400, "Say why the run is rejected.")
        await db.ds_runs.update_one({"id": rid}, {"$set": {"approval": {
            "status": "rejected", "by": user["id"],
            "by_name": user.get("name") or user.get("email"), "at": now_iso(),
            "reason": body.reason.strip()}}})
        await store.audit(user, "run_rejected", "run", rid, f"Rejected — {body.reason.strip()}")
        return await db.ds_runs.find_one({"id": rid}, {"_id": 0})

    # ------------------------------------------------------------------ documents
    @r.get("/documents")
    async def list_documents(q: str = "", employer_id: str = "", category_key: str = "",
                             status: str = "", candidate_id: str = "", page: int = 1,
                             limit: int = 25, user: dict = U):
        query = scope(user)
        for key, value in (("employer_id", employer_id), ("category_key", category_key),
                           ("status", status), ("candidate_id", candidate_id)):
            if value:
                query[key] = value
        if q:
            rx = {"$regex": q.strip(), "$options": "i"}
            query["$or"] = [{"candidate_name": rx}, {"candidate_id": rx}, {"file_name": rx}]
        total = await db.ds_documents.count_documents(query)
        rows = await db.ds_documents.find(query, {"_id": 0}).sort("created_at", -1) \
            .skip(max(0, (page - 1) * limit)).limit(min(limit, 100)).to_list(100)
        return {"total": total, "rows": rows, "page": page}

    @r.get("/documents/{did}/file")
    async def document_file(did: str, download: bool = False, user: dict = U):
        doc = await own("ds_documents", did, user, "Document")
        if doc["status"] != "generated" or not doc.get("path"):
            raise HTTPException(404, "This row has no document — it failed and can be retried.")
        run = await db.ds_runs.find_one({"id": doc["run_id"]}, {"_id": 0, "approval": 1})
        data, _ = await store.get(doc["path"])
        if download:
            await store.audit(user, "document_downloaded", "document", did,
                              f"Downloaded {doc['file_name']}")
        return Response(data, media_type=PDF, headers={
            "Content-Disposition": f'{"attachment" if download else "inline"}; '
                                   f'filename="{doc["file_name"]}"',
            "X-Approval": (run or {}).get("approval", {}).get("status", "")})

    @r.post("/documents/{did}/regenerate")
    async def regenerate_document(did: str, user: dict = U):
        doc = await own("ds_documents", did, user, "Document")
        await store.audit(user, "document_regenerated", "document", did,
                          f"Regenerated row {doc['row_no']}")
        asyncio.create_task(runs.execute(store, deps, user, doc["run_id"], [doc["row_no"]]))
        return {"regenerating": doc["row_no"]}

    @r.post("/documents/zip")
    async def zip_documents(body: ZipIn, user: dict = U):
        query = scope(user)
        if body.document_ids:
            query["id"] = {"$in": body.document_ids}
        for key, value in (("run_id", body.run_id), ("employer_id", body.employer_id),
                           ("category_key", body.category_key),
                           ("candidate_id", body.candidate_id)):
            if value:
                query[key] = value
        if len(query) <= len(scope(user)):
            raise HTTPException(400, "Choose what to download.")
        query["status"] = "generated"
        docs = await db.ds_documents.find(query, {"_id": 0}).sort("row_no", 1).to_list(2000)
        if not docs:
            raise HTTPException(404, "There is nothing to download for that choice.")
        settings = await store.settings_for(user)
        run_ids = {d["run_id"] for d in docs}
        if settings["require_approval"]:
            pending = await db.ds_runs.count_documents({"id": {"$in": list(run_ids)},
                                                        "approval.status": {"$ne": "approved"}})
            if pending:
                raise HTTPException(403, "Bulk download opens once the run is approved. Approve it "
                                         "first, or switch the requirement off in Settings.")
        label = body.employer_id or body.category_key or body.run_id or "documents"
        ref = await runs.build_zip(store, docs, f"mashara-{safe_name(label)}")
        rec = {"id": new_id(), "company_id": company_of(user), "path": ref["path"],
               "filename": ref["filename"], "size": ref["size"], "documents": len(docs),
               "created_at": now_iso(), "created_by": user["id"],
               "created_by_name": user.get("name") or user.get("email")}
        await db.ds_zips.insert_one(dict(rec))
        await store.audit(user, "zip_built", "zip", rec["id"],
                          f"{len(docs)} document(s) packed as {ref['filename']}")
        rec.pop("_id", None)
        return rec

    @r.get("/zips/{zid}/file")
    async def zip_file(zid: str, user: dict = U):
        rec = await own("ds_zips", zid, user, "Download")
        data, _ = await store.get(rec["path"])
        await store.audit(user, "zip_downloaded", "zip", zid, f"Downloaded {rec['filename']}")
        return Response(data, media_type="application/zip", headers={
            "Content-Disposition": f'attachment; filename="{rec["filename"]}"'})

    @r.get("/zips")
    async def list_zips(user: dict = U):
        return await db.ds_zips.find(scope(user), {"_id": 0}).sort("created_at", -1).to_list(50)

    # ------------------------------------------------------------------ photos
    @r.post("/photos", status_code=201)
    async def upload_photos(files: List[UploadFile] = File(...), user: dict = U):
        out = {"matched": [], "unmatched": [], "oversized": []}
        known = set()
        async for row in db.ds_sheet_rows.find({"company_id": company_of(user)},
                                                {"_id": 0, "data": 1}):
            for f in ("candidate_id", "employee_id"):
                v = str(row["data"].get(f) or "").strip().lower()
                if v:
                    known.add(v)
        for f in files[:300]:
            data = await f.read()
            stem = (f.filename or "").rsplit("/", 1)[-1]
            key = sheets.norm_header(stem.rsplit(".", 1)[0]).replace("_", "")
            raw_key = stem.rsplit(".", 1)[0].strip().lower()
            if len(data) > 3 * 1024 * 1024:
                out["oversized"].append({"filename": stem, "size": len(data)})
                continue
            ref = await store.put("photos", stem or "photo.jpg", data,
                                  f.content_type or "image/jpeg")
            match = raw_key if raw_key in known else (key if key in known else "")
            doc = {"id": new_id(), "company_id": company_of(user), "filename": stem,
                   "path": ref["path"], "size": ref["size"], "match_key": match,
                   "candidate_hint": raw_key, "status": "matched" if match else "unmatched",
                   "created_at": now_iso(), "created_by": user["id"]}
            await db.ds_photos.insert_one(dict(doc))
            doc.pop("_id", None)
            out["matched" if match else "unmatched"].append(doc)
        await store.audit(user, "photos_uploaded", "photo", "",
                          f"{len(out['matched'])} matched, {len(out['unmatched'])} unmatched, "
                          f"{len(out['oversized'])} too large")
        return out

    @r.get("/photos")
    async def list_photos(status: str = "", q: str = "", user: dict = U):
        query = scope(user)
        if status:
            query["status"] = status
        if q:
            query["$or"] = [{"filename": {"$regex": q, "$options": "i"}},
                            {"match_key": {"$regex": q, "$options": "i"}}]
        return await db.ds_photos.find(query, {"_id": 0}).sort("created_at", -1).to_list(500)

    @r.get("/photos/{pid}/file")
    async def photo_file(pid: str, user: dict = U):
        doc = await own("ds_photos", pid, user, "Photo")
        data, ctype = await store.get(doc["path"])
        return Response(data, media_type=ctype or "image/jpeg",
                        headers={"Cache-Control": "private, max-age=600"})

    @r.post("/photos/{pid}/attach")
    async def attach_photo(pid: str, body: AttachIn, user: dict = U):
        await own("ds_photos", pid, user, "Photo")
        key = body.match_key.strip().lower()
        if not key:
            raise HTTPException(400, "Give the candidate or employee ID this photo belongs to.")
        await db.ds_photos.update_one({"id": pid}, {"$set": {"match_key": key,
                                                             "status": "matched",
                                                             "attached_by": user["id"],
                                                             "attached_at": now_iso()}})
        await store.audit(user, "photo_attached", "photo", pid, f"Attached to {key}")
        return await db.ds_photos.find_one({"id": pid}, {"_id": 0})

    @r.delete("/photos/{pid}")
    async def delete_photo(pid: str, user: dict = U):
        await own("ds_photos", pid, user, "Photo")
        await db.ds_photos.delete_one({"id": pid})
        return {"ok": True}

    # ------------------------------------------------------------------ vault
    @r.post("/vault", status_code=201)
    async def upload_vault(file: UploadFile = File(...), person_key: str = Form(...),
                           doc_type: str = Form("other"), person_name: str = Form(""),
                           user: dict = U):
        data = await file.read()
        if len(data) > 15 * 1024 * 1024:
            raise HTTPException(413, "That file is larger than 15 MB.")
        ref = await store.put("vault", file.filename or "document.pdf", data,
                              file.content_type or PDF)
        doc = {"id": new_id(), "company_id": company_of(user),
               "person_key": person_key.strip().lower(), "person_name": person_name.strip(),
               "doc_type": doc_type, "filename": file.filename, "path": ref["path"],
               "size": ref["size"], "views": 0, "created_at": now_iso(),
               "created_by": user["id"],
               "created_by_name": user.get("name") or user.get("email")}
        await db.ds_vault.insert_one(dict(doc))
        await store.audit(user, "vault_uploaded", "vault", doc["id"],
                          f"Stored {doc_type} for {person_key}")
        doc.pop("_id", None)
        return doc

    @r.get("/vault")
    async def list_vault(q: str = "", doc_type: str = "", user: dict = U):
        query = scope(user)
        if doc_type:
            query["doc_type"] = doc_type
        if q:
            query["$or"] = [{"person_key": {"$regex": q, "$options": "i"}},
                            {"person_name": {"$regex": q, "$options": "i"}},
                            {"filename": {"$regex": q, "$options": "i"}}]
        return await db.ds_vault.find(query, {"_id": 0}).sort("created_at", -1).to_list(300)

    @r.get("/vault/{vid}/file")
    async def vault_file(vid: str, download: bool = False, user: dict = U):
        doc = await own("ds_vault", vid, user, "Document")
        data, ctype = await store.get(doc["path"])
        await db.ds_vault.update_one({"id": vid}, {"$inc": {"views": 1},
                                                   "$set": {"last_viewed_at": now_iso()}})
        await store.audit(user, "vault_downloaded" if download else "vault_viewed", "vault", vid,
                          f"{doc['doc_type']} of {doc['person_key']}")
        return Response(data, media_type=ctype or PDF, headers={
            "Content-Disposition": f'{"attachment" if download else "inline"}; '
                                   f'filename="{doc["filename"]}"',
            "Cache-Control": "no-store"})

    @r.delete("/vault/{vid}")
    async def delete_vault(vid: str, user: dict = U):
        doc = await own("ds_vault", vid, user, "Document")
        await db.ds_vault.delete_one({"id": vid})
        await store.audit(user, "vault_deleted", "vault", vid,
                          f"Removed {doc['doc_type']} of {doc['person_key']}")
        return {"ok": True}

    @r.get("/vault-sample.pdf")
    async def vault_sample(user: dict = U):
        data = await asyncio.to_thread(render.sample_pdf)
        return Response(data, media_type=PDF, headers={
            "Content-Disposition": 'inline; filename="sample-not-valid.pdf"'})

    # ------------------------------------------------------------------ settings & audit
    @r.get("/settings")
    async def get_settings(user: dict = U):
        return await store.settings_for(user)

    @r.put("/settings")
    async def put_settings(body: SettingsIn, user: dict = U):
        if body.retention_days < 7 or body.retention_days > 3650:
            raise HTTPException(400, "Keep generated files for between 7 and 3650 days.")
        if "{candidate" not in body.file_name_pattern and "{employee" not in body.file_name_pattern:
            raise HTTPException(400, "The file name must include {candidate_id}, {candidate_name} "
                                     "or {employee_id} so files stay distinct.")
        await db.ds_settings.update_one({"company_id": company_of(user)}, {"$set": {
            **body.model_dump(), "company_id": company_of(user), "updated_at": now_iso(),
            "updated_by": user["id"]}}, upsert=True)
        await store.audit(user, "settings_updated", "settings", company_of(user),
                          f"Approval {'required' if body.require_approval else 'not required'}, "
                          f"files kept {body.retention_days} days")
        return await store.settings_for(user)

    @r.get("/audit")
    async def audit_log(entity: str = "", action: str = "", limit: int = 100, user: dict = U):
        query = scope(user)
        if entity:
            query["entity"] = entity
        if action:
            query["action"] = action
        return await db.ds_audit.find(query, {"_id": 0}).sort("at", -1).to_list(min(limit, 300))

    async def startup():
        await ensure_indexes(db)

    return r, startup
