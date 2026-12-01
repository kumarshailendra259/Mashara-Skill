"""Income dashboard, Work Order profitability, outstanding/aging and reports."""
from typing import List, Optional

from fastapi import HTTPException

from .core import D, money, today_ist
from .receipts import aging_of, due_date_for, invoice_outstanding

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _mlabel(ym: str) -> str:
    try:
        return f"{MONTHS[int(ym[5:7]) - 1]} {ym[2:4]}"
    except Exception:  # noqa: BLE001
        return ym


REPORTS = [
    {"key": "company_income", "label": "Company-wise Income Report", "group": "Income"},
    {"key": "fy_income", "label": "Financial Year-wise Income Report", "group": "Income"},
    {"key": "project_income", "label": "Project-wise Income Report", "group": "Income"},
    {"key": "wo_income", "label": "Work Order-wise Income Report", "group": "Income"},
    {"key": "center_income", "label": "Center-wise Income Report", "group": "Income"},
    {"key": "batch_income", "label": "Batch-wise Income Report", "group": "Income"},
    {"key": "candidate_ledger", "label": "Candidate-wise Billing Ledger", "group": "Billing"},
    {"key": "milestone_billing", "label": "Milestone-wise Billing Report", "group": "Billing"},
    {"key": "uniform_billing", "label": "Uniform Billing Report", "group": "Billing"},
    {"key": "assessment_billing", "label": "Assessment Billing Report", "group": "Billing"},
    {"key": "recovery", "label": "Failed Candidate Recovery Report", "group": "Billing"},
    {"key": "unbilled", "label": "Billing Eligibility & Unbilled Income Report", "group": "Billing"},
    {"key": "daily_mandays", "label": "Daily Mandays Report", "group": "Fooding"},
    {"key": "monthly_fooding", "label": "Monthly Fooding Billing Report", "group": "Fooding"},
    {"key": "invoice_register", "label": "Invoice Register", "group": "Receivables"},
    {"key": "payments_received", "label": "Payment Received Register", "group": "Receivables"},
    {"key": "outstanding", "label": "Outstanding Receivables Report", "group": "Receivables"},
    {"key": "aging", "label": "Outstanding Aging Report", "group": "Receivables"},
    {"key": "tds_receivable", "label": "TDS Receivable Report", "group": "Tax"},
    {"key": "gst_tds", "label": "GST-TDS Register", "group": "Tax"},
    {"key": "credit_notes", "label": "Credit Note & Debit Note Register", "group": "Receivables"},
    {"key": "income_vs_expense", "label": "Income vs Expense Report", "group": "Profitability"},
    {"key": "wo_profitability", "label": "Work Order Profitability Report", "group": "Profitability"},
    {"key": "batch_profitability", "label": "Batch Profitability Report", "group": "Profitability"},
    {"key": "audit_trail", "label": "Audit Trail Report", "group": "Compliance"},
]


