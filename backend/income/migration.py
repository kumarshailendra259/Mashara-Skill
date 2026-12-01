"""Historical billing migration.

Legacy milestone income lives in `batch_payments` (batch-level lump sums raised
from the old Programs screen) and in the legacy `invoices` rows generated from
them. Those records are never modified, re-billed or deleted here. Migration
only *locks* what was already billed — it inserts candidate claims and ledger
balances so the new engine can never bill the same milestone twice, and reports
everything it could not reconcile as "Verification Required"."""
import uuid
from typing import List, Optional

from fastapi import HTTPException
from pymongo import UpdateOne
from pymongo.errors import BulkWriteError, DuplicateKeyError

from .core import D, milestone_pct, money, now_iso

MKEY = {"1st": "m1", "2nd": "m2", "3rd": "m3"}
LEGACY_MS = {"1st": "1st", "2nd": "2nd", "3rd": "3rd", "m1": "1st", "m2": "2nd", "m3": "3rd",
             "M1": "1st", "M2": "2nd", "M3": "3rd", "first": "1st", "second": "2nd", "third": "3rd"}

OK = "ready"
VERIFY = "verification_required"
DONE = "migrated"
BLOCKED = "blocked"


class MigrationService:
    def __init__(self, core, ledger, billing):
        self.core = core
        self.ledger = ledger
        self.billing = billing
        self.db = core.db

    async def _scope(self, user: dict, fy=None, center_id=None, work_order_id=None,
                     batch_id=None) -> List[dict]:
        q: dict = {}
        ids = await self.core.scope_center_ids(user)
        if ids is not None:
            q["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
        if center_id:
            await self.core.assert_center(user, center_id)
            q["center_id"] = center_id
        if work_order_id:
            q["work_order_id"] = work_order_id
        if batch_id:
            q["id"] = batch_id
        if fy and fy != "all":
            q["fy_year"] = fy
        return await self.db.batches.find(q, {"_id": 0}).to_list(5000)

    async def preview(self, user: dict, fy=None, center_id=None, work_order_id=None,
                      batch_id=None) -> dict:
        batches = await self._scope(user, fy, center_id, work_order_id, batch_id)
        by_id = {b["id"]: b for b in batches}
        bids = list(by_id)
        if not bids:
            return {"rows": [], "total": 0, "totals": {}}

        pays: dict = {}
        async for p in self.db.batch_payments.find({"batch_id": {"$in": bids}}, {"_id": 0}):
            ms = LEGACY_MS.get(str(p.get("milestone") or "").strip())
            if not ms:
                continue
            pays.setdefault((p["batch_id"], ms), []).append(p)
        async for inv in self.db.invoices.find(
                {"batch_id": {"$in": bids}, "billing_source": {"$ne": "income_billing"},
                 "status": {"$ne": "cancelled"}}, {"_id": 0}):
            ms = LEGACY_MS.get(str(inv.get("milestone_type") or "").strip())
            if not ms or inv.get("batch_payment_id"):
                continue
            pays.setdefault((inv["batch_id"], ms), []).append({
                "id": inv["id"], "legacy_invoice": True, "milestone": ms,
                "amount": money(inv.get("gross_payment") or inv.get("amount_payable")),
                "status": "received" if money(inv.get("disbursed_amount")) > 0 else "pending",
                "received_date": str(inv.get("payment_date") or "")[:10],
                "invoice_no": inv.get("invoice_no"),
            })

        done: dict = {}
        async for m in self.db.income_migration.find({"batch_id": {"$in": bids}}, {"_id": 0}):
            done[(m["batch_id"], m["milestone"])] = m
        claims: dict = {}
        async for c in self.db.candidate_billing_claims.find(
                {"batch_id": {"$in": bids}}, {"_id": 0, "batch_id": 1, "claim_key": 1}):
            claims.setdefault(c["batch_id"], set()).add(c["claim_key"])
        cand_counts: dict = {}
        async for g in self.db.candidates.aggregate([
                {"$match": {"batch_id": {"$in": bids}, "is_deleted": {"$ne": True}}},
                {"$group": {"_id": "$batch_id", "n": {"$sum": 1}}}]):
            cand_counts[g["_id"]] = g["n"]
        names = await self.core.names_for(center_ids={b.get("center_id") for b in batches},
                                          wo_ids={b.get("work_order_id") for b in batches})

        rows = []
        cache: dict = {}
        for (bid, ms), items in sorted(pays.items(), key=lambda kv: (kv[0][0], kv[0][1])):
            b = by_id[bid]
            legacy = money(sum(D(i.get("amount")) for i in items))
            received = money(sum(D(i.get("amount")) for i in items
                                 if str(i.get("status")) in ("received", "paid")))
            reasons, expected, per_cand, status = [], 0.0, 0.0, OK
            cands = cand_counts.get(bid, 0)
            policy = None
            if not b.get("work_order_id"):
                status, reasons = BLOCKED, ["Batch is not linked to a Work Order — link it first"]
            else:
                try:
                    ctx = await self.ledger.batch_context(bid, user)
                    policy = ctx["policy"]
                except HTTPException as exc:
                    status, reasons = VERIFY, [str(exc.detail)]
            if not cands:
                reasons.append("No candidate on the batch — amount cannot be split per candidate")
                status = VERIFY if status != BLOCKED else BLOCKED
            else:
                per_cand = money(D(legacy) / D(cands))
            if policy and cands:
                expected = await self._expected(bid, ms, user, cache)
                if expected and abs(expected - legacy) > max(1.0, expected * 0.01):
                    reasons.append(f"Legacy amount ₹{legacy:,.2f} does not match the configured "
                                   f"₹{expected:,.2f} for this milestone")
                    status = VERIFY if status != BLOCKED else BLOCKED
            if MKEY[ms] in (claims.get(bid) or set()):
                reasons.append("This milestone already has candidate claims in the new engine")
            mig = done.get((bid, ms))
            rows.append({
                "key": f"{bid}:{ms}", "batch_id": bid, "batch_name": b.get("name"),
                "center_id": b.get("center_id"), "center_name": names["center"].get(b.get("center_id")),
                "work_order_id": b.get("work_order_id"),
                "work_order_no": names["wo"].get(b.get("work_order_id")),
                "fy": b.get("fy_year"), "milestone": ms,
                "legacy_rows": len(items), "legacy_amount": legacy, "received_amount": received,
                "expected_amount": expected, "variance": money(D(legacy) - D(expected)) if expected else 0.0,
                "candidates": cands, "per_candidate": per_cand,
                "status": DONE if mig else status,
                "migration_status": (mig or {}).get("status"),
                "migrated_at": (mig or {}).get("at"),
                "reasons": reasons,
                "sources": [{"id": i.get("id"), "type": "legacy_invoice" if i.get("legacy_invoice") else "batch_payment",
                             "amount": money(i.get("amount")), "status": i.get("status"),
                             "reference": i.get("invoice_no") or i.get("txn_id") or ""} for i in items],
            })
        totals = {
            "legacy_amount": money(sum(D(r["legacy_amount"]) for r in rows)),
            "received_amount": money(sum(D(r["received_amount"]) for r in rows)),
            "ready": sum(1 for r in rows if r["status"] == OK),
            "verification_required": sum(1 for r in rows if r["status"] == VERIFY),
            "blocked": sum(1 for r in rows if r["status"] == BLOCKED),
            "migrated": sum(1 for r in rows if r["status"] == DONE),
        }
        return {"rows": rows, "total": len(rows), "totals": totals}

    async def _expected(self, batch_id: str, milestone: str, user: dict, cache: dict) -> float:
        """What the configured policy says this milestone is worth today."""
        if batch_id not in cache:
            try:
                cache[batch_id] = await self.ledger.refresh_batch(batch_id, user)
            except HTTPException:
                cache[batch_id] = None
        snap = cache[batch_id]
        if not snap:
            return 0.0
        key = MKEY[milestone]
        value = sum(D(r.get(f"{key}_eligible") or 0) for r in snap["rows"])
        if not value:
            pct = milestone_pct(snap["policy"], milestone)
            value = sum(D(r.get("per_candidate_training_value") or 0) * D(pct) / D(100)
                        for r in snap["rows"])
        return money(value)

    async def run(self, user: dict, keys: List[str], reason: str = "") -> dict:
        """Lock the selected batch+milestone combinations so they are never
        re-billed. Nothing historical is edited or deleted."""
        if not keys:
            raise HTTPException(400, "Select at least one batch milestone to migrate")
        if not (reason or "").strip():
            raise HTTPException(400, "A migration remark is mandatory for the audit trail")
        index: dict = {}
        for bid in {str(k).split(":")[0] for k in keys}:
            pv = await self.preview(user, batch_id=bid)
            index.update({r["key"]: r for r in pv["rows"]})
        out = {"migrated": [], "skipped": []}
        for key in keys:
            row = index.get(key)
            if not row:
                out["skipped"].append({"key": key, "reason": "Not available in this scope"})
                continue
            if row["status"] == DONE:
                out["skipped"].append({"key": key, "reason": "Already migrated"})
                continue
            if row["status"] == BLOCKED:
                out["skipped"].append({"key": key, "reason": row["reasons"][0] if row["reasons"] else "Blocked"})
                continue
            res = await self._lock(row, user, reason)
            out["migrated"].append(res)
        out["totals"] = {"migrated": len(out["migrated"]), "skipped": len(out["skipped"])}
        return out

    async def _lock(self, row: dict, user: dict, reason: str) -> dict:
        bid, ms = row["batch_id"], row["milestone"]
        key = MKEY[ms]
        now = now_iso()
        ledger_ok = True
        try:
            snap = await self.ledger.refresh_batch(bid, user)
            cand_ids = [c["candidate_id"] for c in snap["rows"]]
        except HTTPException:
            ledger_ok = False
            cand_ids = [c["id"] for c in await self.db.candidates.find(
                {"batch_id": bid, "is_deleted": {"$ne": True}}, {"_id": 0, "id": 1}).to_list(5000)]
        share = money(D(row["legacy_amount"]) / D(len(cand_ids))) if cand_ids else 0.0
        claim_docs = [{
            "id": str(uuid.uuid4()), "candidate_id": cid, "claim_key": key,
            "work_order_id": row["work_order_id"], "batch_id": bid,
            "draft_id": None, "amount": share, "at": now,
            "migrated": True, "legacy_sources": [s["id"] for s in row["sources"]],
        } for cid in cand_ids]
        inserted = 0
        if claim_docs:
            try:
                res = await self.db.candidate_billing_claims.insert_many(claim_docs, ordered=False)
                inserted = len(res.inserted_ids)
            except (BulkWriteError, DuplicateKeyError) as exc:
                details = getattr(exc, "details", {}) or {}
                inserted = int(details.get("nInserted") or 0)
        if inserted and ledger_ok:
            await self.db.candidate_billing_ledger.bulk_write([
                UpdateOne({"candidate_id": cid, "work_order_id": row["work_order_id"]},
                          {"$inc": {f"{key}_billed": share,
                                    **({"m1_training_billed": share} if key == "m1" else {})},
                           "$set": {f"{key}_migrated": True, "updated_at": now}})
                for cid in cand_ids], ordered=False)
        doc = {
            "id": str(uuid.uuid4()), "batch_id": bid, "batch_name": row["batch_name"],
            "milestone": ms, "work_order_id": row["work_order_id"], "center_id": row["center_id"],
            "fy": row["fy"], "legacy_amount": row["legacy_amount"],
            "received_amount": row["received_amount"], "expected_amount": row["expected_amount"],
            "variance": row["variance"], "candidates": len(cand_ids), "per_candidate": share,
            "claims_locked": inserted, "ledger_updated": bool(inserted and ledger_ok),
            "status": VERIFY if row["status"] == VERIFY else DONE,
            "reasons": row["reasons"], "sources": row["sources"],
            "reason": reason, "at": now, "by": user["id"],
            "by_name": user.get("name") or user.get("email"),
        }
        try:
            await self.db.income_migration.insert_one(doc)
        except DuplicateKeyError:
            await self.db.income_migration.update_one(
                {"batch_id": bid, "milestone": ms}, {"$set": {k: v for k, v in doc.items() if k != "id"}})
        await self.core.audit(user, "migrate", "migration", f"{bid}:{ms}", after=doc, reason=reason)
        doc.pop("_id", None)
        return doc

    async def exceptions(self, user: dict, fy=None, center_id=None) -> dict:
        pv = await self.preview(user, fy=fy, center_id=center_id)
        rows = [r for r in pv["rows"] if r["status"] in (VERIFY, BLOCKED) or r["reasons"]]
        for r in rows:
            r["reason_text"] = "; ".join(r["reasons"])
        return {"rows": rows, "total": len(rows)}


async def ensure_migration_indexes(db) -> None:
    try:
        await db.income_migration.create_index([("batch_id", 1), ("milestone", 1)], unique=True)
    except Exception:  # noqa: BLE001
        pass
