"""HR letters — appointment, confirmation, increment, promotion, relieving,
experience and the Full & Final statement.

Each letter is rendered from the company's own DOCX template (the same
mechanism the offer letter already uses): placeholders like ``{{staff_name}}``
are filled, LibreOffice converts to PDF, and the file is stored in object
storage against the employee.
"""
from __future__ import annotations

import logging
import os
import tempfile
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from .core import D, HR_READ_ROLES, assert_staff_access, is_super, new_id, now_iso, require_roles
from .settings import LETTER_LABELS

logger = logging.getLogger(__name__)


def _inr(v) -> str:
    try:
        n = float(v or 0)
    except (TypeError, ValueError):
        return "0"
    s = f"{abs(n):,.2f}".rstrip("0").rstrip(".")
    whole = s.split(".")[0].replace(",", "")
    # Indian grouping
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        grouped = ",".join(parts + [tail])
        s = grouped + ("." + s.split(".")[1] if "." in s else "")
    return ("-" if n < 0 else "") + s


def _fmt_date(value) -> str:
    if not value:
        return ""
    try:
        return datetime.fromisoformat(str(value)[:19].replace("Z", "")).strftime("%d %b %Y")
    except ValueError:
        return str(value)


async def build_context(d: D, staff: dict, extra: Optional[dict] = None) -> dict:
    """Placeholders available in every HR letter template."""
    center = await d.db.centers.find_one({"id": staff.get("center_id")}, {"_id": 0}) if staff.get("center_id") else None
    company_id = staff.get("company_id") or (center or {}).get("company_id")
    if not company_id and center:
        company_id = next((m.get("company_id") for m in (center.get("mappings") or []) if m.get("company_id")), None)
    company = await d.db.companies.find_one({"id": company_id}, {"_id": 0}) if company_id else None
    dept = await d.db.departments.find_one({"id": staff.get("department_id")}, {"_id": 0}) if staff.get("department_id") else None
    desig = await d.db.designations.find_one({"id": staff.get("designation_id")}, {"_id": 0}) if staff.get("designation_id") else None
    manager = await d.db.staff.find_one({"id": staff.get("reports_to_id")}, {"_id": 0, "name": 1, "designation": 1}) if staff.get("reports_to_id") else None
    ctx = {
        "staff_name": staff.get("name", ""), "employee_code": staff.get("employee_code", ""),
        "designation": (desig or {}).get("name") or staff.get("designation", ""),
        "department": (dept or {}).get("name") or staff.get("department", ""),
        "joining_date": _fmt_date(staff.get("joining_date")),
        "exit_date": _fmt_date(staff.get("exit_date")),
        "email": staff.get("email", ""), "mobile": staff.get("mobile", ""),
        "address": staff.get("address", ""), "pan": staff.get("pan", ""),
        "monthly_salary": _inr(staff.get("monthly_salary")),
        "ctc": _inr(staff.get("ctc") or (staff.get("monthly_salary") or 0) * 12),
        "reporting_manager": (manager or {}).get("name", ""),
        "company_name": (company or {}).get("name", ""),
        "company_address": (company or {}).get("address", ""),
        "company_city": (company or {}).get("city", ""), "company_state": (company or {}).get("state", ""),
        "company_email": (company or {}).get("email", ""), "company_mobile": (company or {}).get("mobile", ""),
        "company_gst": (company or {}).get("gst", ""), "company_pan": (company or {}).get("pan", ""),
        "center_name": (center or {}).get("name", ""),
        "today": date.today().strftime("%d %b %Y"),
        "generated_at": datetime.now().strftime("%d %b %Y %H:%M"),
    }
    ctx.update(extra or {})
    return ctx


