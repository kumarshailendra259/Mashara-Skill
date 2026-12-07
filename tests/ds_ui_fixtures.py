"""Builds upload fixtures for the Documents Studio UI test and pre-creates TEST employer B via API.
Run: /root/.venv/bin/python /app/tests/ds_ui_fixtures.py  -> writes /tmp/dsui/*"""
import json
import os
import sys
import time

import requests

sys.path.insert(0, "/app/backend/tests")
from ds_flow import letterhead_pdf, sheet_bytes, login, API, DS  # noqa: E402

OUT = "/tmp/dsui"
os.makedirs(OUT, exist_ok=True)
stamp = str(int(time.time()))[-6:]
A = f"TESTA{stamp}"
B = f"TESTB{stamp}"

open(f"{OUT}/letterhead.pdf", "wb").write(letterhead_pdf("TEST ALPHA TEXTILES"))

# offer sheet: 2 clean rows, bad date, missing candidate id, duplicate candidate id
head = ["Candidate ID", "Candidate Name", "Designation", "Joining Date", "Monthly Salary"]
rows = [
    [f"C{stamp}1", "TEST_Asha Verma", "Tailor", "01-12-2026", 18000],
    [f"C{stamp}2", "TEST_Ravi Kumar", "Supervisor", "05-12-2026", 25000],
    [f"C{stamp}3", "TEST_Bad Date", "Helper", "31-02-2026", 12000],
    ["", "TEST_No Id", "Helper", "01-12-2026", 12000],
    [f"C{stamp}1", "TEST_Dup Id", "Helper", "01-12-2026", 12000],
]
open(f"{OUT}/offer.xlsx", "wb").write(sheet_bytes(head, rows))

shead = ["Employee ID", "Candidate ID", "Name", "Salary Month", "Basic", "HRA", "Gross", "Deductions", "Net Pay"]
srows = [
    ["E1", f"S{stamp}1", "TEST_Sal Good", "Nov 2026", 15000, 5000, 20000, 2000, 18000],
    ["E2", f"S{stamp}2", "TEST_Sal Bad", "Nov 2026", 15000, 5000, 20000, 2000, 17000],
]
open(f"{OUT}/salary.xlsx", "wb").write(sheet_bytes(shead, srows))

ahead = ["Employer ID", "Candidate ID", "Candidate Name", "Designation", "Joining Date"]
arows = [
    [A, f"U{stamp}1", "TEST_Auto A", "Tailor", "01-12-2026"],
    [B, f"U{stamp}2", "TEST_Auto B", "Cutter", "02-12-2026"],
    [f"NOPE{stamp}", f"U{stamp}3", "TEST_Auto Unknown", "Helper", "03-12-2026"],
]
open(f"{OUT}/auto.xlsx", "wb").write(sheet_bytes(ahead, arows))

# a photo named after a candidate id + an unmatched photo
import pymupdf  # noqa: E402
for nm in (f"C{stamp}1", "random_unmatched"):
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 80), False)
    pix.set_rect(pix.irect, (120, 160, 200))
    pix.save(f"{OUT}/{nm}.png")

# employer B (API) with letterhead + published offer template
S = requests.Session()
login(S)
emp = S.post(f"{DS}/employers", json={"employer_code": B, "name": f"TEST_Beta Mills {stamp}"}).json()
lh = S.post(f"{DS}/employers/{emp['id']}/letterheads",
            files={"file": ("b.pdf", letterhead_pdf("TEST BETA MILLS"), "application/pdf")},
            data={"name": "B letterhead", "authorised": "true"}).json()
tpl = S.post(f"{DS}/templates", json={"employer_id": emp["id"], "letterhead_id": lh["id"],
                                      "category_key": "offer_letter", "name": "TEST_B Offer"}).json()
S.put(f"{DS}/templates/{tpl['id']}", json={"placeholders": [
    {"id": "p1", "field": "candidate_name", "kind": "text", "page": 1, "x": 60, "y": 150, "w": 300, "h": 24, "size": 12}]})
S.post(f"{DS}/templates/{tpl['id']}/publish")
json.dump({"stamp": stamp, "A": A, "B": B, "emp_b": emp["id"], "tpl_b": tpl["id"]}, open(f"{OUT}/ctx.json", "w"))
print(json.dumps({"stamp": stamp, "A": A, "B": B, "emp_b": emp["id"]}))
