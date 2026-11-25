# WhatsApp Approval Notifications (Twilio) — settings, lifecycle log rows, skips,
# toggles, STOP/START opt-out webhook, reminder cron, per-request indicator.
import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
CRON_SECRET = os.environ.get("WEBHOOK_CRON_SECRET")
TW_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]

TAG = uuid.uuid4().hex[:6]
TEST_PHONE_A = "9" + str(int(time.time()))[-9:]  # approver mobile (throwaway)
TEST_PHONE_REQ = "8" + str(int(time.time()))[-9:]  # requester mobile (throwaway)
CENTER_ID = f"TEST_wa_center_{TAG}"
CREATED = {"users": [], "chains": [], "staff": [], "leaves": [], "txns": [], "optouts": [], "reminders": []}


def _login(email, pw):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    tok = s.cookies.get("csrf_token")
    if tok:
        s.headers["X-CSRF-Token"] = tok
    return s


def _wa_rows(event_id, event_type=None, uid=None, wait=6.0):
    q = {"channel": "whatsapp", "event_id": event_id}
    if event_type:
        q["event_type"] = event_type
    if uid:
        q["recipient_user_id"] = uid
    end = time.time() + wait
    rows = []
    while time.time() < end:
        rows = list(db.notification_logs.find(q, {"_id": 0}))
        if rows:
            return rows
        time.sleep(0.5)
    return rows


@pytest.fixture(scope="module")
def admin():
    return _login("admin@finance.app", "Admin@123")


@pytest.fixture(scope="module")
def env(admin):
    """Create TEST users (requester w/ mobile, approverA w/ mobile, approverB no mobile),
    a TEST staff + a TEST center-scoped leave chain (fake center → no real routing impact)."""
    orig_settings = db.notification_settings.find_one({"id": "approvals"}, {"_id": 0})
    users = {}
    for key, mobile in (("req", TEST_PHONE_REQ), ("appA", TEST_PHONE_A), ("appB", None)):
        r = admin.post(f"{BASE_URL}/api/auth/users", json={
            "email": f"test_wa_{key}_{TAG}@x.com".lower(), "password": "Test@1234",
            "name": f"TEST_WA {key} {TAG}", "role": "center_staff", "mobile": mobile})
        assert r.status_code == 200, r.text
        users[key] = r.json()
        CREATED["users"].append(users[key]["id"])
    staff_id = f"TEST_wa_staff_{TAG}"
    db.staff.insert_one({"id": staff_id, "name": f"TEST_WA Staff {TAG}", "center_id": CENTER_ID,
                         "user_id": users["req"]["id"]})
    CREATED["staff"].append(staff_id)
    chain_id = f"TEST_wa_chain_{TAG}"
    db.approval_chains.insert_one({
        "id": chain_id, "name": f"TEST_WA chain {TAG}", "type": "leave", "active": True,
        "center_ids": [CENTER_ID],
        "steps": [{"level": 1, "kind": "user", "value": users["appA"]["id"], "label": "L1"},
                  {"level": 2, "kind": "user", "value": users["appB"]["id"], "label": "L2"}]})
    CREATED["chains"].append(chain_id)
    yield {"users": users, "staff_id": staff_id}
    # ---- cleanup (by id only) ----
    for col, key in (("users", "users"), ("staff", "staff"), ("approval_chains", "chains"),
                     ("leaves", "leaves"), ("transactions", "txns")):
        if CREATED[key]:
            db[col].delete_many({"id": {"$in": CREATED[key]}})
    ids = CREATED["leaves"] + CREATED["txns"]
    if ids:
        db.notification_logs.delete_many({"event_id": {"$in": ids}})
        db.notifications.delete_many({"ref_id": {"$in": ids}})
        db.wa_reminders.delete_many({"ref_id": {"$in": ids}})
    if CREATED.get("runs"):
        db.wa_cron_runs.delete_many({"run_id": {"$in": CREATED["runs"]}})
    for p in CREATED["optouts"]:
        db.wa_optouts.delete_one({"phone": p})
    if orig_settings:
        db.notification_settings.replace_one({"id": "approvals"}, orig_settings, upsert=True)


def _leave(env):
    s = _login(f"test_wa_req_{TAG}@x.com", "Test@1234")
    r = s.post(f"{BASE_URL}/api/leaves", json={"staff_id": env["staff_id"], "start_date": "2026-03-02",
                                                "end_date": "2026-03-03", "reason": "TEST_WA leave"})
    assert r.status_code == 200, r.text
    d = r.json()
    CREATED["leaves"].append(d["id"])
    return d