def _render_docx(template_bytes: bytes, ctx: dict):
    """(binary, mime, ext) — PDF when LibreOffice is available, DOCX otherwise."""
    from docxtpl import DocxTemplate
    from offer_letter import _docx_to_pdf

    with tempfile.TemporaryDirectory() as tmpd:
        src = os.path.join(tmpd, "template.docx")
        with open(src, "wb") as f:
            f.write(template_bytes)
        tpl = DocxTemplate(src)
        tpl.render(ctx)
        rendered = os.path.join(tmpd, "letter.docx")
        tpl.save(rendered)
        pdf = _docx_to_pdf(rendered, tmpd)
        if pdf:
            with open(pdf, "rb") as f:
                return f.read(), "application/pdf", "pdf"
        with open(rendered, "rb") as f:
            return (f.read(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx")


async def generate_letter(d: D, user: dict, kind: str, staff: dict, ref_id: Optional[str] = None,
                          extra: Optional[dict] = None) -> dict:
    """Render + store one letter. Never raises — the caller reports the reason."""
    out = {"generated": False, "reason": None, "letter_id": None, "filename": None}
    company_id = staff.get("company_id")
    if not company_id and staff.get("center_id"):
        c = await d.db.centers.find_one({"id": staff["center_id"]}, {"_id": 0, "company_id": 1, "mappings": 1})
        company_id = (c or {}).get("company_id") or next(
            (m.get("company_id") for m in ((c or {}).get("mappings") or []) if m.get("company_id")), None)
    tpl = await d.db.hrms_letter_templates.find_one(
        {"kind": kind, "is_active": True, "company_id": company_id}, {"_id": 0}) if company_id else None
    if not tpl:
        tpl = await d.db.hrms_letter_templates.find_one(
            {"kind": kind, "is_active": True, "company_id": None}, {"_id": 0})
    if not tpl:
        out["reason"] = "no_template_uploaded"
        return out
    try:
        template_bytes, _ = d.get_object(tpl["file_path"])
        ctx = await build_context(d, staff, extra)
        binary, mime, ext = _render_docx(template_bytes, ctx)
    except Exception as e:  # template problems must never block the workflow
        logger.warning("letter render failed (%s): %s", kind, e)
        out["reason"] = f"render_failed: {str(e)[:120]}"
        return out
    lid = new_id()
    safe = (staff.get("employee_code") or staff.get("name") or "employee").replace(" ", "_")
    filename = f"{kind}_{safe}.{ext}"
    path = f"{d.storage_prefix}/hrms/letters/{company_id or 'global'}/{kind}/{lid}.{ext}"
    try:
        d.put_object(path, binary, mime)
    except Exception as e:
        out["reason"] = f"storage_failed: {str(e)[:120]}"
        return out
    doc = {"id": lid, "kind": kind, "label": LETTER_LABELS.get(kind, kind), "staff_id": staff.get("id"),
           "staff_name": staff.get("name"), "company_id": company_id, "ref_id": ref_id,
           "file_path": path, "filename": filename, "content_type": mime,
           "generated_at": now_iso(), "generated_by": (user or {}).get("id"),
           "generated_by_name": (user or {}).get("name")}
    await d.db.hrms_letters.insert_one(doc)
    doc.pop("_id", None)
    return {"generated": True, "reason": None, "letter_id": lid, "filename": filename, "letter": doc}


def mount(router: APIRouter, d: D) -> None:

    @router.get("/letters")
    async def list_letters(staff_id: Optional[str] = None, kind: Optional[str] = None,
                           ref_id: Optional[str] = None, user=Depends(d.user)):
        flt: dict = {}
        if staff_id:
            staff = await d.db.staff.find_one({"id": staff_id}, {"_id": 0})
            if not staff:
                raise HTTPException(404, "Employee not found")
            own = staff.get("user_id") == user.get("id")
            if not own:
                require_roles(user, HR_READ_ROLES, "another employee's letters")
                await assert_staff_access(d, user, staff)
            flt["staff_id"] = staff_id
        else:
            require_roles(user, HR_READ_ROLES, "the letter register")
            if not is_super(user):
                flt["company_id"] = user.get("company_id")
        if kind:
            flt["kind"] = kind
        if ref_id:
            flt["ref_id"] = ref_id
        return await d.db.hrms_letters.find(flt, {"_id": 0}).sort([("generated_at", -1)]).to_list(200)

    @router.get("/letters/{letter_id}/download")
    async def download_letter(letter_id: str, user=Depends(d.user)):
        row = await d.db.hrms_letters.find_one({"id": letter_id}, {"_id": 0})
        if not row:
            raise HTTPException(404, "Letter not found")
        staff = await d.db.staff.find_one({"id": row.get("staff_id")}, {"_id": 0})
        if not (staff and staff.get("user_id") == user.get("id")):
            require_roles(user, HR_READ_ROLES, "this letter")
            if staff:
                await assert_staff_access(d, user, staff)
        from stored_files import stored_file_response
        data, _ = d.get_object(row["file_path"])
        return stored_file_response(data, row.get("filename") or "letter.pdf")
