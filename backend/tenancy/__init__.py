"""Multi-company backbone: company_id resolution/backfill, isolation guard and
Company Admin management. Mounted by server.py under /api/tenancy and
/api/company-admins."""
from .router import build  # noqa: F401
