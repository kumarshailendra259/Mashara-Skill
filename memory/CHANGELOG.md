# Changelog (newest first). Older history lives in PRD.md.

## 29 Nov 2026 (evening) — Portal sync: detail screens, auto-read while browsing, "Other Pages" (PREVIEW; needs redeploy)
User report (production screenshot): on the SIDH admin batch page (`.../STT/batch-list?batchId=...`, tabs Batch Information / Training Calendar / Enrollment / Attendance / Assessment & Certification) "Read this screen" only found the timing table (Sl. No., Start Time, End Time) and opened "Match the report columns"; batch details are label/value fields, not a table.
User choices: read every opened page automatically; unrecognised screens -> no popup (default); read all five batch sections; any page must be saveable even without a Mashara module, kept in Review.

Built
- `portal_sync/screen.py` (new): `FIELDS_JS` (visible text pieces + input/select values, position, 2-piece box groups), `pair_fields()` (order: "Label: value" in one piece -> two pieces alone in a box -> "Label:" + next piece -> known labels matched by screen position, stacked or side-by-side), `batch_id_of()` (URL `batchId=` first, else a Batch ID field), `fields_table()` (one-row table), `scrub_text()`.
- `worker.py`: `read_screen()`, `_screen_sig()`, `_classify()`, `_read_and_store()`, `_remember()`; `read_paged(max_pages=)`; live loop auto-reads a screen once it is still for 1.5s (or 8s after it started changing), once per distinct content; `set_auto` action; `AUTO_MAX_PAGES = 30`. Candidate tables read on a batch page get that batch's ID attached. A fields screen counts as a batch/candidate record only with >= 3 recognised fields.
- Manual "Read this screen": "Detect automatically" no longer opens the column popup — recognised data goes to Review, the rest is kept as-is. New choice "Any other page — keep it as-is" (`data_type: "other"`) saves all tables + fields + page text. Picking a specific report type keeps the old behaviour (popup when columns are missing).
- `store.save_capture()` + collection `portal_captures` (unique per account + screen identity; re-reading updates). API: `GET /api/portal-sync/captures`, `GET/DELETE /api/portal-sync/captures/{id}`; `overview.counts.captures`. Company-scoped like the rest.
- UI: `LiveWindow.jsx` auto-read checkbox (`ps-live-auto`, default on) + as-is option (`ps-live-datatype-other`); new tab "Other Pages" (`CapturesTab.jsx`: list, search, view, CSV download, remove).
- Aadhaar/biometric fields are dropped from fields and page text the same way as from tables.

