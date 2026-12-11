# Unified Super Admin / Company Admin — supplementary API checks (not covered by unified_admin.py)
import os
import uuid
import pytest
import requests

BASE_URL = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env")
            if l.startswith("REACT_APP_BACKEND_URL")][0].rstrip("/")
API = BASE_URL + "/api"
CA_EMAIL, CA_PASS = "ca.unified@finance.app", "CaUnified@2026"
TAG = uuid.uuid4().hex[:6]


def _sess(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=60)
    if r.status_code != 200:
        pytest.skip(f"login failed {email}: {r.status_code} {r.text[:200]}")
    s.headers["X-CSRF-Token"] = s.cookies.get("csrf_token") or ""
    return s


@pytest.fixture(scope="module")
def sa():
    return _sess("admin@finance.app", "Admin@123")


@pytest.fixture(scope="module")
def ca():
    return _sess(CA_EMAIL, CA_PASS)


@pytest.fixture(scope="module")
def ca_me(ca):
    r = ca.get(f"{API}/auth/me", timeout=60)
    assert r.status_code == 200
    return r.json()


# --- identity ---
def test_ca_identity(ca_me):
    print(ca_me.get("role"), ca_me.get("company_id"))
    assert ca_me.get("role") == "company_admin"
    assert ca_me.get("company_id")


# --- ERP module dashboards render for CA ---
@pytest.mark.parametrize("mod", ["center", "finance", "vendor", "hrms", "admin"])
def test_ca_module_dashboard(ca, mod):
    r = ca.get(f"{API}/erp/dashboard/{mod}", timeout=90)
    assert r.status_code == 200, r.text[:300]


def test_ca_modules_list(ca, sa):
    a = ca.get(f"{API}/erp/modules", timeout=60)
    b = sa.get(f"{API}/erp/modules", timeout=60)
    assert a.status_code == 200 and b.status_code == 200
    print("CA modules:", a.json())
    print("SA modules:", b.json())


# --- admin dashboard counts scoped ---
def test_admin_dashboard_counts(ca, sa):
    a = ca.get(f"{API}/erp/dashboard/admin", timeout=90).json()
    b = sa.get(f"{API}/erp/dashboard/admin", timeout=90).json()
    print("CA admin dash:", str(a)[:800])
    print("SA admin dash:", str(b)[:800])
    assert str(a) != str(b)


# --- /api/admin/* maintenance endpoints blocked ---
@pytest.mark.parametrize("method,path", [
    ("post", "/admin/backfill-financial-year"),
    ("get", "/admin/mess-partner-audit"),
    ("post", "/admin/mess-partner-audit/fix"),
    ("post", "/admin/normalize-txn-dates"),
])
def test_admin_maintenance_blocked(ca, method, path):
    r = getattr(ca, method)(f"{API}{path}", timeout=60)
    assert r.status_code == 403, f"{path} -> {r.status_code}"


# --- privilege escalation ---
@pytest.mark.parametrize("role", ["admin", "super_admin", "company_admin"])
def test_ca_cannot_create_admin_roles(ca, role):
    r = ca.post(f"{API}/auth/users", json={"email": f"zztest.{role}.{TAG}@x.com", "password": "Zz@123456",
                                            "name": "ZZTEST esc", "role": role}, timeout=60)
    assert r.status_code == 403, f"{role} -> {r.status_code} {r.text[:200]}"


# --- login history scoped ---
def test_login_history_scoped(ca, ca_me):
    users = ca.get(f"{API}/auth/users", timeout=60).json()
    ids = {u["id"] for u in users}
    for u in users:
        assert u.get("company_id") == ca_me["company_id"], u.get("email")
    logs = ca.get(f"{API}/auth/login-history", timeout=60).json()
    print("users", len(users), "logs", len(logs))
    assert all(l.get("user_id") in ids for l in logs)


def test_login_history_foreign_user_403(ca, sa):
    r = ca.get(f"{API}/auth/login-history", params={"email": "admin@finance.app"}, timeout=60)
    assert r.status_code == 200
    assert r.json() == []
    sa_me = sa.get(f"{API}/auth/me", timeout=60).json()
    r = ca.get(f"{API}/auth/login-history", params={"user_id": sa_me["id"]}, timeout=60)
    assert r.status_code == 403


# --- company-scoped role matrix doesn't bleed into global ---
def test_rbac_company_scoped(ca, sa):
    before = sa.get(f"{API}/rbac/permissions/hr", timeout=60).json()["permissions"]
    bmap = {p["menu_id"]: p for p in before}
    menu = "hr.payroll" if "hr.payroll" in bmap else before[0]["menu_id"]
    r = ca.put(f"{API}/rbac/permissions/hr", json={"permissions": [
        {"menu_id": menu, "can_view": False, "can_create": False, "can_edit": False, "can_delete": False,
         "can_approve": False, "can_export": False, "can_print": False}]}, timeout=60)
    assert r.status_code == 200, r.text
    try:
        ca_view = {p["menu_id"]: p for p in ca.get(f"{API}/rbac/permissions/hr", timeout=60).json()["permissions"]}
        assert ca_view[menu]["can_view"] is False
        after = {p["menu_id"]: p for p in sa.get(f"{API}/rbac/permissions/hr", timeout=60).json()["permissions"]}
        assert after == bmap, "Super Admin global matrix for hr changed"
        audit = ca.get(f"{API}/rbac/audit", params={"role_key": "hr"}, timeout=60).json()
        print("CA audit rows:", len(audit))
    finally:
        rr = ca.post(f"{API}/rbac/permissions/hr/reset", timeout=60)
        assert rr.status_code == 200
    after2 = {p["menu_id"]: p for p in sa.get(f"{API}/rbac/permissions/hr", timeout=60).json()["permissions"]}
    assert after2 == bmap, "CA reset altered global matrix"


def test_rbac_audit_visible_to_ca_after_save(ca):
    # CA's own permission changes should appear in its audit log
    ca.put(f"{API}/rbac/permissions/hr", json={"permissions": [
        {"menu_id": "hr.payroll", "can_view": False, "can_create": False, "can_edit": False, "can_delete": False,
         "can_approve": False, "can_export": False, "can_print": False}]}, timeout=60)
    try:
        audit = ca.get(f"{API}/rbac/audit", params={"role_key": "hr"}, timeout=60).json()
        assert len(audit) > 0, "CA saved a change but its audit log is empty"
    finally:
        ca.post(f"{API}/rbac/permissions/hr/reset", timeout=60)


# --- foreign company records unreachable via GET by id ---
def test_ca_foreign_user_not_editable(ca, sa, ca_me):
    users = sa.get(f"{API}/auth/users", timeout=90).json()
    foreign = next((u for u in users if u.get("company_id") and u["company_id"] != ca_me["company_id"]
                    and u.get("role") not in ("admin",)), None)
    assert foreign
    r = ca.patch(f"{API}/auth/users/{foreign['id']}", json={"name": foreign.get("name")}, timeout=60)
    print("patch foreign user:", r.status_code, r.text[:200])
    assert r.status_code in (403, 404)


def test_ca_transactions_scoped(ca, ca_me):
    r = ca.get(f"{API}/transactions", timeout=90)
    assert r.status_code == 200
    data = r.json()
    rows = data if isinstance(data, list) else data.get("items", data.get("transactions", []))
    bad = [t for t in rows if t.get("company_id") and t["company_id"] != ca_me["company_id"]]
    assert not bad, f"{len(bad)} foreign transactions visible"