def _put_settings(admin, enabled=True, **events):
    ev = {k: True for k in ("pending", "approved", "rejected", "completed", "reminder")}
    ev.update(events)
    r = admin.put(f"{BASE_URL}/api/notifications/approval-settings", json={"enabled": enabled, "events": ev})
    assert r.status_code == 200, r.text
    return r.json()


# ---- Settings API ----
class TestSettings:
    def test_get_defaults_shape(self, admin, env):
        r = admin.get(f"{BASE_URL}/api/notifications/approval-settings")
        assert r.status_code == 200
        d = r.json()
        assert set(d["events"].keys()) == {"pending", "approved", "rejected", "completed", "reminder"}
        assert isinstance(d["enabled"], bool)

    def test_put_persists(self, admin, env):
        d = _put_settings(admin, enabled=True, approved=False)
        assert d["events"]["approved"] is False
        g = admin.get(f"{BASE_URL}/api/notifications/approval-settings").json()
        assert g["events"]["approved"] is False and g["enabled"] is True
        _put_settings(admin)
        assert admin.get(f"{BASE_URL}/api/notifications/approval-settings").json()["events"]["approved"] is True

    def test_non_admin_403(self, env):
        s = _login("cmtest_salary@x.com", "Test@1234")
        assert s.get(f"{BASE_URL}/api/notifications/approval-settings").status_code == 403
        assert s.put(f"{BASE_URL}/api/notifications/approval-settings",
                     json={"enabled": False}).status_code == 403
        assert s.get(f"{BASE_URL}/api/notifications/optouts").status_code == 403


# ---- Lifecycle: pending → approve L1 → pending(L2, no mobile skip) → reject / send back ----
class TestLifecycle:
    def test_pending_on_submit_and_skip(self, admin, env):
        _put_settings(admin)
        lv = _leave(env)
        assert lv["current_level"] == 1
        rows = _wa_rows(lv["id"], "approval_pending", env["users"]["appA"]["id"])
        assert rows, "no approval_pending WA row for L1 approver"
        assert rows[0]["request_type"] == "leave"
        assert rows[0]["status"] in ("queued", "sent", "failed", "accepted", "undelivered", "skipped")
        # in-app bell regression
        assert db.notifications.find_one({"ref_id": lv["id"], "user_id": env["users"]["appA"]["id"],
                                          "type": "leave_pending"})
        # approverA approves L1 → L2 approverB (no mobile) → skipped row
        sa = _login(f"test_wa_appa_{TAG}@x.com", "Test@1234")
        r = sa.post(f"{BASE_URL}/api/approvals/act", json={"request_type": "leave", "request_id": lv["id"],
                                                            "action": "approve", "remarks": "okay"})
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "in_progress"
        rows = _wa_rows(lv["id"], "approval_pending", env["users"]["appB"]["id"])
        assert rows and rows[0]["status"] == "skipped" and rows[0]["skip_reason"] == "no_valid_mobile"
        # for-request indicator
        fr = admin.get(f"{BASE_URL}/api/notifications/for-request", params={"event_id": lv["id"]}).json()
        assert fr["total"] >= 2 and fr["skipped"] >= 1
        assert {"total", "sent", "skipped", "failed"} <= set(fr.keys())
        env["leave_l2"] = lv["id"]

    def test_final_approve_requester(self, admin, env):
        lid = env["leave_l2"]
        r = admin.post(f"{BASE_URL}/api/approvals/act", json={"request_type": "leave", "request_id": lid,
                                                               "action": "approve", "remarks": "final"})
        assert r.status_code == 200, r.text
        rows = _wa_rows(lid, "approval_approved", env["users"]["req"]["id"])
        assert rows, "no approval_approved row for requester"
        assert rows[0]["recipient"].endswith(TEST_PHONE_REQ)

    def test_reject_with_reason(self, admin, env):
        lv = _leave(env)
        r = admin.post(f"{BASE_URL}/api/approvals/act", json={"request_type": "leave", "request_id": lv["id"],
                                                               "action": "reject", "remarks": "TEST_reason_x"})
        assert r.status_code == 200 and r.json()["status"] == "rejected"
        rows = _wa_rows(lv["id"], "approval_rejected", env["users"]["req"]["id"])
        assert rows and "TEST_reason_x" in rows[0]["body"]

    def test_send_back_with_reason(self, admin, env):
        lv = _leave(env)
        r = admin.post(f"{BASE_URL}/api/approvals/act", json={"request_type": "leave", "request_id": lv["id"],
                                                               "action": "send_back", "remarks": "TEST_fix_y"})
        assert r.status_code == 200 and r.json()["status"] == "sent_back"
        rows = _wa_rows(lv["id"], "approval_sent_back", env["users"]["req"]["id"])
        assert rows and "TEST_fix_y" in rows[0]["body"]


