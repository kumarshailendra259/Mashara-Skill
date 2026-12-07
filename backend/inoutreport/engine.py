"""Monthly IN-OUT Report — calendar, session timing engine and validation.

Times are built from the batch timing the user configures: an IN punch inside the
opening window and an OUT punch a configured number of hours later, with a cap on
how often the same IN/OUT pair may repeat on one date.
"""
from __future__ import annotations

import math
import random
from calendar import monthrange
from datetime import date, timedelta

WEEK_CODES = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]   # python weekday(): 0 = Monday
WEEK_LABELS = [("0", "Sunday"), ("1", "Monday"), ("2", "Tuesday"), ("3", "Wednesday"),
               ("4", "Thursday"), ("5", "Friday"), ("6", "Saturday")]

STATUSES = {
    "P": "Present", "A": "Absent", "WO": "Weekly Off", "H": "Holiday",
    "L": "Leave", "MP": "Missing Punch", "NR": "No Record",
}

DEFAULTS = {
    "batch_start": "09:00", "batch_end": "13:00",
    "min_hours": 4.0, "max_hours": 5.0,
    "in_window_minutes": 60,          # IN punch lands inside 1 hour of the batch start
    "weekly_offs": ["0"],             # Sunday
    "holidays": [],
    "absent_days": 2,                 # per candidate, spread over working days
    "max_duplicate_pct": 25,          # same IN+OUT pair on one date
    "paper": "A4", "orientation": "landscape", "demo": False,
}


def hhmm_to_min(value, fallback: int = 540) -> int:
    text = str(value or "").strip().upper().replace(".", ":")
    if not text:
        return fallback
    pm = "PM" in text
    am = "AM" in text
    text = text.replace("AM", "").replace("PM", "").strip()
    parts = text.split(":")
    try:
        h = int(parts[0])
        m = int(parts[1]) if len(parts) > 1 and parts[1] != "" else 0
    except ValueError:
        return fallback
    if pm and h < 12:
        h += 12
    if am and h == 12:
        h = 0
    return max(0, min(24 * 60 - 1, h * 60 + m))


def min_to_hhmm(minutes: int) -> str:
    minutes = int(minutes) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def min_to_ampm(minutes: int) -> str:
    minutes = int(minutes) % (24 * 60)
    h, m = minutes // 60, minutes % 60
    suffix = "AM" if h < 12 else "PM"
    hh = h % 12 or 12
    return f"{hh:02d}:{m:02d} {suffix}"


