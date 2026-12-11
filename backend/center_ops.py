"""Center Management pages: one summary + register per function (work orders, batches, enrollment, attendance,
assessment, certification, placement, closure). Read side. Every query is limited to the caller's mapped centers."""
import csv
import io
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Response

logger = logging.getLogger(__name__)
IST = timezone(timedelta(hours=5, minutes=30))
LOW_ATTENDANCE_PCT = 75
DEFAULT_REQ = {"min_attendance_pct": 70, "min_placement_pct": 70, "require_assessment": True,
               "require_certification": True, "required_documents": []}
LIFECYCLE = ["Draft", "Upcoming", "Active", "Training Completed", "Assessment Pending", "Assessment Completed",
             "Certification Pending", "Certified", "Placement in Progress", "Closed"]
LC_INDEX = {s: i for i, s in enumerate(LIFECYCLE)}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

WO_READ = {"admin", "manager", "senior_manager", "accountant", "hr", "center_manager"}
TARGET_ADMIN = {"admin", "manager", "senior_manager"}
STAGE_READ = {"admin", "manager", "senior_manager", "hr", "center_manager", "accountant"}
STAGE_WRITE = {"admin", "manager", "senior_manager", "hr", "center_manager"}
PAGES = {
    "work-orders": {"menu": "batch.targets", "read": WO_READ, "write": TARGET_ADMIN, "path": "/center/work-orders"},
    "batches": {"menu": "batch.creation", "read": WO_READ | {"partner"}, "path": "/center/batches",
                "write": {"admin", "manager", "senior_manager", "center_manager"}},
    "enrollment": {"menu": "batch.enrollment", "read": STAGE_READ, "write": STAGE_WRITE, "path": "/center/enrollment"},
    "attendance": {"menu": "batch.attendance", "read": STAGE_READ, "write": STAGE_WRITE, "path": "/center/attendance"},
    "assessment": {"menu": "batch.assessment", "read": STAGE_READ, "write": STAGE_WRITE, "path": "/center/assessment"},
    "certification": {"menu": "batch.certification", "read": STAGE_READ, "write": STAGE_WRITE,
                      "path": "/center/certification"},
    "placement": {"menu": "batch.placement", "read": STAGE_READ, "write": STAGE_WRITE, "path": "/center/placement"},
    "closure": {"menu": "batch.closure", "read": STAGE_READ, "path": "/center/closure",
                "write": {"admin", "manager", "senior_manager", "accountant"}},
}
BATCH_FIELDS = {"_id": 0, "id": 1, "name": 1, "sdms_batch_id": 1, "project_id": 1, "center_id": 1, "work_order_id": 1,
                "target_id": 1, "fy_year": 1, "target_year": 1, "start_date": 1, "end_date": 1, "total_beneficiaries": 1,
                "lifecycle_status": 1, "closed": 1, "auto_closed_at": 1, "lifecycle_history": 1, "closure_approval": 1,
                "closure_documents": 1, "job_role": 1, "job_role_hours": 1,
                "assessment_date": 1, "assessment_agency": 1, "assessor_name": 1, "work_order_value": 1,
                "created_at": 1, "updated_at": 1}


def is_role(user: dict, roles) -> bool:
    """Role membership. The Super Admin and the Company Admin (confined to its
    own company by the centre scope) are admitted wherever `admin` is."""
    role = user.get("role")
    return role in roles or (role in ("super_admin", "company_admin") and "admin" in roles)


def today_ist() -> str:
    return datetime.now(IST).date().isoformat()


def iso_date(v):
    """YYYY-MM-DD, DD-MM-YYYY or DD/MM/YYYY -> ISO date, '' when blank, None when unreadable."""
    v = str(v or "").strip()[:10]
    if not v:
        return ""
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def cq(ids, field: str = "center_id") -> dict:
    return {} if ids is None else {field: {"$in": sorted(ids)}}


