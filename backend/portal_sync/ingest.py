"""Report parsing: Excel / CSV / HTML tables -> clean rows -> canonical records.

Aadhaar numbers and biometric fields are removed here, before anything is stored.
"""
import csv
import hashlib
import io
import json
import re
from datetime import date, datetime, timedelta

SENSITIVE_HEADER_RE = re.compile(
    r"aadha?ar|\buid\b|\buidai\b|\bvid\b|biometric\s*(template|data|hash|image|id|code)"
    r"|finger\s*print|\biris\b|face\s*(template|image|data)|thumb", re.I)
_AADHAAR_RE = re.compile(r"(?<!\d)(\d{4})[\s-]?(\d{4})[\s-]?(\d{4})(?!\d)")
_MASKED_AADHAAR_RE = re.compile(r"(?<![A-Za-z0-9])[Xx*]{4}[\s-]?[Xx*]{4}[\s-]?\d{4}(?!\d)")

_VD = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
       [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
       [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
       [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_VP = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
       [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
       [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]


def _verhoeff_ok(num: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(num)):
        c = _VD[c][_VP[i % 8][int(ch)]]
    return c == 0


def _looks_like_aadhaar(text: str) -> bool:
    if _MASKED_AADHAAR_RE.search(text):
        return True
    for m in _AADHAAR_RE.finditer(text):
        n = "".join(m.groups())
        if n[0] not in "01" and _verhoeff_ok(n):
            return True
    return False


def cell_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat() if (v.hour, v.minute, v.second) == (0, 0, 0) else v.isoformat(sep=" ")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return re.sub(r"\s+", " ", str(v)).strip()


def sanitize_table(headers: list, rows: list) -> dict:
    """Drop Aadhaar/biometric columns and blank any remaining Aadhaar-like value."""
    keep = [i for i, h in enumerate(headers) if not SENSITIVE_HEADER_RE.search(h or "")]
    dropped = [headers[i] for i in range(len(headers)) if i not in keep]
    out_rows, blanked = [], 0
    for r in rows:
        nr = []
        for i in keep:
            v = cell_text(r[i]) if i < len(r) else ""
            if v and len(v) >= 12 and _looks_like_aadhaar(v):
                v = ""
                blanked += 1
            nr.append(v)
        if any(nr):
            out_rows.append(nr)
    return {"headers": [cell_text(headers[i]) for i in keep], "rows": out_rows,
            "dropped_columns": dropped, "blanked_values": blanked}


def _pick_header_row(grid: list) -> int:
    """First 'full' row that has at least two worded cells (skips report title lines)."""
    top = [[cell_text(c) for c in r] for r in grid[:20]]
    width = max((sum(1 for c in r if c) for r in top), default=0)
    for i, cells in enumerate(top):
        filled = sum(1 for c in cells if c)
        worded = sum(1 for c in cells if re.search(r"[A-Za-z\u0900-\u097F]", c))
        if filled >= max(2, 0.6 * width) and worded >= 2:
            return i
    return 0


def _grid_to_table(name: str, grid: list):
    grid = [r for r in grid if any(cell_text(c) for c in r)]
    if len(grid) < 2:
        return None
    hi = _pick_header_row(grid)
    headers = [cell_text(c) for c in grid[hi]]
    seen = {}
    for i, h in enumerate(headers):
        if not h:
            headers[i] = f"Column {i + 1}"
        elif h in seen:
            seen[h] += 1
            headers[i] = f"{h} ({seen[h]})"
        else:
            seen[h] = 1
    rows = [list(r) for r in grid[hi + 1:]]
    if not rows:
        return None
    return {"name": name, "headers": headers, "rows": rows}


def _html_tables(text: str) -> list:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(text, "lxml")
    out = []
    for ti, t in enumerate(soup.find_all("table")):
        if t.find("table"):
            continue
        grid = [[c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])] for tr in t.find_all("tr")]
        tb = _grid_to_table(f"Table {ti + 1}", grid)
        if tb:
            out.append(tb)
    return out


def parse_file(filename: str, data: bytes) -> list:
    """Return [{name, headers, rows}] (already sanitised) for a report file."""
    name = (filename or "").lower()
    head = data[:400].lstrip().lower()
    tables = []
    if head.startswith(b"<") or b"<table" in head or name.endswith((".html", ".htm")):
        tables = _html_tables(data.decode("utf-8", "replace"))
    elif name.endswith((".xlsx", ".xlsm")) or data[:2] == b"PK":
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        for ws in wb.worksheets:
            tb = _grid_to_table(ws.title, [list(r) for r in ws.iter_rows(values_only=True)])
            if tb:
                tables.append(tb)
    elif name.endswith(".xls") or data[:4] == b"\xd0\xcf\x11\xe0":
        import xlrd
        wb = xlrd.open_workbook(file_contents=data)
        for sh in wb.sheets():
            grid = []
            for r in range(sh.nrows):
                row = []
                for c in range(sh.ncols):
                    cell = sh.cell(r, c)
                    if cell.ctype == xlrd.XL_CELL_DATE:
                        try:
                            row.append(xlrd.xldate_as_datetime(cell.value, wb.datemode))
                        except Exception:  # noqa: BLE001
                            row.append(cell.value)
                    else:
                        row.append(cell.value)
                grid.append(row)
            tb = _grid_to_table(sh.name, grid)
            if tb:
                tables.append(tb)
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        sample = text[:4000]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        tb = _grid_to_table("Sheet", list(csv.reader(io.StringIO(text), dialect)))
        if tb:
            tables.append(tb)
    out = []
    for tb in tables:
        clean = sanitize_table(tb["headers"], tb["rows"])
        if clean["rows"]:
            out.append({"name": tb["name"], **clean})
    return out


# ---------------------------------------------------------------- column recognition
def norm_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (h or "").lower()).strip()


_BATCH_ID = ["batch id", "batchid", "batch code", "batch no", "batch number", "sdms batch id", "batch uid",
             "sip batch id", "smart batch id", "batch"]
_CAND_ID = ["candidate id", "candidateid", "candidate code", "trainee id", "student id", "learner id",
            "candidate reg no", "candidate registration no", "registration no", "registration number",
            "registration id", "enrollment no", "enrolment no", "enrollment number", "enrolment number",
            "enrollment id", "enrolment id", "sdms candidate id", "candidate uid", "reg no", "sip id",
            "candidate sip id"]
_CAND_NAME = ["candidate name", "trainee name", "student name", "learner name", "name of candidate",
              "name of the candidate", "full name", "name"]
_COMMON_BATCH = {
    "batch_name": ["batch name", "batch title"],
    "start_date": ["batch start date", "start date", "training start date", "batch start"],
    "end_date": ["batch end date", "end date", "training end date", "batch end"],
    "job_role": ["job role", "job role name", "course", "course name", "qualification", "qp name", "trade"],
    "qp_code": ["qp code", "qp", "qp nos code", "qualification pack code", "job role code", "qpcode", "qp id"],
    "center_name": ["training centre name", "training center name", "tc name", "centre name", "center name",
                    "training centre", "training center"],
    "center_code": ["tc id", "tc code", "centre id", "center id", "centre code", "center code",
                    "training centre id", "training center id"],
}
TYPE_FIELDS = {
    "batches": {
        "ext_batch_id": _BATCH_ID, **_COMMON_BATCH,
        "batch_size": ["batch size", "size", "capacity", "batch capacity", "sanctioned strength", "intake"],
        "enrolled_count": ["enrolled", "enrolled candidates", "total enrolled", "candidates enrolled",
                           "enrolled count", "no of candidates", "number of candidates", "total candidates",
                           "trainee count"],
        "batch_status": ["batch status", "status", "current status", "batch stage", "stage"],
        "tp_name": ["training partner", "training partner name", "tp name", "partner name"],
        "project_name": ["project", "project name", "scheme", "scheme name", "programme", "program"],
        "state": ["state", "state name"], "district": ["district", "district name"],
    },
    "enrollment": {
        "ext_candidate_id": _CAND_ID, "ext_batch_id": _BATCH_ID, "candidate_name": _CAND_NAME,
        "gender": ["gender", "sex"], "dob": ["dob", "date of birth", "birth date"],
        "mobile": ["mobile", "mobile no", "mobile number", "phone", "contact no", "contact number", "phone no"],
        "email": ["email", "email id", "e mail", "email address"],
        "father_name": ["father name", "fathers name", "father s name", "guardian name",
                        "father guardian name", "father husband name"],
        "enrollment_date": ["enrollment date", "enrolment date", "date of enrollment", "date of enrolment",
                            "enrolled on", "registration date"],
        "enrollment_status": ["enrollment status", "enrolment status", "candidate status", "trainee status",
                              "status"],
        **_COMMON_BATCH,
    },
    "attendance": {
        "ext_batch_id": _BATCH_ID, "ext_candidate_id": _CAND_ID, "candidate_name": _CAND_NAME,
        "attendance_date": ["attendance date", "date", "session date", "punch date"],
        "attendance_status": ["attendance status", "attendance", "present absent", "p a", "status"],
        "in_time": ["in time", "punch in", "check in", "intime"],
        "out_time": ["out time", "punch out", "check out", "outtime"],
        "present_days": ["present days", "days present", "total present", "no of days present", "present"],
        "total_days": ["total days", "working days", "total sessions", "no of sessions",
                       "total working days", "total classes"],
        "attendance_pct": ["attendance percentage", "attendance pct", "percent attendance", "attendance percent",
                           "percentage"],
    },
    "completion": {
        "ext_candidate_id": _CAND_ID, "ext_batch_id": _BATCH_ID, "candidate_name": _CAND_NAME,
        "completion_status": ["training status", "completion status", "training completion status",
                              "training completed", "completed", "status"],
        "completion_date": ["training completion date", "completion date", "completed on",
                            "date of completion", "training end date"],
    },
}
FIELD_LABELS = {
    "ext_batch_id": "Portal Batch ID", "batch_name": "Batch Name", "start_date": "Start Date",
    "end_date": "End Date", "batch_size": "Batch Size", "enrolled_count": "Enrolled Count",
    "batch_status": "Batch Status", "job_role": "Job Role",
    "qp_code": "QP Code", "center_name": "Training Center", "center_code": "Center Code",
    "tp_name": "Training Partner", "project_name": "Project / Scheme", "state": "State", "district": "District",
    "ext_candidate_id": "Portal Candidate ID", "candidate_name": "Candidate Name", "gender": "Gender",
    "dob": "Date of Birth", "mobile": "Mobile", "email": "Email", "father_name": "Father's Name",
    "enrollment_date": "Enrollment Date", "enrollment_status": "Enrollment Status",
    "attendance_date": "Attendance Date", "attendance_status": "Attendance Status", "in_time": "In Time",
    "out_time": "Out Time", "present_days": "Present Days", "total_days": "Total Days",
    "attendance_pct": "Attendance %", "completion_status": "Training Completion Status",
    "completion_date": "Completion Date",
}
REQUIRED = {"batches": ["ext_batch_id"], "enrollment": ["ext_candidate_id"],
            "attendance": [], "completion": ["ext_candidate_id", "completion_status"]}
DATE_FIELDS = {"start_date", "end_date", "dob", "enrollment_date", "attendance_date", "completion_date"}
INT_FIELDS = {"batch_size", "enrolled_count", "present_days", "total_days"}

_DATE_FORMATS = ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%b-%Y", "%d %b %Y", "%d-%B-%Y",
                 "%d %B %Y", "%d/%b/%Y", "%Y/%m/%d", "%d-%m-%y", "%d/%m/%y", "%d-%b-%y", "%b %d, %Y",
                 "%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%d-%m-%Y %H:%M",
                 "%d/%m/%Y %H:%M", "%Y-%m-%dT%H:%M:%S"]


