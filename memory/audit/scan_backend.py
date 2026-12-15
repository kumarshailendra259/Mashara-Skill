"""Read-only inventory of the Mashara ERP backend: endpoints, handlers, collections.

Writes /app/memory/audit/backend_inventory.json — no application code is touched.
"""
import ast
import json
import os
import re

BACKEND = "/app/backend"
OUT = "/app/memory/audit"
os.makedirs(OUT, exist_ok=True)

ROUTER_PREFIX = {}  # variable name -> prefix guess


def collections_in(src: str):
    return sorted(set(re.findall(r"\bdb\.([a-zA-Z_][a-zA-Z0-9_]*)", src)))


def scan_file(path):
    src = open(path).read()
    tree = ast.parse(src)
    lines = src.splitlines()
    out = []

    class V(ast.NodeVisitor):
        def visit_FunctionDef(self, node):
            self._fn(node)

        def visit_AsyncFunctionDef(self, node):
            self._fn(node)

        def _fn(self, node):
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call):
                    continue
                f = dec.func
                if not isinstance(f, ast.Attribute) or f.attr not in (
                        "get", "post", "put", "delete", "patch"):
                    continue
                router = f.value.id if isinstance(f.value, ast.Name) else (
                    getattr(f.value, "attr", "?"))
                if not dec.args or not isinstance(dec.args[0], ast.Constant):
                    continue
                body = "\n".join(lines[node.lineno - 1:node.end_lineno])
                out.append({
                    "file": os.path.relpath(path, BACKEND),
                    "router": router,
                    "method": f.attr.upper(),
                    "path": dec.args[0].value,
                    "handler": node.name,
                    "line": node.lineno,
                    "lines": node.end_lineno - node.lineno + 1,
                    "collections": collections_in(body),
                    "role_hints": sorted(set(re.findall(
                        r"require_roles\(user,\s*([A-Za-z_|\s{}\"',]+?)\)", body)
                        + re.findall(r"_require_role\(user,\s*(\[[^\]]*\])", body))),
                    "doc": (ast.get_docstring(node) or "").split("\n")[0],
                })
            self.generic_visit(node)

    V().visit(tree)
    return out


endpoints = []
for root, _, files in os.walk(BACKEND):
    if "__pycache__" in root or "/venv" in root:
        continue
    for fn in files:
        if fn.endswith(".py"):
            try:
                endpoints.extend(scan_file(os.path.join(root, fn)))
            except SyntaxError as e:
                print("skip", fn, e)

json.dump(endpoints, open(f"{OUT}/backend_inventory.json", "w"), indent=1)
print("endpoints:", len(endpoints))
by_file = {}
for e in endpoints:
    by_file[e["file"]] = by_file.get(e["file"], 0) + 1
print(json.dumps(by_file, indent=1))