def _n(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _pct(a, b, digits: int = 1):
    return round(a / b * 100, digits) if b else None


def _col(key, label, kind="text") -> dict:
    return {"key": key, "label": label, "type": kind}


def _kpi(key, label, value, fmt="number", sub=None, tab=None, link=None) -> dict:
    return {"key": key, "label": label, "value": value, "format": fmt, "sub": sub, "tab": tab, "link": link}


def _pend(key, label, count, tone="amber", tab=None, link=None) -> dict:
    return {"key": key, "label": label, "count": count, "tone": tone, "tab": tab, "link": link}


def _tabs(rows: list, defs: list) -> list:
    out = [{"key": "all", "label": "All", "count": len(rows)}]
    return out + [{"key": k, "label": lab, "count": sum(1 for r in rows if k in r["_tags"])} for k, lab in defs]


def _donut(key, title, center_label, pairs) -> dict:
    return {"key": key, "title": title, "type": "donut", "center_label": center_label,
            "data": [{"name": n, "value": int(v)} for n, v in pairs if v]}


def _ranked(key, title, pairs, fmt="number", top=8) -> dict:
    """Horizontal bars: [(label, value)] largest first. Percent values are drawn on a 0-100 scale."""
    pairs = sorted([(n, v) for n, v in pairs if v], key=lambda x: -x[1])[:top]
    peak = 100 if fmt == "pct" else max([v for _, v in pairs], default=0)
    return {"key": key, "title": title, "type": "ranked", "format": fmt,
            "data": [{"label": n, "value": v, "pct": round(v / peak * 100, 1) if peak else 0} for n, v in pairs]}


def _group_sum(rows, label_key, value_fn) -> list:
    acc: dict = {}
    for r in rows:
        acc[r.get(label_key) or "—"] = acc.get(r.get(label_key) or "—", 0) + (value_fn(r) or 0)
    return list(acc.items())


def _group_pct(rows, label_key, num_key, den_key) -> list:
    acc: dict = {}
    for r in rows:
        a = acc.setdefault(r.get(label_key) or "—", [0, 0])
        a[0] += r.get(num_key) or 0
        a[1] += r.get(den_key) or 0
    return [(k, _pct(a, b)) for k, (a, b) in acc.items() if b]


def _work_days(start: str, end: str) -> int:
    """Monday-Saturday days from start to end, inclusive."""
    try:
        d0, d1 = date.fromisoformat(start), date.fromisoformat(end)
    except (TypeError, ValueError):
        return 0
    n = (d1 - d0).days + 1
    if n <= 0:
        return 0
    full, rem = divmod(n, 7)
    return n - full - (1 if any((d0.weekday() + i) % 7 == 6 for i in range(rem)) else 0)


def _fy_of(d: str) -> str:
    if not d or len(d) < 7:
        return ""
    y = int(d[:4]) if int(d[5:7]) >= 4 else int(d[:4]) - 1
    return f"{y}-{str(y + 1)[2:]}"


def is_closed(b: dict) -> bool:
    return bool(b.get("closed")) or b.get("lifecycle_status") == "Closed"


def is_locked(b: dict) -> bool:
    """Closed through the closure checklist (or an admin override): its training records can no longer be changed."""
    return is_closed(b) and (b.get("closure_approval") or {}).get("status") == "approved"


def closed_meta(b: dict) -> tuple:
    """(closed on, closed by, how) for a closed batch."""
    ap = b.get("closure_approval") or {}
    if ap.get("status") == "approved":
        return (ap.get("at") or "")[:10], ap.get("by_name") or "", "Admin override" if ap.get("override") else "Checklist approved"
    for h in reversed(b.get("lifecycle_history") or []):
        if h.get("to") == "Closed":
            auto = h.get("by_user_id") == "system"
            return (h.get("at") or "")[:10], "Automatic (end date)" if auto else h.get("by_user_name") or "", "Closed before checklist"
    return (b.get("auto_closed_at") or "")[:10], "", "Closed before checklist"


def batch_status(b: dict, today: str) -> str:
    """Draft / Upcoming / Active / Completed (training over, closure not approved) / Closed."""
    if is_closed(b):
        return "Closed"
    lc, s, e = b.get("lifecycle_status") or "", b.get("start_date") or "", b.get("end_date") or ""
    if (e and e < today) or LC_INDEX.get(lc, 0) >= LC_INDEX["Training Completed"]:
        return "Completed"
    if s and s > today:
        return "Upcoming"
    if not s and not e:
        return "Upcoming" if lc == "Upcoming" else "Draft"
    return "Active"


def closure_checks(b: dict, req: dict) -> list:
    over = b["status"] in ("Completed", "Closed")
    end = b["end_date"] or "—"
    out = [{"key": "training", "label": "Training completed", "ok": over,
            "note": f"Ended on {end}" if over else f"Training runs until {end}"}]
    att = b["att_pct"]
    out.append({"key": "attendance", "label": f"Attendance at least {req['min_attendance_pct']}%",
                "ok": att is not None and att >= req["min_attendance_pct"],
                "note": "Attendance has not been recorded" if att is None else f"{att}% recorded"})
    if req["require_assessment"]:
        done = b["enrolled"] - b["unmarked"]
        out.append({"key": "assessment", "label": "Assessment completed", "ok": b["enrolled"] > 0 and b["unmarked"] == 0,
                    "note": f"{done} of {b['enrolled']} candidates have a result" if b["enrolled"] else "No candidates enrolled"})
    if req["require_certification"]:
        out.append({"key": "certification", "label": "Certificates recorded", "ok": b["cert_done"] >= b["cert_eligible"],
                    "note": f"{b['cert_done']} of {b['cert_eligible']} certificate numbers recorded"})
    pp = b["placement_pct"]
    out.append({"key": "placement", "label": f"Placement at least {req['min_placement_pct']}%",
                "ok": b["certified"] == 0 or (pp or 0) >= req["min_placement_pct"],
                "note": "No certified candidates to place" if b["certified"] == 0
                else f"{b['placed']} of {b['certified']} certified placed ({pp}%)"})
    have = {d.get("name") for d in b.get("closure_documents") or []}
    missing = [n for n in req["required_documents"] if n not in have]
    out.append({"key": "documents", "label": "Closure documents", "ok": not missing,
                "note": ("Missing: " + ", ".join(missing)) if missing else
                (f"All {len(req['required_documents'])} uploaded" if req["required_documents"] else "No document is required")})
    return out


def _cnt(cond) -> dict:
    return {"$sum": {"$cond": [cond, 1, 0]}}


def _str(f) -> dict:
    return {"$toString": {"$ifNull": [f, ""]}}


def _filled(f) -> dict:
    return {"$gt": [{"$strLenCP": _str(f)}, 0]}


def _blank(f) -> dict:
    return {"$eq": [{"$strLenCP": _str(f)}, 0]}


def _obj(f) -> dict:
    return {"$eq": [{"$type": f}, "object"]}


def _cand_group(today: str) -> dict:
    placed = {"$eq": ["$placement_status", "placed"]}
    st = {"$ifNull": ["$assessment_status", ""]}
    g = {"$toLower": {"$substrCP": [_str("$gender"), 0, 1]}}
    d = date.fromisoformat(today)
    due = [{"$and": [placed, _filled("$joining_date"), {"$lte": [_str("$joining_date"), (d - timedelta(days=30 * m)).isoformat()]},
                     _blank(f"$retention_month_{m}")]} for m in (1, 2, 3)]
    return {
        "_id": "$_bk", "enrolled": {"$sum": 1}, "male": _cnt({"$eq": [g, "m"]}), "female": _cnt({"$eq": [g, "f"]}),
        "passed": _cnt({"$eq": [st, "passed"]}), "failed": _cnt({"$eq": [st, "failed"]}),
        "absent": _cnt({"$eq": [st, "absent"]}), "present": _cnt({"$eq": [st, "present"]}),
        "unmarked": _cnt({"$in": [st, ["", None]]}), "certified": _cnt({"$eq": ["$certified", True]}),
        "cert_eligible": _cnt({"$or": [{"$eq": [st, "passed"]}, {"$eq": ["$certified", True]}]}),
        "cert_done": _cnt(_filled("$certificate_no")), "cert_files": _cnt(_obj("$certificate_file")),
        "placed": _cnt(placed), "self_employed": _cnt({"$eq": ["$placement_status", "self-employed"]}),
        "declined": _cnt({"$eq": ["$placement_status", "declined"]}),
        "verified": _cnt({"$and": [placed, {"$eq": ["$placement_verified", True]}]}),
        "docs_missing": _cnt({"$and": [placed, {"$not": [{"$and": [_obj("$offer_letter_file"), _obj("$joining_letter_file")]}]}]}),
        "ret1": _cnt({"$eq": ["$retention_month_1", "retained"]}), "ret2": _cnt({"$eq": ["$retention_month_2", "retained"]}),
        "ret3": _cnt({"$eq": ["$retention_month_3", "retained"]}), "ret_due": _cnt({"$or": due}),
        "ctc_sum": {"$sum": {"$cond": [placed, {"$ifNull": ["$ctc", 0]}, 0]}},
        "ctc_n": _cnt({"$and": [placed, {"$gt": [{"$ifNull": ["$ctc", 0]}, 0]}]}),
        "re_due": _cnt({"$and": [{"$in": [st, ["failed", "absent"]]}, {"$ne": ["$reassessment_status", "scheduled"]}]}),
        "re_sched": _cnt({"$eq": ["$reassessment_status", "scheduled"]}), "last_enrolled": {"$max": "$created_at"},
    }


CAND_ZERO = {k: 0 for k in ("enrolled", "male", "female", "passed", "failed", "absent", "present", "unmarked", "certified",
                            "cert_eligible", "cert_done", "cert_files", "placed", "self_employed", "declined", "verified",
                            "docs_missing", "ret1", "ret2", "ret3", "ret_due", "ctc_sum", "ctc_n", "re_due", "re_sched")}


class Core:
    """Shared context + per-batch figures for every Center Management page."""

    def __init__(self, d: dict):
        self.d = d
        self.db = d["db"]

    async def scope(self, user: dict):
        await self.d["enrich_user"](user)
        ids = self.d["scoped_center_ids"](user)
        return None if ids is None else set(ids)

    def page_perm(self, user: dict, pm: dict, page: str):
        """The caller's permission row for a page, or None when the page is not open to them."""
        cfg = PAGES[page]
        perm = pm.get(cfg["menu"]) or pm.get("batch") or {}
        ok = is_role(user, cfg["read"]) and (pm.get("batch") or {}).get("view") and perm.get("view")
        return perm if ok else None

    async def ctx(self, user, page, project_id=None, center_id=None, work_order_id=None, fy=None, day=None) -> dict:
        cfg = PAGES[page]
        pm = await self.d["role_perm_map"](user.get("role") or "")
        perm = self.page_perm(user, pm, page)
        if perm is None:
            raise HTTPException(403, "You do not have access to this page")
        ids = await self.scope(user)
        if center_id:
            if ids is not None and center_id not in ids:
                raise HTTPException(403, "This center is not mapped to you")
            ids = {center_id}
        period = None
        if fy and fy != "all":
            start, end = self.d["fy_bounds"](fy)
            period = {"label": fy, "start": start, "end": end}
        writer = is_role(user, cfg["write"])
        today = today_ist()
        try:
            day = date.fromisoformat(day).isoformat() if day else today
        except ValueError:
            raise HTTPException(400, "date must be YYYY-MM-DD")
        return {"user": user, "page": page, "ids": ids, "org_wide": ids is None and not center_id, "fy": period,
                "project_id": project_id, "center_id": center_id, "work_order_id": work_order_id, "today": today, "day": day,
                "pages": [p for p in PAGES if self.page_perm(user, pm, p) is not None],
                "can": {"write": writer and bool(perm.get("create") or perm.get("edit")), "export": bool(perm.get("export")),
                        "approve": writer and bool(perm.get("approve")), "admin": is_role(user, {"admin"})}}

    def go(self, c: dict, page: str, frag: str = "", **extra):
        """Link to another page with the same filters, or None when the caller cannot open it."""
        return self.link(c, page, **extra) + frag if page in c["pages"] else None

    def link(self, c: dict, page: str, **extra) -> str:
        qs = {k: v for k, v in (("project", c["project_id"]), ("center", c["center_id"]), ("wo", c["work_order_id"])) if v}
        qs.update({k: v for k, v in extra.items() if v})
        return PAGES[page]["path"] + (f"?{urlencode(qs)}" if qs else "")

    async def names(self, coll: str, ids) -> dict:
        ids = [i for i in set(ids) if i]
        if not ids:
            return {}
        return {r["id"]: r.get("name") or "—" async for r in self.db[coll].find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "name": 1})}

    def batch_query(self, c: dict) -> dict:
        ands = [cq(c["ids"])]
        if c["project_id"]:
            ands.append({"project_id": c["project_id"]})
        if c["work_order_id"]:
            ands.append({"work_order_id": c["work_order_id"]})
        if c["fy"]:
            f, none, y = c["fy"], {"$in": [None, ""]}, int(c["fy"]["start"][:4])
            # Older batches hold the start date as DD-MM-YYYY or DD/MM/YYYY: April-December of y, January-March of y + 1.
            dmy = rf"^\d{{1,2}}[-/](?:(?:0?[4-9]|1[0-2])[-/]{y}|0?[1-3][-/]{y + 1})(?!\d)"
            ands.append({"$or": [{"fy_year": f["label"]}, {"fy_year": none, "target_year": f["label"]},
                                 {"fy_year": none, "target_year": none,
                                  "$or": [{"start_date": {"$gte": f["start"], "$lt": f["end"]}}, {"start_date": {"$regex": dmy}}]}]})
        ands = [a for a in ands if a]
        return {"$and": ands} if ands else {}

    async def requirements(self, project_ids) -> dict:
        out = {}
        async for r in self.db.closure_requirements.find({"project_id": {"$in": [p for p in set(project_ids) if p]}}, {"_id": 0}):
            out[r["project_id"]] = {**DEFAULT_REQ, **{k: r[k] for k in DEFAULT_REQ if k in r}}
        return out

    async def cand_stats(self, bids: list, today: str) -> dict:
        if not bids:
            return {}
        pipe = [{"$match": {"is_deleted": {"$ne": True}, "$or": [{"batch_id": {"$in": bids}}, {"batch_ref_id": {"$in": bids}}]}},
                {"$addFields": {"_bk": {"$cond": [{"$in": ["$batch_ref_id", bids]}, "$batch_ref_id", "$batch_id"]}}},
                {"$group": _cand_group(today)}]
        return {r["_id"]: r async for r in self.db.candidates.aggregate(pipe)}

    async def att_stats(self, bids: list) -> dict:
        out: dict = {}
        if not bids:
            return out
        pipe = [{"$match": {"batch_id": {"$in": bids}}},
                {"$group": {"_id": {"b": "$batch_id", "c": "$candidate_id"}, "p": _cnt({"$eq": ["$status", "P"]}),
                            "a": _cnt({"$eq": ["$status", "A"]})}}]
        async for r in self.db.attendance.aggregate(pipe):
            b = out.setdefault(r["_id"]["b"], {"p": 0, "a": 0, "cands": [], "days": 0, "last": ""})
            b["p"] += r["p"]
            b["a"] += r["a"]
            b["cands"].append((r["_id"]["c"], r["p"], r["a"]))
        pipe = [{"$match": {"batch_id": {"$in": bids}}}, {"$group": {"_id": {"b": "$batch_id", "d": "$date"}}},
                {"$group": {"_id": "$_id.b", "days": {"$sum": 1}, "last": {"$max": "$_id.d"}}}]
        async for r in self.db.attendance.aggregate(pipe):
            out[r["_id"]].update(days=r["days"], last=r["last"] or "")
        return out

    async def collect(self, c: dict, att: bool = False, only: Optional[list] = None) -> list:
        """One derived record per batch in scope (after the page filters)."""
        q = self.batch_query(c)
        if only is not None:
            q = {"$and": [q, {"id": {"$in": only}}]} if q else {"id": {"$in": only}}
        raw = await self.db.batches.find(q, BATCH_FIELDS).sort("created_at", -1).to_list(5000)
        bids, today = [b["id"] for b in raw], c["today"]
        cs = await self.cand_stats(bids, today)
        ats = await self.att_stats(bids) if att else {}
        projects = await self.names("projects", [b.get("project_id") for b in raw])
        centers = await self.names("centers", [b.get("center_id") for b in raw])
        wo_nos = {w["id"]: w.get("wo_number") async for w in self.db.work_orders.find(
            {"id": {"$in": [b["work_order_id"] for b in raw if b.get("work_order_id")]}}, {"_id": 0, "id": 1, "wo_number": 1})}
        reqs = await self.requirements([b.get("project_id") for b in raw])
        out = []
        for b in raw:
            days = {k: iso_date(b.get(k)) for k in ("start_date", "end_date", "assessment_date")}
            for k, v in days.items():
                if v is None:
                    logger.warning("Batch %s: %s %r is not a date; treated as not set", b["id"], k, b.get(k))
            b = {**b, **{k: v or "" for k, v in days.items()}}  # older records hold these as DD-MM-YYYY
            s, e = b["start_date"], b["end_date"]
            st = {**CAND_ZERO, **(cs.get(b["id"]) or {})}
            a = ats.get(b["id"]) or {"p": 0, "a": 0, "cands": [], "days": 0, "last": ""}
            req = reqs.get(b.get("project_id")) or DEFAULT_REQ
            cap = int(_n(b.get("total_beneficiaries")))
            planned, elapsed = _work_days(s, e), _work_days(s, min(e or today, today))
            hours = _n(b.get("job_role_hours"))
            rates = [p / (p + ab) * 100 for _, p, ab in a["cands"] if p + ab]
            ap = b.get("closure_approval") or {}
            closed_on, closed_by, closed_how = closed_meta(b) if is_closed(b) else ("", "", "")
            row = {
                "id": b["id"], "name": b.get("name") or "—", "sdms_batch_id": b.get("sdms_batch_id") or "",
                "project_id": b.get("project_id"), "project": projects.get(b.get("project_id"), "—"),
                "center_id": b.get("center_id"), "center": centers.get(b.get("center_id"), "—"),
                "work_order_id": b.get("work_order_id") or "", "wo_no": wo_nos.get(b.get("work_order_id"), ""),
                "target_id": b.get("target_id") or "", "fy": b.get("fy_year") or b.get("target_year") or _fy_of(s),
                "start_date": s, "end_date": e, "duration_days": ((date.fromisoformat(e) - date.fromisoformat(s)).days + 1) if s and e and e >= s else None,
                "capacity": cap, "lifecycle": b.get("lifecycle_status") or "", "status": batch_status(b, today),
                "job_role": b.get("job_role") or "", "created_at": b.get("created_at") or "", "wo_value": _n(b.get("work_order_value")),
                "assessment_date": b.get("assessment_date") or "", "assessment_agency": b.get("assessment_agency") or "",
                "closure_documents": b.get("closure_documents") or [], "closure_approval": ap,
                "closed_at": closed_on, "closed_by": closed_by, "closed_how": closed_how, "locked": is_locked(b),
                **{k: int(st[k]) for k in CAND_ZERO if k != "ctc_sum"}, "last_enrolled": (st.get("last_enrolled") or "")[:10],
                "available": max(0, cap - int(st["enrolled"])), "fill_pct": _pct(st["enrolled"], cap) or 0,
                "appeared": int(st["passed"] + st["failed"] + st["present"]),
                "pass_pct": _pct(st["passed"], st["passed"] + st["failed"] + st["present"]),
                "cert_pending": max(0, int(st["cert_eligible"] - st["cert_done"])),
                "cert_pct": _pct(st["cert_done"], st["cert_eligible"]),
                "unplaced": max(0, int(st["certified"] - st["placed"] - st["self_employed"] - st["declined"])),
                "placement_pct": _pct(st["placed"], st["certified"]), "avg_ctc": round(st["ctc_sum"] / st["ctc_n"]) if st["ctc_n"] else 0,
                "att_present": a["p"], "att_absent": a["a"], "att_total": a["p"] + a["a"], "att_pct": _pct(a["p"], a["p"] + a["a"]),
                "low_cands": [(cid, p, ab) for cid, p, ab in a["cands"] if p + ab and p / (p + ab) * 100 < LOW_ATTENDANCE_PCT],
                "days_marked": a["days"], "days_elapsed": elapsed, "days_planned": planned,
                "days_pending": max(0, elapsed - a["days"]), "last_marked": a["last"], "marked_today": a["last"] == today,
                "low_att": sum(1 for r in rates if r < LOW_ATTENDANCE_PCT),
                "below_min": sum(1 for r in rates if r < req["min_attendance_pct"]),
                "hours_total": hours, "hours_done": round(hours * min(1, a["days"] / planned), 1) if hours and planned else 0,
                "requirement": req,
            }
            row["eligible"] = max(0, row["enrolled"] - row["below_min"])
            row["checks"] = closure_checks(row, req)
            row["closure_state"] = ("closed" if row["status"] == "Closed" else "in_training" if row["status"] != "Completed"
                                    else "ready" if all(x["ok"] for x in row["checks"]) else "pending")
            out.append(row)
        return out

    async def wo_bundle(self, c: dict) -> dict:
        """Work orders, targets and their totals for the caller's scope and filters."""
        db, ids, fy, today = self.db, c["ids"], c["fy"], c["today"]
        wq = cq(ids)
        tq = cq(ids)
        bq = self.batch_query(c)
        for k in ("project_id",):
            if c[k]:
                wq[k] = c[k]
                tq[k] = c[k]
        if c["work_order_id"]:
            wq["id"] = c["work_order_id"]
        if fy:
            wq["fy"] = fy["label"]
            tq["$or"] = [{"fy": fy["label"]}, {"target_year": fy["label"]}]
        wos = await db.work_orders.find(wq, {"_id": 0, "courses": 0}).sort("created_at", -1).to_list(5000)
        targets = [] if c["work_order_id"] else await db.batch_targets.find(tq, {"_id": 0}).sort("created_at", -1).to_list(5000)
        projects = await self.names("projects", [x.get("project_id") for x in wos + targets])
        centers = await self.names("centers", [x.get("center_id") for x in wos + targets])
        soon = (date.fromisoformat(today) + timedelta(days=60)).isoformat()
        wo_rows = []
        for w in wos:
            st, exp = self.d["wo_effective_status"](w), iso_date(w.get("expiry_date")) or ""
            days = (date.fromisoformat(exp) - date.fromisoformat(today)).days if exp else None
            tags = [st] + (["expiring"] if st == "active" and exp and exp <= soon else [])
            wo_rows.append({
                "id": w["id"], "wo_number": w.get("wo_number") or "—", "loi_number": w.get("loi_number") or "",
                "project": projects.get(w.get("project_id"), "—"), "center": centers.get(w.get("center_id"), "—"),
                "project_id": w.get("project_id"), "center_id": w.get("center_id"), "fy": w.get("fy") or "",
                "issue_date": iso_date(w.get("issue_date")) or "", "expiry_date": exp, "days_left": days,
                "validity": "No expiry date" if days is None else f"Expired {-days} day(s) ago" if days < 0 else f"{days} day(s) left",
                "status": st.capitalize(), "beneficiaries": int(_n(w.get("total_beneficiaries"))),
                "value": _n(w.get("work_order_value")), "pbg": _n(w.get("pbg_amount")), "_tags": tags})
        alloc = await self.d["target_alloc_map"](targets)
        t_rows = []
        for t in targets:
            total, used = int(_n(t.get("total_target"))), int(alloc.get(t["id"], 0))
            state = "unallocated" if used == 0 else "full" if used >= total else "partial"
            t_rows.append({
                "id": t["id"], "project": projects.get(t.get("project_id"), "—"), "project_id": t.get("project_id"),
                "center": centers.get(t.get("center_id"), "All centers"), "center_id": t.get("center_id"),
                "year": (t.get("fy") or t.get("target_year") or "").strip(), "training_type": t.get("training_type") or "",
                "job_roles": ", ".join(f"{j.get('job_role')} ({j.get('count')})" for j in t.get("job_role_targets") or [] if j.get("job_role")),
                "total": total, "allocated": used, "remaining": total - used, "util_pct": _pct(used, total, 0) or 0,
                "status": {"unallocated": "Not started", "partial": "Partly allocated", "full": "Fully allocated"}[state],
                "created_at": (t.get("created_at") or "")[:10], "_tags": [state] + (["open"] if total - used > 0 else [])})
        active = [w for w in wo_rows if "active" in w["_tags"]]
        alloc_value = 0.0
        async for b in db.batches.find(bq, {"_id": 0, "work_order_value": 1}):
            alloc_value += _n(b.get("work_order_value"))
        total_value = round(sum(w["value"] for w in active), 2)
        return {"wos": wo_rows, "targets": t_rows, "active": active, "total_value": total_value,
                "pbg": round(sum(w["pbg"] for w in active), 2), "alloc_value": round(alloc_value, 2),
                "avg_value": round(total_value / len(active), 2) if active else 0,
                "target": sum(t["total"] for t in t_rows), "allocated": sum(t["allocated"] for t in t_rows),
                "remaining": sum(t["remaining"] for t in t_rows)}


