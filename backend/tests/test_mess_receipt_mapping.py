"""Goods receipt must carry Work Order, Remarks and Financial Year.
Refused requests create nothing; the receipts that are accepted are rejected again at the end, so no stock or transaction is made."""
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
RICE_ITEM_ID = "882dd82f-0e03-4733-b9c3-3e33adca9c85"
REMARKS = "TEST_MAP weekly ration, rates checked"


@pytest.fixture(scope="module")
def ctx():
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": "admin@finance.app", "password": "Admin@123"}, timeout=30)
    assert r.status_code == 200, r.text
    s.headers["X-CSRF-Token"] = s.cookies.get("csrf_token", "")
    up = s.post(f"{API}/files/upload", files={"file": ("TEST_MAP_bill.pdf", io.BytesIO(b"%PDF-1.4 test bill"), "application/pdf")})
    assert up.status_code == 200, up.text
    own = s.get(f"{API}/work-orders", params={"center_id": CENTER_ID, "include_inactive": True, "ensure_demo": True}).json()
    assert own, "the center should have a Work Order (a placeholder is made when it has none)"
    foreign = next(w for w in s.get(f"{API}/work-orders").json() if w["center_id"] != CENTER_ID)
    return {"s": s, "att": up.json(), "wo": own[0], "foreign_wo": foreign["id"]}


def _body(ctx, inv, **over):
    body = {"center_id": CENTER_ID, "supplier_name": "TEST_MAP_Supplier", "invoice_no": inv, "invoice_date": TODAY.isoformat(),
            "attachments": [ctx["att"]], "work_order_id": ctx["wo"]["id"], "remarks": REMARKS,
            "lines": [{"item_id": RICE_ITEM_ID, "qty": 1, "unit": "kg", "unit_price": 50, "accepted_qty": 1, "rejected_qty": 0}]}
    body.update(over)
    return {k: v for k, v in body.items() if v is not None}


def _invoices(ctx):
    return {r["invoice_no"] for r in ctx["s"].get(f"{API}/mess/receipts", params={"center_id": CENTER_ID}).json()}


@pytest.mark.parametrize("over,message", [
    ({"work_order_id": None}, "Work Order is required"),
    ({"work_order_id": "no-such-work-order"}, "does not exist"),
    ({"work_order_id": "FOREIGN"}, "does not belong to the chosen center"),
    ({"remarks": None}, "Remarks are required"),
    ({"remarks": "   "}, "Remarks are required"),
    ({"financial_year": "2099-00"}, "Financial Year is not valid"),
    ({"invoice_date": "next week"}, "Invoice date is not valid"),
])
def test_receipt_is_refused_and_nothing_is_saved(ctx, over, message):
    if over.get("work_order_id") == "FOREIGN":
        over = {"work_order_id": ctx["foreign_wo"]}
    inv = f"TEST-MAP-X-{time.time_ns()}"
    r = ctx["s"].post(f"{API}/mess/receipts", json=_body(ctx, inv, **over))
    assert r.status_code == 400, r.text
    assert message in r.text
    assert inv not in _invoices(ctx)


def test_receipt_takes_the_financial_year_of_the_invoice_date(ctx):
    r = ctx["s"].post(f"{API}/mess/receipts", json=_body(ctx, f"TEST-MAP-OK-{time.time_ns()}", remarks=f"  {REMARKS}  "))
    assert r.status_code == 200, r.text
    d = r.json()
    try:
        assert (d["financial_year"], d["fy_source"]) == (DATE_FY, "date")
        assert (d["work_order_id"], d["work_order_no"]) == (ctx["wo"]["id"], ctx["wo"]["wo_number"])
        assert d["remarks"] == REMARKS
        assert d["status"] == "pending" and d["expense_txn_id"] is None
    finally:
        ctx["s"].post(f"{API}/mess/receipts/{d['id']}/reject", json={"remarks": "TEST cleanup"})


def test_admin_may_book_the_receipt_to_another_financial_year(ctx):
    r = ctx["s"].post(f"{API}/mess/receipts", json=_body(ctx, f"TEST-MAP-FY-{time.time_ns()}", financial_year=PREV_FY))
    assert r.status_code == 200, r.text
    d = r.json()
    try:
        assert (d["financial_year"], d["fy_source"]) == (PREV_FY, "manual")
    finally:
        ctx["s"].post(f"{API}/mess/receipts/{d['id']}/reject", json={"remarks": "TEST cleanup"})