class AnalyticsService:
    def __init__(self, core):
        self.core = core
        self.db = core.db

    def catalog(self) -> list:
        return REPORTS

    # --------------------------------------------------------------- scope
    async def _inv_query(self, user, fy=None, company_id=None, project_id=None, center_id=None,
                         work_order_id=None, from_date=None, to_date=None) -> dict:
        q: dict = {"billing_source": "income_billing", "status": {"$ne": "cancelled"}}
        ids = await self.core.scope_center_ids(user)
        if ids is not None:
            q["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
        if center_id:
            await self.core.assert_center(user, center_id)
            q["center_id"] = center_id
        if fy and fy != "all":
            q["financial_year"] = fy
        if company_id:
            q["tsp_company_id"] = company_id
        if project_id:
            q["project_id"] = project_id
        if work_order_id:
            q["work_order_id"] = work_order_id
        if from_date or to_date:
            rng = {}
            if from_date:
                rng["$gte"] = from_date
            if to_date:
                rng["$lte"] = to_date + "T23:59:59"
            q["created_at"] = rng
        return q

    async def _wo_query(self, user, fy=None, center_id=None, project_id=None) -> dict:
        q = await self.core.visible_wo_query(user)
        if center_id:
            await self.core.assert_center(user, center_id)
            q["center_id"] = center_id
        if project_id:
            q["project_id"] = project_id
        if fy and fy != "all":
            q["fy"] = fy
        return q

    # ----------------------------------------------------------- dashboard
    async def dashboard(self, user, fy=None, company_id=None, project_id=None, center_id=None,
                        work_order_id=None, from_date=None, to_date=None) -> dict:
        invq = await self._inv_query(user, fy, company_id, project_id, center_id, work_order_id,
                                     from_date, to_date)
        invoices = await self.db.invoices.find(invq, {
            "_id": 0, "candidate_allocations": 0, "policy_snapshot": 0, "daily_snapshot": 0}).to_list(20000)
        woq = await self._wo_query(user, fy, center_id, project_id)
        if work_order_id:
            woq["id"] = work_order_id
        if company_id:
            woq["company_id"] = company_id
        wos = await self.db.work_orders.find(woq, {"_id": 0, "id": 1, "wo_number": 1,
                                                   "work_order_value": 1, "center_id": 1,
                                                   "project_id": 1, "company_id": 1, "fy": 1}).to_list(5000)
        wo_ids = [w["id"] for w in wos]

        ledq: dict = {"work_order_id": {"$in": wo_ids}}
        if fy and fy != "all":
            ledq["fy"] = fy
        led = await self.db.candidate_billing_ledger.find(ledq, {"_id": 0}).to_list(50000)

        comp_totals = {"training": D(0), "uniform": D(0), "assessment": D(0),
                       "fooding": D(0), "residential": D(0), "other": D(0)}
        milestone_totals = {"1st": D(0), "2nd": D(0), "3rd": D(0), "supplementary": D(0)}
        gross = net = received = actual_tds = expected_tds = recovery = dept_approved = D(0)
        by_month: dict = {}
        aging_counts = {"not_due": 0, "0_30": 0, "31_60": 0, "61_90": 0, "91_180": 0, "180_plus": 0}
        aging_amounts = {k: D(0) for k in aging_counts}
        outstanding_total = D(0)
        by_wo: dict = {}
        by_center: dict = {}
        by_project: dict = {}
        mandays_month: dict = {}
        for inv in invoices:
            g = D(inv.get("gross_payment"))
            gross += g
            net += D(inv.get("net_payable"))
            rcv = D(inv.get("received_amount") or inv.get("disbursed_amount"))
            received += rcv
            actual_tds += D(inv.get("actual_tds"))
            expected_tds += D(inv.get("expected_tds"))
            recovery += D(inv.get("recovery_amount"))
            if ((inv.get("stages") or {}).get("approved") or {}).get("completed"):
                dept_approved += g
            for li in inv.get("line_items") or []:
                c = li.get("component")
                if c in comp_totals:
                    comp_totals[c] += D(li.get("amount"))
            if inv.get("invoice_type") in ("fooding", "residential"):
                comp_totals[inv["invoice_type"]] += D(inv.get("gross_amount"))
                if inv.get("billing_period"):
                    mandays_month[inv["billing_period"]] = mandays_month.get(inv["billing_period"], 0) \
                        + int(inv.get("total_mandays") or 0)
            ms = inv.get("milestone_type")
            if ms in milestone_totals:
                milestone_totals[ms] += D(inv.get("gross_amount"))
            m = str(inv.get("created_at") or "")[:7]
            if m:
                row = by_month.setdefault(m, {"m": _mlabel(m), "billed": D(0), "received": D(0)})
                row["billed"] += g
                row["received"] += rcv
            out = D(invoice_outstanding(inv))
            outstanding_total += out
            ag = aging_of(inv)
            if out > 0:
                aging_counts[ag["bucket"]] += 1
                aging_amounts[ag["bucket"]] += out
            for bucket, key, label in ((by_wo, inv.get("work_order_no") or "—", "work_order"),
                                        (by_center, inv.get("center_name") or "—", "center"),
                                        (by_project, inv.get("project_id") or "—", "project")):
                b = bucket.setdefault(key, {"name": key, "billed": D(0), "received": D(0)})
                b["billed"] += g
                b["received"] += rcv

        pnames = await self.core.names_for(project_ids=list(by_project.keys()))
        by_project = {pnames["project"].get(k, k) or "—": {**v, "name": pnames["project"].get(k, k) or "—"}
                      for k, v in by_project.items()}

        eligible = money(sum(D(r.get(f"{k}_eligible")) for r in led
                             for k in ("m1", "m2", "m3", "uniform", "assessment")))
        billed_led = money(sum(D(r.get(f"{k}_billed")) for r in led
                               for k in ("m1", "m2", "m3", "uniform", "assessment")))
        allocated = money(sum(D(r.get("per_candidate_training_value")) for r in led))

        exp_q: dict = {"status": "approved", "type": "expense"}
        ids = await self.core.scope_center_ids(user)
        if ids is not None:
            exp_q["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
        if center_id:
            exp_q["center_id"] = center_id
        if work_order_id:
            exp_q["work_order_id"] = work_order_id
        if fy and fy != "all":
            exp_q["financial_year"] = fy
        exp_agg = await self.db.transactions.aggregate([
            {"$match": exp_q}, {"$group": {"_id": None, "v": {"$sum": "$amount"}}}]).to_list(1)
        expenses = money((exp_agg[0]["v"] if exp_agg else 0) or 0)

        tds_rows = await self.db.tds_receivable.find(
            {"work_order_id": {"$in": wo_ids}} if wo_ids else {}, {"_id": 0}).to_list(20000)
        tds_receivable = money(sum(D(r.get("actual_tds")) for r in tds_rows
                                   if r.get("form_26as_status") != "reconciled"))

        kpis = [
            {"key": "wo_value", "label": "Approved Work Order Value", "value": money(sum(D(w.get("work_order_value")) for w in wos)), "format": "inr"},
            {"key": "allocated", "label": "Allocated Training Value", "value": allocated, "format": "inr"},
            {"key": "eligible", "label": "Total Eligible Billing", "value": eligible, "format": "inr"},
            {"key": "unbilled", "label": "Unbilled Eligible Income", "value": money(max(0.0, D(eligible) - D(billed_led))), "format": "inr"},
            {"key": "gross", "label": "Gross Bill Raised", "value": money(gross), "format": "inr"},
            {"key": "net", "label": "Net Expected Receivable", "value": money(net), "format": "inr"},
            {"key": "dept_approved", "label": "Department Approved", "value": money(dept_approved), "format": "inr"},
            {"key": "received", "label": "Actual Payment Received", "value": money(received), "format": "inr"},
            {"key": "outstanding", "label": "Outstanding Receivables", "value": money(outstanding_total), "format": "inr"},
            {"key": "tds", "label": "TDS Receivable", "value": tds_receivable, "format": "inr"},
            {"key": "recovery", "label": "Recovery Adjusted", "value": money(recovery), "format": "inr"},
            {"key": "uniform", "label": "Uniform Billing", "value": money(comp_totals["uniform"]), "format": "inr"},
            {"key": "assessment", "label": "Assessment Billing", "value": money(comp_totals["assessment"]), "format": "inr"},
            {"key": "fooding", "label": "Fooding Billing", "value": money(comp_totals["fooding"]), "format": "inr"},
            {"key": "residential", "label": "Residential Billing", "value": money(comp_totals["residential"]), "format": "inr"},
            {"key": "expense", "label": "Total Expenses", "value": expenses, "format": "inr"},
            {"key": "profit", "label": "Estimated Profit / Loss", "value": money(D(gross) - D(expenses)), "format": "inr"},
            {"key": "cashflow", "label": "Cash Flow (Received − Expense)", "value": money(D(received) - D(expenses)), "format": "inr"},
        ]
        months = sorted(by_month)
        charts = [
            {"key": "billing_vs_received", "title": "Monthly Billing vs Payment Received", "type": "bars",
             "series": [{"key": "billed", "label": "Billed"}, {"key": "received", "label": "Received"}],
             "data": [{"m": by_month[m]["m"], "billed": money(by_month[m]["billed"]),
                       "received": money(by_month[m]["received"])} for m in months]},
            {"key": "milestone_mix", "title": "Milestone-wise Billing", "type": "donut",
             "data": [{"name": f"{k} Milestone", "value": money(v)} for k, v in milestone_totals.items() if v]},
            {"key": "component_mix", "title": "Training vs Fooding vs Other Income", "type": "donut",
             "data": [{"name": k.title(), "value": money(v)} for k, v in comp_totals.items() if v]},
            {"key": "wo_income", "title": "Work Order-wise Income", "type": "ranked",
             "data": sorted([{"name": v["name"], "value": money(v["billed"])} for v in by_wo.values()],
                            key=lambda x: -x["value"])[:10]},
            {"key": "center_income", "title": "Center-wise Income", "type": "ranked",
             "data": sorted([{"name": v["name"], "value": money(v["billed"])} for v in by_center.values()],
                            key=lambda x: -x["value"])[:10]},
            {"key": "project_income", "title": "Project-wise Income", "type": "ranked",
             "data": sorted([{"name": v["name"], "value": money(v["billed"])} for v in by_project.values()],
                            key=lambda x: -x["value"])[:10]},
            {"key": "aging", "title": "Outstanding Aging", "type": "bars",
             "series": [{"key": "amount", "label": "Outstanding"}],
             "data": [{"m": lbl, "amount": money(aging_amounts[k]), "count": aging_counts[k]} for k, lbl in (
                 ("not_due", "Not Due"), ("0_30", "0–30"), ("31_60", "31–60"),
                 ("61_90", "61–90"), ("91_180", "91–180"), ("180_plus", "180+"))]},
            {"key": "tds_recon", "title": "TDS Reconciliation", "type": "donut",
             "data": [{"name": s.title(), "value": money(sum(D(r.get("actual_tds")) for r in tds_rows
                                                             if (r.get("form_26as_status") or "pending") == s))}
                      for s in ("pending", "reconciled", "mismatch")]},
            {"key": "income_expense", "title": "Income vs Expense", "type": "bars",
             "series": [{"key": "income", "label": "Income"}, {"key": "expense", "label": "Expense"}],
             "data": [{"m": "Total", "income": money(gross), "expense": expenses}]},
            {"key": "mandays_trend", "title": "Monthly Mandays Billed", "type": "line",
             "series": [{"key": "mandays", "label": "Mandays"}],
             "data": [{"m": _mlabel(k), "mandays": v} for k, v in sorted(mandays_month.items())]},
        ]
        return {"kpis": kpis, "charts": charts, "generated_at": today_ist(),
                "scope": {"invoices": len(invoices), "work_orders": len(wos), "ledger_rows": len(led)}}

    # ---------------------------------------------------------- outstanding
    async def outstanding(self, user, fy=None, center_id=None, work_order_id=None, bucket=None) -> dict:
        q = await self._inv_query(user, fy=fy, center_id=center_id, work_order_id=work_order_id)
        rows = await self.db.invoices.find(q, {
            "_id": 0, "candidate_allocations": 0, "policy_snapshot": 0, "daily_snapshot": 0}).to_list(20000)
        out = []
        for r in rows:
            amt = invoice_outstanding(r)
            if amt <= 0.01:
                continue
            ag = aging_of(r)
            if bucket and ag["bucket"] != bucket:
                continue
            out.append({
                "invoice_id": r["id"], "invoice_no": r.get("invoice_no"),
                "department": r.get("department_name"), "work_order_no": r.get("work_order_no"),
                "center_id": r.get("center_id"), "center_name": r.get("center_name"),
                "batch_no": r.get("batch_no"), "fy": r.get("financial_year"),
                "invoice_date": str(r.get("created_at") or "")[:10],
                "submission_date": str(((r.get("stages") or {}).get("submitted") or {}).get("timestamp") or "")[:10],
                "due_date": ag["due_date"], "overdue_days": ag["overdue_days"], "bucket": ag["bucket"],
                "gross_amount": money(r.get("gross_payment")), "net_payable": money(r.get("net_payable")),
                "received_amount": money(r.get("received_amount") or r.get("disbursed_amount")),
                "actual_tds": money(r.get("actual_tds")), "other_deductions": money(r.get("other_deductions")),
                "outstanding_amount": amt,
                "last_followup_at": r.get("last_followup_at"),
                "next_followup_date": r.get("next_followup_date"),
                "followups": (r.get("followups") or [])[-3:],
            })
        out.sort(key=lambda x: -x["overdue_days"])
        buckets = {}
        for b in ("not_due", "0_30", "31_60", "61_90", "91_180", "180_plus"):
            sel = [r for r in out if r["bucket"] == b]
            buckets[b] = {"count": len(sel), "amount": money(sum(D(r["outstanding_amount"]) for r in sel))}
        return {"rows": out, "total": len(out), "buckets": buckets,
                "total_outstanding": money(sum(D(r["outstanding_amount"]) for r in out))}

    # -------------------------------------------------------- profitability
    async def profitability(self, user, fy=None, level="work_order", center_id=None, project_id=None) -> dict:
        if level not in ("company", "project", "work_order", "center", "batch"):
            raise HTTPException(400, "level must be company, project, work_order, center or batch")
        field = {"company": "tsp_company_id", "project": "project_id", "work_order": "work_order_id",
                 "center": "center_id", "batch": "batch_id"}[level]
        invq = await self._inv_query(user, fy=fy, center_id=center_id, project_id=project_id)
        invoices = await self.db.invoices.find(invq, {
            "_id": 0, "candidate_allocations": 0, "policy_snapshot": 0, "daily_snapshot": 0}).to_list(20000)
        txn_field = {"company": "company_id", "project": "project_id", "work_order": "work_order_id",
                     "center": "center_id", "batch": "batch_id"}[level]
        tq: dict = {"status": "approved"}
        ids = await self.core.scope_center_ids(user)
        if ids is not None:
            tq["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
        if center_id:
            tq["center_id"] = center_id
        if fy and fy != "all":
            tq["financial_year"] = fy
        txns: dict = {}
        async for g in self.db.transactions.aggregate([
                {"$match": tq},
                {"$group": {"_id": {"k": f"${txn_field}", "t": "$type"}, "v": {"$sum": "$amount"}}}]):
            k = g["_id"].get("k") or "—"
            row = txns.setdefault(k, {"income": 0.0, "expense": 0.0, "investment": 0.0})
            if g["_id"].get("t") in row:
                row[g["_id"]["t"]] = money(g["v"])
        woq = await self._wo_query(user, fy, center_id, project_id)
        wos = await self.db.work_orders.find(woq, {"_id": 0, "id": 1, "wo_number": 1,
                                                   "work_order_value": 1, "center_id": 1,
                                                   "project_id": 1, "company_id": 1}).to_list(5000)
        approved: dict = {}
        for w in wos:
            k = {"company": w.get("company_id"), "project": w.get("project_id"), "work_order": w["id"],
                 "center": w.get("center_id"), "batch": None}[level]
            if k:
                approved[k] = money(D(approved.get(k, 0)) + D(w.get("work_order_value")))
        ledq = {"work_order_id": {"$in": [w["id"] for w in wos]}}
        if fy and fy != "all":
            ledq["fy"] = fy
        eligible: dict = {}
        async for r in self.db.candidate_billing_ledger.find(ledq, {"_id": 0}):
            k = {"company": r.get("company_id"), "project": r.get("project_id"),
                 "work_order": r.get("work_order_id"), "center": r.get("center_id"),
                 "batch": r.get("batch_id")}[level]
            eligible[k or "—"] = money(D(eligible.get(k or "—", 0)) + sum(
                D(r.get(f"{c}_eligible")) for c in ("m1", "m2", "m3", "uniform", "assessment")))
        groups: dict = {}
        for inv in invoices:
            k = inv.get(field) or "—"
            row = groups.setdefault(k, {"key": k, "billed": D(0), "received": D(0), "outstanding": D(0),
                                        "label": inv.get({"work_order_id": "work_order_no",
                                                          "center_id": "center_name",
                                                          "batch_id": "batch_no",
                                                          "tsp_company_id": "tsp_company_name"}.get(field, field))})
            row["billed"] += D(inv.get("gross_payment"))
            row["received"] += D(inv.get("received_amount") or inv.get("disbursed_amount"))
            row["outstanding"] += D(invoice_outstanding(inv))
        for k in list(eligible) + list(approved):
            groups.setdefault(k, {"key": k, "billed": D(0), "received": D(0), "outstanding": D(0), "label": None})
        pnames = await self.core.names_for(
            project_ids=[k for k in groups if level == "project"],
            company_ids=[k for k in groups if level == "company"],
            center_ids=[k for k in groups if level == "center"],
            wo_ids=[k for k in groups if level == "work_order"])
        rows = []
        for k, v in groups.items():
            label = v["label"] or pnames[{"project": "project", "company": "company", "center": "center",
                                          "work_order": "wo", "batch": "project"}[level]].get(k) or k
            exp = (txns.get(k) or {}).get("expense", 0.0)
            inc = (txns.get(k) or {}).get("income", 0.0)
            billed = money(v["billed"])
            received = money(v["received"])
            rows.append({
                "key": k, "label": label,
                "approved_value": money(approved.get(k, 0)),
                "eligible_income": money(eligible.get(k, 0)),
                "billed_income": billed, "recognized_income": billed,
                "received_income": received, "outstanding": money(v["outstanding"]),
                "direct_expense": exp, "booked_expense": exp, "ledger_income": inc,
                "profit": money(D(billed) - D(exp)),
                "margin": round(float(D(billed) - D(exp)) / billed * 100, 2) if billed else 0.0,
                "cash_surplus": money(D(received) - D(exp)),
            })
        rows.sort(key=lambda r: -r["profit"])
        totals = {k: money(sum(D(r[k]) for r in rows)) for k in
                  ("approved_value", "eligible_income", "billed_income", "received_income",
                   "outstanding", "direct_expense", "profit", "cash_surplus")}
        return {"level": level, "rows": rows, "total": len(rows), "totals": totals}

    # -------------------------------------------------------------- reports
    async def report(self, user, key: str, fy=None, center_id=None, work_order_id=None,
                     batch_id=None, month=None):
        meta = next((r for r in REPORTS if r["key"] == key), None)
        if not meta:
            raise HTTPException(404, "Unknown report")
        name = meta["label"]
        if key in ("company_income", "fy_income", "project_income", "wo_income", "center_income",
                   "batch_income", "wo_profitability", "batch_profitability"):
            level = {"company_income": "company", "fy_income": "work_order", "project_income": "project",
                     "wo_income": "work_order", "center_income": "center", "batch_income": "batch",
                     "wo_profitability": "work_order", "batch_profitability": "batch"}[key]
            data = await self.profitability(user, fy=fy, level=level, center_id=center_id)
            headers = [{"key": "label", "label": level.replace("_", " ").title()},
                       {"key": "approved_value", "label": "Approved Value"},
                       {"key": "eligible_income", "label": "Eligible Income"},
                       {"key": "billed_income", "label": "Billed Income"},
                       {"key": "received_income", "label": "Received"},
                       {"key": "outstanding", "label": "Outstanding"},
                       {"key": "direct_expense", "label": "Expense"},
                       {"key": "profit", "label": "Profit / Loss"},
                       {"key": "margin", "label": "Margin %"}]
            return data["rows"], headers, name
        if key == "candidate_ledger":
            q: dict = {}
            ids = await self.core.scope_center_ids(user)
            if ids is not None:
                q["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
            if center_id:
                await self.core.assert_center(user, center_id)
                q["center_id"] = center_id
            if fy and fy != "all":
                q["fy"] = fy
            if work_order_id:
                q["work_order_id"] = work_order_id
            if batch_id:
                q["batch_id"] = batch_id
            rows = await self.db.candidate_billing_ledger.find(q, {"_id": 0}).to_list(50000)
            headers = [{"key": "candidate_code", "label": "Candidate ID"},
                       {"key": "candidate_name", "label": "Candidate"},
                       {"key": "batch_name", "label": "Batch"}, {"key": "center_id", "label": "Center ID"},
                       {"key": "work_order_no", "label": "Work Order"}, {"key": "fy", "label": "FY"},
                       {"key": "stage", "label": "Stage"},
                       {"key": "attendance_pct", "label": "Attendance %"},
                       {"key": "assessment_result", "label": "Result"},
                       {"key": "placement_status", "label": "Placement"},
                       {"key": "per_candidate_training_value", "label": "Training Value"},
                       {"key": "m1_eligible", "label": "1st Eligible"}, {"key": "m1_billed", "label": "1st Billed"},
                       {"key": "m2_eligible", "label": "2nd Eligible"}, {"key": "m2_billed", "label": "2nd Billed"},
                       {"key": "m3_eligible", "label": "3rd Eligible"}, {"key": "m3_billed", "label": "3rd Billed"},
                       {"key": "uniform_billed", "label": "Uniform"},
                       {"key": "assessment_billed", "label": "Assessment Fee"},
                       {"key": "fooding_mandays", "label": "Fooding Mandays"},
                       {"key": "fooding_billed", "label": "Fooding Billed"},
                       {"key": "recovery_amount", "label": "Recovery"},
                       {"key": "total_billed", "label": "Total Billed"},
                       {"key": "remaining_eligible", "label": "Remaining Eligible"}]
            return rows, headers, name
        if key in ("invoice_register", "milestone_billing", "uniform_billing", "assessment_billing",
                   "monthly_fooding", "credit_notes", "outstanding", "aging"):
            q = await self._inv_query(user, fy=fy, center_id=center_id, work_order_id=work_order_id)
            if key == "milestone_billing":
                q["invoice_type"] = {"$in": ["training_milestone", "supplementary"]}
            if key == "monthly_fooding":
                q["invoice_type"] = {"$in": ["fooding", "residential"]}
            if key == "credit_notes":
                q.pop("status", None)
                q["invoice_type"] = {"$in": ["credit_note", "debit_note"]}
            if batch_id:
                q["batch_id"] = batch_id
            if month:
                q["billing_period"] = month
            rows = await self.db.invoices.find(q, {
                "_id": 0, "candidate_allocations": 0, "policy_snapshot": 0, "daily_snapshot": 0}).to_list(20000)
            for r in rows:
                r["outstanding_amount"] = invoice_outstanding(r)
                r["received_amount"] = money(r.get("received_amount") or r.get("disbursed_amount"))
                r["invoice_date"] = str(r.get("created_at") or "")[:10]
                r.update(aging_of(r))
                if key == "uniform_billing":
                    r["component_amount"] = money(next((l.get("amount") for l in r.get("line_items") or []
                                                        if l.get("component") == "uniform"), 0))
                if key == "assessment_billing":
                    r["component_amount"] = money(next((l.get("amount") for l in r.get("line_items") or []
                                                        if l.get("component") == "assessment"), 0))
            if key == "uniform_billing":
                rows = [r for r in rows if r.get("component_amount")]
            if key == "assessment_billing":
                rows = [r for r in rows if r.get("component_amount")]
            if key in ("outstanding", "aging"):
                rows = [r for r in rows if r["outstanding_amount"] > 0.01]
                rows.sort(key=lambda x: -x["overdue_days"])
            headers = [{"key": "invoice_no", "label": "Invoice No"},
                       {"key": "invoice_date", "label": "Invoice Date"},
                       {"key": "invoice_type", "label": "Billing Type"},
                       {"key": "milestone_type", "label": "Milestone"},
                       {"key": "billing_period", "label": "Period"},
                       {"key": "tsp_company_name", "label": "Company"},
                       {"key": "center_name", "label": "Center"},
                       {"key": "work_order_no", "label": "Work Order"},
                       {"key": "batch_no", "label": "Batch"},
                       {"key": "financial_year", "label": "FY"},
                       {"key": "total_candidates", "label": "Candidates"},
                       {"key": "amount_payable", "label": "Gross Components"},
                       {"key": "recovery_amount", "label": "Recovery"},
                       {"key": "gst_amount", "label": "GST"},
                       {"key": "gross_payment", "label": "Gross Bill"},
                       {"key": "expected_tds", "label": "Expected TDS"},
                       {"key": "net_payable", "label": "Net Receivable"},
                       {"key": "received_amount", "label": "Received"},
                       {"key": "actual_tds", "label": "Actual TDS"},
                       {"key": "outstanding_amount", "label": "Outstanding"},
                       {"key": "due_date", "label": "Due Date"},
                       {"key": "overdue_days", "label": "Overdue Days"},
                       {"key": "bucket", "label": "Aging Bucket"},
                       {"key": "status", "label": "Status"}]
            if key in ("uniform_billing", "assessment_billing"):
                headers.insert(11, {"key": "component_amount", "label": "Component Amount"})
            return rows, headers, name
        if key == "payments_received":
            q: dict = {}
            ids = await self.core.scope_center_ids(user)
            if ids is not None:
                q["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
            if center_id:
                await self.core.assert_center(user, center_id)
                q["center_id"] = center_id
            if fy and fy != "all":
                q["fy"] = fy
            rows = await self.db.income_receipts.find(q, {"_id": 0}).sort("payment_date", -1).to_list(20000)
            for r in rows:
                r["invoices"] = ", ".join(a.get("invoice_no") or "" for a in r.get("allocations") or [])
            headers = [{"key": "receipt_no", "label": "Receipt No"},
                       {"key": "payment_date", "label": "Payment Date"},
                       {"key": "invoices", "label": "Invoices"},
                       {"key": "amount", "label": "Bank Receipt"},
                       {"key": "income_tax_tds", "label": "Income Tax TDS"},
                       {"key": "gst_tds", "label": "GST TDS"},
                       {"key": "other_deductions", "label": "Other Deductions"},
                       {"key": "payment_mode", "label": "Mode"}, {"key": "utr", "label": "UTR"},
                       {"key": "unallocated_amount", "label": "Unallocated"},
                       {"key": "status", "label": "Status"}, {"key": "remarks", "label": "Remarks"}]
            return rows, headers, name
        if key in ("tds_receivable", "gst_tds"):
            q: dict = {}
            ids = await self.core.scope_center_ids(user)
            if ids is not None:
                q["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
            if fy and fy != "all":
                q["fy"] = fy
            rows = await self.db.tds_receivable.find(q, {"_id": 0}).to_list(20000)
            if key == "gst_tds":
                rows = [r for r in rows if money(r.get("gst_tds"))]
            headers = [{"key": "fy", "label": "FY"}, {"key": "quarter", "label": "Quarter"},
                       {"key": "department", "label": "Department"},
                       {"key": "deductor_tan", "label": "Deductor TAN"},
                       {"key": "invoice_no", "label": "Invoice No"},
                       {"key": "receipt_no", "label": "Payment Reference"},
                       {"key": "expected_tds", "label": "Expected TDS"},
                       {"key": "actual_tds", "label": "Actual TDS"},
                       {"key": "gst_tds", "label": "GST TDS"},
                       {"key": "difference", "label": "Difference"},
                       {"key": "form_16a_received", "label": "Form 16A"},
                       {"key": "form_26as_status", "label": "26AS Status"},
                       {"key": "reconciliation_date", "label": "Reconciled On"}]
            return rows, headers, name
        if key == "recovery":
            q: dict = {}
            ids = await self.core.scope_center_ids(user)
            if ids is not None:
                q["center_id"] = {"$in": sorted(ids)} if ids else "__none__"
            if fy and fy != "all":
                q["fy"] = fy
            if work_order_id:
                q["work_order_id"] = work_order_id
            rows = await self.db.recovery_ledger.find(q, {"_id": 0}).to_list(20000)
            headers = [{"key": "candidate_code", "label": "Candidate ID"},
                       {"key": "candidate_name", "label": "Candidate"},
                       {"key": "work_order_id", "label": "Work Order"},
                       {"key": "milestone", "label": "Recovered At"},
                       {"key": "result", "label": "Result"},
                       {"key": "m1_billed", "label": "1st Milestone Billed"},
                       {"key": "recovery_percent", "label": "Recovery %"},
                       {"key": "amount", "label": "Recovery Amount"},
                       {"key": "recovered_amount", "label": "Recovered"},
                       {"key": "carry_forward", "label": "Carried Forward"},
                       {"key": "mode", "label": "Mode"}, {"key": "status", "label": "Status"},
                       {"key": "invoice_no", "label": "Invoice"}]
            return rows, headers, name
        if key == "unbilled":
            data = await self.profitability(user, fy=fy, level="batch", center_id=center_id)
            rows = [{**r, "unbilled": money(max(0.0, D(r["eligible_income"]) - D(r["billed_income"])))}
                    for r in data["rows"]]
            headers = [{"key": "label", "label": "Batch"},
                       {"key": "eligible_income", "label": "Eligible Income"},
                       {"key": "billed_income", "label": "Billed"},
                       {"key": "unbilled", "label": "Unbilled Eligible"}]
            return rows, headers, name
        if key == "daily_mandays":
            q: dict = {}
            if batch_id:
                q["batch_id"] = batch_id
            if month:
                q["date"] = {"$gte": month + "-01", "$lte": month + "-31"}
            ids = await self.core.scope_center_ids(user)
            bq = {} if ids is None else {"center_id": {"$in": sorted(ids)} if ids else "__none__"}
            allowed = {b["id"] async for b in self.db.batches.find(bq, {"_id": 0, "id": 1})} if ids is not None else None
            rows = await self.db.manday_claims.find(q, {"_id": 0}).to_list(100000)
            if allowed is not None:
                rows = [r for r in rows if r.get("batch_id") in allowed]
            headers = [{"key": "date", "label": "Date"}, {"key": "component", "label": "Component"},
                       {"key": "batch_id", "label": "Batch"}, {"key": "candidate_id", "label": "Candidate"},
                       {"key": "rate", "label": "Rate"}, {"key": "bill_id", "label": "Bill"}]
            return rows, headers, name
        if key == "income_vs_expense":
            data = await self.profitability(user, fy=fy, level="center", center_id=center_id)
            headers = [{"key": "label", "label": "Center"},
                       {"key": "billed_income", "label": "Income Billed"},
                       {"key": "received_income", "label": "Income Received"},
                       {"key": "direct_expense", "label": "Expense"},
                       {"key": "profit", "label": "Profit / Loss"}]
            return data["rows"], headers, name
        if key == "audit_trail":
            rows = await self.db.income_audit.find({}, {"_id": 0}).sort("at", -1).to_list(5000)
            for r in rows:
                r.pop("before", None)
                r.pop("after", None)
            headers = [{"key": "at", "label": "Timestamp"}, {"key": "user_name", "label": "User"},
                       {"key": "module", "label": "Module"}, {"key": "action", "label": "Action"},
                       {"key": "record_id", "label": "Record"}, {"key": "reason", "label": "Reason"},
                       {"key": "approval_ref", "label": "Approval Reference"}]
            return rows, headers, name
        raise HTTPException(400, "This report is not available yet")