BATCH_COL = _col("name", "Batch")
CENTER_COL = _col("center", "Center")
PROJECT_COL = _col("project", "Project")


def _slim(rows: list, cols: list, keep=()) -> list:
    keys = {c["key"] for c in cols} | {"id", "_tags", "name", "project_id", "center_id", "work_order_id", "status",
                                       "start_date", "end_date", "capacity"} | set(keep)
    return [{k: v for k, v in r.items() if k in keys} for r in rows]


async def page_work_orders(core: Core, c: dict) -> dict:
    w = await core.wo_bundle(c)
    util = _pct(w["allocated"], w["target"], 0) or 0
    exp = [x for x in w["wos"] if "expiring" in x["_tags"]]
    dead = [x for x in w["wos"] if "expired" in x["_tags"]]
    opened = [t for t in w["targets"] if "open" in t["_tags"]]
    batches = await core.db.batches.find(core.batch_query(c), {"_id": 0, "id": 1, "name": 1, "project_id": 1, "center_id": 1,
                                                               "total_beneficiaries": 1, "created_at": 1, "fy_year": 1,
                                                               "target_year": 1}).to_list(5000)
    pn = await core.names("projects", [b.get("project_id") for b in batches])
    cn = await core.names("centers", [b.get("center_id") for b in batches])
    history = [{"id": f"t-{t['id']}", "date": t["created_at"], "event": "Target sanctioned", "project": t["project"],
                "center": t["center"], "year": t["year"], "batch": "", "seats": t["total"]} for t in w["targets"]]
    history += [{"id": f"b-{b['id']}", "date": (b.get("created_at") or "")[:10], "event": "Allocated to batch",
                 "project": pn.get(b.get("project_id"), "—"), "center": cn.get(b.get("center_id"), "—"),
                 "year": b.get("fy_year") or b.get("target_year") or "", "batch": b.get("name") or "—",
                 "seats": int(_n(b.get("total_beneficiaries")))} for b in batches if _n(b.get("total_beneficiaries")) > 0]
    history.sort(key=lambda r: r["date"], reverse=True)
    alerts = [{"tone": "red", "text": f"{x['wo_number']} · {x['center']} — {x['validity'].lower()}", "id": x["id"]} for x in dead[:6]]
    alerts += [{"tone": "amber", "text": f"{x['wo_number']} · {x['center']} — {x['validity']}", "id": x["id"]} for x in exp[:8]]
    wo_cols = [_col("wo_number", "Work Order"), PROJECT_COL, CENTER_COL, _col("fy", "FY"), _col("issue_date", "Issued", "date"),
               _col("expiry_date", "Valid Till", "date"), _col("validity", "Validity"), _col("status", "Status", "status"),
               _col("beneficiaries", "Beneficiaries", "num"), _col("value", "Work Order Value", "inr"), _col("pbg", "PBG Amount", "inr")]
    t_cols = [PROJECT_COL, CENTER_COL, _col("year", "Year"), _col("training_type", "Training"), _col("job_roles", "Job Roles"),
              _col("total", "Sanctioned", "num"), _col("allocated", "Allocated", "num"), _col("remaining", "Remaining", "num"),
              _col("util_pct", "Utilization", "progress"), _col("status", "Status", "status")]
    h_cols = [_col("date", "Date", "date"), _col("event", "Event"), PROJECT_COL, CENTER_COL, _col("year", "Year"),
              _col("batch", "Batch"), _col("seats", "Seats", "num")]
    return {
        "kpis": [
            _kpi("total_target", "Total Sanctioned Target", w["target"], link="#targets"),
            _kpi("allocated", "Allocated Target", w["allocated"], link="#targets"),
            _kpi("remaining", "Remaining Target", w["remaining"], sub=f"{len(opened)} target(s) with open seats", link="#unallocated"),
            _kpi("utilization", "Target Utilization", util, "pct"),
            _kpi("wo_value", "Total Work Order Value", w["total_value"], "inr", sub=f"{len(w['active'])} active work order(s)", tab="active"),
            _kpi("pbg", "Total PBG Amount", w["pbg"], "inr"),
            _kpi("alloc_value", "Allocated Value", w["alloc_value"], "inr", sub="Value of batches created"),
            _kpi("avg_value", "Average Work Order Value", w["avg_value"], "inr"),
        ],
        "charts": [_donut("utilization", "Target Utilization", "Sanctioned", [("Allocated", w["allocated"]), ("Remaining", max(0, w["remaining"]))]),
                   _ranked("center_value", "Centre-wise Work Order Value", _group_sum(w["active"], "center", lambda r: r["value"]), "inr")],
        "pending": [_pend("unallocated", "Targets with seats still to allocate", len(opened), link="#unallocated"),
                    _pend("expiring", "Work orders expiring within 60 days", len(exp), tab="expiring"),
                    _pend("expired", "Work orders past their validity", len(dead), "red", tab="expired")],
        "alerts": alerts,
        "tabs": _tabs(w["wos"], [("active", "Active"), ("expiring", "Expiring soon"), ("expired", "Expired"),
                                 ("completed", "Completed"), ("cancelled", "Cancelled")]),
        "columns": wo_cols, "rows": w["wos"],
        "extra": {"targets": {"columns": t_cols, "rows": w["targets"]},
                  "unallocated": {"columns": t_cols, "rows": opened},
                  "history": {"columns": h_cols, "rows": history[:500]}},
    }


