"""Quotation + Payment Request: mandatory FY / Center / Work Order / Vendor / Amount /
Description / Attachment / Remarks, Vendor-Master-only vendors, automatic inheritance into
the payment request, and the approved-amount ceiling. Everything created here is rejected
and deleted again, so no stock, ledger or transaction row survives the run."""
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
DATE_FY = f"{_START}-{str(_START + 1)[-2:]}"
PREV_FY = f"{_START - 1}-{str(_START)[-2:]}"
CENTER_ID = "10751714-23a9-4afc-96d6-66b0640ac94f"
REMARKS = "TEST_QP 3 vendors se rate liye, yeh sabse kam hai"
PAY_REMARKS = "TEST_QP material mil gaya, bill verify kiya"


@pytest.fixture(scope="module")
def ctx():
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": "admin@finance.app", "password": "Admin@123"}, timeout=30)
    assert r.status_code == 200, r.text
    s.headers["X-CSRF-Token"] = s.cookies.get("csrf_token", "")
    up = s.post(f"{API}/files/upload", files={"file": ("TEST_QP_quote.pdf", io.BytesIO(b"%PDF-1.4 test quote"), "application/pdf")})
    assert up.status_code == 200, up.text
    own = s.get(f"{API}/work-orders", params={"center_id": CENTER_ID, "include_inactive": True, "ensure_demo": True}).json()
    assert own, "the center should have a Work Order (a placeholder is made when it has none)"
    foreign_wo = next(w for w in s.get(f"{API}/work-orders").json() if w["center_id"] != CENTER_ID)
    other_center = foreign_wo["center_id"]
    vendors = []
    for name, payload in (
        ("active", {"name": f"TEST_QP_Vendor_{time.time_ns()}", "center_ids": [CENTER_ID], "active": True,
                    "bank_name": "TEST Bank", "bank_account_no": "000111222333", "ifsc": "TEST0001234",
                    "account_holder_name": "TEST QP Vendor"}),
        ("inactive", {"name": f"TEST_QP_Inactive_{time.time_ns()}", "center_ids": [CENTER_ID], "active": False}),
        ("foreign", {"name": f"TEST_QP_Foreign_{time.time_ns()}", "center_ids": [other_center], "active": True}),
    ):
        res = s.post(f"{API}/vendors", json=payload)
        assert res.status_code in (200, 201), res.text
        vendors.append((name, res.json()))
    v = dict(vendors)
    yield {"s": s, "att": up.json(), "wo": own[0], "foreign_wo": foreign_wo["id"], "vendors": v}
    for ven in v.values():
        s.delete(f"{API}/vendors/{ven['id']}")


def _q_body(ctx, **over):
    body = {"center_id": CENTER_ID, "category": "expense", "description": "TEST_QP sewing machine repair",
            "vendor_id": ctx["vendors"]["active"]["id"], "estimated_amount": 2500,
            "work_order_id": ctx["wo"]["id"], "remarks": REMARKS, "attachments": [ctx["att"]]}
    body.update(over)
    return {k: v for k, v in body.items() if v is not None}


def _raise(ctx, **over):
    return ctx["s"].post(f"{API}/quotations", json=_q_body(ctx, **over))


def _approve_fully(ctx, request_type, rid, coll):
    """Walk the approval chain as admin until the record leaves 'pending'."""
    for _ in range(6):
        row = ctx["s"].get(f"{API}/{coll}/{rid}").json()
        if row.get("status") != "pending":
            return row
        r = ctx["s"].post(f"{API}/approvals/act", json={"request_type": request_type, "request_id": rid,
                                                        "action": "approve", "remarks": "TEST_QP approved"})
        assert r.status_code == 200, r.text
    return ctx["s"].get(f"{API}/{coll}/{rid}").json()


