"""Financial Year + Work Order on every transaction: validation, stamping of system-made rows,
full export, and review / bulk mapping of older rows with an audit trail."""
import csv
import io
import re
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

FY_RE = re.compile(r"^\d{4}-\d{2}$")
FY_OVERRIDE_ROLES = {"admin", "super_admin", "company_admin", "accountant"}
MAPPING_ROLES = ("admin", "company_admin", "accountant")
EMPTY = {"$in": [None, ""]}
EXPORT_COLUMNS = [
    "Transaction ID", "Transaction Date", "Transaction Type", "Transaction Description", "Financial Year", "Organization Name",
    "Organization ID", "Partner Name", "Partner ID", "Center Name", "Center ID", "Project Name", "Work Order Number", "Work Order Name",
    "Work Order Financial Year", "Expense Category", "Gross Amount", "Deduction Amount", "Net Amount", "Paid Amount", "Payment Mode",
    "Payment Reference Number", "Payment Date", "Beneficiary Name", "Transaction Status", "Approval Status", "Requested By",
    "Approved By", "Created By", "Created Date", "Remarks"]


def resolve_fy(date_fy: Optional[str], requested: Optional[str], can_override: bool, valid: set) -> tuple:
    """(financial_year, source). `requested` other than the date's own year needs `can_override`."""
    requested = (requested or "").strip()
    if requested and requested != date_fy:
        if not FY_RE.match(requested) or requested not in valid:
            raise ValueError("Financial Year is not valid")
        if not can_override:
            raise PermissionError("Only an Admin or Accountant can choose a Financial Year other than the one the date falls in")
        return requested, "manual"
    if not date_fy or date_fy not in valid:
        raise ValueError("Financial Year could not be worked out from the date")
    return date_fy, "date"


def wo_name(w: dict) -> str:
    return (w or {}).get("scheme") or (w or {}).get("project_name") or ""


