"""Candidate-wise Billing Ledger + milestone eligibility + batch readiness.

The ledger is the single source of truth for "what has this candidate already
been billed for" and is what makes duplicate billing impossible. Eligible
amounts are recomputed from the live masters; billed amounts are only ever
written by invoice finalization."""
import uuid
from typing import Optional

from fastapi import HTTPException

from .core import D, milestone_pct, money, now_iso

# Candidate outcome buckets used all over the module.
PASS_STATES = ("passed",)
FAIL_STATES = ("failed",)
ABSENT_STATES = ("absent",)
AWAITED_STATES = ("", None, "present", "result_awaited", "reassessment_pending")


def per_candidate_training_value(policy: dict, batch: dict, wo: dict) -> dict:
    """Training value of one candidate under the effective policy."""
    if (policy.get("training_method") or "hours_rate") == "fixed_per_candidate":
        val = money(policy.get("fixed_rate_per_candidate"))
        return {"method": "fixed_per_candidate", "hours": 0.0, "rate": 0.0, "value": val}
    courses = (wo or {}).get("courses") or []
    first = courses[0] if courses else {}
    hours = float(policy.get("training_hours_override") or 0) or float(batch.get("job_role_hours") or 0) \
        or float(first.get("course_hours") or 0)
    rate = float(policy.get("training_rate_override") or 0) or float(batch.get("final_rate") or 0) \
        or float(first.get("cost_per_hour") or 0)
    return {"method": "hours_rate", "hours": hours, "rate": rate, "value": money(D(hours) * D(rate))}


async def attendance_map(db, batch_id: str) -> dict:
    """{candidate_id: {present, absent, holiday, days}} from verified candidate attendance."""
    out: dict = {}
    pipe = [{"$match": {"batch_id": batch_id, "candidate_id": {"$exists": True}}},
            {"$group": {"_id": {"c": "$candidate_id", "s": "$status"}, "n": {"$sum": 1}}}]
    async for r in db.attendance.aggregate(pipe):
        cid = r["_id"].get("c")
        if not cid:
            continue
        row = out.setdefault(cid, {"present": 0, "absent": 0, "holiday": 0})
        key = {"P": "present", "A": "absent", "H": "holiday"}.get(r["_id"].get("s"))
        if key:
            row[key] += int(r["n"] or 0)
    for row in out.values():
        marked = row["present"] + row["absent"]
        row["days"] = marked
        row["pct"] = round(row["present"] / marked * 100, 2) if marked else 0.0
    return out


def candidate_stage(cand: dict, att: dict, policy: dict) -> str:
    """Human stage label shown on every candidate row."""
    status = (cand.get("assessment_status") or "").strip().lower()
    min_att = float(policy.get("min_assessment_attendance_pct") or 0)
    pct = float((att or {}).get("pct") or 0)
    if (cand.get("status") or "").lower() in ("dropout", "withdrawn"):
        return "Dropout"
    if status in PASS_STATES:
        return "Passed"
    if status in FAIL_STATES:
        return "Failed"
    if status in ABSENT_STATES:
        return "Absent"
    if status == "reassessment_pending":
        return "Reassessment Pending"
    if status == "present":
        return "Result Awaited"
    if (cand.get("assessment_date") or "").strip():
        return "Assessment Scheduled"
    if min_att and pct < min_att:
        return "Attendance Below Requirement"
    if pct >= min_att and min_att:
        return "Assessment Eligible"
    return "Training In Progress"


def placement_verified(cand: dict, policy: dict) -> bool:
    if (cand.get("placement_status") or "").strip().lower() != "placed":
        return False
    if policy.get("placement_verification_required"):
        if not (cand.get("employer") or "").strip() or not (cand.get("joining_date") or "").strip():
            return False
    months = int(policy.get("placement_retention_months") or 0)
    for i in range(1, months + 1):
        if (cand.get(f"retention_month_{i}") or "").strip().lower() != "retained":
            return False
    return True


