"""Derive the owning company of a record from its relationships.

Every company-owned collection declares an ordered list of hops. The first hop
that yields a company wins, and the hop name is stored on the record as
`company_mapped_by` so an auditor can see *why* a record belongs to a company.
Structural links are always tried before the record's creator.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

# collection -> ordered hops. Each hop is (source_field, lookup_collection, label).
# lookup_collection None means the field already holds a company id.
HOPS: Dict[str, List[Tuple[str, Optional[str], str]]] = {
    "centers": [
        ("company_id", None, "direct"),
        ("project_id", "projects", "project"),
        ("partner_id", "partners", "partner"),
        ("created_by", "users", "creator"),
    ],
    "projects": [
        ("company_id", None, "direct"),
        ("created_by", "users", "creator"),
    ],
    "work_orders": [
        ("company_id", None, "direct"),
        ("project_id", "projects", "project"),
        ("created_by", "users", "creator"),
    ],
    "partners": [
        ("company_id", None, "direct"),
        ("created_by", "users", "creator"),
    ],
    "vendors": [
        ("company_id", None, "direct"),
        ("center_id", "centers", "center"),
        ("created_by", "users", "creator"),
    ],
    "batches": [
        ("company_id", None, "direct"),
        ("center_id", "centers", "center"),
        ("project_id", "projects", "project"),
        ("work_order_id", "work_orders", "work_order"),
        ("created_by", "users", "creator"),
    ],
    "candidates": [
        ("company_id", None, "direct"),
        ("batch_id", "batches", "batch"),
        ("center_id", "centers", "center"),
        ("created_by", "users", "creator"),
    ],
    "staff": [
        ("company_id", None, "direct"),
        ("center_id", "centers", "center"),
        ("user_id", "users", "user"),
        ("created_by", "users", "creator"),
    ],
    "payments": [
        ("company_id", None, "direct"),
        ("center_id", "centers", "center"),
        ("work_order_id", "work_orders", "work_order"),
        ("project_id", "projects", "project"),
        ("raised_by", "users", "creator"),
        ("created_by", "users", "creator"),
    ],
    "transactions": [
        ("company_id", None, "direct"),
        ("center_id", "centers", "center"),
        ("project_id", "projects", "project"),
        ("created_by", "users", "creator"),
    ],
    "reimbursements": [
        ("company_id", None, "direct"),
        ("center_id", "centers", "center"),
        ("raised_by", "users", "creator"),
        ("created_by", "users", "creator"),
    ],
    "advances": [
        ("company_id", None, "direct"),
        ("center_id", "centers", "center"),
        ("raised_by", "users", "creator"),
        ("created_by", "users", "creator"),
    ],
    "quotations": [
        ("company_id", None, "direct"),
        ("center_id", "centers", "center"),
        ("raised_by", "users", "creator"),
        ("created_by", "users", "creator"),
    ],
}

# Reverse hops: when a record has no outgoing link, look at the children that
# point BACK to it and take the most common company among them.
# collection -> [(child_collection, child_field, label)]
REVERSE: Dict[str, List[Tuple[str, str, str]]] = {
    "centers": [
        ("work_orders", "center_id", "work_order"),
        ("transactions", "center_id", "transaction"),
        ("batches", "center_id", "batch"),
        ("staff", "center_id", "staff"),
    ],
    "projects": [
        ("work_orders", "project_id", "work_order"),
        ("transactions", "project_id", "transaction"),
        ("batches", "project_id", "batch"),
    ],
    "partners": [
        ("transactions", "partner_id", "transaction"),
        ("batches", "partner_ids", "batch"),
        ("centers", "partner_id", "center"),
    ],
    "vendors": [
        ("transactions", "vendor_id", "transaction"),
    ],
}

# Order matters: parents are mapped before their children so a child hop can
# read the parent's freshly written company_id.
PASS_ORDER = [
    "centers", "projects", "partners", "work_orders", "vendors",
    "batches", "candidates", "staff",
    "payments", "quotations", "advances", "reimbursements", "transactions",
]


class Resolver:
    """Resolves company ids with a per-run lookup cache."""

    def __init__(self, db, existing: Optional[List[str]] = None):
        self.db = db
        self._cache: Dict[Tuple[str, str], Optional[str]] = {}
        self._has = set(existing or [c for pairs in REVERSE.values() for c, _, _ in pairs])

    async def _company_of(self, collection: str, rec_id: str) -> Optional[str]:
        key = (collection, rec_id)
        if key in self._cache:
            return self._cache[key]
        doc = await self.db[collection].find_one({"id": rec_id}, {"_id": 0, "company_id": 1})
        cid = (doc or {}).get("company_id") or None
        self._cache[key] = cid
        return cid

    async def _reverse(self, collection: str, rec_id: str) -> Tuple[Optional[str], str]:
        for child, field, label in REVERSE.get(collection, []):
            if child not in self._has:
                continue
            rows = await self.db[child].aggregate([
                {"$match": {field: rec_id, "company_id": {"$nin": [None, ""]}}},
                {"$group": {"_id": "$company_id", "n": {"$sum": 1}}},
                {"$sort": {"n": -1}}, {"$limit": 1},
            ]).to_list(1)
            if rows:
                return rows[0]["_id"], f"via_{label}"
        return None, "unresolved"

    async def resolve(self, collection: str, doc: dict) -> Tuple[Optional[str], str]:
        """Return (company_id, hop_label). (None, 'unresolved') when nothing matched."""
        for field, lookup, label in HOPS.get(collection, []):
            raw = doc.get(field)
            if not raw or not isinstance(raw, str):
                continue
            if lookup is None:
                return raw, label
            cid = await self._company_of(lookup, raw)
            if cid:
                return cid, label
        return await self._reverse(collection, doc.get("id") or "")
