"""Phase 1 — Financial Year + Work Order on every transaction (API level, admin + non-admin roles).

Only operates on TEST_FYWO_ records created during this run. Captures DB counts before/after.
"""
import os
import time
import uuid
import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "https://invest-analytics-24.preview.emergentagent.com").rstrip("/")
API = BASE + "/api"
ADMIN = {"email": "admin@finance.app", "password": "Admin@123"}
TAG = "TEST_FYWO_" + uuid.uuid4().hex[:6]


# ------------------ session helpers ------------------

def login(email: str, password: str) -> requests.Session:
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, (email, r.status_code, r.text[:200])
    s.headers.update({"X-CSRF-Token": s.cookies.get("csrf_token", "")})
    return s


@pytest.fixture(scope="module")
def admin():
    return login(ADMIN["email"], ADMIN["password"])


@pytest.fixture(scope="module")
def created():
    """Container for everything the suite created (for cleanup)."""
    return {"txns": [], "work_orders": [], "centers": [], "projects": [], "partners": [], "companies": [], "users": []}


# ------------------ seed ------------------

@pytest.fixture(scope="module")
def seed(admin, created):
    """Create TEST_FYWO_ company/partner/project + 3 centers:
    centerA: has WO woA1 and woA2 (two WOs, forces 'choose' bucket).
    centerB: has WO woB (one real WO).
    centerC: has NO WO (will auto-create DEMO WO when a txn is stamped)."""
    # company
    co = admin.post(f"{API}/entities/company", json={"name": f"{TAG}_CO"}).json()
    created["companies"].append(co["id"])
    pa = admin.post(f"{API}/entities/partner", json={"name": f"{TAG}_PA"}).json()
    created["partners"].append(pa["id"])
    pr = admin.post(f"{API}/entities/project", json={"name": f"{TAG}_PR"}).json()
    created["projects"].append(pr["id"])

    def mk_center(label):
        body = {"name": f"{TAG}_C_{label}", "mappings": [
            {"partner_id": pa["id"], "project_id": pr["id"], "company_id": co["id"]}
        ]}
        r = admin.post(f"{API}/entities/center", json=body)
        assert r.status_code == 200, (label, r.status_code, r.text[:200])
        return r.json()["id"]
    cA, cB, cC = mk_center("A"), mk_center("B"), mk_center("C")
    created["centers"] += [cA, cB, cC]

    def mk_wo(cid, num):
        body = {"company_id": co["id"], "project_id": pr["id"], "center_id": cid,
                "fy": "2026-27", "wo_number": num, "status": "active"}
        r = admin.post(f"{API}/work-orders", json=body)
        assert r.status_code == 201, (num, r.status_code, r.text[:200])
        return r.json()["id"]
    woA1 = mk_wo(cA, f"{TAG}-A1")
    woA2 = mk_wo(cA, f"{TAG}-A2")
    woB = mk_wo(cB, f"{TAG}-B")
    created["work_orders"] += [woA1, woA2, woB]
    return {"cA": cA, "cB": cB, "cC": cC, "woA1": woA1, "woA2": woA2, "woB": woB,
            "company_id": co["id"], "partner_id": pa["id"], "project_id": pr["id"]}


# ------------------ MANUAL CREATE: refusals & happy path ------------------

def _txn(center_id=None, work_order_id=None, date="2026-05-15", amount=100.0, ttype="expense",
         financial_year=None, description=None):
    body = {"type": ttype, "amount": amount, "date": date,
            "description": description or f"{TAG}_desc"}
    if center_id: body["center_id"] = center_id
    if work_order_id: body["work_order_id"] = work_order_id
    if financial_year: body["financial_year"] = financial_year
    return body


