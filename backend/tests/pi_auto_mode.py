"""Automatic import mode: valid rows save themselves, money reports still wait,
and a missing job role can be created from the preview (preview environment only)."""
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
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
STAMP = int(time.time())
WO = f"WO-AUTO-{STAMP}"
NEW_ROLE = f"Test Trade {STAMP}"


def book(headers, rows, sheet="Sheet1"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def poll(c, jid, want, n=60):
    for _ in range(n):
        await asyncio.sleep(1.5)
        job = (await c.get(f"/api/portal-import/jobs/{jid}")).json()
        if job["status"] in want:
            return job
    return job


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    await db.users.update_one({"email": "admin@finance.app"},
                              {"$unset": {"active_company_id": ""}})
    comp = await db.companies.find_one({"company_code": "3YJW4A"}, {"_id": 0, "id": 1})
    center = await db.centers.find_one({"company_id": comp["id"]},
                                       {"_id": 0, "id": 1, "center_code": 1})
    proj = await db.projects.find_one({"name": "JSDMS"}, {"_id": 0, "id": 1, "entity_uid": 1})

    async with httpx.AsyncClient(base_url=API, timeout=120) as c:
        r = await c.post("/api/auth/login", json={"email": "admin@finance.app",
                                                  "password": "Admin@123"})
        assert r.status_code == 200, r.text
        c.headers["X-CSRF-Token"] = c.cookies.get("csrf_token") or ""
        meta = (await c.get("/api/portal-import/meta")).json()
        print("import mode:", meta["settings"]["import_mode"])
        assert meta["settings"]["import_mode"] == "auto", "Automatic must be the default"

        # 1. an operational report saves itself, with no approval call at all
        tpl = await c.get("/api/portal-import/templates/jsdms_work_order.xlsx?with_data=true")
        wb = openpyxl.load_workbook(io.BytesIO(tpl.content))
        de = wb["Data Entry"]
        for i, v in enumerate([WO, "LOI-AUTO", proj["entity_uid"], center["center_code"], "3YJW4A",
                               "2029-30", "16-04-2025", "31-03-2026", "BIRSA", "STT", "Satgawan",
                               1470000, 3, 0, "active", "auto mode"], start=1):
            de.cell(row=2, column=i, value=v)
        jr = wb["Job Role Targets"]
        for i, v in enumerate((WO, "Apparel", "Apparel", "Self Employed Tailor", "AMH/Q1947 v4.0",
                               "Category-I", "2.5", 300, 49, 0, 100, 0, 1470000, 1470000, ""),
                              start=1):
            jr.cell(row=2, column=i, value=v)
        buf = io.BytesIO()
        wb.save(buf)
        r = await c.post("/api/portal-import/jobs",
                         files={"files": ("Mashara_JSDMS_Work_Order.xlsx", buf.getvalue(), XLSX)})
        job = await poll(c, r.json()["id"], ("committed", "partial", "failed", "needs_mapping"))
        print("work order job:", job["status"], "auto_saved=", job.get("auto_saved"),
              {k: v for k, v in job["counters"].items() if v})
        assert job["status"] == "committed", job.get("progress")
        assert await db.work_orders.find_one({"wo_number": WO}), "nothing reached Work Orders"

        # 2. a payment report still waits for a person
        pay = book(["Work Order Number", "Invoice Number", "Payment Reference", "Payment Date",
                    "Amount Received", "Payment Mode"],
                   [[WO, f"INV-{STAMP}", f"UTR-{STAMP}", "01-05-2025", 100000, "NEFT"]])
        r = await c.post("/api/portal-import/jobs",
                         files={"files": ("JSDMS_Payment_Report.xlsx", pay, XLSX)})
        job2 = await poll(c, r.json()["id"], ("preview", "committed", "partial", "failed",
                                              "needs_mapping"))
        print("payment job:", job2["status"], {k: v for k, v in job2["counters"].items() if v})
        assert job2["status"] in ("preview", "needs_mapping"), \
            "a money report must not save itself"
        assert job2["counters"].get("reconciled", 0) == 0

        # 3. a batch whose job role is not in the master waits, then the role is created here
        batch_id = f"SIDH-AUTO-{STAMP}"
        bf = book(["Batch ID", "Batch Name", "Centre Code", "Project ID", "Job Role",
                   "Batch Start Date", "Batch End Date", "Batch Size", "Financial Year",
                   "Batch Status"],
                  [[batch_id, f"Auto batch {STAMP}", center["center_code"], proj["entity_uid"],
                    NEW_ROLE, "01-05-2025", "30-09-2025", 25, "2029-30", "ongoing"]])
        r = await c.post("/api/portal-import/jobs",
                         files={"files": ("SIDH_Batch_Report.xlsx", bf, XLSX)})
        jid3 = r.json()["id"]
        job3 = await poll(c, jid3, ("preview", "committed", "partial", "failed", "needs_mapping"))
        rows = (await c.get(f"/api/portal-import/jobs/{jid3}/rows")).json()["rows"]
        print("batch job:", job3["status"], [(x["status"],
                                              [u["value"] for u in x["unresolved"]]) for x in rows])
        held = [x for x in rows if x["status"] == "pending_mapping"]
        assert held and held[0]["unresolved"][0]["kind"] == "job_role"

        r = await c.post("/api/portal-import/pending/create-master", json={
            "kind": "job_role", "source_value": NEW_ROLE, "portal": "sidh",
            "report_key": "sidh_batch",
            "fields": {"name": NEW_ROLE, "qp_code": f"TST/Q{STAMP % 10000}", "sector": "Apparel",
                       "nsqf_level": "3"}})
        assert r.status_code == 200, r.text
        print("created job role:", r.json()["label"], "| cleared:", r.json()["cleared"])
        job3 = await poll(c, jid3, ("committed", "partial", "failed"), 30)
        print("batch job after create:", job3["status"],
              {k: v for k, v in job3["counters"].items() if v})
        assert await db.job_role_master.find_one({"name": NEW_ROLE}), "job role master missing"
        b = await db.batches.find_one({"sdms_batch_id": batch_id}, {"_id": 0, "id": 1, "name": 1})
        print("batch saved:", b)
        assert b, "the freed row did not save itself in Automatic mode"

        # 4. Review mode brings the approval step back
        await c.put("/api/portal-import/settings", json={
            "portal_priority": ["jsdms", "sidh", "sankalp"], "field_priority": {},
            "auto_approve_reports": [], "import_mode": "review"})
        wo2 = f"{WO}-R"
        de.cell(row=2, column=1, value=wo2)
        jr.cell(row=2, column=1, value=wo2)
        buf2 = io.BytesIO()
        wb.save(buf2)
        r = await c.post("/api/portal-import/jobs",
                         files={"files": ("Mashara_JSDMS_Work_Order.xlsx", buf2.getvalue(), XLSX)})
        job4 = await poll(c, r.json()["id"], ("preview", "committed", "partial", "failed",
                                              "needs_mapping"))
        print("review mode job:", job4["status"], {k: v for k, v in job4["counters"].items() if v})
        assert job4["status"] == "preview", "Review mode must stop at the preview"
        assert not await db.work_orders.find_one({"wo_number": wo2})
        await c.put("/api/portal-import/settings", json={
            "portal_priority": ["jsdms", "sidh", "sankalp"], "field_priority": {},
            "auto_approve_reports": [], "import_mode": "auto"})
        print("OK")


asyncio.run(main())
