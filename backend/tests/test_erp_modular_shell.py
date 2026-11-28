"""Read-only backend tests for the new modular ERP shell.

Covers:
- GET /api/erp/modules       (auth, scoping, stats shape)
- GET /api/erp/dashboard/<m> (all 5 modules, unknown=404, filters, 403 center_id)
- GET /api/erp/search         (short q empty, record isolation, screens optional)
- Center scoping for cmtest_salary (1 center) and test_center_manager (0 centers)
- 401 for unauthenticated calls

STRICTLY READ-ONLY: no writes, no deletes to business data.
"""
from __future__ import annotations
import os
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://invest-analytics-24.preview.emergentagent.com").rstrip("/")

ADMIN = ("admin@finance.app", "Admin@123")
CM_SALARY = ("cmtest_salary@x.com", "Test@1234")
CM_NOCENTER = ("test_center_manager_c6912430@x.com", "Test@1234")
COMPANY_ADMIN = ("companyadmin1@x.com", "Test@1234")
MANAGER = ("kumarshailendra259@gmail.com", "Test@1234")

MODULES = ["center", "finance", "vendor", "hrms", "admin"]


def _login(email: str, password: str) -> requests.Session:
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password}, timeout=30)
    assert r.status_code == 200, f"Login failed for {email}: {r.status_code} {r.text[:200]}"
    # CSRF not required for GETs
    return s


@pytest.fixture(scope="module")
def admin_session():
    return _login(*ADMIN)


@pytest.fixture(scope="module")
def cm_session():
    return _login(*CM_SALARY)


@pytest.fixture(scope="module")
def cm_nocenter_session():
    return _login(*CM_NOCENTER)


# ------------------------------------------------------------------ auth gate
class TestAuthGate:
    def test_modules_requires_auth(self):
        r = requests.get(f"{BASE_URL}/api/erp/modules", timeout=15)
        assert r.status_code == 401

    def test_dashboard_requires_auth(self):
        r = requests.get(f"{BASE_URL}/api/erp/dashboard/finance", timeout=15)
        assert r.status_code == 401

    def test_search_requires_auth(self):
        r = requests.get(f"{BASE_URL}/api/erp/search?q=ab", timeout=15)
        assert r.status_code == 401


