"""Excel templates built from the live application, not from a fixed file.

Every column, dropdown, accepted value and rule on a template is read from the report
catalog, the ERP masters and the user's own scope at the moment of download, so a
template can never drift from what the import engine and the modules actually accept.
"""
import io
import zipfile
from datetime import datetime, timezone

from . import catalog
from .masters import KIND_LABEL

TEMPLATE_VERSION = "1.0"
SCHEMA_VERSION = "2026.12"
ROWS_FOR_VALIDATION = 2000

TYPE_HELP = {
    "text": "Text",
    "date": "Date — DD-MM-YYYY (05-04-2026). Excel date cells are also accepted.",
    "int": "Whole number (no decimals, no commas)",
    "decimal": "Amount in rupees (up to 2 decimals, no ₹ sign, no commas)",
    "mobile": "10-digit mobile number",
    "email": "Email address",
}


def _styles():
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    thin = Side(style="thin", color="D5DBE3")
    return {
        "req": PatternFill("solid", fgColor="1F3A68"),
        "opt": PatternFill("solid", fgColor="E8EDF4"),
        "title": PatternFill("solid", fgColor="F4F6F9"),
        "req_font": Font(bold=True, color="FFFFFF", size=10),
        "opt_font": Font(bold=True, color="1F3A68", size=10),
        "small": Font(size=9, color="5A6472"),
        "bold": Font(bold=True, size=10),
        "wrap": Alignment(wrap_text=True, vertical="top"),
        "center": Alignment(horizontal="center", vertical="center", wrap_text=True),
        "border": Border(left=thin, right=thin, top=thin, bottom=thin),
    }


def _master_blocks(report_key: str, masters, with_data: bool) -> list:
    """[(kind, title, col_letter, first_row, last_row, values)] laid out on Master Data."""
    from openpyxl.utils import get_column_letter
    kinds = catalog.masters_used(report_key)
    companion = catalog.COMPANION.get(report_key)
    if companion:
        for k in catalog.masters_used(companion[0]):
            if k not in kinds:
                kinds.append(k)
    for extra in ("company", "fy", "state", "district"):
        if extra not in kinds:
            kinds.append(extra)
    blocks, col = [], 1
    for kind in kinds:
        rows = masters.sheet_rows(kind) if with_data else []
        blocks.append({"kind": kind, "title": KIND_LABEL.get(kind, kind),
                       "code_col": get_column_letter(col), "name_col": get_column_letter(col + 1),
                       "first": 3, "last": 2 + max(len(rows), 1), "rows": rows})
        col += 3
    return blocks


def _data_entry(wb, report: dict, masters, with_data: bool, blocks: list,
                sheet_name: str = "Data Entry", at: int = 0):
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.utils import get_column_letter
    s = _styles()
    ws = wb.create_sheet(sheet_name, at)
    by_kind = {b["kind"]: b for b in blocks}
    for i, f in enumerate(report["fields"], start=1):
        c = ws.cell(row=1, column=i, value=f["label"] + (" *" if f["required"] else ""))
        c.fill = s["req"] if f["required"] else s["opt"]
        c.font = s["req_font"] if f["required"] else s["opt_font"]
        c.alignment = s["center"]
        c.border = s["border"]
        ws.column_dimensions[get_column_letter(i)].width = max(14, min(34, len(f["label"]) + 8))
        ex = ws.cell(row=2, column=i, value=f["example"] or "")
        ex.font = s["small"]
        rng = f"{get_column_letter(i)}3:{get_column_letter(i)}{ROWS_FOR_VALIDATION}"
        dv = None
        if f["enum"]:
            vals = ",".join(f["enum"])
            if len(vals) < 250:
                dv = DataValidation(type="list", formula1=f'"{vals}"', allow_blank=True)
        elif f["master"] == "work_order":
            dv = None   # a Work Order created in this same upload is not on the list yet
        elif f["master"] and with_data and by_kind.get(f["master"], {}).get("rows"):
            b = by_kind[f["master"]]
            dv = DataValidation(
                type="list", allow_blank=True,
                formula1=f"='Master Data'!${b['code_col']}${b['first']}:${b['code_col']}${b['last']}")
        elif f["type"] == "date":
            dv = DataValidation(type="date", operator="between",
                                formula1="DATE(1900,1,1)", formula2="DATE(2100,12,31)",
                                allow_blank=True)
        elif f["type"] in ("int", "decimal"):
            dv = DataValidation(type="decimal", operator="greaterThanOrEqual", formula1="-999999999",
                                allow_blank=True)
        if dv is not None:
            dv.errorTitle, dv.error = "Not an accepted value", \
                f"{f['label']} — see the Instructions sheet for what this column accepts."
            dv.showErrorMessage = True
            ws.add_data_validation(dv)
            dv.add(rng)
    ws.freeze_panes = "A3"
    ws.row_dimensions[1].height = 34
    ws.cell(row=2, column=len(report["fields"]) + 1,
            value="↑ row 2 is an example — overwrite or delete it. Enter your data from row 3.").font = s["small"]
    return ws