async def page_batches(core: Core, c: dict) -> dict:
    rows = await core.collect(c)
    w = await core.wo_bundle(c)
    soon = (date.fromisoformat(c["today"]) + timedelta(days=7)).isoformat()
    for r in rows:
        r["target_link"] = "Linked" if r["target_id"] else "Legacy"
        r["_tags"] = [r["status"].lower()] + (["no_wo"] if not r["work_order_id"] else []) + \
            (["starting"] if r["status"] == "Upcoming" and r["start_date"] <= soon else []) + \
            (["ending"] if r["status"] == "Active" and r["end_date"] and r["end_date"] <= soon else [])
    by = {s: sum(1 for r in rows if r["status"] == s) for s in ("Draft", "Upcoming", "Active", "Completed", "Closed")}
    cap, enr = sum(r["capacity"] for r in rows), sum(r["enrolled"] for r in rows)
    open_t = [t for t in w["targets"] if "open" in t["_tags"]]
    cols = [BATCH_COL, PROJECT_COL, CENTER_COL, _col("fy", "FY"), _col("start_date", "Start", "date"), _col("end_date", "End", "date"),
            _col("duration_days", "Days", "num"), _col("capacity", "Capacity", "num"), _col("enrolled", "Enrolled", "num"),
            _col("fill_pct", "Seats Filled", "progress"), _col("status", "Status", "status"), _col("lifecycle", "Lifecycle Stage"),
            _col("wo_no", "Work Order"), _col("target_link", "Target", "status")]
    return {
        "kpis": [
            _kpi("total", "Total Batches", len(rows), tab="all"), _kpi("active", "Active Batches", by["Active"], tab="active"),
            _kpi("upcoming", "Upcoming Batches", by["Upcoming"], sub=f"{by['Draft']} in draft", tab="upcoming"),
            _kpi("completed", "Completed (closure pending)", by["Completed"], tab="completed"),
            _kpi("closed", "Closed Batches", by["Closed"], tab="closed"),
            _kpi("pending_creation", "Seats Pending Batch Creation", w["remaining"], sub=f"{len(open_t)} target(s) with open seats",
                 link=core.go(c, "work-orders", "#unallocated")),
            _kpi("capacity", "Batch Capacity", cap, sub=f"{enr:,} enrolled"),
            _kpi("seat_util", "Seat Utilization", _pct(enr, cap) or 0, "pct"),
        ],
        "charts": [_donut("status", "Batch Status", "Batches", list(by.items())),
                   _ranked("center_batches", "Centre-wise Batch Distribution", _group_sum(rows, "center", lambda r: 1))],
        "pending": [_pend("pending_creation", "Targets waiting for batch creation", len(open_t), link=core.go(c, "work-orders", "#unallocated")),
                    _pend("no_wo", "Batches without a linked work order", sum(1 for r in rows if "no_wo" in r["_tags"]), tab="no_wo"),
                    _pend("starting", "Batches starting within 7 days", sum(1 for r in rows if "starting" in r["_tags"]), "blue", tab="starting"),
                    _pend("ending", "Batches ending within 7 days", sum(1 for r in rows if "ending" in r["_tags"]), "blue", tab="ending")],
        "tabs": _tabs(rows, [("active", "Active"), ("upcoming", "Upcoming"), ("draft", "Draft"), ("completed", "Completed"),
                             ("closed", "Closed"), ("no_wo", "No work order")]),
        "columns": cols, "rows": _slim(rows, cols, ("target_id",)),
    }


