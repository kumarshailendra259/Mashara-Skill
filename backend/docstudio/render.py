"""PDF engine: rasterise an uploaded blank letterhead for the designer, and write
real selectable text onto that very page for the generated document.

The uploaded PDF is never rebuilt — its page size, letterhead artwork, borders and
watermark stay exactly as they are; only new text and images are drawn on top.
"""
from __future__ import annotations

import io
import re
from datetime import date, datetime

import pymupdf

FONTS = {
    "Helvetica": ("helv", "hebo", "heit", "hebi"),
    "Times": ("tiro", "tibo", "tiit", "tibi"),
    "Courier": ("cour", "cobo", "coit", "cobi"),
}
DATE_FORMATS = {
    "dd-mm-yyyy": "%d-%m-%Y", "dd/mm/yyyy": "%d/%m/%Y", "yyyy-mm-dd": "%Y-%m-%d",
    "dd Mon yyyy": "%d %b %Y", "dd Month yyyy": "%d %B %Y", "Mon yyyy": "%b %Y",
    "Month yyyy": "%B %Y",
}
ALIGN = {"left": 0, "center": 1, "centre": 1, "right": 2, "justify": 3}
MAX_PAGES = 20


def _font(name: str, bold: bool, italic: bool) -> str:
    fam = FONTS.get(name or "Helvetica", FONTS["Helvetica"])
    if bold and italic:
        return fam[3]
    if bold:
        return fam[1]
    if italic:
        return fam[2]
    return fam[0]


def _rgb(hex_color: str) -> tuple:
    h = (hex_color or "#111111").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return (0.07, 0.07, 0.07)


def parse_date(value):
    s = str(value or "").strip()
    if not s:
        return None
    if isinstance(value, (datetime, date)):
        return value if isinstance(value, datetime) else datetime(value.year, value.month, value.day)
    s = s.split("T")[0].split(" ")[0] if re.search(r"\d{4}-\d{2}-\d{2}", s) else s
    for f in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%y", "%d/%m/%y", "%d %b %Y", "%d %B %Y",
              "%b %Y", "%B %Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, f)
        except ValueError:
            continue
    return None


def parse_money(value):
    s = str(value if value is not None else "").strip()
    if not s:
        return None
    s = s.replace("₹", "").replace(",", "").replace("Rs.", "").replace("Rs", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def money_in(amount: float, symbol: bool = True, decimals: bool = True) -> str:
    """Indian grouping: 12,34,567.00"""
    neg = amount < 0
    whole = int(abs(amount))
    frac = abs(amount) - whole
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = f"{head},{tail}"
    if decimals:
        s = f"{s}.{int(round(frac * 100)):02d}"
    return ("₹ " if symbol else "") + ("-" if neg else "") + s


def format_value(ph: dict, raw) -> str:
    kind = ph.get("kind") or "text"
    if raw is None:
        return ""
    if kind == "date":
        d = parse_date(raw)
        if not d:
            return str(raw)
        return d.strftime(DATE_FORMATS.get(ph.get("date_format") or "dd-mm-yyyy", "%d-%m-%Y"))
    if kind == "money":
        amt = parse_money(raw)
        if amt is None:
            return str(raw)
        return money_in(amt, symbol=ph.get("currency_symbol", True),
                        decimals=ph.get("decimals", True))
    text = str(raw)
    case = ph.get("text_case")
    if case == "upper":
        text = text.upper()
    elif case == "title":
        text = text.title()
    return (ph.get("prefix") or "") + text + (ph.get("suffix") or "")


# ------------------------------------------------------------------ reading
def pdf_pages(data: bytes) -> list:
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.page_count > MAX_PAGES:
            raise ValueError(f"This PDF has {doc.page_count} pages; up to {MAX_PAGES} are supported.")
        return [{"page": i + 1, "width": round(p.rect.width, 2), "height": round(p.rect.height, 2)}
                for i, p in enumerate(doc)]


def page_image(data: bytes, page_no: int, zoom: float = 1.5) -> bytes:
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        page = doc[max(0, min(page_no - 1, doc.page_count - 1))]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        return pix.tobytes("png")


# ------------------------------------------------------------------ writing
def _put_text(page, ph: dict, text: str, warnings: list):
    rect = pymupdf.Rect(ph["x"], ph["y"], ph["x"] + ph.get("w", 200), ph["y"] + ph.get("h", 24))
    font = _font(ph.get("font"), ph.get("bold"), ph.get("italic"))
    size = float(ph.get("size") or 11)
    colour = _rgb(ph.get("color"))
    align = ALIGN.get((ph.get("align") or "left").lower(), 0)
    body = text if ph.get("multiline") else text.replace("\n", " ")
    left = page.insert_textbox(rect, body, fontname=font, fontsize=size, color=colour,
                               align=align, lineheight=ph.get("line_height") or 1.25)
    if left < 0:   # did not fit — step the size down before clipping
        for trial in (0.9, 0.8, 0.7, 0.6):
            page.draw_rect(rect, color=None, fill=None)
            left = page.insert_textbox(rect, body, fontname=font, fontsize=size * trial,
                                       color=colour, align=align,
                                       lineheight=ph.get("line_height") or 1.25)
            if left >= 0:
                size = size * trial
                break
        if left < 0:
            warnings.append(f"{ph.get('label') or ph.get('field')}: text is longer than its box")
    if ph.get("underline") and body.strip():
        y = rect.y0 + size * 1.08
        width = min(rect.width, pymupdf.get_text_length(body, fontname=font, fontsize=size))
        x0 = rect.x0 if align == 0 else (rect.x0 + (rect.width - width) / 2 if align == 1
                                         else rect.x1 - width)
        page.draw_line(pymupdf.Point(x0, y), pymupdf.Point(x0 + width, y),
                       color=colour, width=max(0.4, size / 18))


def _put_image(page, ph: dict, data: bytes, warnings: list):
    rect = pymupdf.Rect(ph["x"], ph["y"], ph["x"] + ph.get("w", 110), ph["y"] + ph.get("h", 140))
    try:
        page.insert_image(rect, stream=data, keep_proportion=ph.get("keep_ratio", True))
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"{ph.get('label') or 'image'}: could not be placed ({exc})")