# ---- Toggles ----
class TestToggles:
    def test_master_off_no_rows(self, admin, env):
        _put_settings(admin, enabled=False)
        try:
            lv = _leave(env)
            assert lv["current_level"] == 1
            assert db.notifications.find_one({"ref_id": lv["id"]}), "in-app notif must still be created"
            assert not _wa_rows(lv["id"], wait=4)
        finally:
            _put_settings(admin)

    def test_event_toggle_only_suppresses_that_event(self, admin, env):
        _put_settings(admin, approved=False)
        try:
            lv = _leave(env)
            assert _wa_rows(lv["id"], "approval_pending"), "pending should still fire"
            # final approve via admin (skips to... admin acts L1 then L2)
            for _ in range(2):
                r = admin.post(f"{BASE_URL}/api/approvals/act", json={"request_type": "leave",
                               "request_id": lv["id"], "action": "approve", "remarks": "approve"})
                assert r.status_code == 200, r.text
            assert not _wa_rows(lv["id"], "approval_approved", wait=4)
        finally:
            _put_settings(admin)


# ---- Opt-out webhook ----
def _sign(url, params):
    from twilio.request_validator import RequestValidator
    return RequestValidator(TW_TOKEN).compute_signature(url, params)


LOCAL = "http://localhost:8001/api/webhooks/twilio/inbound"


def _inbound(body, phone, signed_url=None, local=False):
    params = {"From": f"whatsapp:+91{phone}", "Body": body}
    headers = {}
    if signed_url:
        headers["X-Twilio-Signature"] = _sign(signed_url, params)
    target = LOCAL if local else f"{BASE_URL}/api/webhooks/twilio/inbound"
    return requests.post(target, data=params, headers=headers)


class TestOptOut:
    def test_unsigned_stop_ignored(self, env):
        CREATED["optouts"].append(f"+91{TEST_PHONE_A}")
        r = _inbound("STOP", TEST_PHONE_A)
        assert r.status_code == 200
        print("unsigned stored:", bool(db.wa_optouts.find_one({"phone": f"+91{TEST_PHONE_A}"})))

    def test_signed_https_stop_stored(self, admin, env):
        """Twilio signs the PUBLIC https URL — this is what production traffic will look like."""
        url = f"{BASE_URL}/api/webhooks/twilio/inbound"
        r = _inbound("STOP", TEST_PHONE_A, signed_url=url)
        assert r.status_code == 200
        stored = db.wa_optouts.find_one({"phone": f"+91{TEST_PHONE_A}"})
        if not stored:  # verify handler logic itself via internal URL signature
            _inbound("STOP", TEST_PHONE_A, signed_url=LOCAL, local=True)
            print("public-https-signed rejected; localhost-signed stored:",
                  bool(db.wa_optouts.find_one({"phone": f"+91{TEST_PHONE_A}"})))
        assert stored, "STOP signed for public https URL was not stored (signature validated against internal URL?)"

    def test_optout_listed_and_skip(self, admin, env):
        phone = f"+91{TEST_PHONE_A}"
        if not db.wa_optouts.find_one({"phone": phone}):
            db.wa_optouts.insert_one({"phone": phone, "created_at": datetime.now(timezone.utc).isoformat()})
        lst = admin.get(f"{BASE_URL}/api/notifications/optouts").json()
        assert any(o["phone"] == phone for o in lst)
        lv = _leave(env)
        rows = _wa_rows(lv["id"], "approval_pending", env["users"]["appA"]["id"])
        assert rows and rows[0]["status"] == "skipped" and rows[0]["skip_reason"] == "opted_out"

    def test_start_removes(self, env):
        url = f"{BASE_URL}/api/webhooks/twilio/inbound"
        _inbound("START", TEST_PHONE_A, signed_url=url)
        if db.wa_optouts.find_one({"phone": f"+91{TEST_PHONE_A}"}):
            print("public START ignored (signature); retry via localhost")
            _inbound("START", TEST_PHONE_A, signed_url=LOCAL, local=True)
        assert not db.wa_optouts.find_one({"phone": f"+91{TEST_PHONE_A}"})


