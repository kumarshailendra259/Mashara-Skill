# Mashara ERP — Unified Super Admin / Company Admin Audit
Date: 11 Dec 2026

## Principle implemented
One codebase, one dashboard, one module registry. `company_admin` is granted the same
operational authority as `admin`, but every read/write is confined to its own `company_id`
and all centres of that company. No duplicate routes, pages or business logic were created.

## Module-wise status

| Module | Company Admin | Super Admin | Isolation enforced by |
|---|---|---|---|
| ERP Home / Dashboards | Full (same UI) | Full, global | `_scoped_center_ids`, company KPI queries |
| Center Management pages (work orders, batches, attendance, candidates, milestones, SIDH) | Full | Full | `center_ops.is_role` + `scoped_center_ids` (scope: 2 centres for test CA) |
| Batch Management / Batches | Full | Full | `_apply_company_read` on list + centre scope |
| Payments / Payment Vouchers | Full | Full | `_apply_company_read` |
| Quotations | Full | Full | `_quotation_query` company filter |
| Work Orders | Full | Full | `_wo_center_filter` company branch |
| Vendors | Full | Full | `_vendor_scope_visible` company check |
| Offer Letters | Full | Full | `_apply_company_read` |
| Stock | Full | Full | `_apply_company_read` |
| Transactions / Income / Expense | Full | Full | `_txn_scope_for_user`, `income/filters` company scope |
| Payroll | Full | Full | role set + `_scoped_center_ids` |
| Attendance | Full | Full | pre-existing centre scope (tests pass) |
| Approvals (pending list + act) | Full, company only | Full, global | admin-level bypass + company post-filter + `_user_can_act_on_request` company check |
| Entity Mapping (+ options, audit) | Own company centres only | Global | `_apply_company_read(…, "id")`, option lists scoped |
| Assets / Asset transfers / Employee transfers / Approval chains / Bank transactions | Full | Full | `_apply_company_read` |
| Reports & MIS | Company data | Global | report scope helpers |
| Users & Access (subordinate users, company roles) | Create/manage non-admin users; company-scoped role matrix | Global | `PROTECTED_ROLE_KEYS`, company row in `role_menu_permissions` |
| Audit Logs | Company rows | Global | company filter |
| Company Master / Tenant Companies / Company Admin Management | **Denied** | Exclusive | `global_exclusive_guard`, nav `superOnly`, `requireSuper` routes |
| Global settings / subscriptions / integrations / security / company switching | **Denied** | Exclusive | same as above |

## Permission differences (only these)
1. Company creation & company master — Super Admin only.
2. Company Admin creation/edit/restriction — Super Admin only (a CA cannot touch any
   `admin`, `super_admin` or `company_admin` record; `PATCH /auth/users/{id}` returns 403).
3. Platform settings, subscription administration, global integrations, global security.
4. Cross-company switching and consolidated cross-company data.
5. Global role matrix (a CA edits only its own company's row).

## Mapping validation
- Every write path reachable by a Company Admin stamps `company_id` from the session
  (`tenancy/scope.py` + `_company_scope_write`); centres, projects, batches, payments,
  vouchers, quotations, work orders, users and roles verified.
- Records with neither `company_id` nor an in-scope centre are **hidden fail-closed** from
  Company Admins and remain in the Super Admin review/backfill queue.

## Security test results (11 Dec 2026)
- `backend/tests/unified_admin.py` — **47/47 passed** (CA invite → login → full menu →
  operational endpoints → subordinate users/roles → scoped data → global exclusions).
- `backend/tests/test_unified_admin_supplement.py` — **21/21 passed** (leak regressions).
- `backend/tests/test_attendance_security.py` — **2/2 passed**.
- Cross-company leak sweep: batches 358→5, payments 39→7, quotations 58→3,
  entity-mappings 213→2, income filters 72 companies→1, stock 45→0. The residual rows
  carry the CA's own `company_id` (legacy test rows pointing at a foreign centre).
- Super Admin verified unchanged: global counts intact on every patched endpoint.

## Unresolved / out of scope
- Legacy records with no `company_id` are invisible to Company Admins until backfilled.
- The full historical `backend/tests` tree contains many pre-existing failing/erroring
  legacy tests unrelated to this work; not reconciled.
- Production (`https://finance.masharaskills.com`) cannot be reached from the build
  environment — verify there after the next publish.
