# External Portal Synchronization — admin-only API surface.
# Validates RBAC, account CRUD, no-secret leak, auto-sync, sync gating, reachability,
# cron auth, Aadhaar scrubbing on upload, and pending-mapping records.
import io
import os
import time
import uuid

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
CRON_SECRET = os.environ["WEBHOOK_CRON_SECRET"]
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]

TAG = uuid.uuid4().hex[:6]
CREATED = {"accounts": [], "records": []}


def _login(email, pw):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw}, timeout=20)
    assert r.status_code == 200, r.text
    tok = s.cookies.get("csrf_token")
    if tok:
        s.headers["X-CSRF-Token"] = tok
    return s


@pytest.fixture(scope="module")
def admin():
    return _login("admin@finance.app", "Admin@123")


@pytest.fixture(scope="module")
def cm():
    # center_manager — should get 403 on admin routes
    return _login("cmtest_salary@x.com", "Test@1234")


@pytest.fixture(scope="module")
def any_company_id(admin):
    r = admin.get(f"{BASE_URL}/api/auth/my-companies", timeout=20)
    assert r.status_code == 200, r.text
    comps = r.json().get("companies") or []
    assert comps, "need at least one company seeded"
    return comps[0]["id"]


SECRET_KEYS = {"password", "password_enc", "login_id_enc", "session_enc", "trail_enc"}


def _assert_no_secrets(obj):
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            for k, v in cur.items():
                assert k not in SECRET_KEYS, f"Secret key leaked: {k}"
                stack.append(v)
        elif isinstance(cur, list):
            stack.extend(cur)


