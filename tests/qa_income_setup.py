# QA_INCOME isolated test data setup for /income frontend testing
import os, json, time, calendar, requests
from datetime import date

BASE = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/")
API = f"{BASE}/api"
CENTER_ID = "10751714-23a9-4afc-96d6-66b0640ac94f"
TAG = f"QA_INCOME_{int(time.time())}"
T = date.today()
S = T.year if T.month >= 4 else T.year - 1
FY = f"{S}-{str(S + 1)[-2:]}"
MONTH = f"{S}-11"
MS, ME = f"{MONTH}-01", f"{MONTH}-{calendar.monthrange(S, 11)[1]:02d}"

s = requests.Session()
assert s.post(f"{API}/auth/login", json={"email": "admin@finance.app", "password": "Admin@123"}).status_code == 200
s.headers["X-CSRF-Token"] = s.cookies.get("csrf_token", "")
center = next(c for c in s.get(f"{API}/entities/center").json() if c["id"] == CENTER_ID)
pid = center.get("project_id") or s.get(f"{API}/entities/project").json()[0]["id"]
cid = center.get("company_id")
wo = s.post(f"{API}/work-orders", json={
    "company_id": cid, "project_id": pid, "center_id": CENTER_ID, "fy": FY,
    "wo_number": f"{TAG}/WO", "issue_date": f"{S}-04-01", "expiry_date": f"{S + 1}-03-31",
    "status": "active", "scheme": "JSDMS", "pbg_mode": "3", "pbg_percent": 3,
    "courses": [{"course": f"{TAG} Role", "qp_code": "QP0001", "category": "I", "course_hours": 420,
                 "cost_per_hour": 56.35, "beneficiaries": 30, "boarding_per_day": 250,
                 "boarding_days": 30, "uniform_cost": 1000}], "remarks": TAG})
print("WO", wo.status_code); wo = wo.json()
out = {"tag": TAG, "wo_id": wo["id"], "month": MONTH, "project_id": pid, "company_id": cid}
for key, n, pre in (("batch", 10, "9"), ("legacy", 5, "8")):
    b = s.post(f"{API}/batches", json={
        "project_id": pid, "center_id": CENTER_ID, "company_id": cid, "name": f"{TAG}_{key.upper()}",
        "work_order_id": wo["id"], "fy_year": FY, "job_role": f"{TAG} Role", "job_role_hours": 420,
        "total_beneficiaries": n, "start_date": MS, "end_date": ME, "description": TAG})
    print(key, b.status_code); b = b.json(); out[f"{key}_id"] = b["id"]
    rows = [{"name": f"{TAG} {key} Cand {i:02d}", "mobile": f"{pre}{int(time.time()) % 100000:05d}{i:04d}", "gender": "Male"} for i in range(n)]
    print("cands", s.post(f"{API}/batches/{b['id']}/candidates/bulk-commit", json={"rows": rows}).status_code)
days = [f"{MONTH}-{d:02d}" for d in range(1, 11)]
r = s.post(f"{API}/batches/{out['batch_id']}/attendance/mark",
           json={"dates": days, "status": "P", "candidate_ids": "all", "overwrite": True})
print("attendance", r.status_code, r.text[:150])
bp = s.post(f"{API}/batch-payments", json={"batch_id": out["legacy_id"], "milestone": "1st",
            "amount": round(23667 * 5 * 0.30, 2), "description": f"{TAG} legacy milestone"})
print("batch-payment", bp.status_code, bp.text[:150])
out["bp_id"] = bp.json().get("id")
json.dump(out, open("/tmp/qa_ids.json", "w"))
print(out)
