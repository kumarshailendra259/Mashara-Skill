"""Excel templates, sheet reading and row validation."""
from __future__ import annotations

import csv
import io
import re

from . import catalog
from .render import parse_date, parse_money

MAX_SHEET_BYTES = 15 * 1024 * 1024
HEAD = "FFF1F5F9"
REQ = "FF0F3D3E"


def norm_header(value) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").strip().lower()).strip("_")


ALIASES = {
    "candidate_id": ["candidate_id", "candidateid", "cid", "candidate_code", "student_id"],
    "candidate_name": ["candidate_name", "name", "employee_name", "full_name", "candidate"],
    "father_name": ["father_name", "fathers_name", "father_s_name", "father"],
    "candidate_address": ["candidate_address", "address", "residential_address", "permanent_address"],
    "employer_id": ["employer_id", "employerid", "employer_code", "company_id", "company_code"],
    "employer_name": ["employer_name", "employer", "company_name", "organisation", "organization"],
    "employee_id": ["employee_id", "emp_id", "employee_code", "staff_id"],
    "designation": ["designation", "post", "job_title", "role", "position"],
    "department": ["department", "dept", "division"],
    "joining_date": ["joining_date", "date_of_joining", "doj", "join_date"],
    "relieving_date": ["relieving_date", "last_working_day", "date_of_relieving", "dol"],
    "offer_date": ["offer_date", "letter_date", "date_of_offer", "issue_date"],
    "reference_no": ["reference_no", "ref_no", "reference_number", "letter_no"],
    "monthly_salary": ["monthly_salary", "salary", "ctc", "monthly_ctc", "gross_monthly"],
    "basic_salary": ["basic_salary", "basic", "basic_pay"],
    "hra": ["hra", "house_rent_allowance"],
    "gross_salary": ["gross_salary", "gross", "gross_earnings", "total_earnings"],
    "total_deductions": ["total_deductions", "deductions", "total_deduction"],
    "net_salary": ["net_salary", "net_pay", "take_home", "net_payable"],
    "salary_month": ["salary_month", "month", "pay_month", "wage_month"],
    "candidate_photo": ["candidate_photo", "photo", "photograph", "photo_file"],
    "document_category": ["document_category", "category", "document_type", "doc_type"],
}
ALIAS_TO_FIELD = {a: f for f, al in ALIASES.items() for a in al}


def map_columns(headers: list) -> list:
    """[{column, index, field, auto}] — a header we recognise is mapped, the rest stay custom."""
    out, used = [], set()
    for i, h in enumerate(headers):
        n = norm_header(h)
        field = ALIAS_TO_FIELD.get(n) or (n if n in catalog.BY_KEY or n in catalog.EXTRA_LABELS
                                          else "")
        if field and field in used:
            field = ""
        if field:
            used.add(field)
        out.append({"column": str(h), "index": i, "field": field or n,
                    "custom": not bool(field), "auto": bool(field)})
    return out


# ------------------------------------------------------------------ reading
def read_table(data: bytes, filename: str) -> tuple[list, list]:
    """(headers, rows-as-lists) from xlsx / xls / csv."""
    name = (filename or "").lower()
    if len(data) > MAX_SHEET_BYTES:
        raise ValueError("That file is larger than 15 MB — split it into smaller sheets.")
    if name.endswith(".csv") or (not name.endswith((".xlsx", ".xls", ".xlsm")) and b"," in data[:400]):
        text = data.decode("utf-8-sig", errors="replace")
        rows = [r for r in csv.reader(io.StringIO(text))]
    elif name.endswith(".xls"):
        try:
            import pandas as pd
            frame = pd.read_excel(io.BytesIO(data), dtype=str, header=None)
            rows = frame.where(frame.notna(), "").values.tolist()
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"This .xls file could not be read ({exc}). Save it as .xlsx and try again.")
    else:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        ws = wb[wb.sheetnames[0]]
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
    rows = [[("" if c is None else c) for c in r] for r in rows]
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if not rows:
        raise ValueError("That file has no rows.")
    headers = [str(c).strip() for c in rows[0]]
    body = rows[1:]
    if body and all(not str(c).strip() for c in body[0][:2]):
        body = body[1:]
    return headers, body


def to_records(headers: list, rows: list, mapping: list) -> list:
    """Rows as {field: value} using the (possibly hand-corrected) column mapping."""
    by_index = {m["index"]: m["field"] for m in mapping if m.get("field")}
    out = []
    for n, row in enumerate(rows, start=1):
        rec = {}
        for i, cell in enumerate(row):
            field = by_index.get(i)
            if not field:
                continue
            value = cell.strftime("%d-%m-%Y") if hasattr(cell, "strftime") else str(cell).strip()
            if value != "":
                rec[field] = value
        if rec:
            out.append({"row_no": n, "data": rec})
    return out


