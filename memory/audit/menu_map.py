"""Menu map with module + category context (read-only)."""
import json
import re

SRC = "/app/frontend/src/erp/registry.js"
txt = open(SRC).read()
lines = txt.splitlines()

module, category = None, None
rows = []
for i, ln in enumerate(lines, 1):
    m = re.search(r'key:\s*"(\w+)",\s*label:\s*"([^"]+)",\s*hi:', ln)
    if m:
        module = m.group(2)
        category = None
        continue
    m = re.search(r'\{\s*key:\s*"([\w-]+)",\s*label:\s*"([^"]+)",\s*icon:\s*\w+,\s*items:', ln)
    if m:
        category = m.group(2)
        continue
    m = re.search(r'id:\s*"([\w-]+)",\s*label:\s*"([^"]+)",\s*to:\s*"([^"]+)"', ln)
    if m:
        rows.append({"module": module, "category": category, "id": m.group(1),
                     "label": m.group(2), "to": m.group(3), "line": i})
        continue
    m = re.search(r'planned\("([\w-]+)",\s*"([^"]+)"', ln)
    if m:
        rows.append({"module": module, "category": category, "id": m.group(1),
                     "label": m.group(2), "to": "(planned)", "line": i})
        continue
    m = re.search(r'co\("([\w-]+)",\s*"([^"]+)",\s*"([^"]+)"', ln)
    if m:
        rows.append({"module": module, "category": category, "id": m.group(1),
                     "label": m.group(2), "to": f"/center/{m.group(3)}", "line": i})
        continue
    m = re.search(r'approvals\("([\w-]+)",\s*"([^"]+)"\)', ln)
    if m:
        rows.append({"module": module, "category": category, "id": m.group(1),
                     "label": m.group(2), "to": "/pending-approvals", "line": i})

json.dump(rows, open("/app/memory/audit/menu_map.json", "w"), indent=1)
print(f"{'MODULE':<20}{'CATEGORY':<28}{'ID':<18}{'LABEL':<40}TO")
for r in rows:
    print(f"{str(r['module'])[:19]:<20}{str(r['category'])[:27]:<28}{r['id']:<18}{r['label'][:39]:<40}{r['to']}")
print("total menu entries:", len(rows))