def _master_sheet(wb, blocks: list, with_data: bool):
    s = _styles()
    ws = wb.create_sheet("Master Data")
    for b in blocks:
        ws[f"{b['code_col']}1"] = b["title"]
        ws[f"{b['code_col']}1"].font = s["bold"]
        ws[f"{b['code_col']}1"].fill = s["title"]
        ws[f"{b['code_col']}2"] = "ID / Code"
        ws[f"{b['name_col']}2"] = "Name"
        for cell in (f"{b['code_col']}2", f"{b['name_col']}2"):
            ws[cell].font = s["opt_font"]
            ws[cell].fill = s["opt"]
        for i, (code, name) in enumerate(b["rows"], start=3):
            ws[f"{b['code_col']}{i}"] = code
            ws[f"{b['name_col']}{i}"] = name
        ws.column_dimensions[b["code_col"]].width = 20
        ws.column_dimensions[b["name_col"]].width = 34
    if not with_data:
        ws["A1"] = "Master Data (not filled)"
        ws.cell(row=1, column=1).font = s["bold"]
        last = max((len(b["title"]) and 1) for b in blocks) if blocks else 1
        ws.cell(row=max(4, last + 3), column=1,
                value="This is the blank template. Download “with master data” to get the IDs your "
                      "company is allowed to use, together with dropdowns.").font = s["small"]
    ws.freeze_panes = "A3"
    return ws


def _instructions(wb, report: dict):
    s = _styles()
    ws = wb.create_sheet("Instructions")
    ws.append(["How to fill the " + report["label"] + " template"])
    ws["A1"].font = s["bold"]
    ws.append([])
    companion = catalog.COMPANION.get(report["key"])
    notes = [
        "Enter your data from row 3 of the Data Entry sheet. Row 2 only shows an example.",
        "Columns marked with * and a dark heading are mandatory — a row with any of them empty is rejected.",
        "Do not rename, reorder or delete columns. Extra columns are ignored.",
        "Leave a cell empty when you have no value. An empty cell never overwrites what is already "
        "saved in Mashara.",
        "IDs must be the ones on the Master Data sheet. A value that is not recognised is not guessed — "
        "the row is held in Pending Mapping until somebody links it.",
        "Uploading the same file twice does not create anything twice: matching rows are reported as "
        "unchanged or duplicate.",
        "Nothing is saved until the Import Preview is approved.",
    ]
    if companion:
        rep2 = catalog.BY_KEY[companion[0]]
        notes.insert(1, f"The “{companion[1]}” sheet carries the job-role table the Work Order "
                        "prints — one row per job role, with its sanctioned beneficiaries and "
                        "costs. Fill both sheets and upload this one file.")
        notes.insert(2, f"Every row of “{companion[1]}” must repeat the Work Order Number it "
                        "belongs to. The centre, project and year come from that Work Order.")
    if report["entity"] in catalog.FINANCIAL_ENTITIES:
        notes.append("Financial rows are only reconciled against Mashara's own calculated figures. "
                     "No invoice, receipt or accounting entry is created by an import.")
    for n in notes:
        ws.append(["• " + n])
    ws.append([])
    ws.append(["Column", "Mandatory", "What it accepts", "Accepted values", "Example", "Notes"])
    hdr = ws.max_row
    for i in range(1, 7):
        c = ws.cell(row=hdr, column=i)
        c.fill = s["opt"]
        c.font = s["opt_font"]
        c.border = s["border"]
    for f in report["fields"]:
        ws.append([
            f["label"], "Yes" if f["required"] else "No",
            TYPE_HELP.get(f["type"], f["type"]),
            ", ".join(f["enum"]) if f["enum"] else (
                f"Any ID or name from “{KIND_LABEL.get(f['master'], f['master'])}” on the Master Data sheet"
                if f["master"] else "—"),
            f["example"] or "—", f["note"] or "—",
        ])
    if companion:
        rep2 = catalog.BY_KEY[companion[0]]
        ws.append([])
        ws.append([f"“{companion[1]}” sheet — {rep2['label']}"])
        ws.cell(row=ws.max_row, column=1).font = s["bold"]
        for f in rep2["fields"]:
            ws.append([
                f["label"], "Yes" if f["required"] else "No",
                TYPE_HELP.get(f["type"], f["type"]),
                ", ".join(f["enum"]) if f["enum"] else (
                    f"Any ID or name from “{KIND_LABEL.get(f['master'], f['master'])}” on the "
                    "Master Data sheet" if f["master"] else "—"),
                f["example"] or "—", f["note"] or "—",
            ])
    for col, width in zip("ABCDEF", (30, 11, 34, 42, 24, 56)):
        ws.column_dimensions[col].width = width
    for r in range(hdr, ws.max_row + 1):
        for col in "ABCDEF":
            ws[f"{col}{r}"].alignment = s["wrap"]
    ws.column_dimensions["A"].width = 30
    return ws


