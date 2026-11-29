"""Center Management pages against records shaped like the production database: batch dates saved as
DD-MM-YYYY, empty or missing optional fields, stage history without timestamps.
Uses in-memory stand-ins for the collections, so no database is read or written."""
import asyncio
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import center_ops  # noqa: E402

TODAY = date.fromisoformat(center_ops.today_ist())
STAMP = "2026-05-04T09:10:11.123456+00:00"


def dmy(d: date, sep: str = "-") -> str:
    return d.strftime(f"%d{sep}%m{sep}%Y")


def batch(name, start, end, **extra) -> dict:
    return {"id": f"b-{name}", "name": name, "project_id": "p1", "center_id": "c1", "start_date": start, "end_date": end,
            "total_beneficiaries": 30, "closed": False, "lifecycle_status": "Draft", "fy_year": "", "assessment_date": "",
            "lifecycle_history": [], "created_at": STAMP, **extra}


BATCHES = [
    batch("dmy-ended", "02-01-2026", "28-03-2026", lifecycle_history=[{"from": None, "to": "Draft", "by_user_id": "u1"}]),
    batch("slash-running", dmy(TODAY - timedelta(days=10), "/"), dmy(TODAY + timedelta(days=20), "/")),
    batch("iso-closed", "2025-06-01", "2025-08-31", closed=True, lifecycle_status="Closed", auto_closed_at=STAMP,
          lifecycle_history=[{"from": "Active", "to": "Closed", "by_user_id": "system"}], job_role_hours=200, work_order_value=1500.5),
    batch("no-dates", None, None, lifecycle_status=None, assessment_date=None),
    batch("unreadable", "March 2026", "31-02-2026"),
    batch("dmy-assessed", "01-09-2026", "30-09-2026", assessment_date=dmy(TODAY + timedelta(days=3))),
]
# What the candidates aggregation returns for a batch whose candidates carry none of the optional fields.
CAND_GROUPS = [{"_id": "b-dmy-ended", **center_ops.CAND_ZERO, "enrolled": 3, "male": 1, "female": 1, "passed": 1, "failed": 1,
                "unmarked": 1, "certified": 1, "cert_eligible": 1, "last_enrolled": STAMP},
               {"_id": "b-dmy-assessed", **center_ops.CAND_ZERO, "enrolled": 2, "unmarked": 2, "last_enrolled": STAMP}]
WORK_ORDERS = [
    {"id": "w1", "wo_number": "WO-1", "project_id": "p1", "center_id": "c1", "fy": "2025-26", "issue_date": "2025-04-01",
     "expiry_date": "2027-03-31", "status": "active", "total_beneficiaries": 60, "work_order_value": 1000, "pbg_amount": 10, "created_at": STAMP},
    {"id": "w2", "wo_number": "WO-2", "project_id": "p1", "center_id": "c1", "fy": "2025-26", "issue_date": None,
     "expiry_date": "", "status": "active", "total_beneficiaries": 30, "work_order_value": 500, "pbg_amount": 0, "created_at": STAMP},
    {"id": "w3", "wo_number": "WO-3", "project_id": "p1", "center_id": "c1", "fy": "2025-26", "issue_date": "01-04-2025",
     "expiry_date": "31-12-2099", "status": "active", "total_beneficiaries": 30, "work_order_value": 500, "pbg_amount": 0, "created_at": STAMP},
]
TARGETS = [{"id": "t1", "project_id": "p1", "center_id": "c1", "fy": "2025-26", "target_year": "2025-26", "total_target": 120,
            "job_role_targets": [{"job_role": "Tailor", "count": 120}], "created_at": STAMP}]


class Rows:
    """Stand-in for a Motor cursor over fixed documents (the query itself is not evaluated)."""

    def __init__(self, docs):
        self.docs = [dict(d) for d in docs]

    def sort(self, *_):
        return self

    async def to_list(self, _=None):
        return self.docs

    async def __aiter__(self):
        for d in self.docs:
            yield d


class Coll:
    def __init__(self, docs=(), groups=()):
        self.docs, self.groups = docs, groups

    def find(self, *_):
        return Rows(self.docs)

    def aggregate(self, _):
        return Rows(self.groups)

    async def count_documents(self, _):
        return 0


class Db:
    def __init__(self, **colls):
        self.colls = colls

    def __getitem__(self, name):
        return self.colls.get(name) or Coll()

    __getattr__ = __getitem__


async def _alloc(targets):
    return {t["id"]: 0 for t in targets}


DB = Db(batches=Coll(BATCHES), candidates=Coll(groups=CAND_GROUPS), work_orders=Coll(WORK_ORDERS), batch_targets=Coll(TARGETS),
        projects=Coll([{"id": "p1", "name": "Project One"}]), centers=Coll([{"id": "c1", "name": "Center One"}]))
_, CORE, OVERVIEW, _ = center_ops.build({"db": DB, "get_current_user": lambda: None, "target_alloc_map": _alloc,
                                         "wo_effective_status": lambda w: (w.get("status") or "active").lower()})


