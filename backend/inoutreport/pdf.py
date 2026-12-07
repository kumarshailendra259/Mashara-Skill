"""Monthly IN-OUT Report — text-based PDF in the official tabular layout.

Text goes through one TextWriter and all rules through one Shape per page, so a
1,000-trainee month renders in seconds instead of minutes.
"""
from __future__ import annotations

import io

import pymupdf

from .engine import hhmm_to_min, min_to_ampm, parse_date

PAPER = {"A4": (595.0, 842.0), "A3": (842.0, 1191.0), "LEGAL": (612.0, 1008.0)}
BLACK = (0, 0, 0)
GREY = (0.45, 0.45, 0.45)
HEAD_FILL = (0.93, 0.93, 0.93)
OFF_FILL = (0.90, 0.90, 0.90)
FONTS = {"helv": pymupdf.Font("helv"), "hebo": pymupdf.Font("hebo")}
_WIDTH: dict = {}


def page_size(paper: str, orientation: str) -> tuple:
    w, h = PAPER.get(str(paper or "A4").upper(), PAPER["A4"])
    return (h, w) if str(orientation or "landscape").lower() == "landscape" else (w, h)


def _unit(text: str, font: str) -> float:
    key = (font, text)
    if key not in _WIDTH:
        _WIDTH[key] = FONTS[font].text_length(text, fontsize=1) or 0.5
    return _WIDTH[key]


def _fit(text: str, font: str, want: float, box: float, floor: float = 3.6) -> float:
    return max(floor, min(want, (box - 1.6) / _unit(text, font)))


class Sheet:
    """One page: batched text (black + grey) and batched rules."""

    def __init__(self, page):
        self.page = page
        self.black = pymupdf.TextWriter(page.rect)
        self.grey = pymupdf.TextWriter(page.rect)
        self.shape = page.new_shape()

    def centre(self, text, x, w, baseline, font="helv", size=6.0, grey=False):
        if text in (None, ""):
            return
        text = str(text)
        size = min(size, _fit(text, font, size, w))
        x += (w - _unit(text, font) * size) / 2
        (self.grey if grey else self.black).append((x, baseline), text, font=FONTS[font],
                                                   fontsize=size)

    def left(self, text, x, w, baseline, font="helv", size=6.0, grey=False):
        if text in (None, ""):
            return
        text = str(text)
        size = min(size, _fit(text, font, size, w))
        (self.grey if grey else self.black).append((x + 1.6, baseline), text, font=FONTS[font],
                                                   fontsize=size)

    def line(self, x1, y1, x2, y2, width=0.4, colour=BLACK):
        self.shape.draw_line(pymupdf.Point(x1, y1), pymupdf.Point(x2, y2))
        self.shape.finish(color=colour, width=width)

    def box(self, x1, y1, x2, y2, fill=None, colour=BLACK, width=0.5):
        self.shape.draw_rect(pymupdf.Rect(x1, y1, x2, y2))
        self.shape.finish(color=colour, fill=fill, width=width)

    def done(self):
        self.shape.commit()
        self.black.write_text(self.page, color=BLACK)
        self.grey.write_text(self.page, color=GREY)


def _date_text(value) -> str:
    d = parse_date(value)
    return d.strftime("%d-%m-%Y") if d else str(value or "")


def _header_lines(cfg: dict, days: list) -> list:
    course = " · ".join([p for p in [cfg.get("course_name"),
                                     (f"QP Code: {cfg['qp_code']}" if cfg.get("qp_code") else "")]
                         if p])
    where = ", ".join([p for p in [cfg.get("center_name"), cfg.get("center_address"),
                                   cfg.get("district"), cfg.get("state")] if p])
    timing = (f"Batch Timing: {min_to_ampm(hhmm_to_min(cfg.get('batch_start'), 540))} to "
              f"{min_to_ampm(hhmm_to_min(cfg.get('batch_end'), 780))}")
    batch = f"Batch ID: {cfg.get('batch_label') or cfg.get('batch_id') or '-'}"
    return [
        (cfg.get("department") or cfg.get("company_name") or "", "hebo", 10.5),
        (course, "hebo", 8.5),
        ("MONTHLY IN-OUT REPORT", "hebo", 11.5),
        (f"Report Start Date: {_date_text(days[0])}    Report End Date: {_date_text(days[-1])}",
         "helv", 8.0),
        (where, "helv", 8.0),
        (f"{timing}    Minimum Session: {cfg.get('min_hours', 4)} Hours    "
         f"Maximum Session: {cfg.get('max_hours', 5)} Hours    {batch}", "helv", 8.0),
    ]


