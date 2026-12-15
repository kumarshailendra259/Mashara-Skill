# Mashara ERP — Module Audit & Duplicate Detection
### Phase 1 · READ-ONLY audit · 15 Dec 2026
**No module, menu, API, collection or record was changed, renamed, disabled or merged while producing this report.**

Evidence base (machine-extracted, re-runnable):
- `/app/memory/audit/scan_backend.py` → `backend_inventory.json` — every route decorator with file, line, handler, collections touched
- `/app/memory/audit/scan_frontend.py` → `frontend_inventory.json` — routes, components, page files
- `/app/memory/audit/menu_map.py` → `menu_map.json` — every menu entry with module + category
- `/app/memory/audit/analyse.py` — collision / similarity signals
- `/app/memory/audit/pairs.py` — per-pair endpoint + collection overlap (Jaccard)
- Live MongoDB counts taken from the preview database (`countDocuments` per collection)

---

## 1. Scan coverage (actual numbers)

| What | Count |
|---|---|
| ERP modules | 5 (Center Management, Finance Management, Vendor Management, HRMS, Administration) |
| Menu categories | 25 |
| Menu entries | 114 → **93 live** + **21 marked PLANNED** |
| Frontend routes | 74 (66 declared + 8 generated `/center/*` workflow routes) |
| Page components | 139 files |
| Backend route files | 18 (`server.py` + 17 sub-routers) |
| API endpoints | **866** |
| MongoDB collections | **182** (populated: 118, empty: 64) |
| Approval surfaces | `/pending-approvals`, `/approvals`, `/approval-workflows`, `approval_chains` (61 records) |
| Scheduled jobs | 3 (`wa-approval-reminders`, `portal-sync-scheduler`, `hrms-daily`) |

Duplicate signals were derived from **behaviour, not names**: identical route paths, identical
collection signatures, shared business rules and shared UI destinations.

---

## 2. Findings summary

| Classification | Count |
|---|---|
| Exact Duplicate | 2 |
| Functional Duplicate | 6 |
| Partial Duplicate | 7 |
| Duplicate Menu or Navigation | 11 |
| Duplicate API / Backend Logic | 5 |
| Duplicate Database Structure | 4 |
| Shared Function — Not a Duplicate | 6 |
| Verification Required | 5 |
| **Total findings** | **46** (distinct records; some findings carry more than one classification) |

Nothing is pre-approved. Every row below is a *proposal only*.

---

## 3. Exact duplicates (code level)

### D-01 · `_docx_to_pdf()` implemented three times — EXACT DUPLICATE
- `offer_letter.py:133`, `mess_bill.py:515`, `salary_slip.py:167` — byte-level equivalent LibreOffice conversion helpers.
- `hrms/letters.py:92` already imports the `offer_letter` copy, proving one copy is enough.
- Similarity: **100%** (same function, same signature, same behaviour).
- Records affected: none (pure code). Risk: **Low**.
- Proposal: keep one in a shared `document_render.py`, re-export from the three current locations so no caller changes.

### D-02 · Template upload / list / delete CRUD implemented six times — EXACT DUPLICATE (pattern)
| Subsystem | Endpoints | Collection | Records |
|---|---|---|---|
| Offer letter templates | 3 | `offer_letter_templates` | 1 |
| Salary slip templates | 3 | `salary_slip_templates` | 6 |
| Mess bill templates | 6 | `mess_bill_templates` | 3 |
| Reimbursement templates | 4 | `reimbursement_templates` | 0 |
| HRMS letter templates (new) | 3 | `hrms_letter_templates` | 0 |
| Documents Studio templates | 12 | `ds_templates` + `ds_template_versions` | 0 |
- Each re-implements: validate `.docx` → size check → object-storage put → deactivate previous → insert → list → soft delete.
- Similarity: **85%** on logic, **12–33%** on data (each keeps its own collection).
- Risk: **Medium** (6 upload paths, 10 live template records).
- Proposal: one Template Registry (`kind` + `company_id` + `scope`) reading the existing six collections during a transition window; UI keeps all six entry points.

---

## 4. Functional duplicates (two real implementations of one business function)