@pytest.mark.parametrize("over,message", [
    ({"vendor_id": None}, "Vendor is required"),
    ({"vendor_id": "no-such-vendor"}, "not in the Vendor Master"),
    ({"vendor_id": "INACTIVE"}, "inactive"),
    ({"vendor_id": "FOREIGN"}, "not authorised for the chosen center"),
    ({"work_order_id": None}, "Work Order is required"),
    ({"work_order_id": "no-such-work-order"}, "does not exist"),
    ({"work_order_id": "FOREIGN_WO"}, "does not belong to the chosen center"),
    ({"description": "   "}, "Description of item / service is required"),
    ({"attachments": []}, "At least one supporting document is required"),
    ({"remarks": None}, "Remarks / justification are required"),
    ({"remarks": "  "}, "Remarks / justification are required"),
    ({"financial_year": "2099-00"}, "Financial Year is not valid"),
])
def test_quotation_is_refused_and_nothing_is_saved(ctx, over, message):
    if over.get("vendor_id") == "INACTIVE":
        over = {"vendor_id": ctx["vendors"]["inactive"]["id"]}
    if over.get("vendor_id") == "FOREIGN":
        over = {"vendor_id": ctx["vendors"]["foreign"]["id"]}
    if over.get("work_order_id") == "FOREIGN_WO":
        over = {"work_order_id": ctx["foreign_wo"]}
    marker = f"TEST_QP_REFUSED_{time.time_ns()}"
    r = _raise(ctx, description=over.get("description", marker) or marker, **{k: v for k, v in over.items() if k != "description"})
    assert r.status_code == 400, r.text
    assert message in r.text
    assert not any(q.get("description") == marker for q in ctx["s"].get(f"{API}/quotations").json())


def test_quotation_stores_vendor_master_details_and_date_financial_year(ctx):
    r = _raise(ctx, remarks=f"  {REMARKS}  ", vendor_name="Local Mechanic typed by hand")
    assert r.status_code == 200, r.text
    d = r.json()
    try:
        assert (d["financial_year"], d["fy_source"]) == (DATE_FY, "date")
        assert (d["work_order_id"], d["work_order_no"]) == (ctx["wo"]["id"], ctx["wo"]["wo_number"])
        assert d["remarks"] == REMARKS
        # free-text vendor name is ignored — the Vendor Master is the only source
        assert d["vendor_id"] == ctx["vendors"]["active"]["id"]
        assert d["vendor_name"] == ctx["vendors"]["active"]["name"]
        assert d["vendor_bank"]["ifsc"] == "TEST0001234"
        assert d["status"] == "pending"
    finally:
        ctx["s"].delete(f"{API}/quotations/{d['id']}")


def test_admin_may_book_the_quotation_to_another_financial_year(ctx):
    r = _raise(ctx, financial_year=PREV_FY)
    assert r.status_code == 200, r.text
    d = r.json()
    try:
        assert (d["financial_year"], d["fy_source"]) == (PREV_FY, "manual")
    finally:
        ctx["s"].delete(f"{API}/quotations/{d['id']}")


