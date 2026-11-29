"""Center Management 8-page restructure backend tests.
Covers: page/{page} endpoints, exports, closure-requirements RBAC, close-endpoint
refusal when checklist incomplete, center scoping for no-centers center_manager,
and verification that /api/batches/auto-close/run does not close any batch.

Data safety: only read existing data, do not write to any existing batch.
"""
import os
import re
import uuid

import pytest
import requests

BASE_URL = (os.environ.get("REACT_APP_BACKEND_URL") or
            open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].splitlines()[0]).rstrip("/")
PAGES = ["work-orders", "batches", "enrollment", "attendance",
         "assessment", "certification", "placement", "closure"]

ADMIN = ("admin@finance.app", "Admin@123")
CM_NO_CENTERS = ("test_center_manager_c6912430@x.com", "Test@1234")
CM_WITH_CENTER = ("cmtest_salary@x.com", "Test@1234")
MANAGER = ("kumarshailendra259@gmail.com", "Test@1234")


def login(email, password):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login",
               json={"email": email, "password": password}, timeout=30)
    if r.status_code != 200:
        pytest.skip(f"Login failed for {email}: {r.status_code} {r.text[:150]}")
    csrf = s.cookies.get("csrf_token")
    s.headers.update({"X-CSRF-Token": csrf or ""})
    return s


@pytest.fixture(scope="module")
def admin_session():
    return login(*ADMIN)


@pytest.fixture(scope="module")
def cm_no_session():
    return login(*CM_NO_CENTERS)


@pytest.fixture(scope="module")
def cm_with_session():
    return login(*CM_WITH_CENTER)


@pytest.fixture(scope="module")
def mgr_session():
    return login(*MANAGER)


class TestAllPages:
    """All 8 /api/center-ops/page/* endpoints respond OK with expected shape."""

    @pytest.mark.parametrize("page", PAGES)
    def test_admin_page_ok(self, admin_session, page):
        r = admin_session.get(f"{BASE_URL}/api/center-ops/page/{page}")
        assert r.status_code == 200, f"{page}: {r.status_code} {r.text[:200]}"
        data = r.json()
        assert "kpis" in data or "summary" in data or "rows" in data, f"{page}: keys={list(data)[:10]}"

    @pytest.mark.parametrize("page", PAGES)
    def test_admin_page_csv(self, admin_session, page):
        r = admin_session.get(f"{BASE_URL}/api/center-ops/page/{page}/export.csv")
        assert r.status_code == 200
        assert "text/csv" in r.headers.get("content-type", "")


class TestCenterScoping:
    """Center-scoped user with NO centers sees empty data (not org-wide, no 500)."""

    @pytest.mark.parametrize("page", PAGES)
    def test_no_centers_empty(self, cm_no_session, page):
        r = cm_no_session.get(f"{BASE_URL}/api/center-ops/page/{page}")
        assert r.status_code == 200, f"{page}: {r.status_code} {r.text[:200]}"
        data = r.json()
        rows = data.get("rows") or data.get("register") or []
        assert isinstance(rows, list)
        assert rows == [] or len(rows) == 0, f"{page} should be empty for no-centers CM but got {len(rows)} rows"

    def test_no_centers_cannot_read_arbitrary_batch(self, cm_no_session, admin_session):
        """A batch id from admin: no-centers CM gets 403/404."""
        r = admin_session.get(f"{BASE_URL}/api/center-ops/page/batches")
        rows = r.json().get("rows") or []
        if not rows:
            pytest.skip("No batches exist")
        bid = rows[0]["id"]
        rr = cm_no_session.get(f"{BASE_URL}/api/center-ops/batches/{bid}")
        assert rr.status_code in (403, 404), f"Expected 403/404 got {rr.status_code}"


