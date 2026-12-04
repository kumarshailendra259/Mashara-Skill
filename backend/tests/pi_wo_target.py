"""End-to-end check: JSDMS Work Order + Job Role Targets template, under the company a
Super Admin has selected in the header (preview environment only)."""
import asyncio
import io
import os
import time

import httpx
import openpyxl
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv("/app/backend/.env")
API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split("\n")[0].strip()
COMPANY_CODE = "3YJW4A"
YEAR = "2028-29"
STAMP = int(time.time())
WO_A, WO_B = f"WO-PIA-{STAMP}", f"WO-PIB-{STAMP}"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def wo_row(wo, value, fy, center, project):
    return [wo, f"LOI-{wo}", project, center, COMPANY_CODE, fy, "16-04-2025", "31-03-2026",
            "BIRSA", "STT", "Satgawan", value, 3, 0, "active", "Imported in test"]


async def poll(c, jid, want):
    for _ in range(60):
        await asyncio.sleep(1.5)
        job = (await c.get(f"/api/portal-import/jobs/{jid}")).json()
        if job["status"] in want:
            return job
    return job


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    comp = await db.companies.find_one({"company_code": COMPANY_CODE}, {"_id": 0, "id": 1, "name": 1})
    center = await db.centers.find_one({"company_id": comp["id"]},
                                       {"_id": 0, "id": 1, "center_code": 1, "name": 1})
    proj = await db.projects.find_one({"name": "JSDMS"}, {"_id": 0, "id": 1, "entity_uid": 1})
    await db.users.update_one({"email": "admin@finance.app"},
                              {"$set": {"active_company_id": comp["id"]}})
    tq = {"project_id": proj["id"], "center_id": center["id"], "target_year": YEAR}
    prior = await db.batch_targets.find_one(tq, {"_id": 0}) or {}
    base = {str(r.get("job_role")): int(r.get("count") or 0)
            for r in prior.get("job_role_targets") or []}
    print("company", comp["name"], "| centre", center["center_code"], "| prior targets", base)

    async with httpx.AsyncClient(base_url=API, timeout=120) as c:
        r = await c.post("/api/auth/login", json={"email": "admin@finance.app",
                                                  "password": "Admin@123"})
        assert r.status_code == 200, r.text
        c.headers["X-CSRF-Token"] = c.cookies.get("csrf_token") or ""

        await c.put("/api/portal-import/settings", json={
            "portal_priority": ["jsdms", "sidh", "sankalp"], "field_priority": {},
            "auto_approve_reports": [], "import_mode": "review"})
        r = await c.get("/api/portal-import/templates/jsdms_work_order.xlsx?with_data=true")
        wb = openpyxl.load_workbook(io.BytesIO(r.content))
        info = {row[0].value: row[1].value for row in wb["Template Information"].iter_rows()
                if row[0].value}
        assert info.get("Company Name") == comp["name"], \
            f"template built for {info.get('Company Name')}, not the selected company"
        md = wb["Master Data"]
        titles = {md.cell(row=1, column=i).value: i for i in range(1, 40)
                  if md.cell(row=1, column=i).value}
        assert COMPANY_CODE in [md.cell(row=i, column=titles["Company"]).value
                                for i in range(3, 12)]
        assert center["center_code"] in [md.cell(row=i, column=titles["Training Center"]).value
                                         for i in range(3, 400)], "own centre missing from template"
        print("template sheets:", wb.sheetnames)

        de = wb["Data Entry"]
        for n, row in enumerate([wo_row(WO_A, 3339000, YEAR, center["center_code"],
                                        proj["entity_uid"]),
                                 wo_row(WO_B, 1470000, YEAR, center["center_code"],
                                        proj["entity_uid"])], start=2):
            for i, v in enumerate(row, start=1):
                de.cell(row=n, column=i, value=v)
        jr = wb["Job Role Targets"]
        for n, row in enumerate([
            (WO_A, "Apparel", "Apparel", "Self Employed Tailor", "AMH/Q1947 v4.0", "Category-I",
             "2.5", 300, 49, 0, 150, 0, 2205000, 2205000, ""),
            (WO_A, "IT-ITES", "Business Process Management", "Domestic Data Entry Operator",
             "SSC/Q2212 v3.0", "Category-II", "3", 450, 42, 0, 60, 0, 1134000, 1134000, ""),
            (WO_B, "Apparel", "Apparel", "Self Employed Tailor", "AMH/Q1947 v4.0", "Category-I",
             "2.5", 300, 49, 0, 100, 0, 1470000, 1470000, ""),
        ], start=2):
            for i, v in enumerate(row, start=1):
                jr.cell(row=n, column=i, value=v)
        buf = io.BytesIO()
        wb.save(buf)

        r = await c.post("/api/portal-import/jobs",
                         files={"files": ("Mashara_JSDMS_Work_Order.xlsx", buf.getvalue(), XLSX)})
        assert r.status_code == 201, r.text
        job = r.json()
        print("sheets detected:", [(f["sheet"], f["report_key"], f["n_rows"], f["state"])
                                   for f in job["files"]])
        job = await poll(c, job["id"], ("preview", "failed", "needs_mapping"))
        print("preview:", job["status"], {k: v for k, v in job["counters"].items() if v})
        rr = (await c.get(f"/api/portal-import/jobs/{job['id']}/rows?limit=20")).json()
        for row in rr["rows"]:
            print("  ", row["report_key"], row["row_no"], row["status"], row["ext_key"],
                  row["errors"], [u["label"] + "=" + u["value"] for u in row["unresolved"]])
        assert job["status"] == "preview", job.get("progress")

        r = await c.post(f"/api/portal-import/jobs/{job['id']}/approve", json={"all_valid": True})
        assert r.status_code == 200, r.text
        job = await poll(c, job["id"], ("committed", "partial", "failed"))
        print("committed:", job["status"], {k: v for k, v in job["counters"].items() if v})
        rr = (await c.get(f"/api/portal-import/jobs/{job['id']}/rows?limit=20")).json()
        for row in rr["rows"]:
            print("  ", row["report_key"], row["row_no"], row["status"], row["decision"],
                  (row.get("commit") or {}).get("error", ""))
        assert job["status"] == "committed", "not everything committed"

        # the same workbook a second time must not create or change anything
        r = await c.post("/api/portal-import/jobs",
                         files={"files": ("Mashara_JSDMS_Work_Order.xlsx", buf.getvalue(), XLSX)})
        job2 = await poll(c, r.json()["id"], ("preview", "failed", "needs_mapping"))
        print("re-upload:", job2["status"], {k: v for k, v in job2["counters"].items() if v})
        assert job2["counters"].get("new", 0) == 0, "a second upload would create duplicates"
        assert job2["counters"].get("update", 0) == 0, "a second upload would change the target"

    for wo in (WO_A, WO_B):
        doc = await db.work_orders.find_one({"wo_number": wo}, {"_id": 0, "id": 1, "center_id": 1,
                                                                "work_order_value": 1})
        print("work order", wo, "->", doc)
        assert doc and doc["center_id"] == center["id"]
    t = await db.batch_targets.find_one(tq, {"_id": 0})
    got = {str(r.get("job_role")): int(r.get("count") or 0)
           for r in (t or {}).get("job_role_targets") or []}
    print("targets now:", got, "total", t.get("total_target"))
    assert got.get("Self Employed Tailor") == base.get("Self Employed Tailor", 0) + 250
    assert got.get("Domestic Data Entry Operator") == base.get("Domestic Data Entry Operator", 0) + 60
    assert t["total_target"] == sum(got.values())
    async with httpx.AsyncClient(base_url=API, timeout=60) as c:
        await c.post("/api/auth/login", json={"email": "admin@finance.app",
                                              "password": "Admin@123"})
        c.headers["X-CSRF-Token"] = c.cookies.get("csrf_token") or ""
        await c.put("/api/portal-import/settings", json={
            "portal_priority": ["jsdms", "sidh", "sankalp"], "field_priority": {},
            "auto_approve_reports": [], "import_mode": "auto"})
    print("OK")


asyncio.run(main())