def to_date(v: str) -> str:
    s = (v or "").strip()
    if not s:
        return ""
    for f in _DATE_FORMATS:
        try:
            return datetime.strptime(s[:19] if "T" in f or "%H" in f else s, f).date().isoformat()
        except ValueError:
            continue
    if re.fullmatch(r"\d{5}", s):
        n = int(s)
        if 30000 < n < 60000:
            return (date(1899, 12, 30) + timedelta(days=n)).isoformat()
    return ""


def _is_date_header(h: str) -> str:
    s = (h or "").strip()
    if not re.search(r"\d", s) or len(s) > 14:
        return ""
    return to_date(s)


def auto_map(headers: list, data_type: str) -> dict:
    """field -> header index, best-effort from the column titles."""
    normed = [norm_header(h) for h in headers]
    mapping, used = {}, set()
    for field, syns in TYPE_FIELDS[data_type].items():
        for syn in syns:
            hit = next((i for i, n in enumerate(normed) if n == syn and i not in used), None)
            if hit is not None:
                mapping[field] = hit
                used.add(hit)
                break
    return mapping


def detect_type(headers: list) -> str:
    """Guess which kind of report a table is, or '' when the columns are not recognised."""
    date_cols = sum(1 for h in headers if _is_date_header(h))
    maps = {t: auto_map(headers, t) for t in TYPE_FIELDS}
    att = maps["attendance"]
    if date_cols >= 3 and ("ext_candidate_id" in att or "candidate_name" in att):
        return "attendance"
    if any(k in att for k in ("attendance_date", "present_days", "attendance_pct", "in_time")) and \
            ("ext_candidate_id" in att or "ext_batch_id" in att):
        normed = " ".join(norm_header(h) for h in headers)
        if "attendance" in normed or "present" in normed or "punch" in normed or "in time" in normed:
            return "attendance"
    comp = maps["completion"]
    if "ext_candidate_id" in comp and ("completion_date" in comp or
                                       any("complet" in norm_header(h) for h in headers)):
        return "completion"
    if "ext_candidate_id" in maps["enrollment"]:
        return "enrollment"
    if "ext_batch_id" in maps["batches"]:
        return "batches"
    return ""


