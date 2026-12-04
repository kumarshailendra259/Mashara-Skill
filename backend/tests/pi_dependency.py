"""Cross-sheet dependency: Work Orders in sheet 1 + their job-role targets in sheet 2,
including a target row that points at a Work Order nobody has (preview environment only)."""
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
YEAR = "2027-28"
STAMP = int(time.time())
WO_A, WO_B, WO_GHOST = f"WO-DEPA-{STAMP}", f"WO-DEPB-{STAMP}", f"WO-GHOST-{STAMP}"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def wo_row(wo, value, fy, center, project):
    return [wo, f"LOI-{wo}", project, center, COMPANY_CODE, fy, "16-04-2025", "31-03-2026",
            "BIRSA", "STT", "Satgawan", value, 3, 0, "active", "Dependency test"]


def jr(wo, role, qp, target, fee):
    return (wo, "Apparel", "Apparel", role, qp, "Category-I", "2.5", 300, 49, 0, target, 0, fee,
            fee, "")


async def poll(c, jid, want):
    for _ in range(60):
        await asyncio.sleep(1.5)
        job = (await c.get(f"/api/portal-import/jobs/{jid}")).json()
        if job["status"] in want:
            return job
    return job


async def rows_of(c, jid):
    return (await c.get(f"/api/portal-import/jobs/{jid}/rows?limit=50")).json()["rows"]


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    comp = await db.companies.find_one({"company_code": COMPANY_CODE}, {"_id": 0, "id": 1, "name": 1})
    center = await db.centers.find_one({"company_id": comp["id"]},
                                       {"_id": 0, "id": 1, "center_code": 1})
    proj = await db.projects.find_one({"name": "JSDMS"}, {"_id": 0, "id": 1, "entity_uid": 1})
    # the Super Admin has no company selected in the header, like the live site
    await db.users.update_one({"email": "admin@finance.app"},
                              {"$unset": {"active_company_id": ""}})
    tq = {"project_id": proj["id"], "center_id": center["id"], "target_year": YEAR}
    prior = await db.batch_targets.find_one(tq, {"_id": 0}) or {}
    base = {str(x.get("job_role")): int(x.get("count") or 0)
            for x in prior.get("job_role_targets") or []}
    print("prior targets", base)
    print("centre", center["center_code"], "| company", COMPANY_CODE, "| project",
          proj["entity_uid"])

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
        md = wb["Master Data"]
        titles = {md.cell(row=1, column=i).value: i for i in range(1, 40)
                  if md.cell(row=1, column=i).value}
        codes = [md.cell(row=i, column=titles["Company"]).value for i in range(3, 200)]
        assert COMPANY_CODE in codes, "a Super Admin's template must carry every company"
        print("companies in template:", len([x for x in codes if x]))

        de = wb["Data Entry"]
        for n, row in enumerate([wo_row(WO_A, 3339000, YEAR, center["center_code"],
                                        proj["entity_uid"]),
                                 wo_row(WO_B, 1470000, YEAR, center["center_code"],
                                        proj["entity_uid"])], start=2):
            for i, v in enumerate(row, start=1):
                de.cell(row=n, column=i, value=v)
        sheet2 = wb["Job Role Targets"]
        for n, row in enumerate([
            jr(WO_A, "Self Employed Tailor", "AMH/Q1947 v4.0", 150, 2205000),
            jr(WO_A, "Domestic Data Entry Operator", "SSC/Q2212 v3.0", 60, 1134000),
            jr(WO_B, "Self Employed Tailor", "AMH/Q1947 v4.0", 100, 1470000),
            jr(WO_GHOST, "Self Employed Tailor", "AMH/Q1947 v4.0", 40, 588000),
        ], start=2):
            for i, v in enumerate(row, start=1):
                sheet2.cell(row=n, column=i, value=v)
        buf = io.BytesIO()
        wb.save(buf)

        r = await c.post("/api/portal-import/jobs",
                         files={"files": ("Mashara_JSDMS_Work_Order.xlsx", buf.getvalue(), XLSX)})
        assert r.status_code == 201, r.text
        jid = r.json()["id"]
        job = await poll(c, jid, ("preview", "failed", "needs_mapping"))
        print("preview:", job["status"], {k: v for k, v in job["counters"].items() if v})
        for x in await rows_of(c, jid):
            print("  ", x["report_key"], x["row_no"], x["status"],
                  "linked=" + str([lk["label"] for lk in x.get("linked_in_import") or []]),
                  [f"{u['kind']}:{u['value']}:{u.get('reason')}" for u in x["unresolved"]])
        rr = await rows_of(c, jid)
        ready = [x for x in rr if x["status"] in ("new", "update")]
        held = [x for x in rr if x["status"] == "pending_mapping"]
        assert len(ready) == 5, f"expected 2 work orders + 3 job roles ready, got {len(ready)}"
        assert len(held) == 1 and held[0]["unresolved"][0]["value"] == WO_GHOST
        assert job["counters"].get("linked") == 3, job["counters"]

        # suggestions are offered, never applied
        sg = (await c.get("/api/portal-import/pending/suggest",
                          params={"kind": "work_order", "value": WO_GHOST,
                                  "portal": "jsdms"})).json()
        print("suggest:", sg["reason"], [s["label"] for s in sg["suggestions"]][:3])

        # approve only the child row: its parent must be pulled in with it
        child = next(x for x in rr if x["report_key"] == "jsdms_wo_job_role"
                     and x["status"] in ("new", "update"))
        r = await c.post(f"/api/portal-import/jobs/{jid}/approve", json={"row_ids": [child["id"]]})
        assert r.status_code == 200, r.text
        print("parents included:", r.json().get("parents_included"))
        assert r.json().get("parents_included"), "the staged Work Order was not included"
        job = await poll(c, jid, ("committed", "partial", "failed"))
        print("after partial approve:", job["status"],
              {k: v for k, v in job["counters"].items() if v})
        assert await db.work_orders.find_one({"wo_number": WO_A}), "parent not saved"

        # type the missing Work Order into the import, then the held row clears
        r = await c.post(f"/api/portal-import/jobs/{jid}/rows/add", json={
            "report_key": "jsdms_work_order",
            "data": {"work_order_no": WO_GHOST, "loi_number": "LOI-GHOST",
                     "project_code": proj["entity_uid"], "center_code": center["center_code"],
                     "company_code": COMPANY_CODE, "fy": YEAR, "issue_date": "16-04-2025",
                     "expiry_date": "31-03-2026", "work_order_value": 588000,
                     "status": "active"}})
        assert r.status_code == 200, r.text
        print("added row:", r.json()["row"]["status"], "| cleared:", r.json()["cleared"])
        rr = await rows_of(c, jid)
        ghost_child = next(x for x in rr if x["report_key"] == "jsdms_wo_job_role"
                           and WO_GHOST in x["ext_key"])
        print("ghost child now:", ghost_child["status"],
              [lk["label"] for lk in ghost_child.get("linked_in_import") or []])
        assert ghost_child["status"] in ("new", "update"), \
            "the row still does not see its new Work Order"

        r = await c.post(f"/api/portal-import/jobs/{jid}/approve", json={"all_valid": True})
        assert r.status_code == 200, r.text
        job = await poll(c, jid, ("committed", "partial", "failed"))
        print("final:", job["status"], {k: v for k, v in job["counters"].items() if v})
        for x in await rows_of(c, jid):
            print("  ", x["report_key"], x["row_no"], x["status"], x["decision"],
                  (x.get("commit") or {}).get("error", ""))
        assert job["status"] == "committed", "not everything committed"

    for wo in (WO_A, WO_B, WO_GHOST):
        assert await db.work_orders.find_one({"wo_number": wo}), f"{wo} missing"
    t = await db.batch_targets.find_one(tq, {"_id": 0})
    got = {str(x.get("job_role")): int(x.get("count") or 0)
           for x in (t or {}).get("job_role_targets") or []}
    print("targets:", got, "total", t.get("total_target"))
    assert got.get("Self Employed Tailor") == base.get("Self Employed Tailor", 0) + 290, got
    assert got.get("Domestic Data Entry Operator") == base.get("Domestic Data Entry Operator", 0) + 60
    async with httpx.AsyncClient(base_url=API, timeout=60) as c:
        await c.post("/api/auth/login", json={"email": "admin@finance.app",
                                              "password": "Admin@123"})
        c.headers["X-CSRF-Token"] = c.cookies.get("csrf_token") or ""
        await c.put("/api/portal-import/settings", json={
            "portal_priority": ["jsdms", "sidh", "sankalp"], "field_priority": {},
            "auto_approve_reports": [], "import_mode": "auto"})
    print("OK")


asyncio.run(main())
