# Roadmap — Modular ERP (see PRD.md for older backlog)

## P0 — FY + Work Order mandatory (phase 2, requested by user 1 Dec 2026, NOT built)
- DONE in preview 1 Dec 2026 (needs redeploy): Mess goods receipt — Work Order + Remarks + FY mandatory and copied into the transaction. Mess payment approval after this change is not yet run end-to-end.
- DONE in preview 1 Dec 2026 (needs redeploy): Quotation + Payment Request (mandatory FY/Center/WO/Category/Vendor/Amount/Description/Attachment/Remarks, Vendor-Master-only vendors, quotation -> payment auto-inheritance, approved-amount ceiling + Admin/Accountant revised approval, quotations CSV export, voucher PDF FY/WO/remarks), Advance Request + Release/Settlement, Mess supplier payment.
- STILL OPEN from this phase: payroll, vendor invoices/purchases, partner settlements, milestone billing and invoices; Work-Order-wise split of a consolidated payment; FY/WO filters + reports; PDF exports.
- Source forms: FY + Work Order fields and validation on payment requests / processing, advances + settlements, payroll, vendor payments,
  purchases, partner settlements, milestone billing, invoices; inherit them into the generated transaction (today the transaction takes the center's Work Order).
- Work-Order-wise split of one consolidated payment.
- FY / Work Order filters on dashboards and reports; FY-wise and Work-Order-wise income-expense, Work Order P&L, center x FY, partner x Work Order settlement, project report.
- PDF export; FY filter by recorded year instead of date; exports of other finance screens.
- Run the system-made flows end-to-end on TEST records; get the production transaction survey before the user presses "Fill these now" there.

## P0 — Security audit findings (29 Nov 2026, read-only audit; SEC-001 fixed in preview; SEC-002 / SEC-003 open)
- SEC-001 HIGH — FIXED IN PREVIEW 30 Nov 2026 (needs redeploy; user to eyeball one PDF bill preview; upload type limit still a user decision). Was: uploaded files are stored with the uploader's content type and served inline by `/api/files/view` (`server.py` ~2058 upload, ~2208 view) -> an HTML/SVG "attachment" runs script in the reviewer's session. Fix: content-type allowlist, `Content-Disposition: attachment`, `nosniff`, CSP.
- SEC-002 MEDIUM: user text used as raw `$regex` in many search routes (`server.py` ~6364, 10364, 19202, 19978, 20208, 21094-21103, 21466, 22191 ...) -> a crafted search can hang the server. Fix: `re.escape` + length cap (as `erp_modules.py:449` already does).
- SEC-003 MEDIUM: logout only deletes cookies; a 12h token stays valid after logout / password reset (`server.py` ~137, 2556, 2892). Auth change -> load the `clerk-auth` skill first.
- Hardening (P3): no throttling on password login (OTP has it); no app-level security headers / CSP (ingress adds some); `PORTAL_SYNC_ALLOW_PRIVATE_HOSTS` must stay unset in production + re-check host on each portal navigation.
- Audit limits: no production login, no write/exploit tests, by-id routes in `server.py` sampled only; multi-company isolation on unsampled routes UNVERIFIED.

## P0 — Center Management (page-wise split)
- REDEPLOY needed for the production 500 fix (old-format batch dates) — then confirm on finance.masharaskills.com.
- Ask user: convert the 18 old-format (DD-MM-YYYY) production batch dates + make batch bulk import save one format; that also corrects the nightly end-date job and the Aadhaar "already in a running batch" check for those batches. Needs an admin action in the app (no direct production writes).
- Run the full write chain on a self-contained TEST_CO_ project (target -> batch -> enrol -> attendance -> results -> certificate -> placement -> closure / override / reopen, closure conditions, documents, extension requests). Nothing in this list has been tested yet.
- Create TEST_CO_ accountant / partner / senior_manager / hr users + a center_manager whose center has batches; verify role views and center scoping; record them in `test_credentials.md`.
- User review of the 8 pages in preview; then decide whether to delete the old combined page files (still in repo, unrouted).
- Accreditation & Inspection is still a "planned" (greyed) Center Management entry.

## P0
- Administrator review of the modular ERP shell in preview, then production deploy (user approval required; nothing deployed yet).
- Finish UI checks not covered in iteration_97: module switcher, FY switch on dashboards, favorites, collapsed rail, company_admin / manager views, Roles & Permissions module rows.

## P0 — Income & Billing follow-ups (from testing agent iteration_101, not yet fixed)
- MIS & Reports: "Work Order" appears twice in the group-by dropdown (SelectBox always adds an "all" entry).
- Profitability by center: one row renders a raw UUID instead of the center name.
- Milestone Readiness: eligible/billed/unbilled read ₹0 until each batch ledger is opened once — build the ledger on demand (or a nightly job) so the first load is meaningful.
- Income tab bar clips "Data Migration" / "Audit Trail" at 1920px with no scroll affordance.
- Invoice Register shows the raw type key ("training_milestone · 1st"); receipt numbers read "RC/RCPT/202627/0016" (double prefix).
- Income screens use native date/month inputs instead of the shadcn calendar.
- A bill stuck in "submitted" can only be removed by rejecting it in Pending Approvals — no cancel action on the bill itself.
- Center-manager UI isolation could not be verified end to end: that test account's company has no "finance" module subscription.

## P1 — "Planned" screens requested by the user (currently greyed out)
- Center: Accreditation & Inspection.
- Finance: GST Register.
- Vendor: Product & Item Master, Quotation Comparison, Purchase Order, Goods Receipt Note, Sales Order, Sales Invoice, Returns, Delivery Challan, Material Issue, Vendor Invoices, Vendor Ledger, Procurement & Inventory Reports.
- HRMS: Onboarding, Department & Designation, Reporting Manager, Employee Documents, Salary Structure, PF/ESIC & Benefits, Appraisal, Exit, Full & Final, HR & Payroll Reports.
- Admin: Financial Year Settings, Backup & System Settings.

## P1 — Cross-module automation requested
- Milestone readiness -> Finance billing; finalized payroll -> Finance approval request; verified vendor invoice -> Finance payment request; approved payment -> update originating module; GRN / material issue -> inventory.
- Center + Work Order mapping mandatory on every financial transaction; duplicate prevention; unique reference IDs.

## P1 — Portal sync follow-ups
- After the user's first real SIDH login: check which batch-page labels were not recognised (they show under Other Pages) and add them to `ingest.TYPE_FIELDS`.
- Unattended sync of batch detail screens (visit every known batch page on each sync).
- Mashara modules for data now kept as-is (training calendar, assessment & certification).

## P2
- Action-level permissions per module (Create / Edit / Delete / Approve / Pay / Export) surfaced in Roles & Permissions.
- Portal sync: redeploy so production gets the second India connection + retry relay; user to complete a real SIDH / JSDMS login (OTP) and confirm post-login screens. Optional: move Sankalp to connection 2 and drop the residential plan.
- Clean up React key warnings (module dashboard rows, /reports).

## HRMS activation plan (user choice: phase-wise; letters from company DOCX templates;
## standard Indian statutory defaults, company-editable; in-app bell notifications only)
- P0 Phase 1 — Department & Designation + Reporting Manager — DONE 15 Dec 2026
- P0 Phase 2 — Employee Onboarding (draft → submitted → HR verification → document verification →
  authorized approval → activation, auto staff profile + login + mappings + payroll eligibility +
  appointment letter) and Employee Documents (categories, expiry reminders, verification workflow,
  masked Aadhaar/PAN/bank, version history)
- P1 Phase 3 — Staff profile / attendance / leave / payroll integration checks for onboarding output
- P1 Phase 4 — Performance & Appraisal (KPI/KRA, cycles, self-appraisal → manager → HR → management,
  outcomes incl. increment/promotion with payroll effect from the approved date)
- P1 Phase 5 — Resignation & Exit (separation types, notice period, clearance checklist, exit interview)
- P1 Phase 6 — Full & Final Settlement (earnings/deductions, gratuity, notice recovery, finance
  integration, duplicate-payment prevention, F&F statement + relieving + experience letters)
- P2 Phase 7 — HRMS dashboard cards, HR reports, notification escalations, end-to-end testing
### Open items from the Phase 1 test report (not yet fixed)
- Delegation and secondary/escalation managers are stored but approval routing still reads only
  `reports_to_id`; future-dated manager changes apply immediately.
- Exports send only the company filter, not the on-screen search/status filters.
- Master renames do not rewrite the text copy on existing staff records.
- Delete buttons have no confirmation step; bulk mapping has no per-employee result list.
- Staff Profile editor can still set a manager without the hierarchy validations/history.
