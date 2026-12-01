"""Shared primitives for Income & Billing: decimal-safe money, the Work Order
billing policy (with version history) and the audit trail."""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

IST = timezone(timedelta(hours=5, minutes=30))
CENT = Decimal("0.01")

# Billing components. Every amount in the system belongs to exactly one.
COMPONENTS = ("training", "uniform", "assessment", "fooding", "residential", "other")
MILESTONES = ("1st", "2nd", "3rd", "supplementary")
# Candidate-level claim keys — one claim per candidate per key, ever.
CLAIM_KEYS = ("m1", "m2", "m3", "uniform", "assessment")

POLICY_CONFIG_ROLES = ("admin", "super_admin", "company_admin", "accountant")
BILLING_PREPARE_ROLES = ("admin", "super_admin", "company_admin", "accountant", "manager",
                         "senior_manager", "center_manager", "hr")
BILLING_READ_ROLES = BILLING_PREPARE_ROLES + ("partner", "reporting_authority")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def today_ist() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d")


def D(v) -> Decimal:
    try:
        return Decimal(str(v if v not in (None, "") else 0))
    except Exception:  # noqa: BLE001
        return Decimal("0")


def money(v) -> float:
    """Round half-up to paise — the single rounding policy for the module."""
    return float(D(v).quantize(CENT, rounding=ROUND_HALF_UP))


def pct_of(amount, percent) -> float:
    return money(D(amount) * D(percent) / Decimal("100"))


# --------------------------------------------------------------- policy model
class BillingPolicyIn(BaseModel):
    """Billing configuration for one Work Order (optionally narrowed to a job
    role / centre). Every rate and condition used by the engine lives here —
    nothing is hard-coded."""
    model_config = ConfigDict(extra="ignore")
    work_order_id: str
    job_role: Optional[str] = ""          # blank = applies to the whole Work Order
    center_id: Optional[str] = None       # blank = every centre on the Work Order
    effective_from: Optional[str] = ""    # YYYY-MM-DD; blank = WO issue date / today

    # --- training ---
    training_method: str = "hours_rate"   # hours_rate | fixed_per_candidate
    fixed_rate_per_candidate: float = Field(default=0, ge=0)
    training_hours_override: float = Field(default=0, ge=0)
    training_rate_override: float = Field(default=0, ge=0)
    milestone_1_pct: float = Field(default=30, ge=0, le=100)
    milestone_2_pct: float = Field(default=40, ge=0, le=100)
    milestone_3_pct: float = Field(default=30, ge=0, le=100)

    # --- eligibility ---
    min_assessment_attendance_pct: float = Field(default=75, ge=0, le=100)
    min_training_completion_pct: float = Field(default=0, ge=0, le=100)
    m1_requires: str = "enrollment"       # enrollment | training_started | attendance_min
    m1_min_attendance_pct: float = Field(default=0, ge=0, le=100)
    placement_verification_required: bool = True
    placement_retention_months: int = Field(default=0, ge=0, le=12)
    min_placement_pct: float = Field(default=0, ge=0, le=100)
    milestone_conditions: dict = Field(default_factory=dict)

    # --- recovery ---
    supplementary_allowed: bool = True
    recovery_applicable: bool = True
    recovery_stage: str = "2nd"           # 2nd | 3rd
    recovery_percent: float = Field(default=100, ge=0, le=100)
    recovery_mode: str = "billed"         # billed | paid_only
    recovery_statuses: List[str] = Field(default_factory=lambda: ["failed"])

    # --- uniform ---
    uniform_enabled: bool = False
    uniform_rate: float = Field(default=0, ge=0)
    uniform_eligibility: str = "all_enrolled"   # all_enrolled | all_assessed | passed
    uniform_milestone: str = "1st"              # billed with this milestone

    # --- assessment fee ---
    assessment_enabled: bool = False
    assessment_fee: float = Field(default=0, ge=0)
    assessment_eligibility: str = "all_assessed"  # all_assessed | passed | all_enrolled
    assessment_milestone: str = "2nd"

    # --- fooding / residential ---
    fooding_enabled: bool = False
    fooding_rate_per_day: float = Field(default=0, ge=0)
    residential_enabled: bool = False
    residential_rate_per_day: float = Field(default=0, ge=0)
    max_approved_mandays: int = Field(default=0, ge=0)
    bill_holidays: bool = False
    bill_weekly_off: bool = False
    allow_overlap_fooding_residential: bool = False

    # --- tax ---
    gst_applicable: bool = False
    gst_rate: float = Field(default=0, ge=0, le=100)
    tds_training: float = Field(default=2, ge=0, le=100)
    tds_uniform: float = Field(default=0, ge=0, le=100)
    tds_assessment: float = Field(default=0, ge=0, le=100)
    tds_fooding: float = Field(default=0, ge=0, le=100)
    tds_residential: float = Field(default=0, ge=0, le=100)
    tds_other: float = Field(default=0, ge=0, le=100)
    tds_base_after_recovery: bool = True
    tds_base_includes_gst: bool = False
    gst_tds_rate: float = Field(default=0, ge=0, le=100)

    # --- receivable terms ---
    payment_due_days: int = Field(default=30, ge=0, le=365)
    department_name: Optional[str] = ""
    notes: Optional[str] = ""
    active: bool = True


