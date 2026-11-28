"""ERP module workspaces: authorised modules, per-module dashboards and global record search.

Read-only. Every query is limited to the caller's mapped centers (strict scope)."""
import re
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query

MODULE_KEYS = ("center", "finance", "vendor", "hrms", "admin")
BATCH_ROLES = {"admin", "manager", "senior_manager", "hr", "accountant", "partner", "center_manager", "center_staff"}
PAYROLL_ROLES = {"admin", "hr", "accountant", "senior_manager", "manager", "center_manager", "center_staff"}
MILESTONE_ROLES = {"admin", "company_admin", "partner", "senior_manager", "hr", "accountant", "center_manager"}
IST = timezone(timedelta(hours=5, minutes=30))
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
PRESENT_WEIGHT = {"present": 1.0, "auto_closed": 1.0, "half": 0.5}


def _in(user: dict, roles) -> bool:
    role = user.get("role")
    return role in roles or (role == "super_admin" and "admin" in roles)


def _n(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _cq(ids, field: str = "center_id") -> dict:
    return {} if ids is None else {field: {"$in": sorted(ids)}}


def _kpi(key, label, value, fmt="number", sub=None, link=None) -> dict:
    return {"key": key, "label": label, "value": value, "format": fmt, "sub": sub, "link": link}


def _row(label, value, fmt="number", link=None) -> dict:
    return {"label": label, "value": value, "format": fmt, "link": link}


def _month_label(ym: str) -> str:
    return f"{MONTH_NAMES[int(ym[5:7]) - 1]} {ym[2:4]}"


def _next_month(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    return f"{y + 1}-01" if m == 12 else f"{y}-{m + 1:02d}"


def _months(fy: Optional[dict], n: int = 6) -> list:
    """The last `n` calendar months (YYYY-MM), kept inside the selected FY when one is chosen."""
    anchor = datetime.now(IST).strftime("%Y-%m")
    if fy:
        first, last = fy["start"][:7], f"{int(fy['end'][:4])}-03"
        if anchor > last or anchor < first:
            anchor = last
    out = [anchor]
    while len(out) < n:
        y, m = int(out[0][:4]), int(out[0][5:7])
        prev = f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
        if fy and prev < fy["start"][:7]:
            break
        out.insert(0, prev)
    return out


def build_router(d: dict) -> APIRouter:
    db = d["db"]
    get_current_user = d["get_current_user"]
    router = APIRouter(prefix="/api/erp")

    async def _perms(user: dict) -> dict:
        return await d["role_perm_map"](user.get("role") or "")

    def _view(pm: dict, menu_id: str) -> bool:
        return bool(pm.get(menu_id, {}).get("view"))

    async def _scope(user: dict):
        await d["enrich_user"](user)
        ids = d["scoped_center_ids"](user)
        return None if ids is None else set(ids)

    async def _centers_for(user, company_id, project_id, center_id):
        ids = await _scope(user)
        if center_id:
            if ids is not None and center_id not in ids:
                raise HTTPException(403, "Not authorized for this center")
            ids = {center_id}
        ands = []
        if company_id:
            ands.append({"$or": [{"company_id": company_id}, {"mappings.company_id": company_id}]})
        if project_id:
            ands.append({"$or": [{"project_id": project_id}, {"mappings.project_id": project_id}]})
        if ands:
            rows = await db.centers.find({"$and": ands}, {"_id": 0, "id": 1}).to_list(5000)
            mapped = {r["id"] for r in rows}
            ids = mapped if ids is None else ids & mapped
        return ids

    def _fy(fy: Optional[str]):
        if not fy or fy == "all":
            return None
        start, end = d["fy_bounds"](fy)
        return {"label": fy, "start": start, "end": end}

    async def _awaiting(user: dict) -> int:
        try:
            return len(await d["list_pending_approvals"](user=user))
        except Exception:  # noqa: BLE001
            return 0

    def _own_or_scope(c: dict) -> dict:
        """Requests at the caller's centers, plus the ones they raised themselves."""
        if c["ids"] is None:
            return {}
        if c["narrowed"]:
            return _cq(c["ids"])
        return {"$or": [_cq(c["ids"]), {"created_by": c["user"]["id"]}]}

    def _vendor_visible(user: dict, vendor: dict, ids) -> bool:
        if not d["vendor_scope_visible"](user, vendor):
            return False
        centers = set(vendor.get("center_ids") or [])
        return ids is None or not centers or bool(centers & ids)

    # ------------------------------------------------------------------ center
    async def _center(c: dict) -> dict:
        user, ids, pm, fy = c["user"], c["ids"], c["pm"], c["fy"]
        centers_q = _cq(ids, "id")
        total_centers = await db.centers.count_documents(centers_q)
        active_centers = await db.centers.count_documents({**centers_q, "center_status": {"$ne": "inactive"}})
        kpis = [_kpi("active_centers", "Active Centers", active_centers, sub=f"of {total_centers} in your scope", link="/centers")]
        charts, panels, acts = [], [], []
        if not (_in(user, BATCH_ROLES) and _view(pm, "batch")):
            return {"kpis": kpis, "charts": charts, "panels": panels, "activities": acts}

        bq = _cq(ids)
        if c["project_id"]:
            bq["project_id"] = c["project_id"]
        if c["work_order_id"]:
            bq["work_order_id"] = c["work_order_id"]
        if fy:
            bq["fy_year"] = fy["label"]
        fields = {"_id": 0, "id": 1, "name": 1, "closed": 1, "lifecycle_status": 1, "total_beneficiaries": 1,
                  "passed_candidates": 1, "placed_candidates": 1, "total_certified": 1, "pass_count": 1,
                  "fail_count": 1, "num_placement": 1, "updated_at": 1, "created_at": 1}
        batches = await db.batches.find(bq, fields).to_list(50000)
        bids = [b["id"] for b in batches]
        certified = sum(max(_n(b.get("passed_candidates")), _n(b.get("total_certified")), _n(b.get("pass_count"))) for b in batches)
        placed = sum(max(_n(b.get("placed_candidates")), _n(b.get("num_placement"))) for b in batches)
        assessed = max(sum(_n(b.get("pass_count")) + _n(b.get("fail_count")) for b in batches), certified)
        capacity = sum(_n(b.get("total_beneficiaries")) for b in batches)
        active_batches = sum(1 for b in batches if not b.get("closed"))
        kpis.append(_kpi("active_batches", "Active Batches", active_batches, sub=f"{len(batches)} total", link="/batch-management?tab=batches"))

        enrolled = None
        if _in(user, d["CANDIDATE_ROLES"]) and _view(pm, "candidates"):
            ands = [{"is_deleted": {"$ne": True}}]
            if ids is not None:
                ands.append({"$or": [_cq(ids), _cq(ids, "center_ref_id")]})
            if c["project_id"] or c["work_order_id"] or fy:
                linked = [{"batch_id": {"$in": bids}}, {"batch_ref_id": {"$in": bids}}]
                if fy and not (c["project_id"] or c["work_order_id"]):
                    linked.append({"fy": fy["label"]})
                ands.append({"$or": linked})
            enrolled = await db.candidates.count_documents({"$and": ands})
            kpis.append(_kpi("enrolled", "Enrolled Candidates", enrolled, link="/candidates"))
        kpis.append(_kpi("certified", "Certified", int(certified), link="/batch-management?tab=assessment"))
        kpis.append(_kpi("placed", "Placed", int(placed), sub=f"{round(placed / certified * 100, 1)}% of certified" if certified else None,
                         link="/batch-management?tab=placement"))

        target = 0.0
        if not c["work_order_id"]:
            tq = _cq(ids)
            if c["project_id"]:
                tq["project_id"] = c["project_id"]
            if fy:
                tq["$or"] = [{"fy": fy["label"]}, {"target_year": fy["label"]}]
            async for t in db.batch_targets.find(tq, {"_id": 0, "total_target": 1}):
                target += _n(t.get("total_target"))
        steps = [("Target" if target else "Batch Capacity", target or capacity)]
        if enrolled is not None:
            steps.append(("Enrolled", enrolled))
        steps += [("Assessed", assessed), ("Certified", certified), ("Placed", placed)]
        top = max(v for _, v in steps)
        charts.append({"key": "funnel", "title": "Training Funnel", "type": "funnel",
                       "data": [{"label": s, "value": int(v), "pct": round(v / top * 100, 1) if top else None} for s, v in steps]})

        status = {}
        for b in batches:
            name = "Closed" if b.get("closed") else (b.get("lifecycle_status") or "Draft")
            status[name] = status.get(name, 0) + 1
        charts.append({"key": "batch_status", "title": "Batch Status", "type": "donut", "center_label": "Batches",
                       "data": [{"name": k, "value": v} for k, v in sorted(status.items(), key=lambda x: -x[1])]})

        if _in(user, MILESTONE_ROLES):
            ms = {"1st": [0, 0], "2nd": [0, 0], "3rd": [0, 0]}
            if bids:
                pipe = [{"$match": {"batch_id": {"$in": bids}}},
                        {"$group": {"_id": {"m": "$milestone", "s": "$status"}, "n": {"$sum": 1}}}]
                async for r in db.batch_payments.aggregate(pipe):
                    m = r["_id"].get("m")
                    if m in ms:
                        ms[m][1 if r["_id"].get("s") == "received" else 0] += r["n"]
            panels.append({"key": "milestones", "title": "Milestone Billing Status", "type": "milestones", "link": "/programs",
                           "rows": [{"label": f"{m} Milestone", "pending": v[0], "received": v[1]} for m, v in ms.items()]})

        recent = sorted(batches, key=lambda b: b.get("updated_at") or b.get("created_at") or "", reverse=True)[:6]
        acts = [{"text": f"Batch {b.get('name') or '—'}", "sub": "Closed" if b.get("closed") else (b.get("lifecycle_status") or "Draft"),
                 "at": b.get("updated_at") or b.get("created_at"), "link": f"/batch-management?batch={b['id']}"} for b in recent]
        return {"kpis": kpis, "charts": charts, "panels": panels, "activities": acts}

    # ----------------------------------------------------------------- finance
    async def _finance(c: dict) -> dict:
        user, ids, pm, fy, me = c["user"], c["ids"], c["pm"], c["fy"], c["user"]["id"]
        kpis, charts, panels, acts = [], [], [], []
        awaiting = await _awaiting(user)
        scope_q = _own_or_scope(c)
        created = {"created_at": {"$gte": fy["start"], "$lt": fy["end"]}} if fy else {}
        fin = _in(user, d["FINANCE_VISIBLE_ROLES"]) and _view(pm, "finance")

        if fin:
            match = dict(d["txn_scope_for_user"](user))
            if c["center_id"]:
                match["center_id"] = c["center_id"]
            for k in ("company_id", "project_id", "work_order_id"):
                if c[k]:
                    match[k] = c[k]
            bucket = {"$cond": [{"$eq": ["$source", "tds_deduction"]}, "deduction", "$type"]}
            period = {"date": {"$gte": fy["start"], "$lt": fy["end"]}} if fy else {}
            totals = {"income": 0.0, "expense": 0.0, "deduction": 0.0, "investment": 0.0}
            async for r in db.transactions.aggregate([{"$match": {**match, "status": "approved", **period}},
                                                      {"$group": {"_id": bucket, "v": {"$sum": "$amount"}}}]):
                if r["_id"] in totals:
                    totals[r["_id"]] = round(r["v"] or 0, 2)
            profit = round(totals["income"] - totals["expense"] - totals["deduction"], 2)
            kpis = [
                _kpi("income", "Total Income", totals["income"], "inr", link="/transactions"),
                _kpi("expense", "Total Expense", totals["expense"], "inr",
                     sub=f"+ TDS deductions ₹{totals['deduction']:,.0f}" if totals["deduction"] else None, link="/transactions"),
                _kpi("profit", "Net Surplus", profit, "inr", sub=f"Investment ₹{totals['investment']:,.0f}" if totals["investment"] else None),
                _kpi("margin", "Margin", round(profit / totals["income"] * 100, 1) if totals["income"] else 0, "pct"),
            ]
            months = c["months"]
            by_month = {m: {"m": _month_label(m), "income": 0, "expense": 0} for m in months}
            rng = {"date": {"$gte": months[0] + "-01", "$lt": _next_month(months[-1]) + "-01"}}
            async for r in db.transactions.aggregate([
                {"$match": {**match, "status": "approved", **rng}},
                {"$group": {"_id": {"m": {"$substrCP": ["$date", 0, 7]}, "t": "$type"}, "v": {"$sum": "$amount"}}},
            ]):
                m, t = r["_id"].get("m"), r["_id"].get("t")
                if m in by_month and t in ("income", "expense"):
                    by_month[m][t] = round(r["v"] or 0, 2)
            charts.append({"key": "income_expense", "title": f"Income vs Expense (last {len(months)} months)", "type": "bars", "format": "inr",
                           "series": [{"key": "income", "label": "Income"}, {"key": "expense", "label": "Expense"}],
                           "data": list(by_month.values())})

            mq = {"status": "pending"}
            if ids is not None or c["project_id"] or c["work_order_id"]:
                bq = _cq(ids)
                if c["project_id"]:
                    bq["project_id"] = c["project_id"]
                if c["work_order_id"]:
                    bq["work_order_id"] = c["work_order_id"]
                mq["batch_id"] = {"$in": [b["id"] async for b in db.batches.find(bq, {"_id": 0, "id": 1})]}
            due = await db.batch_payments.aggregate([{"$match": mq}, {"$group": {"_id": None, "v": {"$sum": "$amount"}, "n": {"$sum": 1}}}]).to_list(1)
            panels.append({"key": "receivables", "title": "Milestone Receivables", "type": "rows", "link": "/programs", "rows": [
                _row("Milestones awaiting receipt", due[0]["n"] if due else 0, link="/programs"),
                _row("Amount receivable", round(due[0]["v"], 2) if due else 0, "inr", link="/programs"),
            ]})
            async for t in db.transactions.find({**match, **period}, {"_id": 0, "type": 1, "description": 1, "amount": 1, "date": 1, "status": 1, "created_at": 1}).sort("created_at", -1).limit(6):
                acts.append({"text": (t.get("description") or t.get("type") or "Transaction")[:70],
                             "sub": f"{(t.get('type') or '').title()} · {t.get('status') or ''}",
                             "amount": t.get("amount"), "at": t.get("created_at") or t.get("date"), "link": "/transactions"})
            pending_txn = await db.transactions.count_documents({**match, "status": "pending"})
        else:
            open_adv = {"created_by": me, "status": {"$nin": ["settled", "cancelled", "rejected"]}}
            kpis = [
                _kpi("awaiting", "Awaiting Your Approval", awaiting, link="/pending-approvals"),
                _kpi("my_requests", "My Payment Requests", await db.quotations.count_documents({"created_by": me, **created}), link="/quotations"),
                _kpi("my_advances", "My Open Advances", await db.advance_requests.count_documents(open_adv), link="/advances"),
            ]
            pending_txn = None

        rows = [_row("Awaiting your approval", awaiting, link="/pending-approvals")]
        in_approval = {"status": {"$nin": ["paid", "rejected", "cancelled"]}}
        rows.append(_row("Payment requests in progress", await db.quotations.count_documents({"$and": [scope_q, in_approval, created]}), link="/quotations"))
        rows.append(_row("Payments awaiting release", await db.payments.count_documents({"$and": [scope_q, {"status": "pending"}]}), link="/quotations"))
        if pending_txn is not None:
            rows.append(_row("Entries pending approval", pending_txn, link="/transactions"))
        rows.append(_row("Advances pending approval", await db.advance_requests.count_documents({"$and": [scope_q, {"status": "pending"}]}), link="/advances"))
        panels.insert(0, {"key": "pending", "title": "Pending Approvals", "type": "rows", "link": "/pending-approvals", "rows": rows})
        return {"kpis": kpis, "charts": charts, "panels": panels, "activities": acts}

    # ------------------------------------------------------------------ vendor
    async def _vendor(c: dict) -> dict:
        user, ids, fy = c["user"], c["ids"], c["fy"]
        scope_q = _own_or_scope(c)
        extra = {}
        if c["work_order_id"]:
            extra["work_order_id"] = c["work_order_id"]
        created = {"created_at": {"$gte": fy["start"], "$lt": fy["end"]}} if fy else {}
        qq = {"$and": [scope_q, extra, created]}

        vendors = [v for v in await db.vendors.find({}, {"_id": 0, "id": 1, "active": 1, "center_ids": 1}).to_list(5000)
                   if _vendor_visible(user, v, ids)]
        active_vendors = sum(1 for v in vendors if v.get("active") is not False)
        req = await db.quotations.aggregate([{"$match": qq}, {"$group": {"_id": "$status", "n": {"$sum": 1}, "v": {"$sum": "$estimated_amount"}}}]).to_list(50)
        req_n, req_v = sum(r["n"] for r in req), sum(_n(r["v"]) for r in req)
        paid_q = {"$and": [scope_q, extra, {"status": "paid"}, {"paid_at": {"$gte": fy["start"], "$lt": fy["end"]}} if fy else {}]}
        paid = await db.payments.aggregate([{"$match": paid_q}, {"$group": {"_id": None, "n": {"$sum": 1}, "v": {"$sum": "$actual_amount"}}}]).to_list(1)
        assets = await db.assets.aggregate([{"$match": _cq(ids)}, {"$group": {"_id": None, "n": {"$sum": 1}, "v": {"$sum": "$purchase_amount"}}}]).to_list(1)
        kpis = [
            _kpi("vendors", "Active Vendors", active_vendors, sub=f"{len(vendors)} registered", link="/vendors"),
            _kpi("requests", "Payment Requests", req_n, link="/quotations"),
            _kpi("requested", "Requested Value", round(req_v, 2), "inr", link="/quotations"),
            _kpi("paid", "Paid to Vendors", round(_n(paid[0]["v"]), 2) if paid else 0, "inr", sub=f"{paid[0]['n']} payments" if paid else None),
            _kpi("assets", "Assets Registered", assets[0]["n"] if assets else 0,
                 sub=f"worth ₹{_n(assets[0]['v']):,.0f}" if assets else None, link="/assets?tab=assets"),
        ]

        months = c["months"]
        by_month = {m: {"m": _month_label(m), "requested": 0, "paid": 0} for m in months}
        lo, hi = months[0] + "-01", _next_month(months[-1]) + "-01"
        async for r in db.quotations.aggregate([
            {"$match": {"$and": [scope_q, extra, {"created_at": {"$gte": lo, "$lt": hi}}]}},
            {"$group": {"_id": {"$substrCP": ["$created_at", 0, 7]}, "v": {"$sum": "$estimated_amount"}}},
        ]):
            if r["_id"] in by_month:
                by_month[r["_id"]]["requested"] = round(_n(r["v"]), 2)
        async for r in db.payments.aggregate([
            {"$match": {"$and": [scope_q, extra, {"status": "paid", "paid_at": {"$gte": lo, "$lt": hi}}]}},
            {"$group": {"_id": {"$substrCP": ["$paid_at", 0, 7]}, "v": {"$sum": "$actual_amount"}}},
        ]):
            if r["_id"] in by_month:
                by_month[r["_id"]]["paid"] = round(_n(r["v"]), 2)
        charts = [
            {"key": "requested_paid", "title": f"Requested vs Paid (last {len(months)} months)", "type": "bars", "format": "inr",
             "series": [{"key": "requested", "label": "Requested"}, {"key": "paid", "label": "Paid"}], "data": list(by_month.values())},
            {"key": "request_status", "title": "Payment Request Status", "type": "donut", "center_label": "Requests",
             "data": [{"name": (r["_id"] or "unknown").replace("_", " ").title(), "value": r["n"]} for r in sorted(req, key=lambda x: -x["n"])]},
        ]

        top = await db.payments.aggregate([{"$match": paid_q}, {"$group": {"_id": "$vendor_name", "v": {"$sum": "$actual_amount"}}},
                                           {"$sort": {"v": -1}}, {"$limit": 5}]).to_list(5)
        panels = [{"key": "top_vendors", "title": "Top Vendors by Paid Value", "type": "rows", "link": "/vendors",
                   "rows": [_row(r["_id"] or "Unnamed vendor", round(_n(r["v"]), 2), "inr") for r in top]}]
        apr = await db.asset_purchase_requests.aggregate([{"$match": _own_or_scope(c)}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}]).to_list(20)
        panels.append({"key": "requisitions", "title": "Purchase Requisitions (Assets)", "type": "rows", "link": "/assets?tab=requests",
                       "rows": [_row((r["_id"] or "unknown").replace("_", " ").title(), r["n"], link="/assets?tab=requests") for r in apr]})
        acts = []
        async for q in db.quotations.find(qq, {"_id": 0, "qrn": 1, "vendor_name": 1, "description": 1, "estimated_amount": 1, "status": 1, "created_at": 1}).sort("created_at", -1).limit(6):
            acts.append({"text": f"{q.get('qrn') or 'Request'} · {q.get('vendor_name') or (q.get('description') or '')[:40]}",
                         "sub": (q.get("status") or "").replace("_", " ").title(), "amount": q.get("estimated_amount"),
                         "at": q.get("created_at"), "link": f"/quotations?q={quote(q.get('qrn') or '')}"})
        return {"kpis": kpis, "charts": charts, "panels": panels, "activities": acts}

    # -------------------------------------------------------------------- hrms
    async def _hrms(c: dict) -> dict:
        user, ids, pm = c["user"], c["ids"], c["pm"]
        today = datetime.now(IST).strftime("%Y-%m-%d")
        staff = await db.staff.find(_cq(ids), {"_id": 0, "id": 1, "active": 1, "exit_date": 1}).to_list(50000)
        active_ids = [s["id"] for s in staff if s.get("active") is not False and not (s.get("exit_date") and s["exit_date"] <= today)]
        staff_q = {"staff_id": {"$exists": True}} if ids is None else {"staff_id": {"$in": [s["id"] for s in staff]}}

        present = 0.0
        on_leave = set()
        async for a in db.attendance.find({**staff_q, "date": today}, {"_id": 0, "staff_id": 1, "status": 1}):
            present += PRESENT_WEIGHT.get(a.get("status"), 0)
            if a.get("status") == "leave":
                on_leave.add(a["staff_id"])
        async for lv in db.leaves.find({**staff_q, "status": "approved", "start_date": {"$lte": today}, "end_date": {"$gte": today}}, {"_id": 0, "staff_id": 1}):
            on_leave.add(lv["staff_id"])
        kpis = [
            _kpi("employees", "Total Employees", len(staff), link="/hrms?tab=staff"),
            _kpi("active", "Active", len(active_ids), link="/hrms?tab=staff"),
            _kpi("on_leave", "On Leave Today", len(on_leave), link="/hrms?tab=leaves"),
            _kpi("attendance", "Attendance Today", round(present / len(active_ids) * 100, 1) if active_ids else 0, "pct",
                 sub=f"{present:g} present of {len(active_ids)}", link="/hrms?tab=attendance"),
        ]

        months = c["months"]
        tally = {m: [0.0, 0] for m in months}
        async for r in db.attendance.aggregate([
            {"$match": {**staff_q, "date": {"$gte": months[0] + "-01", "$lt": _next_month(months[-1]) + "-01"}}},
            {"$group": {"_id": {"m": {"$substrCP": ["$date", 0, 7]}, "s": "$status"}, "n": {"$sum": 1}}},
        ]):
            m = r["_id"].get("m")
            if m in tally:
                tally[m][0] += PRESENT_WEIGHT.get(r["_id"].get("s"), 0) * r["n"]
                tally[m][1] += r["n"]
        charts = [{"key": "attendance_trend", "title": f"Attendance Trend (last {len(months)} months)", "type": "line", "format": "pct",
                   "series": [{"key": "pct", "label": "Present %"}],
                   "data": [{"m": _month_label(m), "pct": round(v[0] / v[1] * 100, 1) if v[1] else 0} for m, v in tally.items()]}]

        panels = []
        if _in(user, PAYROLL_ROLES) and _view(pm, "hr.payroll"):
            grouped = await db.payroll_batches.aggregate([
                {"$match": _cq(ids)},
                {"$group": {"_id": {"y": "$year", "m": "$month", "s": "$status"}, "n": {"$sum": 1},
                            "staff": {"$sum": "$staff_count"}, "net": {"$sum": "$net_payable"}}},
            ]).to_list(5000)
            now = datetime.now(IST)
            periods = sorted({r["_id"]["y"] * 100 + r["_id"]["m"] for r in grouped if r["_id"].get("y") and r["_id"].get("m")})
            past = [p for p in periods if p <= now.year * 100 + now.month]
            pick = past[-1] if past else (periods[0] if periods else None)
            rows = []
            if pick:
                cur = [r for r in grouped if r["_id"].get("y") and r["_id"]["y"] * 100 + r["_id"]["m"] == pick]
                rows.append(_row("Period", f"{MONTH_NAMES[pick % 100 - 1]} {pick // 100}", "text"))
                rows.append(_row("Employees in payroll", int(sum(_n(r["staff"]) for r in cur))))
                if _in(user, d["SALARY_VISIBLE_ROLES"]):
                    rows.append(_row("Net payable", round(sum(_n(r["net"]) for r in cur), 2), "inr"))
                rows += [_row((r["_id"].get("s") or "unknown").replace("_", " ").title() + " batches", r["n"]) for r in cur]
            panels.append({"key": "payroll", "title": "Payroll Status", "type": "rows", "link": "/hrms?tab=payroll", "rows": rows})

        panels.append({"key": "hr_pending", "title": "Pending HR Requests", "type": "rows", "link": "/pending-approvals", "rows": [
            _row("Leave requests", await db.leaves.count_documents({**staff_q, "status": "pending"}), link="/hrms?tab=leaves"),
            _row("Attendance regularisations", await db.regularisations.count_documents({**staff_q, "status": "pending"}), link="/hrms?tab=attendance"),
            _row("Reimbursement claims", await db.reimbursements.count_documents({**staff_q, "status": {"$in": ["submitted", "l1_approved"]}}), link="/hrms?tab=reimb"),
        ]})
        acts = []
        async for lv in db.leaves.find(staff_q, {"_id": 0, "staff_name": 1, "start_date": 1, "end_date": 1, "status": 1, "created_at": 1}).sort("created_at", -1).limit(6):
            acts.append({"text": f"{lv.get('staff_name') or 'Employee'} · leave {lv.get('start_date')} → {lv.get('end_date')}",
                         "sub": (lv.get("status") or "").title(), "at": lv.get("created_at"), "link": "/hrms?tab=leaves"})
        return {"kpis": kpis, "charts": charts, "panels": panels, "activities": acts}

    # ------------------------------------------------------------------- admin
    async def _admin(c: dict) -> dict:
        user = c["user"]
        kpis = []
        for etype, label, link in (("company", "Companies", "/companies"), ("partner", "Partners", "/partners"),
                                   ("center", "Centers", "/centers"), ("project", "Projects", "/projects")):
            visible = await d["visible_entity_ids"](user, etype)
            count = await db[d["ENTITY_COLLECTION"][etype]].count_documents({}) if visible is None else len(visible)
            kpis.append(_kpi(etype, label, count, link=link))
        panels, acts = [], []
        if _in(user, {"admin"}):
            kpis.append(_kpi("users", "Users", await db.users.count_documents({}), link="/users"))
            panels.append({"key": "access", "title": "Access Control", "type": "rows", "link": "/menu-access-control", "rows": [
                _row("Custom roles", await db.roles.count_documents({"is_system": {"$ne": True}}), link="/menu-access-control"),
                _row("Role restrictions saved", await db.role_menu_permissions.count_documents({}), link="/menu-access-control"),
                _row("Approval workflows", await db.approval_chains.count_documents({}), link="/approval-workflows"),
            ]})
            logins = [_row(lg.get("email") or "—", "Success" if lg.get("success") else "Failed", "text", link="/login-history")
                      async for lg in db.login_logs.find({}, {"_id": 0, "email": 1, "success": 1}).sort("at", -1).limit(6)]
            panels.append({"key": "logins", "title": "Recent Sign-ins", "type": "rows", "link": "/login-history", "rows": logins})
            async for a in db.entity_mapping_audit.find({}, {"_id": 0, "actor_name": 1, "action": 1, "at": 1}).sort("at", -1).limit(6):
                acts.append({"text": f"{a.get('actor_name') or 'User'} · center mapping {a.get('action') or 'changed'}",
                             "sub": "Entity mapping", "at": a.get("at"), "link": "/entity-mappings"})
        elif user.get("role") == "company_admin" and user.get("company_id"):
            kpis.append(_kpi("users", "Users", await db.users.count_documents({"company_id": user["company_id"]}), link="/users"))
        return {"kpis": kpis, "charts": [], "panels": panels, "activities": acts}

    builders = {"center": _center, "finance": _finance, "vendor": _vendor, "hrms": _hrms, "admin": _admin}

    # --------------------------------------------------------------- endpoints
    @router.get("/modules")
    async def modules(user: dict = Depends(get_current_user)):
        """Which module workspaces the caller may open, with one headline number each."""
        pm = await _perms(user)
        ids = await _scope(user)
        out = {k: {"allowed": _view(pm, f"erp.{k}")} for k in MODULE_KEYS}
        me = {"ids": ids, "narrowed": False, "user": user}
        if out["center"]["allowed"] and _in(user, BATCH_ROLES) and _view(pm, "batch"):
            out["center"]["stat"] = {"label": "Active batches", "value": await db.batches.count_documents({**_cq(ids), "closed": {"$ne": True}})}
        if out["finance"]["allowed"]:
            out["finance"]["stat"] = {"label": "Awaiting your approval", "value": await _awaiting(user)}
        if out["vendor"]["allowed"]:
            open_q = {"$and": [_own_or_scope(me), {"status": {"$nin": ["paid", "rejected", "cancelled"]}}]}
            out["vendor"]["stat"] = {"label": "Open payment requests", "value": await db.quotations.count_documents(open_q)}
        if out["hrms"]["allowed"]:
            out["hrms"]["stat"] = {"label": "Employees", "value": await db.staff.count_documents(_cq(ids))}
        if out["admin"]["allowed"]:
            out["admin"]["stat"] = {"label": "Centers in your scope", "value": await db.centers.count_documents(_cq(ids, "id"))}
        return {"modules": out, "org_wide": ids is None}

    @router.get("/dashboard/{module}")
    async def dashboard(module: str, fy: Optional[str] = None, company_id: Optional[str] = None,
                        project_id: Optional[str] = None, center_id: Optional[str] = None,
                        work_order_id: Optional[str] = None, user: dict = Depends(get_current_user)):
        if module not in builders:
            raise HTTPException(404, "Unknown module")
        pm = await _perms(user)
        if not _view(pm, f"erp.{module}"):
            raise HTTPException(403, "You do not have access to this module")
        ids = await _centers_for(user, company_id, project_id, center_id)
        period = _fy(fy)
        ctx = {"user": user, "pm": pm, "ids": ids, "fy": period, "months": _months(period),
               "company_id": company_id, "project_id": project_id, "center_id": center_id,
               "work_order_id": work_order_id, "narrowed": bool(company_id or project_id or center_id)}
        body = await builders[module](ctx)
        return {"module": module, "generated_at": datetime.now(timezone.utc).isoformat(),
                "scope": {"org_wide": ids is None, "centers": None if ids is None else len(ids)}, **body}

    @router.get("/search")
    async def search(q: str = Query("", max_length=80), limit: int = Query(5, ge=1, le=10),
                     user: dict = Depends(get_current_user)):
        """Global record search — only records at the caller's mapped centers."""
        needle = q.strip()
        if len(needle) < 2:
            return {"q": needle, "groups": []}
        rx = {"$regex": re.escape(needle), "$options": "i"}
        pm = await _perms(user)
        ids = await _scope(user)
        groups = []

        def add(kind, label, items):
            if items:
                groups.append({"type": kind, "label": label, "items": items})

        if _view(pm, "erp.center") and _in(user, d["CANDIDATE_ROLES"]) and _view(pm, "candidates"):
            base = await d["candidate_scope_filter"](user)
            if not base.get("_never_"):
                ands = [base, {"is_deleted": {"$ne": True}},
                        {"$or": [{"name": rx}, {"candidate_id": rx}, {"mobile": rx}, {"batch": rx}]}]
                if ids is not None:
                    ands.append({"$or": [_cq(ids), _cq(ids, "center_ref_id")]})
                rows = await db.candidates.find({"$and": ands}, {"_id": 0, "id": 1, "name": 1, "candidate_id": 1, "batch": 1, "job_role": 1}).limit(limit).to_list(limit)
                add("candidate", "Candidates", [{
                    "id": r.get("id"), "title": r.get("name") or "—",
                    "sub": " · ".join(x for x in (r.get("candidate_id"), r.get("job_role"), r.get("batch")) if x),
                    "link": f"/candidates?q={quote(r.get('name') or '')}"} for r in rows])

        if _view(pm, "erp.center") and _in(user, BATCH_ROLES) and _view(pm, "batch"):
            rows = await db.batches.find({**_cq(ids), "$or": [{"name": rx}, {"sdms_batch_id": rx}]},
                                         {"_id": 0, "id": 1, "name": 1, "sdms_batch_id": 1, "fy_year": 1, "closed": 1, "lifecycle_status": 1}).limit(limit).to_list(limit)
            add("batch", "Batches", [{
                "id": r["id"], "title": r.get("name") or "—",
                "sub": " · ".join(x for x in (r.get("sdms_batch_id"), r.get("fy_year"), "Closed" if r.get("closed") else r.get("lifecycle_status")) if x),
                "link": f"/batch-management?batch={r['id']}"} for r in rows])

        if _view(pm, "erp.hrms") and _view(pm, "hr.employees"):
            rows = await db.staff.find({**_cq(ids), "$or": [{"name": rx}, {"employee_code": rx}, {"designation": rx}]},
                                       {"_id": 0, "id": 1, "name": 1, "employee_code": 1, "designation": 1}).limit(limit).to_list(limit)
            add("staff", "Staff", [{
                "id": r["id"], "title": r.get("name") or "—",
                "sub": " · ".join(x for x in (r.get("employee_code"), r.get("designation")) if x),
                "link": f"/hrms/staff/{r['id']}/profile"} for r in rows])

        if _view(pm, "erp.vendor") and _view(pm, "procurement.vendors"):
            found = await db.vendors.find({"$or": [{"name": rx}, {"gst_number": rx}, {"contact_person": rx}]},
                                          {"_id": 0, "id": 1, "name": 1, "gst_number": 1, "center_ids": 1}).to_list(200)
            rows = [v for v in found if _vendor_visible(user, v, ids)][:limit]
            add("vendor", "Vendors", [{
                "id": r["id"], "title": r.get("name") or "—", "sub": r.get("gst_number") or "",
                "link": f"/vendors?q={quote(r.get('name') or '')}"} for r in rows])

        if _view(pm, "erp.finance") or _view(pm, "erp.vendor"):
            scope_q = _own_or_scope({"ids": ids, "narrowed": False, "user": user})
            rows = await db.quotations.find({"$and": [scope_q, {"$or": [{"qrn": rx}, {"vendor_name": rx}, {"description": rx}]}]},
                                            {"_id": 0, "id": 1, "qrn": 1, "vendor_name": 1, "description": 1, "estimated_amount": 1, "status": 1}).sort("created_at", -1).limit(limit).to_list(limit)
            add("payment", "Payment Requests", [{
                "id": r["id"], "title": r.get("qrn") or (r.get("description") or "Payment request")[:50],
                "sub": " · ".join(x for x in (r.get("vendor_name"), f"₹{_n(r.get('estimated_amount')):,.0f}", (r.get("status") or "").replace("_", " ")) if x),
                "link": f"/quotations?q={quote(r.get('qrn') or r.get('vendor_name') or '')}"} for r in rows])

        return {"q": needle, "groups": groups}

    return router
