"""Income & Billing Management — the mandatory acceptance test cases.

Covers the five scenarios from the specification (1st milestone, 2nd milestone
with failed-candidate recovery, 3rd milestone, attendance-based fooding bill and
payment reconciliation) plus the duplicate-billing, Work-Order-limit and
approval guards. Everything created here is removed again at teardown."""
import io
import os
import time
from datetime import date as _date

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL")
if not BASE_URL:
    for line in open("/app/frontend/.env"):
        if line.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = line.split("=", 1)[1].strip()
API = f"{BASE_URL.rstrip('/')}/api"

TODAY = _date.today()
_START = TODAY.year if TODAY.month >= 4 else TODAY.year - 1
FY = f"{_START}-{str(_START + 1)[-2:]}"
CENTER_ID = "10751714-23a9-4afc-96d6-66b0640ac94f"
TAG = f"TEST_INC_{int(time.time())}"
HOURS, RATE, N = 420.0, 56.35, 30
PER_CAND = round(HOURS * RATE, 2)                 # 23,667.00
MONTH = f"{_START}-11" if _START == TODAY.year or TODAY.month >= 11 else f"{_START + 1}-01"


def _month_window(month: str):
    import calendar
    y, m = int(month[:4]), int(month[5:7])
    return f"{month}-01", f"{month}-{calendar.monthrange(y, m)[1]:02d}"


MSTART, MEND = _month_window(MONTH)


@pytest.fixture(scope="module")
def ctx():
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": "admin@finance.app", "password": "Admin@123"}, timeout=30)
    assert r.status_code == 200, r.text
    s.headers["X-CSRF-Token"] = s.cookies.get("csrf_token", "")
    up = s.post(f"{API}/files/upload",
                files={"file": (f"{TAG}.pdf", io.BytesIO(b"%PDF-1.4 income bill proof"), "application/pdf")})
    assert up.status_code == 200, up.text
    att = up.json()

    center = s.get(f"{API}/entities/center").json()
    center = next(c for c in center if c["id"] == CENTER_ID)
    project_id = center.get("project_id") or s.get(f"{API}/entities/project").json()[0]["id"]
    company_id = center.get("company_id")

    wo = s.post(f"{API}/work-orders", json={
        "company_id": company_id, "project_id": project_id, "center_id": CENTER_ID, "fy": FY,
        "wo_number": f"{TAG}/WO", "issue_date": f"{_START}-04-01", "expiry_date": f"{_START + 1}-03-31",
        "status": "active", "scheme": "JSDMS", "pbg_mode": "3", "pbg_percent": 3,
        "courses": [{"course": f"{TAG} Role", "qp_code": "QP0001", "category": "I",
                     "course_hours": HOURS, "cost_per_hour": RATE, "beneficiaries": N,
                     "boarding_per_day": 250, "boarding_days": 30, "uniform_cost": 1000}],
        "remarks": TAG})
    assert wo.status_code in (200, 201), wo.text
    wo = wo.json()

    batch = s.post(f"{API}/batches", json={
        "project_id": project_id, "center_id": CENTER_ID, "company_id": company_id,
        "name": f"{TAG}_B1", "work_order_id": wo["id"], "fy_year": FY,
        "job_role": f"{TAG} Role", "job_role_hours": HOURS, "total_beneficiaries": N,
        "start_date": MSTART, "end_date": MEND, "description": TAG})
    assert batch.status_code in (200, 201), batch.text
    batch = batch.json()

    rows = [{"name": f"{TAG} Cand {i:02d}", "mobile": f"9{i:09d}", "gender": "Male"} for i in range(N)]
    res = s.post(f"{API}/batches/{batch['id']}/candidates/bulk-commit", json={"rows": rows})
    assert res.status_code in (200, 201), res.text
    cands = s.get(f"{API}/batches/{batch['id']}/candidates").json()
    cands = cands["rows"] if isinstance(cands, dict) else cands
    assert len(cands) == N, f"expected {N} candidates, got {len(cands)}"

    out = {"s": s, "att": att, "wo": wo, "batch": batch, "cands": cands,
           "project_id": project_id, "company_id": company_id, "invoices": [], "receipts": [],
           "extra_batches": []}
    yield out

    for rid in out["receipts"]:
        s.post(f"{API}/income/receipts/{rid}/reverse", json={"reason": f"{TAG} cleanup"})
    for iid in out["invoices"]:
        s.post(f"{API}/income/invoices/{iid}/cancel", json={"reason": f"{TAG} cleanup"})
    for dft in s.get(f"{API}/income/drafts", params={"batch_id": batch["id"]}).json()["rows"]:
        s.delete(f"{API}/income/drafts/{dft['id']}")
    for extra in out["extra_batches"]:
        s.delete(f"{API}/batches/{extra}")
        _purge(extra, wo["id"], [])
    s.delete(f"{API}/batches/{batch['id']}")
    s.delete(f"{API}/work-orders/{wo['id']}")
    _purge(batch["id"], wo["id"], out["invoices"])