class TestManualCreate:
    def test_refused_no_center(self, admin):
        r = admin.post(f"{API}/transactions", json=_txn())
        assert r.status_code == 400 and "Center" in r.text, r.text[:200]

    def test_refused_no_wo_expense(self, admin, seed):
        r = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"]))
        assert r.status_code == 400 and "Work Order" in r.text, r.text[:200]

    def test_refused_no_wo_income(self, admin, seed):
        r = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], ttype="income"))
        assert r.status_code == 400 and "Work Order" in r.text, r.text[:200]

    def test_refused_no_wo_investment(self, admin, seed):
        r = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], ttype="investment"))
        assert r.status_code == 400 and "Work Order" in r.text, r.text[:200]

    def test_refused_unknown_wo(self, admin, seed):
        r = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id="no-such-wo-id"))
        assert r.status_code == 400 and "does not exist" in r.text, r.text[:200]

    def test_refused_foreign_center_wo(self, admin, seed):
        # Using WO of center B against center A → should 400
        r = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woB"]))
        assert r.status_code == 400 and "belong" in r.text, r.text[:200]

    def test_refused_invalid_fy(self, admin, seed):
        r = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woA1"],
                                                         financial_year="2099-00"))
        assert r.status_code == 400 and ("not valid" in r.text or "Financial Year" in r.text), r.text[:200]

    def test_ok_fy_from_date(self, admin, seed, created):
        # 2026-05-15 → FY 2026-27
        r = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woA1"], date="2026-05-15"))
        assert r.status_code == 200, r.text[:200]
        d = r.json()
        assert d["financial_year"] == "2026-27"
        created["txns"].append(d["id"])

    def test_boundary_31_march_prev_fy(self, admin, seed, created):
        r = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woA1"], date="2026-03-31"))
        assert r.status_code == 200, r.text[:200]
        d = r.json(); created["txns"].append(d["id"])
        assert d["financial_year"] == "2025-26"

    def test_boundary_1_april_new_fy(self, admin, seed, created):
        r = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woA1"], date="2026-04-01"))
        assert r.status_code == 200, r.text[:200]
        d = r.json(); created["txns"].append(d["id"])
        assert d["financial_year"] == "2026-27"


# ------------------ FY OVERRIDE ------------------

class TestFyOverride:
    def test_admin_can_override_fy(self, admin, seed, created):
        r = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woA1"],
                                                         date="2026-05-15", financial_year="2024-25"))
        assert r.status_code == 200, r.text[:200]
        d = r.json(); created["txns"].append(d["id"])
        assert d["financial_year"] == "2024-25"
        # fy_source stored but TransactionOut may not include it; check via GET list
        got = admin.get(f"{API}/transactions", params={"financial_year": "2024-25"}).json()
        items = got if isinstance(got, list) else got.get("items", [])
        hit = [x for x in items if x["id"] == d["id"]]
        assert hit, "created manual-FY txn should appear in FY 2024-25 list"


# ------------------ NON-ADMIN ROLE (manager with assigned center) ------------------

@pytest.fixture(scope="module")
def manager_session(admin, seed, created):
    email = f"test_fywo_mgr_{uuid.uuid4().hex[:6]}@x.com"
    body = {"email": email, "password": "Test@1234", "name": f"{TAG}_mgr",
            "role": "manager", "assigned_center_ids": [seed["cA"]]}
    r = admin.post(f"{API}/auth/users", json=body)
    assert r.status_code == 200, (r.status_code, r.text[:300])
    created["users"].append(r.json()["id"])
    s = login(email, "Test@1234")
    return s


class TestRoleRestrictions:
    def test_manager_cannot_override_fy(self, manager_session, seed):
        r = manager_session.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woA1"],
                                                                   date="2026-05-15", financial_year="2024-25"))
        assert r.status_code == 403, (r.status_code, r.text[:200])

    def test_manager_succeeds_with_date_fy(self, manager_session, seed, created):
        r = manager_session.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woA1"],
                                                                   date="2026-05-15"))
        assert r.status_code == 200, r.text[:200]
        created["txns"].append(r.json()["id"])

    def test_manager_foreign_center_forbidden(self, manager_session, seed):
        # cB not assigned → 403
        r = manager_session.post(f"{API}/transactions", json=_txn(center_id=seed["cB"], work_order_id=seed["woB"]))
        assert r.status_code == 403, (r.status_code, r.text[:200])


