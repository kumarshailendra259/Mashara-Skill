# Changelog (newest first). Older history lives in PRD.md.

## 28 Nov 2026 — Modular ERP interface restructuring (PREVIEW ONLY, not deployed)
User choices: missing functions greyed out as "Planned"; same access as today; login always lands on Module Home; global search finds screens + records.

Built
- ERP Module Home at `/` (pages/erp/ErpHome.jsx): 4 workspace cards (Center blue, Finance green, Vendor orange, HRMS purple) + Administration card, headline stat per module, quick actions, recently opened.
- Module dashboards at `/m/:moduleKey` (pages/erp/ModuleDashboard.jsx + widgets.jsx): KPIs, charts, panels, recent activities, quick actions, FY / company / project / center / work-order filters.
- New shell (components/Layout.jsx + components/layout/TopBar.jsx, ModuleSidebar.jsx, GlobalSearch.jsx): Home button, module switcher, Ctrl+K search, breadcrumbs, per-module categorized collapsible sidebar, icon rail, favorites, mobile drawer + bottom nav.
- Registry `frontend/src/erp/registry.js` is the single source of navigation: every real item reuses an existing route with its old role gate, RBAC menu and subscription module. `planned(...)` items render disabled with a "Planned" chip.
- `erp/useErpNav.js` resolves module/active item/breadcrumb from the URL; `hooks/useTabParam.js` keeps page tabs in `?tab=` (BatchManagement, HRMS, HrSettings, AssetManagement, Reports, MIS). URL params added: `/transactions?type=`, `/candidates?q=`, `/vendors?q=`, `/quotations?q=`.
- Old financial / center-manager dashboard moved from `/` to `/dashboard`. All other URLs unchanged.
- Backend `backend/erp_modules.py` (read-only): `GET /api/erp/modules`, `GET /api/erp/dashboard/{module}`, `GET /api/erp/search`. Center-scoped via `_scoped_center_ids`; 403 for unmapped `center_id`; finance money KPIs only for finance-visible roles. RBAC menus `erp.center|finance|vendor|hrms|admin` added in server.py (module on/off per role in Roles & Permissions).

Data protection
- Backup before work: `/app/backups/pre_erp_restructure_20261128_183418.archive.gz` (+ frontend tgz). Baseline: `/app/memory/erp_baseline_counts.json`.
- After work + testing: all 121 collection counts identical except `login_logs` and `portal_cron_runs`; transaction / milestone / advance / reimbursement totals identical.

Testing
- iteration_97: backend 28/28 (`backend/tests/test_erp_modular_shell.py`), frontend flows passed for admin, 1-center manager, 0-center manager. Read-only.
- Fixed after own mobile check: top bar overflowed sideways on phones (custom CSS overrode Tailwind `hidden`); now 0px overflow at 390 / 820 / 1920.
- NOT exercised by tests: module-switcher entries, FY switch click on dashboard, pin-to-favorites, collapsed rail, company_admin and manager role views, Roles & Permissions module rows.

Open (not fixed)
- Duplicate React key warning on a module dashboard list (rows keyed by label, e.g. Recent Sign-ins repeats an email).
- `/reports` unique-key warning (pre-existing). Recharts width(-1) warning (pre-existing).
- HRMS dashboard "Net payable" shows the stored sum of payroll batches for the latest period (negative in preview test data).