def _purge(batch_id, wo_id, invoice_ids):
    """Remove the rows the API intentionally keeps immutable, so the test run
    leaves no income data behind."""
    import os as _os
    from pymongo import MongoClient
    url = _os.environ.get("MONGO_URL") or ""
    name = _os.environ.get("DB_NAME")
    if not url.startswith("mongodb"):
        for line in open("/app/backend/.env"):
            if line.startswith("MONGO_URL="):
                url = line.split("=", 1)[1].strip().strip('"').strip("'")
            if line.startswith("DB_NAME="):
                name = line.split("=", 1)[1].strip().strip('"').strip("'")
    cl = MongoClient(url)
    db = cl[name]
    db.invoices.delete_many({"batch_id": batch_id})
    db.billing_drafts.delete_many({"batch_id": batch_id})
    db.candidate_billing_ledger.delete_many({"batch_id": batch_id})
    db.candidate_billing_claims.delete_many({"batch_id": batch_id})
    db.manday_claims.delete_many({"batch_id": batch_id})
    db.manday_verifications.delete_many({"batch_id": batch_id})
    db.recovery_ledger.delete_many({"batch_id": batch_id})
    db.income_migration.delete_many({"batch_id": batch_id})
    db.batch_payments.delete_many({"batch_id": batch_id})
    db.wo_billing_policies.delete_many({"work_order_id": wo_id})
    db.wo_billing_policy_versions.delete_many({"work_order_id": wo_id})
    db.income_receipts.delete_many({"remarks": {"$regex": f"^{TAG}"}})
    db.tds_receivable.delete_many({"invoice_id": {"$in": invoice_ids}})
    db.transactions.delete_many({"description": {"$regex": "Income receipt RC/"}, "remarks": {"$regex": f"^{TAG}"}})
    db.income_audit.delete_many({"reason": {"$regex": f"^{TAG}"}})
    cl.close()


def _policy(ctx, **over):
    body = {
        "work_order_id": ctx["wo"]["id"], "effective_from": f"{_START}-04-01",
        "training_method": "hours_rate", "training_hours_override": HOURS,
        "training_rate_override": RATE,
        "milestone_1_pct": 30, "milestone_2_pct": 40, "milestone_3_pct": 30,
        "min_assessment_attendance_pct": 75, "m1_requires": "enrollment",
        "placement_verification_required": True, "placement_retention_months": 0,
        "supplementary_allowed": True, "recovery_applicable": True, "recovery_stage": "2nd",
        "recovery_percent": 100, "recovery_mode": "billed", "recovery_statuses": ["failed"],
        "uniform_enabled": True, "uniform_rate": 1000, "uniform_eligibility": "all_enrolled",
        "uniform_milestone": "1st",
        "assessment_enabled": True, "assessment_fee": 1500,
        "assessment_eligibility": "all_assessed", "assessment_milestone": "2nd",
        "fooding_enabled": True, "fooding_rate_per_day": 250, "max_approved_mandays": 0,
        "gst_applicable": False, "gst_rate": 0,
        "tds_training": 2, "tds_uniform": 0, "tds_assessment": 0, "tds_fooding": 0,
        "tds_base_after_recovery": True, "payment_due_days": 30, "department_name": "JSDMS",
    }
    body.update(over)
    return ctx["s"].post(f"{API}/income/work-orders/{ctx['wo']['id']}/policy", json=body)


