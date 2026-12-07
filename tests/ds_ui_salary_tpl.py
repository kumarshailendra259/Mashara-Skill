"""Creates a published TEST salary-slip template on TEST employer A (for the UI DRAFT check)."""
import json
import sys

import requests

sys.path.insert(0, "/app/backend/tests")
from ds_flow import login, DS  # noqa: E402

ctx = json.load(open("/tmp/dsui/ctx.json"))
S = requests.Session()
login(S)
emp = [e for e in S.get(f"{DS}/employers").json() if e["employer_code"] == ctx["A"]][0]
lh = S.get(f"{DS}/employers/{emp['id']}/letterheads").json()[0]
tpl = S.post(f"{DS}/templates", json={"employer_id": emp["id"], "letterhead_id": lh["id"],
                                      "category_key": "salary_slip", "name": f"TEST_Salary {ctx['stamp']}"}).json()
S.put(f"{DS}/templates/{tpl['id']}", json={"placeholders": [
    {"id": "s1", "field": "candidate_name", "kind": "text", "page": 1, "x": 60, "y": 150, "w": 300, "h": 24, "size": 12},
    {"id": "s2", "field": "net_salary", "kind": "money", "page": 1, "x": 60, "y": 190, "w": 300, "h": 24, "size": 12}]})
print(S.post(f"{DS}/templates/{tpl['id']}/publish").json()["status"])
ctx.update({"emp_a": emp["id"], "tpl_sal": tpl["id"]})
json.dump(ctx, open("/tmp/dsui/ctx.json", "w"))
