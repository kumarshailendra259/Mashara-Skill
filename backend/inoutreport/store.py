"""Monthly IN-OUT Report — scope, storage and audit helpers.

Reads the ERP masters (companies, centres, batches, candidates) but never writes to
them: generated reports live only in the ior_* collections.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

IST = timezone(timedelta(hours=5, minutes=30))

REPORT_ROLES = {"admin", "super_admin", "company_admin", "manager", "center_manager", "hr"}
SUPER_ROLES = {"admin", "super_admin"}
COMPANY_ROLES = {"company_admin", "manager", "hr"}


def new_id() -> str:
    return str(uuid.uuid4())


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def now_ist() -> str:
    return datetime.now(IST).strftime("%d-%m-%Y %I:%M %p IST")


def is_super(user: dict) -> bool:
    return (user or {}).get("role") in SUPER_ROLES


def company_of(user: dict) -> str:
    return (user or {}).get("active_company_id") or (user or {}).get("company_id") or ""


def centre_ids(user: dict) -> list:
    return [c for c in ((user or {}).get("assigned_center_ids")
                        or (user or {}).get("_associated_center_ids") or []) if c]


def scope(user: dict) -> dict:
    """Super Admin: every company. Company roles: their company. Centre roles: their centres."""
    if is_super(user):
        return {}
    role = (user or {}).get("role")
    cid = company_of(user) or "__none__"
    if role in COMPANY_ROLES:
        return {"company_id": cid}
    return {"company_id": cid, "center_id": {"$in": centre_ids(user) or ["__none__"]}}


def may_use_centre(user: dict, center_id: str) -> bool:
    if is_super(user) or (user or {}).get("role") in COMPANY_ROLES:
        return True
    return center_id in centre_ids(user)


class Store:
    def __init__(self, deps: dict):
        self.db = deps["db"]
        self._put = deps["put_object"]
        self._get = deps["get_object"]
        self.prefix = deps.get("storage_prefix") or "finance-tracker"

    async def put(self, kind: str, filename: str, data: bytes, content_type: str) -> dict:
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
        fid = new_id()
        path = f"{self.prefix}/inout/{kind}/{fid}.{ext[:8]}"
        await asyncio.to_thread(self._put, path, data, content_type)
        return {"path": path, "filename": filename, "size": len(data)}

    async def get(self, path: str) -> tuple[bytes, str]:
        return await asyncio.to_thread(self._get, path)

    async def audit(self, user: dict, action: str, report_id: str, detail: str):
        await self.db.ior_audit.insert_one({
            "id": new_id(), "at": now_iso(), "at_ist": now_ist(),
            "company_id": company_of(user), "report_id": report_id,
            "by": (user or {}).get("id", ""),
            "by_name": (user or {}).get("name") or (user or {}).get("email") or "",
            "by_role": (user or {}).get("role", ""),
            "action": action, "detail": detail[:500]})

    async def report(self, rid: str, user: dict) -> dict:
        doc = await self.db.ior_reports.find_one({"id": rid, "deleted": {"$ne": True}}, {"_id": 0})
        if not doc:
            raise HTTPException(404, "Report not found")
        if not is_super(user):
            if doc.get("company_id") != company_of(user):
                raise HTTPException(404, "Report not found")
            if not may_use_centre(user, doc.get("center_id") or ""):
                raise HTTPException(403, "This report belongs to a centre you are not mapped to.")
        return doc


async def ensure_indexes(db):
    await db.ior_reports.create_index([("company_id", 1), ("created_at", -1)])
    await db.ior_reports.create_index([("center_id", 1), ("year", -1), ("month", -1)])
    await db.ior_rows.create_index([("report_id", 1), ("sr", 1)])
    await db.ior_audit.create_index([("report_id", 1), ("at", -1)])