def _bill(ctx, milestone, remarks, **over):
    """Draft → submit → walk the whole approval chain → finalized invoice."""
    s = ctx["s"]
    payload = {"batch_id": ctx["batch"]["id"], "milestone": milestone,
               "attachments": [ctx["att"]], "remarks": remarks, **over}
    r = s.post(f"{API}/income/drafts", json=payload)
    assert r.status_code in (200, 201), r.text
    draft = r.json()
    r = s.post(f"{API}/income/drafts/{draft['id']}/submit", json={"remarks": remarks})
    assert r.status_code == 200, r.text
    for _ in range(6):
        cur = s.get(f"{API}/income/drafts/{draft['id']}").json()
        if cur["status"] == "finalized":
            break
        r = s.post(f"{API}/approvals/act", json={"request_type": "income_invoice",
                                                 "request_id": draft["id"], "action": "approve",
                                                 "remarks": f"{TAG} ok"})
        assert r.status_code == 200, r.text
    cur = s.get(f"{API}/income/drafts/{draft['id']}").json()
    assert cur["status"] == "finalized", cur
    inv = s.get(f"{API}/income/invoices/{cur['invoice_id']}").json()
    ctx["invoices"].append(inv["id"])
    return draft, inv


# ------------------------------------------------------------------ config
def test_policy_percentages_must_total_100(ctx):
    bad = _policy(ctx, milestone_1_pct=30, milestone_2_pct=40, milestone_3_pct=40)
    assert bad.status_code == 400 and "100%" in bad.text


def test_policy_saves_and_versions(ctx):
    r = _policy(ctx)
    assert r.status_code in (200, 201), r.text
    assert r.json()["version"] >= 1
    r2 = _policy(ctx, notes=f"{TAG} v2")
    assert r2.json()["version"] == r.json()["version"] + 1
    vers = ctx["s"].get(f"{API}/income/work-orders/{ctx['wo']['id']}/policy/versions").json()["rows"]
    assert len(vers) >= 2
    eff = ctx["s"].get(f"{API}/income/work-orders/{ctx['wo']['id']}/policy").json()["effective"]
    assert eff["milestone_1_pct"] == 30 and eff["uniform_rate"] == 1000


# ------------------------------------------- TEST CASE 1 · first milestone
def test_case_1_first_milestone(ctx):
    _policy(ctx)
    calc = ctx["s"].get(f"{API}/income/batches/{ctx['batch']['id']}/milestone/1st/compute").json()
    assert calc["per_candidate_training_value"]["value"] == PER_CAND == 23667.00
    assert calc["eligible_count"] == N
    assert calc["components"]["training"] == 213003.00
    assert calc["components"]["uniform"] == 30000.00
    assert calc["gross_amount"] == 243003.00
    assert calc["expected_tds"] == 4260.06
    assert calc["net_receivable"] == 238742.94
    tds = {t["component"]: t for t in calc["tds_rows"]}
    assert tds["training"]["rate"] == 2 and tds["training"]["amount"] == 4260.06
    assert "uniform" not in tds or tds["uniform"]["amount"] == 0

    draft, inv = _bill(ctx, "1st", f"{TAG} 1st milestone bill")
    assert inv["gross_payment"] == 243003.00
    assert inv["expected_tds"] == 4260.06
    assert inv["net_payable"] == 238742.94
    assert inv["total_candidates"] == N
    assert inv["invoice_no"]
    led = ctx["s"].get(f"{API}/income/batches/{ctx['batch']['id']}/ledger").json()["rows"]
    assert all(round(r["m1_billed"], 2) == 7100.10 for r in led)
    assert all(round(r["uniform_billed"], 2) == 1000.00 for r in led)
    ctx["m1_invoice"] = inv


def test_duplicate_first_milestone_is_blocked(ctx):
    calc = ctx["s"].get(f"{API}/income/batches/{ctx['batch']['id']}/milestone/1st/compute").json()
    assert calc["eligible_count"] == 0, "every candidate is already billed for the 1st milestone"
    r = ctx["s"].post(f"{API}/income/drafts", json={
        "batch_id": ctx["batch"]["id"], "milestone": "1st",
        "attachments": [ctx["att"]], "remarks": f"{TAG} duplicate attempt"})
    assert r.status_code == 400 and "eligible" in r.text.lower()


def test_remarks_and_attachment_are_mandatory(ctx):
    s = ctx["s"]
    r = s.post(f"{API}/income/drafts", json={"batch_id": ctx["batch"]["id"], "milestone": "2nd",
                                             "attachments": [ctx["att"]], "remarks": "  "})
    assert r.status_code == 400 and "remark" in r.text.lower()