def resolve_map(headers: list, data_type: str, column_map: dict = None) -> dict:
    """Merge a saved/explicit {field: header title} map over the automatic one."""
    mapping = auto_map(headers, data_type)
    for field, title in (column_map or {}).items():
        if field in TYPE_FIELDS[data_type] and title in headers:
            mapping[field] = headers.index(title)
    return mapping


def missing_required(mapping: dict, data_type: str, headers: list) -> list:
    miss = [f for f in REQUIRED[data_type] if f not in mapping]
    if data_type == "attendance":
        if "ext_candidate_id" not in mapping and "ext_batch_id" not in mapping:
            miss.append("ext_candidate_id")
        has_daily = "attendance_date" in mapping or sum(1 for h in headers if _is_date_header(h)) >= 3
        has_summary = any(k in mapping for k in ("present_days", "attendance_pct"))
        if not has_daily and not has_summary:
            miss.append("attendance_date")
    return miss


def _clean_value(field: str, v: str):
    v = (v or "").strip()
    if v in ("-", "--", "NA", "N/A", "null", "None", "nan"):
        return ""
    if field in DATE_FIELDS:
        return to_date(v)
    if field in INT_FIELDS:
        m = re.search(r"-?\d+", v.replace(",", ""))
        return int(m.group()) if m else ""
    if field == "attendance_pct":
        m = re.search(r"\d+(\.\d+)?", v)
        return round(float(m.group()), 2) if m else ""
    if field == "mobile":
        d = re.sub(r"\D", "", v)
        return d[-10:] if len(d) >= 10 else ""
    if field == "gender":
        c = v[:1].upper()
        return {"M": "M", "F": "F"}.get(c, "O" if v else "")
    return v


