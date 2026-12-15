# Mashara Finance ERP — PRD

## Original problem statement (verbatim intent)
Multi-company Finance + ERP platform for Mashara Skills: finance, center management,
procurement, HRMS and administration, with a Super Admin (platform-wide) and
Company Admins (same operational power inside their own company only).

Active initiative: **HRMS Planned Features Activation** — every feature shown as
"PLANNED" in the HRMS menu must become a real, working, end-to-end module:
1. Employee Onboarding
2. Department & Designation Management ✅
3. Reporting Manager ✅
4. Employee Documents
5. Performance & Appraisal ✅
6. Resignation & Exit Management ✅
7. Full & Final Settlement ✅

Mandatory for every module: real DB persistence, approvals, RBAC, company/center
isolation, in-app bell notifications, dashboards + Excel/PDF reports, integration
with attendance / payroll / leave / advances / reimbursements / assets / finance,
audit history, responsive purple-themed UI. No placeholder pages, dummy records,
hardcoded counts or non-functional buttons.

## User choices (explicit)
- Delivery: **phase-wise**, user reviews after each phase.
- Letters (appointment, relieving, experience, increment): **rendered from the
  company's own uploaded template**, exactly like the existing Offer Letter.
- PF / ESI / gratuity / notice recovery: **standard Indian rules, auto-calculated,
  company-wise configurable**.
- New HRMS notifications: **in-app notification bell**.

## Architecture
- React (CRA) + FastAPI + MongoDB; preview and production (`finance.masharaskills.com`).
- HRMS package: `/app/backend/hrms/` — `core.py` (deps, roles, company scope, audit,
  xlsx/pdf writers), `org.py`, `reporting.py`, `settings.py`, `letters.py`,
  `appraisal.py`, `exits.py`, `settlement.py`, `router.py`.
- Frontend: `/app/frontend/src/pages/hrms/*` + `/app/frontend/src/components/hrms/*`,
  menu entries in `/app/frontend/src/erp/registry.js`.
- Tenant rule: a user with a `company_id` never reaches outside it, not even through
  a shared centre. `core.allowed_company_ids` / `staff_scope_filter` /
  `assert_staff_access` / `assert_record_scope` enforce this on every endpoint.
- Scheduled work: `.emergent/crons.yml` → `POST /api/cron/hrms-daily` (bearer
  `WEBHOOK_CRON_SECRET`), applies due salary revisions and sends HR reminders.

## Roles
- Super Admin: every company + platform administration.
- Company Admin: identical HRMS surface, own company only.
- HR: employee operations, documents, appraisals, exits, settlements (HR side).
- Reporting Manager: own team's reviews and recommendations.
- Finance / Accountant: settlement verification and payment.
- Employee: own profile, self-appraisal, resignation, settlement tracking.

## Implemented (see CHANGELOG.md for dates)
- Unified Super Admin / Company Admin architecture (47/47 tests).
- HRMS Phase 1: Department & Designation masters, organisation chart, Reporting
  Manager hierarchy, backfill, exports, audit.
- HRMS Phase 2: Performance & Appraisal, Resignation & Exit Management, Full &
  Final Settlement, HR Policy (Indian statutory rates) & Letter Templates.

## Module audit (Phase 1, read-only — 15 Dec 2026)
Full evidence-based duplicate audit in `/app/memory/MODULE_AUDIT.md` + re-runnable scanners in
`/app/memory/audit/`. 5 modules, 114 menu entries, 866 endpoints, 182 collections scanned.
46 findings; nothing merged, renamed, disabled or deleted. Super Admin approval is required
per finding before any merge (numbered list D-01…D-15, M-01…M-11, V-01…V-05).

## Backlog
P0 — Employee Onboarding, Employee Documents (object storage + expiry reminders).
P1 — HR & Payroll Reports hub, Salary Structure, PF/ESIC benefits register.
P2 — Remaining findings from `/app/.emergent/testing/reports/iteration_2/run-report.json`
(see ROADMAP.md for the prioritised list).