def _month_window(today: str, n: int = 6) -> list:
    y, m = int(today[:4]), int(today[5:7])
    out = []
    for _ in range(n):
        out.insert(0, f"{y}-{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return out


def _mlabel(ym: str) -> str:
    return f"{MONTHS[int(ym[5:7]) - 1]} {ym[2:4]}"


async def page_enrollment(core: Core, c: dict) -> dict:
    rows = await core.collect(c)
    for r in rows:
        live = r["status"] in ("Draft", "Upcoming", "Active")
        r["_tags"] = (["open"] if live and r["available"] > 0 and r["capacity"] else []) + \
            (["full"] if r["capacity"] and r["available"] == 0 else []) + (["empty"] if live and r["enrolled"] == 0 else []) + \
            (["low"] if live and r["capacity"] and 0 < r["fill_pct"] < 50 else [])
        r["seat_state"] = "Full" if "full" in r["_tags"] else "No candidates" if r["enrolled"] == 0 else "Seats open" if live else "Enrollment over"
    bids = [r["id"] for r in rows]
    months = _month_window(c["today"])
    trend = dict.fromkeys(months, 0)
    if bids:
        pipe = [{"$match": {"is_deleted": {"$ne": True}, "$or": [{"batch_id": {"$in": bids}}, {"batch_ref_id": {"$in": bids}}],
                            "created_at": {"$gte": months[0]}}},
                {"$group": {"_id": {"$substrCP": ["$created_at", 0, 7]}, "n": {"$sum": 1}}}]
        async for g in core.db.candidates.aggregate(pipe):
            if g["_id"] in trend:
                trend[g["_id"]] = g["n"]
    imports = await core.db.candidate_import_logs.find({**cq(c["ids"]), **({"project_id": c["project_id"]} if c["project_id"] else {})},
                                                       {"_id": 0, "errors": 0}).sort("at", -1).to_list(200)
    names = {r["id"]: r["name"] for r in rows}
    names.update(await core.names("batches", [i["batch_id"] for i in imports if i["batch_id"] not in names]))
    imp_rows = [{"id": i["id"], "at": i["at"][:16].replace("T", " "), "batch": names.get(i["batch_id"], "—"), "batch_id": i["batch_id"],
                 "file": i.get("file_name") or "—", "by": i.get("by_name") or "—", "total": i.get("total", 0),
                 "enrolled": i.get("inserted", 0), "rejected": i.get("rejected", 0),
                 "status": "Enrolled" if i.get("status") == "committed" else "Checked only", "_tags": []} for i in imports]
    cap, enr = sum(r["capacity"] for r in rows), sum(r["enrolled"] for r in rows)
    month = c["today"][:7]
    rejected = sum(i["rejected"] for i in imp_rows if i["at"][:7] == month)
    male, female = sum(r["male"] for r in rows), sum(r["female"] for r in rows)
    cols = [BATCH_COL, PROJECT_COL, CENTER_COL, _col("start_date", "Start", "date"), _col("capacity", "Capacity", "num"),
            _col("enrolled", "Enrolled", "num"), _col("available", "Seats Available", "num"), _col("fill_pct", "Filled", "progress"),
            _col("seat_state", "Enrollment Status", "status"), _col("last_enrolled", "Last Enrolled", "date")]
    i_cols = [_col("at", "Imported On"), _col("batch", "Batch"), _col("file", "File"), _col("by", "Uploaded By"),
              _col("total", "Rows", "num"), _col("enrolled", "Enrolled", "num"), _col("rejected", "Rejected", "num"),
              _col("status", "Result", "status")]
    return {
        "kpis": [
            _kpi("open", "Batches Open for Enrollment", sum(1 for r in rows if "open" in r["_tags"]), tab="open"),
            _kpi("capacity", "Total Batch Capacity", cap), _kpi("enrolled", "Candidates Enrolled", enr, link="/candidates"),
            _kpi("available", "Seats Available", sum(r["available"] for r in rows if "open" in r["_tags"]), tab="open"),
            _kpi("fill", "Seats Filled", _pct(enr, cap) or 0, "pct"),
            _kpi("full", "Batches Full", sum(1 for r in rows if "full" in r["_tags"]), tab="full"),
            _kpi("imports", "Bulk Imports This Month", sum(1 for i in imp_rows if i["at"][:7] == month), link="#imports"),
            _kpi("rejected", "Rejected Import Rows This Month", rejected, link="#imports"),
        ],
        "charts": [{"key": "trend", "title": "Candidates Enrolled per Month", "type": "bars", "format": "number",
                    "series": [{"key": "enrolled", "label": "Enrolled"}],
                    "data": [{"m": _mlabel(m), "enrolled": trend[m]} for m in months]},
                   _ranked("center_enrolled", "Centre-wise Enrollment", _group_sum(rows, "center", lambda r: r["enrolled"])),
                   _donut("gender", "Enrolled by Gender", "Candidates", [("Male", male), ("Female", female), ("Not recorded", enr - male - female)])],
        "pending": [_pend("empty", "Running or upcoming batches with no candidate", sum(1 for r in rows if "empty" in r["_tags"]), "red", tab="empty"),
                    _pend("low", "Batches less than half filled", sum(1 for r in rows if "low" in r["_tags"]), tab="low"),
                    _pend("rejected", "Import rows rejected this month", rejected, link="#imports")],
        "tabs": _tabs(rows, [("open", "Seats open"), ("full", "Full"), ("empty", "No candidates"), ("low", "Under 50% filled")]),
        "columns": cols, "rows": _slim(rows, cols, ("available",)),
        "extra": {"imports": {"columns": i_cols, "rows": imp_rows}},
    }


async def page_attendance(core: Core, c: dict) -> dict:
    rows = await core.collect(c, att=True)
    for r in rows:
        running = r["status"] == "Active"
        r["marked"] = f"{r['days_marked']} of {r['days_elapsed']}"
        r["hours"] = f"{r['hours_done']:g} of {r['hours_total']:g}" if r["hours_total"] else "—"
        r["_tags"] = (["running"] if running else []) + (["not_today"] if running and r["enrolled"] and not r["marked_today"] else []) + \
            (["pending"] if r["days_pending"] > 0 and r["enrolled"] and r["status"] in ("Active", "Completed") else []) + \
            (["low"] if r["low_att"] > 0 or (r["att_pct"] is not None and r["att_pct"] < LOW_ATTENDANCE_PCT) else []) + \
            (["not_started"] if r["status"] in ("Draft", "Upcoming") else [])
    bids = [r["id"] for r in rows]
    months = _month_window(c["today"])
    acc = {m: [0, 0] for m in months}
    if bids:
        pipe = [{"$match": {"batch_id": {"$in": bids}, "date": {"$gte": months[0]}, "status": {"$in": ["P", "A"]}}},
                {"$group": {"_id": {"m": {"$substrCP": ["$date", 0, 7]}, "s": "$status"}, "n": {"$sum": 1}}}]
        async for g in core.db.attendance.aggregate(pipe):
            if g["_id"]["m"] in acc:
                acc[g["_id"]["m"]][0 if g["_id"]["s"] == "P" else 1] += g["n"]
    by_id = {r["id"]: r for r in rows}
    day = c["day"]
    on_day = [r for r in rows if r["start_date"] and r["start_date"] <= day <= (r["end_date"] or day) and r["enrolled"]]
    marks: dict = {}
    if on_day:
        pipe = [{"$match": {"batch_id": {"$in": [r["id"] for r in on_day]}, "date": day}},
                {"$group": {"_id": {"b": "$batch_id", "s": "$status"}, "n": {"$sum": 1}}}]
        async for g in core.db.attendance.aggregate(pipe):
            marks.setdefault(g["_id"]["b"], {})[g["_id"]["s"]] = g["n"]
    daily = []
    for r in on_day:
        m = marks.get(r["id"], {})
        pr, ab, ho = m.get("P", 0), m.get("A", 0), m.get("H", 0)
        left = max(0, r["enrolled"] - pr - ab - ho)
        state = "Holiday" if ho and not pr and not ab else "Not marked" if not m else "Partly marked" if left else "Marked"
        daily.append({"id": r["id"], "name": r["name"], "center": r["center"], "project": r["project"], "enrolled": r["enrolled"],
                      "present": pr, "absent": ab, "holiday": ho, "unmarked": left, "day_pct": _pct(pr, pr + ab),
                      "day_status": state, "_tags": []})
    monthly = []
    if bids:
        pipe = [{"$match": {"batch_id": {"$in": bids}, "date": {"$gte": months[0]}}},
                {"$group": {"_id": {"b": "$batch_id", "d": "$date"}, "p": _cnt({"$eq": ["$status", "P"]}), "a": _cnt({"$eq": ["$status", "A"]})}},
                {"$group": {"_id": {"b": "$_id.b", "m": {"$substrCP": ["$_id.d", 0, 7]}}, "days": {"$sum": 1}, "p": {"$sum": "$p"}, "a": {"$sum": "$a"}}}]
        async for g in core.db.attendance.aggregate(pipe):
            r = by_id.get(g["_id"]["b"])
            if r:
                monthly.append({"id": f"{r['id']}-{g['_id']['m']}", "batch_id": r["id"], "month": g["_id"]["m"], "month_label": _mlabel(g["_id"]["m"]),
                                "name": r["name"], "center": r["center"], "enrolled": r["enrolled"], "days": g["days"], "present": g["p"],
                                "absent": g["a"], "month_pct": _pct(g["p"], g["p"] + g["a"]) or 0, "_tags": []})
        monthly.sort(key=lambda x: (x["month"], x["name"]), reverse=True)
    low_ids = [(r, cid, pr, ab) for r in rows for cid, pr, ab in r["low_cands"]][:2000]
    people = {}
    if low_ids:
        async for x in core.db.candidates.find({"id": {"$in": [cid for _, cid, _, _ in low_ids]}, "is_deleted": {"$ne": True}},
                                               {"_id": 0, "id": 1, "name": 1, "candidate_id": 1, "mobile": 1}):
            people[x["id"]] = x
    low = sorted([{"id": cid, "batch_id": r["id"], "candidate": people[cid].get("name") or "—", "candidate_id": people[cid].get("candidate_id") or "",
                   "mobile": people[cid].get("mobile") or "", "name": r["name"], "center": r["center"], "present": pr, "absent": ab,
                   "cand_pct": _pct(pr, pr + ab) or 0, "_tags": []} for r, cid, pr, ab in low_ids if cid in people],
                 key=lambda x: x["cand_pct"])
    p, a = sum(r["att_present"] for r in rows), sum(r["att_absent"] for r in rows)
    running = [r for r in rows if "running" in r["_tags"]]
    hd, ht = sum(r["hours_done"] for r in rows), sum(r["hours_total"] for r in rows)
    cols = [BATCH_COL, CENTER_COL, _col("start_date", "Start", "date"), _col("end_date", "End", "date"), _col("enrolled", "Candidates", "num"),
            _col("marked", "Days Marked"), _col("days_pending", "Days Pending", "num"), _col("att_pct", "Attendance", "progress"),
            _col("low_att", f"Below {LOW_ATTENDANCE_PCT}%", "num"), _col("hours", "Training Hours"), _col("last_marked", "Last Marked", "date"),
            _col("status", "Batch Status", "status")]
    return {
        "kpis": [
            _kpi("running", "Batches in Training", len(running), tab="running"),
            _kpi("att_pct", "Average Attendance", _pct(p, p + a) or 0, "pct", sub=f"{p:,} present of {p + a:,} marked"),
            _kpi("today", "Marked Today", sum(1 for r in running if r["marked_today"]), sub=f"of {len(running)} running batch(es)", tab="not_today"),
            _kpi("pending", "Batches with Pending Attendance", sum(1 for r in rows if "pending" in r["_tags"]),
                 sub=f"{sum(r['days_pending'] for r in rows if 'pending' in r['_tags']):,} training day(s) not marked", tab="pending"),
            _kpi("low", f"Candidates Below {LOW_ATTENDANCE_PCT}%", sum(r["low_att"] for r in rows), link="#low"),
            _kpi("hours", "Training Hours Completed", round(hd), sub=f"of {round(ht):,} planned hours"),
        ],
        "charts": [{"key": "trend", "title": "Monthly Attendance %", "type": "line", "format": "pct",
                    "series": [{"key": "pct", "label": "Attendance %"}],
                    "data": [{"m": _mlabel(m), "pct": _pct(v[0], v[0] + v[1]) or 0} for m, v in acc.items()]},
                   _ranked("center_att", "Centre-wise Attendance %", _group_pct(rows, "center", "att_present", "att_total"), "pct")],
        "pending": [_pend("not_today", "Running batches not marked today", sum(1 for r in rows if "not_today" in r["_tags"]), tab="not_today"),
                    _pend("pending", "Batches with training days not marked", sum(1 for r in rows if "pending" in r["_tags"]), tab="pending"),
                    _pend("low", f"Candidates below {LOW_ATTENDANCE_PCT}% attendance", len(low), "red", link="#low")],
        "alerts": [{"tone": "red", "text": f"{x['candidate']} · {x['name']} — {x['cand_pct']}% attendance", "link": f"?batch={x['batch_id']}"}
                   for x in low[:6]],
        "tabs": _tabs(rows, [("running", "In training"), ("not_today", "Not marked today"), ("pending", "Days pending"),
                             ("low", "Low attendance"), ("not_started", "Not started")]),
        "columns": cols, "rows": _slim(rows, cols),
        "extra": {
            "daily": {"date": day, "columns": [BATCH_COL, CENTER_COL, _col("enrolled", "Candidates", "num"), _col("present", "Present", "num"),
                                               _col("absent", "Absent", "num"), _col("holiday", "Holiday", "num"), _col("unmarked", "Not Marked", "num"),
                                               _col("day_pct", "Attendance", "progress"), _col("day_status", "Status", "status")], "rows": daily},
            "monthly": {"columns": [_col("month_label", "Month"), BATCH_COL, CENTER_COL, _col("enrolled", "Candidates", "num"),
                                    _col("days", "Days Marked", "num"), _col("present", "Present", "num"), _col("absent", "Absent", "num"),
                                    _col("month_pct", "Attendance", "progress")], "rows": monthly},
            "low": {"columns": [_col("candidate", "Candidate"), _col("candidate_id", "Candidate ID"), _col("mobile", "Mobile"), BATCH_COL, CENTER_COL,
                                _col("present", "Present", "num"), _col("absent", "Absent", "num"), _col("cand_pct", "Attendance", "progress")], "rows": low},
        },
    }


async def page_assessment(core: Core, c: dict) -> dict:
    rows = await core.collect(c, att=True)
    today = c["today"]
    soon = (date.fromisoformat(today) + timedelta(days=7)).isoformat()
    for r in rows:
        d, over = r["assessment_date"], r["status"] in ("Completed", "Closed")
        if r["enrolled"] == 0:
            stage = "No candidates"
        elif r["unmarked"] == 0:
            stage = "Completed"
        elif d and d >= today:
            stage = "Scheduled"
        elif d:
            stage = "Result pending"
        else:
            stage = "To schedule" if over else "Not due"
        r["stage"] = stage
        r["pending_result"] = min(r["unmarked"], r["eligible"])
        r["_tags"] = [{"Completed": "done", "Scheduled": "scheduled", "Result pending": "result", "To schedule": "schedule",
                       "Not due": "not_due", "No candidates": "not_due"}[stage]] + \
            (["reassess"] if r["re_due"] or r["re_sched"] else []) + (["week"] if stage == "Scheduled" and d <= soon else [])
    t = {k: sum(r[k] for r in rows) for k in ("eligible", "appeared", "passed", "failed", "absent", "re_due", "re_sched", "pending_result")}
    cols = [BATCH_COL, CENTER_COL, _col("end_date", "Training End", "date"), _col("assessment_date", "Assessment Date", "date"),
            _col("assessment_agency", "Agency"), _col("enrolled", "Enrolled", "num"), _col("eligible", "Eligible", "num"),
            _col("appeared", "Appeared", "num"), _col("passed", "Passed", "num"), _col("failed", "Failed", "num"),
            _col("absent", "Absent", "num"), _col("pending_result", "Pending", "num"), _col("pass_pct", "Pass %", "progress"),
            _col("re_due", "For Reassessment", "num"), _col("stage", "Assessment Status", "status")]
    return {
        "kpis": [
            _kpi("eligible", "Eligible Candidates", t["eligible"], sub="Meets the attendance requirement"),
            _kpi("pending", "Assessment Pending", t["pending_result"], tab="result"),
            _kpi("appeared", "Appeared", t["appeared"]), _kpi("passed", "Passed", t["passed"], tab="done"),
            _kpi("failed", "Failed", t["failed"], tab="reassess"), _kpi("absent", "Absent", t["absent"], tab="reassess"),
            _kpi("pass_pct", "Pass Percentage", _pct(t["passed"], t["appeared"]) or 0, "pct"),
            _kpi("reassess", "Reassessment", t["re_due"] + t["re_sched"], sub=f"{t['re_sched']} scheduled", tab="reassess"),
        ],
        "charts": [_donut("results", "Assessment Results", "Candidates", [("Passed", t["passed"]), ("Failed", t["failed"]),
                                                                           ("Absent", t["absent"]), ("Result pending", t["pending_result"])]),
                   _ranked("center_pass", "Centre-wise Pass %", _group_pct(rows, "center", "passed", "appeared"), "pct")],
        "pending": [_pend("schedule", "Completed batches with no assessment date", sum(1 for r in rows if "schedule" in r["_tags"]), tab="schedule"),
                    _pend("result", "Batches waiting for result upload", sum(1 for r in rows if "result" in r["_tags"]), "red", tab="result"),
                    _pend("week", "Assessments in the next 7 days", sum(1 for r in rows if "week" in r["_tags"]), "blue", tab="week"),
                    _pend("reassess", "Failed / absent candidates to reassess", t["re_due"], tab="reassess")],
        "tabs": _tabs(rows, [("schedule", "To schedule"), ("scheduled", "Scheduled"), ("result", "Result pending"),
                             ("done", "Completed"), ("reassess", "Reassessment"), ("not_due", "Not due")]),
        "columns": cols, "rows": _slim(rows, cols),
    }


async def page_certification(core: Core, c: dict) -> dict:
    rows = await core.collect(c)
    for r in rows:
        r["cert_state"] = ("Not eligible yet" if r["cert_eligible"] == 0 else "Completed" if r["cert_pending"] == 0 else
                           "In progress" if r["cert_done"] else "Pending")
        r["files_pending"] = max(0, r["cert_done"] - r["cert_files"])
        r["cert_progress"] = r["cert_pct"] or 0
        r["_tags"] = [{"Not eligible yet": "not_eligible", "Completed": "done", "In progress": "pending", "Pending": "pending"}[r["cert_state"]]] + \
            (["files"] if r["files_pending"] else [])
    t = {k: sum(r[k] for r in rows) for k in ("cert_eligible", "certified", "cert_done", "cert_pending", "cert_files", "files_pending")}
    cols = [BATCH_COL, CENTER_COL, _col("assessment_date", "Assessment Date", "date"), _col("passed", "Passed", "num"),
            _col("cert_eligible", "Eligible", "num"), _col("cert_done", "Certificates Recorded", "num"),
            _col("cert_pending", "Pending", "num"), _col("cert_files", "Files Uploaded", "num"),
            _col("cert_progress", "Progress", "progress"), _col("cert_state", "Certification Status", "status")]
    return {
        "kpis": [
            _kpi("eligible", "Eligible Candidates", t["cert_eligible"], sub="Passed the assessment"),
            _kpi("generated", "Certificates Generated", t["cert_done"], sub="Certificate number recorded", tab="done"),
            _kpi("pending", "Pending Certificates", t["cert_pending"], tab="pending"),
            _kpi("files", "Certificate Files Uploaded", t["cert_files"], sub=f"{t['files_pending']} still to upload", tab="files"),
            _kpi("progress", "Certification Completed", _pct(t["cert_done"], t["cert_eligible"]) or 0, "pct"),
            _kpi("batches_pending", "Batches with Pending Certificates", sum(1 for r in rows if "pending" in r["_tags"]), tab="pending"),
        ],
        "charts": [_donut("status", "Certification Status", "Eligible", [("Generated", t["cert_done"]), ("Pending", t["cert_pending"])]),
                   _ranked("center_cert", "Centre-wise Pending Certificates", _group_sum(rows, "center", lambda r: r["cert_pending"]))],
        "pending": [_pend("pending", "Batches with certificates still to record", sum(1 for r in rows if "pending" in r["_tags"]), tab="pending"),
                    _pend("files", "Batches with certificate files to upload", sum(1 for r in rows if "files" in r["_tags"]), "blue", tab="files")],
        "tabs": _tabs(rows, [("pending", "Pending"), ("files", "Files to upload"), ("done", "Completed"), ("not_eligible", "Not eligible yet")]),
        "columns": cols, "rows": _slim(rows, cols),
    }


async def page_placement(core: Core, c: dict) -> dict:
    rows = await core.collect(c)
    for r in rows:
        r["retention"] = f"{r['ret1']} / {r['ret2']} / {r['ret3']}" if r["placed"] else "—"
        r["unverified"] = max(0, r["placed"] - r["verified"])
        r["place_progress"] = r["placement_pct"] or 0
        r["place_state"] = ("No certified candidates" if r["certified"] == 0 else "Placement pending" if r["unplaced"] else
                            "Documents pending" if r["docs_missing"] else "Verification pending" if r["unverified"] else "Completed")
        r["_tags"] = (["unplaced"] if r["unplaced"] else []) + (["docs"] if r["docs_missing"] else []) + \
            (["verify"] if r["unverified"] else []) + (["retention"] if r["ret_due"] else []) + \
            (["done"] if r["place_state"] == "Completed" else []) + (["none"] if r["certified"] == 0 else [])
    t = {k: sum(r[k] for r in rows) for k in ("certified", "placed", "unplaced", "verified", "unverified", "docs_missing",
                                              "ret1", "ret2", "ret3", "ret_due", "self_employed", "declined")}
    ctc = [(r["avg_ctc"], r["placed"]) for r in rows if r["avg_ctc"]]
    avg = round(sum(a * n for a, n in ctc) / sum(n for _, n in ctc)) if ctc else 0
    cols = [BATCH_COL, CENTER_COL, _col("certified", "Eligible", "num"), _col("placed", "Placed", "num"), _col("unplaced", "Unplaced", "num"),
            _col("place_progress", "Placement %", "progress"), _col("verified", "Verified", "num"),
            _col("docs_missing", "Letters Pending", "num"), _col("avg_ctc", "Average CTC", "inr"),
            _col("retention", "Retained M1 / M2 / M3"), _col("place_state", "Placement Status", "status")]
    return {
        "kpis": [
            _kpi("eligible", "Placement Eligible", t["certified"], sub="Certified candidates"),
            _kpi("placed", "Placed", t["placed"], tab="done"), _kpi("unplaced", "Unplaced", t["unplaced"], tab="unplaced"),
            _kpi("pct", "Placement Percentage", _pct(t["placed"], t["certified"]) or 0, "pct"),
            _kpi("verified", "Placements Verified", t["verified"], sub=f"{t['unverified']} to verify", tab="verify"),
            _kpi("docs", "Offer / Joining Letters Pending", t["docs_missing"], tab="docs"),
            _kpi("ctc", "Average CTC", avg, "inr"),
            _kpi("retention", "Retained after 3 Months", _pct(t["ret3"], t["placed"]) or 0, "pct", sub=f"{t['ret_due']} retention update(s) due", tab="retention"),
        ],
        "charts": [_donut("status", "Placement Status", "Eligible", [("Placed", t["placed"]), ("Self-employed", t["self_employed"]),
                                                                    ("Declined", t["declined"]), ("Unplaced", t["unplaced"])]),
                   {"key": "retention", "title": "Retention Tracking", "type": "bars", "format": "number",
                    "series": [{"key": "retained", "label": "Retained"}],
                    "data": [{"m": f"Month {i}", "retained": t[f"ret{i}"]} for i in (1, 2, 3)]},
                   _ranked("center_place", "Centre-wise Placement %", _group_pct(rows, "center", "placed", "certified"), "pct")],
        "pending": [_pend("unplaced", "Certified candidates not yet placed", t["unplaced"], tab="unplaced"),
                    _pend("docs", "Placed candidates without offer / joining letter", t["docs_missing"], "red", tab="docs"),
                    _pend("verify", "Placements waiting for verification", t["unverified"], tab="verify"),
                    _pend("retention", "Retention updates due", t["ret_due"], "blue", tab="retention")],
        "tabs": _tabs(rows, [("unplaced", "Placement pending"), ("docs", "Letters pending"), ("verify", "Verification pending"),
                             ("retention", "Retention due"), ("done", "Completed"), ("none", "No certified candidates")]),
        "columns": cols, "rows": _slim(rows, cols),
    }


CHECK_COLS = [("training", "Training"), ("attendance", "Attendance"), ("assessment", "Assessment"),
              ("certification", "Certification"), ("placement", "Placement"), ("documents", "Documents")]
CLOSURE_LABEL = {"closed": "Closed", "ready": "Ready for closure", "pending": "Pending closure", "in_training": "In training"}


async def page_closure(core: Core, c: dict) -> dict:
    rows = await core.collect(c, att=True)
    fails = dict.fromkeys([k for k, _ in CHECK_COLS], 0)
    for r in rows:
        by = {x["key"]: x for x in r["checks"]}
        for k, _ in CHECK_COLS:
            x = by.get(k)
            r[f"chk_{k}"] = {"ok": None, "note": "Not required for this project"} if x is None else {"ok": x["ok"], "note": x["note"]}
            if x and not x["ok"] and r["closure_state"] == "pending":
                fails[k] += 1
        r["closure"] = CLOSURE_LABEL[r["closure_state"]]
        r["_tags"] = [r["closure_state"]] + (["completed"] if r["status"] == "Completed" else []) + \
            (["docs"] if r["closure_state"] == "pending" and not r["chk_documents"]["ok"] else [])
    n = {k: sum(1 for r in rows if r["closure_state"] == k) for k in CLOSURE_LABEL}
    bids = [r["id"] for r in rows]
    ext = await core.db.batch_extension_requests.count_documents({"status": "pending", "batch_id": {"$in": bids}}) if bids else 0
    cols = [BATCH_COL, PROJECT_COL, CENTER_COL, _col("end_date", "Training End", "date")] + \
        [_col(f"chk_{k}", lab, "check") for k, lab in CHECK_COLS] + \
        [_col("closure", "Closure Status", "status"), _col("closed_at", "Closed On", "date"), _col("closed_by", "Closed By")]
    h_cols = [BATCH_COL, PROJECT_COL, CENTER_COL, _col("end_date", "Training End", "date"), _col("closed_at", "Closed On", "date"),
              _col("closed_by", "Closed By"), _col("closed_how", "How it was closed", "status")]
    reqs = await core.requirements([r["project_id"] for r in rows])
    pn = {r["project_id"]: r["project"] for r in rows if r["project_id"]}
    return {
        "kpis": [
            _kpi("completed", "Completed Batches", n["ready"] + n["pending"], sub="Training over, closure not approved", tab="completed"),
            _kpi("ready", "Ready for Closure", n["ready"], sub="Every check is complete", tab="ready"),
            _kpi("pending", "Pending Closure", n["pending"], sub="One or more checks incomplete", tab="pending"),
            _kpi("closed", "Closed Batches", n["closed"], link="#history"),
            _kpi("docs", "Batches with Pending Documents", sum(1 for r in rows if "docs" in r["_tags"]), tab="docs"),
            _kpi("extensions", "Extension Requests Pending", ext, link="#extensions"),
        ],
        "charts": [_donut("status", "Closure Status", "Batches", [(CLOSURE_LABEL[k], v) for k, v in n.items()]),
                   _ranked("blockers", "What is holding closure back", [(lab, fails[k]) for k, lab in CHECK_COLS])],
        "pending": [_pend("ready", "Batches ready for closure approval", n["ready"], "blue", tab="ready"),
                    _pend("pending", "Completed batches with incomplete checks", n["pending"], tab="pending"),
                    _pend("docs", "Batches with closure documents missing", sum(1 for r in rows if "docs" in r["_tags"]), "red", tab="docs"),
                    _pend("extensions", "End-date extension requests to decide", ext, link="#extensions")],
        "tabs": _tabs(rows, [("ready", "Ready for closure"), ("pending", "Pending closure"), ("closed", "Closed"), ("in_training", "In training")]),
        "columns": cols, "rows": _slim(rows, cols, ("closure_state",)),
        "extra": {"history": {"columns": h_cols, "rows": _slim([r for r in rows if r["closure_state"] == "closed"], h_cols)},
                  "requirements": [{"project_id": pid, "project": name, **(reqs.get(pid) or DEFAULT_REQ), "is_default": pid not in reqs}
                                   for pid, name in sorted(pn.items(), key=lambda x: x[1])]},
    }


BUILDERS = {"work-orders": page_work_orders, "batches": page_batches, "enrollment": page_enrollment,
            "attendance": page_attendance, "assessment": page_assessment, "certification": page_certification,
            "placement": page_placement, "closure": page_closure}


def _cell(v, kind: str):
    if kind == "check":
        return "" if v is None or v.get("ok") is None else ("Yes" if v["ok"] else "No")
    if kind in ("progress", "pct"):
        return "" if v is None else f"{v}%"
    return "" if v is None else v


def to_csv(columns: list, rows: list) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([c["label"] for c in columns])
    for r in rows:
        w.writerow([_cell(r.get(c["key"]), c["type"]) for c in columns])
    return "\ufeff" + buf.getvalue()


def build(d: dict):
    core = Core(d)
    router = APIRouter(prefix="/api/center-ops")
    get_current_user = d["get_current_user"]

    async def run(page, user, project_id, center_id, work_order_id, fy, day=None) -> tuple:
        if page not in BUILDERS:
            raise HTTPException(404, "Unknown page")
        c = await core.ctx(user, page, project_id, center_id, work_order_id, fy, day)
        body = await BUILDERS[page](core, c)
        return c, body

    @router.get("/page/{page}")
    async def page_data(page: str, project_id: Optional[str] = None, center_id: Optional[str] = None,
                        work_order_id: Optional[str] = None, fy: Optional[str] = None, date: Optional[str] = None,
                        user: dict = Depends(get_current_user)):
        c, body = await run(page, user, project_id, center_id, work_order_id, fy, date)
        return {"page": page, "generated_at": datetime.now(timezone.utc).isoformat(), "today": c["today"], "can": c["can"],
                "pages": c["pages"],
                "scope": {"org_wide": c["ids"] is None, "centers": None if c["ids"] is None else len(c["ids"])},
                "low_attendance_pct": LOW_ATTENDANCE_PCT, **body}

    @router.get("/page/{page}/export.csv")
    async def page_export(page: str, table: str = "main", tab: str = "all", q: str = "", project_id: Optional[str] = None,
                          center_id: Optional[str] = None, work_order_id: Optional[str] = None, fy: Optional[str] = None,
                          date: Optional[str] = None, user: dict = Depends(get_current_user)):
        c, body = await run(page, user, project_id, center_id, work_order_id, fy, date)
        if not c["can"]["export"]:
            raise HTTPException(403, "Your role is not allowed to export this page")
        src = body if table == "main" else (body.get("extra") or {}).get(table)
        if not isinstance(src, dict) or "columns" not in src:
            raise HTTPException(404, "Unknown table")
        rows = src["rows"]
        if tab != "all":
            rows = [r for r in rows if tab in r.get("_tags", [])]
        needle = q.strip().lower()
        if needle:
            keys = [col["key"] for col in src["columns"]]
            rows = [r for r in rows if any(needle in str(r.get(k) or "").lower() for k in keys)]
        name = f"center_{page}_{table}_{c['today']}.csv".replace("-", "_")
        return Response(content=to_csv(src["columns"], rows), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    async def overview(c: dict) -> dict:
        """Consolidated Center Management figures for the module dashboard (same scope and filters)."""
        ctx = {"user": c["user"], "ids": c["ids"], "fy": c["fy"], "project_id": c["project_id"], "center_id": c["center_id"],
               "work_order_id": c["work_order_id"], "today": today_ist()}
        rows = await core.collect(ctx, att=True)
        w = await core.wo_bundle(ctx)
        allowed = {p for p in PAGES if core.page_perm(c["user"], c["pm"], p) is not None}

        def go(page, **kw):
            return core.link(ctx, page, **kw) if page in allowed else None

        t = {k: sum(r[k] for r in rows) for k in ("enrolled", "att_present", "att_absent", "appeared", "passed", "cert_eligible",
                                                  "cert_done", "certified", "placed", "unmarked", "cert_pending", "unplaced",
                                                  "docs_missing", "re_due")}
        by = {s: sum(1 for r in rows if r["status"] == s) for s in ("Draft", "Upcoming", "Active", "Completed", "Closed")}
        cl = {k: sum(1 for r in rows if r["closure_state"] == k) for k in ("ready", "pending", "closed")}
        att = _pct(t["att_present"], t["att_present"] + t["att_absent"])
        kpis = [
            _kpi("work_orders", "Work Orders", len(w["active"]), sub=f"{len(w['wos'])} in all", link=go("work-orders")),
            _kpi("target", "Sanctioned Target", w["target"], sub=f"{w['allocated']:,} allocated · {w['remaining']:,} remaining", link=go("work-orders")),
            _kpi("active_batches", "Active Batches", by["Active"], sub=f"{len(rows)} total", link=go("batches", tab="active")),
            _kpi("enrolled", "Total Candidates", t["enrolled"], link=go("enrollment")),
            _kpi("attendance", "Attendance", att or 0, "pct", sub=None if att is not None else "Not recorded yet", link=go("attendance")),
            _kpi("assessment", "Assessment Pass", _pct(t["passed"], t["appeared"]) or 0, "pct", sub=f"{t['passed']:,} of {t['appeared']:,} appeared", link=go("assessment")),
            _kpi("certification", "Certification", _pct(t["cert_done"], t["cert_eligible"]) or 0, "pct", sub=f"{t['cert_done']:,} of {t['cert_eligible']:,} certificates", link=go("certification")),
            _kpi("placement", "Placement", _pct(t["placed"], t["certified"]) or 0, "pct", sub=f"{t['placed']:,} of {t['certified']:,} certified", link=go("placement")),
            _kpi("closure", "Batches Closed", cl["closed"], sub=f"{cl['ready']} ready · {cl['pending']} pending", link=go("closure")),
        ]
        steps = [("Sanctioned Target", w["target"]), ("Allocated to Batches", w["allocated"]), ("Enrolled", t["enrolled"]),
                 ("Appeared", t["appeared"]), ("Passed", t["passed"]), ("Certified", t["certified"]), ("Placed", t["placed"])]
        top = max([v for _, v in steps] or [0])
        charts = [{"key": "funnel", "title": "Consolidated Batch Lifecycle", "type": "funnel",
                   "data": [{"label": s, "value": int(v), "pct": round(v / top * 100, 1) if top else None} for s, v in steps]},
                  _donut("batch_status", "Batch Status", "Batches", list(by.items()))]
        open_t = sum(1 for x in w["targets"] if "open" in x["_tags"])
        today = ctx["today"]
        pend = [("Targets waiting for batch creation", open_t, go("work-orders") + "#unallocated" if "work-orders" in allowed else None),
                ("Running batches not marked today", sum(1 for r in rows if r["status"] == "Active" and r["enrolled"] and not r["marked_today"]), go("attendance", tab="not_today")),
                ("Batches with no candidate enrolled", sum(1 for r in rows if r["status"] in ("Upcoming", "Active") and not r["enrolled"]), go("enrollment", tab="empty")),
                ("Completed batches with no assessment date", sum(1 for r in rows if r["status"] == "Completed" and r["unmarked"] and not r["assessment_date"]), go("assessment", tab="schedule")),
                ("Batches waiting for result upload", sum(1 for r in rows if r["unmarked"] and r["assessment_date"] and r["assessment_date"] < today), go("assessment", tab="result")),
                ("Certificates still to record", t["cert_pending"], go("certification", tab="pending")),
                ("Certified candidates not yet placed", t["unplaced"], go("placement", tab="unplaced")),
                ("Placed candidates without letters", t["docs_missing"], go("placement", tab="docs")),
                ("Batches ready for closure approval", cl["ready"], go("closure", tab="ready")),
                ("Completed batches pending closure", cl["pending"], go("closure", tab="pending"))]
        panels = [{"key": "pending", "title": "Pending Actions", "type": "rows", "rows": [
            {"label": lab, "value": n, "format": "number", "link": link} for lab, n, link in pend]}]
        recent = sorted(rows, key=lambda r: r["created_at"], reverse=True)[:6]
        acts = [{"text": f"Batch {r['name']}", "sub": f"{r['status']} · {r['center']}", "at": r["created_at"],
                 "link": go("batches", batch=r["id"])} for r in recent]
        return {"kpis": kpis, "charts": charts, "panels": panels, "activities": acts, "batch_ids": [r["id"] for r in rows]}

    async def ensure_indexes():
        await core.db.candidates.create_index("batch_id")
        await core.db.candidates.create_index("batch_ref_id")
        await core.db.attendance.create_index([("batch_id", 1), ("date", 1)])
        await core.db.candidate_import_logs.create_index([("center_id", 1), ("at", -1)])
        await core.db.closure_requirements.create_index("project_id", unique=True)

    return router, core, overview, ensure_indexes