def eligibility(policy: dict, row: dict, milestone: str) -> tuple:
    """(eligible, reason) for one candidate against one milestone."""
    if (row.get("enrollment_status") or "").lower() in ("dropout", "withdrawn", "deleted"):
        return False, "Candidate is no longer enrolled"
    if milestone == "1st":
        need = policy.get("m1_requires") or "enrollment"
        if need == "attendance_min":
            want = float(policy.get("m1_min_attendance_pct") or 0)
            if float(row.get("attendance_pct") or 0) < want:
                return False, f"Attendance {row.get('attendance_pct', 0)}% is below the required {want:g}%"
        elif need == "training_started":
            if not int(row.get("attendance_days") or 0):
                return False, "Training has not started (no attendance marked)"
        return True, ""
    if milestone in ("2nd", "supplementary"):
        if (row.get("assessment_result") or "").lower() not in PASS_STATES:
            return False, f"Assessment result is '{row.get('stage') or 'pending'}' — only passed candidates qualify"
        want = float(policy.get("min_assessment_attendance_pct") or 0)
        if want and float(row.get("attendance_pct") or 0) < want:
            return False, f"Attendance {row.get('attendance_pct', 0)}% is below the required {want:g}%"
        want_tc = float(policy.get("min_training_completion_pct") or 0)
        if want_tc and float(row.get("attendance_pct") or 0) < want_tc:
            return False, f"Training completion {row.get('attendance_pct', 0)}% is below the required {want_tc:g}%"
        return True, ""
    if milestone == "3rd":
        if (row.get("assessment_result") or "").lower() not in PASS_STATES:
            return False, "Candidate has not passed the assessment"
        if not row.get("placement_verified"):
            return False, "Placement is not verified against the configured conditions"
        return True, ""
    return False, "Unknown milestone"


def component_eligibility(policy: dict, row: dict, component: str) -> tuple:
    if component == "uniform":
        if not policy.get("uniform_enabled"):
            return False, "Uniform billing is disabled on this Work Order"
        rule = policy.get("uniform_eligibility") or "all_enrolled"
    elif component == "assessment":
        if not policy.get("assessment_enabled"):
            return False, "Assessment fee billing is disabled on this Work Order"
        rule = policy.get("assessment_eligibility") or "all_assessed"
    else:
        return False, "Unsupported component"
    if (row.get("enrollment_status") or "").lower() in ("dropout", "withdrawn", "deleted"):
        return False, "Candidate is no longer enrolled"
    res = (row.get("assessment_result") or "").lower()
    if rule == "all_enrolled":
        return True, ""
    if rule == "all_assessed":
        if res in PASS_STATES + FAIL_STATES or row.get("stage") == "Result Awaited":
            return True, ""
        return False, "Candidate has not been assessed yet"
    if rule == "passed":
        if res in PASS_STATES:
            return True, ""
        return False, "Only passed candidates qualify"
    return False, "Unknown eligibility rule"


