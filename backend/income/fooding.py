"""Attendance-based Fooding & Residential billing.

Daily Mandays Register → verification → Monthly bill → approval → invoice.
One candidate can contribute at most ONE manday per date per component; this is
enforced by a unique index on manday_claims, so re-billing a month or marking
attendance twice can never inflate a bill."""
import calendar
import uuid
from datetime import date as _date, timedelta
from typing import List, Optional

from fastapi import HTTPException
from pymongo import UpdateOne
from pymongo.errors import BulkWriteError, DuplicateKeyError

from .core import D, money, now_iso, pct_of

COMPONENTS = ("fooding", "residential")


def month_days(month: str) -> List[str]:
    y, m = int(month[:4]), int(month[5:7])
    n = calendar.monthrange(y, m)[1]
    return [f"{month}-{d:02d}" for d in range(1, n + 1)]


def _clip(days: List[str], start: Optional[str], end: Optional[str]) -> List[str]:
    out = days
    if start:
        out = [d for d in out if d >= start]
    if end:
        out = [d for d in out if d <= end]
    return out


class FoodingService:
    def __init__(self, core, ledger):
        self.core = core
        self.ledger = ledger
        self.db = core.db

    def _rate(self, policy: dict, component: str) -> float:
        return float(policy.get("fooding_rate_per_day" if component == "fooding"
                                else "residential_rate_per_day") or 0)

    def _enabled(self, policy: dict, component: str) -> bool:
        return bool(policy.get("fooding_enabled" if component == "fooding" else "residential_enabled"))

    async def _enrollment_dates(self, batch_id: str, start: str = "", end: str = "") -> dict:
        """{candidate_id: {from, to}} — a candidate is only billable between
        enrolment and withdrawal. A record keyed after the batch ended (back-entry)
        falls back to the batch start; a record created mid-batch is a genuine
        mid-month enrolment and is honoured from that day."""
        out = {}
        async for c in self.db.candidates.find(
                {"batch_id": batch_id, "is_deleted": {"$ne": True}},
                {"_id": 0, "id": 1, "created_at": 1, "enrolled_on": 1, "status": 1,
                 "exit_date": 1, "deleted_at": 1, "name": 1, "candidate_id": 1}):
            frm = (c.get("enrolled_on") or "")[:10]
            if not frm:
                created = (c.get("created_at") or "")[:10]
                inside = bool(created and start and created >= start and (not end or created <= end))
                frm = created if inside else (start or created)
            to = (c.get("exit_date") or c.get("deleted_at") or "")[:10] or (end or None)
            out[c["id"]] = {"from": frm, "to": to, "name": c.get("name"),
                            "code": c.get("candidate_id"),
                            "dropped": (c.get("status") or "").lower() in ("dropout", "withdrawn")}
        return out

    async def _reserved(self, batch_id: str, component: str,
                        exclude_draft: Optional[str] = None) -> dict:
        """{date: set(candidate_id)} sitting inside a fooding/residential bill that
        is raised but not yet finalized — so one month can't be billed twice."""
        q = {"batch_id": batch_id, "billing_type": component,
             "status": {"$in": ["draft", "submitted", "approved"]}}
        if exclude_draft:
            q["id"] = {"$ne": exclude_draft}
        out: dict = {}
        async for d in self.db.billing_drafts.find(q, {"_id": 0, "candidate_lines": 1}):
            for ln in d.get("candidate_lines") or []:
                for dt in ln.get("dates") or []:
                    out.setdefault(dt, set()).add(ln["candidate_id"])
        return out

    async def register(self, batch_id: str, month: str, user: dict, component: str = "fooding") -> dict:
        """Daily Mandays Register for one batch & month."""
        if component not in COMPONENTS:
            raise HTTPException(400, "component must be fooding or residential")
        ctx = await self.ledger.batch_context(batch_id, user)
        batch, wo, policy = ctx["batch"], ctx["wo"], ctx["policy"]
        rate = self._rate(policy, component)
        days = _clip(month_days(month), (batch.get("start_date") or "")[:10] or None,
                     (batch.get("end_date") or "")[:10] or None)
        enrol = await self._enrollment_dates(batch_id, (batch.get("start_date") or "")[:10],
                                             (batch.get("end_date") or "")[:10])
        marks: dict = {}
        if days:
            async for a in self.db.attendance.find(
                    {"batch_id": batch_id, "date": {"$gte": days[0], "$lte": days[-1]},
                     "candidate_id": {"$exists": True}},
                    {"_id": 0, "candidate_id": 1, "date": 1, "status": 1}):
                marks.setdefault(a["date"], {})[a["candidate_id"]] = a.get("status")
        verified = {v["date"] async for v in self.db.manday_verifications.find(
            {"batch_id": batch_id, "component": component,
             "date": {"$gte": month + "-01", "$lte": month + "-31"}}, {"_id": 0, "date": 1})}
        claimed: dict = {}
        async for c in self.db.manday_claims.find(
                {"batch_id": batch_id, "component": component,
                 "date": {"$gte": month + "-01", "$lte": month + "-31"}},
                {"_id": 0, "date": 1, "candidate_id": 1, "bill_id": 1}):
            claimed.setdefault(c["date"], set()).add(c["candidate_id"])
        reserved = await self._reserved(batch_id, component)

        rows, total_present, total_eligible, total_billable = [], 0, 0, 0
        for d in days:
            day_marks = marks.get(d, {})
            eligible = [cid for cid, e in enrol.items()
                        if (not e["from"] or e["from"] <= d) and (not e["to"] or d <= e["to"])]
            present = [cid for cid in eligible if day_marks.get(cid) == "P"]
            holiday = [cid for cid in eligible if day_marks.get(cid) == "H"]
            absent = [cid for cid in eligible if day_marks.get(cid) == "A"]
            billable = list(present)
            if policy.get("bill_holidays"):
                billable += holiday
            already = claimed.get(d) or set()
            pending = reserved.get(d) or set()
            fresh = [cid for cid in billable if cid not in already and cid not in pending]
            rows.append({
                "date": d, "eligible": len(eligible), "present": len(present),
                "absent": len(absent), "holiday": len(holiday),
                "mandays": len(billable), "unbilled_mandays": len(fresh),
                "rate": rate, "amount": money(D(len(fresh)) * D(rate)),
                "verified": d in verified,
                "billing_status": ("Billed" if already and not fresh and not pending else
                                   "In approval" if pending and not fresh else
                                   "Partly billed" if already or pending else "Not billed"),
                "marked": bool(day_marks),
            })
            total_present += len(present)
            total_eligible += len(eligible) if day_marks else 0
            total_billable += len(fresh)
        return {
            "batch": {"id": batch["id"], "name": batch.get("name"), "center_id": batch.get("center_id"),
                      "project_id": batch.get("project_id"), "fy": batch.get("fy_year") or wo.get("fy"),
                      "start_date": batch.get("start_date"), "end_date": batch.get("end_date")},
            "work_order": {"id": wo["id"], "wo_number": wo.get("wo_number")},
            "month": month, "component": component, "rate": rate,
            "enabled": self._enabled(policy, component),
            "rows": rows, "eligible_days": len(days),
            "max_possible_mandays": total_eligible, "actual_mandays": total_present,
            "absent_mandays": max(0, total_eligible - total_present),
            "attendance_pct": round(total_present / total_eligible * 100, 2) if total_eligible else 0.0,
            "unbilled_mandays": total_billable,
            "verified_days": len([r for r in rows if r["verified"]]),
        }

    async def verify(self, batch_id: str, month: str, dates: List[str], user: dict,
                     component: str = "fooding", unverify: bool = False) -> dict:
        ctx = await self.ledger.batch_context(batch_id, user)
        if unverify:
            res = await self.db.manday_verifications.delete_many(
                {"batch_id": batch_id, "component": component, "date": {"$in": dates}})
            await self.core.audit(user, "unverify", "mandays", batch_id,
                                  after={"month": month, "dates": dates, "component": component})
            return {"unverified": res.deleted_count}
        now = now_iso()
        ops = [UpdateOne({"batch_id": batch_id, "component": component, "date": d},
                         {"$set": {"verified_by": user["id"],
                                   "verified_by_name": user.get("name") or user.get("email"),
                                   "verified_at": now, "center_id": ctx["batch"].get("center_id")},
                          "$setOnInsert": {"id": str(uuid.uuid4())}}, upsert=True) for d in dates]
        if ops:
            await self.db.manday_verifications.bulk_write(ops, ordered=False)
        await self.core.audit(user, "verify", "mandays", batch_id,
                              after={"month": month, "dates": dates, "component": component})
        return {"verified": len(dates)}

    # ---------------------------------------------------------------- bill
    async def compute_bill(self, batch_id: str, month: str, user: dict,
                           component: str = "fooding") -> dict:
        reg = await self.register(batch_id, month, user, component)
        ctx = await self.ledger.batch_context(batch_id, user)
        policy = ctx["policy"]
        if not self._enabled(policy, component):
            raise HTTPException(400, f"{component.title()} billing is disabled on this Work Order")
        rate = reg["rate"]
        if not rate:
            raise HTTPException(400, f"No {component} rate is configured on this Work Order")
        unverified = [r["date"] for r in reg["rows"] if r["unbilled_mandays"] and not r["verified"]]
        b = ctx["batch"]
        enrol = await self._enrollment_dates(batch_id, (b.get("start_date") or "")[:10],
                                             (b.get("end_date") or "")[:10])
        claimed: dict = {}
        async for c in self.db.manday_claims.find(
                {"batch_id": batch_id, "component": component,
                 "date": {"$gte": month + "-01", "$lte": month + "-31"}},
                {"_id": 0, "date": 1, "candidate_id": 1}):
            claimed.setdefault(c["candidate_id"], set()).add(c["date"])
        for dt, cids in (await self._reserved(batch_id, component)).items():
            for cid in cids:
                claimed.setdefault(cid, set()).add(dt)
        billable_dates = [r["date"] for r in reg["rows"] if r["verified"]]
        per_cand: dict = {}
        if billable_dates:
            statuses = ["P"] + (["H"] if policy.get("bill_holidays") else [])
            async for a in self.db.attendance.find(
                    {"batch_id": batch_id, "date": {"$in": billable_dates}, "status": {"$in": statuses},
                     "candidate_id": {"$exists": True}}, {"_id": 0, "candidate_id": 1, "date": 1}):
                cid, d = a["candidate_id"], a["date"]
                e = enrol.get(cid)
                if not e or (e["from"] and e["from"] > d) or (e["to"] and e["to"] < d):
                    continue
                if d in (claimed.get(cid) or set()):
                    continue
                per_cand.setdefault(cid, set()).add(d)
        lines = [{
            "candidate_id": cid, "candidate_code": (enrol.get(cid) or {}).get("code"),
            "candidate_name": (enrol.get(cid) or {}).get("name"),
            "mandays": len(dates), "rate": rate, "amount": money(D(len(dates)) * D(rate)),
            "dates": sorted(dates),
        } for cid, dates in sorted(per_cand.items(), key=lambda kv: (enrol.get(kv[0]) or {}).get("name") or "")]
        mandays = sum(l["mandays"] for l in lines)

        cap_note = None
        if int(policy.get("max_approved_mandays") or 0):
            prior = await self.db.invoices.aggregate([
                {"$match": {"work_order_id": ctx["wo"]["id"], "invoice_type": component,
                            "status": {"$ne": "cancelled"}}},
                {"$group": {"_id": None, "m": {"$sum": "$total_mandays"}}}]).to_list(1)
            used = int((prior[0]["m"] if prior else 0) or 0)
            cap = int(policy["max_approved_mandays"])
            if used + mandays > cap:
                allowed = max(0, cap - used)
                cap_note = (f"Approved manday limit for this Work Order is {cap:,} — {used:,} already billed. "
                            f"This bill is capped at {allowed:,} mandays.")
                trimmed, left = [], allowed
                for l in lines:
                    take = min(l["mandays"], left)
                    left -= take
                    if take:
                        trimmed.append({**l, "mandays": take, "dates": l["dates"][:take],
                                        "amount": money(D(take) * D(rate))})
                lines, mandays = trimmed, allowed

        gross = money(D(mandays) * D(rate))
        gst_rate = float(policy.get("gst_rate") or 0) if policy.get("gst_applicable") else 0.0
        gst_amount = pct_of(gross, gst_rate) if gst_rate else 0.0
        tds_rate = float(policy.get(f"tds_{component}") or 0)
        tds_base = money(D(gross) + D(gst_amount)) if (policy.get("tds_base_includes_gst") and gst_rate) else gross
        expected_tds = pct_of(tds_base, tds_rate) if tds_rate else 0.0
        gst_tds = pct_of(gst_amount, policy.get("gst_tds_rate")) if gst_amount and float(policy.get("gst_tds_rate") or 0) else 0.0
        prev = await self.db.invoices.aggregate([
            {"$match": {"batch_id": batch_id, "invoice_type": component, "status": {"$ne": "cancelled"}}},
            {"$group": {"_id": None, "v": {"$sum": "$gross_amount"}}}]).to_list(1)
        return {
            **{k: reg[k] for k in ("batch", "work_order", "month", "component", "rate",
                                   "eligible_days", "max_possible_mandays", "actual_mandays",
                                   "absent_mandays", "attendance_pct", "verified_days")},
            "daily_rows": reg["rows"],
            "candidate_lines": lines, "total_mandays": mandays,
            "unverified_dates": unverified,
            "max_possible_amount": money(D(reg["max_possible_mandays"]) * D(rate)),
            "shortfall_amount": money(D(reg["absent_mandays"]) * D(rate)),
            "gross_amount": gross, "gst_rate": gst_rate, "gst_amount": gst_amount,
            "tds_rate": tds_rate, "expected_tds": expected_tds, "gst_tds": gst_tds,
            "net_receivable": money(D(gross) + D(gst_amount) - D(expected_tds) - D(gst_tds)),
            "previously_billed": money((prev[0]["v"] if prev else 0) or 0),
            "cap_note": cap_note, "policy_version": int(policy.get("version") or 1),
            "policy": policy,
        }

    async def create_draft(self, body: dict, user: dict) -> dict:
        if not (body.get("remarks") or "").strip():
            raise HTTPException(400, "Remarks are mandatory on every bill")
        component = body.get("component") or "fooding"
        calc = await self.compute_bill(body["batch_id"], body["month"], user, component)
        if calc["total_mandays"] <= 0:
            raise HTTPException(400, "No unbilled verified mandays are available for this month. "
                                     "Verify the attendance days first in the Daily Mandays Register.")
        now = now_iso()
        b, wo = calc["batch"], calc["work_order"]
        doc = {
            "id": str(uuid.uuid4()), "billing_type": component, "milestone_type": None,
            "billing_period": calc["month"],
            "batch_id": b["id"], "batch_name": b["name"], "center_id": b["center_id"],
            "project_id": b["project_id"],
            "company_id": body.get("company_id") or (await self._company_for(b)),
            "fy": b["fy"], "work_order_id": wo["id"], "work_order_no": wo["wo_number"],
            "department_name": calc["policy"].get("department_name") or "",
            "policy_version": calc["policy_version"],
            "policy_snapshot": self.core.d["json_safe"]({k: v for k, v in calc["policy"].items() if k != "_id"}),
            "candidate_lines": calc["candidate_lines"],
            "daily_snapshot": calc["daily_rows"],
            "total_mandays": calc["total_mandays"], "rate": calc["rate"],
            "max_possible_mandays": calc["max_possible_mandays"],
            "actual_mandays": calc["actual_mandays"], "absent_mandays": calc["absent_mandays"],
            "attendance_pct": calc["attendance_pct"],
            "shortfall_amount": calc["shortfall_amount"],
            "components": {component: calc["gross_amount"]},
            "gross_before_recovery": calc["gross_amount"], "gross_amount": calc["gross_amount"],
            "gst_rate": calc["gst_rate"], "gst_amount": calc["gst_amount"],
            "tds_rows": [{"component": component, "base": calc["gross_amount"],
                          "rate": calc["tds_rate"], "amount": calc["expected_tds"]}],
            "expected_tds": calc["expected_tds"], "gst_tds": calc["gst_tds"],
            "net_receivable": calc["net_receivable"],
            "recovery": {"total": 0.0, "applied": 0.0, "carry_forward": 0.0, "lines": []},
            "adjusted_training_amount": 0.0,
            "total_candidates": len(calc["candidate_lines"]),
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

    async def _company_for(self, b: dict) -> Optional[str]:
        if b.get("company_id"):
            return b["company_id"]
        c = await self.db.centers.find_one({"id": b.get("center_id")}, {"_id": 0, "company_id": 1})
        return (c or {}).get("company_id")

    async def finalize_claims(self, draft: dict) -> None:
        """Lock one manday per candidate per date — the duplicate guard."""
        component = draft["billing_type"]
        now = now_iso()
        docs = [{
            "id": str(uuid.uuid4()), "candidate_id": ln["candidate_id"], "date": d,
            "component": component, "batch_id": draft["batch_id"],
            "work_order_id": draft["work_order_id"], "bill_id": draft["id"],
            "rate": draft.get("rate"), "at": now,
        } for ln in draft.get("candidate_lines") or [] for d in ln.get("dates") or []]
        if not docs:
            return
        try:
            await self.db.manday_claims.insert_many(docs, ordered=False)
        except (BulkWriteError, DuplicateKeyError) as exc:
            await self.db.manday_claims.delete_many({"bill_id": draft["id"]})
            raise HTTPException(409, "Some of these mandays have already been billed. "
                                     "Recompute the monthly bill and submit again.") from exc
        ops = [UpdateOne({"candidate_id": ln["candidate_id"], "work_order_id": draft["work_order_id"]},
                         {"$inc": {f"{component}_mandays": int(ln["mandays"]),
                                   f"{component}_billed": money(ln["amount"])},
                          "$set": {"updated_at": now}})
               for ln in draft.get("candidate_lines") or []]
        if ops:
            await self.db.candidate_billing_ledger.bulk_write(ops, ordered=False)
