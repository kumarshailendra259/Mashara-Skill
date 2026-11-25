"""Seed / cleanup helper for UI test of WA badges. usage: python _wa_ui_seed.py seed|clean"""
import os, sys, json, time, uuid, requests
from dotenv import load_dotenv
from pymongo import MongoClient
load_dotenv("/app/backend/.env"); load_dotenv("/app/frontend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
STATE = "/tmp/wa_ui_state.json"


def login(e, p):
    s = requests.Session(); r = s.post(f"{BASE}/api/auth/login", json={"email": e, "password": p}); r.raise_for_status()
    s.headers["X-CSRF-Token"] = s.cookies.get("csrf_token") or ""
    return s


if sys.argv[1] == "seed":
    tag = uuid.uuid4().hex[:6]; adm = login("admin@finance.app", "Admin@123")
    u = adm.post(f"{BASE}/api/auth/users", json={"email": f"test_waui_{tag}@x.com", "password": "Test@1234",
                 "name": f"TEST_WAUI {tag}", "role": "center_staff", "mobile": None}).json()
    center = f"TEST_waui_center_{tag}"; staff = f"TEST_waui_staff_{tag}"; chain = f"TEST_waui_chain_{tag}"
    db.staff.insert_one({"id": staff, "name": f"TEST_WAUI Staff {tag}", "center_id": center, "user_id": u["id"]})
    admin_id = db.users.find_one({"email": "admin@finance.app"})["id"]
    noph = db.users.find_one({"email": "masharaenterprises@gmail.com"})["id"]
    db.approval_chains.insert_one({"id": chain, "name": f"TEST_WAUI {tag}", "type": "leave", "active": True,
                                   "center_ids": [center], "steps": [{"level": 1, "kind": "user", "value": u["id"], "label": "L1"}]})
    s = login(f"test_waui_{tag}@x.com", "Test@1234")
    leaves = []
    for i in range(2):
        r = s.post(f"{BASE}/api/leaves", json={"staff_id": staff, "start_date": "2026-04-0%d" % (i + 1),
                   "end_date": "2026-04-0%d" % (i + 1), "reason": f"TEST_WAUI leave {i}"}); r.raise_for_status()
        leaves.append(r.json()["id"])
    # chain L1 is the requester himself -> no notify; switch L1 to admin so admin sees it in pending + add log via cron-like direct
    db.leaves.update_many({"id": {"$in": leaves}}, {"$set": {"chain_snapshot": [{"level": 1, "kind": "user", "value": admin_id, "label": "L1"}]}})
    # leave[0] gets a skipped WA log row (simulates no-mobile recipient), leave[1] no logs
    db.notification_logs.insert_one({"id": f"TEST_waui_log_{tag}", "channel": "whatsapp", "recipient": "", "body": "TEST_WAUI",
                                     "event_type": "approval_pending", "event_id": leaves[0], "request_type": "leave",
                                     "recipient_user_id": noph, "recipient_name": "TEST_WAUI Recipient", "status": "skipped",
                                     "skip_reason": "no_valid_mobile", "error_message": "no_valid_mobile",
                                     "created_at": "2026-11-25T18:30:00+00:00"})
    json.dump({"user": u["id"], "staff": staff, "chain": chain, "leaves": leaves, "log": f"TEST_waui_log_{tag}"}, open(STATE, "w"))
    print(json.dumps({"leaves": leaves}))
else:
    st = json.load(open(STATE))
    db.leaves.delete_many({"id": {"$in": st["leaves"]}})
    db.notification_logs.delete_many({"event_id": {"$in": st["leaves"]}})
    db.notifications.delete_many({"ref_id": {"$in": st["leaves"]}})
    db.users.delete_one({"id": st["user"]}); db.staff.delete_one({"id": st["staff"]}); db.approval_chains.delete_one({"id": st["chain"]})
    print("cleaned")