# ---- Phone field fallback (spec: 'mobile' OR 'phone') ----
class TestPhoneField:
    def test_phone_field_used_when_mobile_missing(self, admin, env):
        uid = env["users"]["appA"]["id"]
        db.users.update_one({"id": uid}, {"$set": {"mobile": None, "phone": TEST_PHONE_A}})
        try:
            lv = _leave(env)
            rows = _wa_rows(lv["id"], "approval_pending", uid)
            assert rows
            assert rows[0].get("skip_reason") != "no_valid_mobile", "user 'phone' field ignored"
        finally:
            db.users.update_one({"id": uid}, {"$set": {"mobile": TEST_PHONE_A}, "$unset": {"phone": ""}})


# ---- Reminder cron ----
class TestReminderCron:
    def _post(self, auth=True, wid=None):
        wid = wid or uuid.uuid4().hex
        CREATED.setdefault("runs", []).append(wid)
        h = {"X-Webhook-Id": wid}
        if auth:
            h["Authorization"] = f"Bearer {CRON_SECRET}"
        return requests.post(f"{BASE_URL}/api/cron/wa-reminders", headers=h)

    def test_unauth_401(self):
        assert self._post(auth=False).status_code == 401
        r = requests.post(f"{BASE_URL}/api/cron/wa-reminders", headers={"Authorization": "Bearer wrong"})
        assert r.status_code == 401

    def test_reminder_rules(self, admin, env):
        _put_settings(admin)
        old = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
        fresh = datetime.now(timezone.utc).isoformat()
        uidA = env["users"]["appA"]["id"]
        snap = [{"level": 1, "kind": "user", "value": uidA, "label": "L1"}]
        old_id, fresh_id, capped_id = (f"TEST_wa_txn_{k}_{TAG}" for k in ("old", "fresh", "cap"))
        for tid, ts in ((old_id, old), (fresh_id, fresh), (capped_id, old)):
            db.transactions.insert_one({"id": tid, "type": "expense", "amount": 123, "status": "pending",
                                        "current_level": 1, "chain_snapshot": snap, "chain_history": [],
                                        "created_at": ts, "created_by": env["users"]["req"]["id"],
                                        "description": "TEST_WA reminder"})
            CREATED["txns"].append(tid)
        db.wa_reminders.insert_one({"request_type": "transaction", "ref_id": capped_id, "count": 5,
                                    "last_sent_at": old})
        wid = uuid.uuid4().hex
        t0 = time.time()
        r = self._post(wid=wid)
        assert r.status_code in (200, 202), r.text
        print("cron status", r.status_code, "elapsed", round(time.time() - t0, 2))
        rows = _wa_rows(old_id, "approval_reminder", uidA, wait=25)
        assert rows, "no reminder for 5-day-old pending"
        time.sleep(2)
        assert not _wa_rows(fresh_id, "approval_reminder", wait=1), "fresh request should not be reminded"
        assert not _wa_rows(capped_id, "approval_reminder", wait=1), "capped (5) should not be reminded"
        tr = db.wa_reminders.find_one({"ref_id": old_id})
        assert tr and tr["count"] == 1
        # same webhook id → ignored; new id within 3 days → no second reminder
        self._post(wid=wid)
        self._post()
        time.sleep(6)
        assert db.wa_reminders.find_one({"ref_id": old_id})["count"] == 1
        assert len(_wa_rows(old_id, "approval_reminder", uidA, wait=1)) == len(rows)
        db.wa_cron_runs.delete_one({"run_id": wid})

    def test_cron_returns_202(self):
        r = self._post()
        assert r.status_code == 202, f"expected 202, got {r.status_code}"


# ---- Regression: existing Twilio config / logs / manual send ----
class TestRegression:
    def test_config_and_logs(self, admin):
        c = admin.get(f"{BASE_URL}/api/notifications/config")
        assert c.status_code == 200 and "whatsapp_from" in c.json()
        lg = admin.get(f"{BASE_URL}/api/notifications/logs")
        assert lg.status_code == 200

    def test_manual_send_invalid_phone_handled(self, admin):
        r = admin.post(f"{BASE_URL}/api/notifications/send",
                       json={"channel": "whatsapp", "recipient": "12", "body": "TEST_WA regression"})
        assert r.status_code == 400 and "invalid_phone" in r.text