# ---------------- RBAC ----------------
class TestRBAC:
    def test_overview_requires_admin(self, cm):
        r = cm.get(f"{BASE_URL}/api/portal-sync/overview", timeout=20)
        assert r.status_code == 403

    def test_accounts_requires_admin(self, cm):
        r = cm.get(f"{BASE_URL}/api/portal-sync/accounts", timeout=20)
        assert r.status_code == 403

    def test_admin_can_access_overview(self, admin):
        r = admin.get(f"{BASE_URL}/api/portal-sync/overview", timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert "portals" in body and len(body["portals"]) == 3
        keys = {p["key"] for p in body["portals"]}
        assert keys == {"sidh", "sankalp", "jsdms"}
        _assert_no_secrets(body)

    def test_batch_status_open_to_batch_roles(self, admin):
        r = admin.get(f"{BASE_URL}/api/portal-sync/batch-status", timeout=20)
        assert r.status_code == 200
        assert isinstance(r.json(), dict)


# ---------------- Account CRUD ----------------
class TestAccounts:
    def test_create_requires_authorised_flag(self, admin, any_company_id):
        r = admin.post(f"{BASE_URL}/api/portal-sync/accounts", json={
            "portal": "sidh", "label": f"TEST_PS_{TAG}_noauth", "login_id": "x", "password": "y",
            "company_id": any_company_id, "authorised": False,
        }, timeout=20)
        assert r.status_code == 400
        assert "authorised" in r.text.lower() or "confirm" in r.text.lower()

    def test_create_requires_credentials(self, admin, any_company_id):
        r = admin.post(f"{BASE_URL}/api/portal-sync/accounts", json={
            "portal": "sidh", "label": f"TEST_PS_{TAG}_nocreds", "login_id": "",
            "password": "", "company_id": any_company_id, "authorised": True,
        }, timeout=20)
        assert r.status_code == 400

    def test_create_rejects_unknown_portal(self, admin, any_company_id):
        r = admin.post(f"{BASE_URL}/api/portal-sync/accounts", json={
            "portal": "unknown", "label": f"TEST_PS_{TAG}_badportal", "login_id": "u",
            "password": "p", "company_id": any_company_id, "authorised": True,
        }, timeout=20)
        assert r.status_code == 400

    def test_create_requires_company(self, admin):
        r = admin.post(f"{BASE_URL}/api/portal-sync/accounts", json={
            "portal": "sidh", "label": f"TEST_PS_{TAG}_nocomp", "login_id": "u",
            "password": "p", "company_id": "no-such-company", "authorised": True,
        }, timeout=20)
        assert r.status_code == 400

    def test_create_ok_and_no_secret_leak(self, admin, any_company_id):
        r = admin.post(f"{BASE_URL}/api/portal-sync/accounts", json={
            "portal": "sidh", "label": f"TEST_PS_{TAG}_ok",
            "login_id": "TEST_LOGIN_abcdef", "password": "Secret123!",
            "company_id": any_company_id, "authorised": True,
        }, timeout=20)
        assert r.status_code == 201, r.text
        body = r.json()
        CREATED["accounts"].append(body["id"])
        _assert_no_secrets(body)
        # Masked hint should be present and NOT contain the full login id
        assert body["login_id_hint"] and "abcdef" not in body["login_id_hint"]
        assert body["has_password"] is True
        assert body["status"] == "awaiting_login"

    def test_list_and_overview_hide_secrets(self, admin):
        for path in ("/api/portal-sync/accounts", "/api/portal-sync/overview"):
            r = admin.get(f"{BASE_URL}{path}", timeout=30)
            assert r.status_code == 200
            _assert_no_secrets(r.json())

    def test_auto_sync_invalid_interval(self, admin):
        aid = CREATED["accounts"][0]
        r = admin.put(f"{BASE_URL}/api/portal-sync/accounts/{aid}/auto-sync",
                      json={"enabled": True, "interval_hours": 999}, timeout=20)
        assert r.status_code == 422

    def test_auto_sync_valid(self, admin):
        aid = CREATED["accounts"][0]
        r = admin.put(f"{BASE_URL}/api/portal-sync/accounts/{aid}/auto-sync",
                      json={"enabled": True, "interval_hours": 6}, timeout=20)
        assert r.status_code == 200
        assert r.json()["auto_sync"] is True
        assert r.json()["interval_hours"] == 6

    def test_sync_now_refused_when_not_connected(self, admin):
        aid = CREATED["accounts"][0]
        r = admin.post(f"{BASE_URL}/api/portal-sync/accounts/{aid}/sync", timeout=20)
        assert r.status_code == 400
        assert "not connected" in r.text.lower() or "connect" in r.text.lower()

    def test_sync_all_reports_skipped(self, admin):
        r = admin.post(f"{BASE_URL}/api/portal-sync/sync-all", timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert "skipped_not_connected" in body and "started" in body

    def test_disconnect_and_update(self, admin):
        aid = CREATED["accounts"][0]
        r = admin.post(f"{BASE_URL}/api/portal-sync/accounts/{aid}/disconnect", timeout=20)
        assert r.status_code == 200
        assert r.json()["status"] in ("awaiting_login", "paused")

    def test_test_connection_returns_shape(self, admin):
        aid = CREATED["accounts"][0]
        r = admin.post(f"{BASE_URL}/api/portal-sync/accounts/{aid}/test", timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert "reachable" in body and "message" in body


# ---------------- Cron ----------------
class TestCron:
    def test_cron_without_bearer_401(self):
        r = requests.post(f"{BASE_URL}/api/cron/portal-sync", timeout=20)
        assert r.status_code == 401

    def test_cron_with_bearer_202(self):
        r = requests.post(f"{BASE_URL}/api/cron/portal-sync",
                          headers={"Authorization": f"Bearer {CRON_SECRET}"}, timeout=20)
        assert r.status_code == 202
        assert r.json().get("accepted") is True

    def test_cron_bad_token_401(self):
        r = requests.post(f"{BASE_URL}/api/cron/portal-sync",
                          headers={"Authorization": "Bearer wrong"}, timeout=20)
        assert r.status_code == 401


# ---------------- Upload fallback + Aadhaar scrubbing ----------------
def _csv_bytes(headers, rows):
    buf = io.StringIO()
    buf.write(",".join(headers) + "\n")
    for r in rows:
        buf.write(",".join(str(c) for c in r) + "\n")
    return buf.getvalue().encode("utf-8")


class TestUpload:
    def test_upload_batches_csv(self, admin):
        aid = CREATED["accounts"][0]
        bid = f"TEST_B_{TAG}"
        data = _csv_bytes(
            ["Batch ID", "Batch Name", "Start Date", "End Date", "Batch Size", "Job Role"],
            [[bid, f"TEST_PS_Batch_{TAG}", "2025-01-01", "2025-03-31", 30, "Data Entry Operator"]],
        )
        r = admin.post(f"{BASE_URL}/api/portal-sync/accounts/{aid}/upload",
                       files={"file": ("batches.csv", data, "text/csv")},
                       data={"data_type": "batches"}, timeout=60)
        assert r.status_code == 200, r.text
        body = r.json()
        _assert_no_secrets(body)
        assert body["run"]["status"] in ("success", "partial")
        # new counter should be >=1 on first upload
        counters = body["run"].get("counters") or {}
        assert (counters.get("new", 0) + counters.get("pending_mapping", 0)) >= 1

    def test_reupload_same_file_is_duplicate(self, admin):
        aid = CREATED["accounts"][0]
        bid = f"TEST_B_{TAG}"
        data = _csv_bytes(
            ["Batch ID", "Batch Name", "Start Date", "End Date", "Batch Size", "Job Role"],
            [[bid, f"TEST_PS_Batch_{TAG}", "2025-01-01", "2025-03-31", 30, "Data Entry Operator"]],
        )
        r = admin.post(f"{BASE_URL}/api/portal-sync/accounts/{aid}/upload",
                       files={"file": ("batches.csv", data, "text/csv")},
                       data={"data_type": "batches"}, timeout=60)
        assert r.status_code == 200, r.text
        counters = r.json()["run"].get("counters") or {}
        assert counters.get("duplicate", 0) >= 1
        assert counters.get("new", 0) == 0

    def test_upload_drops_aadhaar_column(self, admin):
        aid = CREATED["accounts"][0]
        cid = f"TEST_C_{TAG}"
        # Verhoeff-valid Aadhaar-looking number intentionally omitted; just column header drop test
        data = _csv_bytes(
            ["Candidate ID", "Candidate Name", "Batch ID", "Mobile", "Gender", "Aadhaar No"],
            [[cid, f"TEST_PS_Cand_{TAG}", f"TEST_B_{TAG}", "9876543210", "M", "123412341234"]],
        )
        r = admin.post(f"{BASE_URL}/api/portal-sync/accounts/{aid}/upload",
                       files={"file": ("cands.csv", data, "text/csv")},
                       data={"data_type": "enrollment"}, timeout=60)
        assert r.status_code == 200, r.text
        # Fetch records and assert no Aadhaar value anywhere in payloads
        rr = admin.get(f"{BASE_URL}/api/portal-sync/records",
                       params={"state": "mapping", "account_id": aid, "limit": 100}, timeout=30)
        assert rr.status_code == 200
        rows = rr.json().get("rows", [])
        for row in rows:
            flat = str(row).lower()
            assert "aadha" not in flat, "Aadhaar column must be dropped"
            assert "123412341234" not in flat, "Aadhaar-like value must not be stored"

    def test_unknown_headers_needs_mapping(self, admin):
        aid = CREATED["accounts"][0]
        data = _csv_bytes(["Foo", "Bar", "Baz"], [["1", "2", "3"], ["4", "5", "6"]])
        r = admin.post(f"{BASE_URL}/api/portal-sync/accounts/{aid}/upload",
                       files={"file": ("x.csv", data, "text/csv")},
                       data={"data_type": ""}, timeout=60)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["result"].get("needs_mapping") is True


# ---------------- Records / Pending Mapping ----------------
class TestRecords:
    def test_records_pending_mapping_listed(self, admin):
        r = admin.get(f"{BASE_URL}/api/portal-sync/records",
                      params={"state": "mapping", "limit": 50}, timeout=20)
        assert r.status_code == 200
        body = r.json()
        assert "rows" in body and "total" in body
        _assert_no_secrets(body)

    def test_record_counts(self, admin):
        r = admin.get(f"{BASE_URL}/api/portal-sync/records/counts", timeout=20)
        assert r.status_code == 200
        assert isinstance(r.json(), dict)

    def test_runs_listed(self, admin):
        aid = CREATED["accounts"][0]
        r = admin.get(f"{BASE_URL}/api/portal-sync/runs",
                      params={"account_id": aid, "limit": 10}, timeout=20)
        assert r.status_code == 200
        runs = r.json()
        assert isinstance(runs, list) and len(runs) >= 1


# ---------------- Cleanup ----------------
@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    s = _login("admin@finance.app", "Admin@123")
    for aid in CREATED["accounts"]:
        try:
            s.delete(f"{BASE_URL}/api/portal-sync/accounts/{aid}", timeout=20)
        except Exception:
            pass