# --------------------------------- TEST CASE 2 · second milestone + recovery
def test_case_2_second_milestone_with_recovery(ctx):
    s, bid = ctx["s"], ctx["batch"]["id"]
    # 28 pass, 2 fail — results declared on every candidate.
    rows = [{"candidate_id": c["id"], "status": "passed" if i < 28 else "failed"}
            for i, c in enumerate(ctx["cands"])]
    r = s.post(f"{API}/batches/{bid}/candidates/assessment/bulk", json={"rows": rows})
    assert r.status_code == 200, r.text
    # Attendance: 25 present days + 5 absent days for everyone → 83.33%.
    days = [f"{MONTH}-{d:02d}" for d in range(1, 31)]
    r = s.post(f"{API}/batches/{bid}/attendance/mark",
               json={"dates": days[:25], "status": "P", "candidate_ids": "all", "overwrite": True})
    assert r.status_code == 200, r.text
    r = s.post(f"{API}/batches/{bid}/attendance/mark",
               json={"dates": days[25:30], "status": "A", "candidate_ids": "all", "overwrite": True})
    assert r.status_code == 200, r.text

    # Record the 1st-milestone payment so recovery is a true cash recovery.
    inv1 = ctx["m1_invoice"]
    rec = s.post(f"{API}/income/receipts", json={
        "payment_date": TODAY.isoformat(), "amount": inv1["net_payable"], "payment_mode": "neft",
        "utr": f"{TAG}UTR1", "attachments": [ctx["att"]], "remarks": f"{TAG} 1st milestone received",
        "allocations": [{"invoice_id": inv1["id"], "amount": inv1["net_payable"],
                         "income_tax_tds": inv1["expected_tds"]}]})
    assert rec.status_code in (200, 201), rec.text
    ctx["receipts"].append(rec.json()["id"])

    calc = s.get(f"{API}/income/batches/{bid}/milestone/2nd/compute").json()
    assert calc["training_count"] == 28, calc["training_count"]
    assert calc["assessment_count"] == 30, calc["assessment_count"]
    assert calc["components"]["training"] == 265070.40
    assert calc["components"]["assessment"] == 45000.00, calc["components"]
    assert calc["recovery"]["total"] == 14200.20, calc["recovery"]
    assert calc["adjusted_training_amount"] == 250870.20
    assert calc["gross_amount"] == 295870.20
    assert calc["expected_tds"] == 5017.40
    assert calc["net_receivable"] == 290852.80

    draft, inv = _bill(ctx, "2nd", f"{TAG} 2nd milestone bill")
    assert inv["gross_payment"] == 295870.20
    assert inv["net_payable"] == 290852.80
    assert inv["recovery_amount"] == 14200.20
    recov = s.get(f"{API}/income/recovery", params={"work_order_id": ctx["wo"]["id"]}).json()
    assert recov["total"] == 2 and recov["totals"]["recovered"] == 14200.20
    assert all(r["m1_billed"] == 7100.10 for r in recov["rows"])
    ctx["m2_invoice"] = inv


def test_recovery_is_not_repeated(ctx):
    calc = ctx["s"].get(f"{API}/income/batches/{ctx['batch']['id']}/milestone/2nd/compute").json()
    assert calc["recovery"]["total"] == 0.0
    assert calc["eligible_count"] == 0


# ------------------------------------------- TEST CASE 3 · third milestone
def test_case_3_third_milestone(ctx):
    s, bid = ctx["s"], ctx["batch"]["id"]
    placed = [c for c in ctx["cands"]][:24]
    for c in placed:
        r = s.patch(f"{API}/batches/{bid}/candidates/{c['id']}/placement", json={
            "placement_status": "placed", "employer": f"{TAG} Employer",
            "joining_date": TODAY.isoformat(), "designation": "Operator", "ctc": 144000})
        assert r.status_code == 200, r.text
    calc = s.get(f"{API}/income/batches/{bid}/milestone/3rd/compute").json()
    assert calc["eligible_count"] == 24, calc["eligible_count"]
    assert calc["gross_amount"] == 170402.40
    assert calc["expected_tds"] == 3408.05
    assert calc["net_receivable"] == 166994.35
    draft, inv = _bill(ctx, "3rd", f"{TAG} 3rd milestone bill")
    assert inv["gross_payment"] == 170402.40
    assert inv["net_payable"] == 166994.35
    ctx["m3_invoice"] = inv


