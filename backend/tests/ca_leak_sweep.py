# Data-leak sweep: every parameter-less GET that a Company Admin can open is scanned for
# ids of OTHER companies' companies / centres / users / partners / projects.
import json, re, requests, concurrent.futures as cf
B = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("REACT_APP_BACKEND_URL")][0].rstrip("/")


def sess(e, p):
    s = requests.Session()
    s.post(f"{B}/api/auth/login", json={"email": e, "password": p}, timeout=60).raise_for_status()
    return s


sa, ca = sess("admin@finance.app", "Admin@123"), sess("ca.unified@finance.app", "CaUnified@2026")
me = ca.get(f"{B}/api/auth/me", timeout=60).json()
mine = me["company_id"]
foreign = {}
for c in sa.get(f"{B}/api/entities/company", timeout=90).json():
    if c["id"] != mine:
        foreign[c["id"]] = "company"
for c in sa.get(f"{B}/api/entities/center", timeout=90).json():
    cids = {c.get("company_id")} | {(m or {}).get("company_id") for m in (c.get("mappings") or [])}
    if mine not in cids:
        foreign[c["id"]] = "center"
for u in sa.get(f"{B}/api/auth/users", timeout=90).json():
    if u.get("company_id") != mine:
        foreign[u["id"]] = "user"
print("foreign ids:", len(foreign))
spec = json.load(open("/tmp/openapi.json"))
paths = [p for p, ops in spec["paths"].items() if "get" in ops and "{" not in p and p.startswith("/api")
         and not p.endswith((".csv", ".pdf", ".xlsx", ".png")) and "export" not in p and "download" not in p]
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def one(p):
    try:
        r = ca.get(B + p, timeout=90)
    except Exception as e:
        return p, "ERR", {}
    if r.status_code != 200:
        return p, r.status_code, {}
    hits = {}
    for u in set(UUID.findall(r.text)):
        if u in foreign:
            hits[foreign[u]] = hits.get(foreign[u], 0) + 1
    return p, 200, hits


with cf.ThreadPoolExecutor(8) as ex:
    res = list(ex.map(one, paths))
for p, s, h in sorted(res):
    if h:
        print(f"LEAK {p}  {h}")
print("done", len(res))
