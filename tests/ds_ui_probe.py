"""Probe helper for Documents Studio UI test (read-only API checks)."""
import json
import sys

import requests

sys.path.insert(0, "/app/backend/tests")
from ds_flow import login, DS  # noqa: E402

ctx = json.load(open("/tmp/dsui/ctx.json"))
S = requests.Session()
login(S)
emps = [e for e in S.get(f"{DS}/employers").json() if ctx["stamp"] in e["name"]]
for e in emps:
    print("EMP", e["employer_code"], e["id"], e["status"], "lh", e.get("letterheads"), "tpl", e.get("templates"))
    for st in ("", "published"):
        r = S.get(f"{DS}/templates", params={"employer_id": e["id"], "category_key": "offer_letter", "status": st})
        print("  templates status=%r ->" % st, r.status_code, [(t["name"], t["status"], t.get("version"), t.get("is_default")) for t in r.json()])
    r = S.get(f"{DS}/excel-template.xlsx", params={"employer_id": e["id"], "category_key": "offer_letter"})
    print("  excel employer tpl:", r.status_code, r.headers.get("content-type"), r.headers.get("content-disposition"), r.content[:80] if r.status_code != 200 else len(r.content))
r = S.get(f"{DS}/excel-template.xlsx", params={"category_key": "offer_letter"})
print("excel category:", r.status_code, r.headers.get("content-disposition"))
