"""Reading uploaded files: ZIP / XLSX / XLS / CSV -> worksheets -> clean tables,
plus working out which portal and which report each worksheet holds.

Aadhaar numbers and biometric columns are removed by portal_sync.ingest before any
row is kept, so the import pipeline never sees them.
"""
import io
import re
import zipfile

from portal_sync import ingest

from . import catalog, mapping

MAX_FILE = 25 * 1024 * 1024          # one spreadsheet
MAX_ZIP_TOTAL = 150 * 1024 * 1024    # all members of one ZIP, uncompressed
MAX_ZIP_MEMBERS = 40
MAX_ROWS_PER_SHEET = 60000
SHEET_EXT = (".xlsx", ".xlsm", ".xls", ".csv", ".txt")
TEMPLATE_SHEET = "Template Information"
DATA_SHEET = "Data Entry"


class BadFile(Exception):
    pass


def _is_sheet(name: str) -> bool:
    n = (name or "").lower()
    return n.endswith(SHEET_EXT) and not n.startswith("__") and "/." not in n


def expand(filename: str, data: bytes) -> list:
    """[(filename, bytes)] — a ZIP becomes its spreadsheet members, anything else is itself."""
    name = (filename or "").lower()
    if not (name.endswith(".zip") or (data[:2] == b"PK" and not name.endswith((".xlsx", ".xlsm")))):
        if len(data) > MAX_FILE:
            raise BadFile(f"{filename} is larger than 25 MB. Please split the report and upload in parts.")
        return [(filename, data)]
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise BadFile(f"{filename} could not be opened as a ZIP file.")
    members, total = [], 0
    for info in zf.infolist():
        if info.is_dir() or not _is_sheet(info.filename):
            continue
        if len(members) >= MAX_ZIP_MEMBERS:
            raise BadFile(f"{filename} holds more than {MAX_ZIP_MEMBERS} reports. Please upload it in parts.")
        total += info.file_size
        if total > MAX_ZIP_TOTAL or info.file_size > MAX_FILE:
            raise BadFile(f"{filename} unpacks to more than the size this server accepts. Please upload it in parts.")
        members.append((info.filename.split("/")[-1], zf.read(info)))
    if not members:
        raise BadFile(f"{filename} does not contain any Excel or CSV report.")
    return members


def tables(filename: str, data: bytes) -> list:
    """Worksheets of one file as [{name, headers, rows, dropped_columns, blanked_values}]."""
    try:
        out = ingest.parse_file(filename, data)
    except Exception:  # noqa: BLE001
        raise BadFile(f"{filename} could not be read. Upload the Excel or CSV report exactly as downloaded.")
    if not out:
        raise BadFile(f"No table of data was found in {filename}.")
    for t in out:
        if len(t["rows"]) > MAX_ROWS_PER_SHEET:
            raise BadFile(f"{filename} · {t['name']} has more than {MAX_ROWS_PER_SHEET} rows. "
                          "Please split it and upload in parts.")
    return out


def template_stamp(filename: str, data: bytes) -> dict:
    """Read the 'Template Information' sheet a Mashara standard template carries."""
    name = (filename or "").lower()
    if not (name.endswith((".xlsx", ".xlsm")) or data[:2] == b"PK"):
        return {}
    try:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        if TEMPLATE_SHEET not in wb.sheetnames:
            return {}
        info = {}
        for row in wb[TEMPLATE_SHEET].iter_rows(values_only=True):
            cells = [str(c).strip() for c in (row or []) if c not in (None, "")]
            if len(cells) >= 2:
                info[cells[0].rstrip(":").lower()] = cells[1]
        return info
    except Exception:  # noqa: BLE001
        return {}


# ------------------------------------------------------------------ report detection
def _hint_score(text: str, report: dict) -> float:
    t = mapping.norm(text)
    best = 0.0
    for h in report["hints"]:
        hn = mapping.norm(h)
        if hn and hn in t:
            best = max(best, 0.55 + 0.05 * min(3, len(hn.split())))
    return best


def _header_score(headers: list, report: dict) -> tuple:
    """How well a worksheet's columns fit a report: (share of fields matched, required ok)."""
    rows = mapping.suggest(headers, report["key"])
    ok = mapping.applied(rows)
    req = [m["field"] for m in rows if m["required"]]
    have_req = sum(1 for f in req if f in ok)
    share = len(ok) / max(1, len(rows))
    req_share = have_req / max(1, len(req))
    return round(0.45 * share + 0.55 * req_share, 3), not mapping.blocking(rows)


