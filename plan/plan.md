# External Portal Synchronization for Mashara Finance

A new module that logs into SIDH, Sankalp and JSDMS through an automated browser, using the organisation's own authorised accounts, and brings batch data into Mashara Finance without any portal API.
Fetched data is shown beside Mashara's own records and changes them only after an authorised user reviews and approves.

## Who it's for

- **Admins** who manage portal accounts, complete the OTP/CAPTCHA step, run or schedule syncs, and approve what gets applied.
- **Center and project staff** who see the portal status of their own batches only, within their existing role and center access.

## Core features and experience

**Three independent connectors: SIDH, Sankalp, JSDMS**
- Each has its own separate, editable portal address, its own accounts and its own sync run. A failure in one never stops the other two.
- Login is always completed by a person: Mashara shows the portal's CAPTCHA image and asks for the OTP, and the admin types them in. Nothing is bypassed or solved automatically.
- After login the session is saved in encrypted form and reused until the portal expires it. Session validity is checked before every sync.
- Portals are used read-only. Nothing is ever submitted, edited or deleted on a portal.

**Multiple accounts per portal**
- Admins can add any number of accounts per portal. Each is mapped to Company, Training Partner, Project, State, District, Training Center and Work Order.
- Each account has its own encrypted session. Data fetched through one account is visible only to users who already have access to its mapped company and center.
- Adding an account requires the admin to confirm the organisation is authorised to access that account in this way.

**What the first version fetches**
- Batch details, candidate enrollment, daily attendance and training completion.
- Data is taken from the portal's Excel/CSV report download where one exists, otherwise read from the tables shown on screen, page by page.
- Each sync fetches only what is new or changed since the last successful sync, retries on temporary failures, and resumes from where it stopped.
- Aadhaar numbers and biometric data are never saved. If a report contains them, those columns are dropped before anything is stored.

**Integration dashboard**
- One card each for SIDH, Sankalp and JSDMS showing session status, last successful sync, next scheduled sync and live progress.
- Actions: Add Portal Account, Connect, Disconnect, Reconnect, Test Connection, Sync Now, Sync All Portals, Enable/Disable Auto Sync.
- Counters per sync: total fetched, new, updated, duplicate, failed, pending mapping.
- Sync history, error logs in plain language, and a downloadable sync report in Excel.

**Automatic scheduling**
- Interval per account: every 1, 3, 6, 12 or 24 hours, or a custom schedule.
- Runs in the background whether or not anyone is logged into Mashara Finance.
- When a session expires, that connector pauses and Admins are alerted in-app and on WhatsApp through the existing WhatsApp setup. Sync resumes after an admin reconnects.

**Matching and review before anything changes**
- Fetched records are matched to existing batches and candidates using Company, Training Partner, Center, Project, Work Order, external Batch ID, Candidate ID and QP Code.
- Each internal record keeps a separate external ID for SIDH, Sankalp and JSDMS, so the same batch or candidate found on several portals is linked once, not duplicated.
- Records that cannot be matched go to a Pending Mapping list, where an admin links them to an existing record or approves creating a new one.
- A review screen shows portal values next to Mashara's values. Existing records change only when an authorised user approves. Every approval is logged with who, when, and the before and after value of each field.

**Batch screens**
- Batch Management and Batch Tracking show SIDH Status, Sankalp Status, JSDMS Status and Last Synced for each batch, plus a flag when portal figures differ from Mashara's.

**Protection of existing work**
- No change to approval workflows, payroll, financial transactions, invoices, payments or historical data.
- No dummy data and no simulated connections. A connector that has not genuinely logged in shows as not connected and fetches nothing.

## User flow

1. An admin opens External Portal Synchronization and sees the three portal cards.
2. Add Portal Account: choose the portal, enter the login ID and password, map it to company, partner, project, state, district, center and work order, and confirm authorisation.
3. Connect: Mashara opens the portal login in the background, shows the CAPTCHA image and asks for the OTP. The admin types them in and the card turns to Connected.
4. Sync Now, or switch on Auto Sync and pick an interval. Progress and counters update live.
5. Open Review: see matched, changed, new and unmatched records. Map the unmatched ones, then approve or reject.
6. Approved changes appear in the batch screens along with each portal's status and last synced time.
7. If a session expires, the admin gets an in-app and WhatsApp alert, clicks Reconnect and repeats step 3.

