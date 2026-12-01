"""Payment Received, invoice allocation, TDS receivable and outstanding/aging.

Money rules enforced here:
  outstanding = gross bill (incl. GST) − bank receipts − verified actual TDS − other approved deductions
Expected TDS never reduces an outstanding balance until it is confirmed on a
receipt, and one bank receipt is never duplicated across its allocations."""
import uuid
from datetime import date as _date, timedelta
from typing import List, Optional

from fastapi import HTTPException
from pymongo import UpdateOne

from .core import D, money, now_iso, today_ist

AGING_BUCKETS = ("not_due", "0_30", "31_60", "61_90", "91_180", "180_plus")


def invoice_outstanding(inv: dict) -> float:
    if inv.get("status") == "cancelled":
        return 0.0
    gross = D(inv.get("gross_payment"))
    return money(gross - D(inv.get("received_amount") or inv.get("disbursed_amount"))
                 - D(inv.get("actual_tds")) - D(inv.get("other_deductions")))


def due_date_for(inv: dict) -> Optional[str]:
    base = ((inv.get("stages") or {}).get("submitted") or {}).get("timestamp") \
        or ((inv.get("stages") or {}).get("generated") or {}).get("timestamp") \
        or inv.get("created_at")
    if not base:
        return None
    try:
        d = _date.fromisoformat(str(base)[:10])
    except ValueError:
        return None
    return (d + timedelta(days=int(inv.get("payment_due_days") or 30))).isoformat()


def aging_of(inv: dict, on: str = None) -> dict:
    on = on or today_ist()
    due = due_date_for(inv)
    if not due:
        return {"due_date": None, "overdue_days": 0, "bucket": "not_due"}
    overdue = (_date.fromisoformat(on) - _date.fromisoformat(due)).days
    if overdue <= 0:
        bucket = "not_due"
    elif overdue <= 30:
        bucket = "0_30"
    elif overdue <= 60:
        bucket = "31_60"
    elif overdue <= 90:
        bucket = "61_90"
    elif overdue <= 180:
        bucket = "91_180"
    else:
        bucket = "180_plus"
    return {"due_date": due, "overdue_days": max(0, overdue), "bucket": bucket}