def detect(filename: str, sheet_name: str, headers: list, portal_hint: str = "",
           profiles: list = None) -> dict:
    """Decide portal + report for one worksheet.

    Returns {report_key, portal, confidence, reason, alternatives, profile_id, mode}.
    Confidence below 0.6 means the user is asked to choose.
    """
    for p in (profiles or []):
        if p.get("format_version") and p["format_version"] == mapping.signature(headers):
            rep = catalog.BY_KEY.get(p["report_key"])
            if rep:
                return {"report_key": rep["key"], "portal": rep["portal"], "confidence": 1.0,
                        "reason": f"matches the saved mapping rule “{p.get('name') or rep['label']}”",
                        "alternatives": [], "profile_id": p["id"], "mode": "profile"}
    scored = []
    for rep in catalog.REPORTS:
        if portal_hint and rep["portal"] != portal_hint:
            continue
        name_hit = max(_hint_score(filename, rep), _hint_score(sheet_name, rep))
        portal_hit = 0.0
        for src in (filename, sheet_name):
            n = mapping.norm(src)
            if rep["portal"] in n or mapping.norm(rep["label"]) in n:
                portal_hit = 0.12
        cols, req_ok = _header_score(headers, rep)
        total = round(min(1.0, 0.45 * name_hit + 0.55 * cols + portal_hit), 3)
        if req_ok and cols >= 0.5:
            total = min(1.0, total + 0.1)
        scored.append((total, cols, name_hit, rep))
    scored.sort(key=lambda s: -s[0])
    if not scored:
        return {"report_key": "", "portal": portal_hint, "confidence": 0.0,
                "reason": "No report type matched these columns.", "alternatives": [],
                "profile_id": None, "mode": "unknown"}
    top = scored[0]
    why = []
    if top[2] > 0:
        why.append("the file name")
    if top[1] >= 0.5:
        why.append("the column titles")
    return {
        "report_key": top[3]["key"], "portal": top[3]["portal"], "confidence": top[0],
        "reason": ("Recognised from " + " and ".join(why)) if why else
                  "The columns only partly fit this report — please confirm.",
        "alternatives": [{"report_key": s[3]["key"], "portal": s[3]["portal"],
                          "label": f"{s[3]['portal'].upper()} · {s[3]['label']}",
                          "confidence": s[0]} for s in scored[1:5] if s[0] > 0.2],
        "profile_id": None, "mode": "detected",
    }


def pick_sheet(filename: str, sheets: list, portal_hint: str = "", profiles: list = None) -> list:
    """Choose the worksheets worth importing from one file.

    A Mashara standard template is identified by its Template Information sheet and only
    its Data Entry sheet is read. A portal report has every data worksheet considered.
    """
    out = []
    for idx, t in enumerate(sheets):
        if t["name"] in (TEMPLATE_SHEET, "Master Data", "Instructions"):
            continue
        det = detect(filename, t["name"], t["headers"], portal_hint, profiles)
        out.append({"sheet_idx": idx, **t, "detection": det})
    return out


DATE_COL = re.compile(r"^\s*(\d{1,2}[-/.]\d{1,2}([-/.]\d{2,4})?|\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
                      r"|\d{1,2}\s*[A-Za-z]{3,9}(\s*\d{2,4})?)\s*$")


def wide_date_columns(headers: list, used_idx: set) -> list:
    """[(index, 'YYYY-MM-DD')] for spare columns whose title is a date (attendance grids)."""
    out = []
    for i, h in enumerate(headers):
        if i in used_idx or not DATE_COL.match(str(h or "")):
            continue
        d = ingest.to_date(str(h).strip())
        if d:
            out.append((i, d))
    return out


def drop_example_row(report_key: str, headers: list, rows: list) -> list:
    """A freshly downloaded template carries one example row — never import it."""
    if not rows:
        return rows
    examples = {mapping.norm(f["label"]): str(f["example"] or "").strip()
                for f in catalog.fields_of(report_key)}
    wanted = [examples.get(mapping.norm(str(h).rstrip(" *")), "") for h in headers]
    first = [str(v or "").strip() for v in rows[0]]
    filled = [(w, v) for w, v in zip(wanted, first) if v]
    if filled and all(w == v for w, v in filled):
        return rows[1:]
    return rows
