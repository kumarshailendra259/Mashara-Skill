"""Shared pieces for the HRMS workspace: deps, roles, codes, company scope,
audit trail and the Excel / PDF writers every HRMS screen exports through."""
from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime, timezone
from typing import Any, List, Optional

from fastapi import HTTPException
from fastapi.responses import Response
from pymongo import ReturnDocument

SUPER_ROLES = {"admin", "super_admin"}
# Writes to the organisation structure, onboarding and employee records.
HR_WRITE_ROLES = {"admin", "super_admin", "company_admin", "hr"}
# Everyone who may read HR masters (managers need them for their own team).
HR_READ_ROLES = HR_WRITE_ROLES | {
    "senior_manager", "manager", "center_manager", "accountant", "reporting_authority",
}
FINANCE_ROLES = {"admin", "super_admin", "company_admin", "accountant"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def today_str() -> str:
    return date.today().isoformat()


def new_id() -> str:
    return str(uuid.uuid4())


def money(v: Any) -> float:
    try:
        return round(float(v or 0), 2)
    except (TypeError, ValueError):
        return 0.0


class D:
    """The server objects the HRMS package is allowed to use."""

    def __init__(self, deps: dict):
        self.db = deps["db"]
        self.user = deps["get_current_user"]
        self.enrich = deps["enrich_user"]
        self.scoped_center_ids = deps["scoped_center_ids"]
        self.scope_staff_query = deps["scope_staff_query"]
        self.notify = deps["notify"]
        self.json_safe = deps.get("json_safe", lambda x: x)
        self.put_object = deps.get("put_object")
        self.get_object = deps.get("get_object")
        self.storage_prefix = deps.get("storage_prefix", "")
        self.attach_chain = deps.get("attach_chain")
        self.hash_password = deps.get("hash_password")
        self.fy_for_date = deps.get("fy_for_date")
        self.fy_options = deps.get("fy_options")
        self.sync_exit = deps.get("sync_exit")
        self.txn_insert_one = deps.get("txn_insert_one")
        self.apply_revision = None  # set by the appraisal module for the daily cron


def is_super(user: dict) -> bool:
    return (user or {}).get("role") in SUPER_ROLES


def require_roles(user: dict, roles: set, what: str = "this action") -> None:
    if (user or {}).get("role") not in roles:
        raise HTTPException(403, f"You are not authorized for {what}")


# ---------------------------------------------------------------------------
# Company scope — a Super Admin sees every company, everyone else only the
# company they belong to (plus the companies of the centers mapped to them).
# ---------------------------------------------------------------------------
async def allowed_company_ids(d: D, user: dict) -> Optional[List[str]]:
    """Company ids the caller may touch; None means unrestricted (Super Admin).

    A user that belongs to a company never reaches outside it — not even through
    a centre shared with another company. Only a user without a company (legacy
    accounts mapped to centres alone) has its companies derived from its centres.
    """
    if is_super(user):
        return None
    await d.enrich(user)
    if user.get("company_id"):
        return [user["company_id"]]
    ids = set()
    centers = d.scoped_center_ids(user)
    if centers:
        async for c in d.db.centers.find({"id": {"$in": list(centers)}},
                                         {"_id": 0, "company_id": 1, "mappings": 1}):
            if c.get("company_id"):
                ids.add(c["company_id"])
            for m in (c.get("mappings") or []):
                if m.get("company_id"):
                    ids.add(m["company_id"])
    return sorted(ids)


async def company_filter(d: D, user: dict, requested: Optional[str] = None) -> dict:
    """Mongo filter restricting a query to the companies the caller may read."""
    ids = await allowed_company_ids(d, user)
    if ids is None:
        return {"company_id": requested} if requested else {}
    if requested:
        if requested not in ids:
            raise HTTPException(403, "This company is not mapped to you")
        return {"company_id": requested}
    return {"company_id": {"$in": ids or ["__none__"]}}


async def resolve_company(d: D, user: dict, requested: Optional[str]) -> str:
    """The company a new record belongs to. Mandatory for every HRMS master."""
    ids = await allowed_company_ids(d, user)
    cid = requested or (ids[0] if ids and len(ids) == 1 else None)
    if not cid:
        raise HTTPException(400, "Company is required")
    if ids is not None and cid not in ids:
        raise HTTPException(403, "This company is not mapped to you")
    if not await d.db.companies.find_one({"id": cid}, {"_id": 0, "id": 1}):
        raise HTTPException(404, "Company not found")
    return cid


async def company_center_ids(d: D, company_id: str) -> List[str]:
    """Every center of a company (direct field or entity mapping)."""
    rows = await d.db.centers.find(
        {"$or": [{"company_id": company_id}, {"mappings.company_id": company_id}]},
        {"_id": 0, "id": 1}).to_list(5000)
    return [r["id"] for r in rows]


async def staff_company_id(d: D, staff: dict) -> Optional[str]:
    """The company of an employee — stamped on the record or taken from its center."""
    if staff.get("company_id"):
        return staff["company_id"]
    if staff.get("center_id"):
        c = await d.db.centers.find_one({"id": staff["center_id"]},
                                        {"_id": 0, "company_id": 1, "mappings": 1})
        if c:
            if c.get("company_id"):
                return c["company_id"]
            for m in (c.get("mappings") or []):
                if m.get("company_id"):
                    return m["company_id"]
    return None


NO_COMPANY = [{"company_id": None}, {"company_id": ""}, {"company_id": {"$exists": False}}]


def company_match(company_ids: List[str], center_ids: List[str]) -> dict:
    """A record belongs to these companies when it carries one of their company_id,
    or sits at one of their centres WITHOUT another company's stamp."""
    return {"$or": [
        {"company_id": {"$in": company_ids}},
        {"$and": [{"center_id": {"$in": center_ids}}, {"$or": NO_COMPANY}]},
    ]}


async def staff_scope_filter(d: D, user: dict, company_id: Optional[str] = None) -> dict:
    """A db.staff filter for the caller: their centers, inside their companies.

    An employee stamped with another company is never returned, even when they
    sit at a centre the caller can see.
    """
    q: dict = {}
    d.scope_staff_query(user, q)
    ids = await allowed_company_ids(d, user)
    if company_id and ids is not None and company_id not in ids:
        raise HTTPException(403, "This company is not mapped to you")
    targets = [company_id] if company_id else (ids if ids is not None else [])
    if targets:
        centers: List[str] = []
        for cid in targets:
            centers.extend(await company_center_ids(d, cid))
        q["$and"] = [*(q.get("$and") or []), company_match(targets, centers)]
    return q


async def assert_staff_access(d: D, user: dict, staff: dict) -> None:
    """A caller may only act on an employee their own list query would return."""
    if is_super(user):
        return
    flt = await staff_scope_filter(d, user)
    if not await d.db.staff.count_documents({**flt, "id": staff["id"]}, limit=1):
        raise HTTPException(403, "This employee is outside your company / center scope")


async def assert_record_scope(d: D, user: dict, row: dict) -> None:
    """A workflow record (appraisal, separation, settlement) is in scope only when
    the employee it belongs to — and therefore its company — is in scope."""
    if is_super(user):
        return
    staff = await d.db.staff.find_one({"id": row.get("staff_id")}, {"_id": 0, "id": 1}) \
        if row.get("staff_id") else None
    if staff:
        await assert_staff_access(d, user, staff)
        return
    ids = await allowed_company_ids(d, user)
    if ids is not None and (not row.get("company_id") or row["company_id"] not in ids):
        raise HTTPException(403, "This record is outside your company scope")


# ---------------------------------------------------------------------------
# Human-readable codes: DEPT-0001, DESG-0001, EMP-2026-0001, APR-0001 …
# ---------------------------------------------------------------------------
async def next_code(d: D, prefix: str, company_id: Optional[str], width: int = 4,
                    year: Optional[str] = None) -> str:
    key = f"{prefix}:{company_id or 'global'}:{year or ''}"
    row = await d.db.hrms_counters.find_one_and_update(
        {"_id": key}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    seq = int((row or {}).get("seq", 1))
    return f"{prefix}-{year + '-' if year else ''}{str(seq).zfill(width)}"


# ---------------------------------------------------------------------------
# Audit trail — every create / update / approval of an HRMS record.
# ---------------------------------------------------------------------------
SENSITIVE = ("monthly_salary", "ctc", "per_day_rate", "bank_account_no", "ifsc", "pan",
             "aadhaar_last4", "reports_to_id", "designation_id", "department_id", "center_id")


def diff(before: Optional[dict], after: Optional[dict]) -> dict:
    """Changed fields as {field: [old, new]} — the record of previous values."""
    skip = ("_id", "updated_at", "updated_by", "updated_by_name")
    out = {}
    for k, v in (after or {}).items():
        old = (before or {}).get(k)
        if old != v and k not in skip:
            out[k] = [old, v]
    return out


async def audit(d: D, user: dict, entity: str, entity_id: str, action: str,
                company_id: Optional[str] = None, before: Optional[dict] = None,
                after: Optional[dict] = None, remarks: str = "") -> None:
    changes = diff(before, after) if (before or after) else {}
    await d.db.hrms_audit.insert_one({
        "id": new_id(), "entity": entity, "entity_id": entity_id, "action": action,
        "company_id": company_id, "changes": changes,
        "sensitive": [k for k in changes if k in SENSITIVE],
        "remarks": remarks or "",
        "by_user_id": (user or {}).get("id"), "by_name": (user or {}).get("name"),
        "by_role": (user or {}).get("role"), "at": now_iso(),
    })


def history_entry(user: dict, action: str, remarks: str = "", extra: Optional[dict] = None) -> dict:
    """One row of a workflow trail: who did what, when, and why."""
    return {"action": action, "remarks": remarks or "",
            "by_user_id": (user or {}).get("id"), "by_name": (user or {}).get("name"),
            "by_role": (user or {}).get("role"), "at": now_iso(), **(extra or {})}


def stamp_create(user: dict, doc: dict) -> dict:
    doc.setdefault("id", new_id())
    doc["created_at"] = now_iso()
    doc["created_by"] = (user or {}).get("id")
    doc["created_by_name"] = (user or {}).get("name")
    return doc


def stamp_update(user: dict, patch: dict) -> dict:
    patch["updated_at"] = now_iso()
    patch["updated_by"] = (user or {}).get("id")
    patch["updated_by_name"] = (user or {}).get("name")
    return patch


# ---------------------------------------------------------------------------
# Exports: Excel (openpyxl), PDF (reportlab) and spreadsheet imports.
# ---------------------------------------------------------------------------
def xlsx_response(filename: str, headers: List[str], rows: List[List[Any]],
                  title: str = "Sheet1") -> Response:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws.append(headers)
    fill = PatternFill("solid", fgColor="7C3AED")
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = fill
        c.alignment = Alignment(horizontal="center")
    for r in rows:
        ws.append(["" if v is None else v for v in r])
    for i, h in enumerate(headers, start=1):
        width = max([len(str(h))] + [len(str(r[i - 1])) for r in rows[:200] if len(r) >= i] or [10])
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = min(42, max(12, width + 3))
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def pdf_response(filename: str, title: str, headers: List[str], rows: List[List[Any]],
                 subtitle: str = "") -> Response:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), topMargin=14 * mm, bottomMargin=12 * mm,
                            leftMargin=10 * mm, rightMargin=10 * mm, title=title)
    styles = getSampleStyleSheet()
    body = styles["BodyText"]
    body.fontSize = 7.5
    body.leading = 9.5
    story = [Paragraph(f"<b>{title}</b>", styles["Title"])]
    if subtitle:
        story.append(Paragraph(subtitle, styles["Normal"]))
    story.append(Spacer(1, 6))
    data = [[Paragraph(f"<b>{h}</b>", body) for h in headers]]
    for r in rows:
        data.append([Paragraph(str("" if v is None else v), body) for v in r])
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7C3AED")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#DDD6FE")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F3FF")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(table)
    doc.build(story)
    return Response(content=buf.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def parse_table_upload(data: bytes, filename: str) -> List[dict]:
    """Rows of an uploaded .csv / .xlsx as dicts keyed by the header row."""
    name = (filename or "").lower()
    if name.endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb.active
        rows = [[("" if c is None else str(c).strip()) for c in r] for r in ws.iter_rows(values_only=True)]
    else:
        text = data.decode("utf-8-sig", errors="replace")
        rows = [r for r in csv.reader(io.StringIO(text))]
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if not rows:
        return []
    headers = [str(h or "").strip().lower().replace(" ", "_") for h in rows[0]]
    out = []
    for r in rows[1:]:
        out.append({headers[i]: (str(r[i]).strip() if i < len(r) and r[i] is not None else "")
                    for i in range(len(headers))})
    return out


async def ensure_indexes(d: D) -> None:
    await d.db.departments.create_index([("company_id", 1), ("name", 1)])
    await d.db.departments.create_index([("code", 1)])
    await d.db.designations.create_index([("company_id", 1), ("name", 1), ("department_id", 1)])
    await d.db.designations.create_index([("code", 1)])
    await d.db.reporting_history.create_index([("staff_id", 1), ("changed_at", -1)])
    await d.db.hrms_audit.create_index([("entity", 1), ("entity_id", 1), ("at", -1)])
    await d.db.hrms_audit.create_index([("company_id", 1), ("at", -1)])
    await d.db.staff.create_index([("department_id", 1)])
    await d.db.staff.create_index([("designation_id", 1)])
    await d.db.staff.create_index([("reports_to_id", 1)])
    await d.db.appraisal_cycles.create_index([("company_id", 1), ("period_from", -1)])
    await d.db.kpi_master.create_index([("company_id", 1), ("active", 1)])
    await d.db.appraisals.create_index([("cycle_id", 1), ("staff_id", 1)])
    await d.db.appraisals.create_index([("company_id", 1), ("status", 1)])
    await d.db.appraisals.create_index([("staff_id", 1), ("created_at", -1)])
    await d.db.salary_revisions.create_index([("status", 1), ("effective_from", 1)])
    await d.db.resignations.create_index([("company_id", 1), ("status", 1)])
    await d.db.resignations.create_index([("staff_id", 1), ("created_at", -1)])
    await d.db.settlements.create_index([("company_id", 1), ("status", 1)])
    await d.db.settlements.create_index([("staff_id", 1)])
    await d.db.hrms_letters.create_index([("staff_id", 1), ("generated_at", -1)])
    await d.db.hrms_letters.create_index([("ref_id", 1)])
    await d.db.hrms_letter_templates.create_index([("company_id", 1), ("kind", 1), ("is_active", 1)])
    await d.db.hrms_settings.create_index([("company_id", 1)])
