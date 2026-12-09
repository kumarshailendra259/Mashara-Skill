import os, sys, json, datetime, requests

API = [l.split("=",1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0] + "/api"
s = requests.Session()
r = s.post(f"{API}/auth/login", json={"email": "admin@finance.app", "password": "Admin@123"}, timeout=30)
print("admin login:", r.status_code)
H = {"X-CSRF-Token": s.cookies.get("csrf_token")}

email = "test.resign.gate@finance.app"
# clean slate
staff = s.get(f"{API}/staff?limit=2000", headers=H, timeout=60).json()
for st in (staff if isinstance(staff, list) else []):
    if (st.get("email") or "").lower() == email:
        s.delete(f"{API}/staff/{st['id']}", headers=H, timeout=30)

r = s.post(f"{API}/staff", headers=H, timeout=30, json={
    "name": "TEST_RESIGN_GATE", "designation": "FD Trainer", "email": email,
    "monthly_salary": 1000, "joining_date": "2026-01-01",
})
print("create staff:", r.status_code, r.text[:160])
sid = r.json()["id"]

r = s.post(f"{API}/staff/{sid}/generate-login?send_email=false&force_reset=true", headers=H, timeout=60)
print("generate login:", r.status_code, {k: v for k, v in r.json().items() if k != "password"} if r.ok else r.text[:200])
pwd = r.json().get("password") or r.json().get("generated_password")
print("got password:", bool(pwd))

# 1. active staff can log in
w = requests.Session()
r = w.post(f"{API}/auth/login", json={"email": email, "password": pwd}, timeout=30)
print("STEP1 active staff login ->", r.status_code, "(expect 200)")
r2 = w.get(f"{API}/auth/me", timeout=30)
print("STEP1 /auth/me ->", r2.status_code, "(expect 200)")

# 2. mark resigned (exit_date = yesterday)
yday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
r = s.put(f"{API}/staff/{sid}", headers=H, timeout=30, json={
    "name": "TEST_RESIGN_GATE", "designation": "FD Trainer", "email": email,
    "monthly_salary": 1000, "joining_date": "2026-01-01", "exit_date": yday,
    "exit_reason": "resigned - gate test",
})
print("STEP2 mark resigned ->", r.status_code, "exit_date:", r.json().get("exit_date") if r.ok else r.text[:200])

# 3. the already-open session must die
r2 = w.get(f"{API}/auth/me", timeout=30)
print("STEP3 open session /auth/me ->", r2.status_code, r2.json().get("detail") if r2.status_code != 200 else "STILL VALID (BUG)")

# 4. fresh login must be refused
r = requests.post(f"{API}/auth/login", json={"email": email, "password": pwd}, timeout=30)
print("STEP4 resigned login ->", r.status_code, r.json().get("detail"))

# 5. generate-login must refuse too
r = s.post(f"{API}/staff/{sid}/generate-login?send_email=false&force_reset=true", headers=H, timeout=30)
print("STEP5 generate-login on exited ->", r.status_code, r.json().get("detail") if not r.ok else "ALLOWED (BUG)")

# 6. rejoin → clear exit date → access restored
r = s.put(f"{API}/staff/{sid}", headers=H, timeout=30, json={
    "name": "TEST_RESIGN_GATE", "designation": "FD Trainer", "email": email,
    "monthly_salary": 1000, "joining_date": "2026-01-01", "exit_date": None,
})
print("STEP6 clear exit ->", r.status_code)
r = requests.post(f"{API}/auth/login", json={"email": email, "password": pwd}, timeout=30)
print("STEP6 login after rejoin ->", r.status_code, "(expect 200)")

# 7. admin himself is untouched
r = requests.post(f"{API}/auth/login", json={"email": "admin@finance.app", "password": "Admin@123"}, timeout=30)
print("STEP7 admin login ->", r.status_code, "(expect 200)")

s.delete(f"{API}/staff/{sid}", headers=H, timeout=30)
print("cleanup done")