def validate_policy(p: dict) -> None:
    total = money(D(p.get("milestone_1_pct")) + D(p.get("milestone_2_pct")) + D(p.get("milestone_3_pct")))
    if abs(total - 100.0) > 0.01:
        raise HTTPException(400, f"Milestone percentages must total 100% (currently {total:g}%)")
    if p.get("training_method") == "fixed_per_candidate" and not float(p.get("fixed_rate_per_candidate") or 0):
        raise HTTPException(400, "Fixed Rate Per Candidate is required when the billing method is a fixed rate")
    if p.get("uniform_enabled") and not float(p.get("uniform_rate") or 0):
        raise HTTPException(400, "Uniform Rate Per Candidate is required when uniform billing is enabled")
    if p.get("assessment_enabled") and not float(p.get("assessment_fee") or 0):
        raise HTTPException(400, "Assessment Fee Per Candidate is required when assessment billing is enabled")
    if p.get("fooding_enabled") and not float(p.get("fooding_rate_per_day") or 0):
        raise HTTPException(400, "Fooding Rate Per Candidate Per Day is required when fooding billing is enabled")
    if p.get("residential_enabled") and not float(p.get("residential_rate_per_day") or 0):
        raise HTTPException(400, "Residential Rate Per Candidate Per Day is required when residential billing is enabled")
    if p.get("gst_applicable") and not float(p.get("gst_rate") or 0):
        raise HTTPException(400, "GST Rate is required when GST is applicable")


def policy_defaults_from_wo(wo: dict) -> dict:
    """Seed a policy from the Work Order's own course grid so the first open of
    the Billing Configuration screen is already populated."""
    courses = wo.get("courses") or []
    first = courses[0] if courses else {}
    hours = float(first.get("course_hours") or 0)
    rate = float(first.get("cost_per_hour") or 0)
    uniform = max([float(c.get("uniform_cost") or 0) for c in courses] or [0])
    board = float(first.get("boarding_per_day") or 0)
    days = float(first.get("boarding_days") or 0)
    return {
        "training_hours_override": hours,
        "training_rate_override": rate,
        "uniform_enabled": uniform > 0,
        "uniform_rate": uniform,
        "fooding_enabled": board > 0,
        "fooding_rate_per_day": board,
        "max_approved_mandays": int(days * int(wo.get("total_beneficiaries") or 0)) if days else 0,
        "effective_from": wo.get("issue_date") or today_ist(),
        "department_name": wo.get("scheme") or "",
    }


def tds_rate_for(policy: dict, component: str) -> float:
    return float(policy.get(f"tds_{component}") if f"tds_{component}" in policy else policy.get("tds_other") or 0)


def milestone_pct(policy: dict, milestone: str) -> float:
    return float(policy.get({"1st": "milestone_1_pct", "2nd": "milestone_2_pct",
                             "3rd": "milestone_3_pct"}.get(milestone, "milestone_3_pct")) or 0)


