"""HTTP surface for Income & Billing Management."""
import csv
import io
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from .analytics import AnalyticsService
from .billing import BillingService
from .core import (BILLING_PREPARE_ROLES, BILLING_READ_ROLES, BillingPolicyIn, Core, D,
                   POLICY_CONFIG_ROLES, ensure_indexes, money, now_iso, policy_defaults_from_wo,
                   today_ist)
from .fooding import FoodingService
from .ledger import LedgerService, readiness_badges
from .migration import MigrationService, ensure_migration_indexes
from .receipts import ReceiptService, aging_of, due_date_for, invoice_outstanding


class MilestoneDraftIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    batch_id: str
    milestone: str
    candidate_ids: Optional[List[str]] = None
    include_uniform: Optional[bool] = None
    include_assessment: Optional[bool] = None
    supplementary: bool = False
    attachments: List[dict] = Field(default_factory=list)
    remarks: str = ""


class FoodingDraftIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    batch_id: str
    month: str
    component: str = "fooding"
    attachments: List[dict] = Field(default_factory=list)
    remarks: str = ""


class ReceiptAllocationIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    invoice_id: str
    amount: float = Field(default=0, ge=0)
    income_tax_tds: float = Field(default=0, ge=0)
    gst_tds: float = Field(default=0, ge=0)
    other_deductions: float = Field(default=0, ge=0)
    remarks: Optional[str] = ""


class ReceiptIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    company_id: Optional[str] = None
    fy: Optional[str] = None
    project_id: Optional[str] = None
    work_order_id: Optional[str] = None
    center_id: Optional[str] = None
    payment_date: str
    amount: float = Field(gt=0)
    payment_mode: str
    utr: Optional[str] = ""
    bank_account_id: Optional[str] = None
    department_name: Optional[str] = ""
    deductor_tan: Optional[str] = ""
    deduction_reason: Optional[str] = ""
    attachments: List[dict] = Field(default_factory=list)
    remarks: str = ""
    allocations: List[ReceiptAllocationIn] = Field(default_factory=list)