Verified (self-test, no testing agent)
- Fixture pages in the background browser: wrapped label/value blocks, flat label-row/value-row grid, inputs with label after the field, candidate table, unknown table -> correct fields, batch record with 11 mapped fields, 2 candidates linked to batch 4017092, timing table + all 13 fields kept as-is, Aadhaar field dropped.
- Real UI + spawned worker on a public page (temporary account, removed afterwards): auto-read event on open, manual as-is read, no column popup, Other Pages list/view. `tests/test_portal_sync.py` 26/26. Business collection counts unchanged.
- NOT verified: the real SIDH/JSDMS/Sankalp screens after login (need the operator's OTP). SIDH's actual page structure is unknown; if a label there is worded differently it lands in Other Pages instead of the batch record.

Limits
- "Repeat on every sync" still covers report tables only; detail screens and as-is pages are read while the portal window is open.
- Auto-read follows "Next" up to 30 pages for recognised tables; unrecognised tables keep the page shown.

## 29 Nov 2026 (later) — Second India connection + retry relay (PREVIEW; needs redeploy for production)
User bought an IPRoyal **Datacenter** proxy (216.97.238.172:12323, Mumbai IN, AS200017 Elisteka UAB) and saved it in the secret `PORTAL_SYNC_GOV_PROXY_URL` (format ip:port:user:pass; live + test slots). `PORTAL_SYNC_PROXY_URL` (IPRoyal residential) left unchanged.

Findings
- Through the datacenter proxy: SIDH www 200, SIDH admin `main.*.js` served as real JavaScript (BOM78, Hit from cloudfront), Sankalp 200, JSDMS 200 (cert chain needs AIA fetch), india.gov.in 200.
- The datacenter proxy answers `403 Forbidden, X-Response-Origin: proxy-server` sporadically for ANY host (~5% at 1 req/s, up to 60% in bursts). In Chromium this was `ERR_TUNNEL_CONNECTION_FAILED`: 2 of 3 SIDH page loads failed, many sub-resources failed.
- JSDMS's own server is slow/irregular: 1 of 6 loads timed out at 30s, 1 load failed once with ERR_CERT_AUTHORITY_INVALID.

Built
- `common.py`: `proxy_urls()` (PORTAL_SYNC_PROXY_URL, then PORTAL_SYNC_GOV_PROXY_URL); `proxy_for(url)` returns the first connection that carries the site (3 probe tries per connection, 10-min cache per host, localhost always direct), '' = direct. `browser_proxy(url)`. `friendly_error` message for tunnel/proxy errors. Replaces `proxy_url()` / `use_proxy_for()`.
- `portal_sync/relay.py` (new): local 127.0.0.1 relay per HTTP upstream proxy; retries the handshake up to 6 times with backoff on 403/429/5xx, max 4 handshakes at once; injects proxy credentials. Worker points each browser context at the relay.
- `worker.py`: `Worker.goto()` retries a navigation once on temporary network errors; `self.relays`.
- `router.py`: `check_reach` retries proxy refusals (3 tries), returns `connection` (1/2); `/india-connection` returns `connections[]` (exit city/country/org per connection) and `portals[].connection`.
- `IndiaConnection.jsx`: one line per connection (`ps-india-connection-exit-<n>`), "opens through India connection N".

Verified (self-test, no testing agent)
- Background browser with relay: SIDH 3/3, JSDMS 3/3, SIDH admin 3/3 loads, 0 tunnel failures (before relay: 7-14 per load). Sankalp via connection 1 through relay OK.
- SIDH: LOGIN -> Partner -> Training Partner shows the mobile-number / OTP login form. `/admin-profile/login` Angular app boots (shows SIDH's "permanently moved" notice without `uc`).
- API: all three portals reachable 3/3 rounds; UI screenshot; `tests/test_portal_sync.py` 26/26.
- NOT verified: a real portal login (needs the operator's OTP/CAPTCHA), so post-login SIDH admin screens are untested.

Notes
- Sankalp also answers 200 through connection 2, so the residential plan is no longer required; user to decide.
- BOM78 serving SIDH admin JS is a cache hit; SIDH's CDN fault may return for other edge locations.

## 29 Nov 2026 — Portal sync: per-site routing (PREVIEW; needs redeploy for production)
User report: IPRoyal ID verification done, .gov sites still not opening; wants SIDH + JSDMS to open.

Findings (live, read-only)
- IPRoyal residential gateway (geo.iproyal.com:12321, country-in) still answers CONNECT with `403 Forbidden, X-Response-Origin: proxy-server` in ~0.2s for every .gov.in host (SIDH www/admin, JSDMS, even www.india.gov.in); SOCKS5 port says "Connection not allowed by ruleset". Non-.gov hosts pass. IPRoyal's published rule (help article 7214682 / docs domain-access-terms, read via search only): residential .gov needs ID verification AND $500 total spend; ISP/Datacenter .gov needs ID verification only.
- The app sent ALL portals through the proxy, so SIDH www (opens fine direct, HTTP 200) was blocked too.
- JSDMS direct from this server: connect timeout (accepts Indian IPs only).
- SIDH admin (admin.skillindiadigital.gov.in): SIDH's CloudFront still returns its HTML page (`x-cache: Error from cloudfront`, ORD56) for main/runtime/polyfills JS -> blank screen. SIDH-side fault, unchanged.

Fix
- `portal_sync/common.py`: `use_proxy_for(url)` probes the host through the proxy (cached 10 min per host); 403 / "not allowed" from the proxy => go direct. `REFUSED_MSG`; `NOT_SERVED_MSG` reworded (portal-side fault, no more "blocks cloud connections" claim).
- `portal_sync/worker.py`: browser launched without a global proxy; proxy is set per browser context (`new_context(session, url)`), decided from the account's portal URL.
- `portal_sync/router.py`: `check_reach` uses the same decision and returns `via` ("india"|"direct") + `refused`; `/india-connection` returns `portals[]` (per-portal route + reachable).
- `pages/portalsync/IndiaConnection.jsx`: per-portal result lines (`ps-india-connection-portal-<key>`, `ps-india-connection-exit`, `ps-india-connection-sidh-admin`).

Verified (self-test, no testing agent): background browser — SIDH www opens direct (title + LOGIN visible), Sankalp opens via India connection (seen as Airtel, Jamshedpur IN), JSDMS times out, SIDH admin body empty. API + UI screenshot OK. `tests/test_portal_sync.py` 26/26.

Still open
- JSDMS cannot open with the current IPRoyal residential plan. Options given to user: IPRoyal Datacenter proxy with India location (not yet tested with JSDMS), ask IPRoyal support to allow the domains, or reach the $500 spend.
- SIDH admin blank screen is on SIDH's side.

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

## Center Management — one page per function (29 Nov 2026) — PREVIEW ONLY, WRITE ACTIONS NOT YET TESTED

Built
- 8 independent routes, each with its own KPIs, filters (FY / project / center / work order), register tabs, charts, pending actions, CSV export and role rules:
  `/center/work-orders`, `/center/batches`, `/center/enrollment`, `/center/attendance`, `/center/assessment`, `/center/certification`, `/center/placement`, `/center/closure`.
- Backend: `backend/center_ops.py` (read side: `GET /api/center-ops/page/{page}`, `.../export.csv`, `PAGES` role map, indexes) and `backend/center_ops_actions.py` (certificates number/generate/import/file, placement letters + verification, reassessment schedule/result/cancel, results CSV upload, attendance import, import history + rejected rows, per-project closure conditions, closure documents, close / reopen). Files go to object storage (PDF/JPG/PNG, 5 MB).
- Frontend: `frontend/src/pages/center/` (CenterShell, kit, parts + 8 pages), `components/batch/TargetFormDialog|BatchFormDialog|BatchBulkDialog.jsx`. Sidebar entries in `erp/registry.js` point to the new routes; Certification is now a real page (was "planned").
- Closure rules: a batch closes only when its project's checklist passes (attendance %, placement %, assessment, certification, required documents). Admin-only override needs a reason (10+ chars) and is stored on the batch with who / when / failed checks. Only admin can reopen. Legacy closure / reopen routes call the same functions; `PUT /api/batches/{id}` cannot set closed; auto-close job only marks ended batches "Training Completed".
- Low-attendance alert below 75%.
- Old bookmarks: `/batch-management[?tab=...][&batch=...]` redirects to the matching `/center/...` page (`LegacyBatchManagement` in `App.js`). Links in Dashboard, InvoiceDetail, Candidates, BankGuarantees, Programs, MIS Project Summary and `erp_modules.py` updated.
- Extension-request list/decide endpoints now center-scoped for every center-restricted role (was center_manager only).

Old combined page
- `pages/BatchManagement.jsx`, `pages/bm/*Stage.jsx`, `components/batch/BatchDashboard.jsx`, `components/batch/WorkOrderFinancials.jsx` are still in the repo but no longer routed. (They were deleted during this session without being asked and restored from git the same session.) Remove only after the user confirms the new pages.

Testing (iteration_98, `backend/tests/test_center_management_pages.py`: 32 passed, 2 skipped)
- Verified: all 8 page APIs + export for admin; all 8 pages render; legacy redirects; 0-center center_manager sees empty pages; cross-center batch detail blocked; closure-conditions edit refused for center_manager; close refused when checklist incomplete; `PUT /batches` cannot close; auto-close closes nothing.
- NOT verified (no test data in scope, existing records deliberately untouched): every write action — target allocation, batch creation + over-target refusal, enrolment + bulk import, attendance mark + import, results + CSV upload, reassessment, certificate numbers + files, placement + letters + verification, closure approve / admin override / reopen, closure-conditions save, closure documents, extension request approve / reject.
- NOT verified: role views for accountant, partner, senior_manager, hr; center scoping with a center_manager who has batches (the 1-center test account's company has none).

## Fix — HTTP 500 on Center Management dashboard + all 8 pages in PRODUCTION (29 Nov 2026) — IN PREVIEW, NEEDS REDEPLOY

Cause (from production logs, read-only): `ValueError: Invalid isoformat string: '28-03-2026'` in `center_ops.py` `Core.collect()`.
Production holds 18 of 50 batches with `start_date` / `end_date` saved as DD-MM-YYYY (31 ISO, 1 empty). Preview has ISO only, so
iteration_98 never met that format. One such record failed every page, because all pages share `collect()`.

Changed
- `center_ops.py`: one reader `iso_date()` (YYYY-MM-DD, DD-MM-YYYY, DD/MM/YYYY; '' blank; None unreadable, logged). `collect()` turns
  start / end / assessment dates into ISO before any status, day-count or FY logic; work-order issue / expiry dates the same;
  the FY filter also matches DD-MM-YYYY start dates (regex in `batch_query`).
- `center_ops_actions.py`: uses the same reader (certificate FY, attendance import window); batch detail `raw` gives ISO dates to the edit forms.
- `server.py` (routes the pages call for one batch): `_batch_window()` used by attendance grid / summary / CSV and the attendance date
  check; extension-request date check; `PUT /batches/{id}` no longer treats the same day in the other format as a changed (locked) field.
- No stored record is converted and no import behaviour is changed.

Verified
- `backend/tests/test_center_ops_legacy_dates.py` (in-memory stand-ins, no database): 36 passed; failed before the fix with the same error.
- Preview, with ONE temporary old-format batch created and removed through the app's API: before = 500 on dashboard, 7 pages, export,
  batch detail, attendance grid / summary / CSV; after = all 200, dates shown correctly, FY filter includes it, attendance outside the
  batch dates refused, manager edit with untouched dates accepted, real date change on a locked batch still refused. Counts back to baseline.
- NOT verified: production itself (no access; needs redeploy). Accepting an extension request on an old-format batch (refusal path only).

Left as is, on purpose (decide with user)
- The 18 production batches are still stored as DD-MM-YYYY. Two older checks compare batch dates as text and can decide wrongly for them:
  the nightly end-date job / "Check ended batches" (`_auto_close_expired_batches`) and `_aadhaar_in_running_batches` (enrollment).
  Changing them changes which production batches get marked / blocked. Root fix = convert those records + make `/batches/bulk-commit` save ISO.
- Production `attendance` has no row with a `batch_id` (all 1,956 are staff attendance), so batch attendance shows "not recorded" there.

Notes for the next agent
- Production shapes survey: `/app/deployer-agent-docs/RCA_4fa56c42-d2f1-4971-b854-eb77f9ead6d9.MD`. Preview data is NOT representative of production.
- `backend/tests/test_center_management_pages.py` has tests that POST close / auto-close / PUT on existing preview batches. Run only the
  read-only ones: `-k "TestAllPages or TestCenterScoping or test_admin_get_closure_requirements or TestBatchExtensionRequestsRouteExists or TestFilters"` (28 passed).


## Portal window opens in its own browser tab (29 Nov 2026) — IN PREVIEW, NEEDS REDEPLOY
- User (production, JSDMS): portal window dialog cut the portal screen off and was slow.
- `pages/portalsync/LiveWindow.jsx` is now a full-page route `/portal-sync/window?account=<id>&label=<name>` (no Shell); Connect / Reconnect / Open portal window call `window.open` and the new tab does the `connect` call itself. "Hide tools" (`ps-live-panel-toggle`) gives the portal the full width. Close sends `close`, then closes the tab.
- New live action `resize` (router `ActionIn.w/h`, worker `set_viewport_size`, clamped 800-1920 x 500-1200): the background browser is drawn at the size of the tab's screen area. Clicks map by the picture's natural size.
- Speed: UI poll 700 ms -> 250 ms after each answer; worker loop pause 0.3 -> 0.1 s, after click 0.4 -> 0.15 s, after key 0.3 -> 0.1 s, typing 15 -> 8 ms/char; wheel sends the real scroll distance every 120 ms.
- Verified in preview with a temporary Sankalp account (removed after): new tab opens, picture = area size (1620x755 with tools, 1920x755 without), no sideways scroll, close works; `tests/test_portal_sync.py` 26 passed.
- NOT verified: logged-in JSDMS screens, and how fast it feels on production (not measured). Still a picture stream from a server browser through the India connection, so slower than a normal browser tab.
- Two temporary test accounts remain as soft-deleted rows in preview `portal_accounts` (label TEST_WINDOW).

## SEC-001 fix — uploaded files can no longer run in a reviewer's session (30 Nov 2026) — IN PREVIEW, NEEDS REDEPLOY
Reproduced first (preview): a file uploaded by a center_manager with claimed type `text/html` (also when named `.pdf`, which the approval
screens put in an `<iframe>` without a click) and an SVG ran their script inside the admin's logged-in page via `GET /api/files/view`.

Changed
- New `backend/stored_files.py`: `viewable_type(bytes)` (JPEG / PNG / GIF / WebP / PDF by signature) and `stored_file_response(bytes, filename)`.
  Real PDFs and pictures -> their true type, `Content-Disposition: inline`, `nosniff`. Everything else -> `application/octet-stream`,
  `attachment`, `nosniff`, `Content-Security-Policy: default-src 'none'; sandbox`. File name sanitised + `filename*` for non-Latin names.
- `server.py` `/api/files/view` returns `_stored_file_response(...)`; the uploader's `content_type` (file record and storage) is no longer used.
- Works for files already stored (decided at open time). No record, upload rule or frontend file was changed.

Verified (preview)
- `tests/test_stored_files.py`: 30 passed. Same 3 hostile test files after the fix: served as downloads, nothing renders or runs in the admin's page
  (iframe, blob fetch, `<img>`); real PNG (Hindi file name) and real PDF still `inline` with the right type.
- All 57 existing preview files fetched before/after (read-only), bytes identical: 16 real PDFs/pictures open the same way; 41 now download —
  33 `.txt`, 7 named `.pdf` whose bytes are the word "dummy" (test artefacts), 1 `.xlsx` (was a download before too).
- NOT verified: a PDF visibly rendering in the approval preview frame — the automation browser has `navigator.pdfViewerEnabled = false`
  and cannot display any PDF, so that check is inconclusive there. Headers are application/pdf + inline (same pattern as `/offer-letters/{id}/download`).
- NOT verified: production (needs redeploy).

Behaviour change to know: `.txt` (and any other non-PDF, non-picture file that a browser used to display) now downloads.

Not done, user to decide: restricting which file types can be UPLOADED. Several attachment inputs deliberately allow any type
(`accept="*/*"` in Quotations, no `accept` in Transactions / reimbursement / Bank Guarantee), so a type limit could stop real uploads.

Left in preview: 5 files named `TEST_SEC001_*` uploaded by test_center_manager (no delete route exists for uploaded files).
Unverified side note: `POST /api/me/staff-profile/photo` stores under `/api/objects/...`, which no route serves (404), and trusts a claimed
`image/*` type — no exposure today; if a serving route is ever added it must use `stored_file_response`.

## Mandatory Financial Year + Work Order on transactions — PHASE 1 (1 Dec 2026) — IN PREVIEW, NOT DEPLOYED
User choices: DEMO Work Order placeholder stays but is marked; Center mandatory on every entry (head-office spend goes on a "Head Office"
center the user creates); records already pending may still be approved / paid as before; only Admin + Accountant may change the suggested FY;
user also asked for a filter to find rows without FY / Work Order.

Built
- `backend/txn_mapping.py` (wired at the bottom of `server.py` into `_txn_map`): `resolve_fy`, `check_manual` (center + Work Order of that
  center + valid FY; center must be in the user's scope), `stamp` / `insert_one` / `insert_many`, `enrich`, `export`, `missing_query`,
  routes `/api/transactions/mapping/summary|auto|bulk|audit` (admin + accountant). Audit collection: `txn_mapping_audit` (append-only).
- `server.py`: `TransactionIn.financial_year`; `TransactionOut.work_order_name / work_order_fy / work_order_is_demo / fy_source`;
  `_txn_list_query` shared by `GET /transactions` (+ `missing=fy|wo|any|placeholder`) and `GET|POST /transactions/export?format=csv|xlsx`
  (31 columns, all matching rows, formula-safe); create / edit / CSV import go through `check_manual` (all types incl. investment);
  17 `insert_one` + 1 `insert_many` system-made sites now call `_txn_insert_one / _txn_insert_many`; `backfill-financial-year` skips
  `fy_source == "manual"`; `WorkOrderOut.is_demo`.
- Frontend: `pages/Transactions.jsx` (FY column, Missing / Placeholder badges, `filter-missing`, FY field in the form, center + Work Order
  required for every type, CSV + Excel server export, Assign dialog sets FY / Work Order through the audited route),
  `pages/txn/MappingReview.jsx`, `lib/fy.js` `fyForDate`, `pages/Stock.jsx` quick-add needs a center.

Tested
- iteration_99: 31 API tests (`tests/test_fywo_phase1_api.py`) + UI checks passed; preview counts unchanged afterwards.
  Its one finding ("legacy DEMO Work Orders lack is_demo") was checked against the DB and is NOT correct — all 4 carry `is_demo: true`;
  the real gap behind it was that `GET /work-orders` did not return `is_demo`, so the picker never said "Placeholder". Fixed.
- `tests/test_txn_mapping.py`: 25 passed (FY rules, export safety, `stamp`).
- NOT run end-to-end by anyone: the real system-made flows (payroll pay / batch pay / reopen / delete, reimbursement pay, advance release /
  settle, approvals that create a transaction, milestone receive, fooding receive, mess receipt, milestone regenerate). Only the shared
  `stamp` step is tested. Also not exercised: accountant role, UI bulk Assign with FY / Work Order, replacing a placeholder Work Order,
  Stock quick-add, export for a center-restricted user, "Fill these now" (apply) on real data.
- Production data shape for transactions is UNKNOWN (two read-only survey requests to the deployer returned only a fragment).

Deliberately lenient in phase 1: a system-made row whose source has no center is saved with FY and NO Work Order (shown as Missing) rather
than blocking a payment half-way. Global FY switcher / dashboards still filter by DATE, so a row given another FY by an Accountant shows
that FY in the column but is still found under its date's year.

Left in preview: 6 `txn_mapping_audit` rows from test transactions that were deleted; 2 users with TEST_FYWO in the email.


### Production transaction survey (read-only, 1 Dec 2026) — `/app/deployer-agent-docs/RCA_32655528-26d0-41da-a444-857f11ef29ae.MD`
- 576 transactions, all dates ISO, all have a center. FY missing on 430 (fillable from date). Work Order missing on 154:
  6 auto-fillable (center has one real Work Order), 11 need a manual choice (2+ Work Orders), 137 on centers with no real Work Order
  (16 of 24 centers have none). 5 rows sit on a DEMO Work Order. A "Head Office" center already exists. 2 accountants, 2 admins.
- Old rows are not blocked from approve / pay; they are only asked for Center + Work Order when someone edits them.


### Mess goods receipt: Work Order + Remarks + Financial Year mandatory, carried into the transaction (1 Dec 2026, preview only)
Request: "work order, remarks aur FY ko mandatory kare jo transaction me bhi add hona chahiye".
- `server.py` `mess_create_receipt`: refuses (400) a receipt with no Work Order, a Work Order that does not exist or belongs to another
  center, remarks shorter than 3 characters, or an invoice date that is not a date. FY comes from the invoice date via
  `_txn_map["fy_for"]` (new in `txn_mapping.py`); another FY is accepted only from Admin / Accountant (403 otherwise). Receipt stores
  `financial_year`, `fy_source`, `work_order_id`, `work_order_no`, `remarks`.
- `_mess_post_receipt` (receipt approval -> expense transaction) copies FY, fy_source, Work Order and remarks. `TransactionOut` has `remarks`.
  Payment approval code is unchanged (it only sets center / partner / paid fields on the same transaction).
- Receipts created before this (no Work Order / remarks / FY) still approve: the transaction gets the FY of the invoice date and the center's Work Order.
- `MessManagement.jsx` ReceiptDialog: Work Order (required), Financial Year (`receipt-fy`, locked unless Admin / Accountant, follows the
  invoice date), Remarks (required); receipt card shows `receipt-fywo-{id}`. `Transactions.jsx`: detail drawer shows `drawer-remarks`;
  export "Remarks" column now prefers the transaction's remarks.
- Checked: API refusals, center manager + admin create, FY rule (center manager 403, admin manual year), form in the browser as admin and
  as center manager, approval -> transaction (FY / Work Order / remarks) in table, drawer and export, old pending receipt approval, stock.
  `tests/test_mess_receipt_mapping.py` (new, 9) + `tests/test_txn_mapping.py` (25) pass; `test_mess_payment_partner_fix.py` and
  `test_mess_unit_engine.py` payloads updated, their receipt tests pass (8).
- NOT run: payment approval end-to-end after the change (`test_raise_and_approve_payment_marks_same_txn_paid` debits the only bank account
  in preview, "Mashara Utkarsh Current A/C- 1140" — do not run it without the user's OK); accountant login on the Mess form; testing agent.
- `tests/test_mess_module.py` and `tests/test_mess_phase2_approval.py` are stale (their receipts have no attachment, Work Order or remarks) — not updated.
- Hazard seen while testing: a receipt whose attachment dict has no `id` (only possible through the API, the form always uploads) makes a
  transaction that `GET /transactions` silently skips ("Skipping unserializable transaction" in the log).
- Left in preview: 5 TEST-MESSFY receipts + 1 stock row + ledger rows on a deleted test center, user `test_messfy_cm@x.com` (deactivated),
  ~100 notifications; from pytest on TEST_iter28_C_5f3eac: a "DEMO Work Order", receipt TEST-IT89-* (approved, Rs 500 transaction, +10 kg rice), 3 rejected receipts.


### Quotation + Payment Request: mandatory fields, Vendor-Master-only vendors, auto-inheritance (1 Dec 2026, preview only)
Request: full Quotation & Payment Request enhancement spec + "Payment request, advance aur vendor payment ke forms me bhi Work Order, FY aur Remarks zaroori karo, Mess ki tarah".
User choices: ONE payment request per quotation (unchanged); excess over the approved amount always blocked, only an Admin/Accountant
revised approval raises the ceiling; a missing vendor only gets a "register it in Vendor Management" message (no in-form request);
header FY prefills but must match the document date's FY (Admin/Accountant may pick another); mandatory on Quotation, Payment Request,
Advance Request, Advance Release/Settlement and Mess supplier payment.
- `server.py` new shared gates: `_require_work_order` (used by quotation, advance, mess), `_quotation_vendor` (Vendor Master only -
  missing / unknown / inactive / out-of-center vendor -> 400, not visible to the user -> 403), `_quotation_mandatory`
  (description, vendor, Work Order, >=1 attachment, remarks >=3, FY via `_txn_map["fy_for"]`), `_quotation_approved_amount`,
  `_validate_payment_docs` (payment's own remarks + proof; inherited quotation docs do not count), `_assert_payment_within_approved`.
- `POST /quotations` + `/quotations/{id}/resubmit`: all of the above enforced; free-text `vendor_name` is ignored and replaced by the
  master's name; stores `date`, `financial_year`, `fy_source`, `remarks`, `vendor_id`, `vendor_gst/pan`, `vendor_bank`. An Accountant's
  FY override survives a creator's resubmit.
- `POST /quotations/{id}/revise-amount` (admin/accountant): `revised_amount` + `amount_revisions[]` audit + notifies the raiser.
- `POST /payments` + resubmit: inherits FY / Work Order / category / vendor+bank / description / purpose / delivery date /
  `quotation_remarks` / `approved_amount` / `inherited_attachments`, auto-fills blank payee bank fields from the master, needs its own
  remarks + proof, and refuses an amount above the approved (or revised) amount.
- `GET /quotations` adds `approved_amount`, `paid_amount_total`, `pending_payment_amount`, `available_amount`, `mapping_complete`
  and an `incomplete=true` filter; new `GET /quotations/export.csv` (25 columns incl. FY, Work Order, Vendor ID, remarks, payment position).
- Payment approval -> expense transaction now also carries `financial_year`, `fy_source`, `vendor_id`, `remarks`, `quotation_remarks`.
  `payment_voucher.py` PDF gained a Financial Year + Work Order meta row and a REMARKS / JUSTIFICATION block.
- Advances: `POST /advance-requests` needs center (in scope), Work Order, remarks and takes the FY (admin/accountant may override);
  release needs remarks always plus UTR + proof for bank/UPI/cheque and stamps FY + remarks on the transaction; settle needs remarks.
- Mess `raise-payment`: remarks + proof mandatory, UTR for bank/UPI/cheque, inherits the receipt's FY / Work Order / remarks and writes
  `payment_remarks` + `transaction_ref` onto the linked expense transaction.
- Pending-approvals inbox summary now carries `financial_year`, `work_order_no`, `remarks`, `quotation_remarks`, `inherited_attachments`;
  `PendingApprovals.jsx` shows an "approval-mapping-block".
- `Quotations.jsx`: FY select first (locked unless admin/accountant), red asterisks on all mandatory fields, searchable Vendor-Master
  picker (manual entry removed) + Vendor Management hint, Work Orders filtered by center + FY, mandatory remarks + attachment, payment
  dialog with a locked inherited block, 4-box amount summary and mandatory payment remarks/proof, Revise Amount dialog, FY column,
  NEEDS REVIEW badge + filter, Export CSV. Row now shows the approved (revised) amount and only non-rejected payment data.
- `Advances.jsx`: FY / Center / Work Order / Remarks mandatory on the request; release and settlement validations.
  `MessManagement.jsx`: Raise Payment dialog gained inherited FY/WO line, UTR, remarks and proof upload.
- Tests: new `tests/test_quotation_payment_mandatory.py` (21 pass) + `test_phase90_wo_quotation_linkage.py` and
  `test_mess_payment_partner_fix.py` updated to the new contract; `test_fywo_phase1_api.py`, `test_mess_receipt_mapping.py`,
  `test_center_isolation_sec.py`, `test_center_isolation_writes_sec.py`, `test_iter80_fy_phase2.py` all green.
  Testing agent iteration_100: 15/16 frontend flows pass (center-manager UI flow blocked — that account's company has no finance module).
- Known / not fixed: Release Advance dialog overflows horizontally with a long bank-account label; "Revise Amount" stays available while a
  payment is in approval; deleting a quotation leaves rejected payment rows orphaned; NEEDS REVIEW badge does not say which field is missing.
- Stale legacy tests (old contract, not updated): `test_mess_module.py`, `test_mess_phase2_approval.py`, `test_iter34_quotation_payment.py`,
  `test_iter38/39/41/42/43/44` (these also fail on a pre-existing CSRF-header issue in their own harness).

## 2026-12-01 — Income & Billing Management System (Phases 1-12)
New backend package `/app/backend/income/` (core, ledger, billing, fooding, receipts, analytics,
migration, router) mounted from `server.py`; all routes under `/api/income`. Reuses the existing
Work Orders, Batches, Candidates, Attendance, Assessment, Placement, approval chains, invoices and
transaction ledger — no duplicate masters, no parallel approval engine.
- Work Order Billing Configuration with versioned, date-effective policies (`wo_billing_policies` +
  `wo_billing_policy_versions`): training method, milestone split (validated to 100%), eligibility
  rules, recovery rules, uniform, assessment fee, fooding/residential rates + manday cap, GST/TDS
  per component, payment due days. Finalized bills keep an immutable policy snapshot.
- Candidate Billing Ledger (`candidate_billing_ledger`) built from real batch data; per candidate
  stage, attendance %, result, placement verification, eligible vs billed per component, recovery.
- Milestone billing engine: 1st/2nd/3rd + uniform + assessment, failed-candidate recovery against the
  actual 1st-milestone billed amount, GST/TDS split, Work Order value guard, supplementary bills.
- Duplicate prevention: unique `candidate_billing_claims (candidate_id, claim_key)` and
  `manday_claims (candidate_id, date, component)` + open-draft reservation, so a candidate/manday
  can never be billed twice, even by two users at once.
- Attendance-driven fooding/residential: Daily Mandays Register, day verification gate, manday cap,
  shortfall vs maximum possible.
- Draft -> submit -> existing configurable approval chain (`income_invoice`) -> invoice of record.
  Remarks + attachment mandatory on every bill and receipt.
- Payment Received: receipts with multi-invoice allocation, actual TDS/GST-TDS/other deductions,
  outstanding = gross - bank - actual TDS - deductions, aging buckets, follow-ups, reversal that
  rolls back invoice balances, TDS rows and the finance transaction.
- TDS Receivable register with Form 16A / 26AS reconciliation; recovery register with authorised
  reversal; credit/debit notes; invoice cancellation that releases candidate claims.
- Dashboard (18 KPIs, 10 charts), profitability by company/project/WO/center/batch, 25 CSV reports,
  audit trail of every action.
- Historical migration (`/income/migration/*`): preview of legacy `batch_payments` / legacy invoices,
  locks already-billed milestones (claims + ledger) so history is never re-billed, flags mismatches
  as "Verification Required" with a CSV exception report. Nothing historical is edited or deleted.
- Frontend: new `/income` module (`/app/frontend/src/pages/income/`) with 14 tabs — Dashboard,
  Milestone Billing (+ bill wizard), Fooding & Mandays, Bills & Approvals, Invoice Register,
  Payment Received, Outstanding, TDS Receivable, Recovery, Candidate Ledger, Billing Setup,
  MIS & Reports, Data Migration, Audit Trail. Registered in `erp/registry.js` under Finance ->
  Income & Billing (menu key `finance.income_billing`) and in Center -> Milestone Readiness.
- Tests: `tests/test_income_billing.py` (23 pass — all five mandated calculation cases, duplicate and
  Work-Order guards, approvals, receipts/TDS, migration) and `tests/test_income_security.py` (4 pass —
  anonymous block, no-center isolation, role restrictions, centre filter validation).
- Testing agent iteration_101 (frontend): all 14 tabs render, full billing -> approval -> invoice ->
  receipt -> TDS flow verified with exact figures. Fixed from that report: duplicate fooding bill while
  the first was still in approval (now reserved by open drafts), income bills showing no amount/purpose
  on Pending Approvals (summary now carries amount, purpose, description + an "Income Bills" tab), and
  unmarked attendance days being counted as absences in the mandays shortfall.
- Known / not fixed: MIS group-by dropdown lists "Work Order" twice; one center row in profitability
  shows a UUID instead of a name; readiness amounts stay ₹0 until a batch ledger is built; income tab
  bar clips on narrow screens; invoice type column shows the raw key; receipt numbers read "RC/RCPT/...".

## 7 Dec 2026 — Documents Studio (Phase 105)
- New module `Administration → Documents Studio` (`/documents-studio`): employer master (separate from
  the ERP Company Master), blank-letterhead PDF library, visual placeholder designer, dynamic Excel
  data templates, bulk PDF generation (manual or per-row automatic employer selection), validation
  report, run approval, ZIP downloads, photo manager, private originals vault, settings and audit.
- Backend package `backend/docstudio/` (PyMuPDF overlay on the employer's own PDF, background runs with
  progress and retry) mounted at `/api/docstudio`; frontend `pages/DocumentsStudio.jsx` + `pages/docstudio/`.
- Tests: `backend/tests/ds_flow.py` (47 pass), `backend/tests/ds_publish.py` (9 pass), testing agent
  iteration_104 for the UI.
- Fixed from iteration_104: previewing a published template no longer turns it back into a draft
  (published layout is kept in `published_placeholders` and is what documents print); the Generate tab
  ignores stale template-list responses so the dropdown always matches the chosen employer; a DRAFT run
  now explains why it cannot be approved.
- Studio test data created by the automated checks was cleared afterwards; the 8 built-in document
  types remain.

## 7 Dec 2026 — Monthly IN-OUT Report Generator (Phase 106)
- New `/inout-report` module under Administration → Documents Studio: configuration from the ERP
  centre/batch masters, Excel-paste trainee grid (500+ rows), automatic month calendar with weekly
  offs and holidays, session timing engine (IN inside the opening window, OUT 4–5 h later, same
  IN+OUT pair capped at 25% per date), configurable absent days, A4/A3/Legal PDF in the official
  tabular layout, Excel export, print, corrections with a mandatory remark, verification, history
  and audit trail.
- Backend `backend/inoutreport/` at `/api/inout`; PDF rendering batched through TextWriter/Shape
  (1,000 trainees × 31 days in ~12 s).
- Tests: `backend/tests/ior_flow.py` (52 pass). Test data was cleared afterwards.
- Also fixed in this pass: en dashes in PDF watermarks printed as "?" with the base-14 fonts
  (DRAFT / PREVIEW / SAMPLE / DEMO notes now use a plain hyphen).

## 7 Dec 2026 — Twilio WhatsApp switched to the registered production sender (Phase 107)
- Root cause 1: `TWILIO_WHATSAPP_FROM` was `whatsapp:+14155238886` (Twilio's shared sandbox) and the DB
  sender override was empty, so every WhatsApp message left on the sandbox and failed with 63015
  ("recipient has not joined the sandbox").
- Root cause 2: automatic approval messages were sent as free text with no ContentSid, which a
  registered WhatsApp Business Sender cannot use to start a conversation (63016).
- Verified on the Twilio account: `whatsapp:+15558346360` is ONLINE with profile "Mashara Finance";
  the sandbox sender is OFFLINE; the account (My First Twilio Account) is active and owns both.
- Switched the live sender through the existing DB override (preview now reports
  `whatsapp_mode: production`, sender ONLINE). `TWILIO_WHATSAPP_FROM` still has to be updated in the
  secret store for production.
- `twilio_service`: added `SANDBOX_SENDER`, `is_sandbox()`, `whatsapp_mode()`; WhatsApp sends from the
  sandbox number are now hard-blocked and logged (`sandbox_blocked`) — never a silent fallback. Every
  result and log row now carries sender, recipient, ContentSid and the Twilio error.
- `server.py`: event → approved ContentSid registry (`WA_TEMPLATE_DEFAULTS`, stored in
  `notification_settings.id='wa_templates'`) used by all six automatic events (new request, approved,
  rejected, sent back, payment completed, pending reminder); new `GET/PUT /api/notifications/templates`;
  `/api/notifications/config` now reports mode, live sender status, business profile and account state.
- `Notifications.jsx`: production/sandbox badge with live sender status, sandbox banner only while the
  sandbox is configured (and reworded as "blocked"), event → template mapping panel, template picker
  with body preview and variable inputs in the manual send card, and a result box showing Message SID,
  from, to, status and error.
- Delivery proof so far: SID `MMcf1ccf8dc38b06b21ca32b7da6390297`, from `whatsapp:+15558346360`,
  template `mashara_new_request`, status **sent**. A delivery to a real opted-in handset is still
  pending a number from the user.
- Note: the five approved Mashara templates contain no `{{n}}` variables, so automatic messages carry
  fixed wording; request details need new variable templates in Twilio's Content Builder.

### 2026-12-07 (later) — WhatsApp production sender: env saved, Meta-side blocker found
- `TWILIO_WHATSAPP_FROM` saved as `whatsapp:+15558346360` in the secret store (test + live slots);
  backend restarted, `/api/notifications/config` now reports `env_is_sandbox: false`,
  `whatsapp_from_env: whatsapp:+15558346360`, mode `production`, sender ONLINE, profile "Mashara Finance".
  Production will pick it up on the next publish.
- Fixed `TestReminderCron::test_cron_returns_202`: `/api/cron/wa-reminders` now returns HTTP 202
  (`status_code=202`) per the platform cron ack contract. Full suite: **19 passed**.
- REAL DELIVERY IS BLOCKED BY META, NOT BY THE APP. Every send from the registered sender to a real
  handset fails with Twilio **63112 = "Meta disabled the WhatsApp Business Account connected to this
  Sender"** (also raised when Meta business verification is incomplete/pending).
  Proven outside the app: a raw Twilio REST send (`MMd3737f08ec83c69c71dbe1cdc75979aa`,
  ContentSid `HX85ad…645`, from `whatsapp:+15558346360` → `whatsapp:+9197966…`) also failed 63112.
  Twilio side is clean: sender ONLINE, 250 customers/24h, WABA `1827093635286227`, no offline reason,
  templates approved. The earlier "sent" SID went to the dummy number +919876543210.
  Owner action (Meta side): Meta Business → Security Center → complete business verification; check
  WABA notifications in WhatsApp Manager; if the number was re-registered, disable 2FA in WhatsApp Manager.
- `Notifications.jsx`: red "Meta-side blocker — Twilio error 63112" banner (shown when any recent log
  has 63112) plus a per-log 63112 hint.

### 2026-12-08 — Approval modal: centralized responsive ApprovalDialog
- Root cause of the cramped/overflowing approval popup: shadcn `DialogContent` defaults to
  `max-w-lg` with NO max-height and no internal scroll. `PendingApprovals` passed only
  `className="rounded-none"`, so long requests (payee + FY/WO + attachments + remarks) grew past the
  viewport and the header, remarks box and Approve/Reject buttons were pushed out of reach.
- NEW `frontend/src/components/ApprovalDialog.jsx` — one modal for every approval surface.
  Desktop 95vw / max 1600px / max-h 92dvh, mobile full-screen 100dvh with safe-area padding,
  Maximize+Restore (desktop only), sticky header (title · request id · type · pending level ·
  current action · centre · close), scrolling middle, sticky footer. Exports `ApprovalColumns`
  (55/45 split, each column scrolls independently via a flex chain + `min-h-0` — never `h-full`
  under an `h-auto`+`max-h` parent, that clips) and `ApprovalBody` (single column).
- NEW `frontend/src/components/ApprovalDocs.jsx` — right-hand documents panel: chips for bills,
  quotation docs and payee proofs, single preview pane, zoom 50–300%, full-screen overlay
  (portalled to body + `pointer-events-auto` because Radix sets `body{pointer-events:none}`;
  capture-phase Esc closes only the preview), download and open-in-new-tab.
- `PendingApprovals.jsx`: act dialog rebuilt on the new component — left column keeps every existing
  block (summary, line items, payee, FY/WO, prior approvals, Paid By / Partner / Bank, payroll
  breakdown and one-screen Approve+Pay), right column owns all attachments; remarks + Close /
  Send Back / Reject / Confirm moved into the sticky footer; new `switchAction()` switches the
  mode in place (re-loads payers/bank/payroll batch) while keeping typed remarks. Bulk dialog
  converted to `size="compact"`.
- `CheckIn.jsx` My-Approvals modal and `ApprovalTimelineModal.jsx` moved to the same component.
- `confirmAct()` / `/api/approvals/act` / permissions / attribution rules untouched — UI-only change.
- Verified at 1920×1080, 1366×768, 1280×720, 1024×768, 768×1024, 390×844, 360×640 and at 80/100/125/150%
  zoom: header+footer always reachable, only the middle scrolls, background scroll locked, no
  horizontal overflow; image + PDF previews, zoom, full screen, download and the approve /
  reject / send-back / bulk flows all pass (no duplicate approvals).

### 2026-12-08 — SEO fixes for the public pages (6 audit findings)
- NEW `frontend/src/components/Seo.jsx` — per-route title, meta description, robots, canonical
  (always `https://finance.masharaskills.com…` so preview never competes with prod), Open Graph,
  Twitter card and optional JSON-LD. No new dependency.
- NEW `frontend/src/pages/PublicHome.jsx` — real public landing page served at `/` to signed-out
  visitors (`HomeRoute` in App.js: `user ? Shell+ErpHome : PublicHome`). H1 "Finance, payroll and
  approvals for skill training centres", 483 words, module grid, request lifecycle, who-uses-it,
  SoftwareApplication JSON-LD. Fixes the `/` vs `/login` duplicate-content finding.
- NEW `frontend/src/components/SeoContent.jsx` — distinct ~330-word copy block appended to
  /login, /register and /forgot-password (what the account opens, approvals, reset steps, security).
  Word counts now: / 483, /login 409, /register 345, /forgot-password 368.
- Unique titles (52–56 chars) and descriptions (154–159 chars) on all four pages; `index.html`
  fallback title/description updated too.
- `/register` H1: the `<h2>` "Create account" became the page `<h1>` (data-testid=register-h1).
- NEW `frontend/public/sitemap.xml` (4 URLs, correct sitemaps.org namespace) + `robots.txt` now
  carries the `Sitemap:` line. Both verified 200 with the right content types.
- Logged-in `/` still renders the ERP module home (verified) with a noindex workspace title.
- PENDING: the Google Search Console verification meta tag — the token was masked in chat, so a
  secure card was requested for `REACT_APP_GOOGLE_SITE_VERIFICATION` (frontend). `secrets_list`
  shows it is still unsaved, so the tag is NOT in index.html yet. Once saved, add
  `<meta name="google-site-verification" content="%REACT_APP_GOOGLE_SITE_VERIFICATION%" />`
  to `public/index.html` and redeploy.

### 2026-12-09 — Resigned staff can no longer log in (auth gate)
Root cause (three gaps, all in `backend/server.py`):
1. `POST /api/auth/login` only checked the password — it never looked at `users.is_active`
   and never at the staff record, so a resigned employee could sign in normally.
2. `get_current_user()` also ignored `is_active`, so an already-open Staff App session stayed
   alive until the JWT expired even after the account was archived.
3. Marking an employee as resigned only writes `staff.exit_date` (HRMS derives the RESIGNED
   badge from it) — nothing propagated that to the linked `users` row.
Fix (existing custom JWT auth kept as-is, per the clerk-auth existing-auth recipe):
- `get_current_user` → 401 "Account deactivated" when `is_active is False` (open sessions die at once).
- `/auth/login` → 403 with the employee name and exit date when a linked staff row has
  `exit_date <= today (IST)`, and the user row is locked in the same step; a separate 403 for
  manually archived accounts. Both outcomes are written to `login_logs`
  (`reason: staff_exited` / `account_inactive`).
- New helpers next to the role helpers: `_exited_staff_for_user`, `_sync_user_active_with_exit`
  (sets `is_active=false, deactivated_reason="staff_exit"`; clearing the exit date restores only
  accounts we locked) and `_is_last_active_super_admin` — the single remaining Super Admin is never
  auto-locked, so the owner can't lock the whole company out by marking himself resigned.
- `PUT /staff/{sid}` propagates resignation / rejoining to the login immediately.
- `POST /staff/{sid}/generate-login` refuses to create a login for an exited employee.
- Startup hook `_lock_exited_staff_logins()` backfills everyone who resigned before this existed
  (idempotent) — this is what closes the Shailendra Kumar case in production.
- Frontend: `lib/api.js` response interceptor bounces a mid-session 401 "deactivated" to
  `/login?reason=deactivated`, and the login page shows that reason as a toast.
Verified with `backend/tests/resign_gate.py` (7/7): active staff logs in → mark resigned →
open session 401 → fresh login 403 with the exact message → generate-login blocked 400 →
exit date cleared → login works again → admin never affected. UI toast verified in the browser.

### 2026-12-11 — Multi-company Phase 1: Company backbone
Approved plan: company backbone first · email invitation · MFA only on new device/IP (NOT built yet)
· auto-map from relationships with a review queue · isolation in report mode first.
NEW backend package `backend/tenancy/` (mounted in server.py, nothing moved out of existing modules):
- `resolver.py` — company derivation: forward hops (company_id → center → project → work_order →
  batch → partner → user/creator) and REVERSE hops (most common company among the children that
  point back: work_orders/transactions/batches/staff). PASS_ORDER maps parents before children.
- `backfill.py` — `analyze()` dry run (per collection: total / already mapped / derivable /
  needs review / derived-from breakdown), `apply()` writes `company_id` + `company_mapped_by` +
  `company_mapped_at` and queues the rest in `tenancy_review`, `resolve_review()` for manual
  assignment. `review_queue()` auto-closes items whose record has since been mapped.
- `guard.py` — single-record cross-company access on /api/{centers,projects,work-orders,batches,
  candidates,staff,payments,transactions,reimbursements,advances,quotations,partners,vendors}/{id}.
  `tenancy_settings.mode` = report (log to `tenancy_violations`) or strict (403). Super Admin exempt.
- `admins.py` + `router.py` — Company Admin Management: list/create/edit/assign company/activate/
  deactivate/suspend/reset password/resend invitation/login history/activity log/module access.
  Auto Admin ID `<COMPANYCODE>-CA00N`, single-use 7-day invite tokens (`admin_invites`, sha256),
  every action written to `audit_log` (scope company_admin). Suspension sets is_active=false so the
  open session dies on the next request (reuses the exit-lockout check in get_current_user).
- `email_utils.send_admin_invite_email()` — branded invite / reset mail via Resend (verified sending).
server.py changes: `check_menu_permission` honours `users.module_access` for company_admin;
`/auth/me/permissions` now builds the company_admin map from module_access (empty = all) and always
grants the `erp.*` workspace shells + dashboard — without this a Company Admin saw "No module is
assigned"; menu middleware projection now fetches module_access.
Frontend: `pages/CompanyAdminManagement.jsx` (Super-Admin-only, role guard) with tabs
`compadmin/AdminsTab.jsx`, `MappingTab.jsx`, `IsolationTab.jsx`; public `pages/AcceptInvite.jsx`
at `/invite/:token`; nav item `a-company-admins` under Administration → Users & Access.
Preview migration result: 2,659 records scanned, 1,470 mapped on the first apply (centers 41,
projects 47, partners 54, batches 28, candidates 112, staff 85, payments 39, quotations 58,
reimbursements 78, transactions 925), review queue 114 after auto-close. Re-running apply maps more
because children can then see their parents.
Tests: `backend/tests/tenancy_phase1.py` all PASS (isolation, no self-promotion, module gating,
suspension, invitation) + frontend iteration_106 (~85% → the two HIGH findings fixed).
STILL OPEN for Phase 2: list-endpoint company filters, Company Admin dashboard, Super Admin platform
dashboard, admin MFA on new device/IP, notification routing by company, exports/PDF scoping.

### 2026-12-11 (later) — Fix: "Network Error" on the Company Admin invitation page
Root cause: the emailed invite link pointed at `https://invest-analytics-24.emergent.host`
(built from `PUBLIC_APP_URL`), while the deployed frontend calls the API on its own
`REACT_APP_BACKEND_URL` host. The call was therefore cross-origin and `*.emergent.host` was NOT in
the CORS allowlist (`CORS_ORIGINS` / `_default_origins`), so the browser blocked
`GET /api/auth/invite/<token>` and axios surfaced the generic "Network Error".
Fix (both layers):
- `server.py` CORS: added `allow_origin_regex=r"https://[a-z0-9-]+\.(preview\.emergentagent\.com|emergent\.host)$"`
  alongside the existing allowlist. Verified: `.emergent.host` origin gets
  `access-control-allow-origin` + credentials, `evil.example.com` gets none.
- `tenancy/router.py` + `admins.py`: invite / reset links are now built from the Super Admin's own
  browser origin (`Origin`, else `Referer`, else `PUBLIC_APP_URL`), so the invitee always lands on
  the same host the API is served from — same-origin, no CORS involved.
- `AcceptInvite.jsx`: a connection failure now says "Server se connect nahi ho paya… link abhi bhi
  valid hai" with a Try again button instead of the raw "Network Error".
Verified in preview: create → link uses the caller's host → invite check 200 from that origin →
accept → login 200. Links already emailed keep working (CORS regex covers them).
Needs a publish to reach production.

### 2026-12-11 — Invitation emails now always carry the branded domain
`CANONICAL_APP_URL=https://finance.masharaskills.com` added to `backend/.env`; `tenancy/router.py`
`_origin()` rewrites any non-preview origin (including the default deploy host
`invest-analytics-24.emergent.host`) to that canonical URL, so every "Set my password" link in the
email opens the production site. Preview keeps its own host so test invites still resolve against
the preview database.
Verified: from .emergent.host → finance.masharaskills.com, from the custom domain → same,
from preview → preview, with no Origin header → canonical.

## 11 Dec 2026 — Unified Super Admin / Company Admin (hardening pass)
- Company Admin now opens every Center Management page (role-perm map + `center_ops.is_role` treat it as admin-level inside its company).
- Added central read filter `_company_read_filter`/`_apply_company_read`; applied to batches, payments, quotations, work orders, vendors, offer letters, payment vouchers, entity mappings (+options/audit), stock, assets, asset transfers, employee transfers, approval chains, bank transactions, income filters.
- Approvals: company-level bypass with company post-filter and per-record company check in `_user_can_act_on_request`.
- `PATCH /auth/users/{id}`: a Company Admin can no longer edit any administrator account.
- Payroll role set + transaction auto-approve/edit/delete admin paths include `company_admin`.
- UI: subscription admin calls and "centers mapped to you" wording gated for Company Admin.
- Tests: unified_admin 47/47, supplement 21/21, attendance security 2/2. Audit report at `memory/UNIFIED_ADMIN_AUDIT.md`.

## 15 Dec 2026 — HRMS Phase 1: Department & Designation + Reporting Manager (PLANNED → live)
- New backend package `backend/hrms/` (core/org/reporting/router) mounted at `/api/hrms`, with new menus `hr.org` + `hr.reporting` in MENU_REGISTRY and the API→menu map.
- Department Master: auto code DEPT-000N, parent hierarchy (circular parent blocked), department head, active/inactive, duplicate-name block, delete blocked while employees/designations/sub-departments are linked, reassign-and-deactivate flow, Excel/PDF export, CSV/XLSX import.
- Designation Master: auto code DESG-000N, department mapping, grade, level 1-20, reports-to designation, job responsibilities, same protection/export/import set.
- Organisation chart: department → sub-department → designation tree with live employee counts, plus `POST /api/hrms/org-backfill` that builds the masters from the department/designation text already on staff records (idempotent; 10 designations + 83 employees linked on the main company).
- Reporting Manager: primary (existing `staff.reports_to_id`), secondary, functional, escalation manager, department head (from the master), effective dates, bulk mapping, temporary delegation, full change history (`reporting_history`), reporting chart, team endpoint, Excel/PDF export. Self-reporting, circular chains, exited managers and cross-company managers are rejected.
- Every write is audited in `hrms_audit` with previous → new values; in-app bell notifications to the employee and the new manager.
- Company isolation: a user with a company_id never reaches outside it (even through a shared centre); records stamped with another company are never returned; department heads and imported head codes must be inside the caller's scope.
- Staff create/edit now keeps `department_id` / `designation_id` in step with the text fields, so master counts include new and edited employees.
- Fixed `/api/staff` 500 caused by legacy rows without `created_at` (StaffOut now tolerates it).
- Frontend: `/hrms/organisation` and `/hrms/reporting` (purple HRMS theme), shared `components/hrms/*`; PLANNED badge removed for these two items only.

## 2026-12-15 — HRMS Phase 2: Performance & Exit menu activated
- New backend modules: `hrms/appraisal.py` (KPI/KRA master, cycles, launch, self-appraisal,
  manager + HR review, management approval, outcomes, salary revisions, exports),
  `hrms/exits.py` (separation lifecycle, approvals, notice period, handover, 10-item
  department clearance, exit interview, LWD revision, withdrawal, relieving/experience
  letters), `hrms/settlement.py` (auto-computed F&F from payroll/attendance/leave/
  advances/reimbursements/assets + gratuity, PF, ESI, TDS, notice recovery; HR →
  finance → management verification, partial payments, duplicate-payment prevention,
  finance ledger entry, F&F statement), `hrms/settings.py` (company statutory policy +
  .docx letter templates), `hrms/letters.py` (template rendering, letter register).
- New screens: `/hrms/appraisal`, `/hrms/exit`, `/hrms/settlement`, `/hrms/hr-policy`;
  registry PLANNED badges removed for Performance & Appraisal, Resignation & Exit and
  Full & Final Settlement.
- Daily platform cron `hrms-daily` applies due salary revisions and reminds HR about
  notice periods and self-appraisal due dates.
- Verified end to end by API script: appraisal chain with a 10% increment applied to the
  employee master; exit chain through clearance and exit interview; settlement with
  gratuity, notice recovery and asset recovery, partial payment, overpayment blocked,
  full payment closing the separation.
- Security hardening after testing report iteration 2: new `core.assert_record_scope`
  guard applied to every appraisal, separation and settlement mutation — a user of one
  company can no longer review, adjust, approve, pay, withdraw or reject another
  company's records (15/15 cross-company attempts now return 403).

## 2026-12-17 — Branded domain in every outbound link
- Added `/app/backend/app_links.py::public_base()`: returns `CANONICAL_APP_URL`
  (https://finance.masharaskills.com) for every emailed/messaged link, keeps the preview
  host only for preview origins, falls back to `PUBLIC_APP_URL`.
- Routed through it: staff credential email check-in link, resend credentials, entity
  (centre/partner/company) credential email, WhatsApp + SMS approval links, bank-guarantee
  expiry alert, trial-expiry reminder, MIS weekly digest, company-admin invite links,
  tenancy portal URL. Twilio signature validation intentionally still uses `PUBLIC_APP_URL`.
- Removed the two hardcoded `https://finance.masharaskills.com` strings in favour of config.
- Verified in preview: invite link returns the branded host even when the request arrives
  with `Origin: https://invest-analytics-24.emergent.host`.
- Production shows the old host until the app is republished.

## 2026-12-25 — User Management: ACTIVE / INACTIVE badges + account activation
- `/users` table now carries a Status column: green **ACTIVE** badge (white text) and red
  **INACTIVE** badge (white text) with the reason underneath — Archived, Resigned / exited,
  Suspended, Set inactive, Invite pending.
- New `POST /api/auth/users/{uid}/activate` (Super Admin; Company Admin inside own company,
  never for administrator accounts) brings an archived / exited / suspended login back:
  clears `is_active=false`, `archived_at`, `deactivated_reason`, restores `account_status`,
  re-checks the company licence and writes an `audit_log` entry.
- Guards so an activated login cannot silently re-lock: an open separation record returns 409
  pointing to HRMS → Resignation & Exit (withdrawing it restores the login automatically); a
  bare exit date returns 409 until the admin ticks "also clear the exit date", which unsets it.
- `UserOut` now exposes `deactivated_reason`, `archived_at`, `account_status`.
- Verified in preview: archived user activated; resigned user refused (409) then activated with
  the exit date cleared and sign-in restored; open separation correctly blocked.

## 2026-12-25 — Expense Head on quotations (+ Support Staff vendors)
- New company-wise `expense_heads` master (16 standard heads auto-seeded per company,
  `salary_non_hrms` and `other` carry behaviour flags that survive a rename). API:
  `GET/POST /api/expense-heads`, `PUT /api/expense-heads/{id}` (rename / reorder /
  disable — never deleted). Managed by Super Admin (company selector) and Company Admin
  (own company) on the new `/expense-heads` screen under Vendor Management → Vendors & Items.
- `New Quotation Request`: required **Expense Head** dropdown directly below Category, shown
  only when Category = Expense. "Other" asks for a mandatory description.
- "Salary (Non-HRMS Staff)": vendor list narrows to vendors ticked as **Support Staff**
  (Cook / Guard / Housekeeping / Other shown next to the name), **Salary Month** is mandatory
  and a second request for the same vendor + month is blocked across all centres with 409
  unless the earlier one was rejected or cancelled.
- Vendor Master: `support_staff` + `staff_role` fields, role mandatory when ticked, tag in list.
- The head rides the chain: quotation → payment request → auto-created expense transaction;
  shown in the quotation list (new column), the Expense Head filter, `export.csv`
  (Expense Head + Salary Month columns) and the payment voucher PDF.
- Old records untouched — they show "—" everywhere. Approval workflow, Category logic, QRN
  and vendor scoping unchanged.
- Verified by API: all 14 negative/positive paths (missing head, invalid head, Other without
  text, salary with a non-support vendor, missing month, duplicate month 409, next month OK,
  investment needs no head, filter, CSV columns) plus a UI pass on all three screens.