class LedgerService:
    def __init__(self, core):
        self.core = core
        self.db = core.db

    async def batch_context(self, batch_id: str, user: dict) -> dict:
        b = await self.db.batches.find_one({"id": batch_id}, {"_id": 0})
        if not b:
            raise HTTPException(404, "Batch not found")
        await self.core.assert_center(user, b.get("center_id"))
        wo = None
        if b.get("work_order_id"):
            wo = await self.db.work_orders.find_one({"id": b["work_order_id"]}, {"_id": 0})
        if not wo:
            raise HTTPException(400, "This batch is not linked to a Work Order. "
                                     "Link it in Batch Management before billing.")
        policy = await self.core.require_policy(wo["id"], b.get("job_role") or "", b.get("center_id"))
        return {"batch": b, "wo": wo, "policy": policy}

    async def refresh_batch(self, batch_id: str, user: dict) -> dict:
        """Recompute the candidate ledger for one batch from live source data."""
        ctx = await self.batch_context(batch_id, user)
        b, wo, policy = ctx["batch"], ctx["wo"], ctx["policy"]
        tv = per_candidate_training_value(policy, b, wo)
        att = await attendance_map(self.db, batch_id)
        cands = await self.db.candidates.find(
            {"batch_id": batch_id, "is_deleted": {"$ne": True}}, {"_id": 0}).to_list(20000)
        existing = {r["candidate_id"]: r async for r in
                    self.db.candidate_billing_ledger.find({"batch_id": batch_id}, {"_id": 0})}
        from pymongo import UpdateOne
        ops, rows = [], []
        now = now_iso()
        for c in cands:
            a = att.get(c["id"]) or {"present": 0, "absent": 0, "holiday": 0, "days": 0, "pct": 0.0}
            prev = existing.get(c["id"]) or {}
            row = {
                "id": prev.get("id") or str(uuid.uuid4()),
                "candidate_id": c["id"], "candidate_code": c.get("candidate_id") or "",
                "candidate_name": c.get("name") or "",
                "company_id": b.get("company_id") or wo.get("company_id"),
                "fy": b.get("fy_year") or wo.get("fy"),
                "project_id": b.get("project_id"), "work_order_id": wo["id"],
                "work_order_no": wo.get("wo_number"), "center_id": b.get("center_id"),
                "batch_id": batch_id, "batch_name": b.get("name"),
                "job_role": c.get("job_role") or b.get("job_role") or "",
                "enrollment_status": c.get("status") or "enrolled",
                "attendance_present": a["present"], "attendance_absent": a["absent"],
                "attendance_days": a["days"], "attendance_pct": a["pct"],
                "assessment_status": c.get("assessment_status") or "",
                "assessment_result": c.get("assessment_status") or "",
                "certified": bool(c.get("certified")),
                "placement_status": c.get("placement_status") or "",
                "placement_verified": placement_verified(c, policy),
                "employer": c.get("employer") or "", "joining_date": c.get("joining_date") or "",
                "per_candidate_training_value": tv["value"],
                "training_hours": tv["hours"], "training_rate": tv["rate"],
                "policy_version": int(policy.get("version") or 1),
                "updated_at": now,
            }
            row["stage"] = candidate_stage(c, a, policy)
            for ms, key in (("1st", "m1"), ("2nd", "m2"), ("3rd", "m3")):
                ok, why = eligibility(policy, row, ms)
                amt = money(D(tv["value"]) * D(milestone_pct(policy, ms)) / D(100)) if ok else 0.0
                row[f"{key}_eligible"] = amt
                row[f"{key}_eligible_flag"] = ok
                row[f"{key}_reason"] = why
                row[f"{key}_billed"] = money(prev.get(f"{key}_billed"))
                row[f"{key}_invoice_ids"] = prev.get(f"{key}_invoice_ids") or []
                row[f"{key}_paid_alloc"] = money(prev.get(f"{key}_paid_alloc"))
            uok, uwhy = component_eligibility(policy, row, "uniform")
            row["uniform_eligible"] = money(policy.get("uniform_rate")) if uok else 0.0
            row["uniform_eligible_flag"] = uok
            row["uniform_reason"] = uwhy
            row["uniform_billed"] = money(prev.get("uniform_billed"))
            row["uniform_invoice_ids"] = prev.get("uniform_invoice_ids") or []
            aok, awhy = component_eligibility(policy, row, "assessment")
            row["assessment_eligible"] = money(policy.get("assessment_fee")) if aok else 0.0
            row["assessment_eligible_flag"] = aok
            row["assessment_fee_reason"] = awhy
            row["assessment_billed"] = money(prev.get("assessment_billed"))
            row["assessment_invoice_ids"] = prev.get("assessment_invoice_ids") or []
            row["fooding_mandays"] = int(prev.get("fooding_mandays") or 0)
            row["fooding_billed"] = money(prev.get("fooding_billed"))
            row["residential_mandays"] = int(prev.get("residential_mandays") or 0)
            row["residential_billed"] = money(prev.get("residential_billed"))
            row["recovery_amount"] = money(prev.get("recovery_amount"))
            row["recovery_status"] = prev.get("recovery_status") or "none"
            row["m1_training_billed"] = money(prev.get("m1_training_billed"))
            row["total_billed"] = money(sum(D(row[k]) for k in (
                "m1_billed", "m2_billed", "m3_billed", "uniform_billed",
                "assessment_billed", "fooding_billed", "residential_billed")))
            row["remaining_eligible"] = money(max(0.0, sum(D(row[k]) for k in (
                "m1_eligible", "m2_eligible", "m3_eligible", "uniform_eligible", "assessment_eligible"))
                - D(row["m1_billed"]) - D(row["m2_billed"]) - D(row["m3_billed"])
                - D(row["uniform_billed"]) - D(row["assessment_billed"])))
            if not prev:
                row["created_at"] = now
            rows.append(row)
            ops.append(UpdateOne({"candidate_id": c["id"], "work_order_id": wo["id"]},
                                 {"$set": row}, upsert=True))
        if ops:
            await self.db.candidate_billing_ledger.bulk_write(ops, ordered=False)
        return {"batch": b, "wo": wo, "policy": policy, "rows": rows, "training_value": tv}

    async def rows_for_batch(self, batch_id: str, user: dict, refresh: bool = True) -> dict:
        if refresh:
            return await self.refresh_batch(batch_id, user)
        ctx = await self.batch_context(batch_id, user)
        rows = await self.db.candidate_billing_ledger.find({"batch_id": batch_id}, {"_id": 0}).to_list(20000)
        return {**ctx, "rows": rows,
                "training_value": per_candidate_training_value(ctx["policy"], ctx["batch"], ctx["wo"])}


