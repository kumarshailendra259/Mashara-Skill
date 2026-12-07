"""Mashara Documents Studio — shared storage, scope and audit helpers.

The Studio keeps its own collections (ds_*). It never reads or writes the ERP's
companies, candidates, HRMS or payroll data.
"""
from __future__ import annotations

import asyncio
import re
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException

STUDIO_ROLES = {"admin", "super_admin", "company_admin"}
SUPER_ROLES = {"admin", "super_admin"}

DEFAULT_SETTINGS = {
    "require_approval": True,
    "retention_days": 90,
    "file_name_pattern": "{candidate_id}_{candidate_name}_{employer}_{document_type}",
    "max_rows_per_run": 1000,
}


def new_id() -> str:
    return str(uuid.uuid4())


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def is_super(user: dict) -> bool:
    return (user or {}).get("role") in SUPER_ROLES


def company_of(user: dict) -> str:
    return (user or {}).get("active_company_id") or (user or {}).get("company_id") or ""


def scope(user: dict) -> dict:
    """Every query is scoped: a Super Admin sees all, anyone else only their company."""
    if is_super(user):
        return {}
    cid = company_of(user)
    return {"company_id": cid or "__none__"}


def safe_name(value, fallback: str = "file") -> str:
    out = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value or "").strip())
    out = re.sub(r"_+", "_", out).strip("._-")
    return out[:80] or fallback


class Store:
    """Thin wrapper over the ERP's object storage and the ds_* collections."""

    def __init__(self, deps: dict):
        self.db = deps["db"]
        self._put = deps["put_object"]
        self._get = deps["get_object"]
        self.prefix = deps.get("storage_prefix") or "finance-tracker"

    async def put(self, kind: str, filename: str, data: bytes, content_type: str) -> dict:
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
        fid = new_id()
        path = f"{self.prefix}/docstudio/{kind}/{fid}.{ext[:8]}"
        await asyncio.to_thread(self._put, path, data, content_type)
        return {"id": fid, "path": path, "filename": filename, "size": len(data),
                "content_type": content_type}

    async def get(self, path: str) -> tuple[bytes, str]:
        return await asyncio.to_thread(self._get, path)

    async def audit(self, user: dict, action: str, entity: str, entity_id: str, detail: str,
                    extra: dict | None = None):
        await self.db.ds_audit.insert_one({
            "id": new_id(), "at": now_iso(), "company_id": company_of(user),
            "by": (user or {}).get("id", ""),
            "by_name": (user or {}).get("name") or (user or {}).get("email") or "",
            "by_role": (user or {}).get("role", ""),
            "action": action, "entity": entity, "entity_id": entity_id,
            "detail": detail[:500], **(extra or {})})

    async def settings_for(self, user: dict) -> dict:
        cid = company_of(user)
        doc = await self.db.ds_settings.find_one({"company_id": cid}, {"_id": 0}) or {}
        return {**DEFAULT_SETTINGS, **{k: v for k, v in doc.items() if k in DEFAULT_SETTINGS}}

    async def one(self, coll: str, oid: str, user: dict, label: str) -> dict:
        doc = await self.db[coll].find_one({"id": oid, **scope(user)}, {"_id": 0})
        if not doc:
            raise HTTPException(404, f"{label} not found")
        return doc


async def ensure_indexes(db):
    await db.ds_employers.create_index([("company_id", 1), ("employer_code", 1)])
    await db.ds_categories.create_index([("company_id", 1), ("key", 1)])
    await db.ds_templates.create_index([("company_id", 1), ("employer_id", 1), ("category_key", 1)])
    await db.ds_sheet_rows.create_index([("sheet_id", 1), ("row_no", 1)])
    await db.ds_documents.create_index([("run_id", 1), ("row_no", 1)])
    await db.ds_documents.create_index([("company_id", 1), ("employer_id", 1)])
    await db.ds_photos.create_index([("company_id", 1), ("match_key", 1)])
    await db.ds_audit.create_index([("company_id", 1), ("at", -1)])