class ReceiptService:
    def __init__(self, core):
        self.core = core
        self.db = core.db

    async def _next_receipt_no(self, company_id, fy) -> str:
        code = "RCPT"
        if company_id:
            c = await self.db.companies.find_one({"id": company_id}, {"_id": 0, "company_code": 1})
            code = (c or {}).get("company_code") or "RCPT"
        key = f"RCPT/{code}/{(fy or '').replace('-', '')}"
        row = await self.db.income_invoice_counters.find_one_and_update(
            {"id": key}, {"$inc": {"seq": 1}}, upsert=True, return_document=True)
        return f"RC/{code}/{(fy or '').replace('-', '')}/{int((row or {}).get('seq') or 1):04d}"

    async def post(self, body: dict, user: dict) -> dict:
        allocations = body.get("allocations") or []
        amount = money(body.get("amount"))
        if amount <= 0:
            raise HTTPException(400, "Payment amount must be greater than zero")
        if not (body.get("payment_date") or "").strip():
            raise HTTPException(400, "Payment date is mandatory")
        if not (body.get("payment_mode") or "").strip():
            raise HTTPException(400, "Payment mode is mandatory")
        if (body.get("payment_mode") or "").lower() != "cash" and not (body.get("utr") or "").strip():
            raise HTTPException(400, "UTR / transaction reference is mandatory for non-cash receipts")
        if not (body.get("attachments") or []):
            raise HTTPException(400, "Payment proof attachment is mandatory")
        if not (body.get("remarks") or "").strip():
            raise HTTPException(400, "Remarks are mandatory")

        invs: dict = {}
        for a in allocations:
            iid = a.get("invoice_id")
            if not iid:
                raise HTTPException(400, "Every allocation needs an invoice")
            if iid in invs:
                raise HTTPException(400, "The same invoice is allocated twice in this receipt")
            inv = await self.db.invoices.find_one({"id": iid}, {"_id": 0})
            if not inv:
                raise HTTPException(404, f"Invoice {iid} not found")
            await self.core.assert_center(user, inv.get("center_id"))
            if inv.get("status") == "cancelled":
                raise HTTPException(400, f"Invoice {inv.get('invoice_no')} is cancelled")
            invs[iid] = inv

        alloc_bank = money(sum(D(a.get("amount")) for a in allocations))
        if alloc_bank > amount:
            raise HTTPException(400, f"Allocated ₹{alloc_bank:,.2f} is more than the receipt amount ₹{amount:,.2f}")
        for a in allocations:
            inv = invs[a["invoice_id"]]
            claim = money(D(a.get("amount")) + D(a.get("income_tax_tds")) + D(a.get("gst_tds"))
                          + D(a.get("other_deductions")))
            out = invoice_outstanding(inv)
            if claim - out > 0.01:
                raise HTTPException(400, f"Invoice {inv.get('invoice_no')} has only ₹{out:,.2f} outstanding — "
                                         f"you are settling ₹{claim:,.2f}")

        fy = body.get("fy") or self.core.d["fy_for_date"]((body.get("payment_date") or "")[:10])
        company_id = body.get("company_id") or next((i.get("tsp_company_id") for i in invs.values()), None)
        center_id = body.get("center_id") or next((i.get("center_id") for i in invs.values()), None)
        await self.core.assert_center(user, center_id)
        now = now_iso()
        receipt = {
            "id": str(uuid.uuid4()),
            "receipt_no": await self._next_receipt_no(company_id, fy),
            "company_id": company_id, "fy": fy,
            "project_id": body.get("project_id") or next((i.get("project_id") for i in invs.values()), None),
            "work_order_id": body.get("work_order_id") or next((i.get("work_order_id") for i in invs.values()), None),
            "center_id": center_id,
            "payment_date": body["payment_date"][:10], "amount": amount,
            "income_tax_tds": money(sum(D(a.get("income_tax_tds")) for a in allocations)),
            "gst_tds": money(sum(D(a.get("gst_tds")) for a in allocations)),
            "other_deductions": money(sum(D(a.get("other_deductions")) for a in allocations)),
            "deduction_reason": body.get("deduction_reason") or "",
            "payment_mode": body["payment_mode"], "utr": body.get("utr") or "",
            "bank_account_id": body.get("bank_account_id"),
            "department_name": body.get("department_name") or "",
            "attachments": body.get("attachments") or [], "remarks": body["remarks"],
            "allocations": [{
                "invoice_id": a["invoice_id"], "invoice_no": invs[a["invoice_id"]].get("invoice_no"),
                "amount": money(a.get("amount")), "income_tax_tds": money(a.get("income_tax_tds")),
                "gst_tds": money(a.get("gst_tds")), "other_deductions": money(a.get("other_deductions")),
                "remarks": a.get("remarks") or "",
            } for a in allocations],
            "allocated_amount": alloc_bank, "unallocated_amount": money(D(amount) - D(alloc_bank)),
            "status": "posted", "created_at": now, "created_by": user["id"],
            "created_by_name": user.get("name") or user.get("email"),
        }
        await self.db.income_receipts.insert_one(receipt)
        await self._apply_allocations(receipt, user, sign=1)
        receipt["txn_id"] = await self._post_income_txn(receipt, user)
        await self.db.income_receipts.update_one({"id": receipt["id"]},
                                                 {"$set": {"txn_id": receipt["txn_id"]}})
        await self.core.audit(user, "create", "income_receipt", receipt["id"], after=receipt,
                              reason=receipt["remarks"])
        receipt.pop("_id", None)
        return receipt

    async def _apply_allocations(self, receipt: dict, user: dict, sign: int = 1) -> None:
        now = now_iso()
        tds_docs = []
        for a in receipt["allocations"]:
            inv = await self.db.invoices.find_one({"id": a["invoice_id"]}, {"_id": 0})
            if not inv:
                continue
            received = money(D(inv.get("received_amount") or inv.get("disbursed_amount")) + sign * D(a["amount"]))
            actual_tds = money(D(inv.get("actual_tds")) + sign * D(a["income_tax_tds"]))
            gst_tds = money(D(inv.get("actual_gst_tds")) + sign * D(a["gst_tds"]))
            other = money(D(inv.get("other_deductions")) + sign * D(a["other_deductions"]))
            upd = {"received_amount": received, "disbursed_amount": received,
                   "actual_tds": actual_tds, "actual_gst_tds": gst_tds, "other_deductions": other,
                   "payment_date": receipt["payment_date"] if sign > 0 else inv.get("payment_date"),
                   "payment_reference": receipt.get("utr") if sign > 0 else inv.get("payment_reference"),
                   "updated_at": now}
            probe = {**inv, **upd}
            out = invoice_outstanding(probe)
            upd["outstanding_amount"] = out
            upd["payment_status"] = ("fully_paid" if out <= 0.01 else
                                     ("partially_paid" if received > 0 else "unpaid"))
            stages = inv.get("stages") or {}
            if sign > 0 and out <= 0.01:
                stages = {**stages, "disbursed": {"timestamp": now, "remarks": receipt.get("remarks"),
                                                  "completed_by_id": user.get("id"),
                                                  "completed_by_name": user.get("name") or user.get("email"),
                                                  "completed": True}}
                upd["stages"] = stages
            await self.db.invoices.update_one({"id": inv["id"]}, {"$set": upd})
            if sign > 0 and (a["income_tax_tds"] or a["gst_tds"]):
                tds_docs.append({
                    "id": str(uuid.uuid4()), "invoice_id": inv["id"], "invoice_no": inv.get("invoice_no"),
                    "receipt_id": receipt["id"], "receipt_no": receipt["receipt_no"],
                    "company_id": inv.get("tsp_company_id"), "fy": inv.get("financial_year"),
                    "quarter": _quarter_of(receipt["payment_date"]),
                    "center_id": inv.get("center_id"), "project_id": inv.get("project_id"),
                    "work_order_id": inv.get("work_order_id"),
                    "department": receipt.get("department_name") or inv.get("department_name"),
                    "deductor_tan": receipt.get("deductor_tan") or "",
                    "expected_tds": money(inv.get("expected_tds")),
                    "actual_tds": money(a["income_tax_tds"]), "gst_tds": money(a["gst_tds"]),
                    "difference": money(D(inv.get("expected_tds")) - D(a["income_tax_tds"])),
                    "form_16a_received": False, "form_26as_status": "pending",
                    "payment_date": receipt["payment_date"], "created_at": now,
                    "created_by": user.get("id"),
                })
            await self._touch_ledger_paid(inv, a, sign)
        if tds_docs:
            await self.db.tds_receivable.insert_many(tds_docs)
        if sign < 0:
            await self.db.tds_receivable.delete_many({"receipt_id": receipt["id"]})

    async def _touch_ledger_paid(self, inv: dict, alloc: dict, sign: int) -> None:
        """Spread a receipt across the invoice's candidates so recovery knows
        whether a candidate's 1st milestone has actually been received."""
        allocs = inv.get("candidate_allocations") or []
        gross = D(inv.get("gross_payment"))
        if not allocs or gross <= 0:
            return
        key = {"1st": "m1", "2nd": "m2", "3rd": "m3"}.get(inv.get("milestone_type") or "", None)
        if not key:
            return
        share = (D(alloc["amount"]) + D(alloc["income_tax_tds"])) / gross
        ops = []
        for ln in allocs:
            train = next((p["amount"] for p in ln.get("parts") or [] if p["component"] == "training"), 0)
            if not train:
                continue
            ops.append(UpdateOne({"candidate_id": ln["candidate_id"], "work_order_id": inv.get("work_order_id")},
                                 {"$inc": {f"{key}_paid_alloc": money(sign * D(train) * share)}}))
        if ops:
            await self.db.candidate_billing_ledger.bulk_write(ops, ordered=False)

    async def _post_income_txn(self, receipt: dict, user: dict) -> Optional[str]:
        """One income transaction per bank receipt — never per allocation."""
        ctx = await self.core.d["derive_context"](receipt.get("center_id"))
        txn = {
            "id": str(uuid.uuid4()), "type": "income", "amount": money(receipt["amount"]),
            "date": receipt["payment_date"],
            "description": f"Income receipt {receipt['receipt_no']} · "
                           + ", ".join(a["invoice_no"] or "" for a in receipt["allocations"][:4]),
            "company_id": receipt.get("company_id") or ctx.get("company_id"),
            "partner_id": ctx.get("partner_id"), "center_id": receipt.get("center_id"),
            "project_id": receipt.get("project_id"), "work_order_id": receipt.get("work_order_id"),
            "items": [], "attachments": receipt.get("attachments") or [],
            "source": "income_billing", "income_receipt_id": receipt["id"],
            "category": "Training Income", "bank_account_id": receipt.get("bank_account_id"),
            "transaction_ref": receipt.get("utr"), "remarks": receipt.get("remarks"),
            "financial_year": receipt.get("fy"),
            "created_by": user["id"], "created_at": now_iso(),
            "status": "approved", "approved_by": user["id"], "approved_at": now_iso(),
            "rejected_reason": None,
        }
        existing = await self.db.transactions.find_one({"income_receipt_id": receipt["id"]}, {"_id": 0, "id": 1})
        if existing:
            return existing["id"]
        await self.core.d["txn_insert_one"](txn)
        return txn["id"]

    async def reverse(self, rid: str, user: dict, reason: str) -> dict:
        r = await self.db.income_receipts.find_one({"id": rid}, {"_id": 0})
        if not r:
            raise HTTPException(404, "Receipt not found")
        await self.core.assert_center(user, r.get("center_id"))
        if r.get("status") == "reversed":
            raise HTTPException(400, "Receipt is already reversed")
        if not (reason or "").strip():
            raise HTTPException(400, "A reversal reason is mandatory")
        await self._apply_allocations(r, user, sign=-1)
        now = now_iso()
        await self.db.income_receipts.update_one({"id": rid}, {"$set": {
            "status": "reversed", "reversed_at": now, "reversed_by": user["id"],
            "reversed_by_name": user.get("name") or user.get("email"), "reversal_reason": reason}})
        if r.get("txn_id"):
            await self.db.transactions.update_one({"id": r["txn_id"]}, {"$set": {
                "status": "rejected", "rejected_reason": f"Receipt reversed: {reason}",
                "reversed_at": now}})
        await self.core.audit(user, "reverse", "income_receipt", rid, before=r, reason=reason)
        return await self.db.income_receipts.find_one({"id": rid}, {"_id": 0})


def _quarter_of(d: str) -> str:
    try:
        m = int(str(d)[5:7])
    except (TypeError, ValueError):
        return ""
    return {1: "Q4", 2: "Q4", 3: "Q4", 4: "Q1", 5: "Q1", 6: "Q1",
            7: "Q2", 8: "Q2", 9: "Q2", 10: "Q3", 11: "Q3", 12: "Q3"}.get(m, "")
