# Helper: create a uitest Company Admin via API (Super Admin) and print the invite token, for invite-page UI tests
import os, random, sys, json, requests

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
s = requests.Session()
r = s.post(f"{BASE}/api/auth/login", json={"email": "admin@finance.app", "password": "Admin@123"})
r.raise_for_status()
csrf = s.cookies.get("csrf_token")
if csrf:
    s.headers["X-CSRF-Token"] = csrf
comps = s.get(f"{BASE}/api/entities/company").json()
comp = next((c for c in comps if c.get("name") == "Acme_8f686b"), comps[0])
rid = random.randint(10000, 99999)
body = {"company_id": comp["id"], "name": f"uitest Invitee {rid}", "email": f"uitest.ca+inv{rid}@finance.app",
        "mobile": "9000000002", "designation": "Company Admin", "module_access": ["org", "finance"],
        "status": "active", "send_invite": True}
r = s.post(f"{BASE}/api/company-admins", json=body)
print(r.status_code)
d = r.json()
print(json.dumps({k: d.get(k) for k in ("id", "admin_code", "email", "invite_token", "email_sent")}))
if len(sys.argv) > 1 and sys.argv[1] == "q":
    q = s.get(f"{BASE}/api/tenancy/review", params={"status": "pending", "limit": 2000}).json()
    print("pending review count:", len(q))