### D-03 · Centre master exists twice — FUNCTIONAL DUPLICATE
| | Module A | Module B |
|---|---|---|
| Menu | Center Management → Center Profile · Administration → Center Master | Administration → Center Codes & Access |
| Route | `/centers` (`Entities etype="center"`) | `/center-management` (`CenterManagement.jsx`, 497 lines) |
| API | `/api/entities/center` (7 endpoints, `server.py:3698+`) | `/api/centers`, `/api/centers/set-access`, `/api/centers/reports` (12 endpoints, `server.py:30205+`) |
| Data | `centers` (215 records) | `centers` (same 215 records) |
- Shared collections: `centers`, `companies`, `partners` · overlap **43%**.
- Unique to A: generic create/edit/delete, bulk delete, credential resend, relationship view.
- Unique to B: centre access toggle, centre code management, centre report pack.
- Functional similarity: **~70%** (same master record, two editors).
- Risk: **High** — 215 live centres, mapped to batches, staff, attendance, payroll, invoices.
- Proposal (needs decision): keep `/center-management` as the single centre screen and fold the generic master fields into it, **or** keep `/centers` as master and move access/code controls there. Redirect the retired route.

### D-04 · Milestone / income billing exists twice — FUNCTIONAL DUPLICATE (self-declared legacy)
- A: Finance → **"Income & Milestone Billing (legacy)"** → `/programs` (`Programs.jsx`, 1388 lines) over `batch_payments` (**182 records**), `batches`, `transactions`.
- B: Finance → **Income & Billing** → `/income` (45 endpoints) over `invoices`, `billing_drafts`, `candidate_billing_ledger`, `recovery_ledger`, `wo_billing_policies`.
- Shared: `batches`, `invoices`, `projects`, `work_orders` · data overlap **21%**, business-rule overlap **~65%** (both compute milestone eligibility and bill a work order).
- The app itself labels A as legacy.
- Risk: **High** — 182 legacy payment rows carry historical receipts.
- Proposal: primary = `/income`; make `/programs` read-only (history), migrate open rows only after a reconciliation report is signed off.

### D-05 · Invoice register exists twice — FUNCTIONAL DUPLICATE
- A: `/invoices` + `/invoices/dashboard` + aging (10 endpoints, `invoice_audit`).
- B: `/api/income/invoices` + `/invoices/{id}/note` + submission tracking (6 endpoints, `income_receipts`).
- Both read the same `invoices` collection (10 records) · overlap **33%**, functional similarity **~75%**.
- Risk: **Medium**. Proposal: single invoice register page with both feature sets; keep both APIs until the UI is merged.

### D-06 · Item & stock management exists twice — FUNCTIONAL DUPLICATE
- A: Vendor → Inventory & Stock Register → `/stock` ("Center-wise Stock", derived from expense `transactions.items` + `/items/suggestions`).
- B: Finance → Mess Management → `mess_items` (31), `mess_stock` (8), `mess_stock_counts` (1), `mess_consumption` (12), `mess_ledger` (42).
- The registry itself notes "Mess items are managed in Finance → Mess Management today" against the planned Product & Item Master.
- Functional similarity **~60%**, data overlap **14%**. Risk: **Medium**.
- Proposal: one Item Master + one stock ledger; mess keeps its menu and its meal-specific screens.

### D-07 · HR policy lives in two homes — FUNCTIONAL / DB DUPLICATE
- `hr_policy` — singleton document, fields: `weekly_off_days` only (1 record), used by attendance, payroll and leave calculations (6 call sites).
- `hrms_settings` — per-company statutory policy (PF/ESI/gratuity/notice/probation, 0 records yet) from the new HR Policy screen.
- Two screens: `/hr-settings` (announcements, shifts, leave allocation, holidays, payslips, geofences, offer letters) and `/hrms/hr-policy` (statutory + letter templates).
- Functional similarity **~40%** (both are "company HR policy"), risk **Low** (1 record).
- Proposal: move `weekly_off_days` into the per-company policy, keep a compatibility read so attendance/payroll keep working unchanged.

### D-08 · Letter stores exist twice — FUNCTIONAL / DB DUPLICATE
- `offer_letters` (17 generated letters) + `/offer-letters/{id}/download`.
- `hrms_letters` (0) + `/api/hrms/letters/{id}/download` (appointment, increment, promotion, relieving, experience, F&F).
- Same shape (staff, company, file path, generated_by). Similarity **~80%** on schema. Risk **Low–Medium** (17 historical letters).
- Proposal: one letter register with `kind="offer"`; existing download URLs redirect.

