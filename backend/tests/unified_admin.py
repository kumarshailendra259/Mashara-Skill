"""Unified Super Admin / Company Admin architecture — end-to-end check.

Creates a throwaway company + Company Admin, then proves:
  * identical operational surface (permissions, finance, org, HR, RBAC)
  * automatic company mapping on every record the Company Admin creates
  * strict isolation (no other company's records, lists or entities)
  * Super-Admin-exclusive surfaces stay closed (companies, company admins,
    tenant console, platform settings)
Run:  python3 backend/tests/unified_admin.py
"""
import sys
import uuid

import requests

API = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env")
       if l.startswith("REACT_APP_BACKEND_URL")][0] + "/api"
TAG = uuid.uuid4().hex[:6]
PASS = "CaUnified@2026"
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond), extra))
    print(f"{'PASS' if cond else 'FAIL'}  {name}  {extra}")


def sess(email, password):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=60)
    r.raise_for_status()
    s.headers["X-CSRF-Token"] = s.cookies.get("csrf_token")
    return s


def main():
    sa = sess("admin@finance.app", "Admin@123")

    # --- a throwaway company + its Company Admin --------------------------
    comp = sa.post(f"{API}/entities/company", json={"name": f"ZZUNI_{TAG} Pvt Ltd"}, timeout=60).json()
    other = sa.post(f"{API}/entities/company", json={"name": f"ZZOTHER_{TAG} Pvt Ltd"}, timeout=60).json()
    email = f"zzuni.ca.{TAG}@finance.app"
    created = sa.post(f"{API}/company-admins", timeout=60, json={
        "company_id": comp["id"], "name": "Unified Test Admin", "email": email, "send_invite": True,
    })
    check("Super Admin creates Company Admin", created.status_code == 201, str(created.status_code))
    token = created.json()["invite_link"].rsplit("/", 1)[-1]
    acc = sa.post(f"{API}/auth/invite/accept", json={"token": token, "password": PASS}, timeout=60)
    check("Invitation accepted (password set)", acc.status_code == 200, str(acc.status_code))

    ca = sess(email, PASS)

    # --- 1. identical operational surface ---------------------------------
    perms = ca.get(f"{API}/auth/me/permissions", timeout=60).json()
    check("Company Admin has full menu permissions", perms.get("is_admin") is True
          and all(v.get("view") for v in perms["permissions"].values()))
    for label, path in [
        ("finance dashboard", "/dashboard/summary"), ("transactions", "/transactions"),
        ("reports", "/reports/work-order-pnl"), ("staff", "/staff"), ("users", "/auth/users"),
        ("centers", "/entities/center"), ("projects", "/entities/project"),
        ("vendors", "/vendors"), ("candidates", "/candidates"), ("work orders", "/work-orders"),
        ("batches", "/batches"), ("approvals", "/approvals/pending"), ("roles", "/rbac/roles"),
        ("course master", "/job-role-master"), ("invoices", "/invoices"), ("advances", "/advance-requests"),
        ("settlement", "/dashboard/settlement"), ("notifications", "/notifications"),
    ]:
        r = ca.get(f"{API}{path}", timeout=90)
        check(f"Company Admin can open {label}", r.status_code == 200, f"{path} → {r.status_code}")

    # --- 2. Super-Admin-exclusive surfaces --------------------------------
    for label, method, path, body in [
        ("tenant console", "get", "/companies-admin/list", None),
        ("company admin list", "get", "/company-admins", None),
        ("tenancy console", "get", "/tenancy/analyze", None),
        ("platform subscriptions", "get", "/subscription/admin/subscriptions", None),
        ("create a company", "post", "/entities/company", {"name": f"HACK_{TAG}"}),
        ("create another admin", "post", "/company-admins",
         {"company_id": other["id"], "name": "Hack Admin", "email": f"hack.{TAG}@x.com"}),
        ("edit another company", "put", f"/entities/company/{other['id']}", {"name": "HACKED"}),
        ("delete a company", "delete", f"/entities/company/{comp['id']}", None),
    ]:
        r = getattr(ca, method)(f"{API}{path}", timeout=60, **({"json": body} if body else {}))
        check(f"Company Admin blocked: {label}", r.status_code == 403, f"{path} → {r.status_code}")

    # --- 3. automatic company mapping -------------------------------------
    partner = ca.post(f"{API}/entities/partner", json={"name": f"ZZUNI_{TAG} Partner"}, timeout=60).json()
    project = ca.post(f"{API}/entities/project", json={"name": f"ZZUNI_{TAG} Project"}, timeout=60).json()
    check("Partner auto-mapped to own company", partner.get("company_id") == comp["id"], str(partner.get("company_id")))
    check("Project auto-mapped to own company", project.get("company_id") == comp["id"], str(project.get("company_id")))

    stolen = ca.post(f"{API}/entities/center", timeout=60, json={
        "name": f"ZZUNI_{TAG} Stolen Centre",
        "mappings": [{"partner_id": partner["id"], "project_id": project["id"], "company_id": other["id"]}]})
    check("Centre cannot be created for another company", stolen.status_code == 403, str(stolen.status_code))

    centre = ca.post(f"{API}/entities/center", timeout=60, json={
        "name": f"ZZUNI_{TAG} Centre",
        "mappings": [{"partner_id": partner["id"], "project_id": project["id"], "company_id": comp["id"]}]})
    check("Centre created inside own company", centre.status_code == 200, str(centre.status_code))
    centre_doc = centre.json() if centre.status_code == 200 else {}
    check("Centre carries own company_id", centre_doc.get("company_id") == comp["id"])

    # --- 4. strict isolation on lists + records ---------------------------
    comps = ca.get(f"{API}/entities/company", timeout=60).json()
    check("Company list shows only own company",
          [c["id"] for c in comps] == [comp["id"]], f"{len(comps)} row(s)")
    centres = ca.get(f"{API}/entities/center", timeout=60).json()
    check("Centre list stays inside the company",
          all(c.get("company_id") == comp["id"] or any((m or {}).get("company_id") == comp["id"]
              for m in (c.get("mappings") or [])) for c in centres), f"{len(centres)} row(s)")

    # a record of another company must be unreachable by id
    sa_centres = [c for c in sa.get(f"{API}/entities/center", timeout=90).json()
                  if c.get("company_id") and c["company_id"] not in (comp["id"], other["id"])]
    if sa_centres:
        foreign = sa_centres[0]
        r = ca.put(f"{API}/entities/center/{foreign['id']}", json={"name": "HACKED"}, timeout=60)
        check("Another company's centre cannot be edited", r.status_code == 403, str(r.status_code))
        r = ca.delete(f"{API}/entities/center/{foreign['id']}", timeout=60)
        check("Another company's centre cannot be deleted", r.status_code == 403, str(r.status_code))

    # --- 5. subordinate role + user management ----------------------------
    sub = ca.post(f"{API}/auth/users", timeout=60, json={
        "email": f"zzuni.hr.{TAG}@finance.app", "password": "SubUser@2026", "name": "Sub HR",
        "role": "hr"})
    check("Company Admin creates a subordinate user", sub.status_code == 200, str(sub.status_code))
    if sub.status_code == 200:
        check("Subordinate user inherits the company", sub.json().get("company_id") == comp["id"])
    esc = ca.post(f"{API}/auth/users", timeout=60, json={
        "email": f"zzuni.sa.{TAG}@finance.app", "password": "SubUser@2026", "name": "Hack SA",
        "role": "admin"})
    check("Company Admin cannot create a Super Admin", esc.status_code == 403, str(esc.status_code))
    roles = ca.get(f"{API}/rbac/roles", timeout=60).json()
    check("Administrator roles hidden from role manager",
          not any(r["key"] in ("admin", "super_admin", "company_admin") for r in roles),
          ",".join(r["key"] for r in roles))
    saved = ca.put(f"{API}/rbac/permissions/hr", timeout=60, json={"permissions": [
        {"menu_id": "hr.payroll", "can_view": True, "can_create": False, "can_edit": False,
         "can_delete": False, "can_approve": False, "can_export": False, "can_print": False}]})
    check("Company Admin configures a subordinate role", saved.status_code == 200, str(saved.status_code))
    blocked = ca.put(f"{API}/rbac/permissions/company_admin", timeout=60, json={"permissions": []})
    check("Company Admin cannot restrict administrators", blocked.status_code in (400, 403, 404), str(blocked.status_code))

    # --- 6. Super Admin regression ----------------------------------------
    r = sa.get(f"{API}/companies-admin/list", timeout=90)
    check("Super Admin still owns the tenant console", r.status_code == 200, str(r.status_code))
    all_comps = sa.get(f"{API}/entities/company", timeout=90).json()
    check("Super Admin still sees every company", len(all_comps) > 2, f"{len(all_comps)} companies")
    perms_sa = sa.get(f"{API}/auth/me/permissions", timeout=60).json()
    check("Super Admin unchanged", perms_sa.get("is_admin") is True)

    # --- cleanup -----------------------------------------------------------
    for path in [f"/entities/center/{centre_doc.get('id')}" if centre_doc.get("id") else None,
                 f"/entities/partner/{partner['id']}", f"/entities/project/{project['id']}",
                 f"/entities/company/{comp['id']}", f"/entities/company/{other['id']}"]:
        if path:
            sa.delete(f"{API}{path}", timeout=60)
    sa.post(f"{API}/rbac/permissions/hr/reset", timeout=60)
    print("\nCLEANUP: test users left for inspection:", email, f"zzuni.hr.{TAG}@finance.app")

    failed = [n for n, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    if failed:
        print("FAILED:", *failed, sep="\n  - ")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
