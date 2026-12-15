"""Read-only inventory of the Mashara ERP frontend: routes, menu items, pages."""
import json
import os
import re

SRC = "/app/frontend/src"
OUT = "/app/memory/audit"
os.makedirs(OUT, exist_ok=True)

app = open(f"{SRC}/App.js").read()
lazy = dict(re.findall(r'const (\w+) = lazy\(\(\) => import\("@/([^"]+)"\)\)', app))
routes = []
for path, element in re.findall(r'<Route path="([^"]+)"[^>]*element=\{(.*?)\}\s*/>', app, re.S):
    comps = re.findall(r"<(\w+)\s*/>", element)
    page = next((c for c in comps if c in lazy or c[0].isupper()), None)
    routes.append({"path": path, "component": page, "file": lazy.get(page, "")})

reg = open(f"{SRC}/erp/registry.js").read()
items = []
for m in re.finditer(r'\{\s*id:\s*"([^"]+)",\s*label:\s*"([^"]+)",\s*to:\s*"([^"]+)"([^}]*)\}', reg):
    iid, label, to, rest = m.groups()
    items.append({"id": iid, "label": label, "to": to,
                  "roles": re.search(r"roles:\s*([\w.\[\]\"', ]+)", rest).group(1).strip()
                  if "roles:" in rest else "",
                  "gm": re.search(r'gm:\s*"([^"]+)"', rest).group(1) if "gm:" in rest else "",
                  "sm": re.search(r'sm:\s*"([^"]+)"', rest).group(1) if "sm:" in rest else ""})
planned = re.findall(r'planned\("([^"]+)",\s*"([^"]+)"[^)]*\)', reg)
modules = re.findall(r'key:\s*"([a-z_]+)",\s*label:\s*"([^"]+)",\s*hi:', reg)
categories = re.findall(r'\{\s*key:\s*"([\w-]+)",\s*label:\s*"([^"]+)",\s*icon:\s*\w+,\s*items:', reg)
co_items = re.findall(r'co\("([^"]+)",\s*"([^"]+)",\s*"([^"]+)"', reg)

sidebar_files = [f for f in os.listdir(f"{SRC}/components") if "idebar" in f or "Nav" in f]

pages = []
for root, _, files in os.walk(f"{SRC}/pages"):
    for fn in files:
        if fn.endswith((".jsx", ".js")):
            p = os.path.join(root, fn)
            pages.append({"file": os.path.relpath(p, SRC), "lines": sum(1 for _ in open(p))})

data = {"routes": routes, "menu_items": items, "planned": planned, "modules": modules,
        "categories": categories, "center_ops_items": co_items, "pages": pages,
        "sidebar_files": sidebar_files}
json.dump(data, open(f"{OUT}/frontend_inventory.json", "w"), indent=1)
print("routes:", len(routes), "| menu items:", len(items), "| planned:", len(planned),
      "| modules:", len(modules), "| categories:", len(categories),
      "| center-ops items:", len(co_items), "| page files:", len(pages))
print("modules:", modules)
