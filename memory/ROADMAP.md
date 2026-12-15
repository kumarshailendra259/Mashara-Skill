# Roadmap

## P0 — next HRMS phases (user's stated sequence)
1. Employee Onboarding — candidate → employee conversion, checklist, appointment letter
   from the company template, first-day tasks, notification to HR / manager.
2. Employee Documents — object-storage uploads, categories, expiry dates, verification
   status, scheduled expiry reminders through the existing cron contract.

## P1 — HRMS completion
- HR & Payroll Reports hub (headcount, attrition, appraisal outcomes, settlement ageing).
- Salary Structure master (earning / deduction heads per company).
- PF, ESIC & Employee Benefits register.
- Appointment-letter action on the staff profile (template kind already supported).

## P2 — open findings from /app/.emergent/testing/reports/iteration_2/run-report.json
Highest value first (60 findings; the 3 tenant-isolation ones are fixed):
- Gratuity should use completed years of service, not fractional years.
- PF / ESI should not be recomputed on payroll net that already contains them;
  honour a saved 0% rate instead of falling back to the statutory default.
- Advance recovery can double-count when payroll already deducted it.
- Manager register scope: managers currently read the whole company's appraisal /
  exit / settlement registers instead of their own team.
- HR policy GET accepts any company id for non-super users (read-only leak).
- Settlement should be blocked until handover, clearance and the exit interview are done.
- Reject / send-back control for settlements is missing on the UI.
- Concurrency: unique indexes for one active settlement per employee, one appraisal per
  cycle+employee, and atomic stage transitions.
- Notification fan-out should exclude users without a company from other tenants.
- Launch should backfill KPIs added after a cycle was launched, and skip archived staff.
- Summary cards should respect the active list filters and drill down into them.
