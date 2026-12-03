"""Column mapping engine: Excel column titles -> Mashara ERP fields.

Matching ladder (highest confidence first): exact title, case-insensitive title,
normalised title, known alias, normalised alias, token containment, fuzzy similarity.
Only matches at or above AUTO_MIN are applied without asking. Anything weaker is a
*suggestion* an administrator must confirm, so an uncertain mapping is never committed.
"""
import hashlib
import json
import re
from difflib import SequenceMatcher

from . import catalog

AUTO_MIN = 0.90        # applied automatically
SUGGEST_MIN = 0.58     # shown as a suggestion, needs confirmation

_NOISE = re.compile(r"\b(sl|sr|s)\s*no\b|\bthe\b|\bof\b|\bas\b|\bper\b", re.I)
_TRAIL = re.compile(r"\s*\((?:in\s*)?(?:rs|inr|₹|yyyy[^)]*|dd[^)]*|nos?|numbers?)\.?\)\s*$", re.I)


def norm(h: str) -> str:
    s = _TRAIL.sub("", str(h or ""))
    s = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    s = _NOISE.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def tokens(h: str) -> set:
    return {t for t in norm(h).split() if len(t) > 1}


def signature(headers: list) -> str:
    """Stable fingerprint of a report's column layout (the 'format version')."""
    sig = sorted({norm(h) for h in headers if norm(h)})
    return hashlib.sha1(json.dumps(sig).encode()).hexdigest()[:16]


_TYPE_RE = {
    "date": re.compile(r"^\s*(\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|\d{1,2}\s*[A-Za-z]{3,9}\s*\d{2,4})"),
    "int": re.compile(r"^-?[\d,]+(\.0+)?$"),
    "decimal": re.compile(r"^-?[\d,]*\.?\d+$"),
    "mobile": re.compile(r"^[\s+\-()0-9]{10,16}$"),
    "email": re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$"),
}


def _type_fit(field_type: str, samples: list) -> float:
    """-0.12 .. +0.06 nudge from whether the sample values look like the field's type."""
    vals = [str(v).strip() for v in samples if str(v or "").strip()][:12]
    if not vals or field_type == "text":
        return 0.0
    rx = _TYPE_RE.get(field_type)
    if not rx:
        return 0.0
    hit = sum(1 for v in vals if rx.match(v.replace(",", "") if field_type in ("int", "decimal") else v))
    share = hit / len(vals)
    if share >= 0.8:
        return 0.06
    if share >= 0.4:
        return 0.0
    return -0.12


def _title_score(header: str, field: dict) -> tuple:
    """(score, reason) from the column title alone."""
    h, hn = str(header or "").strip(), norm(header)
    label, ln = field["label"], norm(field["label"])
    if h == label:
        return 1.0, "exact column title"
    if h.lower() == label.lower():
        return 0.98, "same title, different case"
    if hn and hn == ln:
        return 0.95, "same title once punctuation is ignored"
    al = [str(a) for a in field["aliases"]]
    if h.lower() in [a.lower() for a in al]:
        return 0.93, "known portal column name"
    aln = [norm(a) for a in al]
    if hn and hn in aln:
        return 0.91, "known portal column name"
    # key itself (Mashara standard template round-trip)
    if hn and hn == norm(field["key"]):
        return 0.92, "Mashara field name"
    ht = tokens(header)
    if ht:
        for a, an in zip(al, aln):
            at = {t for t in an.split() if len(t) > 1}
            if at and (at <= ht or ht <= at):
                return 0.86, f"close to “{a}”"
        lt = tokens(label)
        if lt and (lt <= ht or ht <= lt):
            return 0.84, "title contains the field name"
    best, src = 0.0, ""
    for a, an in zip([label] + al, [ln] + aln):
        if not an or not hn:
            continue
        r = SequenceMatcher(None, hn, an).ratio()
        if r > best:
            best, src = r, a
    if best >= 0.72:
        return round(0.55 + (best - 0.72) * 1.0, 3), f"looks similar to “{src}”"
    return 0.0, ""


def suggest(headers: list, report_key: str, samples: dict = None,
            saved: dict = None, overrides: dict = None) -> list:
    """Map every ERP field of a report to one of the report's columns.

    `saved` / `overrides` are {field_key: column title}; a saved rule confirmed by an
    administrator is treated as certain, an override is the administrator's own choice.
    Returns one row per ERP field: {field, label, required, source, source_idx,
    confidence, status, reason, sample}.
    """
    samples = samples or {}
    fields = catalog.fields_of(report_key)
    pairs = []
    for fi, f in enumerate(fields):
        for hi, h in enumerate(headers):
            s, reason = _title_score(h, f)
            if s <= 0:
                continue
            s = max(0.0, min(1.0, s + _type_fit(f["type"], samples.get(hi, []))))
            if s >= SUGGEST_MIN:
                pairs.append((s, fi, hi, reason))
    pairs.sort(key=lambda p: (-p[0], p[1], p[2]))
    taken_f, taken_h, chosen = set(), set(), {}
    for s, fi, hi, reason in pairs:
        if fi in taken_f or hi in taken_h:
            continue
        taken_f.add(fi)
        taken_h.add(hi)
        chosen[fi] = (hi, s, reason)

    lower = {str(h).strip().lower(): i for i, h in enumerate(headers)}
    normed = {norm(h): i for i, h in enumerate(headers) if norm(h)}

    def find_col(title):
        t = str(title or "").strip()
        if t in headers:
            return headers.index(t)
        return lower.get(t.lower(), normed.get(norm(t)))

    out = []
    for fi, f in enumerate(fields):
        hi, s, reason = chosen.get(fi, (None, 0.0, ""))
        status = "auto" if s >= AUTO_MIN else ("suggested" if hi is not None else "unmapped")
        for src, st, why in ((saved or {}).get(f["key"]), "saved", "saved mapping rule"), \
                            ((overrides or {}).get(f["key"]), "manual", "chosen by an administrator"):
            if src is None:
                continue
            if src == "":          # explicit "leave this field empty"
                hi, s, status, reason = None, 0.0, "skipped", why
                continue
            col = find_col(src)
            if col is not None:
                hi, s, status, reason = col, 1.0, st, why
        out.append({
            "field": f["key"], "label": f["label"], "type": f["type"], "required": f["required"],
            "master": f["master"], "source": headers[hi] if hi is not None else "",
            "source_idx": hi, "confidence": round(s, 3), "status": status, "reason": reason,
            "sample": next((str(v) for v in samples.get(hi, []) if str(v or "").strip()), "")
            if hi is not None else "",
        })
    return out


def applied(mapping: list) -> dict:
    """{field_key: column index} for the rows that may be used right now."""
    return {m["field"]: m["source_idx"] for m in mapping
            if m["source_idx"] is not None and m["status"] in ("auto", "saved", "manual")}


def blocking(mapping: list) -> list:
    """Required fields that are not mapped with certainty — processing must stop."""
    ok = applied(mapping)
    return [m["label"] for m in mapping if m["required"] and m["field"] not in ok]


def unused_columns(headers: list, mapping: list) -> list:
    used = {m["source_idx"] for m in mapping if m["source_idx"] is not None}
    return [h for i, h in enumerate(headers) if i not in used]
