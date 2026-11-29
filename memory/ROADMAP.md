# Roadmap — Modular ERP (see PRD.md for older backlog)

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