def build_records(headers: list, rows: list, data_type: str, mapping: dict) -> dict:
    """Rows -> canonical dict records. Returns {records, failed}."""
    records, failed = [], 0
    date_cols = [(i, _is_date_header(h)) for i, h in enumerate(headers)]
    date_cols = [(i, d) for i, d in date_cols if d and i not in mapping.values()]
    wide = data_type == "attendance" and "attendance_date" not in mapping and len(date_cols) >= 3
    for r in rows:
        rec = {}
        for field, idx in mapping.items():
            val = _clean_value(field, r[idx] if idx < len(r) else "")
            if val != "":
                rec[field] = val
        if data_type == "batches" and not rec.get("ext_batch_id"):
            failed += 1
            continue
        if data_type in ("enrollment", "completion") and not rec.get("ext_candidate_id"):
            failed += 1
            continue
        if data_type == "attendance":
            if not rec.get("ext_candidate_id") and not rec.get("ext_batch_id"):
                failed += 1
                continue
            if wide:
                base = {k: v for k, v in rec.items() if k in ("ext_batch_id", "ext_candidate_id", "candidate_name")}
                for i, d in date_cols:
                    mark = (r[i] if i < len(r) else "").strip()
                    if mark:
                        records.append({**base, "attendance_date": d, "attendance_status": mark})
                if any(k in rec for k in ("present_days", "attendance_pct")):
                    records.append({k: v for k, v in rec.items() if k != "attendance_date"})
                continue
            if not rec.get("attendance_date") and not any(k in rec for k in ("present_days", "attendance_pct")):
                failed += 1
                continue
        records.append(rec)
    return {"records": records, "failed": failed}


def record_hash(rec: dict) -> str:
    return hashlib.sha1(json.dumps(rec, sort_keys=True, default=str).encode()).hexdigest()
