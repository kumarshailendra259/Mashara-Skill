# Sweep: every parameter-less GET route — flag ones where Super Admin gets 200 but Company Admin gets 403
import requests, concurrent.futures as cf
B = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0].rstrip("/")
EXCL = ("/api/companies-admin", "/api/company-admins", "/api/tenancy", "/api/subscription/admin", "/api/admin/")


def sess(e, p):
    s = requests.Session()
    s.post(f"{B}/api/auth/login", json={"email": e, "password": p}, timeout=60).raise_for_status()
    return s


import json
class _S:
    status_code = 200
    def json(self): return json.load(open("/tmp/openapi.json"))
spec = _S()
if spec.status_code != 200:
    spec = requests.get(f"{B}/openapi.json", timeout=60)
paths = [p for p, ops in spec.json()["paths"].items() if "get" in ops and "{" not in p and p.startswith("/api")
         and not p.endswith((".csv", ".pdf", ".xlsx", ".png")) and "export" not in p and "download" not in p]
sa, ca = sess("admin@finance.app", "Admin@123"), sess("ca.unified@finance.app", "CaUnified@2026")
pages = ["work-orders", "batches", "enrollment", "attendance", "assessment", "certification", "placement", "closure"]
paths += [f"/api/center-ops/page/{p}" for p in pages]


def one(p):
    try:
        a = sa.get(B + p, timeout=60).status_code
        c = ca.get(B + p, timeout=60).status_code
    except Exception as e:
        return p, "ERR", str(e)[:50]
    return p, a, c


print("routes:", len(paths))
with cf.ThreadPoolExecutor(8) as ex:
    res = list(ex.map(one, paths))
for p, a, c in sorted(res):
    if a == 200 and c != 200:
        tag = "EXPECTED(super-only)" if p.startswith(EXCL) else "MISMATCH"
        print(f"{tag:22} SA={a} CA={c} {p}")