def safe_cell(v):
    """Text that a spreadsheet would run as a formula is exported as plain text."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return "" if v is None else v


class BulkMapIn(BaseModel):
    ids: List[str]
    work_order_id: Optional[str] = None
    financial_year: Optional[str] = None
    replace_placeholder: bool = True


class AutoMapIn(BaseModel):
    apply: bool = False
    financial_year: bool = True
    work_order: bool = True


def build(d: dict):
    db = d["db"]
    router = APIRouter(prefix="/api/transactions")
    valid_fys = lambda: set(d["fy_values"]())  # noqa: E731
    now = lambda: datetime.now(timezone.utc).isoformat()  # noqa: E731

    async def demo_ids() -> list:
        return await db.work_orders.distinct("id", {"is_demo": True})

    async def missing_query(kind: str) -> dict:
        fy, wo = {"financial_year": EMPTY}, {"work_order_id": EMPTY}
        if kind == "fy":
            return fy
        if kind == "wo":
            return wo
        if kind == "placeholder":
            return {"work_order_id": {"$in": await demo_ids() or ["__none__"]}}
        if kind == "any":
            return {"$or": [fy, wo]}
        raise HTTPException(400, "missing must be one of: fy, wo, any, placeholder")

    async def audit(txn_id: str, changes: dict, old: dict, user: dict, mode: str):
        rows = [{"id": str(uuid.uuid4()), "txn_id": txn_id, "field": k, "old": old.get(k), "new": v, "mode": mode,
                 "by_id": user.get("id"), "by_name": user.get("name") or user.get("email"), "at": now()}
                for k, v in changes.items() if old.get(k) != v]
        if rows:
            await db.txn_mapping_audit.insert_many(rows)

    def fy_for(date: Optional[str], asked: Optional[str], user: dict) -> tuple:
        """(financial_year, source) for a record dated `date`; 400 / 403 when the year is not valid or not allowed."""
        try:
            return resolve_fy(d["fy_for_date"](date), asked, user.get("role") in FY_OVERRIDE_ROLES, valid_fys())
        except PermissionError as e:
            raise HTTPException(403, str(e))
        except ValueError as e:
            raise HTTPException(400, str(e))

    async def check_manual(data: dict, user: dict, existing: Optional[dict] = None) -> dict:
        """Fields to save for a transaction entered or edited by a person; raises 400/403 when FY or Work Order is not valid."""
        center_id = data.get("center_id")
        if not center_id:
            raise HTTPException(400, "Center is required (use the Head Office center for head-office entries)")
        if not existing or existing.get("center_id") != center_id:
            allowed = await d["center_ids_for"](user)
            if allowed is not None and center_id not in set(allowed):
                raise HTTPException(403, "You are not authorised for this center")
        wo_id = data.get("work_order_id") or (existing or {}).get("work_order_id")
        if not wo_id:
            raise HTTPException(400, "Work Order is required")
        wo = await db.work_orders.find_one({"id": wo_id}, {"_id": 0, "id": 1, "center_id": 1, "wo_number": 1})
        if not wo:
            raise HTTPException(400, "Selected Work Order does not exist")
        if wo.get("center_id") and wo["center_id"] != center_id:
            raise HTTPException(400, "Selected Work Order does not belong to the chosen center")
        asked = data.get("financial_year")
        if existing and not asked and existing.get("fy_source") == "manual" and existing.get("date") == data.get("date"):
            asked = existing.get("financial_year")  # an edit that does not touch FY keeps the Accountant's choice
        fy, source = fy_for(data.get("date"), asked, user)
        return {"financial_year": fy, "fy_source": source, "work_order_id": wo["id"], "work_order_no": wo.get("wo_number")}

    async def stamp(doc: dict) -> dict:
        """System-made rows: keep what the source record gave; otherwise FY from the date and the center's Work Order."""
        if not doc.get("financial_year"):
            doc["financial_year"] = d["fy_for_date"](str(doc.get("date") or "")[:10])
            doc["fy_source"] = "date"
        if not doc.get("work_order_id") and doc.get("center_id"):
            doc["work_order_id"], doc["work_order_no"] = await d["derive_wo"](doc["center_id"], None)
        return doc

    async def insert_one(doc: dict):
        return await db.transactions.insert_one(await stamp(doc))

    async def insert_many(docs: list):
        return await db.transactions.insert_many([await stamp(x) for x in docs])

    async def enrich(docs: list):
        """Adds Work Order number / name / FY and the placeholder flag for display and export."""
        ids = list({x.get("work_order_id") for x in docs if x.get("work_order_id")})
        wos = {}
        if ids:
            async for w in db.work_orders.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "wo_number": 1, "scheme": 1, "fy": 1, "is_demo": 1, "project_id": 1}):
                wos[w["id"]] = w
        pids = list({w.get("project_id") for w in wos.values() if w.get("project_id") and not w.get("scheme")})
        pnames = {p["id"]: p.get("name") async for p in db.projects.find({"id": {"$in": pids}}, {"_id": 0, "id": 1, "name": 1})} if pids else {}
        for x in docs:
            w = wos.get(x.get("work_order_id"))
            if w:
                x["work_order_no"] = w.get("wo_number")
                x["work_order_name"] = w.get("scheme") or pnames.get(w.get("project_id")) or ""
                x["work_order_fy"] = w.get("fy") or ""
                x["work_order_is_demo"] = bool(w.get("is_demo"))
        return docs

    async def names(coll: str, ids: set) -> dict:
        ids = [i for i in ids if i]
        if not ids:
            return {}
        return {x["id"]: x.get("name") or x.get("email") or "" async for x in db[coll].find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "name": 1, "email": 1})}

    async def export_rows(docs: list) -> list:
        await enrich(docs)
        co = await names("companies", {x.get("company_id") for x in docs})
        pa = await names("partners", {x.get("partner_id") for x in docs})
        ce = await names("centers", {x.get("center_id") for x in docs})
        pr = await names("projects", {x.get("project_id") for x in docs})
        us = await names("users", {x.get(k) for x in docs for k in ("created_by", "approved_by")})
        out = []
        for x in docs:
            fy = x.get("financial_year")
            out.append([
                x.get("id"), x.get("date"), "deduction" if x.get("source") == "tds_deduction" else x.get("type"), x.get("description") or "",
                f"FY {fy}" if fy else "", co.get(x.get("company_id"), ""), x.get("company_id") or "", pa.get(x.get("partner_id"), ""),
                x.get("partner_id") or "", ce.get(x.get("center_id"), ""), x.get("center_id") or "", pr.get(x.get("project_id"), ""),
                x.get("work_order_no") or "", x.get("work_order_name") or "", f"FY {x['work_order_fy']}" if x.get("work_order_fy") else "",
                x.get("category") or x.get("source") or "", x.get("amount"), "", x.get("amount"),
                x.get("paid_amount") if x.get("paid_amount") is not None else "", x.get("payment_mode") or "", x.get("transaction_ref") or "",
                str(x.get("paid_at") or "")[:10], x.get("vendor_name") or x.get("payee_account_holder") or "", x.get("payment_status") or "",
                x.get("status") or "pending", us.get(x.get("created_by"), ""), us.get(x.get("approved_by"), ""), us.get(x.get("created_by"), ""),
                str(x.get("created_at") or "")[:10], x.get("remarks") or x.get("rejected_reason") or x.get("approval_reason") or ""])
        return [[safe_cell(c) for c in r] for r in out]

    async def export(query: dict, fmt: str) -> Response:
        docs = await db.transactions.find(query, {"_id": 0}).sort("date", -1).to_list(50000)
        rows = await export_rows(docs)
        if fmt == "xlsx":
            import openpyxl
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Transactions"
            ws.append(EXPORT_COLUMNS)
            for r in rows:
                ws.append(r)
            buf = io.BytesIO()
            wb.save(buf)
            return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            headers={"Content-Disposition": 'attachment; filename="transactions.xlsx"'})
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(EXPORT_COLUMNS)
        w.writerows(rows)
        return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="transactions.csv"'})

    async def real_wo_by_center() -> dict:
        """center_id -> list of its real (non-placeholder) Work Orders."""
        out: dict = {}
        async for w in db.work_orders.find({"is_demo": {"$ne": True}, "center_id": {"$nin": [None, ""]}}, {"_id": 0, "id": 1, "center_id": 1, "wo_number": 1}):
            out.setdefault(w["center_id"], []).append(w)
        return out

    @router.get("/mapping/summary")
    async def mapping_summary(user=Depends(d["require_role"](*MAPPING_ROLES))):
        scope = await d["scope_for"](user)
        count = lambda q: db.transactions.count_documents({"$and": [scope, q]})  # noqa: E731
        real = await real_wo_by_center()
        one = [c for c, ws in real.items() if len(ws) == 1]
        many = [c for c, ws in real.items() if len(ws) > 1]
        no_wo = {"work_order_id": EMPTY}
        return {
            "total": await count({}), "missing_fy": await count({"financial_year": EMPTY}), "missing_wo": await count(no_wo),
            "placeholder_wo": await count(await missing_query("placeholder")),
            "wo_auto": await count({**no_wo, "center_id": {"$in": one}}),
            "wo_choose": await count({**no_wo, "center_id": {"$in": many}}),
            "wo_no_master": await count({**no_wo, "center_id": {"$nin": one + many + [None, ""]}}),
            "wo_no_center": await count({**no_wo, "center_id": EMPTY}),
        }

    @router.post("/mapping/auto")
    async def mapping_auto(body: AutoMapIn, user=Depends(d["require_role"](*MAPPING_ROLES))):
        """Fills FY from the date, and the Work Order only where the center has exactly one real Work Order."""
        scope = await d["scope_for"](user)
        res = {"applied": body.apply, "fy_filled": 0, "fy_unreadable_date": 0, "wo_filled": 0}
        if body.financial_year:
            async for t in db.transactions.find({"$and": [scope, {"financial_year": EMPTY}]}, {"_id": 0, "id": 1, "date": 1, "financial_year": 1}):
                try:
                    fy = d["fy_for_date"](d["normalize_date"](t.get("date")))
                except Exception:
                    fy = None
                if not fy or fy not in valid_fys():
                    res["fy_unreadable_date"] += 1
                    continue
                res["fy_filled"] += 1
                if body.apply:
                    r = await db.transactions.update_one({"id": t["id"], "financial_year": EMPTY}, {"$set": {"financial_year": fy, "fy_source": "date"}})
                    if r.modified_count:
                        await audit(t["id"], {"financial_year": fy}, t, user, "auto")
        if body.work_order:
            real = {c: ws[0] for c, ws in (await real_wo_by_center()).items() if len(ws) == 1}
            async for t in db.transactions.find({"$and": [scope, {"work_order_id": EMPTY, "center_id": {"$in": list(real)}}]},
                                                {"_id": 0, "id": 1, "center_id": 1, "work_order_id": 1}):
                w = real[t["center_id"]]
                res["wo_filled"] += 1
                if body.apply:
                    r = await db.transactions.update_one({"id": t["id"], "work_order_id": EMPTY},
                                                         {"$set": {"work_order_id": w["id"], "work_order_no": w.get("wo_number")}})
                    if r.modified_count:
                        await audit(t["id"], {"work_order_id": w["id"]}, t, user, "auto")
        return res

    @router.post("/mapping/bulk")
    async def mapping_bulk(body: BulkMapIn, user=Depends(d["require_role"](*MAPPING_ROLES))):
        """Sets FY and / or Work Order on chosen rows. A Work Order is only put on rows of its own center,
        and never replaces a real Work Order that is already there."""
        if not body.ids:
            raise HTTPException(400, "No transactions selected")
        if not body.work_order_id and not body.financial_year:
            raise HTTPException(400, "Choose a Financial Year or a Work Order")
        if body.financial_year and body.financial_year not in valid_fys():
            raise HTTPException(400, "Financial Year is not valid")
        wo = None
        if body.work_order_id:
            wo = await db.work_orders.find_one({"id": body.work_order_id}, {"_id": 0, "id": 1, "center_id": 1, "wo_number": 1})
            if not wo:
                raise HTTPException(400, "Selected Work Order does not exist")
        scope, demo = await d["scope_for"](user), set(await demo_ids())
        updated, skipped = 0, {}
        skip = lambda why: skipped.__setitem__(why, skipped.get(why, 0) + 1)  # noqa: E731
        async for t in db.transactions.find({"$and": [scope, {"id": {"$in": body.ids}}]},
                                            {"_id": 0, "id": 1, "center_id": 1, "work_order_id": 1, "financial_year": 1, "date": 1}):
            setd = {}
            if body.financial_year and t.get("financial_year") != body.financial_year:
                setd["financial_year"] = body.financial_year
                setd["fy_source"] = "date" if d["fy_for_date"](str(t.get("date") or "")[:10]) == body.financial_year else "manual"
            if wo and t.get("work_order_id") != wo["id"]:
                cur = t.get("work_order_id")
                if not t.get("center_id"):
                    skip("no center on the transaction - set the center first")
                elif wo.get("center_id") and wo["center_id"] != t["center_id"]:
                    skip("Work Order belongs to another center")
                elif cur and not (cur in demo and body.replace_placeholder):
                    skip("already has a Work Order")
                else:
                    setd.update({"work_order_id": wo["id"], "work_order_no": wo.get("wo_number")})
            if setd:
                await db.transactions.update_one({"id": t["id"]}, {"$set": setd})
                await audit(t["id"], {k: v for k, v in setd.items() if k in ("financial_year", "work_order_id")}, t, user, "bulk")
                updated += 1
        return {"updated": updated, "skipped": skipped}

    @router.get("/mapping/audit")
    async def mapping_audit(txn_id: Optional[str] = None, limit: int = 200, user=Depends(d["require_role"](*MAPPING_ROLES))):
        q = {"txn_id": txn_id} if txn_id else {}
        return await db.txn_mapping_audit.find(q, {"_id": 0}).sort("at", -1).to_list(max(1, min(limit, 1000)))

    return {"router": router, "check_manual": check_manual, "fy_for": fy_for, "stamp": stamp, "insert_one": insert_one, "insert_many": insert_many,
            "enrich": enrich, "export": export, "missing_query": missing_query, "audit": audit}
