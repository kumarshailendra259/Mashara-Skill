"""Phase-1 multi-company backbone flow test (run against the preview API)."""
import json
import requests

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0] + "/api"
s = requests.Session()
assert s.post(f"{API}/auth/login", json={"email": "admin@finance.app", "password": "Admin@123"}, timeout=30).status_code == 200
H = {"X-CSRF-Token": s.cookies.get("csrf_token")}
ok = lambda n, c, e=200: print(f"{'PASS' if c == e else 'FAIL'} {n}: {c} (expect {e})")

# 1. dry-run analysis
r = s.get(f"{API}/tenancy/analyze", timeout=300)
ok("analyze", r.status_code)
rep = r.json()
print("  totals:", rep["totals"])
for row in rep["collections"]:
    print(f"   {row['collection']:15s} total {row['total']:5d} mapped {row['already_mapped']:5d} "
          f"resolvable {row['resolvable']:5d} unresolved {row['unresolved']:5d} {row['by_hop']}")

# 2. company admin lifecycle
comp = s.get(f"{API}/entities/company", timeout=60).json()
cid, cname = comp[0]["id"], comp[0]["name"]
print("  using company:", cname)

email = "test.ca.phase1@finance.app"
for a in s.get(f"{API}/company-admins", timeout=60).json():
    if a["email"] == email:
        s.patch(f"{API}/company-admins/{a['id']}", headers=H, json={"status": "inactive"}, timeout=30)

r = s.post(f"{API}/company-admins", headers=H, timeout=60, json={
    "company_id": cid, "name": "Phase1 Test CA", "email": email, "mobile": "9876500011",
    "designation": "Company Administrator", "module_access": ["org", "finance"], "send_invite": True,
})
ok("create company admin", r.status_code, 201)
created = r.json()
print("  admin_code:", created.get("admin_code"), "| email_sent:", created.get("email_sent"), created.get("email_reason"))
uid, token = created["id"], created["invite_token"]

r = s.get(f"{API}/company-admins", timeout=60)
row = [a for a in r.json() if a["id"] == uid][0]
print("  listed:", {k: row[k] for k in ("admin_code", "company_name", "status", "invite_pending", "password_set", "module_access")})

# 3. invite acceptance
r = requests.get(f"{API}/auth/invite/{token}", timeout=30)
ok("check invite", r.status_code)
print("  invite:", r.json())
r = requests.post(f"{API}/auth/invite/accept", json={"token": token, "password": "CaPhase1@2026"}, timeout=30)
ok("accept invite", r.status_code)
r = requests.post(f"{API}/auth/login", json={"email": email, "password": "CaPhase1@2026"}, timeout=30)
ok("company admin login after invite", r.status_code)
ca = requests.Session()
ca.post(f"{API}/auth/login", json={"email": email, "password": "CaPhase1@2026"}, timeout=30)
CAH = {"X-CSRF-Token": ca.cookies.get("csrf_token")}

# 4. company admin must NOT reach company-admin management
ok("CA blocked from list", ca.get(f"{API}/company-admins", timeout=30).status_code, 403)
ok("CA blocked from create", ca.post(f"{API}/company-admins", headers=CAH, timeout=30, json={
    "company_id": cid, "name": "Hacker CA", "email": "hack.ca@x.com"}).status_code, 403)
ok("CA blocked from tenancy analyze", ca.get(f"{API}/tenancy/analyze", timeout=60).status_code, 403)
r = ca.post(f"{API}/auth/users", headers=CAH, timeout=30, json={
    "email": "promote.me@x.com", "password": "Xx@123456", "name": "P", "role": "company_admin"})
print(f"  CA creating another company_admin -> {r.status_code} {str(r.json())[:120]}")
r = ca.post(f"{API}/auth/users", headers=CAH, timeout=30, json={
    "email": "promote.sa@x.com", "password": "Xx@123456", "name": "P", "role": "super_admin"})
print(f"  CA creating super_admin -> {r.status_code} {str(r.json())[:120]}")

# 5. module access enforcement (granted org+finance, not batch)
print("  CA /api/centers ->", ca.get(f"{API}/centers", timeout=60).status_code, "(org granted)")
print("  CA /api/batches ->", ca.get(f"{API}/batches", timeout=60).status_code, "(batch NOT granted)")

# 6. suspend → immediate loss of access
ok("suspend", s.post(f"{API}/company-admins/{uid}/status", headers=H, json={"status": "suspended"}, timeout=30).status_code)
ok("suspended session dies", ca.get(f"{API}/auth/me", timeout=30).status_code, 401)
ok("suspended login refused", requests.post(f"{API}/auth/login", json={"email": email, "password": "CaPhase1@2026"}, timeout=30).status_code, 403)
ok("reactivate", s.post(f"{API}/company-admins/{uid}/status", headers=H, json={"status": "active"}, timeout=30).status_code)
ok("login works again", requests.post(f"{API}/auth/login", json={"email": email, "password": "CaPhase1@2026"}, timeout=30).status_code)

# 7. reset password + resend invite
r = s.post(f"{API}/company-admins/{uid}/reset-password", headers=H, timeout=60)
ok("reset password", r.status_code)
print("  reset email_sent:", r.json().get("email_sent"), r.json().get("email_reason"))
ok("resend invite", s.post(f"{API}/company-admins/{uid}/resend-invite", headers=H, timeout=60).status_code)
ok("login history", s.get(f"{API}/company-admins/{uid}/login-history", timeout=30).status_code)
ok("activity log", s.get(f"{API}/company-admins/{uid}/activity", timeout=30).status_code)
print("  activity rows:", len(s.get(f"{API}/company-admins/{uid}/activity", timeout=30).json()))

# 8. isolation guard
ok("isolation summary", s.get(f"{API}/tenancy/isolation", timeout=30).status_code)
print("  isolation:", json.dumps(s.get(f"{API}/tenancy/isolation", timeout=30).json())[:200])
ok("review queue", s.get(f"{API}/tenancy/review", timeout=60).status_code)
print("DONE")
