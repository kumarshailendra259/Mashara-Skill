"""Billing engine: milestone / uniform / assessment drafts, failed-candidate
recovery, approval and invoice finalization.

Draft  → Submitted → (configured approval chain) → Approved → Invoice Finalized.
An invoice is only written at finalization, and candidate claims are inserted in
the same step through a unique index, so a candidate can never be billed twice
for the same component — not even by two people clicking at the same moment."""
import uuid
from typing import List, Optional

from fastapi import HTTPException
from pymongo.errors import BulkWriteError, DuplicateKeyError

from .core import D, milestone_pct, money, now_iso, pct_of, today_ist
from .ledger import FAIL_STATES, ABSENT_STATES, eligibility

MILESTONE_KEY = {"1st": "m1", "2nd": "m2", "3rd": "m3"}
DRAFT_OPEN_STATES = ("draft", "submitted", "approved")


def _component_tds(policy: dict, component: str) -> float:
    return float(policy.get(f"tds_{component}", policy.get("tds_other") or 0) or 0)


class BillingService:
    def __init__(self, core, ledger):
        self.core = core
        self.ledger = ledger
        self.db = core.db

    # ------------------------------------------------------------- claims
    async def claimed_keys(self, candidate_ids: List[str]) -> dict:
        """{candidate_id: set(claim_key)} already locked by a finalized invoice."""
        out: dict = {}
        if not candidate_ids:
            return out
        async for r in self.db.candidate_billing_claims.find(
                {"candidate_id": {"$in": candidate_ids}}, {"_id": 0, "candidate_id": 1, "claim_key": 1}):
            out.setdefault(r["candidate_id"], set()).add(r["claim_key"])
        return out

    async def reserved_keys(self, batch_id: str, exclude_draft: Optional[str] = None) -> dict:
        """{candidate_id: set(claim_key)} sitting inside an open (not yet
        finalized, not rejected) draft — so two drafts can't claim one candidate."""
        q = {"batch_id": batch_id, "status": {"$in": list(DRAFT_OPEN_STATES)}}
        if exclude_draft:
            q["id"] = {"$ne": exclude_draft}
        out: dict = {}
        async for d in self.db.billing_drafts.find(q, {"_id": 0, "candidate_lines": 1}):
            for ln in d.get("candidate_lines") or []:
                for key in ln.get("claim_keys") or []:
                    out.setdefault(ln["candidate_id"], set()).add(key)
        return out

    # ------------------------------------------------------------- compute
    async def compute(self, batch_id: str, milestone: str, user: dict,
                      candidate_ids: Optional[List[str]] = None,
                      include_uniform: Optional[bool] = None,
                      include_assessment: Optional[bool] = None,
                      exclude_draft: Optional[str] = None,
                      supplementary: bool = False) -> dict:
        if milestone not in ("1st", "2nd", "3rd"):
            raise HTTPException(400, "milestone must be 1st, 2nd or 3rd")
        snap = await self.ledger.refresh_batch(batch_id, user)
        batch, wo, policy, rows = snap["batch"], snap["wo"], snap["policy"], snap["rows"]
        if supplementary and not policy.get("supplementary_allowed"):
            raise HTTPException(400, "Supplementary billing is not allowed on this Work Order")
        key = MILESTONE_KEY[milestone]
        claims = await self.claimed_keys([r["candidate_id"] for r in rows])
        reserved = await self.reserved_keys(batch_id, exclude_draft)
        want = set(candidate_ids) if candidate_ids else None

        use_uniform = policy.get("uniform_enabled") and (policy.get("uniform_milestone") or "1st") == milestone
        if include_uniform is not None:
            use_uniform = bool(include_uniform) and bool(policy.get("uniform_enabled"))
        use_assessment = policy.get("assessment_enabled") and (policy.get("assessment_milestone") or "2nd") == milestone
        if include_assessment is not None:
            use_assessment = bool(include_assessment) and bool(policy.get("assessment_enabled"))

        lines, skipped = [], []
        for r in rows:
            cid = r["candidate_id"]
            locked = (claims.get(cid) or set()) | (reserved.get(cid) or set())
            claim_keys, parts, amount = [], [], D(0)
            train_ok = bool(r.get(f"{key}_eligible_flag"))
            if train_ok and key not in locked:
                amt = D(r[f"{key}_eligible"])
                parts.append({"component": "training", "label": f"{milestone} Milestone Training",
                              "amount": money(amt)})
                claim_keys.append(key)
                amount += amt
            if use_uniform and r.get("uniform_eligible_flag") and "uniform" not in locked:
                amt = D(r["uniform_eligible"])
                parts.append({"component": "uniform", "label": "Uniform", "amount": money(amt)})
                claim_keys.append("uniform")
                amount += amt
            if use_assessment and r.get("assessment_eligible_flag") and "assessment" not in locked:
                amt = D(r["assessment_eligible"])
                parts.append({"component": "assessment", "label": "Assessment Fee", "amount": money(amt)})
                claim_keys.append("assessment")
                amount += amt
            base = {
                "candidate_id": cid, "candidate_code": r.get("candidate_code"),
                "candidate_name": r.get("candidate_name"), "job_role": r.get("job_role"),
                "stage": r.get("stage"), "attendance_pct": r.get("attendance_pct"),
                "assessment_result": r.get("assessment_result"),
                "placement_status": r.get("placement_status"),
                "per_candidate_training_value": r.get("per_candidate_training_value"),
            }
            if not claim_keys:
                reason = r.get(f"{key}_reason") or ""
                if key in locked:
                    reason = f"{milestone} milestone already billed or reserved in another bill"
                skipped.append({**base, "reason": reason or "Not eligible for this bill"})
                continue
            if want is not None and cid not in want:
                skipped.append({**base, "reason": "Not selected"})
                continue
            lines.append({**base, "parts": parts, "claim_keys": claim_keys, "amount": money(amount),
                          "selected": True})

        comp_totals = {"training": D(0), "uniform": D(0), "assessment": D(0)}
        for ln in lines:
            for p in ln["parts"]:
                comp_totals[p["component"]] += D(p["amount"])

        recovery = await self._recovery_for(batch_id, policy, rows, milestone, claims)
        applied = min(D(recovery["total"]), comp_totals["training"])
        carry = money(D(recovery["total"]) - applied)
        adjusted_training = money(comp_totals["training"] - applied)

        gross_before_recovery = money(sum(comp_totals.values()))
        gross = money(D(gross_before_recovery) - applied)
        gst_rate = float(policy.get("gst_rate") or 0) if policy.get("gst_applicable") else 0.0
        gst_amount = pct_of(gross, gst_rate) if gst_rate else 0.0

        tds_rows, expected_tds = [], D(0)
        tds_bases = {
            "training": adjusted_training if policy.get("tds_base_after_recovery") else money(comp_totals["training"]),
            "uniform": money(comp_totals["uniform"]),
            "assessment": money(comp_totals["assessment"]),
        }
        for comp, base_amt in tds_bases.items():
            rate = _component_tds(policy, comp)
            if not base_amt:
                continue
            base_for_tds = base_amt
            if policy.get("tds_base_includes_gst") and gst_rate:
                base_for_tds = money(D(base_amt) + D(pct_of(base_amt, gst_rate)))
            amt = pct_of(base_for_tds, rate) if rate else 0.0
            tds_rows.append({"component": comp, "base": base_amt, "rate": rate, "amount": amt})
            expected_tds += D(amt)
        expected_tds = money(expected_tds)
        gst_tds = pct_of(gst_amount, policy.get("gst_tds_rate")) if gst_amount and float(policy.get("gst_tds_rate") or 0) else 0.0
        net = money(D(gross) + D(gst_amount) - D(expected_tds) - D(gst_tds))

        wo_guard = await self._work_order_guard(wo, gross_before_recovery)
        return {
            "batch": {"id": batch["id"], "name": batch.get("name"), "center_id": batch.get("center_id"),
                      "project_id": batch.get("project_id"), "company_id": batch.get("company_id") or wo.get("company_id"),
                      "fy": batch.get("fy_year") or wo.get("fy"), "job_role": batch.get("job_role")},
            "work_order": {"id": wo["id"], "wo_number": wo.get("wo_number"), "fy": wo.get("fy"),
                           "value": wo.get("work_order_value"), "scheme": wo.get("scheme")},
            "policy_version": int(policy.get("version") or 1),
            "policy": policy, "milestone": milestone, "supplementary": supplementary,
            "per_candidate_training_value": snap["training_value"],
            "milestone_percent": milestone_pct(policy, milestone),
            "candidate_lines": lines, "skipped": skipped,
            "eligible_count": len(lines), "skipped_count": len(skipped),
            "training_count": sum(1 for l in lines for p in l["parts"] if p["component"] == "training"),
            "uniform_count": sum(1 for l in lines for p in l["parts"] if p["component"] == "uniform"),
            "assessment_count": sum(1 for l in lines for p in l["parts"] if p["component"] == "assessment"),
            "components": {k: money(v) for k, v in comp_totals.items()},
            "include_uniform": bool(use_uniform), "include_assessment": bool(use_assessment),
            "recovery": {**recovery, "applied": money(applied), "carry_forward": carry},
            "adjusted_training_amount": adjusted_training,
            "gross_before_recovery": gross_before_recovery,
            "gross_amount": gross, "gst_rate": gst_rate, "gst_amount": gst_amount,
            "tds_rows": tds_rows, "expected_tds": expected_tds, "gst_tds": gst_tds,
            "net_receivable": net, "work_order_guard": wo_guard,
        }

    async def _work_order_guard(self, wo: dict, new_amount: float) -> dict:
        """Approved Work Order value vs everything billed so far."""
        agg = await self.db.invoices.aggregate([
            {"$match": {"work_order_id": wo["id"], "billing_source": "income_billing",
                        "status": {"$ne": "cancelled"}}},
            {"$group": {"_id": None, "v": {"$sum": "$gross_payment"}}}]).to_list(1)
        billed = money((agg[0]["v"] if agg else 0) or 0)
        approved = money(wo.get("work_order_value"))
        return {"approved_value": approved, "already_billed": billed,
                "this_bill": money(new_amount),
                "remaining": money(D(approved) - D(billed)),
                "exceeds": bool(approved and money(D(billed) + D(new_amount)) > approved)}

    async def _recovery_for(self, batch_id: str, policy: dict, rows: List[dict],
                            milestone: str, claims: dict) -> dict:
        """Failed / absent / dropout candidate recovery of the already-billed 1st
        milestone training amount. Never recovers what was never billed, and
        never recovers twice."""
        if not policy.get("recovery_applicable") or (policy.get("recovery_stage") or "2nd") != milestone:
            return {"total": 0.0, "lines": [], "pending_credit_notes": []}
        statuses = {s.lower() for s in (policy.get("recovery_statuses") or ["failed"])}
        done = set()
        async for r in self.db.recovery_ledger.find(
                {"batch_id": batch_id, "status": {"$in": ["recovered", "carried_forward", "credit_note"]}},
                {"_id": 0, "candidate_id": 1}):
            done.add(r["candidate_id"])
        percent = float(policy.get("recovery_percent") or 100)
        paid_only = (policy.get("recovery_mode") or "billed") == "paid_only"
        lines, pending, total = [], [], D(0)
        for r in rows:
            res = (r.get("assessment_result") or "").lower()
            enrol = (r.get("enrollment_status") or "").lower()
            hit = res in statuses or (enrol in statuses)
            if not hit or r["candidate_id"] in done:
                continue
            billed = D(r.get("m1_training_billed") or 0)
            if billed <= 0:
                continue
            amt = money(billed * D(percent) / D(100))
            unpaid = money(D(r.get("m1_paid_alloc") or 0)) <= 0
            line = {"candidate_id": r["candidate_id"], "candidate_code": r.get("candidate_code"),
                    "candidate_name": r.get("candidate_name"), "result": res or enrol,
                    "m1_billed": money(billed), "recovery_percent": percent, "amount": amt,
                    "first_milestone_paid": not unpaid}
            if unpaid and paid_only:
                pending.append({**line, "reason": "1st milestone billed but not yet received — "
                                                  "raise a credit note instead of a cash recovery"})
                continue
            line["mode"] = "cash_recovery" if not unpaid else "invoice_adjustment"
            lines.append(line)
            total += D(amt)
        return {"total": money(total), "lines": lines, "pending_credit_notes": pending}

    # -------------------------------------------------------------- drafts
    async def create_draft(self, body: dict, user: dict) -> dict:
        if not (body.get("remarks") or "").strip():
            raise HTTPException(400, "Remarks are mandatory on every bill")
        calc = await self.compute(
            body["batch_id"], body["milestone"], user,
            candidate_ids=body.get("candidate_ids") or None,
            include_uniform=body.get("include_uniform"),
            include_assessment=body.get("include_assessment"),
            supplementary=bool(body.get("supplementary")))
        if not calc["candidate_lines"]:
            raise HTTPException(400, "No eligible candidate is available for this bill")
        if calc["gross_amount"] <= 0:
            raise HTTPException(400, "The computed bill amount is zero — nothing to bill")
        if calc["work_order_guard"]["exceeds"]:
            raise HTTPException(400, "This bill exceeds the approved Work Order value "
                                     f"(remaining ₹{calc['work_order_guard']['remaining']:,.2f}). "
                                     "Get a revised Work Order approved first.")
        now = now_iso()
        b, wo = calc["batch"], calc["work_order"]
        doc = {
            "id": str(uuid.uuid4()),
            "billing_type": "supplementary" if calc["supplementary"] else "training_milestone",
            "milestone_type": calc["milestone"],
            "batch_id": b["id"], "batch_name": b["name"], "center_id": b["center_id"],
            "project_id": b["project_id"], "company_id": b["company_id"], "fy": b["fy"],
            "work_order_id": wo["id"], "work_order_no": wo["wo_number"],
            "department_name": calc["policy"].get("department_name") or wo.get("scheme") or "",
            "policy_version": calc["policy_version"],
            "policy_snapshot": self.core.d["json_safe"]({k: v for k, v in calc["policy"].items() if k != "_id"}),
            "candidate_lines": calc["candidate_lines"], "skipped": calc["skipped"],
            "components": calc["components"], "include_uniform": calc["include_uniform"],
            "include_assessment": calc["include_assessment"],
            "recovery": calc["recovery"], "adjusted_training_amount": calc["adjusted_training_amount"],
            "gross_before_recovery": calc["gross_before_recovery"], "gross_amount": calc["gross_amount"],
            "gst_rate": calc["gst_rate"], "gst_amount": calc["gst_amount"],
            "tds_rows": calc["tds_rows"], "expected_tds": calc["expected_tds"], "gst_tds": calc["gst_tds"],
            "net_receivable": calc["net_receivable"],
            "total_candidates": len(calc["candidate_lines"]),
            "per_candidate_training_value": calc["per_candidate_training_value"]["value"],
            "attachments": body.get("attachments") or [],
            "remarks": (body.get("remarks") or "").strip(),
            "status": "draft", "current_level": None,
            "created_at": now, "created_by": user["id"],
            "created_by_name": user.get("name") or user.get("email"),
        }
        await self.db.billing_drafts.insert_one(doc)
        await self.core.audit(user, "create", "billing_draft", doc["id"], after=doc,
                              reason=doc["remarks"])
        doc.pop("_id", None)
        return doc

    async def get_draft(self, did: str, user: dict) -> dict:
        d = await self.db.billing_drafts.find_one({"id": did}, {"_id": 0})
        if not d:
            raise HTTPException(404, "Billing draft not found")
        await self.core.assert_center(user, d.get("center_id"))
        return d

    async def submit(self, did: str, user: dict, remarks: str = "") -> dict:
        d = await self.get_draft(did, user)
        if d["status"] not in ("draft", "sent_back"):
            raise HTTPException(400, f"Draft is already {d['status']}")
        if not (d.get("attachments") or []):
            raise HTTPException(400, "At least one supporting document is required before submitting")
        doc = dict(d)
        await self.core.d["attach_chain"]("income_invoice", doc)
        upd = {"status": "submitted", "submitted_at": now_iso(), "submitted_by": user["id"],
               "submit_remarks": remarks or d.get("remarks"),
               "chain_id": doc.get("chain_id"), "current_level": doc.get("current_level"),
               "chain_snapshot": doc.get("chain_snapshot"), "chain_history": doc.get("chain_history") or []}
        if not doc.get("chain_id"):
            raise HTTPException(400, "No approval workflow is configured for income invoices. "
                                     "Ask an administrator to add one under Approval Workflow.")
        await self.db.billing_drafts.update_one({"id": did}, {"$set": upd})
        await self.core.audit(user, "submit", "billing_draft", did, before=d, after=upd, reason=remarks)
        return {**d, **upd}

    async def resubmit(self, did: str, user: dict, remarks: str = "") -> dict:
        d = await self.get_draft(did, user)
        if d["status"] not in ("sent_back", "rejected"):
            raise HTTPException(400, "Only a sent-back or rejected bill can be resubmitted")
        await self.db.billing_drafts.update_one({"id": did}, {"$set": {"status": "draft"}})
        return await self.submit(did, user, remarks)

    async def delete_draft(self, did: str, user: dict) -> None:
        d = await self.get_draft(did, user)
        if d["status"] not in ("draft", "sent_back", "rejected"):
            raise HTTPException(400, "Only a draft can be deleted — approved bills must be cancelled")
        await self.db.billing_drafts.delete_one({"id": did})
        await self.core.audit(user, "delete", "billing_draft", did, before=d)

    # ----------------------------------------------------------- finalize
    async def finalize(self, draft: dict, user: dict) -> dict:
        """Called on final approval. Writes the invoice of record, locks the
        candidate claims and updates the ledger + recovery register."""
        if draft.get("invoice_id"):
            return await self.db.invoices.find_one({"id": draft["invoice_id"]}, {"_id": 0})
        now = now_iso()
        is_manday = draft.get("billing_type") in ("fooding", "residential")
        claim_docs = [] if is_manday else [{
            "id": str(uuid.uuid4()), "candidate_id": ln["candidate_id"], "claim_key": k,
            "work_order_id": draft["work_order_id"], "batch_id": draft["batch_id"],
            "draft_id": draft["id"], "amount": next((p["amount"] for p in ln["parts"]
                                                     if p["component"] == ("training" if k.startswith("m") else k)), 0),
            "at": now,
        } for ln in draft["candidate_lines"] for k in (ln.get("claim_keys") or [])]
        try:
            if claim_docs:
                await self.db.candidate_billing_claims.insert_many(claim_docs, ordered=False)
        except (BulkWriteError, DuplicateKeyError) as exc:
            dupes = []
            if isinstance(exc, BulkWriteError):
                dupes = [e for e in exc.details.get("writeErrors", []) if e.get("code") == 11000]
                inserted = len(claim_docs) - len(dupes)
                if inserted and dupes:
                    # Partial write: roll the fresh claims back so the bill can be recomputed.
                    await self.db.candidate_billing_claims.delete_many(
                        {"draft_id": draft["id"]})
            raise HTTPException(409, "Some candidates in this bill have already been billed for this "
                                     "component. Recompute the bill and submit again.") from exc

        invoice_no = await self.core.next_invoice_no(draft.get("company_id"), draft.get("fy"))
        center = await self.db.centers.find_one({"id": draft.get("center_id")},
                                               {"_id": 0, "name": 1, "district": 1}) or {}
        company = await self.db.companies.find_one({"id": draft.get("company_id")},
                                                   {"_id": 0, "name": 1}) or {}
        gross_components = draft["gross_before_recovery"]
        recovery_applied = money((draft.get("recovery") or {}).get("applied"))
        line_items = []
        for comp, amt in (draft.get("components") or {}).items():
            if not amt:
                continue
            rate_row = next((t for t in draft.get("tds_rows") or [] if t["component"] == comp), {})
            line_items.append({
                "component": comp,
                "description": {"training": f"{draft.get('milestone_type')} Milestone Training Fee",
                                "uniform": "Uniform Charges",
                                "assessment": "Assessment Fee"}.get(comp, comp.title()),
                "candidates": (len(draft["candidate_lines"]) if is_manday else
                               sum(1 for ln in draft["candidate_lines"]
                                   for p in ln.get("parts") or [] if p["component"] == comp)),
                "amount": money(amt), "tds_rate": rate_row.get("rate") or 0,
                "tds_amount": rate_row.get("amount") or 0,
            })
        if recovery_applied:
            line_items.append({"component": "recovery", "description": "Less: Failed candidate recovery",
                               "candidates": len((draft.get("recovery") or {}).get("lines") or []),
                               "amount": money(-recovery_applied), "tds_rate": 0, "tds_amount": 0})
        inv = {
            "id": str(uuid.uuid4()), "invoice_no": invoice_no,
            "invoice_type": draft["billing_type"], "milestone_type": draft.get("milestone_type"),
            "billing_source": "income_billing", "billing_draft_id": draft["id"],
            "status": "finalized",
            "tsp_company_id": draft.get("company_id"), "tsp_company_name": company.get("name"),
            "district": center.get("district"), "center_id": draft.get("center_id"),
            "center_name": center.get("name"), "project_id": draft.get("project_id"),
            "batch_id": draft.get("batch_id"), "batch_no": draft.get("batch_name"),
            "work_order_id": draft.get("work_order_id"), "work_order_no": draft.get("work_order_no"),
            "financial_year": draft.get("fy"), "department_name": draft.get("department_name"),
            "total_candidates": int(draft.get("total_candidates") or 0),
            "amount_payable": money(gross_components), "adjustment": money(-recovery_applied),
            "gross_payment": money(D(draft["gross_amount"]) + D(draft["gst_amount"])),
            "deduction": money(D(draft["expected_tds"]) + D(draft.get("gst_tds") or 0)),
            "net_payable": money(draft["net_receivable"]), "disbursed_amount": 0.0,
            "gross_amount": money(draft["gross_amount"]),
            "gst_rate": draft.get("gst_rate") or 0, "gst_amount": money(draft.get("gst_amount")),
            "expected_tds": money(draft.get("expected_tds")), "gst_tds": money(draft.get("gst_tds")),
            "actual_tds": 0.0, "recovery_amount": recovery_applied,
            "line_items": line_items, "tds_rows": draft.get("tds_rows") or [],
            "candidate_allocations": draft.get("candidate_lines") or [],
            "recovery_lines": (draft.get("recovery") or {}).get("lines") or [],
            "policy_version": draft.get("policy_version"),
            "policy_snapshot": draft.get("policy_snapshot"),
            "attachments": draft.get("attachments") or [],
            "remarks": draft.get("remarks"),
            "payment_due_days": int((draft.get("policy_snapshot") or {}).get("payment_due_days") or 30),
            "stages": {s: {"timestamp": None, "remarks": None, "completed_by_id": None,
                           "completed_by_name": None, "completed": False}
                       for s in ("generated", "submitted", "approved", "processing", "disbursed")},
            "created_at": now, "created_by": draft.get("created_by"),
            "created_by_name": draft.get("created_by_name"),
            "approved_by": user.get("id"), "approved_by_name": user.get("name") or user.get("email"),
            "approved_at": now,
        }
        inv["stages"]["generated"] = {"timestamp": now, "remarks": draft.get("remarks"),
                                      "completed_by_id": user.get("id"),
                                      "completed_by_name": user.get("name") or user.get("email"),
                                      "completed": True}
        if is_manday:
            inv["billing_period"] = draft.get("billing_period")
            inv["total_mandays"] = int(draft.get("total_mandays") or 0)
            inv["rate"] = draft.get("rate")
            inv["max_possible_mandays"] = draft.get("max_possible_mandays")
            inv["absent_mandays"] = draft.get("absent_mandays")
            inv["attendance_pct"] = draft.get("attendance_pct")
            inv["shortfall_amount"] = draft.get("shortfall_amount")
            inv["mandays_snapshot"] = draft.get("daily_snapshot") or []
        await self.db.invoices.insert_one(inv)
        if not is_manday:
            await self.db.candidate_billing_claims.update_many(
                {"draft_id": draft["id"]}, {"$set": {"invoice_id": inv["id"], "invoice_no": invoice_no}})
            await self._apply_ledger(draft, inv)
            await self._apply_recovery(draft, inv, user)
        else:
            await self.db.manday_claims.update_many(
                {"bill_id": draft["id"]}, {"$set": {"invoice_id": inv["id"], "invoice_no": invoice_no}})
        await self.db.billing_drafts.update_one({"id": draft["id"]}, {"$set": {
            "status": "finalized", "invoice_id": inv["id"], "invoice_no": invoice_no,
            "finalized_at": now, "current_level": 0}})
        await self.core.audit(user, "finalize", "invoice", inv["id"], after=inv,
                              reason=draft.get("remarks") or "", approval_ref=draft["id"])
        inv.pop("_id", None)
        return inv

    async def _apply_ledger(self, draft: dict, inv: dict) -> None:
        from pymongo import UpdateOne
        ops = []
        for ln in draft["candidate_lines"]:
            inc, push = {}, {}
            for p in ln["parts"]:
                if p["component"] == "training":
                    mkey = MILESTONE_KEY.get(draft.get("milestone_type") or "1st", "m1")
                    inc[f"{mkey}_billed"] = money(p["amount"])
                    push[f"{mkey}_invoice_ids"] = inv["id"]
                    if mkey == "m1":
                        inc["m1_training_billed"] = money(p["amount"])
                else:
                    inc[f"{p['component']}_billed"] = money(p["amount"])
                    push[f"{p['component']}_invoice_ids"] = inv["id"]
            update: dict = {"$inc": inc, "$set": {"updated_at": now_iso()}}
            if push:
                update["$addToSet"] = {k: v for k, v in push.items()}
            ops.append(UpdateOne({"candidate_id": ln["candidate_id"],
                                  "work_order_id": draft["work_order_id"]}, update))
        if ops:
            await self.db.candidate_billing_ledger.bulk_write(ops, ordered=False)

    async def _apply_recovery(self, draft: dict, inv: dict, user: dict) -> None:
        rec = draft.get("recovery") or {}
        lines = rec.get("lines") or []
        if not lines:
            return
        remaining = D(rec.get("applied") or 0)
        now = now_iso()
        docs = []
        for ln in lines:
            take = min(D(ln["amount"]), remaining) if remaining > 0 else D(0)
            remaining -= take
            carried = money(D(ln["amount"]) - take)
            docs.append({
                "id": str(uuid.uuid4()), "candidate_id": ln["candidate_id"],
                "candidate_code": ln.get("candidate_code"), "candidate_name": ln.get("candidate_name"),
                "batch_id": draft["batch_id"], "work_order_id": draft["work_order_id"],
                "center_id": draft.get("center_id"), "fy": draft.get("fy"),
                "milestone": draft.get("milestone_type"), "result": ln.get("result"),
                "m1_billed": ln.get("m1_billed"), "recovery_percent": ln.get("recovery_percent"),
                "amount": money(ln["amount"]), "recovered_amount": money(take),
                "carry_forward": carried, "mode": ln.get("mode") or "cash_recovery",
                "status": "recovered" if carried <= 0 else "carried_forward",
                "invoice_id": inv["id"], "invoice_no": inv["invoice_no"],
                "created_at": now, "created_by": user.get("id"),
            })
        try:
            await self.db.recovery_ledger.insert_many(docs, ordered=False)
        except (BulkWriteError, DuplicateKeyError):
            pass
        from pymongo import UpdateOne
        await self.db.candidate_billing_ledger.bulk_write([
            UpdateOne({"candidate_id": d["candidate_id"], "work_order_id": d["work_order_id"]},
                      {"$set": {"recovery_amount": d["amount"], "recovery_status": d["status"],
                                "updated_at": now}}) for d in docs], ordered=False)

    # ------------------------------------------------------------- cancel
    async def cancel_invoice(self, iid: str, user: dict, reason: str) -> dict:
        inv = await self.db.invoices.find_one({"id": iid}, {"_id": 0})
        if not inv:
            raise HTTPException(404, "Invoice not found")
        await self.core.assert_center(user, inv.get("center_id"))
        if inv.get("billing_source") != "income_billing":
            raise HTTPException(400, "Only income billing invoices can be cancelled here")
        if inv.get("status") == "cancelled":
            raise HTTPException(400, "Invoice is already cancelled")
        if money(inv.get("disbursed_amount")) > 0:
            raise HTTPException(400, "This invoice has receipts against it — raise a credit note instead")
        if not (reason or "").strip():
            raise HTTPException(400, "A cancellation reason is mandatory")
        now = now_iso()
        await self.db.invoices.update_one({"id": iid}, {"$set": {
            "status": "cancelled", "cancelled_at": now, "cancelled_by": user["id"],
            "cancelled_by_name": user.get("name") or user.get("email"), "cancel_reason": reason,
            "net_payable": 0.0, "gross_payment": 0.0, "deduction": 0.0}})
        await self.db.candidate_billing_claims.delete_many({"invoice_id": iid})
        await self.db.recovery_ledger.delete_many({"invoice_id": iid})
        from pymongo import UpdateOne
        ops = []
        for ln in inv.get("candidate_allocations") or []:
            inc = {}
            for p in ln.get("parts") or []:
                if p["component"] == "training":
                    mkey = MILESTONE_KEY.get(inv.get("milestone_type") or "1st", "m1")
                    inc[f"{mkey}_billed"] = -money(p["amount"])
                    if mkey == "m1":
                        inc["m1_training_billed"] = -money(p["amount"])
                else:
                    inc[f"{p['component']}_billed"] = -money(p["amount"])
            if inc:
                ops.append(UpdateOne({"candidate_id": ln["candidate_id"],
                                      "work_order_id": inv.get("work_order_id")},
                                     {"$inc": inc, "$set": {"updated_at": now}}))
        if ops:
            await self.db.candidate_billing_ledger.bulk_write(ops, ordered=False)
        if inv.get("billing_draft_id"):
            await self.db.billing_drafts.update_one({"id": inv["billing_draft_id"]},
                                                    {"$set": {"status": "cancelled"}})
        await self.core.audit(user, "cancel", "invoice", iid, before=inv, reason=reason)
        return await self.db.invoices.find_one({"id": iid}, {"_id": 0})

    async def credit_note(self, iid: str, body: dict, user: dict) -> dict:
        """Credit / debit note against a finalized invoice (the only way to
        correct one — invoices themselves are immutable)."""
        inv = await self.db.invoices.find_one({"id": iid}, {"_id": 0})
        if not inv:
            raise HTTPException(404, "Invoice not found")
        await self.core.assert_center(user, inv.get("center_id"))
        amount = money(body.get("amount"))
        kind = body.get("note_type") or "credit_note"
        if kind not in ("credit_note", "debit_note"):
            raise HTTPException(400, "note_type must be credit_note or debit_note")
        if amount <= 0:
            raise HTTPException(400, "Amount must be greater than zero")
        if not (body.get("reason") or "").strip():
            raise HTTPException(400, "A reason is mandatory on a credit or debit note")
        if kind == "credit_note" and amount > money(inv.get("net_payable")):
            raise HTTPException(400, "A credit note cannot exceed the invoice's net receivable")
        now = now_iso()
        no = await self.core.next_invoice_no(inv.get("tsp_company_id"), inv.get("financial_year"))
        sign = -1 if kind == "credit_note" else 1
        doc = {
            "id": str(uuid.uuid4()), "invoice_no": f"{'CN' if sign < 0 else 'DN'}-{no}",
            "invoice_type": kind, "milestone_type": inv.get("milestone_type"),
            "billing_source": "income_billing", "status": "finalized",
            "against_invoice_id": iid, "against_invoice_no": inv.get("invoice_no"),
            "tsp_company_id": inv.get("tsp_company_id"), "tsp_company_name": inv.get("tsp_company_name"),
            "district": inv.get("district"), "center_id": inv.get("center_id"),
            "center_name": inv.get("center_name"), "project_id": inv.get("project_id"),
            "batch_id": inv.get("batch_id"), "batch_no": inv.get("batch_no"),
            "work_order_id": inv.get("work_order_id"), "work_order_no": inv.get("work_order_no"),
            "financial_year": inv.get("financial_year"),
            "total_candidates": int(body.get("candidates") or 0),
            "amount_payable": money(sign * amount), "adjustment": 0.0,
            "gross_payment": money(sign * amount), "deduction": 0.0,
            "net_payable": money(sign * amount), "disbursed_amount": 0.0,
            "gross_amount": money(sign * amount), "expected_tds": 0.0, "actual_tds": 0.0,
            "line_items": [{"component": "adjustment", "description": body["reason"],
                            "candidates": int(body.get("candidates") or 0),
                            "amount": money(sign * amount), "tds_rate": 0, "tds_amount": 0}],
            "candidate_allocations": [], "recovery_lines": [],
            "attachments": body.get("attachments") or [], "remarks": body["reason"],
            "stages": {s: {"timestamp": None, "remarks": None, "completed_by_id": None,
                           "completed_by_name": None, "completed": False}
                       for s in ("generated", "submitted", "approved", "processing", "disbursed")},
            "created_at": now, "created_by": user["id"],
            "created_by_name": user.get("name") or user.get("email"),
        }
        doc["stages"]["generated"] = {"timestamp": now, "remarks": body["reason"],
                                      "completed_by_id": user["id"],
                                      "completed_by_name": user.get("name") or user.get("email"),
                                      "completed": True}
        await self.db.invoices.insert_one(doc)
        await self.db.invoices.update_one({"id": iid}, {"$addToSet": {"note_ids": doc["id"]}})
        await self.core.audit(user, kind, "invoice", doc["id"], after=doc, reason=body["reason"],
                              approval_ref=iid)
        doc.pop("_id", None)
        return doc
