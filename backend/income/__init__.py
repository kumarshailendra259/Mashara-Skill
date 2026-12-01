"""Income & Billing Management — Work Order billing policies, candidate billing
ledger, milestone / uniform / assessment / recovery billing, fooding billing,
invoices, receipts and income MIS.

Built on the existing masters (work_orders, batches, candidates, attendance,
invoices, transactions, approval_chains). Nothing here duplicates an existing
module: it adds the billing layer on top of them."""
from .router import build  # noqa: F401
