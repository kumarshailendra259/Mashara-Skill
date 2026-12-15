"""HTTP surface for the HRMS workspace."""
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter

from . import appraisal, exits, letters, org, reporting, settings, settlement
from .core import D, ensure_indexes, today_str


def build(deps: dict):
    d = D(deps)
    router = APIRouter(prefix="/api/hrms", tags=["hrms"])
    org.mount(router, d)
    reporting.mount(router, d)
    settings.mount(router, d)
    letters.mount(router, d)
    appraisal.mount(router, d)
    exits.mount(router, d)
    settlement.mount(router, d)

    async def startup():
        await ensure_indexes(d)

    async def daily(run_id: Optional[str] = None) -> dict:
        """Work the platform cron triggers once a day: apply the salary revisions
        that have come due and nudge HR about notice periods and appraisals."""
        system = {"id": "system", "name": "Scheduled task", "role": "admin"}
        applied = 0
        due = await d.db.salary_revisions.find(
            {"status": "pending", "effective_from": {"$lte": today_str()}}, {"_id": 0, "id": 1}).to_list(1000)
        for r in due:
            if d.apply_revision and await d.apply_revision(r["id"], system):
                applied += 1

        async def _hr_users(company_id):
            q = {"role": {"$in": ["hr", "admin", "company_admin"]}}
            if company_id:
                q["$or"] = [{"company_id": company_id}, {"company_id": {"$exists": False}}]
            return [u["id"] for u in await d.db.users.find(q, {"_id": 0, "id": 1}).to_list(100)]

        reminded = 0
        soon = (date.today() + timedelta(days=3)).isoformat()
        async for res in d.db.resignations.find(
                {"status": {"$in": ["notice_period", "handover", "clearance"]},
                 "approved_lwd": {"$lte": soon}}, {"_id": 0, "id": 1, "code": 1, "staff_name": 1,
                                                   "approved_lwd": 1, "company_id": 1, "status": 1}):
            users = await _hr_users(res.get("company_id"))
            if users:
                await d.notify(users, f"{res.get('staff_name')} — last working day {res.get('approved_lwd')}"
                                      f" ({res.get('code')}): clearance and settlement pending",
                               "warning", res["id"], "/hrms/exit")
                reminded += 1

        appraisals_due = 0
        async for cyc in d.db.appraisal_cycles.find(
                {"status": "active", "self_appraisal_due": today_str()},
                {"_id": 0, "id": 1, "name": 1, "company_id": 1}):
            pending = await d.db.appraisals.find({"cycle_id": cyc["id"], "status": "self_appraisal"},
                                                 {"_id": 0, "staff_id": 1}).to_list(2000)
            staff_ids = [p["staff_id"] for p in pending]
            if staff_ids:
                rows = await d.db.staff.find({"id": {"$in": staff_ids}, "user_id": {"$ne": None}},
                                             {"_id": 0, "user_id": 1}).to_list(2000)
                uids = [r["user_id"] for r in rows if r.get("user_id")]
                if uids:
                    await d.notify(uids, f"Self-appraisal for {cyc.get('name')} is due today",
                                   "warning", cyc["id"], "/hrms/appraisal")
                    appraisals_due += len(uids)
        return {"revisions_applied": applied, "exit_reminders": reminded,
                "appraisal_reminders": appraisals_due, "run_id": run_id}

    return router, startup, daily