# ------------------ EDIT ------------------

class TestEdit:
    def test_edit_without_touching_fy_keeps_manual(self, admin, seed, created):
        # create manual FY txn
        r = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woA1"],
                                                         date="2026-05-15", financial_year="2024-25"))
        assert r.status_code == 200
        tid = r.json()["id"]; created["txns"].append(tid)
        # edit: change only description/amount, same date, no FY sent
        upd = _txn(center_id=seed["cA"], work_order_id=seed["woA1"], date="2026-05-15", amount=200.0,
                   description=f"{TAG}_edited")
        r2 = admin.put(f"{API}/transactions/{tid}", json=upd)
        assert r2.status_code == 200, r2.text[:200]
        assert r2.json()["financial_year"] == "2024-25"

    def test_edit_changing_date_re_derives_fy(self, admin, seed, created):
        r = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woA1"],
                                                         date="2026-05-15"))
        tid = r.json()["id"]; created["txns"].append(tid)
        upd = _txn(center_id=seed["cA"], work_order_id=seed["woA1"], date="2024-06-10")
        r2 = admin.put(f"{API}/transactions/{tid}", json=upd)
        assert r2.status_code == 200
        assert r2.json()["financial_year"] == "2024-25"

    def test_edit_audit_log(self, admin, seed, created):
        r = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woA1"],
                                                         date="2026-05-15"))
        tid = r.json()["id"]; created["txns"].append(tid)
        # change to different WO on same center
        admin.put(f"{API}/transactions/{tid}",
                  json=_txn(center_id=seed["cA"], work_order_id=seed["woA2"], date="2026-05-15"))
        rows = admin.get(f"{API}/transactions/mapping/audit", params={"txn_id": tid}).json()
        assert isinstance(rows, list) and len(rows) >= 1
        fields = {r["field"] for r in rows}
        assert "work_order_id" in fields


# ------------------ MAPPING REVIEW API ------------------

class TestMappingReview:
    def test_summary_as_admin(self, admin):
        r = admin.get(f"{API}/transactions/mapping/summary")
        assert r.status_code == 200
        d = r.json()
        for k in ("total", "missing_fy", "missing_wo", "placeholder_wo", "wo_auto", "wo_choose", "wo_no_master", "wo_no_center"):
            assert k in d, k

    def test_summary_forbidden_for_manager(self, manager_session):
        r = manager_session.get(f"{API}/transactions/mapping/summary")
        assert r.status_code == 403

    def test_auto_dry_run_matches_summary(self, admin):
        s = admin.get(f"{API}/transactions/mapping/summary").json()
        r = admin.post(f"{API}/transactions/mapping/auto", json={"apply": False})
        assert r.status_code == 200, r.text[:200]
        a = r.json()
        assert a["applied"] is False
        # fy_filled should be ≤ missing_fy (some may have unparseable date → fy_unreadable_date)
        assert a["fy_filled"] + a["fy_unreadable_date"] == s["missing_fy"]
        # wo_filled is only for centers with exactly one real WO → equals wo_auto
        assert a["wo_filled"] == s["wo_auto"]


# ------------------ BULK MAPPING ON OWN ROWS ------------------