def test_payment_inherits_the_quotation_and_enforces_its_own_remarks_proof_and_ceiling(ctx):
    created = _raise(ctx, estimated_amount=2500).json()
    qid = created["id"]
    payment_id = None
    try:
        approved = _approve_fully(ctx, "quotation", qid, "quotations")
        assert approved["status"] == "approved" and approved["qrn"], approved
        pay = {"quotation_id": qid, "actual_amount": 2000, "payment_mode": "cash",
               "remarks": PAY_REMARKS, "attachments": [ctx["att"]]}

        r = ctx["s"].post(f"{API}/payments", json={**pay, "remarks": "  "})
        assert r.status_code == 400 and "Payment remarks are required" in r.text

        r = ctx["s"].post(f"{API}/payments", json={**pay, "attachments": []})
        assert r.status_code == 400 and "Payment proof" in r.text

        r = ctx["s"].post(f"{API}/payments", json={**pay, "actual_amount": 2501})
        assert r.status_code == 400 and "exceeds the approved quotation amount" in r.text

        r = ctx["s"].post(f"{API}/payments", json=pay)
        assert r.status_code == 200, r.text
        p = r.json()
        payment_id = p["id"]
        assert p["financial_year"] == DATE_FY
        assert (p["work_order_id"], p["work_order_no"]) == (ctx["wo"]["id"], ctx["wo"]["wo_number"])
        assert p["vendor_id"] == ctx["vendors"]["active"]["id"]
        assert p["approved_amount"] == 2500
        assert p["quotation_remarks"] == REMARKS
        assert p["remarks"] == PAY_REMARKS
        assert len(p["inherited_attachments"]) == 1
        # verified vendor bank details auto-filled from the master
        assert p["payee_ifsc"] == "TEST0001234"

        rows = ctx["s"].get(f"{API}/quotations").json()
        row = next(x for x in rows if x["id"] == qid)
        assert row["approved_amount"] == 2500
        assert row["pending_payment_amount"] == 2000
        assert row["available_amount"] == 500
        assert row["mapping_complete"] is True
    finally:
        if payment_id:
            ctx["s"].post(f"{API}/approvals/act", json={"request_type": "payment", "request_id": payment_id,
                                                        "action": "reject", "remarks": "TEST_QP cleanup"})
        ctx["s"].delete(f"{API}/quotations/{qid}")


def test_only_admin_or_accountant_revises_the_approved_amount(ctx):
    created = _raise(ctx, estimated_amount=1000).json()
    qid = created["id"]
    payment_id = None
    try:
        assert _approve_fully(ctx, "quotation", qid, "quotations")["status"] == "approved"
        r = ctx["s"].post(f"{API}/quotations/{qid}/revise-amount", json={"amount": 1500, "reason": "TEST_QP revised invoice with GST"})
        assert r.status_code == 200, r.text
        assert r.json()["revised_amount"] == 1500
        r = ctx["s"].post(f"{API}/payments", json={"quotation_id": qid, "actual_amount": 1500, "payment_mode": "cash",
                                                  "remarks": PAY_REMARKS, "attachments": [ctx["att"]]})
        assert r.status_code == 200, r.text
        payment_id = r.json()["id"]
    finally:
        if payment_id:
            ctx["s"].post(f"{API}/approvals/act", json={"request_type": "payment", "request_id": payment_id,
                                                        "action": "reject", "remarks": "TEST_QP cleanup"})
        ctx["s"].delete(f"{API}/quotations/{qid}")


@pytest.mark.parametrize("over,message", [
    ({"center_id": None}, "Center is required"),
    ({"work_order_id": None}, "Work Order is required"),
    ({"work_order_id": "no-such-work-order"}, "does not exist"),
    ({"remarks": "  "}, "Remarks / justification are required"),
])
def test_advance_request_needs_center_work_order_and_remarks(ctx, over, message):
    body = {"center_id": CENTER_ID, "purpose": "TEST_QP advance", "amount": 500,
            "work_order_id": ctx["wo"]["id"], "remarks": REMARKS}
    body.update(over)
    r = ctx["s"].post(f"{API}/advance-requests", json={k: v for k, v in body.items() if v is not None})
    assert r.status_code == 400, r.text
    assert message in r.text


def test_advance_request_carries_work_order_and_financial_year(ctx):
    r = ctx["s"].post(f"{API}/advance-requests", json={
        "center_id": CENTER_ID, "purpose": "TEST_QP advance", "amount": 500,
        "work_order_id": ctx["wo"]["id"], "remarks": REMARKS})
    assert r.status_code == 201, r.text
    d = r.json()
    try:
        assert d["financial_year"] == DATE_FY
        assert (d["work_order_id"], d["work_order_no"]) == (ctx["wo"]["id"], ctx["wo"]["wo_number"])
        assert d["remarks"] == REMARKS
    finally:
        ctx["s"].delete(f"{API}/advance-requests/{d['id']}")
