import requests, sys, json
B = "https://invest-analytics-24.preview.emergentagent.com"
C = "10751714-23a9-4afc-96d6-66b0640ac94f"
s = requests.Session()
r = s.post(f"{B}/api/auth/login", json={"email": "admin@finance.app", "password": "Admin@123"})
print("login", r.status_code)
tok = r.json().get("access_token") or r.json().get("token")
if tok:
    s.headers["Authorization"] = f"Bearer {tok}"
s.headers["X-CSRF-Token"] = s.cookies.get("csrf_token", "")
cmd = sys.argv[1]
if cmd == "setup":
    v = s.post(f"{B}/api/vendors", json={"name": "TEST_UI_Vendor_QP", "center_ids": [C], "active": True,
              "bank_name": "HDFC", "account_no": "1234567890", "ifsc": "HDFC0001234", "account_holder": "TEST UI"})
    print("vendor", v.status_code, v.text[:300])
    wo = s.get(f"{B}/api/work-orders", params={"center_id": C, "include_inactive": True})
    print("wos", json.dumps([{k: w.get(k) for k in ("id", "work_order_no", "fy", "status")} for w in wo.json()])[:800])
    c = s.get(f"{B}/api/centers")
    print("centers", [(x["id"], x.get("name")) for x in c.json()][:15])
elif cmd == "get":
    r = s.get(f"{B}/api/{sys.argv[2]}", params=dict(a.split("=") for a in sys.argv[3:]))
    print(r.status_code, r.text[:int(__import__("os").environ.get("N","3000"))])
elif cmd == "delete":
    r = s.delete(f"{B}/api/{sys.argv[2]}")
    print(r.status_code, r.text[:300])
elif cmd == "post":
    r = s.post(f"{B}/api/{sys.argv[2]}", json=json.loads(sys.argv[3]))
    print(r.status_code, r.text[:2000])