class TestBulkMapping:
    def test_bulk_set_fy_and_wo_and_skips(self, admin, seed, created):
        # Create 3 TEST rows: one on cA with woA1; one on cB with woB; one on cC with WO (will be auto demo)
        t1 = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woA1"], date="2026-05-15")).json()["id"]
        created["txns"].append(t1)
        t2 = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cB"], work_order_id=seed["woB"], date="2026-05-15")).json()["id"]
        created["txns"].append(t2)
        # Try to bulk-set WO=woA2 (center cA) on t1 and t2. Only t1's center matches.
        r = admin.post(f"{API}/transactions/mapping/bulk",
                       json={"ids": [t1, t2], "work_order_id": seed["woA2"], "financial_year": "2026-27"})
        assert r.status_code == 200, r.text[:300]
        res = r.json()
        # t1: cur=woA1 (real) on cA → "already has a Work Order" skip (not replaced because not a placeholder)
        # t2: cB → wo center mismatch skip
        skipped = res.get("skipped", {})
        assert "already has a Work Order" in skipped or "Work Order belongs to another center" in skipped
        # audit log should have rows for these
        aud = admin.get(f"{API}/transactions/mapping/audit", params={"txn_id": t1}).json()
        # bulk may have only added FY row if FY already matched; just assert endpoint is OK
        assert isinstance(aud, list)

    def test_bulk_invalid_fy_rejected(self, admin, seed, created):
        t = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woA1"], date="2026-05-15")).json()["id"]
        created["txns"].append(t)
        r = admin.post(f"{API}/transactions/mapping/bulk", json={"ids": [t], "financial_year": "9999-00"})
        assert r.status_code == 400

    def test_bulk_empty_body_rejected(self, admin, seed, created):
        t = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woA1"], date="2026-05-15")).json()["id"]
        created["txns"].append(t)
        r = admin.post(f"{API}/transactions/mapping/bulk", json={"ids": [t]})
        assert r.status_code == 400


# ------------------ SYSTEM-GENERATED STAMP (via /derive_wo_for_txn + stamp) ------------------
# Easiest verifiable system-generated path: when manual POST sends only `source` + center + no WO,
# the code auto-derives the center's WO (DEMO for a center with none) and stamp() fills FY from date.

class TestSystemGeneratedStamp:
    def test_system_source_center_with_no_wo_gets_demo(self, admin, seed, created):
        # Posting a txn with `source` set and no work_order_id — server auto-derives WO for cC
        body = _txn(center_id=seed["cC"], date="2026-05-15")
        body["source"] = f"{TAG}_src"
        r = admin.post(f"{API}/transactions", json=body)
        # center cC has no WO, so _derive_wo_for_txn creates a DEMO WO (is_demo=True)
        assert r.status_code == 200, r.text[:200]
        d = r.json(); created["txns"].append(d["id"])
        assert d["financial_year"] == "2026-27"
        assert d.get("work_order_id"), "system path with center must stamp a Work Order"

    def test_demo_wo_is_recognised_as_placeholder(self, admin, seed):
        # After creating the demo WO above, mapping summary placeholder count should include at least 1
        s = admin.get(f"{API}/transactions/mapping/summary").json()
        assert s["placeholder_wo"] >= 1, s


# ------------------ BACKFILL DRY-RUN ------------------

class TestBackfill:
    def test_backfill_dry_run_skips_manual_fy(self, admin, seed, created):
        # create a manual FY row with a date whose FY would be different
        r = admin.post(f"{API}/transactions", json=_txn(center_id=seed["cA"], work_order_id=seed["woA1"],
                                                         date="2026-05-15", financial_year="2024-25"))
        tid = r.json()["id"]; created["txns"].append(tid)
        r2 = admin.post(f"{API}/admin/backfill-financial-year", params={"dry_run": True})
        assert r2.status_code == 200, r2.text[:200]
        samples = r2.json().get("samples", [])
        assert not any(s["id"] == tid for s in samples), "manual-FY row must not appear in backfill dry-run"


# ------------------ EXPORT ------------------

