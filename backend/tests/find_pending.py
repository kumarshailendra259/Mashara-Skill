import os, requests, json, sys
BASE = open('/app/frontend/.env').read().split('REACT_APP_BACKEND_URL=')[1].split()[0].rstrip('/')
s = requests.Session()
r = s.post(f"{BASE}/api/auth/login", json={"email": "admin@finance.app", "password": "Admin@123"})
print("login", r.status_code)
csrf = s.cookies.get("csrf_token")
if csrf:
    s.headers["X-CSRF-Token"] = csrf
r = s.get(f"{BASE}/api/approvals/pending")
data = r.json()
items = data if isinstance(data, list) else data.get("items", data.get("data", []))
print("count", len(items))
want = sys.argv[1] if len(sys.argv) > 1 else None
for it in items:
    sm = it.get("summary") or {}
    txt = " ".join(str(sm.get(k, "")) for k in ("purpose", "description", "title", "remarks"))
    if want and it.get("request_id", "").startswith(want):
        print(json.dumps(it, default=str)[:1500])
    if not want and "TEST_" in txt and it.get("request_type") in ("advance_request", "reimbursement", "advance", "leave"):
        print(it.get("request_type"), it.get("request_id"), "final" if it.get("is_final_step") else "nonfinal", "L", it.get("current_level"), "|", txt[:80])