def ctx(fy=None) -> dict:
    today = TODAY.isoformat()
    period = {"label": fy, "start": f"{int(fy[:4])}-04-01", "end": f"{int(fy[:4]) + 1}-04-01"} if fy else None
    return {"user": {"id": "u1", "role": "admin"}, "page": "batches", "ids": None, "org_wide": True, "fy": period,
            "project_id": None, "center_id": None, "work_order_id": None, "today": today, "day": today,
            "pages": list(center_ops.PAGES), "pm": {"batch": {"view": True}},
            "can": {"write": True, "export": True, "approve": True, "admin": True}}


@pytest.mark.parametrize("raw,expected", [
    ("28-03-2026", "2026-03-28"), ("28/03/2026", "2026-03-28"), ("2026-03-28", "2026-03-28"), ("1-3-2026", "2026-03-01"),
    ("2026-03-28T10:00:00+00:00", "2026-03-28"), (" 28-03-2026 ", "2026-03-28"), ("", ""), (None, ""),
    ("31-02-2026", None), ("March 2026", None),
])
def test_iso_date_reads_both_stored_formats(raw, expected):
    assert center_ops.iso_date(raw) == expected


@pytest.mark.parametrize("page", list(center_ops.BUILDERS))
def test_every_page_builds_on_production_shaped_records(page):
    body = asyncio.run(center_ops.BUILDERS[page](CORE, ctx()))
    json.dumps(body)
    assert body["kpis"] and "rows" in body


def test_module_dashboard_overview_builds():
    body = asyncio.run(OVERVIEW(ctx()))
    json.dumps(body)
    assert len(body["batch_ids"]) == len(BATCHES)


def test_batch_dates_are_returned_as_iso_and_drive_the_status():
    rows = {r["name"]: r for r in asyncio.run(CORE.collect(ctx(), att=True))}
    ended, running = rows["dmy-ended"], rows["slash-running"]
    assert (ended["start_date"], ended["end_date"], ended["duration_days"]) == ("2026-01-02", "2026-03-28", 86)
    assert ended["status"] == "Completed" and ended["fy"] == "2025-26" and ended["closure_state"] == "pending"
    assert (ended["enrolled"], ended["passed"], ended["unmarked"], ended["last_enrolled"]) == (3, 1, 1, "2026-05-04")
    assert ended["att_pct"] is None and ended["days_marked"] == 0 and ended["days_planned"] > 0
    assert running["start_date"] == (TODAY - timedelta(days=10)).isoformat() and running["status"] == "Active"
    assert rows["iso-closed"]["status"] == "Closed" and rows["iso-closed"]["closed_how"] == "Closed before checklist"
    assert rows["no-dates"]["status"] == "Draft" and rows["no-dates"]["duration_days"] is None
    assert (rows["unreadable"]["start_date"], rows["unreadable"]["end_date"], rows["unreadable"]["status"]) == ("", "", "Draft")
    assert rows["dmy-assessed"]["assessment_date"] == (TODAY + timedelta(days=3)).isoformat()


def test_assessment_stage_uses_the_real_assessment_day():
    body = asyncio.run(center_ops.BUILDERS["assessment"](CORE, ctx()))
    row = next(r for r in body["rows"] if r["name"] == "dmy-assessed")
    assert row["stage"] == "Scheduled" and "week" in row["_tags"]


def _fy_condition(fy: str) -> dict:
    """The start-date part of the financial-year filter (batches with no year recorded)."""
    q = CORE.batch_query(ctx(fy))
    return next(x for x in q["$and"][0]["$or"] if "$or" in x)


def _fy_matches(fy: str, start: str) -> bool:
    for alt in _fy_condition(fy)["$or"]:
        cond = alt["start_date"]
        if "$regex" in cond:
            if re.search(cond["$regex"], start):
                return True
        elif cond["$gte"] <= start < cond["$lt"]:
            return True
    return False


@pytest.mark.parametrize("start,inside", [
    ("2025-04-01", True), ("2026-03-31", True), ("2025-03-31", False), ("2026-04-01", False),
    ("01-04-2025", True), ("31-03-2026", True), ("28/03/2026", True), ("15-12-2025", True), ("1-4-2025", True),
    ("31-03-2025", False), ("01-04-2026", False), ("15-04-2026", False), ("20-03-2025", False), ("28-03-2027", False),
])
def test_financial_year_filter_reads_both_stored_formats(start, inside):
    assert _fy_matches("2025-26", start) is inside


def test_work_order_validity_reads_both_formats():
    wos = {w["wo_number"]: w for w in asyncio.run(CORE.wo_bundle(ctx()))["wos"]}
    assert wos["WO-1"]["days_left"] == (date(2027, 3, 31) - TODAY).days
    assert wos["WO-2"]["days_left"] is None and wos["WO-2"]["validity"] == "No expiry date"
    assert wos["WO-3"]["expiry_date"] == "2099-12-31" and wos["WO-3"]["issue_date"] == "2025-04-01" and wos["WO-3"]["days_left"] > 0
