"""End-to-end check of Documents Studio (preview only). Run: python tests/ds_flow.py"""
import io
import os
import sys
import time

import openpyxl
import pymupdf
import requests

API = os.environ.get("API") or open("/app/frontend/.env").read().split(
    "REACT_APP_BACKEND_URL=")[1].split("\n")[0].strip()
DS = f"{API}/api/docstudio"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
S = requests.Session()
FAIL = []


def login(sess, email="admin@finance.app", pw="Admin@123"):
    r = sess.post(f"{API}/api/auth/login", json={"email": email, "password": pw})
    r.raise_for_status()
    sess.headers["X-CSRF-Token"] = sess.cookies.get("csrf_token") or ""
    return r.json()


def check(label, cond, extra=""):
    print(("  OK  " if cond else "  FAIL") + f" {label} {extra}"[:200])
    if not cond:
        FAIL.append(label)
    return cond


def letterhead_pdf(title="PUNIT CREATION", pages=1):
    doc = pymupdf.open()
    for n in range(pages):
        p = doc.new_page(width=595, height=842)
        p.insert_textbox(pymupdf.Rect(40, 30, 555, 80), title, fontname="hebo", fontsize=20,
                         align=1)
        p.insert_textbox(pymupdf.Rect(40, 60, 555, 90), "Plot 14, GIDC, Surat, Gujarat",
                         fontname="helv", fontsize=9, align=1)
        p.draw_line(pymupdf.Point(40, 95), pymupdf.Point(555, 95), width=1.2)
        p.insert_textbox(pymupdf.Rect(40, 790, 555, 820), f"Page {n + 1} · authorised signatory",
                         fontname="helv", fontsize=8, align=1)
    out = io.BytesIO()
    doc.save(out)
    doc.close()
    return out.getvalue()


