"""Income & Billing — access control and centre isolation.

Verifies that the engine's RBAC is enforced on the server: an operational user
cannot change billing rates, post money or read the audit trail, and a user with
no centre assignment sees nothing at all."""
import os

import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL")
if not BASE_URL:
    for line in open("/app/frontend/.env"):
        if line.startswith("REACT_APP_BACKEND_URL="):
            BASE_URL = line.split("=", 1)[1].strip()
API = f"{BASE_URL.rstrip('/')}/api"

SCOPED = {"email": "test_center_manager_c6912430@x.com", "password": "Test@1234"}


def _login(creds):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json=creds, timeout=30)
    assert r.status_code == 200, r.text
    s.headers["X-CSRF-Token"] = s.cookies.get("csrf_token", "")
    return s


def test_anonymous_cannot_touch_income():
    for path in ("/income/dashboard", "/income/readiness", "/income/invoices", "/income/audit"):
        r = requests.get(f"{API}{path}", timeout=30)
        assert r.status_code in (401, 403), f"{path} → {r.status_code}"
    r = requests.post(f"{API}/income/receipts", json={"payment_date": "2026-01-01", "amount": 1,
                                                     "payment_mode": "cash"}, timeout=30)
    assert r.status_code in (401, 403)


def test_user_without_centers_sees_nothing():
    s = _login(SCOPED)
    for path, key in (("/income/readiness", "rows"), ("/income/invoices", "rows"),
                      ("/income/ledger", "rows"), ("/income/recovery", "rows")):
        r = s.get(f"{API}{path}")
        assert r.status_code == 200, f"{path} → {r.text}"
        assert r.json()[key] == [], f"{path} leaked {len(r.json()[key])} row(s)"
    dash = s.get(f"{API}/income/dashboard")
    assert dash.status_code == 200
    assert all(float(k["value"] or 0) == 0 for k in dash.json()["kpis"]), "dashboard leaked money"


def test_operational_role_cannot_change_rates_or_post_money():
    s = _login(SCOPED)
    wos = s.get(f"{API}/income/work-orders").json()["rows"]
    wid = wos[0]["id"] if wos else "00000000-0000-0000-0000-000000000000"
    assert s.post(f"{API}/income/work-orders/{wid}/policy",
                  json={"work_order_id": wid, "training_rate_override": 999}).status_code == 403
    assert s.post(f"{API}/income/receipts", json={
        "payment_date": "2026-01-01", "amount": 100, "payment_mode": "cash",
        "remarks": "x", "attachments": [{"id": "x"}], "allocations": []}).status_code == 403
    assert s.get(f"{API}/income/audit").status_code == 403
    assert s.get(f"{API}/income/migration/preview").status_code == 403


def test_center_filter_is_validated_against_the_user():
    """Asking for someone else's centre must be refused, not silently widened."""
    s = _login(SCOPED)
    r = s.get(f"{API}/income/readiness", params={"center_id": "10751714-23a9-4afc-96d6-66b0640ac94f"})
    assert r.status_code in (403, 404), r.text