def _put_table(page, ph: dict, values: dict, warnings: list):
    rows = ph.get("table_rows") or []
    if not rows:
        return
    x, y = float(ph["x"]), float(ph["y"])
    width = float(ph.get("w") or 300)
    rh = float(ph.get("row_height") or 18)
    size = float(ph.get("size") or 10)
    font = _font(ph.get("font"), ph.get("bold"), ph.get("italic"))
    bold = _font(ph.get("font"), True, False)
    colour = _rgb(ph.get("color"))
    label_w = width * float(ph.get("label_width_pct") or 0.6)
    lines = []
    if ph.get("show_header"):
        lines.append((ph.get("header_label") or "Particulars", ph.get("header_value") or "Amount",
                      True))
    for r in rows:
        raw = values.get(r.get("field"), "")
        cell = format_value({"kind": r.get("kind") or "money",
                             "currency_symbol": ph.get("currency_symbol", False)}, raw)
        lines.append((r.get("label") or r.get("field"), cell, False))
    if ph.get("show_total"):
        total = sum(parse_money(values.get(r.get("field"))) or 0 for r in rows)
        lines.append((ph.get("total_label") or "Total",
                      money_in(total, symbol=ph.get("currency_symbol", False)), True))
    for i, (left, right, strong) in enumerate(lines):
        top = y + i * rh
        if top + rh > page.rect.height:
            warnings.append(f"{ph.get('label') or 'table'}: {len(lines) - i} row(s) ran past the page")
            break
        f = bold if strong else font
        page.insert_textbox(pymupdf.Rect(x + 3, top + 2, x + label_w - 3, top + rh),
                            str(left), fontname=f, fontsize=size, color=colour)
        page.insert_textbox(pymupdf.Rect(x + label_w, top + 2, x + width - 3, top + rh),
                            str(right), fontname=f, fontsize=size, color=colour, align=2)
        if ph.get("grid", True):
            page.draw_rect(pymupdf.Rect(x, top, x + width, top + rh),
                           color=_rgb(ph.get("grid_color") or "#9CA3AF"), width=0.4)
            page.draw_line(pymupdf.Point(x + label_w, top), pymupdf.Point(x + label_w, top + rh),
                           color=_rgb(ph.get("grid_color") or "#9CA3AF"), width=0.4)


def _watermark(doc, note: str):
    for page in doc:
        rect = page.rect
        page.insert_textbox(pymupdf.Rect(0, rect.height / 2 - 60, rect.width, rect.height / 2 + 60),
                            note, fontname="hebo", fontsize=34, color=(0.85, 0.2, 0.2),
                            align=1, rotate=0, overlay=True, fill_opacity=0.28)
        page.insert_textbox(pymupdf.Rect(0, 12, rect.width, 40), note, fontname="hebo",
                            fontsize=11, color=(0.85, 0.2, 0.2), align=1, fill_opacity=0.6)


def render(background: bytes, placeholders: list, values: dict,
           images: dict | None = None, draft_note: str = "") -> tuple[bytes, list]:
    """Draw one document. Returns (pdf bytes, warnings)."""
    warnings: list = []
    images = images or {}
    with pymupdf.open(stream=background, filetype="pdf") as doc:
        for ph in placeholders:
            pno = int(ph.get("page") or 1)
            if pno < 1 or pno > doc.page_count:
                warnings.append(f"{ph.get('label') or ph.get('field')}: page {pno} is not in this template")
                continue
            page = doc[pno - 1]
            kind = ph.get("kind") or "text"
            if kind == "image":
                blob = images.get(ph.get("field"))
                if blob:
                    _put_image(page, ph, blob, warnings)
                elif ph.get("required"):
                    warnings.append(f"{ph.get('label') or ph.get('field')}: no image supplied")
                continue
            if kind == "table":
                _put_table(page, ph, values, warnings)
                continue
            if ph.get("static_text"):
                text = str(ph["static_text"])
            else:
                text = format_value(ph, values.get(ph.get("field")))
            if text == "":
                continue
            _put_text(page, ph, text, warnings)
        if draft_note:
            _watermark(doc, draft_note)
        out = io.BytesIO()
        doc.save(out, garbage=0, deflate=True)
    return out.getvalue(), warnings


def sample_pdf(note: str = "SAMPLE – NOT VALID") -> bytes:
    """A watermarked stand-in used only for demonstration files."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(40, 60, 560, 160),
                        "Mashara Documents Studio\nDemonstration file only",
                        fontname="hebo", fontsize=18, align=1)
    _watermark(doc, note)
    out = io.BytesIO()
    doc.save(out)
    doc.close()
    return out.getvalue()
