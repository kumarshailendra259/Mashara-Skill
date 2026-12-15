"""Company HR policy: statutory rates and the letter templates every HR letter
is rendered from. One row per company, editable by the Super Admin, the Company
Admin, HR and Finance.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from .core import (D, FINANCE_ROLES, HR_READ_ROLES, HR_WRITE_ROLES, audit, company_filter,
                   is_super, new_id, now_iso, require_roles, resolve_company, stamp_create,
                   stamp_update)

# Indian statutory defaults — every one of them editable per company.
DEFAULTS = {
    "basic_pct_of_gross": 50.0,
    "pf_enabled": True, "pf_employee_pct": 12.0, "pf_employer_pct": 13.0, "pf_wage_ceiling": 15000.0,
    "esi_enabled": True, "esi_employee_pct": 0.75, "esi_employer_pct": 3.25, "esi_wage_limit": 21000.0,
    "gratuity_enabled": True, "gratuity_days": 15.0, "gratuity_divisor": 26.0,
    "gratuity_min_years": 5.0, "gratuity_cap": 2000000.0,
    "notice_period_days": 30, "notice_recovery_basis": "gross",   # gross | basic
    "leave_encashment_enabled": True, "leave_encashment_basis": "gross", "leave_encashment_max_days": 0,
    "monthly_days_divisor": 30.0,
    "tds_pct": 0.0,
    "probation_months": 6,
    "settlement_due_days": 45,
}

LETTER_KINDS = ["appointment", "confirmation", "increment", "promotion",
                "relieving", "experience", "fnf_statement"]
LETTER_LABELS = {
    "appointment": "Appointment Letter", "confirmation": "Confirmation Letter",
    "increment": "Increment Letter", "promotion": "Promotion Letter",
    "relieving": "Relieving Letter", "experience": "Experience Certificate",
    "fnf_statement": "Full & Final Settlement Statement",
}

SETTINGS_WRITE_ROLES = HR_WRITE_ROLES | FINANCE_ROLES


class StatutoryIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    company_id: Optional[str] = None
    basic_pct_of_gross: float = Field(default=50.0, ge=0, le=100)
    pf_enabled: bool = True
    pf_employee_pct: float = Field(default=12.0, ge=0, le=100)
    pf_employer_pct: float = Field(default=13.0, ge=0, le=100)
    pf_wage_ceiling: float = Field(default=15000.0, ge=0)
    esi_enabled: bool = True
    esi_employee_pct: float = Field(default=0.75, ge=0, le=100)
    esi_employer_pct: float = Field(default=3.25, ge=0, le=100)
    esi_wage_limit: float = Field(default=21000.0, ge=0)
    gratuity_enabled: bool = True
    gratuity_days: float = Field(default=15.0, ge=0, le=31)
    gratuity_divisor: float = Field(default=26.0, gt=0, le=31)
    gratuity_min_years: float = Field(default=5.0, ge=0)
    gratuity_cap: float = Field(default=2000000.0, ge=0)
    notice_period_days: int = Field(default=30, ge=0, le=365)
    notice_recovery_basis: str = "gross"
    leave_encashment_enabled: bool = True
    leave_encashment_basis: str = "gross"
    leave_encashment_max_days: int = Field(default=0, ge=0, le=365)
    monthly_days_divisor: float = Field(default=30.0, gt=0, le=31)
    tds_pct: float = Field(default=0.0, ge=0, le=100)
    probation_months: int = Field(default=6, ge=0, le=36)
    settlement_due_days: int = Field(default=45, ge=0, le=365)


async def company_policy(d: D, company_id: Optional[str]) -> dict:
    """Saved policy merged over the statutory defaults."""
    row = await d.db.hrms_settings.find_one({"company_id": company_id}, {"_id": 0}) if company_id else None
    return {**DEFAULTS, **{k: v for k, v in (row or {}).items() if k in DEFAULTS}}


def mount(router: APIRouter, d: D) -> None:

    @router.get("/hr-policy-settings")
    async def get_statutory(company_id: Optional[str] = None, user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES | FINANCE_ROLES, "the HR policy settings")
        cid = company_id
        if not cid and not is_super(user):
            cid = user.get("company_id")
        policy = await company_policy(d, cid)
        return {"company_id": cid, **policy}

    @router.put("/hr-policy-settings")
    async def set_statutory(body: StatutoryIn, user=Depends(d.user)):
        require_roles(user, SETTINGS_WRITE_ROLES, "changing the HR policy settings")
        cid = await resolve_company(d, user, body.company_id)
        before = await d.db.hrms_settings.find_one({"company_id": cid}, {"_id": 0})
        patch = {k: getattr(body, k) for k in DEFAULTS}
        if body.notice_recovery_basis not in ("gross", "basic"):
            raise HTTPException(400, "Notice recovery basis must be gross or basic")
        if before:
            await d.db.hrms_settings.update_one({"company_id": cid}, {"$set": stamp_update(user, patch)})
        else:
            await d.db.hrms_settings.insert_one(stamp_create(user, {"company_id": cid, **patch}))
        await audit(d, user, "hr_policy", cid, "updated", cid, before, {"company_id": cid, **patch})
        return {"company_id": cid, **patch}

    # ---------------- Letter templates (DOCX with {{placeholders}}) ----------------
    @router.get("/letter-templates")
    async def list_letter_templates(company_id: Optional[str] = None, user=Depends(d.user)):
        require_roles(user, HR_READ_ROLES, "the letter templates")
        flt = await company_filter(d, user, company_id)
        rows = await d.db.hrms_letter_templates.find(flt, {"_id": 0}).sort([("uploaded_at", -1)]).to_list(200)
        return {"kinds": [{"key": k, "label": LETTER_LABELS[k]} for k in LETTER_KINDS], "templates": rows}

    @router.post("/letter-templates")
    async def upload_letter_template(kind: str = Form(...), company_id: Optional[str] = Form(None),
                                     file: UploadFile = File(...), user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "uploading a letter template")
        if kind not in LETTER_KINDS:
            raise HTTPException(400, f"Unknown letter type. Allowed: {', '.join(LETTER_KINDS)}")
        if not (file.filename or "").lower().endswith(".docx"):
            raise HTTPException(400, "Upload a .docx template (placeholders like {{staff_name}})")
        cid = await resolve_company(d, user, company_id)
        data = await file.read()
        if len(data) > 10 * 1024 * 1024:
            raise HTTPException(413, "Template too large (max 10MB)")
        tid = new_id()
        path = f"{d.storage_prefix}/hrms/letter-templates/{cid}/{kind}/{tid}.docx"
        d.put_object(path, data, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        await d.db.hrms_letter_templates.update_many({"company_id": cid, "kind": kind}, {"$set": {"is_active": False}})
        doc = stamp_create(user, {"id": tid, "company_id": cid, "kind": kind, "label": LETTER_LABELS[kind],
                                  "filename": file.filename, "file_path": path, "is_active": True,
                                  "uploaded_at": now_iso()})
        await d.db.hrms_letter_templates.insert_one(doc)
        await audit(d, user, "letter_template", tid, "uploaded", cid, None, doc)
        doc.pop("_id", None)
        return doc

    @router.delete("/letter-templates/{tid}")
    async def delete_letter_template(tid: str, user=Depends(d.user)):
        require_roles(user, HR_WRITE_ROLES, "deleting a letter template")
        row = await d.db.hrms_letter_templates.find_one({"id": tid}, {"_id": 0})
        if not row:
            raise HTTPException(404, "Template not found")
        await resolve_company(d, user, row.get("company_id"))
        await d.db.hrms_letter_templates.update_one({"id": tid}, {"$set": {"is_active": False}})
        await audit(d, user, "letter_template", tid, "deactivated", row.get("company_id"), row, None)
        return {"deactivated": True}