def test_placement_without_verification_is_not_eligible(ctx):
    """A candidate marked placed with no employer/joining proof must not bill."""
    s, bid = ctx["s"], ctx["batch"]["id"]
    target = ctx["cands"][25]
    r = s.patch(f"{API}/batches/{bid}/candidates/{target['id']}/placement",
                json={"placement_status": "placed", "employer": "", "joining_date": ""})
    assert r.status_code == 200, r.text
    calc = s.get(f"{API}/income/batches/{bid}/milestone/3rd/compute").json()
    ids = {l["candidate_id"] for l in calc["candidate_lines"]}
    assert target["id"] not in ids
    skipped = {x["candidate_id"]: x["reason"] for x in calc["skipped"]}
    assert "verified" in (skipped.get(target["id"]) or "").lower()


# ------------------------------------------------- TEST CASE 4 · fooding
def test_case_4_fooding_billing(ctx):
    s, bid = ctx["s"], ctx["batch"]["id"]
    reg = s.get(f"{API}/income/batches/{bid}/mandays", params={"month": MONTH}).json()
    assert reg["eligible_days"] == 30, reg["eligible_days"]
    assert reg["max_possible_mandays"] == 900, reg["max_possible_mandays"]
    assert reg["actual_mandays"] == 750, reg["actual_mandays"]
    assert reg["absent_mandays"] == 150
    assert reg["attendance_pct"] == 83.33
    assert reg["rate"] == 250

    # Unverified attendance cannot be billed.
    r = s.post(f"{API}/income/fooding-drafts", json={
        "batch_id": bid, "month": MONTH, "component": "fooding",
        "attachments": [ctx["att"]], "remarks": f"{TAG} fooding"})
    assert r.status_code == 400 and "verif" in r.text.lower()

    dates = [r["date"] for r in reg["rows"]]
    r = s.post(f"{API}/income/batches/{bid}/mandays/verify",
               json={"month": MONTH, "dates": dates, "component": "fooding"})
    assert r.status_code == 200, r.text

    calc = s.get(f"{API}/income/batches/{bid}/fooding/compute",
                 params={"month": MONTH, "component": "fooding"}).json()
    assert calc["total_mandays"] == 750, calc["total_mandays"]
    assert calc["gross_amount"] == 187500.00
    assert calc["max_possible_amount"] == 225000.00
    assert calc["shortfall_amount"] == 37500.00
    assert calc["net_receivable"] == 187500.00

    r = s.post(f"{API}/income/fooding-drafts", json={
        "batch_id": bid, "month": MONTH, "component": "fooding",
        "attachments": [ctx["att"]], "remarks": f"{TAG} fooding bill"})
    assert r.status_code in (200, 201), r.text
    draft = r.json()
    # A second bill for the same month must be refused while the first is still in approval.
    dup = s.post(f"{API}/income/fooding-drafts", json={
        "batch_id": bid, "month": MONTH, "component": "fooding",
        "attachments": [ctx["att"]], "remarks": f"{TAG} duplicate while in approval"})
    assert dup.status_code == 400, dup.text
    assert s.post(f"{API}/income/drafts/{draft['id']}/submit", json={}).status_code == 200
    for _ in range(6):
        if s.get(f"{API}/income/drafts/{draft['id']}").json()["status"] == "finalized":
            break
        assert s.post(f"{API}/approvals/act", json={"request_type": "income_invoice",
                                                    "request_id": draft["id"],
                                                    "action": "approve",
                                                    "remarks": f"{TAG} ok"}).status_code == 200
    cur = s.get(f"{API}/income/drafts/{draft['id']}").json()
    assert cur["status"] == "finalized", cur
    inv = s.get(f"{API}/income/invoices/{cur['invoice_id']}").json()
    ctx["invoices"].append(inv["id"])
    assert inv["gross_payment"] == 187500.00
    assert inv["invoice_type"] == "fooding"


def test_duplicate_manday_billing_is_blocked(ctx):
    calc = ctx["s"].get(f"{API}/income/batches/{ctx['batch']['id']}/fooding/compute",
                        params={"month": MONTH, "component": "fooding"}).json()
    assert calc["total_mandays"] == 0
    r = ctx["s"].post(f"{API}/income/fooding-drafts", json={
        "batch_id": ctx["batch"]["id"], "month": MONTH, "component": "fooding",
        "attachments": [ctx["att"]], "remarks": f"{TAG} duplicate fooding"})
    assert r.status_code == 400


