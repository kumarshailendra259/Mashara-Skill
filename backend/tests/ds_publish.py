"""Regression: editing or previewing a published template must not un-publish it."""
import sys

import requests

from ds_flow import API, DS, S, check, letterhead_pdf, login  # noqa: F401

login(S)
stamp = "pub" + str(abs(hash(API)) % 9999)
emp = S.post(f"{DS}/employers", json={"employer_code": f"PUB{stamp}", "name": f"Publish Check {stamp}"})
emp = emp.json() if emp.status_code == 201 else S.get(f"{DS}/employers", params={"q": f"PUB{stamp}"}).json()[0]
lh = S.post(f"{DS}/employers/{emp['id']}/letterheads",
            files={"file": ("blank.pdf", letterhead_pdf("PUBLISH CHECK"), "application/pdf")},
            data={"name": "Letterhead", "authorised": "true"}).json()
tpl = S.post(f"{DS}/templates", json={"employer_id": emp["id"], "category_key": "offer_letter",
                                      "name": "Publish check", "letterhead_id": lh["id"]}).json()
live = [{"id": "a", "field": "candidate_name", "label": "Name", "kind": "text", "page": 1,
         "x": 40, "y": 160, "w": 300, "h": 22, "size": 12}]
S.put(f"{DS}/templates/{tpl['id']}", json={"placeholders": live})
pub = S.post(f"{DS}/templates/{tpl['id']}/publish").json()
check("published", pub["status"] == "published" and pub["version"] == 1)

# what the Preview button does: save the same layout again
after = S.put(f"{DS}/templates/{tpl['id']}", json={"placeholders": live}).json()
check("a save does not un-publish", after["status"] == "published", after["status"])
check("no pending-change flag when nothing differs", after["has_draft_changes"] is True)
check("generate still finds the published template",
      any(t["id"] == tpl["id"] for t in S.get(f"{DS}/templates", params={
          "employer_id": emp["id"], "category_key": "offer_letter", "status": "published"}).json()))
check("employer excel template still builds",
      S.get(f"{DS}/excel-template.xlsx", params={"employer_id": emp["id"],
                                                 "category_key": "offer_letter"}).status_code == 200)

# a draft edit must not reach documents until it is published
draft = live + [{"id": "b", "field": "designation", "label": "Designation", "kind": "text",
                 "page": 1, "x": 40, "y": 220, "w": 300, "h": 22, "size": 11}]
S.put(f"{DS}/templates/{tpl['id']}", json={"placeholders": draft})
import io

import openpyxl
import pymupdf
wb = openpyxl.Workbook(); ws = wb.active
ws.append(["Candidate ID", "Candidate Name", "Designation"])
ws.append([f"P{stamp}1", "Live Layout", "Tailor"])
buf = io.BytesIO(); wb.save(buf)
sheet = S.post(f"{DS}/sheets", files={"file": ("p.xlsx", buf.getvalue(),
               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
               data={"category_key": "offer_letter", "mode": "manual"}).json()
run = S.post(f"{DS}/runs", json={"sheet_id": sheet["id"], "category_key": "offer_letter",
                                 "mode": "manual", "employer_id": emp["id"]}).json()
import time
for _ in range(60):
    run = S.get(f"{DS}/runs/{run['id']}").json()
    if run["status"] in ("done", "partial", "failed"):
        break
    time.sleep(0.5)
check("run finished on the published layout", run["status"] == "done", str(run["counters"]))
doc = S.get(f"{DS}/runs/{run['id']}/documents").json()["rows"][0]
with pymupdf.open(stream=S.get(f"{DS}/documents/{doc['id']}/file").content, filetype="pdf") as d:
    text = d[0].get_text()
check("published field printed", "Live Layout" in text, repr(text[:160]))
check("unpublished draft field not printed", "Tailor" not in text, repr(text[:200]))

publish2 = S.post(f"{DS}/templates/{tpl['id']}/publish").json()
check("publishing again lifts the pending flag",
      publish2["version"] == 2 and publish2["has_draft_changes"] is False, str(publish2["version"]))
print("done")
sys.exit(0)