## UI/UX feel

- Same look and navigation as the rest of Mashara Finance, added as one new menu item.
- Three large portal cards with clear colour-coded status: Connected, Session Expired, Syncing, Paused, Failed, Awaiting First Login.
- Review screen laid out as a side-by-side comparison, with differences highlighted and bulk approve or reject.
- Error messages state what happened and what to do next, without technical codes.

## Implementation phases

**Phase 1 (built now): connect, fetch batch data, review and apply**
- The three connectors with person-completed OTP/CAPTCHA login and encrypted sessions.
- Multiple accounts with full mapping and data separation.
- Fetch of batches, enrollment, daily attendance and training completion.
- Integration dashboard with all actions, counters, history, error logs and sync report.
- Background scheduling with session-expiry alerts.
- Matching, Pending Mapping, review-then-apply, and audit log.
- Portal status columns on the batch screens.

**Phase 2: more data and conflict handling**
- Fetch assessment, certification and placement; training partner and center details, accreditation and affiliation; trainers and TOT status; inspection status.
- Field-level source priority rules, starting from the suggested SIDH / Sankalp / JSDMS priorities.
- Data Conflict workspace for resolving differences between portals.
- Three-portal comparison view for enrollment, attendance, assessment, certification and placement.
- Training completion, assessment, certification and placement percentages, and first, second and third milestone readiness.

**Phase 3: finance and work orders**
- Fetch work orders, district and center targets, closure status, invoice submission and approval status, payment disbursement status and bank guarantee details.
- Target versus achievement, outstanding receivables, invoice status and work order utilization inside Work Order Management, Finance and MIS, using the existing billing rules.
- Full source-wise history for every field, and adjustable pacing limits per portal.
- Invoices are never approved and payments never started on the basis of synced data.

## Assumptions

- **Portal addresses, as provided.** JSDMS: `https://jsdm.jharkhand.gov.in/jsdm/cms/en/`. Sankalp: `https://sankalp.skillattendance.ac.in/`. SIDH: `https://www.skillindiadigital.gov.in/home`. Each connector starts from its own address and goes to that portal's login page from there. All three are editable by an admin.
- **Sankalp is the biometric attendance site.** It is expected to supply mainly attendance. Centers on that system can have their own web address, so every Sankalp account stores its own address.
- **A real login is needed during the build.** The report screens inside each portal are only visible after login. An admin with valid credentials completes OTP/CAPTCHA once per portal in the test (preview) environment so each connector is set up against the real screens. A portal not logged into during the build is delivered as "Awaiting First Login" and does not fetch until that step is done.
- **Portals may refuse connections from outside India.** Reachability from the application's server is checked first. If a portal cannot be reached, its card says so and nothing is simulated. For that portal an admin can upload the Excel/CSV report downloaded by hand, and it goes through the same matching and review screens.
- **Sessions last only as long as the portal allows.** SIDH asks for an OTP on every fresh login, so auto sync runs only while a saved session is still valid. Portals with short sessions will need frequent reconnection by an admin.
- **Passwords are saved encrypted** so that reconnecting needs only the OTP/CAPTCHA.
- **Only Admins** can manage accounts, connect, sync, map and approve. Other roles only see portal status on batches within their own centers.
- **New records are never created automatically.** Batches or candidates found on a portal but not in Mashara wait in Pending Mapping.
- **Approved changes behave like a manual edit.** If an approved change alters a batch figure that existing milestone calculations use, those calculations update the same way they would after a manual edit. Nothing else in Finance is touched in this phase.
- **Portal attendance is kept as its own record** per batch and does not replace attendance already recorded in Mashara.
- **Auto sync is off by default** for every new account. When switched on, the default interval is every 6 hours, and a sync starts within 15 minutes of its due time.
- **One browser at a time.** Accounts are synced one after another at a gentle fixed pace. The automation runs as its own background process beside the main application, not on a separate server.
- **If a portal asks for CAPTCHA or OTP in the middle of a sync**, the connector pauses and alerts the admin.
- **Session-expiry WhatsApp alerts** go to Admin users with a saved mobile number and respect existing opt-outs.
- **Downloaded report files are deleted** once processed, and in any case within 24 hours.
- **Staging is the preview environment.** The live site changes only on the next deployment.