def _info(wb, report: dict, template_id: str, company: dict, with_data: bool):
    s = _styles()
    ws = wb.create_sheet(_INFO_SHEET)
    companion = catalog.COMPANION.get(report["key"])
    rows = [
        ("Template ID", template_id),
        ("Template Version", TEMPLATE_VERSION),
        ("Report Key", report["key"]),
        ("Portal Name", report["portal"].upper()),
        ("Report Type", report["label"]),
        ("Mashara Module", catalog.MODULES.get(report["entity"], report["entity"])),
        ("Generated Date", datetime.now(timezone.utc).strftime("%d-%m-%Y %H:%M UTC")),
        ("Company ID", company.get("id") or "(all companies)"),
        ("Company Name", company.get("name") or "(all companies)"),
        ("Master Data Included", "Yes" if with_data else "No"),
        ("Applicable Schema Version", SCHEMA_VERSION),
    ]
    if companion:
        rows.append(("Additional Data Sheet",
                     f"{companion[1]} — {catalog.BY_KEY[companion[0]]['label']}"))
    rows += [
        ("", ""),
        ("Do not edit or remove this sheet", "Mashara reads it to recognise the template on upload."),
    ]
    for k, v in rows:
        ws.append([k, v])
        ws.cell(row=ws.max_row, column=1).font = s["bold"]
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 52
    return ws


_INFO_SHEET = "Template Information"


def build_template(report_key: str, masters, company: dict, with_data: bool = True) -> bytes:
    import openpyxl
    report = catalog.BY_KEY[report_key]
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    blocks = _master_blocks(report_key, masters, with_data)
    _data_entry(wb, report, masters, with_data, blocks)
    companion = catalog.COMPANION.get(report_key)
    if companion:
        _data_entry(wb, catalog.BY_KEY[companion[0]], masters, with_data, blocks,
                    sheet_name=companion[1], at=1)
    _master_sheet(wb, blocks, with_data)
    _instructions(wb, report)
    tid = f"MSH-{report['portal'].upper()}-{report_key.split('_', 1)[1].upper()}-{TEMPLATE_VERSION}"
    _info(wb, report, tid, company, with_data)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def filename_for(report_key: str, with_data: bool) -> str:
    r = catalog.BY_KEY[report_key]
    suffix = "with-master-data" if with_data else "blank"
    return f"Mashara_{r['portal'].upper()}_{r['file'].rsplit('.', 1)[0]}_{suffix}.xlsx"


def build_zip(report_keys: list, masters, company: dict, with_data: bool = True) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for key in report_keys:
            zf.writestr(f"{catalog.BY_KEY[key]['portal'].upper()}/{filename_for(key, with_data)}",
                        build_template(key, masters, company, with_data))
        zf.writestr("README.txt",
                    "Mashara Finance ERP — portal import templates\n"
                    f"Generated {datetime.now(timezone.utc).strftime('%d-%m-%Y %H:%M UTC')} for "
                    f"{company.get('name') or 'all companies'}.\n\n"
                    "Each workbook has four sheets: Data Entry (your data), Master Data (the IDs your "
                    "company may use), Instructions (rules and examples) and Template Information "
                    "(do not edit).\n"
                    "Upload the filled workbooks on Center Management → SIDH / Sankalp / JSDMS Sync → "
                    "Excel / CSV Import. Nothing is saved until you approve the Import Preview.\n")
    return buf.getvalue()
