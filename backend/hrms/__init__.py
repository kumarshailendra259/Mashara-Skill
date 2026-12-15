"""HRMS workspace — organisation structure, onboarding, employee documents,
appraisal, exit and full & final settlement.

Everything is built on the existing `staff`, `centers`, `companies`,
`attendance`, `leaves` and `payroll` collections. No employee record, company or
center is duplicated: this package adds the HR layer on top of them and keeps
the same company / center isolation the rest of the ERP uses.
"""
from .router import build  # noqa: F401
