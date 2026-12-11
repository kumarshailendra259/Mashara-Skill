"""Company backfill: analyse, apply and review-queue handling."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from .resolver import HOPS, PASS_ORDER, Resolver

REVIEW = "tenancy_review"
RUNS = "tenancy_runs"
BATCH = 500


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _label(doc: dict) -> str:
    for k in ("name", "center_name", "purpose", "description", "title", "employee_code", "candidate_name"):
        v = doc.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()[:80]
    return doc.get("id", "")[:12]


async def _existing_collections(db) -> List[str]:
    names = set(await db.list_collection_names())
    return [c for c in PASS_ORDER if c in names and c in HOPS]


async def analyze(db) -> dict:
    """Dry run: what a backfill would do, without writing anything."""
    names = set(await db.list_collection_names())
    res = Resolver(db, existing=list(names))
    rows: List[dict] = []
    totals = {"total": 0, "already": 0, "resolvable": 0, "unresolved": 0}
    for coll in await _existing_collections(db):
        total = await db[coll].count_documents({})
        already = await db[coll].count_documents({"company_id": {"$nin": [None, ""]}})
        by_hop: Dict[str, int] = {}
        unresolved = 0
        samples: List[dict] = []
        cursor = db[coll].find({"company_id": {"$in": [None, ""]}}, {"_id": 0}).limit(20000)
        async for doc in cursor:
            cid, hop = await res.resolve(coll, doc)
            if cid:
                res._cache[(coll, doc.get("id"))] = cid  # simulate: children see parents
                by_hop[hop] = by_hop.get(hop, 0) + 1
            else:
                unresolved += 1
                if len(samples) < 5:
                    samples.append({"id": doc.get("id"), "label": _label(doc)})
        resolvable = sum(by_hop.values())
        rows.append({
            "collection": coll, "total": total, "already_mapped": already,
            "resolvable": resolvable, "unresolved": unresolved,
            "by_hop": by_hop, "samples": samples,
        })
        totals["total"] += total
        totals["already"] += already
        totals["resolvable"] += resolvable
        totals["unresolved"] += unresolved
    return {"generated_at": _now(), "totals": totals, "collections": rows}


async def apply(db, actor: dict, collections: Optional[List[str]] = None) -> dict:
    """Write company_id where it can be derived; queue the rest for review."""
    names = set(await db.list_collection_names())
    res = Resolver(db, existing=list(names))
    wanted = set(collections or [])
    result: List[dict] = []
    run_id = str(uuid.uuid4())
    for coll in await _existing_collections(db):
        if wanted and coll not in wanted:
            continue
        mapped = 0
        queued = 0
        by_hop: Dict[str, int] = {}
        cursor = db[coll].find({"company_id": {"$in": [None, ""]}}, {"_id": 0}).limit(50000)
        async for doc in cursor:
            cid, hop = await res.resolve(coll, doc)
            if cid:
                await db[coll].update_one({"id": doc["id"]}, {"$set": {
                    "company_id": cid, "company_mapped_by": hop, "company_mapped_at": _now(),
                }})
                res._cache[(coll, doc["id"])] = cid  # children in later passes see it
                by_hop[hop] = by_hop.get(hop, 0) + 1
                mapped += 1
            else:
                await db[REVIEW].update_one(
                    {"collection": coll, "record_id": doc.get("id")},
                    {"$set": {
                        "collection": coll, "record_id": doc.get("id"), "label": _label(doc),
                        "status": "pending", "run_id": run_id, "queued_at": _now(),
                    }, "$setOnInsert": {"id": str(uuid.uuid4())}},
                    upsert=True,
                )
                queued += 1
        result.append({"collection": coll, "mapped": mapped, "queued_for_review": queued, "by_hop": by_hop})
    doc = {
        "id": run_id, "at": _now(), "by": actor.get("id"), "by_email": actor.get("email"),
        "collections": result,
        "mapped_total": sum(r["mapped"] for r in result),
        "queued_total": sum(r["queued_for_review"] for r in result),
    }
    await db[RUNS].insert_one(dict(doc))
    doc.pop("_id", None)
    return doc


async def review_queue(db, status: str = "pending", limit: int = 200) -> List[dict]:
    q = {} if status == "all" else {"status": status}
    rows = await db[REVIEW].find(q, {"_id": 0}).sort("queued_at", -1).to_list(5000)
    if status == "pending":
        # Auto-close items whose record has since been mapped (by a later apply or manually).
        fresh: List[dict] = []
        stale: List[str] = []
        for r in rows:
            doc = await db[r["collection"]].find_one({"id": r["record_id"]}, {"_id": 0, "company_id": 1})
            if not doc:
                stale.append(r["id"])
            elif doc.get("company_id"):
                stale.append(r["id"])
            else:
                fresh.append(r)
        if stale:
            await db[REVIEW].update_many({"id": {"$in": stale}}, {"$set": {
                "status": "auto_closed", "resolved_at": _now(),
            }})
        rows = fresh
    return rows[:limit]


async def resolve_review(db, review_id: str, company_id: str, actor: dict) -> dict:
    item = await db[REVIEW].find_one({"id": review_id}, {"_id": 0})
    if not item:
        return {"ok": False, "reason": "not_found"}
    await db[item["collection"]].update_one({"id": item["record_id"]}, {"$set": {
        "company_id": company_id, "company_mapped_by": "manual", "company_mapped_at": _now(),
    }})
    await db[REVIEW].update_one({"id": review_id}, {"$set": {
        "status": "resolved", "company_id": company_id,
        "resolved_by": actor.get("email"), "resolved_at": _now(),
    }})
    return {"ok": True, "collection": item["collection"], "record_id": item["record_id"], "company_id": company_id}
