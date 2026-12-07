"""End-to-end check of the Monthly IN-OUT Report Generator. Run: python tests/ior_flow.py"""
import io
import re
import sys
import time

import openpyxl
import pymupdf
import requests

API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split("\n")[0].strip()
IO = f"{API}/api/inout"
S = requests.Session()
FAIL = []


def login(sess, email="admin@finance.app", pw="Admin@123"):
    r = sess.post(f"{API}/api/auth/login", json={"email": email, "password": pw})
    r.raise_for_status()
    sess.headers["X-CSRF-Token"] = sess.cookies.get("csrf_token") or ""
    return r.json()


def check(label, cond, extra=""):
    print(("  OK  " if cond else "  FAIL") + f" {label} {extra}"[:220])
    if not cond:
        FAIL.append(label)
    return cond


def main():
    me = login(S)
    print("user:", me["role"])
    meta = S.get(f"{IO}/meta").json()
    check("meta loads with defaults and statuses",
          meta["defaults"]["batch_start"] == "09:00" and "MP" in meta["statuses"],
          str(meta["defaults"])[:120])

    centres = S.get(f"{IO}/masters/centers").json()
    check("centres come from the ERP master", len(centres) > 0, f"{len(centres)} centres")
    centre = next((c for c in centres if c.get("name")), centres[0])

    batches = S.get(f"{IO}/masters/batches").json()
    check("batches load for the allowed centres", isinstance(batches, list), f"{len(batches)}")
    prefill_ok = False
    if batches:
        pre = S.get(f"{IO}/masters/batch/{batches[0]['id']}")
        prefill_ok = pre.status_code == 200 and "prefill" in pre.json()
        if prefill_ok:
            p = pre.json()["prefill"]
            check("batch prefills centre, project and course",
                  bool(p.get("center_name") is not None and "batch_label" in p), str(p)[:140])
            cands = S.get(f"{IO}/masters/candidates", params={"batch_id": batches[0]["id"]})
            check("candidates can be imported from a batch", cands.status_code == 200,
                  f"{len(cands.json().get('rows', []))} trainee(s)")
    check("batch prefill endpoint works", prefill_ok or not batches)

    tmpl = S.get(f"{IO}/candidate-template.xlsx")
    check("candidate excel template downloads", tmpl.status_code == 200 and tmpl.content[:2] == b"PK",
          f"{len(tmpl.content)} bytes")

    # ---- excel import of a candidate list (paste-shaped: two bare columns)
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["Beneficiary Code", "Candidate Name"])
    for i in range(1, 61):
        ws.append([f"  BC-{i:04d} ", f" Trainee  Number {i} "])
    ws.append(["BC-0007", "Duplicate Code Person"])
    ws.append(["", ""])
    buf = io.BytesIO(); wb.save(buf)
    parsed = S.post(f"{IO}/candidates/parse",
                    files={"file": ("cands.xlsx", buf.getvalue(),
                                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    check("candidate sheet parsed", parsed.status_code == 201 or parsed.status_code == 200,
          parsed.text[:160])
    pr = parsed.json()
    check("blank line dropped and 61 rows kept", len(pr["rows"]) == 61, str(len(pr["rows"])))
    check("extra spaces trimmed", pr["rows"][0]["code"] == "BC-0001"
          and pr["rows"][0]["name"] == "Trainee Number 1", str(pr["rows"][0]))
    check("serial numbers renumbered", pr["rows"][5]["sr"] == 6)
    check("duplicate beneficiary code reported", len(pr["duplicates"]) == 1
          and pr["duplicates"][0]["code"] == "BC-0007", str(pr["duplicates"])[:120])

    rows = [{"code": r["code"], "name": r["name"]} for r in pr["rows"]
            if r["code"] and r["code"] != "BC-0007"][:50]
    cfg = {"company_id": me.get("company_id"), "company_name": "Valeur Fabtex Pvt Ltd",
           "department": "Department of Skill Development",
           "state": "Jharkhand", "district": "Deoghar", "center_id": centre["id"],
           "center_name": centre.get("name") or centre.get("center_code"),
           "center_address": "Near Bus Stand, Palojori, Deoghar - 814144",
           "course_name": "Self Employed Tailor", "qp_code": "AMH/Q1947",
           "batch_id": "", "batch_label": "BATCH-DEC-2026-01",
           "month": 12, "year": 2026, "batch_start": "09:00", "batch_end": "13:00",
           "min_hours": 4, "max_hours": 5, "weekly_offs": ["0"],
           "holidays": ["2026-12-25"], "absent_days": 2, "max_duplicate_pct": 25,
           "paper": "A4", "orientation": "landscape"}
    created = S.post(f"{IO}/reports", json={"config": cfg, "rows": rows,
                                            "source": "Excel import · cands.xlsx"})
    check("draft report created", created.status_code == 201, created.text[:200])
    rep = created.json()
    check("calendar built for the whole month", len(rep["days"]) == 31, str(len(rep["days"])))
    check("date headings read 1TU, 2WE …",
          rep["labels"][0] == "1TU" and rep["labels"][30] == "31TH", str(rep["labels"][:4]))

    t0 = time.time()
    gen = S.post(f"{IO}/reports/{rep['id']}/generate")
    check("report generated", gen.status_code == 200, gen.text[:200])
    g = gen.json()
    took = time.time() - t0
    c = g["counters"]
    check("working days exclude Sundays and the holiday", c["working_days"] == 26,
          str(c))
    check("no validation exception on generated sessions", c["exceptions"] == 0,
          str(g["exceptions"][:2]))
    check("identical IN+OUT pairs stay within the 25-30% rule", c["max_repeat_pct"] <= 30,
          f"busiest repeat {c['max_repeat_pct']}% on {g['duplicate_check']['on_date']}")
    check("generation is quick for 50 trainees", took < 25, f"{took:.1f}s")

    full = S.get(f"{IO}/reports/{rep['id']}").json()
    r0 = full["rows"][0]
    present = [v for v in r0["days"].values() if v["status"] == "P"]
    absents = [v for v in r0["days"].values() if v["status"] == "A"]
    offs = [v for v in r0["days"].values() if v["status"] in ("WO", "H")]
    check("each trainee has exactly the configured absents", len(absents) == 2, str(len(absents)))
    check("weekly offs and the holiday are marked", len(offs) == 5, str(len(offs)))
    check("present days carry an IN and an OUT time",
          all(v["in"] and v["out"] for v in present), str(present[:2]))

    def mins(t):
        h, m = t.split(":")
        return int(h) * 60 + int(m)
    ins = [mins(v["in"]) for v in present]
    durs = [mins(v["out"]) - mins(v["in"]) for v in present]
    check("IN time lands inside the first hour of the batch",
          all(540 <= i <= 600 for i in ins), f"{min(ins)}-{max(ins)} minutes")
    check("session length stays between 4 and 5 hours",
          all(240 <= d <= 300 for d in durs), f"{min(durs)}-{max(durs)} minutes")

    # how varied are the times across trainees on one working day?
    day = next(d for d in full["days"] if (full["rows"][0]["days"][d]["status"] == "P"))
    pairs = [(row["days"][day]["in"], row["days"][day]["out"]) for row in full["rows"]
             if row["days"][day]["status"] == "P"]
    top = max(pairs.count(p) for p in set(pairs))
    check("times are not all identical on a date", top / len(pairs) <= 0.30,
          f"busiest pair used by {top} of {len(pairs)} trainees")

    doc = S.get(f"{IO}/reports/{rep['id']}/pdf")
    check("PDF opens", doc.status_code == 200 and doc.content[:4] == b"%PDF",
          f"{len(doc.content)} bytes")
    with pymupdf.open(stream=doc.content, filetype="pdf") as pd:
        pages = pd.page_count
        text0 = pd[0].get_text()
        last = pd[pages - 1].get_text()
        rect = pd[0].rect
    check("A4 landscape page size", round(rect.width) == 842 and round(rect.height) == 595,
          f"{round(rect.width)}x{round(rect.height)}")
    check("header carries the department", "Department of Skill Development" in text0)
    check("header carries the course and QP code",
          "Self Employed Tailor" in text0 and "AMH/Q1947" in text0)
    check("report title printed", "MONTHLY IN-OUT REPORT" in text0)
    check("report window printed", "01-12-2026" in text0 and "31-12-2026" in text0,
          repr(text0[:200]))
    check("centre address printed", "Palojori" in text0)
    check("batch timing and batch ID printed",
          "09:00 AM" in text0 and "01:00 PM" in text0 and "BATCH-DEC-2026-01" in text0)
    check("table headings printed", "Beneficiary Code" in text0 and "Name of Trainees" in text0
          and "IN/OUT" in text0)
    check("every date column heading is on the page",
          all(lbl in text0 for lbl in full["labels"]), "missing: " +
          str([l for l in full["labels"] if l not in text0][:5]))
    check("table header repeats on the last page", "Beneficiary Code" in last and pages > 1,
          f"{pages} pages")
    check("IN and OUT times are selectable text",
          bool(re.search(r"\b09:\d\d\b", text0)) and bool(re.search(r"\b1[3-4]:\d\d\b", text0)),
          repr(text0[-160:]))
    check("weekly off marked in the grid", "WO" in text0)
    check("no demo watermark on a real report", "DEMO" not in text0.upper())
    first_names = [row["name"] for row in full["rows"][:3]]
    check("trainee names are printed in full", all(n in text0 for n in first_names),
          str(first_names))

    xls = S.get(f"{IO}/reports/{rep['id']}/excel")
    check("excel download works", xls.status_code == 200 and xls.content[:2] == b"PK",
          f"{len(xls.content)} bytes")
    if xls.status_code == 200:
        wbx = openpyxl.load_workbook(io.BytesIO(xls.content))
        wsx = wbx["IN-OUT Report"]
        vals = [c.value for c in wsx[8]]
        check("excel has the same table head", "Beneficiary Code" in vals and "IN/OUT" in vals,
              str(vals[:6]))

    # ---- authorised correction
    bad = S.post(f"{IO}/reports/{rep['id']}/corrections",
                 json={"row_id": r0["id"], "date": full["days"][1], "status": "P",
                       "in_time": "09:10", "out_time": "13:20", "remark": ""})
    check("a correction without a remark is refused", bad.status_code == 400, bad.text[:120])
    ok = S.post(f"{IO}/reports/{rep['id']}/corrections",
                json={"row_id": r0["id"], "date": full["days"][1], "status": "MP",
                      "remark": "Biometric device was down — register signed"})
    check("authorised correction accepted", ok.status_code == 200, ok.text[:160])
    rebuilt = S.post(f"{IO}/reports/{rep['id']}/rebuild")
    check("PDF rebuilt after the correction",
          rebuilt.status_code == 200 and rebuilt.json()["version"] == 2, rebuilt.text[:140])
    check("the correction is now an exception for review",
          rebuilt.json()["counters"]["exceptions"] >= 1,
          str(rebuilt.json()["exceptions"][:1]))
    with pymupdf.open(stream=S.get(f"{IO}/reports/{rep['id']}/pdf").content, filetype="pdf") as pd:
        check("MP shows in the rebuilt PDF", "MP" in pd[0].get_text())

    ver = S.post(f"{IO}/reports/{rep['id']}/verify")
    check("report can be marked verified",
          ver.status_code == 200 and ver.json()["verification_status"] == "verified",
          ver.text[:120])
    check("a generated report cannot be deleted",
          S.delete(f"{IO}/reports/{rep['id']}").status_code == 400)

    hist = S.get(f"{IO}/reports").json()
    mine = next((h for h in hist if h["id"] == rep["id"]), None)
    check("history keeps the report with its details",
          bool(mine) and mine["candidate_count"] == 50 and mine["report_no"].startswith("IOR/"),
          str({k: mine[k] for k in ("report_no", "candidate_count", "version",
                                    "verification_status")}) if mine else "missing")
    audit = S.get(f"{IO}/audit", params={"report_id": rep["id"]}).json()
    check("audit trail records the whole journey", len(audit) >= 5,
          str([a["action"] for a in audit]))

    # ---- demo mode watermark
    demo_cfg = {**cfg, "demo": True, "month": 2, "year": 2028, "paper": "A3"}
    demo = S.post(f"{IO}/reports", json={"config": demo_cfg, "rows": rows[:5],
                                         "source": "Demo mode"}).json()
    check("leap February has 29 days", len(demo["days"]) == 29, str(len(demo["days"])))
    S.post(f"{IO}/reports/{demo['id']}/generate")
    with pymupdf.open(stream=S.get(f"{IO}/reports/{demo['id']}/pdf").content, filetype="pdf") as pd:
        dtext = pd[0].get_text()
        drect = pd[0].rect
    check("demo PDF carries the DEMO watermark", "DEMO - NOT AN ATTENDANCE RECORD" in dtext)
    check("A3 landscape honoured", round(drect.width) == 1191, f"{round(drect.width)}")

    # ---- scope
    other = requests.Session()
    login(other, "companyadmin1@x.com", "Test@1234")
    seen = other.get(f"{IO}/reports").json()
    check("a company admin sees their own company's reports",
          any(h["id"] == rep["id"] for h in seen), f"{len(seen)} reports")
    low = requests.Session()
    login(low, "hr@finance.app", "Hr@12345")
    check("a mapped role can open the generator", low.get(f"{IO}/meta").status_code == 200)

    print("\n" + ("ALL PASSED" if not FAIL else f"{len(FAIL)} FAILED: {FAIL}"))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
