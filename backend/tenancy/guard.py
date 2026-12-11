"""Company isolation guard.

Runs in two modes, stored in `tenancy_settings`:
  * report (default) — cross-company access is recorded in `tenancy_violations`
    and the request continues, so production cannot break while mappings settle.
  * strict — the same access returns 403.

Only single-record paths are inspected here (`/api/payments/<id>` …), which is
where a crafted id can reach another tenant's row. List endpoints are filtered
in the endpoints themselves.
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Optional

SETTINGS = "tenancy_settings"
VIOLATIONS = "tenancy_violations"
SUPER_ROLES = {"admin", "super_admin"}

# path segment -> mongo collection
GUARDED = {
    "centers": "centers", "projects": "projects", "work-orders": "work_orders",
    "batches": "batches", "candidates": "candidates", "staff": "staff",
    "payments": "payments", "transactions": "transactions",
    "reimbursements": "reimbursements", "advances": "advances",
    "quotations": "quotations", "partners": "partners", "vendors": "vendors",
}
_ID = r"[0-9a-fA-F-]{8,}"
_PATH = re.compile(rf"^/api/({'|'.join(GUARDED)})/({_ID})(?:/|$)")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def get_mode(db) -> str:
    doc = await db[SETTINGS].find_one({"id": "mode"}, {"_id": 0, "value": 1})
    return (doc or {}).get("value") or "strict"


async def set_mode(db, mode: str, actor: dict) -> dict:
    mode = "strict" if mode == "strict" else "report"
    await db[SETTINGS].update_one({"id": "mode"}, {"$set": {
        "id": "mode", "value": mode, "changed_by": actor.get("email"), "changed_at": _now(),
    }}, upsert=True)
    return {"mode": mode}


async def log_violation(db, *, user: dict, collection: str, record_id: str,
                        record_company: Optional[str], user_company: Optional[str],
                        path: str, method: str, blocked: bool) -> None:
    await db[VIOLATIONS].insert_one({
        "id": str(uuid.uuid4()), "at": _now(),
        "user_id": user.get("id"), "email": user.get("email"), "role": user.get("role"),
        "user_company_id": user_company, "record_company_id": record_company,
        "collection": collection, "record_id": record_id,
        "path": path, "method": method, "blocked": blocked,
    })


def match_path(path: str):
    m = _PATH.match(path)
    if not m:
        return None
    return GUARDED[m.group(1)], m.group(2)


async def check(db, user: dict, path: str, method: str):
    """Returns None when allowed, or the violation dict when it was blocked."""
    hit = match_path(path)
    if not hit or not user:
        return None
    if user.get("role") in SUPER_ROLES:
        return None
    user_company = user.get("company_id")
    if not user_company:
        return None
    collection, rec_id = hit
    doc = await db[collection].find_one({"id": rec_id}, {"_id": 0, "company_id": 1})
    if not doc:
        return None
    rec_company = doc.get("company_id")
    if not rec_company or rec_company == user_company:
        return None
    blocked = await get_mode(db) == "strict"
    await log_violation(db, user=user, collection=collection, record_id=rec_id,
                        record_company=rec_company, user_company=user_company,
                        path=path, method=method, blocked=blocked)
    return {"blocked": blocked, "collection": collection} if blocked else None


async def violations(db, limit: int = 200) -> list:
    return await db[VIOLATIONS].find({}, {"_id": 0}).sort("at", -1).to_list(limit)


async def violation_summary(db) -> dict:
    rows = await db[VIOLATIONS].aggregate([
        {"$group": {"_id": {"email": "$email", "collection": "$collection"},
                    "n": {"$sum": 1}, "last": {"$max": "$at"}}},
        {"$sort": {"n": -1}}, {"$limit": 50},
    ]).to_list(50)
    return {
        "mode": await get_mode(db),
        "total": await db[VIOLATIONS].count_documents({}),
        "blocked": await db[VIOLATIONS].count_documents({"blocked": True}),
        "top": [{"email": r["_id"].get("email"), "collection": r["_id"].get("collection"),
                 "count": r["n"], "last_at": r["last"]} for r in rows],
    }
