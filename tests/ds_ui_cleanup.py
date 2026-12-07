"""Cleans up only the records created by the Documents Studio UI test (by id, never by prefix alone)."""
import json
import sys

import requests

sys.path.insert(0, "/app/backend/tests")
from ds_flow import login, DS  # noqa: E402

ctx = json.load(open("/tmp/dsui/ctx.json"))
st = ctx["stamp"]
S = requests.Session()
login(S)
emps = [e for e in S.get(f"{DS}/employers").json() if e["employer_code"] in (ctx["A"], ctx["B"])]
for p in S.get(f"{DS}/photos").json():
    if p["filename"] in (f"C{st}1.png", "random_unmatched.png") and (p.get("match_key") or "").lower() in (f"c{st}1", f"c{st}2", ""):
        print("photo", p["filename"], S.delete(f"{DS}/photos/{p['id']}").status_code)
if ctx.get("vault_id"):
    print("vault", S.delete(f"{DS}/vault/{ctx['vault_id']}").status_code)
meta = S.get(f"{DS}/meta").json()
for c in meta["categories"]:
    if c["label"] == f"TEST_Internship Certificate {st}":
        print("category", S.delete(f"{DS}/categories/{c['id']}").status_code)
for e in emps:
    for t in S.get(f"{DS}/templates", params={"employer_id": e["id"]}).json():
        r = S.delete(f"{DS}/templates/{t['id']}")
        print("template", t["name"], r.status_code, r.text[:100])
    for lh in S.get(f"{DS}/employers/{e['id']}/letterheads").json():
        r = S.delete(f"{DS}/letterheads/{lh['id']}")
        print("letterhead", lh["name"], r.status_code, r.text[:100])
    r = S.delete(f"{DS}/employers/{e['id']}")
    print("employer archive", e["employer_code"], r.status_code)