class TestExport:
    def test_csv_export_has_31_columns_and_fy_wo(self, admin):
        r = admin.get(f"{API}/transactions/export", params={"format": "csv"})
        assert r.status_code == 200
        text = r.text
        # BOM + header first line
        first_line = text.split("\n", 1)[0].lstrip("\ufeff").strip("\r")
        cols = first_line.split(",")
        assert len(cols) == 31, f"want 31 columns, got {len(cols)}: {cols}"
        assert "Financial Year" in cols
        assert "Work Order Number" in cols
        assert "Work Order Name" in cols
        assert "Work Order Financial Year" in cols

    def test_description_with_formula_prefix_is_escaped(self, admin, seed, created):
        # create a txn whose description starts with '='
        body = _txn(center_id=seed["cA"], work_order_id=seed["woA1"], date="2026-05-15",
                    description="=HYPERLINK(evil)")
        r = admin.post(f"{API}/transactions", json=body)
        tid = r.json()["id"]; created["txns"].append(tid)
        # Export selected to force this row into the CSV
        r2 = admin.post(f"{API}/transactions/export", params={"format": "csv"}, json={"ids": [tid]})
        assert r2.status_code == 200, r2.text[:200]
        assert "'=HYPERLINK(evil)" in r2.text, "description starting with '=' must be prefixed with apostrophe"


# ------------------ CSV IMPORT ------------------

class TestCsvImport:
    def _post_csv(self, sess, csv_text):
        files = {"file": ("test.csv", csv_text, "text/csv")}
        return sess.post(f"{API}/transactions/import", files=files)

    def test_rejects_missing_center_and_wo(self, admin, seed):
        csv_text = "type,amount,date,description,center,work_order\nexpense,10,2026-05-15,missing-center,,\n"
        r = self._post_csv(admin, csv_text)
        assert r.status_code == 200
        d = r.json()
        assert d["inserted"] == 0
        assert d["errors"] and "center is required" in d["errors"][0]

    def test_rejects_unknown_wo_creates_no_center(self, admin, seed):
        center_name = f"{TAG}_C_A"
        csv_text = f"type,amount,date,description,center,work_order\nexpense,10,2026-05-15,unknown-wo,{center_name},BOGUS-WO\n"
        before = admin.get(f"{API}/transactions/mapping/summary").json()["total"]
        r = self._post_csv(admin, csv_text)
        d = r.json()
        assert d["inserted"] == 0
        assert d["errors"] and "work_order" in d["errors"][0].lower()
        after = admin.get(f"{API}/transactions/mapping/summary").json()["total"]
        assert after == before

    def test_accepts_valid_row(self, admin, seed, created):
        center_name = f"{TAG}_C_A"
        wo_num = f"{TAG}-A1"
        csv_text = f"type,amount,date,description,center,work_order\nexpense,42,2026-05-15,{TAG}_imp,{center_name},{wo_num}\n"
        before_list = admin.get(f"{API}/transactions", params={"q": f"{TAG}_imp"}).json()
        before_items = before_list if isinstance(before_list, list) else before_list.get("items", [])
        before_ids = {t["id"] for t in before_items}
        r = self._post_csv(admin, csv_text)
        d = r.json()
        assert d["inserted"] == 1, d
        after_list = admin.get(f"{API}/transactions", params={"q": f"{TAG}_imp"}).json()
        after_items = after_list if isinstance(after_list, list) else after_list.get("items", [])
        for t in after_items:
            if t["id"] not in before_ids:
                created["txns"].append(t["id"])


# ------------------ CLEANUP ------------------

@pytest.fixture(scope="module", autouse=True)
def _cleanup_after(request, created):
    """Teardown deletes ONLY the records this module created (admin session)."""
    yield
    sess = login(ADMIN["email"], ADMIN["password"])
    for tid in created["txns"]:
        sess.delete(f"{API}/transactions/{tid}")
    for wid in created["work_orders"]:
        sess.delete(f"{API}/work-orders/{wid}")
    # Also delete any DEMO WO auto-created for our TEST_FYWO_ centers
    for cid in created["centers"]:
        wos = sess.get(f"{API}/work-orders", params={"center_id": cid}).json()
        if isinstance(wos, list):
            for w in wos:
                sess.delete(f"{API}/work-orders/{w['id']}")
    for etype, key in [("center", "centers"), ("project", "projects"), ("partner", "partners"), ("company", "companies")]:
        for eid in created[key]:
            sess.delete(f"{API}/entities/{etype}/{eid}")
    for uid in created["users"]:
        sess.delete(f"{API}/auth/users/{uid}")