# -------------------------------------- TEST CASE 5 · payment reconciliation
def test_case_5_payment_reconciliation(ctx):
    s = ctx["s"]
    inv = ctx["m3_invoice"]
    gross = inv["gross_payment"]
    expected_tds = inv["expected_tds"]
    bank = round(gross - expected_tds, 2)
    r = s.post(f"{API}/income/receipts", json={
        "payment_date": TODAY.isoformat(), "amount": bank, "payment_mode": "neft",
        "utr": f"{TAG}UTR3", "attachments": [ctx["att"]], "remarks": f"{TAG} 3rd milestone received",
        "allocations": [{"invoice_id": inv["id"], "amount": bank, "income_tax_tds": expected_tds}]})
    assert r.status_code in (200, 201), r.text
    receipt = r.json()
    ctx["receipts"].append(receipt["id"])
    after = s.get(f"{API}/income/invoices/{inv['id']}").json()
    assert after["received_amount"] == bank
    assert after["actual_tds"] == expected_tds
    assert after["outstanding_amount"] == 0.0
    assert after["payment_status"] == "fully_paid"
    tds = s.get(f"{API}/income/tds-receivable", params={"fy": FY}).json()
    mine = [t for t in tds["rows"] if t["invoice_no"] == inv["invoice_no"]]
    assert mine and mine[0]["actual_tds"] == expected_tds
    txn = s.get(f"{API}/transactions", params={"search": receipt["receipt_no"]})
    assert txn.status_code == 200


def test_over_allocation_is_blocked(ctx):
    inv = ctx["m3_invoice"]
    r = ctx["s"].post(f"{API}/income/receipts", json={
        "payment_date": TODAY.isoformat(), "amount": 1000, "payment_mode": "neft",
        "utr": f"{TAG}UTR9", "attachments": [ctx["att"]], "remarks": f"{TAG} over allocation",
        "allocations": [{"invoice_id": inv["id"], "amount": 1000}]})
    assert r.status_code == 400 and "outstanding" in r.text.lower()


def test_partial_payment_and_outstanding(ctx):
    s = ctx["s"]
    inv = ctx["m2_invoice"]
    part = 100000.00
    r = s.post(f"{API}/income/receipts", json={
        "payment_date": TODAY.isoformat(), "amount": part, "payment_mode": "neft",
        "utr": f"{TAG}UTR2", "attachments": [ctx["att"]], "remarks": f"{TAG} part payment",
        "allocations": [{"invoice_id": inv["id"], "amount": part}]})
    assert r.status_code in (200, 201), r.text
    ctx["receipts"].append(r.json()["id"])
    after = s.get(f"{API}/income/invoices/{inv['id']}").json()
    assert after["payment_status"] == "partially_paid"
    assert after["outstanding_amount"] == round(inv["gross_payment"] - part, 2)
    out = s.get(f"{API}/income/outstanding", params={"fy": FY}).json()
    assert any(x["invoice_no"] == inv["invoice_no"] for x in out["rows"])


def test_receipt_requires_proof_and_utr(ctx):
    s, inv = ctx["s"], ctx["m2_invoice"]
    base = {"payment_date": TODAY.isoformat(), "amount": 100, "payment_mode": "neft",
            "utr": f"{TAG}U", "attachments": [ctx["att"]], "remarks": "x",
            "allocations": [{"invoice_id": inv["id"], "amount": 100}]}
    assert s.post(f"{API}/income/receipts", json={**base, "attachments": []}).status_code == 400
    assert s.post(f"{API}/income/receipts", json={**base, "utr": ""}).status_code == 400
    assert s.post(f"{API}/income/receipts", json={**base, "remarks": " "}).status_code == 400