---

## 5. Partial duplicates

### D-09 · Eleven separate audit stores — PARTIAL / DB DUPLICATE
`audit_log` 44 · `hrms_audit` 18 · `income_audit` 84 · `invoice_audit` 33 · `permission_audit` 36 ·
`subscription_audit` 50 · `txn_mapping_audit` 30 · `entity_mapping_audit` 60 · `portal_sync_audit` 110 ·
`ior_audit` 4 · `ds_audit` 0 — eleven schemas for one concern (who changed what, when, why).
Shared collections between the two audit API families: **0%** — they never read each other.
- Risk of merging history: **High** (465 immutable audit rows, several referenced by approvals).
- Proposal: do **not** migrate history. Add one read-only Audit Explorer that unions all stores, and use one write helper for new modules.

### D-10 · Six money-movement stores — PARTIAL DUPLICATE
`transactions` 1169 (ledger) · `batch_payments` 182 (training receipts) · `payments` 42 (vendor payment requests, QRN) ·
`staff_payments` 4 (HR payouts) · `mess_payments` 3 · `income_receipts` 0.
- Shared with payroll family: `advance_requests`, `payroll`, `reimbursements`, `staff`, `staff_payments` (**31%** overlap).
- Legitimate domain split, but there is no single ledger view, and `staff_payments` vs `transactions` needs a double-count check (see V-03).
- Proposal: keep stores, add a unified ledger report. **No merge.**

### D-11 · Three staff-financial screens — PARTIAL DUPLICATE
`/hrms/financial-history` ("Employee Payment History") · `/hrms/staff/:sid/salary` (StaffSalaryDetail, 691 lines) · Staff Profile financial tab — overlapping payroll/advance/reimbursement views. Similarity **~55%**. Risk **Low** (read-only screens).

### D-12 · Five reporting hubs — PARTIAL DUPLICATE
`/reports` (financial) · `/mis` + `/mis?tab=reports` · `/inout-report` · `/api/income/reports` catalog · `/documents-studio` exports, plus planned **HR & Payroll Reports** and **Procurement & Inventory Reports**. Similarity **~45%** (same exports surfaced in different places).

### D-13 · Employee document storage — PARTIAL DUPLICATE
`staff_documents` (0 records, 3 endpoints) · `files` (96) · `ds_vault` (0) · planned **Employee Documents** whose own note says "available inside each Staff Profile today".

### D-14 · Regularisation approval — DUPLICATE API LOGIC
Legacy `PATCH /api/regularisations/{id}?decision=` and the newer approval-chain flow both approve the same record (regression test `test_iter26_regularisation_chain.py` keeps both alive). Risk **Low**, but two write paths to one state machine.

### D-15 · Expense capture has two paths — PARTIAL DUPLICATE
Direct `/transactions?type=expense` versus Quotation → Payment Request → `payments` → `transactions`. Different approval depth; documented so it is not "fixed" by mistake.

---

## 6. Duplicate menus / navigation (one canonical screen, two or three entries)

| # | Entry A | Entry B (and C) | Destination |
|---|---|---|---|
| M-01 | Finance → Approval Workflow | Administration → Approval Workflow Configuration | `/approval-workflows` |
| M-02 | Finance → Approval History | Administration → Approval Audit Log | `/approvals` |
| M-03 | Center → Infrastructure & Assets | Vendor → Asset Register | `/assets?tab=assets` |
| M-04 | Center → Center Profile | Administration → Center Master | `/centers` |
| M-05 | Center → Center Operations Overview | Finance → Financial Analytics | `/dashboard` ⚠ |
| M-06 | Center → Milestone Readiness | Finance → Milestone & Component Billing | `/income?tab=readiness` |
| M-07 | Center → Center & Training MIS | Finance → MIS Dashboard | `/mis` |
| M-08 | Center → SIDH / Sankalp / JSDMS Sync | Administration → External Portal Integrations | `/portal-sync` |
| M-09 | Center → Projects | Administration → Project Master | `/projects` |
| M-10 | Finance → Payment Requests & Processing | Vendor → Vendor Quotations & Payment Requests | `/quotations` |
| M-11 | Finance → Pending Approvals | Vendor → Pending Approvals · HRMS → Salary Approval | `/pending-approvals` |

