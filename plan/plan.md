# WhatsApp Approval Notifications

Automatic WhatsApp messages that keep approvers and requesters informed across the approval workflow.
When a request is raised, waiting, or decided, the right person gets a WhatsApp with the details — no need to log in to check.

## Who it's for
- **Approvers** (center managers and higher) who need to act on requests raised at their center.
- **Requesters** — staff who raise payment, expense, leave, payroll and other approval requests.
- **Admins** who oversee the organisation and want visibility into what was sent.

## Core features and experience
- **Five message types**, covering the full lifecycle of a request:
  1. New request submitted → the approver(s) get a WhatsApp with the key details and a link to open it.
  2. Still pending → a reminder every 3 days to the approver, until the request is actioned.
  3. Approved → the requester gets a confirmation.
  4. Rejected or sent back → the requester is told, so they can fix and resubmit.
  5. Fully paid / completed → the requester gets a final confirmation.
- **Applies to all approval types** — payments, expenses, leave, payroll, mess receipts, and any other request that goes through the approval workflow.
- **Center-scoped delivery** — a person only receives messages for requests tied to the center they are related to. Approvers at other centers are not messaged. This mirrors how access already works in the app.
- **Numbers come from the saved profile** — each person's existing mobile number is used as their WhatsApp number. Where a number is missing or invalid, that message is simply skipped and marked as such (no crash, no wrong recipient).
- **Message log** — an admin-visible list of every message: who it went to, for which request, when, and whether it was sent or skipped/failed.
- **Opt-out and a master switch** — recipients can stop messages by replying STOP; an admin can turn the whole feature on or off.

## User flow
1. A requester submits a request (e.g. a payment) for their center.
2. The approver(s) for that center instantly receive a WhatsApp: what the request is, the amount (where relevant), who raised it, the center, and a link to review it.
3. If no decision is made, the approver gets a reminder every 3 days while it stays pending.
4. The approver approves or rejects in the app as they do today.
5. The requester receives a WhatsApp with the outcome — approved, or rejected/sent back with the reason.
6. When the payment is fully completed, the requester gets a final confirmation.
7. Every message is recorded in the log for the admin to review.

## UI/UX feel
- The feature is mostly invisible and automatic — it rides on top of the approval screens that already exist; nothing changes about how people approve.
- New in-app touchpoints, styled to match the current finance app:
  - A **Notifications log** page for admins (searchable list with status badges: sent / skipped / failed).
  - A **settings toggle** to enable/disable the feature and see which message types are on.
  - A small **"WhatsApp sent / not sent"** indicator on a request so staff can see a message went out.
- Message wording is short, factual and transactional (no marketing tone), carrying only the details needed to act.

## Implementation phases

### Phase 1 — MVP (built now)
- Send WhatsApp for all five events above, across all approval types, scoped to the recipient's center.
- Resolve recipients from their saved profile mobile numbers; skip and log where missing/invalid.
- Automatic reminders every 3 days while a request is pending, stopping once it is actioned.
- Admin message log (sent / skipped / failed), a master on/off switch, and STOP opt-out.
- Connected to Twilio WhatsApp. Early testing runs through Twilio's WhatsApp Sandbox (each tester joins once with a code); going live uses the approved sender and approved message templates.

### Phase 2 — Reliability and control
- Delivery and "read" status shown in the log, with automatic retries on transient failures.
- Editable message wording and per-event enable/disable, including Hindi/Hinglish versions.
- Escalation: if a request stays pending beyond a set number of days, notify the next-level approver or an admin.
- Let each user view, set and verify their own WhatsApp number from their profile.

### Phase 3 — Two-way and multi-channel
- Act directly from WhatsApp — approve/reject via a secure one-tap link (or by reply).
- Fallback to SMS or email when WhatsApp can't be delivered; optional daily digest of everything pending.
- Analytics: approval turnaround times and how effective the reminders are.

## Assumptions
- **Provider:** Twilio WhatsApp. The sender number to use is **+1 555 834 6360** (as provided). This number must be a WhatsApp-enabled, registered Twilio sender for production; until it is, the Twilio Sandbox is used for preview testing. Twilio credentials (Account SID and auth/API key, plus the messaging service) will be supplied securely during the build.
- **Templates:** Because these are business-initiated messages, WhatsApp requires each message type to be a pre-approved template (Utility category). Template approval by WhatsApp can take from minutes up to ~48 hours and is a one-time setup per message; live delivery can only begin once templates are approved.
- **Message content:** Each message carries the request type, amount (where relevant), requester name, center name, and a link to open the request. Wording is in clear English for the MVP and can be switched to Hindi/Hinglish in Phase 2.
- **Who is the approver:** the current pending approver(s) at the active step of the existing workflow, limited to the request's center. If more than one person can act, all eligible pending approvers at that center are messaged.
- **Who is the requester:** the person who created the request.
- **Reminder cadence:** every 3 days from submission while still pending; it stops as soon as the request is approved or rejected, and is capped (around 5 reminders / ~15 days) to avoid spam.
- **Phone numbers:** taken from the saved profile mobile. If a number has no country code, India (+91) is assumed. Missing or clearly invalid numbers are skipped and shown in the log rather than guessed.
- **Consent:** recipients are internal staff who are treated as having consented; STOP opt-out is always honoured, and an admin master switch can disable everything.
- **No change to approvals themselves:** existing approval rules, routing, roles/permissions and historical data stay exactly as they are — this only adds notifications on top. Who can approve what does not change.
