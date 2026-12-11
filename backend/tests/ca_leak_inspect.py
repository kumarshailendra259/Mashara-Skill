# Inspect top leak candidates: count rows whose company_id is not the Company Admin's
import requests
B = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0].rstrip("/")
ca = requests.Session()
ca.post(f"{B}/api/auth/login", json={"email": "ca.unified@finance.app", "password": "CaUnified@2026"}, timeout=60)
mine = ca.get(f"{B}/api/auth/me").json()["company_id"]
for p in ["/api/batches", "/api/payments", "/api/quotations", "/api/work-orders", "/api/employee-transfers",
          "/api/approval-chains", "/api/entity-mappings", "/api/entity-mapping-options", "/api/income/filters",
          "/api/payment-vouchers", "/api/assets", "/api/asset-transfers", "/api/batch-targets", "/api/bank-transactions",
          "/api/batch-payments", "/api/notifications/logs", "/api/offer-letters", "/api/dashboard/payment-summary",
          "/api/vendors", "/api/fooding-entries", "/api/stock", "/api/batch-management/financials"]:
    d = ca.get(B + p, timeout=90).json()
    rows = d if isinstance(d, list) else next((v for k, v in d.items() if isinstance(v, list) and v and isinstance(v[0], dict)), [])
    if isinstance(d, dict) and not rows:
        print(f"{p:40} dict keys={list(d.keys())[:8]}")
        continue
    cos = {}
    for r in rows:
        k = r.get("company_id")
        cos[k == mine if k else None] = cos.get(k == mine if k else None, 0) + 1
    names = [r.get("name") or r.get("center_name") or r.get("title") or r.get("description") for r in rows[:3]]
    print(f"{p:40} rows={len(rows)} own/foreign/none={cos}  sample={str(names)[:120]}")