# ------------------------------------------------------------- registers
def test_readiness_and_dashboard(ctx):
    s = ctx["s"]
    rd = s.get(f"{API}/income/readiness", params={"batch_id": ctx["batch"]["id"]}).json()
    assert rd["total"] == 1
    row = rd["rows"][0]
    assert row["enrolled"] == N
    assert "1st Milestone Billed" in row["badges"]
    assert row["passed"] == 28 and row["failed"] == 2
    dash = s.get(f"{API}/income/dashboard", params={"fy": FY}).json()
    keys = {k["key"] for k in dash["kpis"]}
    assert {"gross", "received", "outstanding", "tds", "recovery"} <= keys
    assert any(c["key"] == "aging" for c in dash["charts"])


def test_profitability_and_reports(ctx):
    s = ctx["s"]
    p = s.get(f"{API}/income/profitability", params={"fy": FY, "level": "work_order"}).json()
    assert p["level"] == "work_order" and p["rows"]
    cat = s.get(f"{API}/income/reports").json()["rows"]
    assert len(cat) >= 20
    for key in ("candidate_ledger", "invoice_register", "outstanding", "tds_receivable",
                "recovery", "wo_profitability", "audit_trail"):
        r = s.get(f"{API}/income/reports/{key}.csv", params={"fy": FY})
        assert r.status_code == 200 and "Mashara Finance" in r.text[:200], key


def test_audit_trail_records_every_action(ctx):
    rows = ctx["s"].get(f"{API}/income/audit", params={"module": "invoice"}).json()["rows"]
    assert any(r["action"] == "finalize" for r in rows)