def parse_date(value):
    text = str(value or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            from datetime import datetime
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def day_label(d: date) -> str:
    return f"{d.day}{WEEK_CODES[d.weekday()]}"


def period(cfg: dict) -> list:
    """Every date the report covers: the whole month, or the custom window inside it."""
    year, month = int(cfg.get("year") or 0), int(cfg.get("month") or 0)
    start = parse_date(cfg.get("start_date"))
    end = parse_date(cfg.get("end_date"))
    if not (start and end) and year and month:
        last = monthrange(year, month)[1]
        start = start or date(year, month, 1)
        end = end or date(year, month, last)
    if not (start and end):
        raise ValueError("Choose the month and year, or a start and end date.")
    if end < start:
        raise ValueError("The end date cannot be before the start date.")
    if (end - start).days > 92:
        raise ValueError("A report can cover at most about three months.")
    days, cur = [], start
    while cur <= end:
        days.append(cur)
        cur += timedelta(days=1)
    return days


def off_kind(d: date, weekly_offs: set, holidays: set) -> str:
    if d.isoformat() in holidays:
        return "H"
    sunday_first = str((d.weekday() + 1) % 7)       # 0 = Sunday .. 6 = Saturday
    return "WO" if sunday_first in weekly_offs else ""


def _cfg(cfg: dict) -> dict:
    out = {**DEFAULTS, **{k: v for k, v in (cfg or {}).items() if v not in (None, "")}}
    out["weekly_offs"] = {str(w) for w in (out.get("weekly_offs") or [])}
    out["holidays"] = {str(h)[:10] for h in (out.get("holidays") or [])}
    return out


def build(rows: list, cfg: dict, seed: int | None = None) -> dict:
    """Fill every candidate row with a status (and IN/OUT) for each date in the period."""
    conf = _cfg(cfg)
    days = period(conf)
    rng = random.Random(seed if seed is not None else random.randrange(1, 10**9))
    start_min = hhmm_to_min(conf["batch_start"], 540)
    window = max(0, int(conf.get("in_window_minutes") or 60))
    min_dur = int(round(float(conf["min_hours"]) * 60))
    max_dur = max(min_dur, int(round(float(conf["max_hours"]) * 60)))
    dup_pct = max(1, min(100, int(conf.get("max_duplicate_pct") or 25)))

    work_days = [d for d in days if not off_kind(d, conf["weekly_offs"], conf["holidays"])]
    cap = max(1, math.ceil(len(rows) * dup_pct / 100.0))
    used = {d.isoformat(): {} for d in days}
    default_absent = max(0, int(conf.get("absent_days") or 0))

    built = []
    for row in rows:
        want_absent = row.get("absent_days")
        want_absent = default_absent if want_absent in (None, "") else int(want_absent)
        want_absent = max(0, min(len(work_days), want_absent))
        absent_on = set(rng.sample([d.isoformat() for d in work_days], want_absent)) \
            if want_absent else set()
        cells = {}
        for d in days:
            key = d.isoformat()
            off = off_kind(d, conf["weekly_offs"], conf["holidays"])
            if off:
                cells[key] = {"status": off, "in": "", "out": ""}
                continue
            if key in absent_on:
                cells[key] = {"status": "A", "in": "", "out": ""}
                continue
            pair = None
            for _ in range(40):
                in_min = start_min + rng.randint(0, window)
                out_min = in_min + rng.randint(min_dur, max_dur)
                candidate = (in_min, out_min)
                if used[key].get(candidate, 0) < cap:
                    pair = candidate
                    break
            if pair is None:                     # window exhausted — shift by a minute
                in_min = start_min + rng.randint(0, window)
                pair = (in_min, in_min + rng.randint(min_dur, max_dur))
            used[key][pair] = used[key].get(pair, 0) + 1
            cells[key] = {"status": "P", "in": min_to_hhmm(pair[0]), "out": min_to_hhmm(pair[1])}
        built.append({**row, "days": cells})

    return {"days": [d.isoformat() for d in days],
            "labels": [day_label(d) for d in days],
            "rows": built, "seed": rng.randrange(1, 10**9) if seed is None else seed,
            "working_days": len(work_days), "total_days": len(days)}


def validate(days: list, rows: list, cfg: dict) -> list:
    """Every cell that an officer should look at. Nothing is corrected automatically."""
    conf = _cfg(cfg)
    start_min = hhmm_to_min(conf["batch_start"], 540)
    min_dur = int(round(float(conf["min_hours"]) * 60))
    max_dur = max(min_dur, int(round(float(conf["max_hours"]) * 60)))
    window = max(0, int(conf.get("in_window_minutes") or 60))
    # The plan allows an IN punch inside the opening window and an OUT punch up to the
    # maximum session later, so that is the band a punch may legitimately fall in.
    earliest_in = start_min - 15
    latest_out = start_min + window + max_dur + 15
    issues = []
    for row in rows:
        for day in days:
            cell = (row.get("days") or {}).get(day) or {}
            status = cell.get("status") or "NR"
            if status in ("WO", "H", "A", "L"):
                continue
            if status in ("MP", "NR"):
                issues.append({"code": row.get("code"), "name": row.get("name"), "date": day,
                               "problem": "Present day with no verified punch"})
                continue
            i, o = hhmm_to_min(cell.get("in"), -1), hhmm_to_min(cell.get("out"), -1)
            if not cell.get("in") or not cell.get("out"):
                issues.append({"code": row.get("code"), "name": row.get("name"), "date": day,
                               "problem": "IN or OUT time is empty"})
            elif o <= i:
                issues.append({"code": row.get("code"), "name": row.get("name"), "date": day,
                               "problem": "OUT time is not after the IN time"})
            elif not (min_dur - 1 <= o - i <= max_dur + 1):
                issues.append({"code": row.get("code"), "name": row.get("name"), "date": day,
                               "problem": f"Session of {(o - i) // 60}h {(o - i) % 60:02d}m is "
                                          f"outside the allowed {conf['min_hours']}–"
                                          f"{conf['max_hours']} hours"})
            elif i < earliest_in or o > latest_out:
                issues.append({"code": row.get("code"), "name": row.get("name"), "date": day,
                               "problem": "Punch falls outside the configured batch timing"})
    return issues


def duplicate_report(days: list, rows: list) -> dict:
    """How often the busiest IN+OUT pair repeats on a date — the user's 25–30% rule."""
    worst, worst_day, total = 0.0, "", len(rows) or 1
    for day in days:
        counts = {}
        for row in rows:
            cell = (row.get("days") or {}).get(day) or {}
            if cell.get("status") == "P" and cell.get("in"):
                k = (cell["in"], cell.get("out"))
                counts[k] = counts.get(k, 0) + 1
        if counts:
            top = max(counts.values())
            pct = round(top * 100.0 / total, 1)
            if pct > worst:
                worst, worst_day = pct, day
    return {"max_repeat_pct": worst, "on_date": worst_day}