def build(d: dict):
    core = Core(d)
    ledger = LedgerService(core)
    billing = BillingService(core, ledger)
    fooding = FoodingService(core, ledger)
    receipts = ReceiptService(core)
    analytics = AnalyticsService(core)
    migration = MigrationService(core, ledger, billing)
    db = core.db
    get_current_user = d["get_current_user"]
    require_role = d["require_role"]
    router = APIRouter(prefix="/api/income", tags=["income-billing"])

    read_dep = require_role(*BILLING_READ_ROLES)
    prep_dep = require_role(*BILLING_PREPARE_ROLES)
    cfg_dep = require_role(*POLICY_CONFIG_ROLES)

    # =================================================== billing configuration
    @router.get("/work-orders")
    async def wo_list(fy: Optional[str] = None, center_id: Optional[str] = None,
                      project_id: Optional[str] = None, configured: Optional[str] = None,
                      q: Optional[str] = None, user: dict = Depends(read_dep)):
        query = await core.visible_wo_query(user)
        if fy and fy != "all":
            query["fy"] = fy
        if center_id:
            await core.assert_center(user, center_id)
            query["center_id"] = center_id
        if project_id:
            query["project_id"] = project_id
        rows = await db.work_orders.find(query, {"_id": 0}).sort("created_at", -1).to_list(3000)
        pol = {}
        async for p in db.wo_billing_policies.find(
                {"work_order_id": {"$in": [r["id"] for r in rows]}}, {"_id": 0}):
            pol.setdefault(p["work_order_id"], []).append(p)
        names = await core.names_for(center_ids={r.get("center_id") for r in rows},
                                     project_ids={r.get("project_id") for r in rows},
                                     company_ids={r.get("company_id") for r in rows})
        out = []
        for r in rows:
            ps = pol.get(r["id"]) or []
            item = {
                "id": r["id"], "wo_number": r.get("wo_number"), "fy": r.get("fy"),
                "center_id": r.get("center_id"), "center_name": names["center"].get(r.get("center_id")),
                "project_id": r.get("project_id"), "project_name": names["project"].get(r.get("project_id")),
                "company_id": r.get("company_id"), "company_name": names["company"].get(r.get("company_id")),
                "scheme": r.get("scheme"), "status": d["wo_effective_status"](r),
                "work_order_value": money(r.get("work_order_value")),
                "total_beneficiaries": r.get("total_beneficiaries") or 0,
                "issue_date": r.get("issue_date"), "expiry_date": r.get("expiry_date"),
                "policy_count": len(ps), "configured": bool(ps),
                "policy_version": max([int(p.get("version") or 1) for p in ps] or [0]),
            }
            if q and q.lower() not in " ".join(str(item.get(k) or "") for k in
                                               ("wo_number", "center_name", "project_name", "company_name")).lower():
                continue
            if configured == "yes" and not ps:
                continue
            if configured == "no" and ps:
                continue
            out.append(item)
        return {"rows": out, "total": len(out)}

    @router.get("/work-orders/{wid}/policy")
    async def wo_policy(wid: str, job_role: Optional[str] = "", center_id: Optional[str] = None,
                        user: dict = Depends(read_dep)):
        wo = await core.get_work_order(wid, user)
        policies = await db.wo_billing_policies.find({"work_order_id": wid}, {"_id": 0}).to_list(200)
        effective = await core.effective_policy(wid, job_role or "", center_id)
        return {
            "work_order": {k: wo.get(k) for k in (
                "id", "wo_number", "fy", "company_id", "project_id", "center_id", "scheme",
                "issue_date", "expiry_date", "work_order_value", "pbg_percent", "pbg_amount",
                "total_beneficiaries", "courses", "district_block", "lwe_district",
                "nature_of_training", "training_service_provider")},
            "policies": policies, "effective": effective,
            "defaults": {**BillingPolicyIn(work_order_id=wid).model_dump(),
                         **policy_defaults_from_wo(wo), "work_order_id": wid},
            "job_roles": sorted({(c.get("course") or "").strip() for c in (wo.get("courses") or []) if c.get("course")}),
        }

    @router.post("/work-orders/{wid}/policy")
    async def save_policy(wid: str, body: BillingPolicyIn, user: dict = Depends(cfg_dep)):
        wo = await core.get_work_order(wid, user)
        payload = body.model_dump()
        payload["work_order_id"] = wid
        if payload.get("center_id"):
            await core.assert_center(user, payload["center_id"])
        return await core.save_policy(payload, user, wo)

    @router.get("/work-orders/{wid}/policy/versions")
    async def policy_versions(wid: str, user: dict = Depends(read_dep)):
        await core.get_work_order(wid, user)
        rows = await db.wo_billing_policy_versions.find(
            {"work_order_id": wid}, {"_id": 0}).sort("saved_at", -1).to_list(500)
        return {"rows": rows}

    @router.get("/work-orders/{wid}/batches")
    async def wo_batches(wid: str, user: dict = Depends(read_dep)):
        await core.get_work_order(wid, user)
        rows = await db.batches.find({"work_order_id": wid}, {
            "_id": 0, "id": 1, "name": 1, "center_id": 1, "fy_year": 1, "job_role": 1,
            "total_beneficiaries": 1, "start_date": 1, "end_date": 1, "lifecycle_status": 1}).to_list(2000)
        return {"rows": rows}

    # ============================================================== readiness
    @router.get("/readiness")
    async def readiness(fy: Optional[str] = None, center_id: Optional[str] = None,
                        project_id: Optional[str] = None, work_order_id: Optional[str] = None,
                        batch_id: Optional[str] = None, badge: Optional[str] = None,
                        user: dict = Depends(read_dep)):
        q: dict = {}
        ids = await core.scope_center_ids(user)
        if ids is not None:
            q["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
        if center_id:
            await core.assert_center(user, center_id)
            q["center_id"] = center_id
        if project_id:
            q["project_id"] = project_id
        if work_order_id:
            q["work_order_id"] = work_order_id
        if batch_id:
            q["id"] = batch_id
        if fy and fy != "all":
            q["fy_year"] = fy
        batches = await db.batches.find(q, {"_id": 0}).sort("created_at", -1).to_list(2000)
        bids = [b["id"] for b in batches]
        led: dict = {}
        async for r in db.candidate_billing_ledger.find({"batch_id": {"$in": bids}}, {"_id": 0}):
            led.setdefault(r["batch_id"], []).append(r)
        enrolled: dict = {}
        async for g in db.candidates.aggregate([
                {"$match": {"batch_id": {"$in": bids}, "is_deleted": {"$ne": True}}},
                {"$group": {"_id": "$batch_id", "n": {"$sum": 1}}}]):
            enrolled[g["_id"]] = g["n"]
        received: dict = {}
        async for g in db.invoices.aggregate([
                {"$match": {"batch_id": {"$in": bids}, "billing_source": "income_billing",
                            "status": {"$ne": "cancelled"}}},
                {"$group": {"_id": "$batch_id", "billed": {"$sum": "$gross_payment"},
                            "recv": {"$sum": "$received_amount"}, "n": {"$sum": 1}}}]):
            received[g["_id"]] = g
        drafts: dict = {}
        async for g in db.billing_drafts.aggregate([
                {"$match": {"batch_id": {"$in": bids}, "status": {"$in": ["draft", "submitted", "approved"]}}},
                {"$group": {"_id": "$batch_id", "n": {"$sum": 1}}}]):
            drafts[g["_id"]] = g["n"]
        names = await core.names_for(center_ids={b.get("center_id") for b in batches},
                                     project_ids={b.get("project_id") for b in batches},
                                     wo_ids={b.get("work_order_id") for b in batches})
        pol_wo = set()
        async for p in db.wo_billing_policies.find(
                {"work_order_id": {"$in": [b.get("work_order_id") for b in batches if b.get("work_order_id")]}},
                {"_id": 0, "work_order_id": 1}):
            pol_wo.add(p["work_order_id"])
        rows = []
        for b in batches:
            rws = led.get(b["id"]) or []
            stage_counts: dict = {}
            for r in rws:
                stage_counts[r.get("stage") or "—"] = stage_counts.get(r.get("stage") or "—", 0) + 1
            inv = received.get(b["id"]) or {}
            s = {
                "m1_eligible": money(sum(D(r.get("m1_eligible")) for r in rws)),
                "m2_eligible": money(sum(D(r.get("m2_eligible")) for r in rws)),
                "m3_eligible": money(sum(D(r.get("m3_eligible")) for r in rws)),
                "uniform_eligible": money(sum(D(r.get("uniform_eligible")) for r in rws)),
                "assessment_eligible": money(sum(D(r.get("assessment_eligible")) for r in rws)),
                "m1_billed": money(sum(D(r.get("m1_billed")) for r in rws)),
                "m2_billed": money(sum(D(r.get("m2_billed")) for r in rws)),
                "m3_billed": money(sum(D(r.get("m3_billed")) for r in rws)),
                "uniform_billed": money(sum(D(r.get("uniform_billed")) for r in rws)),
                "assessment_billed": money(sum(D(r.get("assessment_billed")) for r in rws)),
                "m1_eligible_count": sum(1 for r in rws if r.get("m1_eligible_flag")),
                "m2_eligible_count": sum(1 for r in rws if r.get("m2_eligible_flag")),
                "m3_eligible_count": sum(1 for r in rws if r.get("m3_eligible_flag")),
                "passed": sum(1 for r in rws if (r.get("assessment_result") or "") == "passed"),
                "failed": sum(1 for r in rws if (r.get("assessment_result") or "") == "failed"),
                "assessed": sum(1 for r in rws if (r.get("assessment_result") or "") in ("passed", "failed")),
                "placed": sum(1 for r in rws if (r.get("placement_status") or "") == "placed"),
                "placed_verified": sum(1 for r in rws if r.get("placement_verified")),
                "recovery_pending": money(sum(D(r.get("recovery_amount")) for r in rws
                                              if r.get("recovery_status") == "carried_forward")),
                "stage_counts": stage_counts,
                "received_total": money(inv.get("recv")),
            }
            for k in ("m1", "m2", "m3", "uniform", "assessment"):
                s[f"{k}_unbilled"] = money(max(0.0, D(s[f"{k}_eligible"]) - D(s[f"{k}_billed"])))
            s["billed_total"] = money(sum(D(s[f"{k}_billed"]) for k in ("m1", "m2", "m3", "uniform", "assessment")))
            s["eligible_total"] = money(sum(D(s[f"{k}_eligible"]) for k in ("m1", "m2", "m3", "uniform", "assessment")))
            s["unbilled_total"] = money(max(0.0, D(s["eligible_total"]) - D(s["billed_total"])))
            badges = readiness_badges(s)
            pending, action = [], "—"
            if not b.get("work_order_id"):
                pending.append("Batch is not linked to a Work Order")
                action = "Link a Work Order in Batch Management"
            elif b.get("work_order_id") not in pol_wo:
                pending.append("No billing configuration on the Work Order")
                action = "Open Work Order Billing Configuration"
            elif not rws:
                pending.append("Candidate billing ledger not built yet")
                action = "Open the batch to build the ledger"
            elif s["m1_unbilled"] > 0:
                action = "Generate 1st Milestone bill"
            elif s["m2_unbilled"] > 0:
                action = "Generate 2nd Milestone bill"
            elif s["m3_unbilled"] > 0:
                action = "Generate 3rd Milestone bill"
            elif s["billed_total"] > s["received_total"]:
                action = "Follow up for payment"
            if s["assessed"] < len(rws):
                pending.append(f"{len(rws) - s['assessed']} candidate(s) without a declared result")
            if s["placed"] > s["placed_verified"]:
                pending.append(f"{s['placed'] - s['placed_verified']} placement(s) not verified")
            row = {
                "batch_id": b["id"], "batch_name": b.get("name"), "sdms_batch_id": b.get("sdms_batch_id"),
                "center_id": b.get("center_id"), "center_name": names["center"].get(b.get("center_id")),
                "project_id": b.get("project_id"), "project_name": names["project"].get(b.get("project_id")),
                "work_order_id": b.get("work_order_id"), "work_order_no": names["wo"].get(b.get("work_order_id")),
                "fy": b.get("fy_year"), "job_role": b.get("job_role"),
                "enrolled": enrolled.get(b["id"]) or 0, "ledger_rows": len(rws),
                "lifecycle_status": b.get("lifecycle_status"),
                "total_batch_value": money(s["eligible_total"]),
                "open_drafts": drafts.get(b["id"]) or 0,
                "invoices": inv.get("n") or 0,
                "badges": badges, "pending_conditions": pending, "next_action": action, **s,
            }
            if badge and badge not in badges:
                continue
            rows.append(row)
        totals = {k: money(sum(D(r[k]) for r in rows)) for k in
                  ("eligible_total", "billed_total", "unbilled_total", "received_total", "recovery_pending")}
        return {"rows": rows, "total": len(rows), "totals": totals}

    @router.get("/batches/{bid}/ledger")
    async def batch_ledger(bid: str, refresh: bool = True, user: dict = Depends(read_dep)):
        snap = await ledger.rows_for_batch(bid, user, refresh=refresh)
        pol = snap["policy"]
        return {
            "batch": {k: snap["batch"].get(k) for k in (
                "id", "name", "center_id", "project_id", "company_id", "fy_year", "job_role",
                "total_beneficiaries", "start_date", "end_date", "work_order_id", "lifecycle_status")},
            "work_order": {k: snap["wo"].get(k) for k in ("id", "wo_number", "fy", "work_order_value")},
            "policy": {k: pol.get(k) for k in pol if k != "_id"},
            "training_value": snap["training_value"], "rows": snap["rows"], "total": len(snap["rows"]),
        }

    @router.get("/ledger")
    async def ledger_register(fy: Optional[str] = None, center_id: Optional[str] = None,
                              work_order_id: Optional[str] = None, batch_id: Optional[str] = None,
                              stage: Optional[str] = None, q: Optional[str] = None,
                              page: int = 1, page_size: int = Query(100, le=2000),
                              user: dict = Depends(read_dep)):
        query: dict = {}
        ids = await core.scope_center_ids(user)
        if ids is not None:
            query["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
        if center_id:
            await core.assert_center(user, center_id)
            query["center_id"] = center_id
        if fy and fy != "all":
            query["fy"] = fy
        if work_order_id:
            query["work_order_id"] = work_order_id
        if batch_id:
            query["batch_id"] = batch_id
        if stage:
            query["stage"] = stage
        if q:
            import re as _re
            rx = {"$regex": _re.escape(q[:60]), "$options": "i"}
            query["$or"] = [{"candidate_name": rx}, {"candidate_code": rx}, {"batch_name": rx}]
        total = await db.candidate_billing_ledger.count_documents(query)
        rows = await db.candidate_billing_ledger.find(query, {"_id": 0}).sort(
            [("batch_name", 1), ("candidate_name", 1)]).skip((page - 1) * page_size).limit(page_size).to_list(page_size)
        return {"rows": rows, "total": total, "page": page, "page_size": page_size}

    # ================================================================ billing
    @router.get("/batches/{bid}/milestone/{milestone}/compute")
    async def compute_milestone(bid: str, milestone: str, user: dict = Depends(prep_dep)):
        calc = await billing.compute(bid, milestone, user)
        calc.pop("policy", None)
        return calc

    @router.post("/drafts", status_code=201)
    async def create_draft(body: MilestoneDraftIn, user: dict = Depends(prep_dep)):
        return await billing.create_draft(body.model_dump(), user)

    @router.post("/fooding-drafts", status_code=201)
    async def create_fooding_draft(body: FoodingDraftIn, user: dict = Depends(prep_dep)):
        return await fooding.create_draft(body.model_dump(), user)

    @router.get("/drafts")
    async def list_drafts(status: Optional[str] = None, batch_id: Optional[str] = None,
                          work_order_id: Optional[str] = None, billing_type: Optional[str] = None,
                          fy: Optional[str] = None, center_id: Optional[str] = None,
                          user: dict = Depends(read_dep)):
        query: dict = {}
        ids = await core.scope_center_ids(user)
        if ids is not None:
            query["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
        if center_id:
            await core.assert_center(user, center_id)
            query["center_id"] = center_id
        if status:
            query["status"] = {"$in": status.split(",")}
        if batch_id:
            query["batch_id"] = batch_id
        if work_order_id:
            query["work_order_id"] = work_order_id
        if billing_type:
            query["billing_type"] = billing_type
        if fy and fy != "all":
            query["fy"] = fy
        rows = await db.billing_drafts.find(query, {
            "_id": 0, "candidate_lines": 0, "skipped": 0, "policy_snapshot": 0, "daily_snapshot": 0,
        }).sort("created_at", -1).to_list(2000)
        names = await core.names_for(center_ids={r.get("center_id") for r in rows})
        for r in rows:
            r["center_name"] = names["center"].get(r.get("center_id"))
        return {"rows": rows, "total": len(rows)}

    @router.get("/drafts/{did}")
    async def get_draft(did: str, user: dict = Depends(read_dep)):
        return await billing.get_draft(did, user)

    @router.post("/drafts/{did}/submit")
    async def submit_draft(did: str, payload: dict = Body(default={}), user: dict = Depends(prep_dep)):
        return await billing.submit(did, user, (payload or {}).get("remarks") or "")

    @router.post("/drafts/{did}/resubmit")
    async def resubmit_draft(did: str, payload: dict = Body(default={}), user: dict = Depends(prep_dep)):
        return await billing.resubmit(did, user, (payload or {}).get("remarks") or "")

    @router.patch("/drafts/{did}")
    async def patch_draft(did: str, payload: dict = Body(...), user: dict = Depends(prep_dep)):
        draft = await billing.get_draft(did, user)
        if draft["status"] not in ("draft", "sent_back"):
            raise HTTPException(400, "Only a draft can be edited")
        upd = {k: v for k, v in (payload or {}).items() if k in ("remarks", "attachments")}
        if not upd:
            raise HTTPException(400, "Nothing to update")
        if "remarks" in upd and not str(upd["remarks"]).strip():
            raise HTTPException(400, "Remarks are mandatory")
        upd["updated_at"] = now_iso()
        await db.billing_drafts.update_one({"id": did}, {"$set": upd})
        await core.audit(user, "edit", "billing_draft", did, before=draft, after=upd)
        return await db.billing_drafts.find_one({"id": did}, {"_id": 0})

    @router.delete("/drafts/{did}", status_code=204)
    async def delete_draft(did: str, user: dict = Depends(prep_dep)):
        await billing.delete_draft(did, user)
        return Response(status_code=204)

    # =============================================================== fooding
    @router.get("/batches/{bid}/mandays")
    async def mandays_register(bid: str, month: str, component: str = "fooding",
                               user: dict = Depends(read_dep)):
        return await fooding.register(bid, month, user, component)

    @router.post("/batches/{bid}/mandays/verify")
    async def verify_mandays(bid: str, payload: dict = Body(...), user: dict = Depends(prep_dep)):
        dates = payload.get("dates") or []
        if not dates:
            raise HTTPException(400, "Select at least one date to verify")
        return await fooding.verify(bid, payload.get("month") or dates[0][:7], dates, user,
                                    payload.get("component") or "fooding",
                                    bool(payload.get("unverify")))

    @router.get("/batches/{bid}/fooding/compute")
    async def compute_fooding(bid: str, month: str, component: str = "fooding",
                              user: dict = Depends(prep_dep)):
        calc = await fooding.compute_bill(bid, month, user, component)
        calc.pop("policy", None)
        return calc

    @router.get("/mandays-register")
    async def global_mandays(month: str, component: str = "fooding", center_id: Optional[str] = None,
                             work_order_id: Optional[str] = None, fy: Optional[str] = None,
                             user: dict = Depends(read_dep)):
        q: dict = {}
        ids = await core.scope_center_ids(user)
        if ids is not None:
            q["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
        if center_id:
            await core.assert_center(user, center_id)
            q["center_id"] = center_id
        if work_order_id:
            q["work_order_id"] = work_order_id
        if fy and fy != "all":
            q["fy_year"] = fy
        q["work_order_id"] = q.get("work_order_id") or {"$exists": True, "$ne": None}
        batches = await db.batches.find(q, {"_id": 0, "id": 1, "name": 1, "center_id": 1,
                                            "start_date": 1, "end_date": 1}).to_list(500)
        rows = []
        for b in batches:
            if (b.get("start_date") or "9999")[:7] > month or (b.get("end_date") or "0000-00")[:7] < month:
                continue
            try:
                reg = await fooding.register(b["id"], month, user, component)
            except HTTPException:
                continue
            rows.append({"batch_id": b["id"], "batch_name": b.get("name"), "center_id": b.get("center_id"),
                         "month": month, "component": component, "rate": reg["rate"],
                         "eligible_days": reg["eligible_days"],
                         "max_possible_mandays": reg["max_possible_mandays"],
                         "actual_mandays": reg["actual_mandays"], "absent_mandays": reg["absent_mandays"],
                         "attendance_pct": reg["attendance_pct"], "unbilled_mandays": reg["unbilled_mandays"],
                         "verified_days": reg["verified_days"],
                         "amount": money(D(reg["actual_mandays"]) * D(reg["rate"]))})
        names = await core.names_for(center_ids={r["center_id"] for r in rows})
        for r in rows:
            r["center_name"] = names["center"].get(r["center_id"])
        return {"rows": rows, "total": len(rows), "month": month, "component": component}

    # ============================================================== invoices
    @router.get("/invoices")
    async def income_invoices(fy: Optional[str] = None, center_id: Optional[str] = None,
                              work_order_id: Optional[str] = None, batch_id: Optional[str] = None,
                              invoice_type: Optional[str] = None, milestone_type: Optional[str] = None,
                              payment_status: Optional[str] = None, status: Optional[str] = None,
                              aging: Optional[str] = None, q: Optional[str] = None,
                              from_date: Optional[str] = None, to_date: Optional[str] = None,
                              user: dict = Depends(read_dep)):
        query: dict = {"billing_source": "income_billing"}
        ids = await core.scope_center_ids(user)
        if ids is not None:
            query["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
        if center_id:
            await core.assert_center(user, center_id)
            query["center_id"] = center_id
        if fy and fy != "all":
            query["financial_year"] = fy
        for k, v in (("work_order_id", work_order_id), ("batch_id", batch_id),
                     ("invoice_type", invoice_type), ("milestone_type", milestone_type),
                     ("status", status)):
            if v:
                query[k] = v
        if from_date or to_date:
            rng = {}
            if from_date:
                rng["$gte"] = from_date
            if to_date:
                rng["$lte"] = to_date + "T23:59:59"
            query["created_at"] = rng
        if q:
            import re as _re
            rx = {"$regex": _re.escape(q[:60]), "$options": "i"}
            query["$or"] = [{"invoice_no": rx}, {"batch_no": rx}, {"work_order_no": rx},
                            {"center_name": rx}]
        rows = await db.invoices.find(query, {
            "_id": 0, "candidate_allocations": 0, "policy_snapshot": 0}).sort("created_at", -1).to_list(5000)
        out = []
        for r in rows:
            r["outstanding_amount"] = invoice_outstanding(r)
            r["received_amount"] = money(r.get("received_amount") or r.get("disbursed_amount"))
            ag = aging_of(r)
            r.update(ag)
            r["payment_status"] = r.get("payment_status") or (
                "fully_paid" if r["outstanding_amount"] <= 0.01 and r["received_amount"] > 0
                else ("partially_paid" if r["received_amount"] > 0 else "unpaid"))
            if payment_status and r["payment_status"] != payment_status:
                continue
            if aging and r["bucket"] != aging:
                continue
            out.append(r)
        totals = {
            "gross": money(sum(D(r.get("gross_payment")) for r in out)),
            "expected_tds": money(sum(D(r.get("expected_tds")) for r in out)),
            "net": money(sum(D(r.get("net_payable")) for r in out)),
            "received": money(sum(D(r.get("received_amount")) for r in out)),
            "actual_tds": money(sum(D(r.get("actual_tds")) for r in out)),
            "outstanding": money(sum(D(r.get("outstanding_amount")) for r in out)),
        }
        return {"rows": out, "total": len(out), "totals": totals}

    @router.get("/invoices/{iid}")
    async def income_invoice(iid: str, user: dict = Depends(read_dep)):
        inv = await db.invoices.find_one({"id": iid}, {"_id": 0})
        if not inv:
            raise HTTPException(404, "Invoice not found")
        await core.assert_center(user, inv.get("center_id"))
        inv["outstanding_amount"] = invoice_outstanding(inv)
        inv["received_amount"] = money(inv.get("received_amount") or inv.get("disbursed_amount"))
        inv.update(aging_of(inv))
        inv["receipts"] = await db.income_receipts.find(
            {"allocations.invoice_id": iid, "status": "posted"},
            {"_id": 0, "id": 1, "receipt_no": 1, "payment_date": 1, "amount": 1, "utr": 1,
             "payment_mode": 1, "allocations": 1}).to_list(200)
        inv["notes"] = await db.invoices.find({"against_invoice_id": iid}, {
            "_id": 0, "id": 1, "invoice_no": 1, "invoice_type": 1, "net_payable": 1,
            "remarks": 1, "created_at": 1}).to_list(50)
        return inv

    @router.post("/invoices/{iid}/cancel")
    async def cancel_invoice(iid: str, payload: dict = Body(...), user: dict = Depends(cfg_dep)):
        return await billing.cancel_invoice(iid, user, (payload or {}).get("reason") or "")

    @router.post("/invoices/{iid}/note", status_code=201)
    async def invoice_note(iid: str, payload: dict = Body(...), user: dict = Depends(cfg_dep)):
        return await billing.credit_note(iid, payload or {}, user)

    @router.patch("/invoices/{iid}/submission")
    async def invoice_submission(iid: str, payload: dict = Body(...), user: dict = Depends(prep_dep)):
        """Record the department submission / sanction reference on a finalized invoice."""
        inv = await db.invoices.find_one({"id": iid}, {"_id": 0})
        if not inv:
            raise HTTPException(404, "Invoice not found")
        await core.assert_center(user, inv.get("center_id"))
        stage = (payload or {}).get("stage") or "submitted"
        if stage not in ("submitted", "approved", "processing"):
            raise HTTPException(400, "stage must be submitted, approved or processing")
        now = now_iso()
        stages = inv.get("stages") or {}
        stages[stage] = {"timestamp": (payload.get("timestamp") or now), "remarks": payload.get("remarks"),
                         "completed_by_id": user["id"],
                         "completed_by_name": user.get("name") or user.get("email"), "completed": True}
        upd = {"stages": stages, "updated_at": now}
        for k in ("submission_ref", "department_approval_ref", "department_name"):
            if payload.get(k):
                upd[k] = payload[k]
        if payload.get("attachments"):
            upd["acknowledgement_attachments"] = payload["attachments"]
        await db.invoices.update_one({"id": iid}, {"$set": upd})
        await core.audit(user, f"stage_{stage}", "invoice", iid, after=upd,
                         reason=payload.get("remarks") or "")
        return await db.invoices.find_one({"id": iid}, {"_id": 0})

    # ============================================================== receipts
    @router.post("/receipts", status_code=201)
    async def create_receipt(body: ReceiptIn, user: dict = Depends(require_role(
            "admin", "super_admin", "company_admin", "accountant"))):
        payload = body.model_dump()
        payload["allocations"] = [a for a in payload["allocations"]]
        return await receipts.post(payload, user)

    @router.get("/receipts")
    async def list_receipts(fy: Optional[str] = None, center_id: Optional[str] = None,
                            status: Optional[str] = None, q: Optional[str] = None,
                            from_date: Optional[str] = None, to_date: Optional[str] = None,
                            user: dict = Depends(read_dep)):
        query: dict = {}
        ids = await core.scope_center_ids(user)
        if ids is not None:
            query["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
        if center_id:
            await core.assert_center(user, center_id)
            query["center_id"] = center_id
        if fy and fy != "all":
            query["fy"] = fy
        if status:
            query["status"] = status
        if from_date or to_date:
            rng = {}
            if from_date:
                rng["$gte"] = from_date
            if to_date:
                rng["$lte"] = to_date
            query["payment_date"] = rng
        if q:
            import re as _re
            rx = {"$regex": _re.escape(q[:60]), "$options": "i"}
            query["$or"] = [{"receipt_no": rx}, {"utr": rx}, {"allocations.invoice_no": rx}]
        rows = await db.income_receipts.find(query, {"_id": 0}).sort("payment_date", -1).to_list(3000)
        names = await core.names_for(center_ids={r.get("center_id") for r in rows})
        for r in rows:
            r["center_name"] = names["center"].get(r.get("center_id"))
        posted = [r for r in rows if r.get("status") == "posted"]
        return {"rows": rows, "total": len(rows), "totals": {
            "amount": money(sum(D(r.get("amount")) for r in posted)),
            "income_tax_tds": money(sum(D(r.get("income_tax_tds")) for r in posted)),
            "gst_tds": money(sum(D(r.get("gst_tds")) for r in posted)),
            "unallocated": money(sum(D(r.get("unallocated_amount")) for r in posted)),
        }}

    @router.post("/receipts/{rid}/reverse")
    async def reverse_receipt(rid: str, payload: dict = Body(...), user: dict = Depends(require_role(
            "admin", "super_admin", "company_admin", "accountant"))):
        return await receipts.reverse(rid, user, (payload or {}).get("reason") or "")

    @router.get("/outstanding")
    async def outstanding(fy: Optional[str] = None, center_id: Optional[str] = None,
                          work_order_id: Optional[str] = None, bucket: Optional[str] = None,
                          user: dict = Depends(read_dep)):
        return await analytics.outstanding(user, fy, center_id, work_order_id, bucket)

    @router.post("/invoices/{iid}/followup")
    async def add_followup(iid: str, payload: dict = Body(...), user: dict = Depends(prep_dep)):
        inv = await db.invoices.find_one({"id": iid}, {"_id": 0, "center_id": 1})
        if not inv:
            raise HTTPException(404, "Invoice not found")
        await core.assert_center(user, inv.get("center_id"))
        if not (payload.get("remarks") or "").strip():
            raise HTTPException(400, "Follow-up remarks are mandatory")
        entry = {"at": now_iso(), "by": user["id"], "by_name": user.get("name") or user.get("email"),
                 "remarks": payload["remarks"], "next_followup_date": payload.get("next_followup_date") or "",
                 "attachments": payload.get("attachments") or []}
        await db.invoices.update_one({"id": iid}, {
            "$push": {"followups": entry},
            "$set": {"last_followup_at": entry["at"],
                     "next_followup_date": entry["next_followup_date"]}})
        return entry

    @router.get("/tds-receivable")
    async def tds_receivable(fy: Optional[str] = None, quarter: Optional[str] = None,
                             center_id: Optional[str] = None, status: Optional[str] = None,
                             user: dict = Depends(read_dep)):
        query: dict = {}
        ids = await core.scope_center_ids(user)
        if ids is not None:
            query["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
        if center_id:
            await core.assert_center(user, center_id)
            query["center_id"] = center_id
        if fy and fy != "all":
            query["fy"] = fy
        if quarter:
            query["quarter"] = quarter
        if status:
            query["form_26as_status"] = status
        rows = await db.tds_receivable.find(query, {"_id": 0}).sort("payment_date", -1).to_list(5000)
        names = await core.names_for(center_ids={r.get("center_id") for r in rows})
        for r in rows:
            r["center_name"] = names["center"].get(r.get("center_id"))
        return {"rows": rows, "total": len(rows), "totals": {
            "expected": money(sum(D(r.get("expected_tds")) for r in rows)),
            "actual": money(sum(D(r.get("actual_tds")) for r in rows)),
            "gst_tds": money(sum(D(r.get("gst_tds")) for r in rows)),
            "difference": money(sum(D(r.get("difference")) for r in rows)),
            "reconciled": money(sum(D(r.get("actual_tds")) for r in rows
                                    if r.get("form_26as_status") == "reconciled")),
        }}

    @router.patch("/tds-receivable/{tid}")
    async def reconcile_tds(tid: str, payload: dict = Body(...), user: dict = Depends(require_role(
            "admin", "super_admin", "company_admin", "accountant"))):
        row = await db.tds_receivable.find_one({"id": tid}, {"_id": 0})
        if not row:
            raise HTTPException(404, "TDS entry not found")
        await core.assert_center(user, row.get("center_id"))
        upd = {k: v for k, v in (payload or {}).items() if k in (
            "form_16a_received", "form_16a_attachments", "form_26as_status", "deductor_tan",
            "remarks", "reconciliation_date")}
        if not upd:
            raise HTTPException(400, "Nothing to update")
        if upd.get("form_26as_status") not in (None, "pending", "reconciled", "mismatch"):
            raise HTTPException(400, "form_26as_status must be pending, reconciled or mismatch")
        upd["updated_at"] = now_iso()
        upd["updated_by"] = user["id"]
        await db.tds_receivable.update_one({"id": tid}, {"$set": upd})
        await core.audit(user, "reconcile", "tds_receivable", tid, before=row, after=upd,
                         reason=upd.get("remarks") or "")
        return await db.tds_receivable.find_one({"id": tid}, {"_id": 0})

    # ============================================================= recovery
    @router.get("/recovery")
    async def recovery_register(fy: Optional[str] = None, center_id: Optional[str] = None,
                                work_order_id: Optional[str] = None, status: Optional[str] = None,
                                user: dict = Depends(read_dep)):
        query: dict = {}
        ids = await core.scope_center_ids(user)
        if ids is not None:
            query["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
        if center_id:
            await core.assert_center(user, center_id)
            query["center_id"] = center_id
        if fy and fy != "all":
            query["fy"] = fy
        if work_order_id:
            query["work_order_id"] = work_order_id
        if status:
            query["status"] = status
        rows = await db.recovery_ledger.find(query, {"_id": 0}).sort("created_at", -1).to_list(5000)
        names = await core.names_for(center_ids={r.get("center_id") for r in rows})
        for r in rows:
            r["center_name"] = names["center"].get(r.get("center_id"))
        return {"rows": rows, "total": len(rows), "totals": {
            "amount": money(sum(D(r.get("amount")) for r in rows)),
            "recovered": money(sum(D(r.get("recovered_amount")) for r in rows)),
            "carry_forward": money(sum(D(r.get("carry_forward")) for r in rows)),
        }}

    @router.post("/recovery/{rid}/reverse")
    async def reverse_recovery(rid: str, payload: dict = Body(...), user: dict = Depends(cfg_dep)):
        """Authorised recovery reversal after an approved reassessment pass."""
        row = await db.recovery_ledger.find_one({"id": rid}, {"_id": 0})
        if not row:
            raise HTTPException(404, "Recovery entry not found")
        await core.assert_center(user, row.get("center_id"))
        if row.get("status") == "reversed":
            raise HTTPException(400, "This recovery is already reversed")
        reason = (payload or {}).get("reason") or ""
        if not reason.strip():
            raise HTTPException(400, "A reversal reason is mandatory")
        now = now_iso()
        await db.recovery_ledger.update_one({"id": rid}, {"$set": {
            "status": "reversed", "reversed_at": now, "reversed_by": user["id"],
            "reversed_by_name": user.get("name") or user.get("email"), "reversal_reason": reason}})
        await db.candidate_billing_ledger.update_one(
            {"candidate_id": row["candidate_id"], "work_order_id": row["work_order_id"]},
            {"$set": {"recovery_status": "reversed", "recovery_amount": 0.0, "updated_at": now}})
        await core.audit(user, "reverse", "recovery", rid, before=row, reason=reason)
        return await db.recovery_ledger.find_one({"id": rid}, {"_id": 0})

    # ============================================================ dashboards
    @router.get("/dashboard")
    async def dashboard(fy: Optional[str] = None, company_id: Optional[str] = None,
                        project_id: Optional[str] = None, center_id: Optional[str] = None,
                        work_order_id: Optional[str] = None, from_date: Optional[str] = None,
                        to_date: Optional[str] = None, user: dict = Depends(read_dep)):
        return await analytics.dashboard(user, fy=fy, company_id=company_id, project_id=project_id,
                                         center_id=center_id, work_order_id=work_order_id,
                                         from_date=from_date, to_date=to_date)

    @router.get("/profitability")
    async def profitability(fy: Optional[str] = None, level: str = "work_order",
                            center_id: Optional[str] = None, project_id: Optional[str] = None,
                            user: dict = Depends(read_dep)):
        return await analytics.profitability(user, fy=fy, level=level, center_id=center_id,
                                             project_id=project_id)

    @router.get("/filters")
    async def filters(user: dict = Depends(read_dep)):
        ids = await core.scope_center_ids(user)
        cq = {} if ids is None else {"id": {"$in": sorted(ids)} if ids else "__none__"}
        centers = await db.centers.find(cq, {"_id": 0, "id": 1, "name": 1, "district": 1,
                                             "state": 1, "project_id": 1, "company_id": 1}).to_list(3000)
        wq = await core.visible_wo_query(user)
        wos = await db.work_orders.find(wq, {"_id": 0, "id": 1, "wo_number": 1, "fy": 1,
                                             "center_id": 1, "project_id": 1}).to_list(3000)
        own = user.get("company_id") if user.get("role") == "company_admin" else None
        projects = await db.projects.find({"company_id": own} if own else {},
                                          {"_id": 0, "id": 1, "name": 1}).to_list(1000)
        companies = await db.companies.find({"id": own} if own else {},
                                            {"_id": 0, "id": 1, "name": 1}).to_list(1000)
        banks = await db.bank_accounts.find({}, {"_id": 0, "id": 1, "account_name": 1,
                                                 "bank_name": 1, "account_no": 1}).to_list(200)
        return {"centers": centers, "work_orders": wos, "projects": projects,
                "companies": companies, "bank_accounts": banks,
                "fy_options": d["fy_options"](), "current_fy": d["current_fy"]()}

    # ============================================================== reports
    @router.get("/reports/{key}.csv")
    async def report_csv(key: str, fy: Optional[str] = None, center_id: Optional[str] = None,
                         work_order_id: Optional[str] = None, batch_id: Optional[str] = None,
                         month: Optional[str] = None, user: dict = Depends(read_dep)):
        rows, headers, name = await analytics.report(user, key, fy=fy, center_id=center_id,
                                                     work_order_id=work_order_id,
                                                     batch_id=batch_id, month=month)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([f"Mashara Finance — {name}"])
        w.writerow([f"Financial Year: {fy or 'All'}", f"Generated: {today_ist()}",
                    f"By: {user.get('name') or user.get('email')}"])
        w.writerow([])
        w.writerow([h["label"] for h in headers])
        for r in rows:
            w.writerow([r.get(h["key"], "") for h in headers])
        await core.audit(user, "export", "report", key, after={"rows": len(rows), "fy": fy})
        return Response(content=buf.getvalue(), media_type="text/csv", headers={
            "Content-Disposition": f'attachment; filename="{key}_{(fy or "all")}.csv"'})

    @router.get("/reports")
    async def report_catalog(_: dict = Depends(read_dep)):
        return {"rows": analytics.catalog()}

    @router.get("/audit")
    async def audit_log(module: Optional[str] = None, record_id: Optional[str] = None,
                        limit: int = Query(200, le=2000),
                        user: dict = Depends(require_role("admin", "super_admin", "company_admin", "accountant"))):
        q = {}
        if module:
            q["module"] = module
        if record_id:
            q["record_id"] = record_id
        rows = await db.income_audit.find(q, {"_id": 0}).sort("at", -1).to_list(limit)
        return {"rows": rows, "total": len(rows)}

    # ============================================================= migration
    @router.get("/migration/preview")
    async def migration_preview(fy: Optional[str] = None, center_id: Optional[str] = None,
                                work_order_id: Optional[str] = None, batch_id: Optional[str] = None,
                                user: dict = Depends(cfg_dep)):
        return await migration.preview(user, fy=fy, center_id=center_id,
                                       work_order_id=work_order_id, batch_id=batch_id)

    @router.post("/migration/run")
    async def migration_run(payload: dict = Body(...), user: dict = Depends(cfg_dep)):
        return await migration.run(user, payload.get("keys") or [], payload.get("reason") or "")

    @router.get("/migration/exceptions")
    async def migration_exceptions(fy: Optional[str] = None, center_id: Optional[str] = None,
                                   user: dict = Depends(cfg_dep)):
        return await migration.exceptions(user, fy=fy, center_id=center_id)

    @router.get("/migration/exceptions.csv")
    async def migration_exceptions_csv(fy: Optional[str] = None, center_id: Optional[str] = None,
                                       user: dict = Depends(cfg_dep)):
        data = await migration.exceptions(user, fy=fy, center_id=center_id)
        headers = [("batch_name", "Batch"), ("center_name", "Center"), ("work_order_no", "Work Order"),
                   ("fy", "FY"), ("milestone", "Milestone"), ("legacy_amount", "Legacy Amount"),
                   ("received_amount", "Received"), ("expected_amount", "Configured Amount"),
                   ("variance", "Variance"), ("candidates", "Candidates"), ("status", "Status"),
                   ("reason_text", "Verification Required Because")]
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Mashara Finance — Historical Billing Migration Exceptions"])
        w.writerow([f"Financial Year: {fy or 'All'}", f"Generated: {today_ist()}",
                    f"By: {user.get('name') or user.get('email')}"])
        w.writerow([])
        w.writerow([h[1] for h in headers])
        for r in data["rows"]:
            w.writerow([r.get(h[0], "") for h in headers])
        await core.audit(user, "export", "migration", "exceptions", after={"rows": data["total"]})
        return Response(content=buf.getvalue(), media_type="text/csv", headers={
            "Content-Disposition": 'attachment; filename="migration_exceptions.csv"'})

    async def startup():
        await ensure_indexes(db)
        await ensure_migration_indexes(db)

    return {"router": router, "startup": startup, "core": core, "billing": billing,
            "fooding": fooding, "ledger": ledger, "receipts": receipts, "migration": migration}