# ------------------------------------------------------------------ /modules
class TestModules:
    def test_admin_modules_all_allowed_orgwide(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/erp/modules", timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert data["org_wide"] is True
        assert set(data["modules"].keys()) >= set(MODULES)
        for key in MODULES:
            assert data["modules"][key]["allowed"] is True, f"admin should see {key}"

    def test_admin_module_stats_shape(self, admin_session):
        data = admin_session.get(f"{BASE_URL}/api/erp/modules", timeout=30).json()
        for key in MODULES:
            stat = data["modules"][key].get("stat")
            if stat is not None:
                assert "label" in stat and "value" in stat
                assert isinstance(stat["value"], int)

    def test_cm_salary_modules_scoped(self, cm_session):
        data = cm_session.get(f"{BASE_URL}/api/erp/modules", timeout=30).json()
        assert data["org_wide"] is False, "center_manager must not be org-wide"

    def test_cm_nocenter_modules_loads(self, cm_nocenter_session):
        r = cm_nocenter_session.get(f"{BASE_URL}/api/erp/modules", timeout=30)
        assert r.status_code == 200
        assert r.json()["org_wide"] is False


# ------------------------------------------------------------------ /dashboard
class TestDashboard:
    @pytest.mark.parametrize("mod", MODULES)
    def test_admin_dashboard_each_module(self, admin_session, mod):
        r = admin_session.get(f"{BASE_URL}/api/erp/dashboard/{mod}", timeout=60)
        assert r.status_code == 200, f"{mod}: {r.status_code} {r.text[:200]}"
        body = r.json()
        assert body["module"] == mod
        assert "scope" in body and "kpis" in body and "charts" in body and "panels" in body and "activities" in body
        assert body["scope"]["org_wide"] is True

    def test_unknown_module_404(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/erp/dashboard/doesnotexist", timeout=15)
        assert r.status_code == 404

    def test_cm_salary_dashboard_scope_1(self, cm_session):
        # hrms always allowed with hr.employees? at minimum it should not error.
        r = cm_session.get(f"{BASE_URL}/api/erp/dashboard/hrms", timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert body["scope"]["org_wide"] is False
        assert body["scope"]["centers"] == 1, f"expected centers=1 got {body['scope']}"

    def test_cm_salary_center_dashboard_scope_1(self, cm_session):
        r = cm_session.get(f"{BASE_URL}/api/erp/dashboard/center", timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert body["scope"]["centers"] == 1

    def test_cm_salary_finance_no_income_profit_kpis(self, cm_session):
        r = cm_session.get(f"{BASE_URL}/api/erp/dashboard/finance", timeout=30)
        assert r.status_code == 200
        body = r.json()
        kpi_keys = {k.get("key") for k in body.get("kpis", [])}
        # center_manager must not see org-wide money KPIs
        assert not (kpi_keys & {"income", "expense", "profit"}), f"finance exposed money kpis to CM: {kpi_keys}"

    def test_cm_nocenter_dashboard_zero_centers(self, cm_nocenter_session):
        r = cm_nocenter_session.get(f"{BASE_URL}/api/erp/dashboard/hrms", timeout=30)
        assert r.status_code == 200
        body = r.json()
        assert body["scope"]["centers"] == 0, f"no-center user expected 0, got {body['scope']}"

    def test_cm_salary_unmapped_center_id_403(self, cm_session, admin_session):
        # find a center id not mapped to cm_salary
        ar = admin_session.get(f"{BASE_URL}/api/centers", timeout=30)
        if ar.status_code != 200:
            pytest.skip("cannot list centers as admin")
        all_centers = ar.json() if isinstance(ar.json(), list) else ar.json().get("centers", [])
        cm_modules = cm_session.get(f"{BASE_URL}/api/erp/modules").json()
        # cm_salary has 1 mapped center per credentials file
        mapped = "10751714-23a9-4afc-96d6-66b0640ac94f"
        unmapped = None
        for c in all_centers:
            cid = c.get("id") or c.get("center_id")
            if cid and cid != mapped:
                unmapped = cid
                break
        if not unmapped:
            pytest.skip("no unmapped center found")
        r = cm_session.get(f"{BASE_URL}/api/erp/dashboard/hrms", params={"center_id": unmapped}, timeout=30)
        assert r.status_code == 403, f"expected 403 for unmapped center, got {r.status_code}: {r.text[:200]}"

    def test_admin_dashboard_with_fy_filter(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/erp/dashboard/finance?fy=2024-25", timeout=30)
        assert r.status_code == 200


# ------------------------------------------------------------------ /search
class TestSearch:
    def test_empty_q_returns_empty_groups(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/erp/search?q=a", timeout=15)
        assert r.status_code == 200
        data = r.json()
        assert data["groups"] == []

    def test_admin_search_returns_groups(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/erp/search?q=ra", timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert "groups" in data
        assert isinstance(data["groups"], list)

    def test_cm_search_scoped_no_leak(self, cm_session, admin_session):
        """CM must not see records absent from admin's mapped-center view."""
        q = "a"  # too short; use 2 chars
        q = "sh"
        a = admin_session.get(f"{BASE_URL}/api/erp/search?q={q}", timeout=30).json()
        c = cm_session.get(f"{BASE_URL}/api/erp/search?q={q}", timeout=30).json()
        admin_total = sum(len(g.get("items", [])) for g in a.get("groups", []))
        cm_total = sum(len(g.get("items", [])) for g in c.get("groups", []))
        # cm_total should be <= admin_total (scoped subset) for all groups
        assert cm_total <= admin_total, f"CM results ({cm_total}) exceed admin ({admin_total}) — possible leak"

    def test_cm_nocenter_search_empty_or_vendor_only(self, cm_nocenter_session):
        r = cm_nocenter_session.get(f"{BASE_URL}/api/erp/search?q=sh", timeout=30)
        assert r.status_code == 200
        data = r.json()
        # should not raise; no staff/candidate/batch records should surface (user has 0 centers)
        for g in data.get("groups", []):
            if g["type"] in {"candidate", "batch", "staff"}:
                assert g["items"] == [], f"no-center user got {g['type']} results: {g['items']}"


# ------------------------------------------------------------------ bookmark URLs still reachable (just 200/redirect of underlying APIs)
class TestOldApisStillWork:
    """Spot check a handful of APIs that old bookmark pages depend on."""

    @pytest.mark.parametrize("path", [
        "/api/transactions",
        "/api/vendors",
        "/api/staff",
        "/api/batches",
        "/api/centers",
    ])
    def test_admin_get_ok(self, admin_session, path):
        r = admin_session.get(f"{BASE_URL}{path}", timeout=30)
        assert r.status_code in (200, 204), f"{path}: {r.status_code} {r.text[:120]}"