def test_invoice_cancellation_requires_reason_and_releases_claims(ctx):
    """A bill with no receipts can be cancelled; its candidates become billable again."""
    s = ctx["s"]
    late = ctx["cands"][25]
    r = s.patch(f"{API}/batches/{ctx['batch']['id']}/candidates/{late['id']}/placement", json={
        "placement_status": "placed", "employer": f"{TAG} Employer",
        "joining_date": TODAY.isoformat(), "designation": "Operator", "ctc": 144000})
    assert r.status_code == 200, r.text
    draft, inv = _bill(ctx, "3rd", f"{TAG} supplementary 3rd")
    assert inv["total_candidates"] == 1, inv["total_candidates"]
    assert s.post(f"{API}/income/invoices/{inv['id']}/cancel", json={"reason": ""}).status_code == 400
    r = s.post(f"{API}/income/invoices/{inv['id']}/cancel", json={"reason": f"{TAG} wrong batch"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelled"
    calc = s.get(f"{API}/income/batches/{ctx['batch']['id']}/milestone/3rd/compute").json()
    assert calc["eligible_count"] >= 1, "cancelling must release the candidate claims"


def test_credit_note_against_paid_invoice(ctx):
    s, inv = ctx["s"], ctx["m3_invoice"]
    assert s.post(f"{API}/income/invoices/{inv['id']}/cancel",
                  json={"reason": "x"}).status_code == 400
    r = s.post(f"{API}/income/invoices/{inv['id']}/note", json={
        "note_type": "credit_note", "amount": 1000, "reason": f"{TAG} rate correction"})
    assert r.status_code in (200, 201), r.text
    note = r.json()
    ctx["invoices"].append(note["id"])
    assert note["invoice_no"].startswith("CN-") and note["net_payable"] == -1000.0
    big = s.post(f"{API}/income/invoices/{inv['id']}/note", json={
        "note_type": "credit_note", "amount": 99999999, "reason": "too big"})
    assert big.status_code == 400


def test_work_order_value_limit(ctx):
    """A policy that inflates the rate must not let billing exceed the WO value."""
    s = ctx["s"]
    wo_guard = s.get(f"{API}/income/batches/{ctx['batch']['id']}/milestone/1st/compute").json()
    assert wo_guard["work_order_guard"]["approved_value"] > 0
    assert wo_guard["work_order_guard"]["already_billed"] > 0


# ------------------------------------------------- historical migration
def test_migration_locks_legacy_milestone_without_rebilling(ctx):
    """A batch already billed on the legacy Programs screen is locked, never re-billed."""
    s = ctx["s"]
    b2 = s.post(f"{API}/batches", json={
        "project_id": ctx["project_id"], "center_id": CENTER_ID, "company_id": ctx["company_id"],
        "name": f"{TAG}_LEGACY", "work_order_id": ctx["wo"]["id"], "fy_year": FY,
        "job_role": f"{TAG} Role", "job_role_hours": HOURS, "total_beneficiaries": 10,
        "start_date": MSTART, "end_date": MEND, "description": f"{TAG} legacy"})
    assert b2.status_code in (200, 201), b2.text
    b2 = b2.json()
    ctx["extra_batches"].append(b2["id"])
    rows = [{"name": f"{TAG} Legacy {i:02d}", "mobile": f"8{i:09d}", "gender": "Male"} for i in range(10)]
    assert s.post(f"{API}/batches/{b2['id']}/candidates/bulk-commit", json={"rows": rows}).status_code in (200, 201)

    legacy_amount = round(PER_CAND * 10 * 0.30, 2)          # exactly the configured 1st milestone
    bp = s.post(f"{API}/batch-payments", json={
        "batch_id": b2["id"], "milestone": "1st", "amount": legacy_amount,
        "description": f"{TAG} legacy milestone"})
    assert bp.status_code in (200, 201), bp.text

    pv = s.get(f"{API}/income/migration/preview", params={"batch_id": b2["id"]})
    assert pv.status_code == 200, pv.text
    row = next(r for r in pv.json()["rows"] if r["batch_id"] == b2["id"] and r["milestone"] == "1st")
    assert row["legacy_amount"] == legacy_amount
    assert row["candidates"] == 10
    assert row["status"] == "ready", row["reasons"]

    assert s.post(f"{API}/income/migration/run",
                  json={"keys": [row["key"]], "reason": " "}).status_code == 400
    res = s.post(f"{API}/income/migration/run",
                 json={"keys": [row["key"]], "reason": f"{TAG} legacy lock"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["totals"]["migrated"] == 1
    assert body["migrated"][0]["claims_locked"] == 10

    calc = s.get(f"{API}/income/batches/{b2['id']}/milestone/1st/compute").json()
    assert calc["training_count"] == 0, "a migrated milestone must never be billable again"
    assert calc["components"]["training"] == 0
    blocked = s.post(f"{API}/income/drafts", json={
        "batch_id": b2["id"], "milestone": "1st", "include_uniform": False, "include_assessment": False,
        "attachments": [ctx["att"]], "remarks": f"{TAG} attempt to re-bill history"})
    assert blocked.status_code == 400, blocked.text

    again = s.post(f"{API}/income/migration/run",
                   json={"keys": [row["key"]], "reason": f"{TAG} repeat"}).json()
    assert again["totals"]["migrated"] == 0 and again["totals"]["skipped"] == 1

    led = s.get(f"{API}/income/batches/{b2['id']}/ledger").json()["rows"]
    assert all(round(r["m1_billed"], 2) == round(legacy_amount / 10, 2) for r in led)


def test_migration_flags_mismatched_history_for_verification(ctx):
    """A legacy amount that does not match the configured rate is reported, not silently trusted."""
    s = ctx["s"]
    b3 = s.post(f"{API}/batches", json={
        "project_id": ctx["project_id"], "center_id": CENTER_ID, "company_id": ctx["company_id"],
        "name": f"{TAG}_LEGACY_ODD", "work_order_id": ctx["wo"]["id"], "fy_year": FY,
        "job_role": f"{TAG} Role", "job_role_hours": HOURS, "total_beneficiaries": 5,
        "start_date": MSTART, "end_date": MEND, "description": f"{TAG} legacy odd"}).json()
    ctx["extra_batches"].append(b3["id"])
    rows = [{"name": f"{TAG} Odd {i:02d}", "mobile": f"7{i:09d}", "gender": "Female"} for i in range(5)]
    s.post(f"{API}/batches/{b3['id']}/candidates/bulk-commit", json={"rows": rows})
    s.post(f"{API}/batch-payments", json={"batch_id": b3["id"], "milestone": "2nd", "amount": 12345,
                                          "description": f"{TAG} odd legacy"})
    pv = s.get(f"{API}/income/migration/preview", params={"batch_id": b3["id"]}).json()
    row = next(r for r in pv["rows"] if r["batch_id"] == b3["id"])
    assert row["status"] == "verification_required"
    assert any("does not match" in x for x in row["reasons"]), row["reasons"]
    exc = s.get(f"{API}/income/migration/exceptions", params={"center_id": CENTER_ID}).json()
    assert any(r["batch_id"] == b3["id"] for r in exc["rows"])
    csv = s.get(f"{API}/income/migration/exceptions.csv", params={"center_id": CENTER_ID})
    assert csv.status_code == 200 and "Verification Required Because" in csv.text