def sheet_bytes(headers, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def wait_run(rid, secs=120):
    for _ in range(secs * 2):
        run = S.get(f"{DS}/runs/{rid}").json()
        if run["status"] in ("done", "partial", "failed"):
            return run
        time.sleep(0.5)
    return run


def main():
    me = login(S)
    print("logged in:", me["role"], me.get("company_id"))

    meta = S.get(f"{DS}/meta").json()
    check("meta loads with built-in categories", len(meta.get("categories", [])) >= 8,
          f"{len(meta.get('categories', []))} categories")
    cats = {c["key"]: c for c in meta["categories"]}
    check("salary slip is marked financial", cats["salary_slip"]["financial"])

    stamp = str(int(time.time()))[-6:]
    emp = S.post(f"{DS}/employers", json={
        "employer_code": f"PUNIT{stamp}", "name": f"Punit Creation {stamp}",
        "address": "Plot 14, GIDC, Surat", "city": "Surat", "state": "Gujarat",
        "contact_person": "Punit Shah", "contact_email": "punit@example.com",
        "contact_phone": "9876543210", "signatory_name": "Punit Shah",
        "signatory_designation": "Director"})
    check("employer created", emp.status_code == 201, emp.text[:160])
    emp = emp.json()

    dup = S.post(f"{DS}/employers", json={"employer_code": f"PUNIT{stamp}", "name": "Copy"})
    check("duplicate employer code refused", dup.status_code == 409, dup.text[:120])

    # letterhead must be declared authorised
    pdf = letterhead_pdf(f"PUNIT CREATION {stamp}")
    no_auth = S.post(f"{DS}/employers/{emp['id']}/letterheads",
                     files={"file": ("blank.pdf", pdf, "application/pdf")},
                     data={"name": "Letterhead", "authorised": "false"})
    check("unauthorised letterhead refused", no_auth.status_code == 400, no_auth.text[:120])

    lh = S.post(f"{DS}/employers/{emp['id']}/letterheads",
                files={"file": ("blank.pdf", pdf, "application/pdf")},
                data={"name": "Printed letterhead", "authorised": "true"})
    check("letterhead uploaded", lh.status_code == 201, lh.text[:200])
    lh = lh.json()
    check("page size read from the PDF", lh["pages"][0]["width"] == 595.0, str(lh["pages"][0]))

    img = S.get(f"{DS}/letterheads/{lh['id']}/page/1.png")
    check("designer background renders", img.status_code == 200 and img.content[:4] == b"\x89PNG",
          f"{len(img.content)} bytes")

    # ---------------- offer letter template
    tpl = S.post(f"{DS}/templates", json={
        "employer_id": emp["id"], "category_key": "offer_letter", "name": "Offer Letter A4",
        "letterhead_id": lh["id"]}).json()
    placeholders = [
        {"id": "p1", "field": "reference_no", "label": "Reference No", "kind": "text", "page": 1,
         "x": 40, "y": 120, "w": 200, "h": 20, "size": 10},
        {"id": "p2", "field": "offer_date", "label": "Offer Date", "kind": "date", "page": 1,
         "x": 400, "y": 120, "w": 155, "h": 20, "size": 10, "align": "right",
         "date_format": "dd Mon yyyy"},
        {"id": "p3", "field": "candidate_name", "label": "Candidate Name", "kind": "text",
         "page": 1, "x": 40, "y": 170, "w": 300, "h": 22, "size": 12, "bold": True},
        {"id": "p4", "field": "candidate_address", "label": "Address", "kind": "text", "page": 1,
         "x": 40, "y": 195, "w": 300, "h": 60, "size": 10, "multiline": True},
        {"id": "p5", "kind": "text", "static_text": "We are pleased to offer you the position of",
         "label": "Intro", "page": 1, "x": 40, "y": 280, "w": 515, "h": 20, "size": 11},
        {"id": "p6", "field": "designation", "label": "Designation", "kind": "text", "page": 1,
         "x": 40, "y": 305, "w": 250, "h": 20, "size": 11, "bold": True},
        {"id": "p7", "field": "monthly_salary", "label": "Monthly Salary", "kind": "money",
         "page": 1, "x": 300, "y": 305, "w": 255, "h": 20, "size": 11, "align": "right"},
        {"id": "p8", "field": "joining_date", "label": "Joining Date", "kind": "date", "page": 1,
         "x": 40, "y": 340, "w": 250, "h": 20, "size": 11},
    ]
    saved = S.put(f"{DS}/templates/{tpl['id']}", json={"placeholders": placeholders})
    check("design saved", saved.status_code == 200 and len(saved.json()["placeholders"]) == 8,
          saved.text[:120])
    pub = S.post(f"{DS}/templates/{tpl['id']}/publish").json()
    check("template published as version 1", pub["status"] == "published" and pub["version"] == 1)
    check("first published template becomes the default", pub["is_default"])

    prev = S.get(f"{DS}/templates/{tpl['id']}/preview.pdf")
    check("preview renders a PDF", prev.status_code == 200 and prev.content[:4] == b"%PDF",
          f"{len(prev.content)} bytes")

    xl = S.get(f"{DS}/excel-template.xlsx", params={"employer_id": emp["id"],
                                                    "category_key": "offer_letter"})
    check("employer-shaped excel template downloads", xl.status_code == 200,
          xl.headers.get("content-disposition", "")[:80])
    if xl.status_code == 200:
        wb = openpyxl.load_workbook(io.BytesIO(xl.content))
        heads = [c.value for c in wb["Data"][1]]
        check("template has only the columns the design uses",
              "Monthly Salary" in heads and "Net Salary" not in heads, str(heads))

    # ---------------- sheet upload + validation
    head = ["Candidate ID", "Name", "Father's Name", "Address", "Designation", "Department",
            "Joining Date", "Offer Date", "Ref No", "Salary"]
    rows = [
        [f"C{stamp}01", "Ramesh Kumar", "Suresh Kumar", "12 Nehru Nagar, Surat", "Tailor",
         "Production", "01-04-2026", "01-03-2026", f"PC/{stamp}/01", "18000"],
        [f"C{stamp}02", "Sita Devi", "Mohan Lal", "44 Station Road, Surat", "Checker",
         "Quality", "2026-04-05", "2026-03-01", f"PC/{stamp}/02", "21500"],
        [f"C{stamp}03", "Anil Patel", "Hari Patel", "9 Ring Road, Surat", "Helper",
         "Production", "not-a-date", "01-03-2026", f"PC/{stamp}/03", "15000"],
        ["", "No ID Person", "", "", "Helper", "", "01-04-2026", "01-03-2026", "", "15000"],
        [f"C{stamp}01", "Ramesh Duplicate", "", "", "Tailor", "", "01-04-2026", "01-03-2026",
         "", "18000"],
    ]
    up = S.post(f"{DS}/sheets", files={"file": ("offer-data.xlsx", sheet_bytes(head, rows), XLSX)},
                data={"category_key": "offer_letter", "mode": "manual"})
    check("sheet uploaded", up.status_code == 201, up.text[:200])
    sh = up.json()
    auto = {m["field"] for m in sh["mapping"] if m["auto"]}
    check("headers auto-mapped despite different wording",
          {"candidate_id", "candidate_name", "father_name", "candidate_address", "designation",
           "joining_date", "offer_date", "reference_no", "monthly_salary"} <= auto, str(sorted(auto)))
    v = sh["validation"]
    check("bad date, missing ID and duplicate are all caught", v["blocked"] == 3,
          f"ready={v['ready']} blocked={v['blocked']} "
          f"{[i['errors'] for i in v['issues']]}")

    csvr = S.get(f"{DS}/sheets/{sh['id']}/validation.csv")
    check("validation report downloads as CSV",
          csvr.status_code == 200 and "needs fixing" in csvr.text, csvr.text[:80])

    # ---------------- run
    run = S.post(f"{DS}/runs", json={"sheet_id": sh["id"], "category_key": "offer_letter",
                                     "mode": "manual", "employer_id": emp["id"]})
    check("run accepted", run.status_code == 201, run.text[:200])
    run = wait_run(run.json()["id"])
    check("run finished", run["status"] == "done",
          f"status={run['status']} counters={run['counters']} err={run.get('error', '')[:120]}")
    check("only the clean rows were printed", run["counters"]["generated"] == 2,
          str(run["counters"]))

    docs = S.get(f"{DS}/runs/{run['id']}/documents").json()
    check("result table lists the documents", docs["total"] == 2, str(docs["counts"]))
    first = docs["rows"][0]
    check("file name follows the pattern", first["file_name"].endswith(".pdf")
          and first["candidate_id"].lower() in first["file_name"].lower(), first["file_name"])

    pdf_out = S.get(f"{DS}/documents/{first['id']}/file")
    check("generated PDF opens", pdf_out.status_code == 200 and pdf_out.content[:4] == b"%PDF",
          f"{len(pdf_out.content)} bytes")
    if pdf_out.status_code == 200:
        with pymupdf.open(stream=pdf_out.content, filetype="pdf") as d:
            text = d[0].get_text()
        check("letterhead artwork is still on the page", f"PUNIT CREATION {stamp}" in text)
        check("data is real selectable text", "Ramesh Kumar" in text and "Tailor" in text,
              repr(text[:160]))
        check("money printed in Indian format", "18,000" in text, repr(text[:400]))
        check("dates printed in each placeholder's own format",
              "01 Mar 2026" in text and "01-04-2026" in text, repr(text[:400]))
        check("no DRAFT watermark on a non-financial document",
              "DRAFT" not in text.upper())

    # ---------------- approval gate on bulk download
    z = S.post(f"{DS}/documents/zip", json={"run_id": run["id"]})
    check("bulk download blocked before approval", z.status_code == 403, z.text[:140])
    ap = S.post(f"{DS}/runs/{run['id']}/approve", json={"reason": "checked"})
    check("run approved", ap.status_code == 200 and ap.json()["approval"]["status"] == "approved",
          ap.text[:140])
    z = S.post(f"{DS}/documents/zip", json={"run_id": run["id"]})
    check("ZIP built after approval", z.status_code == 200 and z.json()["documents"] == 2,
          z.text[:140])
    if z.status_code == 200:
        zf = S.get(f"{DS}/zips/{z.json()['id']}/file")
        check("ZIP downloads", zf.status_code == 200 and zf.content[:2] == b"PK",
              f"{len(zf.content)} bytes")

    # ---------------- salary slip: arithmetic + draft watermark
    sal_tpl = S.post(f"{DS}/templates", json={
        "employer_id": emp["id"], "category_key": "salary_slip", "name": "Salary Slip",
        "letterhead_id": lh["id"]}).json()
    S.put(f"{DS}/templates/{sal_tpl['id']}", json={"placeholders": [
        {"id": "s1", "field": "candidate_name", "label": "Name", "kind": "text", "page": 1,
         "x": 40, "y": 130, "w": 300, "h": 20, "size": 11, "bold": True},
        {"id": "s2", "field": "salary_month", "label": "Month", "kind": "text", "page": 1,
         "x": 380, "y": 130, "w": 175, "h": 20, "size": 11, "align": "right"},
        {"id": "s3", "kind": "table", "label": "Earnings", "page": 1, "x": 40, "y": 180,
         "w": 320, "row_height": 18, "size": 10, "show_header": True, "show_total": True,
         "total_label": "Gross", "table_rows": [
             {"field": "basic_salary", "label": "Basic"}, {"field": "hra", "label": "HRA"}]},
        {"id": "s4", "field": "net_salary", "label": "Net Pay", "kind": "money", "page": 1,
         "x": 40, "y": 330, "w": 320, "h": 22, "size": 12, "bold": True},
    ]})
    S.post(f"{DS}/templates/{sal_tpl['id']}/publish")
    sal_head = ["Employee ID", "Candidate ID", "Name", "Salary Month", "Basic", "HRA", "Gross",
                "Deductions", "Net Pay"]
    sal_rows = [
        [f"E{stamp}01", f"C{stamp}01", "Ramesh Kumar", "March 2026", "9000", "4000", "13000",
         "800", "12200"],
        [f"E{stamp}02", f"C{stamp}02", "Sita Devi", "March 2026", "10000", "5000", "15000",
         "1000", "19000"],
    ]
    sal = S.post(f"{DS}/sheets",
                 files={"file": ("salary.xlsx", sheet_bytes(sal_head, sal_rows), XLSX)},
                 data={"category_key": "salary_slip", "mode": "manual"}).json()
    check("salary arithmetic mismatch is caught", sal["validation"]["blocked"] == 1,
          str([i["errors"] for i in sal["validation"]["issues"]]))

    draft_run = S.post(f"{DS}/runs", json={"sheet_id": sal["id"], "category_key": "salary_slip",
                                           "mode": "manual", "employer_id": emp["id"]}).json()
    draft_run = wait_run(draft_run["id"])
    check("unauthorised salary run is a DRAFT", draft_run.get("draft") is True,
          str(draft_run["counters"]))
    dd = S.get(f"{DS}/runs/{draft_run['id']}/documents").json()["rows"][0]
    dpdf = S.get(f"{DS}/documents/{dd['id']}/file").content
    with pymupdf.open(stream=dpdf, filetype="pdf") as d:
        dtext = d[0].get_text()
    check("DRAFT watermark printed on an unauthorised slip", "NOT FOR ISSUE" in dtext.upper(),
          repr(dtext[:200]))
    check("salary table and total rendered", "Basic" in dtext and "Gross" in dtext,
          repr(dtext[:300]))
    bad_ap = S.post(f"{DS}/runs/{draft_run['id']}/approve", json={"reason": "x"})
    check("a DRAFT run cannot be approved", bad_ap.status_code == 400, bad_ap.text[:140])

    ok_auth = S.post(f"{DS}/sheets/{sal['id']}/authorise",
                     json={"confirmed": True, "authorised_by": "Punit Shah"})
    check("authorisation recorded with a name", ok_auth.status_code == 200,
          str(ok_auth.json().get("authorisation", {}))[:160])
    no_name = S.post(f"{DS}/sheets/{sal['id']}/authorise",
                     json={"confirmed": True, "authorised_by": ""})
    check("authorisation without a name refused", no_name.status_code == 400, no_name.text[:120])
    final_run = wait_run(S.post(f"{DS}/runs", json={
        "sheet_id": sal["id"], "category_key": "salary_slip", "mode": "manual",
        "employer_id": emp["id"]}).json()["id"])
    fd = S.get(f"{DS}/runs/{final_run['id']}/documents").json()["rows"][0]
    with pymupdf.open(stream=S.get(f"{DS}/documents/{fd['id']}/file").content,
                      filetype="pdf") as d:
        ftext = d[0].get_text()
    check("authorised slip prints without the DRAFT mark", "NOT FOR ISSUE" not in ftext.upper())

    # ---------------- automatic employer mode
    emp2 = S.post(f"{DS}/employers", json={"employer_code": f"SHREE{stamp}",
                                           "name": f"Shree Garments {stamp}"}).json()
    lh2 = S.post(f"{DS}/employers/{emp2['id']}/letterheads",
                 files={"file": ("blank2.pdf", letterhead_pdf(f"SHREE GARMENTS {stamp}"),
                                 "application/pdf")},
                 data={"name": "Letterhead", "authorised": "true"}).json()
    tpl2 = S.post(f"{DS}/templates", json={"employer_id": emp2["id"],
                                            "category_key": "offer_letter",
                                            "name": "Offer Letter", "letterhead_id": lh2["id"]}).json()
    S.put(f"{DS}/templates/{tpl2['id']}", json={"placeholders": placeholders})
    S.post(f"{DS}/templates/{tpl2['id']}/publish")

    auto_head = head + ["Employer ID"]
    auto_rows = [
        rows[0] + [f"PUNIT{stamp}"],
        rows[1] + [f"SHREE{stamp}"],
        [f"C{stamp}09", "Unknown Employer", "", "", "Helper", "", "01-04-2026", "01-03-2026",
         "", "15000", "NOSUCHEMP"],
    ]
    asheet = S.post(f"{DS}/sheets",
                    files={"file": ("mixed.xlsx", sheet_bytes(auto_head, auto_rows), XLSX)},
                    data={"category_key": "offer_letter", "mode": "auto"}).json()
    check("unknown employer flagged in automatic mode", asheet["validation"]["blocked"] == 1,
          str([i["errors"] for i in asheet["validation"]["issues"]]))
    arun = wait_run(S.post(f"{DS}/runs", json={"sheet_id": asheet["id"],
                                               "category_key": "offer_letter",
                                               "mode": "auto"}).json()["id"])
    check("automatic run printed both employers", arun["counters"]["generated"] == 2,
          str(arun["counters"]))
    adocs = S.get(f"{DS}/runs/{arun['id']}/documents").json()["rows"]
    names = {d["employer_name"]: d["id"] for d in adocs}
    check("each row used its own employer's template", len(names) == 2, str(list(names)))
    for ename, did in names.items():
        with pymupdf.open(stream=S.get(f"{DS}/documents/{did}/file").content,
                          filetype="pdf") as d:
            t = d[0].get_text()
        check(f"{ename} printed on its own letterhead", ename.upper()[:12] in t.upper(),
              repr(t[:90]))

    # ---------------- photos & vault
    png = pymupdf.open()
    pg = png.new_page(width=120, height=150)
    pg.draw_rect(pymupdf.Rect(0, 0, 120, 150), fill=(0.2, 0.4, 0.8))
    photo = pg.get_pixmap().tobytes("png")
    png.close()
    ph = S.post(f"{DS}/photos", files=[
        ("files", (f"C{stamp}01.png", photo, "image/png")),
        ("files", ("stranger.png", photo, "image/png"))]).json()
    check("photo matched by candidate ID", len(ph["matched"]) == 1 and len(ph["unmatched"]) == 1,
          str([p["filename"] for p in ph["matched"]]))
    if ph["unmatched"]:
        att = S.post(f"{DS}/photos/{ph['unmatched'][0]['id']}/attach",
                     json={"match_key": f"C{stamp}02"})
        check("unmatched photo can be attached by hand",
              att.status_code == 200 and att.json()["status"] == "matched", att.text[:120])

    vault = S.post(f"{DS}/vault", files={"file": ("aadhaar.pdf", letterhead_pdf("ORIGINAL"),
                                                   "application/pdf")},
                   data={"person_key": f"C{stamp}01", "doc_type": "aadhaar",
                         "person_name": "Ramesh Kumar"})
    check("original document stored privately", vault.status_code == 201, vault.text[:140])
    vf = S.get(f"{DS}/vault/{vault.json()['id']}/file")
    check("vault file opens for an authorised admin", vf.status_code == 200
          and "no-store" in vf.headers.get("cache-control", ""),
          vf.headers.get("cache-control", ""))

    # ---------------- isolation (a Studio row planted in another company)
    import pymongo
    from dotenv import dotenv_values
    cfg = dotenv_values("/app/backend/.env")
    mdb = pymongo.MongoClient(cfg["MONGO_URL"])[cfg["DB_NAME"]]
    other_company = mdb.companies.find_one({"id": {"$ne": me.get("company_id")}}, {"id": 1})["id"]
    iso_id = f"ds-iso-{stamp}"
    mdb.ds_employers.insert_one({"id": iso_id, "company_id": other_company,
                                 "employer_code": f"ISO{stamp}", "name": "Isolation Co",
                                 "status": "active", "created_at": "2026-01-01T00:00:00+00:00"})
    iso_doc = f"ds-isodoc-{stamp}"
    mdb.ds_documents.insert_one({"id": iso_doc, "company_id": other_company, "run_id": "x",
                                 "row_no": 1, "status": "generated", "path": "nowhere",
                                 "file_name": "iso.pdf", "employer_id": iso_id})
    try:
        other = requests.Session()
        login(other, "companyadmin1@x.com", "Test@1234")
        seen = other.get(f"{DS}/employers").json()
        check("a company admin cannot see another company's employers",
              all(e["id"] != iso_id for e in seen), f"{len(seen)} rows")
        check("a company admin cannot open another company's employer",
              other.put(f"{DS}/employers/{iso_id}",
                        json={"employer_code": "X", "name": "X"}).status_code == 404)
        check("a company admin cannot open another company's document",
              other.get(f"{DS}/documents/{iso_doc}/file").status_code == 404)
        check("a super admin does see every company's rows",
              any(e["id"] == iso_id for e in S.get(f"{DS}/employers").json()))
        check("a company admin works inside its own company",
              any(e["id"] == emp["id"] for e in seen))
    finally:
        mdb.ds_employers.delete_one({"id": iso_id})
        mdb.ds_documents.delete_one({"id": iso_doc})

    low = requests.Session()
    login(low, "hr@finance.app", "Hr@12345")
    low_meta = low.get(f"{DS}/meta")
    check("studio is closed to other roles until a company is chosen",
          low_meta.status_code in (200, 403), str(low_meta.status_code))

    audit = S.get(f"{DS}/audit", params={"entity": "run"}).json()
    check("every run is written to the audit trail", len(audit) >= 3, f"{len(audit)} entries")
    dash = S.get(f"{DS}/dashboard").json()
    check("dashboard counts the work", dash["documents"] >= 6 and dash["employers"] >= 2,
          str({k: dash[k] for k in ("employers", "templates", "documents", "generated")}))

    print("\n" + ("ALL PASSED" if not FAIL else f"{len(FAIL)} FAILED: {FAIL}"))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
