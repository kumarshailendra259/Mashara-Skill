# Cleanup of QA_INCOME data created for /income frontend testing (deletes only by exact ids)
import json, sys, requests
from pymongo import MongoClient

exec(open("/tmp/qa_api.py").read())
DRY = "--run" not in sys.argv
bids = [ids["batch_id"], ids["legacy_id"]]
wo = ids["wo_id"]
drafts = []
for b in bids:
    drafts += s.get(f"{API}/income/drafts", params={"batch_id": b}).json()["rows"]
inv_ids = [d["invoice_id"] for d in drafts if d.get("invoice_id")]
rcpts = [r for r in s.get(f"{API}/income/receipts").json().get("rows", [])
         if any(a.get("invoice_id") in inv_ids for a in r.get("allocations", []))]
print("drafts", [(d["id"][:8], d["status"]) for d in drafts], "invoices", inv_ids, "receipts", [r["receipt_no"] for r in rcpts])
if DRY:
    sys.exit(0)
for r in rcpts:
    print("reverse", s.post(f"{API}/income/receipts/{r['id']}/reverse", json={"reason": "QA_INCOME cleanup"}).status_code)
for i in inv_ids:
    print("cancel", s.post(f"{API}/income/invoices/{i}/cancel", json={"reason": "QA_INCOME cleanup"}).status_code)
for d in drafts:
    if d["status"] == "submitted":
        print("reject", s.post(f"{API}/approvals/act", json={"request_type": "income_invoice", "request_id": d["id"],
                                                          "action": "reject", "remarks": "QA_INCOME cleanup"}).status_code)
    print("del draft", s.delete(f"{API}/income/drafts/{d['id']}").status_code)
for b in bids:
    print("del batch", s.delete(f"{API}/batches/{b}").status_code)
print("del wo", s.delete(f"{API}/work-orders/{wo}").status_code)

env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
cl = MongoClient(env["MONGO_URL"].strip('"')); db = cl[env["DB_NAME"].strip('"')]
rec_ids = [r["id"] for r in rcpts]; rec_nos = [r["receipt_no"] for r in rcpts]
draft_ids = [d["id"] for d in drafts]
for coll in ("invoices", "billing_drafts", "candidate_billing_ledger", "candidate_billing_claims", "manday_claims",
             "manday_verifications", "recovery_ledger", "income_migration", "batch_payments", "batch_candidates",
             "candidates", "attendance", "batches"):
    r = db[coll].delete_many({"batch_id": {"$in": bids}}); print(coll, r.deleted_count)
for coll in ("wo_billing_policies", "wo_billing_policy_versions"):
    print(coll, db[coll].delete_many({"work_order_id": wo}).deleted_count)
print("receipts", db.income_receipts.delete_many({"id": {"$in": rec_ids}}).deleted_count)
print("wo doc", db.work_orders.delete_many({"id": wo}).deleted_count, "batch docs", db.batches.delete_many({"id": {"$in": bids}}).deleted_count)
print("tds", db.tds_receivable.delete_many({"invoice_id": {"$in": inv_ids}}).deleted_count)
print("txn", db.transactions.delete_many({"work_order_id": wo}).deleted_count)
print("import logs", db.candidate_import_logs.delete_many({"batch_id": {"$in": bids}}).deleted_count)
for c in db.list_collection_names():
    n = db[c].count_documents({"$or": [{"batch_id": {"$in": bids}}, {"work_order_id": wo}]})
    if n: print("LEFTOVER", c, n)
all_ids = bids + [wo] + inv_ids + rec_ids + draft_ids + [ids.get("bp_id")]
print("audit", db.income_audit.delete_many({"record_id": {"$in": all_ids}}).deleted_count)
print("approval_history", db.approval_history.delete_many({"request_id": {"$in": draft_ids}}).deleted_count if "approval_history" in db.list_collection_names() else "n/a")
cl.close()