def render(report: dict, days: list, labels: list, rows: list) -> bytes:
    cfg = report.get("config") or {}
    pw, ph = page_size(cfg.get("paper"), cfg.get("orientation"))
    margin = 16.0
    table_w = pw - margin * 2
    scale = table_w / 810.0

    sr_w, code_w, name_w, io_w = 24 * scale, 74 * scale, 132 * scale, 26 * scale
    date_w = max(9.0, (table_w - sr_w - code_w - name_w - io_w) / max(1, len(days)))
    name_w += table_w - (sr_w + code_w + name_w + io_w + date_w * len(days))

    cell_fs = _fit("00:00", "helv", 7.0, date_w)
    row_h = max(7.6, cell_fs + 3.4)
    head_h = row_h + 2.0

    lines = _header_lines(cfg, days)
    header_h = sum(size + 3.2 for text, _, size in lines if text) + 6.0
    usable = ph - margin * 2 - header_h - head_h - 12.0
    per_page = max(1, int(usable // (row_h * 2)))

    doc = pymupdf.open()
    chunks = [rows[i:i + per_page] for i in range(0, len(rows), per_page)] or [[]]
    cols = [("Sr.", sr_w), ("Beneficiary Code", code_w), ("Name of Trainees", name_w),
            ("IN/OUT", io_w)] + [(lbl, date_w) for lbl in labels]
    head_fs = min(6.6, cell_fs + 0.6)
    x0 = margin

    for page_no, chunk in enumerate(chunks, start=1):
        page = doc.new_page(width=pw, height=ph)
        s = Sheet(page)
        y = margin
        for text, font, size in lines:
            if not text:
                continue
            y += size + 1.2
            s.centre(text, margin, table_w, y, font=font, size=size)
            y += 2.0

        top = y + 4.0
        s.box(x0, top, x0 + table_w, top + head_h, fill=HEAD_FILL)
        cx = x0
        for title, width in cols:
            s.centre(title, cx, width, top + head_h - 3.0, font="hebo", size=head_fs)
            cx += width

        y_cursor = top + head_h
        for row in chunk:
            cells = row.get("days") or {}
            block_h = row_h * 2
            mid = y_cursor + row_h
            cx = x0
            s.centre(row.get("sr"), cx, sr_w, mid + 1.0, size=cell_fs + 0.4)
            cx += sr_w
            s.centre(row.get("code"), cx, code_w, mid + 1.0, size=cell_fs + 0.4)
            cx += code_w
            s.left(row.get("name"), cx, name_w, mid + 1.0, size=cell_fs + 0.6)
            cx += name_w
            s.centre("IN", cx, io_w, mid - 2.4, size=cell_fs)
            s.centre("OUT", cx, io_w, y_cursor + block_h - 2.4, size=cell_fs)
            cx += io_w

            for day in days:
                cell = cells.get(day) or {}
                status = cell.get("status") or "NR"
                if status == "P" and cell.get("in"):
                    s.centre(cell.get("in"), cx, date_w, mid - 2.4, size=cell_fs)
                    s.centre(cell.get("out"), cx, date_w, y_cursor + block_h - 2.4, size=cell_fs)
                else:
                    if status in ("WO", "H"):
                        s.box(cx, y_cursor, cx + date_w, y_cursor + block_h, fill=OFF_FILL,
                              colour=None, width=0)
                    s.centre(status, cx, date_w, mid + 1.2, font="hebo", size=cell_fs)
                cx += date_w

            s.line(x0 + sr_w + code_w + name_w, mid, x0 + table_w, mid, width=0.25, colour=GREY)
            y_cursor += block_h
            s.line(x0, y_cursor, x0 + table_w, y_cursor, width=0.4)

        s.box(x0, top, x0 + table_w, y_cursor, fill=None, width=0.6)
        cx = x0
        for _, width in cols:
            cx += width
            if cx < x0 + table_w - 0.5:
                s.line(cx, top, cx, y_cursor, width=0.35)

        foot = (f"{report.get('report_no', '')} · Generated {report.get('generated_at_ist', '')} "
                f"· {len(rows)} trainee(s) · Page {page_no} of {len(chunks)}")
        s.left(foot, margin, table_w - 160, ph - margin + 4, size=6.0, grey=True)
        s.centre("Authorised Signatory", margin + table_w - 150, 150, ph - margin + 4, size=6.0,
                 grey=True)
        s.done()

        if cfg.get("demo"):
            rect = page.rect
            page.insert_textbox(pymupdf.Rect(0, rect.height / 2 - 40, rect.width,
                                             rect.height / 2 + 40),
                                "DEMO - NOT AN ATTENDANCE RECORD", fontname="hebo", fontsize=34,
                                color=(0.86, 0.3, 0.3), align=1)
            page.insert_textbox(pymupdf.Rect(0, 4, rect.width, 22),
                                "DEMO - NOT AN ATTENDANCE RECORD", fontname="hebo", fontsize=10,
                                color=(0.86, 0.3, 0.3), align=1)

    out = io.BytesIO()
    doc.save(out, deflate=True)
    doc.close()
    return out.getvalue()
