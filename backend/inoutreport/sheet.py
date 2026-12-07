"""Monthly IN-OUT Report — candidate list input and Excel output."""
from __future__ import annotations

import io
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from docstudio.sheets import norm_header, read_table

CODE_KEYS = {"beneficiary_code", "beneficiary_id", "candidate_id", "candidate_code", "code",
             "enrollment_no", "enrolment_no", "registration_no", "reg_no", "id"}
NAME_KEYS = {"candidate_name", "name_of_trainees", "name_of_trainee", "trainee_name", "name",
             "beneficiary_name", "student_name"}
ABSENT_KEYS = {"absent_days", "absent", "absents", "leave_days"}

THIN = Side(style="thin", color="FF000000")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center")


def clean(value) -> str:
    return re.sub(r"\s+", " ", str(value if value is not None else "")).strip()


def read_candidates(data: bytes, filename: str) -> list:
    headers, raw = read_table(data, filename)
    keys = [norm_header(h) for h in headers]
    code_at = next((i for i, k in enumerate(keys) if k in CODE_KEYS), None)
    name_at = next((i for i, k in enumerate(keys) if k in NAME_KEYS), None)
    absent_at = next((i for i, k in enumerate(keys) if k in ABSENT_KEYS), None)
    if code_at is None and name_at is None:          # plain two-column paste-style sheet
        code_at, name_at = 0, 1 if len(keys) > 1 else 0
        raw = [headers] + raw                         # the first line was data, not a header
    out = []
    for line in raw:
        code = clean(line[code_at]) if code_at is not None and code_at < len(line) else ""
        name = clean(line[name_at]) if name_at is not None and name_at < len(line) else ""
        if not code and not name:
            continue
        row = {"code": code, "name": name}
        if absent_at is not None and absent_at < len(line):
            try:
                row["absent_days"] = int(float(clean(line[absent_at]) or 0))
            except ValueError:
                row["absent_days"] = None
        out.append(row)
    return out


def normalise(rows: list) -> dict:
    """Trim, number and check the candidate list. Duplicates are reported, never dropped."""
    seen, dupes, cleaned = {}, [], []
    for i, row in enumerate(rows or [], start=1):
        code = clean(row.get("code"))
        name = clean(row.get("name"))
        absent = row.get("absent_days")
        try:
            absent = None if absent in (None, "") else max(0, int(float(absent)))
        except (TypeError, ValueError):
            absent = None
        item = {"sr": i, "code": code, "name": name, "absent_days": absent}
        if code:
            key = code.lower()
            if key in seen:
                dupes.append({"sr": i, "code": code, "name": name, "first_at": seen[key]})
            else:
                seen[key] = i
        cleaned.append(item)
    missing = [r for r in cleaned if not r["code"] or not r["name"]]
    return {"rows": cleaned, "duplicates": dupes, "incomplete": missing}


def blank_template() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Candidates"
    cols = ["Sr. No.", "Beneficiary Code", "Candidate Name", "Absent Days (optional)"]
    ws.append(cols)
    for i, c in enumerate(cols, start=1):
        cell = ws.cell(row=1, column=i)
        cell.font = Font(bold=True, size=10)
        cell.fill = PatternFill("solid", fgColor="FFE8EEF7")
        cell.border = BOX
        ws.column_dimensions[get_column_letter(i)].width = [8, 26, 34, 20][i - 1]
    for n, (code, name) in enumerate([("BC-0001", "Candidate One"), ("BC-0002", "Candidate Two")],
                                     start=2):
        ws.cell(row=n, column=1, value=n - 1)
        ws.cell(row=n, column=2, value=code)
        ws.cell(row=n, column=3, value=name)
    ws.freeze_panes = "A2"
    note = wb.create_sheet("How to use")
    for line in ["Fill one row per trainee — Beneficiary Code and Candidate Name are required.",
                 "Sr. No. is renumbered automatically when the sheet is read.",
                 "Absent Days is optional: leave it empty to use the number set in the form.",
                 "You can also copy the two columns straight from Excel and paste them into the "
                 "grid on screen.",
                 "Up to 1,000 trainees can be read from one sheet."]:
        note.append([line])
    note.column_dimensions["A"].width = 110
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def report_xlsx(report: dict, days: list, labels: list, rows: list) -> bytes:
    cfg = report.get("config") or {}
    wb = Workbook()
    ws = wb.active
    ws.title = "IN-OUT Report"
    head = [cfg.get("department") or cfg.get("company_name") or "",
            " · ".join([p for p in [cfg.get("course_name"),
                                    f"QP Code: {cfg.get('qp_code')}" if cfg.get("qp_code") else ""]
                        if p]),
            "MONTHLY IN-OUT REPORT",
            f"Report Start Date: {days[0]}   Report End Date: {days[-1]}",
            ", ".join([p for p in [cfg.get("center_name"), cfg.get("center_address"),
                                   cfg.get("district"), cfg.get("state")] if p]),
            f"Batch Timing: {cfg.get('batch_start')} to {cfg.get('batch_end')}   "
            f"Batch ID: {cfg.get('batch_label') or cfg.get('batch_id') or ''}"]
    for line in head:
        ws.append([line])
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True, size=11 if line == head[2] else 9)
    ws.append([])

    header_row = ws.max_row + 1
    ws.append(["Sr. No.", "Beneficiary Code", "Name of Trainees", "IN/OUT"] + labels)
    for i in range(1, 5 + len(labels)):
        cell = ws.cell(row=header_row, column=i)
        cell.font = Font(bold=True, size=9)
        cell.fill = PatternFill("solid", fgColor="FFEDEDED")
        cell.border = BOX
        cell.alignment = CENTER
    for i, width in enumerate([8, 20, 30, 9] + [8] * len(labels), start=1):
        ws.column_dimensions[get_column_letter(i)].width = width

    for row in rows:
        cells = row.get("days") or {}
        first = ws.max_row + 1
        for which in ("in", "out"):
            values = []
            for day in days:
                cell = cells.get(day) or {}
                status = cell.get("status") or "NR"
                values.append(cell.get(which) if status == "P" and cell.get("in") else status)
            ws.append([row.get("sr") if which == "in" else "",
                       row.get("code") if which == "in" else "",
                       row.get("name") if which == "in" else "",
                       which.upper()] + values)
        for r in (first, first + 1):
            for c in range(1, 5 + len(labels)):
                cell = ws.cell(row=r, column=c)
                cell.border = BOX
                cell.font = Font(size=9)
                if c != 3:
                    cell.alignment = CENTER
        for c in (1, 2, 3):
            ws.merge_cells(start_row=first, start_column=c, end_row=first + 1, end_column=c)
    ws.freeze_panes = ws.cell(row=header_row + 1, column=5).coordinate
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
