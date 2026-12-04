"""Cross-file dependency: a SIDH batch report and its candidate report uploaded together."""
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
BATCH = f"SIDH-BT-{STAMP}"
CANDS = [f"SIDH-TR-{STAMP}-1", f"SIDH-TR-{STAMP}-2"]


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


async def poll(c, jid, want):
    for _ in range(60):
        await asyncio.sleep(1.5)
        job = (await c.get(f"/api/portal-import/jobs/{jid}")).json()
        if job["status"] in want:
            return job
    return job


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    await db.users.update_one({"email": "admin@finance.app"},
                              {"$unset": {"active_company_id": ""}})
    # a centre that already has a target for the year, so the batch passes the ERP's own rules
    t = await db.batch_targets.find_one({"total_target": {"$gt": 0}}, {"_id": 0})
    center = await db.centers.find_one({"id": t["center_id"]}, {"_id": 0, "center_code": 1, "id": 1})
    proj = await db.projects.find_one({"id": t["project_id"]}, {"_id": 0, "entity_uid": 1, "id": 1})
    role = await db.job_role_master.find_one({"active": {"$ne": False}}, {"_id": 0, "name": 1})
    print("centre", center["center_code"], "| project", proj["entity_uid"], "| year",
          t.get("target_year"), "| role", role["name"])

    batch_file = book(["Batch ID", "Batch Name", "Centre Code", "Project ID", "Job Role",
                       "Batch Start Date", "Batch End Date", "Batch Size", "Financial Year",
                       "Batch Status"],
                      [[BATCH, f"Smoke batch {STAMP}", center["center_code"], proj["entity_uid"],
                        role["name"], "01-05-2025", "30-09-2025", 30,
                        t.get("target_year") or "2025-26", "ongoing"]])
    cand_file = book(["Candidate ID", "Batch ID", "Candidate Name", "Gender", "Date of Birth",
                      "Mobile Number", "Job Role"],
                     [[CANDS[0], BATCH, "Test Candidate One", "Male", "01-01-2000", "9800000011",
                       role["name"]],
                      [CANDS[1], BATCH, "Test Candidate Two", "Female", "02-02-2001", "9800000012",
                       role["name"]]])

    async with httpx.AsyncClient(base_url=API, timeout=120) as c:
        r = await c.post("/api/auth/login", json={"email": "admin@finance.app",
                                                  "password": "Admin@123"})
        assert r.status_code == 200, r.text
        c.headers["X-CSRF-Token"] = c.cookies.get("csrf_token") or ""
        await c.put("/api/portal-import/settings", json={
            "portal_priority": ["jsdms", "sidh", "sankalp"], "field_priority": {},
            "auto_approve_reports": [], "import_mode": "review"})
        r = await c.post("/api/portal-import/jobs", files=[
            ("files", ("SIDH_Candidate_Report.xlsx", cand_file, XLSX)),
            ("files", ("SIDH_Batch_Report.xlsx", batch_file, XLSX))])
        assert r.status_code == 201, r.text
        jid = r.json()["id"]
        print("detected:", [(f["filename"], f["report_key"], f["state"]) for f in r.json()["files"]])
        job = await poll(c, jid, ("preview", "failed", "needs_mapping"))
        rows = (await c.get(f"/api/portal-import/jobs/{jid}/rows?limit=20")).json()["rows"]
        print("preview:", job["status"], {k: v for k, v in job["counters"].items() if v})
        for x in rows:
            print("  ", x["report_key"], x["row_no"], x["status"],
                  [lk["label"] for lk in x.get("linked_in_import") or []],
                  x["errors"], [u["value"] for u in x["unresolved"]])
        cands = [x for x in rows if x["entity"] == "candidate"]
        assert all(x["status"] == "new" for x in cands), "candidates did not see the staged batch"
        assert all(x.get("linked_in_import") for x in cands), "no in-import link recorded"

        r = await c.post(f"/api/portal-import/jobs/{jid}/approve", json={"all_valid": True})
        assert r.status_code == 200, r.text
        job = await poll(c, jid, ("committed", "partial", "failed"))
        print("after approve:", job["status"], {k: v for k, v in job["counters"].items() if v})
        for x in (await c.get(f"/api/portal-import/jobs/{jid}/rows?limit=20")).json()["rows"]:
            print("  ", x["report_key"], x["row_no"], x["status"], x["decision"],
                  (x.get("commit") or {}).get("error", ""))

    b = await db.batches.find_one({"sdms_batch_id": BATCH}, {"_id": 0, "id": 1, "name": 1})
    print("batch:", b)
    assert b, "batch was not created"
    n = await db.candidates.count_documents({"$or": [{"batch_id": b["id"]},
                                                     {"batch_ref_id": b["id"]}],
                                             "is_deleted": {"$ne": True}})
    print("candidates in batch:", n)
    assert n >= 2, "candidates did not land in the new batch"
    async with httpx.AsyncClient(base_url=API, timeout=60) as c:
        await c.post("/api/auth/login", json={"email": "admin@finance.app",
                                              "password": "Admin@123"})
        c.headers["X-CSRF-Token"] = c.cookies.get("csrf_token") or ""
        await c.put("/api/portal-import/settings", json={
            "portal_priority": ["jsdms", "sidh", "sankalp"], "field_priority": {},
            "auto_approve_reports": [], "import_mode": "auto"})
    print("OK")


asyncio.run(main())