class Core:
    """Thin service object shared by every income router."""

    def __init__(self, d: dict):
        self.d = d
        self.db = d["db"]

    # ---------------------------------------------------------------- scope
    async def scope_center_ids(self, user: dict):
        await self.d["enrich_user"](user)
        ids = self.d["scoped_center_ids"](user)
        return None if ids is None else set(ids)

    async def assert_center(self, user: dict, center_id):
        await self.d["assert_center_access"](user, center_id)

    async def visible_wo_query(self, user: dict, extra: Optional[dict] = None) -> dict:
        ids = await self.scope_center_ids(user)
        q: dict = dict(extra or {})
        if ids is not None:
            q["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
        return q

    # ---------------------------------------------------------------- audit
    async def audit(self, user: dict, action: str, module: str, record_id: str,
                    before=None, after=None, reason: str = "", approval_ref: str = ""):
        await self.db.income_audit.insert_one({
            "id": str(uuid.uuid4()),
            "user_id": (user or {}).get("id"), "user_name": (user or {}).get("name") or (user or {}).get("email"),
            "company_id": (user or {}).get("company_id"),
            "action": action, "module": module, "record_id": record_id,
            "before": self.d["json_safe"](before) if before is not None else None,
            "after": self.d["json_safe"](after) if after is not None else None,
            "reason": reason, "approval_ref": approval_ref, "at": now_iso(),
        })

    # --------------------------------------------------------------- policy
    async def get_work_order(self, wid: str, user: dict) -> dict:
        wo = await self.db.work_orders.find_one({"id": wid}, {"_id": 0})
        if not wo:
            raise HTTPException(404, "Work Order not found")
        await self.assert_center(user, wo.get("center_id"))
        return wo

    async def effective_policy(self, wo_id: str, job_role: str = "", center_id: str = None,
                               on_date: str = None) -> Optional[dict]:
        """Most specific ACTIVE policy for a Work Order as of a date.
        Specificity: job role + centre > job role > centre > work order."""
        on_date = on_date or today_ist()
        rows = await self.db.wo_billing_policies.find(
            {"work_order_id": wo_id, "active": True}, {"_id": 0}).to_list(200)
        rows = [r for r in rows if (r.get("effective_from") or "0000-00-00") <= on_date]
        if not rows:
            return None

        def rank(r):
            jr = (r.get("job_role") or "").strip().lower()
            want = (job_role or "").strip().lower()
            score = 0
            if jr and jr == want:
                score += 2
            elif jr:
                return -1
            if r.get("center_id") and r.get("center_id") == center_id:
                score += 1
            elif r.get("center_id"):
                return -1
            return score

        ranked = [(rank(r), r.get("effective_from") or "", r.get("version") or 0, r) for r in rows]
        ranked = [t for t in ranked if t[0] >= 0]
        if not ranked:
            return None
        ranked.sort(key=lambda t: (t[0], t[1], t[2]))
        return ranked[-1][3]

    async def require_policy(self, wo_id: str, job_role: str = "", center_id: str = None,
                             on_date: str = None) -> dict:
        p = await self.effective_policy(wo_id, job_role, center_id, on_date)
        if not p:
            raise HTTPException(400, "No billing configuration found for this Work Order. "
                                     "Open Work Order Billing Configuration and save one first.")
        return p

    async def save_policy(self, body: dict, user: dict, wo: dict) -> dict:
        """Create or supersede a policy. Each save stores an immutable version
        snapshot so finalized invoices keep the rates they were billed at."""
        validate_policy(body)
        key = {"work_order_id": body["work_order_id"],
               "job_role": (body.get("job_role") or "").strip(),
               "center_id": body.get("center_id") or None}
        existing = await self.db.wo_billing_policies.find_one(key, {"_id": 0})
        now = now_iso()
        if existing:
            version = int(existing.get("version") or 1) + 1
            doc = {**existing, **body, **key, "version": version,
                   "updated_at": now, "updated_by": user["id"],
                   "updated_by_name": user.get("name") or user.get("email")}
        else:
            version = 1
            doc = {**body, **key, "id": str(uuid.uuid4()), "version": 1,
                   "company_id": wo.get("company_id"), "project_id": wo.get("project_id"),
                   "fy": wo.get("fy"), "work_order_no": wo.get("wo_number"),
                   "created_at": now, "created_by": user["id"],
                   "created_by_name": user.get("name") or user.get("email"),
                   "updated_at": now, "updated_by": user["id"]}
        doc.setdefault("company_id", wo.get("company_id"))
        doc.setdefault("project_id", wo.get("project_id"))
        doc["work_order_no"] = wo.get("wo_number")
        doc["fy"] = wo.get("fy")
        doc.pop("_id", None)
        if not (doc.get("effective_from") or "").strip():
            doc["effective_from"] = today_ist()
        await self.db.wo_billing_policies.update_one(key, {"$set": doc}, upsert=True)
        snap = {k: v for k, v in doc.items() if k != "id"}
        await self.db.wo_billing_policy_versions.insert_one({
            "id": str(uuid.uuid4()), "policy_id": doc["id"], "version": version,
            "work_order_id": doc["work_order_id"], "snapshot": self.d["json_safe"](snap),
            "saved_at": now, "saved_by": user["id"],
            "saved_by_name": user.get("name") or user.get("email"),
        })
        await self.audit(user, "save" if existing else "create", "billing_policy", doc["id"],
                         before=existing, after=doc, reason=body.get("notes") or "")
        return doc

    # -------------------------------------------------------------- numbering
    async def next_invoice_no(self, company_id: Optional[str], fy: Optional[str]) -> str:
        code = "MFIN"
        if company_id:
            c = await self.db.companies.find_one({"id": company_id}, {"_id": 0, "company_code": 1, "name": 1})
            code = (c or {}).get("company_code") or ((c or {}).get("name") or "MFIN")[:4].upper()
        fy_part = (fy or "").replace("-", "") or datetime.now(IST).strftime("%Y")
        key = f"{code}/{fy_part}"
        row = await self.db.income_invoice_counters.find_one_and_update(
            {"id": key}, {"$inc": {"seq": 1}}, upsert=True, return_document=True)
        seq = int((row or {}).get("seq") or 1)
        return f"{code}/{fy_part}/{seq:04d}"

    # ------------------------------------------------------------ enrichment
    async def names_for(self, *, company_ids=(), center_ids=(), project_ids=(), wo_ids=()) -> dict:
        out = {"company": {}, "center": {}, "project": {}, "wo": {}}
        if company_ids:
            async for r in self.db.companies.find({"id": {"$in": list(company_ids)}}, {"_id": 0, "id": 1, "name": 1}):
                out["company"][r["id"]] = r.get("name")
        if center_ids:
            async for r in self.db.centers.find({"id": {"$in": list(center_ids)}}, {"_id": 0, "id": 1, "name": 1, "district": 1}):
                out["center"][r["id"]] = r.get("name")
        if project_ids:
            async for r in self.db.projects.find({"id": {"$in": list(project_ids)}}, {"_id": 0, "id": 1, "name": 1}):
                out["project"][r["id"]] = r.get("name")
        if wo_ids:
            async for r in self.db.work_orders.find({"id": {"$in": list(wo_ids)}}, {"_id": 0, "id": 1, "wo_number": 1}):
                out["wo"][r["id"]] = r.get("wo_number")
        return out


async def ensure_indexes(db) -> None:
    async def safe(coll, keys, **kw):
        try:
            await db[coll].create_index(keys, **kw)
        except Exception:  # noqa: BLE001
            pass

    await safe("wo_billing_policies", [("work_order_id", 1), ("job_role", 1), ("center_id", 1)], unique=True)
    await safe("wo_billing_policy_versions", [("work_order_id", 1), ("version", -1)])
    await safe("candidate_billing_ledger", [("candidate_id", 1), ("work_order_id", 1)], unique=True)
    await safe("candidate_billing_ledger", [("batch_id", 1)])
    await safe("candidate_billing_ledger", [("center_id", 1), ("fy", 1)])
    # One claim per candidate per billing key — the hard duplicate-billing guard.
    await safe("candidate_billing_claims", [("candidate_id", 1), ("claim_key", 1)], unique=True)
    await safe("candidate_billing_claims", [("invoice_id", 1)])
    await safe("manday_claims", [("candidate_id", 1), ("date", 1), ("component", 1)], unique=True)
    await safe("manday_claims", [("bill_id", 1)])
    await safe("billing_drafts", [("work_order_id", 1), ("status", 1)])
    await safe("billing_drafts", [("batch_id", 1), ("billing_type", 1), ("milestone_type", 1)])
    await safe("billing_drafts", [("current_level", 1)])
    await safe("recovery_ledger", [("candidate_id", 1), ("milestone", 1)], unique=True)
    await safe("recovery_ledger", [("work_order_id", 1), ("status", 1)])
    await safe("income_receipts", [("receipt_no", 1)], unique=True)
    await safe("income_receipts", [("company_id", 1), ("payment_date", -1)])
    await safe("income_audit", [("record_id", 1), ("at", -1)])
    await safe("income_audit", [("module", 1), ("at", -1)])
    await safe("tds_receivable", [("invoice_id", 1), ("receipt_id", 1)])
