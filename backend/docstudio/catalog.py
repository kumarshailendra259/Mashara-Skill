"""Document categories and the placeholder catalogue."""
from __future__ import annotations

# kind: text | date | money | number | image | table
PLACEHOLDERS = [
    ("candidate_id", "Candidate ID", "text", True),
    ("candidate_name", "Candidate Name", "text", True),
    ("father_name", "Father's Name", "text", False),
    ("candidate_address", "Candidate Address", "text", False),
    ("employer_name", "Employer Name", "text", False),
    ("employee_id", "Employee ID", "text", False),
    ("designation", "Designation", "text", False),
    ("department", "Department", "text", False),
    ("joining_date", "Joining Date", "date", False),
    ("offer_date", "Offer Date", "date", False),
    ("reference_no", "Reference No", "text", False),
    ("monthly_salary", "Monthly Salary", "money", False),
    ("basic_salary", "Basic Salary", "money", False),
    ("hra", "HRA", "money", False),
    ("gross_salary", "Gross Salary", "money", False),
    ("total_deductions", "Total Deductions", "money", False),
    ("net_salary", "Net Salary", "money", False),
    ("salary_month", "Salary Month", "text", False),
    ("candidate_photo", "Candidate Photo", "image", False),
]
BY_KEY = {k: {"key": k, "label": lbl, "kind": kind, "core": core}
          for k, lbl, kind, core in PLACEHOLDERS}

# Columns every sheet carries, whatever the category.
BASE_FIELDS = ["candidate_id", "candidate_name"]
EMPLOYER_FIELDS = ["employer_id", "employer_name"]

BUILTIN_CATEGORIES = [
    {"key": "offer_letter", "label": "Offer Letter",
     "fields": ["candidate_name", "father_name", "candidate_address", "designation", "department",
                "joining_date", "offer_date", "reference_no", "monthly_salary"]},
    {"key": "salary_slip", "label": "Salary Slip", "financial": True,
     "fields": ["employee_id", "candidate_name", "designation", "department", "salary_month",
                "basic_salary", "hra", "gross_salary", "total_deductions", "net_salary"]},
    {"key": "appointment_letter", "label": "Appointment Letter",
     "fields": ["candidate_name", "father_name", "candidate_address", "designation", "department",
                "joining_date", "reference_no", "monthly_salary"]},
    {"key": "joining_letter", "label": "Joining Letter",
     "fields": ["candidate_name", "employee_id", "designation", "department", "joining_date",
                "reference_no"]},
    {"key": "experience_letter", "label": "Experience Letter",
     "fields": ["candidate_name", "employee_id", "designation", "department", "joining_date",
                "relieving_date", "reference_no"]},
    {"key": "employment_certificate", "label": "Employment Certificate",
     "fields": ["candidate_name", "father_name", "employee_id", "designation", "joining_date",
                "reference_no"]},
    {"key": "relieving_letter", "label": "Relieving Letter",
     "fields": ["candidate_name", "employee_id", "designation", "joining_date", "relieving_date",
                "reference_no"]},
    {"key": "employee_id_card", "label": "Employee ID Card",
     "fields": ["candidate_name", "employee_id", "designation", "department", "joining_date",
                "candidate_photo"]},
]

# Extra fields some built-ins use that are not in the core placeholder list.
EXTRA_LABELS = {"relieving_date": ("Relieving Date", "date")}


def field_meta(key: str) -> dict:
    if key in BY_KEY:
        return BY_KEY[key]
    if key in EXTRA_LABELS:
        lbl, kind = EXTRA_LABELS[key]
        return {"key": key, "label": lbl, "kind": kind, "core": False}
    return {"key": key, "label": key.replace("_", " ").title(), "kind": "text", "core": False}


def columns_for(category: dict) -> list:
    """The sheet columns a category expects, in order, without duplicates."""
    out = list(BASE_FIELDS) + list(EMPLOYER_FIELDS)
    for f in category.get("fields") or []:
        if f not in out:
            out.append(f)
    return out


def seed_docs(company_id: str, maker: str) -> list:
    from .store import new_id, now_iso
    return [{"id": new_id(), "company_id": company_id, "key": c["key"], "label": c["label"],
             "fields": c["fields"], "financial": bool(c.get("financial")), "builtin": True,
             "status": "active", "created_at": now_iso(), "created_by": maker}
            for c in BUILTIN_CATEGORIES]
