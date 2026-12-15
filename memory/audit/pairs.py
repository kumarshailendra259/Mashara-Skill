"""Evidence metrics for the duplicate pairs (read-only)."""
import json

eps = json.load(open("/app/memory/audit/backend_inventory.json"))


def group(pred):
    return [e for e in eps if pred(e)]


def colls(group_):
    s = set()
    for e in group_:
        s.update(c for c in e["collections"] if not c.startswith("_"))
    return s


def jaccard(a, b):
    return round(100 * len(a & b) / max(1, len(a | b)))


PAIRS = {
    "Centers master: /entities/center  vs  /centers (+set-access)": (
        lambda e: e["path"].startswith("/entities/") and e["file"] == "server.py",
        lambda e: e["path"].startswith("/centers") and e["file"] == "server.py"),
    "Invoices: /api/invoices  vs  /api/income/invoices": (
        lambda e: e["path"].startswith("/invoices") and e["file"] == "server.py",
        lambda e: e["path"].startswith("/invoices") and e["file"] == "income/router.py"),
    "Milestone billing: /batch-payments + /batches/*milestone*  vs  /api/income/*": (
        lambda e: e["path"].startswith("/batch-payments") or "milestone" in e["path"],
        lambda e: e["file"] == "income/router.py"),
    "Templates: offer-letter  vs  hrms letter-templates": (
        lambda e: "offer-letter" in e["path"],
        lambda e: "letter" in e["path"] and e["file"].startswith("hrms/")),
    "Templates: salary-slip  vs  mess-bill  (both server.py)": (
        lambda e: "salary-slip-templates" in e["path"],
        lambda e: "mess-bill-templates" in e["path"]),
    "Portal: portal-sync  vs  portal-import": (
        lambda e: e["file"] == "portal_sync/router.py",
        lambda e: e["file"] == "portal_import/router.py"),
    "Stock: /stock + /items  vs  /mess/*": (
        lambda e: e["path"].startswith("/stock") or e["path"].startswith("/items"),
        lambda e: e["path"].startswith("/mess")),
    "Staff money: /staff-payments + financial-history  vs  /payroll*": (
        lambda e: "staff-payments" in e["path"] or "financial-history" in e["path"],
        lambda e: e["path"].startswith("/payroll")),
    "Audit: /audit-log + /login-history  vs  module audit endpoints": (
        lambda e: "audit" in e["path"] and e["file"] == "server.py",
        lambda e: "audit" in e["path"] and e["file"] != "server.py"),
}

for title, (pa, pb) in PAIRS.items():
    A, B = group(pa), group(pb)
    ca, cb = colls(A), colls(B)
    print(f"\n### {title}")
    print(f"  A: {len(A)} endpoints, collections={sorted(ca)}")
    print(f"  B: {len(B)} endpoints, collections={sorted(cb)}")
    print(f"  shared collections: {sorted(ca & cb)}")
    print(f"  collection overlap (Jaccard): {jaccard(ca, cb)}%")