def readiness_badges(summary: dict) -> list:
    """Derive the status chips shown on the Milestone Readiness dashboard."""
    out = []
    s = summary
    if s["m1_unbilled"] > 0 and s["m1_eligible_count"]:
        out.append("1st Milestone Ready")
    if s["m1_billed"] > 0:
        out.append("1st Milestone Billed")
    if s["stage_counts"].get("Training In Progress"):
        out.append("Training In Progress")
    if s["stage_counts"].get("Assessment Eligible"):
        out.append("Assessment Eligible")
    if s["stage_counts"].get("Result Awaited"):
        out.append("Result Awaited")
    if s["m2_unbilled"] > 0 and s["m2_eligible_count"]:
        out.append("2nd Milestone Ready")
    if s["recovery_pending"] > 0:
        out.append("Recovery Pending")
    if s["m2_billed"] > 0:
        out.append("2nd Milestone Billed")
    if s["passed"] and not s["placed"]:
        out.append("Placement Pending")
    if s["placed"] and s["placed"] > s["placed_verified"]:
        out.append("Placement Verification Pending")
    if s["m3_unbilled"] > 0 and s["m3_eligible_count"]:
        out.append("3rd Milestone Ready")
    if s["m3_billed"] > 0:
        out.append("3rd Milestone Billed")
    if s["uniform_unbilled"] > 0:
        out.append("Uniform Billing Ready")
    if s["assessment_unbilled"] > 0:
        out.append("Assessment Fee Ready")
    if s["unbilled_total"] <= 0 and s["billed_total"] > 0:
        out.append("Fully Billed")
    elif s["billed_total"] > 0 and s["m1_billed"] and s["m2_billed"] and s["m3_billed"]:
        out.append("Supplementary Billing Ready")
    if s["billed_total"] > 0 and s["received_total"] < s["billed_total"]:
        out.append("Payment Pending")
    if s["billed_total"] > 0 and s["received_total"] >= s["billed_total"] and s["unbilled_total"] <= 0:
        out.append("Financially Closed")
    return out
