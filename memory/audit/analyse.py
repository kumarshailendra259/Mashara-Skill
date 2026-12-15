"""Duplicate-signal analysis over the read-only inventories (no code changes)."""
import json
import re
from collections import defaultdict
from difflib import SequenceMatcher

OUT = "/app/memory/audit"
eps = json.load(open(f"{OUT}/backend_inventory.json"))
fe = json.load(open(f"{OUT}/frontend_inventory.json"))

PARAM = re.compile(r"\{[^}]+\}")
PREFIX = {
 "server.py": "/api", "center_ops.py": "/api", "center_ops_actions.py": "/api/center-ops",
 "txn_mapping.py": "/api/transactions", "erp_modules.py": "/api/erp",
 "portal_sync/router.py": "/api/portal-sync", "docstudio/router.py": "/api/docstudio",
 "income/router.py": "/api/income", "inoutreport/router.py": "/api/inout",
 "tenancy/router.py": "/api", "portal_import/router.py": "/api/portal-import",
 "hrms/settings.py": "/api/hrms", "hrms/appraisal.py": "/api/hrms", "hrms/letters.py": "/api/hrms",
 "hrms/org.py": "/api/hrms", "hrms/reporting.py": "/api/hrms", "hrms/settlement.py": "/api/hrms",
 "hrms/exits.py": "/api/hrms",
}


def full(e):
    return PREFIX.get(e["file"], "/api") + e["path"]


def norm(p):
    return PARAM.sub("{id}", p).rstrip("/")


print("=" * 70)
print("A. BACKEND: same method+path registered more than once")
print("=" * 70)
seen = defaultdict(list)
for e in eps:
    seen[(e["method"], norm(full(e)))].append(e)
for k, v in sorted(seen.items()):
    if len(v) > 1:
        print(f"{k[0]} {k[1]}")
        for e in v:
            print(f"    {e['file']}:{e['line']} {e['handler']} (router={e['router']})")

print()
print("=" * 70)
print("B. BACKEND: handlers sharing the same collection signature (>=1 coll) and")
print("   a similar path stem — functional-duplicate candidates")
print("=" * 70)
sig = defaultdict(list)
for e in eps:
    colls = tuple(c for c in e["collections"] if not c.startswith("_"))
    if colls:
        sig[(e["method"], colls)].append(e)
pairs = []
for (method, colls), group in sig.items():
    if len(group) < 2:
        continue
    for i in range(len(group)):
        for j in range(i + 1, len(group)):
            a, b = group[i], group[j]
            if norm(full(a)) == norm(full(b)):
                continue
            ratio = SequenceMatcher(None, norm(a["path"]), norm(b["path"])).ratio()
            if ratio > 0.55 or a["handler"].split("_")[0] == b["handler"].split("_")[0]:
                pairs.append((round(ratio, 2), method, colls, a, b))
for ratio, method, colls, a, b in sorted(pairs, key=lambda x: -x[0])[:60]:
    print(f"[{ratio}] {method} {full(a)} ({a['file']}:{a['line']} {a['handler']})")
    print(f"      vs {method} {full(b)} ({b['file']}:{b['line']} {b['handler']})  colls={list(colls)[:5]}")

print()
print("=" * 70)
print("C. FRONTEND: routes rendering the same component")
print("=" * 70)
bycomp = defaultdict(list)
for r in fe["routes"]:
    bycomp[r["component"]].append(r["path"])
for c, paths in sorted(bycomp.items(), key=lambda kv: str(kv[0])):
    if len(paths) > 1:
        print(f"{c}: {paths}")

print()
print("=" * 70)
print("D. MENU: items pointing at the same destination")
print("=" * 70)
byto = defaultdict(list)
for it in fe["menu_items"]:
    byto[it["to"]].append(it)
for to, group in sorted(byto.items()):
    if len(group) > 1:
        print(f"{to}: " + ", ".join(f"{g['id']}({g['label']})" for g in group))
print("-- same base path, different tab --")
bybase = defaultdict(list)
for it in fe["menu_items"]:
    bybase[it["to"].split("?")[0]].append(it)
for base, group in sorted(bybase.items()):
    if len(group) > 1:
        print(f"{base}: " + ", ".join(f"{g['id']}:{g['to'].split('?')[-1]}" for g in group))

print()
print("=" * 70)
print("E. MENU: labels that look alike across modules")
print("=" * 70)
items = fe["menu_items"]
for i in range(len(items)):
    for j in range(i + 1, len(items)):
        a, b = items[i], items[j]
        if a["to"] == b["to"]:
            continue
        r = SequenceMatcher(None, a["label"].lower(), b["label"].lower()).ratio()
        if r > 0.72:
            print(f"[{r:.2f}] {a['label']} -> {a['to']}   ||   {b['label']} -> {b['to']}")

print()
print("=" * 70)
print("F. COLLECTIONS touched by the most endpoints (shared-core signal)")
print("=" * 70)
use = defaultdict(set)
for e in eps:
    for c in e["collections"]:
        use[c].add(f"{e['file']}:{e['handler']}")
for c, u in sorted(use.items(), key=lambda kv: -len(kv[1]))[:25]:
    print(f"{len(u):4d}  {c}")
json.dump({c: sorted(u) for c, u in use.items()}, open(f"{OUT}/collection_usage.json", "w"), indent=1)