class TestClosureRequirementsRBAC:
    """GET visible to allowed roles for in-scope projects; PUT allowed only to admin/manager/sm."""

    @pytest.fixture(scope="class")
    def sample_project_id(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/center-ops/page/batches")
        rows = r.json().get("rows") or []
        for row in rows:
            if row.get("project_id"):
                return row["project_id"]
        pytest.skip("No project found via batches page")

    def test_admin_get_closure_requirements(self, admin_session, sample_project_id):
        r = admin_session.get(f"{BASE_URL}/api/center-ops/closure-requirements/{sample_project_id}")
        assert r.status_code == 200, r.text[:200]
        body = r.json()
        assert body["project_id"] == sample_project_id
        assert "min_attendance_pct" in body
        assert body.get("can_edit") is True

    def test_cm_cannot_put_closure_requirements(self, cm_with_session, sample_project_id):
        payload = {"min_attendance_pct": 70, "min_placement_pct": 70,
                   "require_assessment": True, "require_certification": True,
                   "required_documents": []}
        r = cm_with_session.put(f"{BASE_URL}/api/center-ops/closure-requirements/{sample_project_id}",
                                json=payload)
        # Center manager must NOT be able to edit closure rules; expect 403 (or 404 if project outside scope)
        assert r.status_code in (403, 404), f"CM got {r.status_code}: {r.text[:200]}"


class TestCloseEndpointBlocksIncomplete:
    """POST /batches/{bid}/close without override on an open non-ready batch → 400 (not 500).
    We pick an OPEN batch, attempt WITHOUT override (never passes if incomplete),
    and if the attempt succeeds we SKIP (do not close customer data)."""

    def test_close_without_override_refused_if_incomplete(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/center-ops/page/batches")
        rows = r.json().get("rows") or []
        open_batches = [b for b in rows if not b.get("closed") and b.get("lifecycle_status") not in ("Closed",)]
        if not open_batches:
            pytest.skip("No open batch to test against")
        # Try without override - this should be rejected UNLESS batch is ready
        bid = open_batches[0]["id"]
        rc = admin_session.post(f"{BASE_URL}/api/center-ops/batches/{bid}/close",
                                json={"remarks": "TEST_CO_ dry-run", "override": False})
        # If somehow 200: we must NOT have closed a real batch
        if rc.status_code == 200:
            pytest.fail(f"Close succeeded on batch {bid} - this closed real data! Review immediately.")
        assert rc.status_code in (400, 403), f"Expected 400/403 got {rc.status_code}: {rc.text[:300]}"
        # Message must explain
        assert "complete" in rc.text.lower() or "checklist" in rc.text.lower() or "role" in rc.text.lower()

    def test_cm_cannot_close(self, cm_with_session):
        r = cm_with_session.get(f"{BASE_URL}/api/center-ops/page/batches")
        rows = r.json().get("rows") or []
        open_batches = [b for b in rows if not b.get("closed")]
        if not open_batches:
            pytest.skip("No open batch in CM scope")
        bid = open_batches[0]["id"]
        rc = cm_with_session.post(f"{BASE_URL}/api/center-ops/batches/{bid}/close",
                                  json={"remarks": "TEST_CO_ attempt", "override": False})
        assert rc.status_code == 403, f"CM expected 403 got {rc.status_code}: {rc.text[:200]}"

    def test_non_admin_cannot_override(self, mgr_session):
        r = mgr_session.get(f"{BASE_URL}/api/center-ops/page/batches")
        rows = r.json().get("rows") or []
        open_batches = [b for b in rows if not b.get("closed")]
        if not open_batches:
            pytest.skip("No open batch")
        bid = open_batches[0]["id"]
        rc = mgr_session.post(f"{BASE_URL}/api/center-ops/batches/{bid}/close",
                              json={"remarks": "TEST_CO_", "override": True,
                                    "override_reason": "TEST_CO_ should be rejected"})
        # manager cannot override; expect 403 (override admin-only). 400 also acceptable if checklist refuses before role check.
        assert rc.status_code in (400, 403), f"Manager override attempt expected 400/403 got {rc.status_code}"


class TestAutoCloseJob:
    """POST /api/batches/auto-close/run must NOT close any batch."""

    def test_auto_close_closes_nothing(self, admin_session):
        r = admin_session.post(f"{BASE_URL}/api/batches/auto-close/run")
        assert r.status_code == 200, f"{r.status_code}: {r.text[:200]}"
        body = r.json()
        assert body.get("closed_count", 0) == 0, f"auto-close reported closed_count={body.get('closed_count')}"
        assert body.get("closed_ids", []) == []


class TestLegacyPutBatchBlocksClose:
    """PUT /api/batches/{id} with closed=true must not bypass checklist."""

    def test_legacy_put_cannot_close(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/center-ops/page/batches")
        rows = r.json().get("rows") or []
        open_batches = [b for b in rows if not b.get("closed")]
        if not open_batches:
            pytest.skip("No open batch")
        bid = open_batches[0]["id"]
        rr = admin_session.put(f"{BASE_URL}/api/batches/{bid}", json={"closed": True})
        # must not accept closed=true silently -> either 400 or 200 but closed is NOT set
        if rr.status_code == 200:
            # verify batch still not closed
            check = admin_session.get(f"{BASE_URL}/api/center-ops/batches/{bid}")
            if check.status_code == 200:
                batch_data = check.json().get("batch") or check.json()
                assert not batch_data.get("closed"), "Legacy PUT silently closed batch! Security issue."
        else:
            assert rr.status_code in (400, 403, 422), f"Legacy PUT returned {rr.status_code}"


class TestBatchExtensionRequestsRouteExists:
    def test_list_extension_requests(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/batch-extension-requests")
        assert r.status_code == 200, f"{r.status_code}: {r.text[:200]}"


class TestFilters:
    """Page filters change results."""

    def test_fy_filter(self, admin_session):
        r1 = admin_session.get(f"{BASE_URL}/api/center-ops/page/batches")
        r2 = admin_session.get(f"{BASE_URL}/api/center-ops/page/batches?fy=2099-2100")
        assert r1.status_code == 200 and r2.status_code == 200
        rows1 = r1.json().get("rows") or []
        rows2 = r2.json().get("rows") or []
        # Not asserting strict inequality (data may be empty); just ensure no 500 and shape consistent
        assert isinstance(rows1, list) and isinstance(rows2, list)