# ------------------------------------------------------------------ validating
def validate(records: list, category: dict, employers: dict, mode: str,
             categories: dict | None = None) -> list:
    """One issue list per row. Nothing is ever filled in or corrected here."""
    seen_cand, seen_emp = {}, {}
    required = ["candidate_id", "candidate_name"]
    issues = []
    for rec in records:
        d, errs = rec["data"], []
        for f in required:
            if not str(d.get(f) or "").strip():
                errs.append(f"{catalog.field_meta(f)['label']} is empty")
        cid = str(d.get("candidate_id") or "").strip().lower()
        if cid:
            if cid in seen_cand:
                errs.append(f"Candidate ID repeats row {seen_cand[cid]}")
            else:
                seen_cand[cid] = rec["row_no"]
        eid = str(d.get("employee_id") or "").strip().lower()
        if eid:
            if eid in seen_emp:
                errs.append(f"Employee ID repeats row {seen_emp[eid]}")
            else:
                seen_emp[eid] = rec["row_no"]
        for f, v in d.items():
            meta = catalog.field_meta(f)
            if v == "":
                continue
            if meta["kind"] == "date" and parse_date(v) is None:
                errs.append(f"{meta['label']} “{v}” is not a date Mashara can read")
            if meta["kind"] == "money" and parse_money(v) is None:
                errs.append(f"{meta['label']} “{v}” is not a number")
        if mode == "auto":
            key = str(d.get("employer_id") or "").strip().lower()
            alt = str(d.get("employer_name") or "").strip().lower()
            if not key and not alt:
                errs.append("No Employer ID in this row — automatic mode needs one")
            elif key not in employers and alt not in employers:
                errs.append(f"Employer “{d.get('employer_id') or d.get('employer_name')}” "
                            "is not in the Employer Master")
            if categories is not None and str(d.get("document_category") or "").strip():
                ck = norm_header(d["document_category"])
                if ck not in categories:
                    errs.append(f"Document category “{d['document_category']}” does not exist")
        if category.get("financial"):
            errs += salary_issues(d)
        issues.append({"row_no": rec["row_no"], "errors": errs,
                       "candidate_id": d.get("candidate_id", ""),
                       "candidate_name": d.get("candidate_name", ""),
                       "employer": d.get("employer_id") or d.get("employer_name") or ""})
    return issues


def salary_issues(d: dict) -> list:
    """Re-add the figures in the sheet; a mismatch fails the row rather than printing it."""
    errs = []
    basic = parse_money(d.get("basic_salary"))
    hra = parse_money(d.get("hra"))
    gross = parse_money(d.get("gross_salary"))
    ded = parse_money(d.get("total_deductions"))
    net = parse_money(d.get("net_salary"))
    if gross is not None and basic is not None:
        parts = sum(v for v in (basic, hra) if v is not None)
        extra = sum(parse_money(v) or 0 for k, v in d.items()
                    if k.startswith(("allowance", "other_", "special_", "conveyance", "medical")))
        if abs((parts + extra) - gross) > 1.0 and extra == 0 and hra is not None:
            errs.append(f"Basic + HRA ({parts:,.0f}) does not add up to the gross "
                        f"({gross:,.0f}) — check the figures")
    if gross is not None and net is not None:
        expected = gross - (ded or 0)
        if abs(expected - net) > 1.0:
            errs.append(f"Gross − deductions ({expected:,.0f}) does not equal the net salary "
                        f"({net:,.0f})")
    if net is not None and net < 0:
        errs.append("Net salary is negative")
    return errs


# ------------------------------------------------------------------ templates out
def build_excel(columns: list, title: str, note: str, examples: dict | None = None) -> bytes:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    examples = examples or {}
    for i, key in enumerate(columns, start=1):
        meta = catalog.field_meta(key)
        cell = ws.cell(row=1, column=i, value=meta["label"])
        core = key in ("candidate_id", "candidate_name") or (key == "employer_id")
        cell.fill = PatternFill("solid", fgColor=REQ if core else HEAD)
        cell.font = Font(bold=True, color="FFFFFFFF" if core else "FF0F172A", size=10)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[cell.column_letter].width = max(14, min(32, len(meta["label"]) + 8))
        ws.cell(row=2, column=i, value=examples.get(key, ""))
    ws.freeze_panes = "A2"

    info = wb.create_sheet("Instructions")
    info.column_dimensions["A"].width = 118
    for line in [title, "",
                 "Fill your data from row 3. Row 2 is only an example — overwrite or delete it.",
                 "Dark headings are mandatory. A row missing one of them is reported and not printed.",
                 "Dates may be written as dd-mm-yyyy or yyyy-mm-dd. Amounts must be plain numbers.",
                 "Any extra column you add becomes a placeholder you can position in the designer.",
                 "Nothing is printed until the sheet passes validation and the run is approved.",
                 note]:
        if line is not None:
            info.append([line])
    info["A1"].font = Font(bold=True, size=12)

    fields = wb.create_sheet("Columns")
    fields.append(["Column", "Placeholder", "Type", "Mandatory"])
    for key in columns:
        meta = catalog.field_meta(key)
        fields.append([meta["label"], "{{" + key + "}}", meta["kind"],
                       "Yes" if key in ("candidate_id", "candidate_name") else "No"])
    for col, width in (("A", 30), ("B", 30), ("C", 14), ("D", 12)):
        fields.column_dimensions[col].width = width

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