Your own rule allows a canonical module in several menus, so **M-01…M-04, M-06…M-11 are recommended as "Keep Both"** — they are navigation aliases, not duplicate code.
⚠ **M-05 is the exception**: two different labels point at the same role dashboard, which reads like a mislabel rather than an intentional alias → see V-02.

---

## 7. Shared function — NOT a duplicate (documented so they are never merged)
- `/payroll/*` (row level) vs `/payroll-batches/*` (batch level) — one workflow, two granularities.
- `/attendance`, `/attendance/my`, `/attendance/today` — scope variants of one endpoint family.
- `notifications` (20,770 in-app bell rows) vs `notification_logs` (8,748 WhatsApp/SMS delivery rows) — different channels.
- `/pending-approvals` (queue) vs `/approvals` (history) vs `/approval-workflows` (configuration).
- `leaves` / `leave_balances` / `leave_types` — normalised, not duplicated.
- `/advance-requests`, `/reimbursements`, `/regularisations` each have `…/my` twins — deliberate self-service scoping.

---

## 8. Verification Required (not classified without your input or a deeper check)

| # | Item | Why it is uncertain |
|---|---|---|
| V-01 | **Portal Sync vs Portal Import** — `portal_sync` (38 endpoints, `portal_records` 53, `portal_runs` 60, live window) vs `portal_import` (35 endpoints, `pi_rows` 189, `pi_jobs` 52, reconciliation) | Both ingest SIDH / Sankalp / JSDMS data, but they share only `portal_sync_audit` (**5%** data overlap): one scrapes live, one imports files. Likely complementary — needs your confirmation before anything is touched. |
| V-02 | Two menu labels on `/dashboard` (M-05) | Is "Center Operations Overview" meant to be a separate centre dashboard, or is it an alias of the role dashboard? |
| V-03 | `staff_payments` (4) vs `transactions` HR entries | Possible double counting of the same payout in the ledger — needs a reconciliation query before any classification. |
| V-04 | 21 PLANNED entries vs existing screens | Onboarding ↔ staff create + offer letters · Employee Documents ↔ `staff_documents` · Salary Structure ↔ staff salary fields · PF/ESIC ↔ new statutory policy · HR Reports ↔ `/reports` + MIS · Product & Item Master ↔ mess items · Vendor Invoices ↔ `invoices` · GST Register ↔ TDS Register · Financial Year Settings ↔ FY selector. Building these as-is would create nine new duplicates. |
| V-05 | `departments` master (0 records) vs `staff.department` free text (260 staff) | Phase-1 backfill created designations (11) but no departments; the text field is still the source of truth for some staff. |

---

## 9. Recommended handling (proposal only — nothing executed)

| Priority | Finding | Proposed primary | Risk | Why now |
|---|---|---|---|---|
| 1 | D-01 `_docx_to_pdf` ×3 | shared render util | Low | Pure code, zero data impact |
| 2 | D-07 HR policy homes | per-company `hrms_settings` | Low | 1 record, blocks correct statutory maths |
| 3 | D-02 template CRUD ×6 | one Template Registry | Medium | Stops the 7th copy being written |
| 4 | D-08 letter stores | one letter register | Low–Medium | 17 historical letters, same schema |
| 5 | D-05 invoice register | `/invoices` + income features | Medium | Two UIs over 10 live invoices |
| 6 | D-03 centre master | your decision needed | High | 215 live centres |
| 7 | D-04 legacy milestone billing | `/income` | High | 182 legacy payment rows |
| 8 | D-06 item & stock | one Item Master | Medium | Needed before Vendor module is built out |
| 9 | D-09 audit stores | read-only Audit Explorer, no migration | High if migrated | History must stay immutable |
| 10 | M-05 / V-01 / V-03 | verification first | — | Classify before acting |

**Not recommended for merging:** D-10 (money stores), D-15 (expense paths), everything in §7.

---

## 10. What has NOT been done (awaiting your approval)
- No module merged, renamed, disabled, relocated or deleted.
- No route redirected, no menu entry removed.
- No collection renamed, migrated or dropped.
- No permission, workflow or report changed.
- Phase 2 (Module Audit & Merge dashboard), Phase 3 (per-item approval), Phase 4 (execution) and Phase 5 (regression) are all pending your go-ahead.
