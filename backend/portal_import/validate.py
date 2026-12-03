"""Row validation: clean the values, find the Mashara records they belong to, apply the
ERP's own business rules and decide what each row would do.

No row is ever written from here. Every row leaves with a status the Import Preview
shows, and only Approve commits it through the module's own service layer.
"""
import re
from datetime import date

from portal_sync import ingest

from . import catalog
from .mapping import norm
from .masters import IGNORE

# What each row would do once committed.
STATUSES = ("new", "update", "unchanged", "duplicate", "conflict", "invalid", "pending_mapping")

# Which portal wins when two portals disagree on the same field. Overridable per company
# in pi_settings.field_priority.
DEFAULT_PRIORITY = ["jsdms", "sidh", "sankalp"]

ATT_MAP = {"p": "P", "present": "P", "yes": "P", "y": "P", "1": "P", "pr": "P",
           "a": "A", "absent": "A", "no": "A", "n": "A", "0": "A", "ab": "A",
           "h": "H", "holiday": "H", "ho": "H", "leave": "H", "weekly off": "H", "off": "H"}
ASSESS_MAP = {"pass": "passed", "passed": "passed", "p": "passed", "qualified": "passed",
              "success": "passed", "successful": "passed", "competent": "passed",
              "fail": "failed", "failed": "failed", "f": "failed", "not qualified": "failed",
              "unsuccessful": "failed", "not competent": "failed",
              "absent": "absent", "ab": "absent", "a": "absent", "not appeared": "absent",
              "present": "present", "appeared": "present"}
PLACE_MAP = {"placed": "placed", "yes": "placed", "employed": "placed", "joined": "placed",
             "not placed": "not_placed", "no": "not_placed", "unplaced": "not_placed",
             "self employed": "self_employed", "self-employed": "self_employed",
             "entrepreneur": "self_employed", "higher education": "higher_education",
             "further education": "higher_education", "dropped": "dropped", "dropout": "dropped"}
RETAIN_MAP = {"retained": "retained", "yes": "retained", "y": "retained", "working": "retained",
              "not retained": "not_retained", "no": "not_retained", "left": "not_retained"}
GENDER_MAP = {"m": "Male", "male": "Male", "f": "Female", "female": "Female",
              "o": "Other", "other": "Other", "transgender": "Other"}


def _num(v):
    s = str(v or "").replace(",", "").replace("₹", "").strip()
    m = re.search(r"-?\d+(\.\d+)?", s)
    return float(m.group()) if m else None


def coerce(field: dict, raw) -> tuple:
    """(value, error). An empty cell is always (None, '') — blanks never overwrite data."""
    v = str(raw if raw is not None else "").strip()
    if v in ("", "-", "--", "NA", "N/A", "na", "null", "None", "nan", "#N/A"):
        return None, ""
    t = field["type"]
    if t == "date":
        d = ingest.to_date(v)
        if not d:
            return None, f"{field['label']}: “{v}” is not a date the system recognises (use DD-MM-YYYY)."
        if not ("1900-01-01" <= d <= "2100-12-31"):
            return None, f"{field['label']}: {d} is outside the range of dates this system accepts."
        return d, ""
    if t == "int":
        n = _num(v)
        if n is None:
            return None, f"{field['label']}: “{v}” is not a number."
        return int(round(n)), ""
    if t == "decimal":
        n = _num(v)
        if n is None:
            return None, f"{field['label']}: “{v}” is not an amount."
        return round(n, 2), ""
    if t == "mobile":
        d = re.sub(r"\D", "", v)
        if len(d) < 10:
            return None, f"{field['label']}: “{v}” is not a 10-digit mobile number."
        return d[-10:], ""
    if t == "email":
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", v):
            return None, f"{field['label']}: “{v}” is not an email address."
        return v, ""
    return v, ""


def _enum(field_key: str, v):
    s = norm(v)
    if field_key == "attendance_status":
        return ATT_MAP.get(s) or ATT_MAP.get(s[:2]) or ATT_MAP.get(s[:1])
    if field_key == "assessment_status":
        return ASSESS_MAP.get(s)
    if field_key == "placement_status":
        return PLACE_MAP.get(s)
    if field_key.startswith("retention_month"):
        return RETAIN_MAP.get(s)
    if field_key == "gender":
        return GENDER_MAP.get(s)
    return None


# ---------------------------------------------------------------- ERP field projections
# entity -> {import field: ERP document field} used for diffing and committing.
ERP_FIELDS = {
    "work_order": {"wo_number": "wo_number", "loi_number": "loi_number", "issue_date": "issue_date",
                   "expiry_date": "expiry_date", "scheme": "scheme",
                   "nature_of_training": "nature_of_training", "district_block": "district_block",
                   "pbg_percent": "pbg_percent", "status": "status", "remarks": "remarks"},
    "batch": {"batch_name": "name", "start_date": "start_date", "end_date": "end_date",
              "batch_size": "total_beneficiaries", "job_role": "job_role", "state": "state",
              "district": "territory", "training_type": "training_type",
              "ext_batch_id": "sdms_batch_id", "uniform_cost": "uniform_cost"},
    "candidate": {"candidate_name": "name", "gender": "gender", "dob": "dob", "mobile": "mobile",
                  "email": "email", "father_name": "father_name", "address": "address",
                  "category": "category", "job_role": "job_role"},
    "assessment": {"assessment_status": "assessment_status", "marks": "assessment_marks"},
    "certification": {"certificate_number": "certificate_no", "certificate_date": "certificate_date"},
    "placement": {"placement_status": "placement_status", "employer_name": "employer_name",
                  "designation": "designation", "monthly_salary": "monthly_salary",
                  "placement_date": "placement_date", "placement_type": "placement_type",
                  "retention_month_1": "retention_month_1", "retention_month_2": "retention_month_2",
                  "retention_month_3": "retention_month_3"},
    "target": {"target_count": "total_target", "training_type": "training_type",
               "state": "state", "territory": "territory"},
    "wo_target": {},
    "bank_guarantee": {"bg_number": "bg_number", "amount": "amount", "issued_by": "issued_by",
                       "date_of_issuance": "date_of_issuance", "valid_till": "valid_till",
                       "bg_claim_expiry_date": "bg_claim_expiry_date", "applicant": "applicant",
                       "in_favour_of": "in_favour_of", "location": "location"},
    "attendance": {}, "milestone": {}, "payment": {},
}

LABELS = {}
for _r in catalog.REPORTS:
    for _f in _r["fields"]:
        LABELS.setdefault(_f["key"], _f["label"])


def _same(a, b) -> bool:
    if a is None or b is None or a == "" or b == "":
        return a in (None, "") and b in (None, "")
    if isinstance(a, (int, float)) or isinstance(b, (int, float)):
        try:
            return abs(float(a) - float(b)) < 0.005
        except (TypeError, ValueError):
            return str(a) == str(b)
    return norm(a) == norm(b)


class Context:
    """Everything the row validator needs, loaded once per import job."""

    def __init__(self, db, masters, user, settings: dict, portal: str, staged=None, job_id: str = ""):
        self.db = db
        self.m = masters
        self.user = user
        self.portal = portal
        self.priority = (settings or {}).get("field_priority") or {}
        self.default_priority = (settings or {}).get("portal_priority") or DEFAULT_PRIORITY
        self.seen: dict = {}          # identity key -> first row number in this job
        self.batch_fill: dict = {}    # batch id -> extra candidates queued in this job
        self.cert_numbers: dict = {}
        self.staged: dict = staged if staged is not None else {}
        self.job_id = job_id

    def rank(self, field: str, portal: str) -> int:
        order = self.priority.get(field) or self.default_priority
        return order.index(portal) if portal in order else len(order)

    def staged_parent(self, kind: str, value) -> dict:
        """A parent record that arrived in the same import session but is not saved yet."""
        v = norm(value)
        return self.staged.get((self.job_id, kind, v)) or {} if v else {}


# Records other sheets of the same upload may point at before they are saved:
# entity -> (kind, the field holding its identifier).
STAGED_PARENTS = {"work_order": ("work_order", "work_order_no"),
                  "batch": ("batch", "ext_batch_id"),
                  "candidate": ("candidate", "ext_candidate_id")}
STAGEABLE = {k: e for e, (k, _f) in STAGED_PARENTS.items()}


def stage_row(staged: dict, job_id: str, row: dict):
    """Register a validated parent row so later sheets of the same import can point at it."""
    kf = STAGED_PARENTS.get(row["entity"])
    if not kf or row["status"] not in ("new", "update", "unchanged"):
        return
    v = norm(row["data"].get(kf[1]))
    if not v:
        return
    staged[(job_id, kf[0], v)] = {
        "row_id": row.get("id", ""), "row_no": row["row_no"], "file_idx": row["file_idx"],
        "report_key": row["report_key"], "label": row["data"].get(kf[1]),
        "existing_id": row.get("existing_id", ""),
        "refs": dict(row.get("refs") or {}), "data": dict(row.get("data") or {}),
    }


async def load_staged(db, job_ids) -> dict:
    """Rebuild the staging registry of one or more import jobs from what is already staged."""
    staged: dict = {}
    if not job_ids:
        return staged
    cur = db.pi_rows.find({"job_id": {"$in": list(job_ids)},
                           "entity": {"$in": list(STAGED_PARENTS)},
                           "decision": {"$in": ["pending", "committed"]},
                           "status": {"$in": ["new", "update", "unchanged"]}}, {"_id": 0})
    async for r in cur:
        stage_row(staged, r["job_id"], r)
    return staged


def _staged(refs: dict, kind: str) -> bool:
    return kind in (refs.get("_staged") or {})


async def _find_identity(ctx, entity: str, ext_key: str):
    d = await ctx.db.pi_identity.find_one(
        {"entity": entity, "portal": ctx.portal, "external_id": ext_key}, {"_id": 0})
    return d


async def _batch_by_ext(ctx, ext_batch_id: str):
    """Portal batch id -> Mashara batch, reusing the links portal_sync already made."""
    if not ext_batch_id:
        return None
    linked = ctx.m.links.get(("batch", norm(ext_batch_id)))
    if linked:
        b = await ctx.db.batches.find_one({"id": linked}, {"_id": 0})
        if b:
            return b
    ident = await _find_identity(ctx, "batch", ext_batch_id)
    if ident:
        b = await ctx.db.batches.find_one({"id": ident["internal_id"]}, {"_id": 0})
        if b:
            return b
    b = await ctx.db.batches.find_one({f"external_ids.{ctx.portal}": ext_batch_id}, {"_id": 0})
    if b:
        return b
    return await ctx.db.batches.find_one({"sdms_batch_id": ext_batch_id}, {"_id": 0})


async def _candidate_by_ext(ctx, ext_cand_id: str, batch=None):
    if not ext_cand_id:
        return None
    linked = ctx.m.links.get(("candidate", norm(ext_cand_id)))
    if linked:
        c = await ctx.db.candidates.find_one({"id": linked, "is_deleted": {"$ne": True}}, {"_id": 0})
        if c:
            return c
    ident = await _find_identity(ctx, "candidate", ext_cand_id)
    if ident:
        c = await ctx.db.candidates.find_one({"id": ident["internal_id"],
                                              "is_deleted": {"$ne": True}}, {"_id": 0})
        if c:
            return c
    c = await ctx.db.candidates.find_one({f"external_ids.{ctx.portal}": ext_cand_id,
                                          "is_deleted": {"$ne": True}}, {"_id": 0})
    if c:
        return c
    q = {"candidate_id": ext_cand_id, "is_deleted": {"$ne": True}}
    if batch:
        q["$or"] = [{"batch_id": batch["id"]}, {"batch_ref_id": batch["id"]}]
    return await ctx.db.candidates.find_one(q, {"_id": 0})


def _diffs(entity: str, data: dict, existing: dict, ctx, prov: dict) -> list:
    out = []
    for fkey, dbkey in ERP_FIELDS.get(entity, {}).items():
        new = data.get(fkey)
        if new in (None, ""):
            continue                       # blanks never overwrite a stored value
        old = existing.get(dbkey)
        if _same(new, old):
            continue
        owner = (prov or {}).get(fkey)
        lower = bool(owner and owner != ctx.portal
                     and ctx.rank(fkey, owner) < ctx.rank(fkey, ctx.portal)
                     and old not in (None, ""))
        out.append({"field": fkey, "db_field": dbkey, "label": LABELS.get(fkey, fkey),
                    "existing": "" if old in (None, "") else old, "imported": new,
                    "lower_priority": lower, "source_portal": owner or ""})
    return out


# ---------------------------------------------------------------- per-entity rules
async def _rules(ctx, entity: str, data: dict, refs: dict, existing, errors: list, holds: list):
    db = ctx.db
    if entity == "work_order":
        if not refs.get("project_id"):
            holds.append(("project", data.get("project_code") or "", "project_code"))
        if not refs.get("center_id"):
            holds.append(("center", data.get("center_code") or "", "center_code"))
        if not refs.get("fy"):
            holds.append(("fy", data.get("fy") or "", "fy"))
        if data.get("issue_date") and data.get("expiry_date") and data["expiry_date"] < data["issue_date"]:
            errors.append("Expiry Date is before the Issue Date.")
        if (data.get("work_order_value") or 0) < 0:
            errors.append("Work Order Value cannot be negative.")

    elif entity == "target":
        if not refs.get("project_id"):
            holds.append(("project", data.get("project_code") or "", "project_code"))
        if not refs.get("center_id"):
            holds.append(("center", data.get("center_code") or "", "center_code"))
        if not (data.get("target_count") or 0) > 0:
            errors.append("Target Count must be more than 0.")
        if refs.get("center_id") and refs.get("project_id") and data.get("target_count"):
            existing_t = await db.batch_targets.find_one(
                {"project_id": refs["project_id"], "center_id": refs["center_id"],
                 "target_year": str(data.get("target_year") or "")}, {"_id": 0, "allocated": 1,
                                                                      "total_target": 1})
            if existing_t and data["target_count"] < int(existing_t.get("allocated") or 0):
                errors.append(f"Target {data['target_count']} is below the {existing_t['allocated']} "
                              "already allocated to batches at this center.")

    elif entity == "wo_target":
        if not refs.get("work_order_id") and not _staged(refs, "work_order"):
            holds.append(("work_order", data.get("work_order_no") or "", "work_order_no"))
        elif not (refs.get("project_id") and refs.get("center_id")):
            errors.append("The Work Order this job role belongs to has no project or training "
                          "centre on it — complete the Work Order first.")
        if not (data.get("target_count") or 0) > 0:
            errors.append("Training Target must be more than 0.")

    elif entity == "batch":
        if not refs.get("center_id"):
            holds.append(("center", data.get("center_code") or "", "center_code"))
        if not refs.get("project_id") and not existing:
            holds.append(("project", data.get("project_code") or "", "project_code"))
        if data.get("work_order_no") and not refs.get("work_order_id") \
                and not _staged(refs, "work_order"):
            holds.append(("work_order", data["work_order_no"], "work_order_no"))
        if data.get("start_date") and data.get("end_date") and data["end_date"] < data["start_date"]:
            errors.append("End Date is before the Start Date.")
        size = data.get("batch_size")
        if size is not None and size <= 0:
            errors.append("Batch Size must be more than 0.")
        enrolled = data.get("enrolled_count")
        if size and enrolled and enrolled > size:
            errors.append(f"Enrolled Count ({enrolled}) is more than the Batch Size ({size}).")
        if existing and size:
            have = await db.candidates.count_documents(
                {"$or": [{"batch_id": existing["id"]}, {"batch_ref_id": existing["id"]}],
                 "is_deleted": {"$ne": True}})
            if have > size:
                errors.append(f"Batch Size {size} is below the {have} candidates already enrolled.")
        if not existing and refs.get("center_id") and refs.get("project_id"):
            tq = {"project_id": refs["project_id"], "center_id": refs["center_id"]}
            yr = str(data.get("target_year") or data.get("fy") or "")
            targets = await db.batch_targets.find(tq, {"_id": 0, "total_target": 1, "allocated": 1,
                                                       "target_year": 1, "fy": 1}).to_list(200)
            if yr:
                targets = [t for t in targets if yr in (t.get("target_year"), t.get("fy"))] or targets
            if targets:
                free = sum(max(0, int(t.get("total_target") or 0) - int(t.get("allocated") or 0))
                           for t in targets)
                if size and free <= 0:
                    errors.append("No target is left at this center for the year — allocate a target first.")

    elif entity == "candidate":
        batch = refs.get("_batch")
        if not batch:
            holds.append(("batch", data.get("ext_batch_id") or "", "ext_batch_id"))
        else:
            cap = int(batch.get("total_beneficiaries") or 0)
            if cap and not existing:
                have = await db.candidates.count_documents(
                    {"$or": [{"batch_id": batch["id"]}, {"batch_ref_id": batch["id"]}],
                     "is_deleted": {"$ne": True}})
                queued = ctx.batch_fill.get(batch["id"], 0)
                if have + queued >= cap:
                    errors.append(f"Batch {batch.get('name')} is full "
                                  f"({have + queued} of {cap} seats taken).")
                else:
                    ctx.batch_fill[batch["id"]] = queued + 1
            if batch.get("closed"):
                errors.append(f"Batch {batch.get('name')} is closed — reopen it before importing candidates.")
        if data.get("dob"):
            try:
                y = int(str(data["dob"])[:4])
                if y > date.today().year - 10:
                    errors.append("Date of Birth makes the candidate younger than 10 years.")
            except ValueError:
                pass

    elif entity in ("assessment", "certification", "placement"):
        cand = refs.get("_candidate")
        if not cand:
            holds.append(("candidate", data.get("ext_candidate_id") or "", "ext_candidate_id"))
        elif entity == "certification":
            num = data.get("certificate_number")
            if num:
                if cand.get("assessment_status") != "passed" and not cand.get("certified"):
                    errors.append(f"{cand.get('name')} has not passed the assessment, so a certificate "
                                  "number cannot be recorded.")
                clash = await db.candidates.find_one(
                    {"certificate_no": num, "id": {"$ne": cand["id"]}, "is_deleted": {"$ne": True}},
                    {"_id": 0, "name": 1})
                if clash:
                    errors.append(f"Certificate number {num} is already recorded for {clash.get('name')}.")
                if ctx.cert_numbers.get(num) not in (None, cand["id"]):
                    errors.append(f"Certificate number {num} appears twice in this upload.")
                ctx.cert_numbers[num] = cand["id"]
        elif entity == "placement" and data.get("placement_status") == "placed":
            if not cand.get("certified"):
                errors.append(f"{cand.get('name')} is not certified, so a placement cannot be recorded "
                              "(certification comes first).")

    elif entity == "attendance":
        cand = refs.get("_candidate")
        batch = refs.get("_batch")
        if not cand:
            holds.append(("candidate", data.get("ext_candidate_id") or "", "ext_candidate_id"))
        if not batch and cand:
            refs["batch_id"] = cand.get("batch_id")
        d = data.get("attendance_date")
        b = batch or refs.get("_cand_batch")
        if d and b:
            s, e = (b.get("start_date") or ""), (b.get("end_date") or "")
            if s and d < s:
                errors.append(f"{d} is before the batch started ({s}).")
            if e and d > e:
                errors.append(f"{d} is after the batch ended ({e}).")
        if d and d > date.today().isoformat():
            errors.append(f"{d} is in the future.")
        if not data.get("attendance_status"):
            errors.append("Attendance Status is empty or not one of Present / Absent / Holiday.")

    elif entity == "bank_guarantee":
        if not refs.get("work_order_id") and not _staged(refs, "work_order"):
            holds.append(("work_order", data.get("work_order_no") or "", "work_order_no"))
        if (data.get("amount") or 0) <= 0:
            errors.append("BG Amount must be more than 0.")
        if data.get("valid_till") and data.get("date_of_issuance") \
                and data["valid_till"] < data["date_of_issuance"]:
            errors.append("Valid Till is before the Date of Issuance.")
        if data.get("bg_claim_expiry_date") and data.get("valid_till") \
                and data["bg_claim_expiry_date"] < data["valid_till"]:
            errors.append("BG Claim Expiry Date cannot be earlier than Valid Till.")
        if refs.get("work_order_id"):
            wo = await db.work_orders.find_one({"id": refs["work_order_id"]},
                                               {"_id": 0, "pbg_amount": 1, "wo_number": 1})
            need = float((wo or {}).get("pbg_amount") or 0)
            if need and (data.get("amount") or 0) < need:
                errors.append(f"BG of {data.get('amount')} is below the PBG of {need} required by "
                              f"Work Order {(wo or {}).get('wo_number')}. An authorised override is "
                              "needed, so this row must be entered in Bank Guarantee Management.")

    elif entity == "milestone":
        if not refs.get("_batch"):
            holds.append(("batch", data.get("ext_batch_id") or "", "ext_batch_id"))
        if str(data.get("milestone") or "").lower() not in ("1st", "2nd", "3rd", "supplementary",
                                                            "1", "2", "3"):
            errors.append("Milestone must be 1st, 2nd, 3rd or supplementary.")

    elif entity == "payment":
        if not refs.get("work_order_id") and not refs.get("_batch") \
                and not _staged(refs, "work_order"):
            holds.append(("work_order", data.get("work_order_no") or "", "work_order_no"))
        if (data.get("amount_received") or 0) <= 0:
            errors.append("Payment Received must be more than 0.")
        if data.get("payment_date") and data["payment_date"] > date.today().isoformat():
            errors.append("Payment Date is in the future.")


# ---------------------------------------------------------------- the row validator
async def validate_row(ctx, report: dict, raw: dict, values: dict, row_no: int, file_idx: int) -> dict:
    """One spreadsheet row -> one staged import row."""
    entity = report["entity"]
    fmap = {f["key"]: f for f in report["fields"]}
    data, errors, holds = {}, [], []

    for key, f in fmap.items():
        v, err = coerce(f, values.get(key))
        if err:
            errors.append(err)
            continue
        if v is None:
            continue
        if f["enum"]:
            mapped = _enum(key, v)
            if mapped is None:
                if norm(v) in [norm(x) for x in f["enum"]]:
                    mapped = next(x for x in f["enum"] if norm(x) == norm(v))
                else:
                    errors.append(f"{f['label']}: “{v}” is not one of {', '.join(f['enum'])}.")
                    continue
            v = mapped
        data[key] = v

    for f in report["fields"]:
        if f["required"] and data.get(f["key"]) in (None, ""):
            errors.append(f"{f['label']} is required but this row leaves it empty.")

    # ---- masters
    refs, linked = {}, []

    def _link(kind: str, value, st: dict, field: str):
        refs.setdefault("_staged", {})[kind] = value
        linked.append({"kind": kind, "value": value, "field": field,
                       "label": st.get("label") or value, "row_no": st.get("row_no"),
                       "row_id": st.get("row_id", ""), "report_key": st.get("report_key", "")})

    for f in report["fields"]:
        if not f["master"] or data.get(f["key"]) in (None, ""):
            continue
        kind = f["master"]
        if kind in ("fy", "state", "district"):
            got = ctx.m.resolve(kind, data[f["key"]])
            refs[kind] = got or ("" if kind == "fy" else data[f["key"]])
            if kind == "fy" and not got:
                holds.append(("fy", data[f["key"]], f["key"]))
            continue
        got = ctx.m.resolve(kind, data[f["key"]])
        if got:
            refs[f"{kind}_id"] = got
            continue
        st = ctx.staged_parent(kind, data[f["key"]]) if STAGEABLE.get(kind) != entity else {}
        if st:
            _link(kind, data[f["key"]], st, f["key"])
        elif ctx.m.links.get((kind, norm(data[f["key"]]))) == IGNORE and not f["required"]:
            data.pop(f["key"], None)
        else:
            holds.append((kind, data[f["key"]], f["key"]))

    if data.get("ext_batch_id"):
        b = await _batch_by_ext(ctx, data["ext_batch_id"])
        if b:
            refs["_batch"] = b
            refs["batch_id"] = b["id"]
            refs.setdefault("center_id", b.get("center_id"))
            refs.setdefault("project_id", b.get("project_id"))
    if data.get("ext_batch_id") and not refs.get("_batch") and entity != "batch":
        st = ctx.staged_parent("batch", data["ext_batch_id"])
        if st:
            refs["_batch"] = {"id": f"staged:{norm(data['ext_batch_id'])}",
                              "name": st["data"].get("batch_name") or data["ext_batch_id"],
                              "total_beneficiaries": st["data"].get("batch_size") or 0,
                              "center_id": st["refs"].get("center_id") or "",
                              "project_id": st["refs"].get("project_id") or "",
                              "start_date": st["data"].get("start_date") or "",
                              "end_date": st["data"].get("end_date") or "", "_staged": True}
            if refs["_batch"]["center_id"]:
                refs.setdefault("center_id", refs["_batch"]["center_id"])
            if refs["_batch"]["project_id"]:
                refs.setdefault("project_id", refs["_batch"]["project_id"])
            _link("batch", data["ext_batch_id"], st, "ext_batch_id")

    if data.get("ext_candidate_id") and entity not in ("candidate",):
        c = await _candidate_by_ext(ctx, data["ext_candidate_id"], refs.get("_batch"))
        if c:
            refs["_candidate"] = c
            refs["candidate_id"] = c["id"]
            refs.setdefault("batch_id", c.get("batch_id"))
            if not refs.get("_batch") and c.get("batch_id"):
                refs["_cand_batch"] = await ctx.db.batches.find_one({"id": c["batch_id"]}, {"_id": 0})

    if data.get("ext_candidate_id") and entity == "attendance" and not refs.get("_candidate"):
        st = ctx.staged_parent("candidate", data["ext_candidate_id"])
        if st:
            refs["_candidate"] = {"id": f"staged:{norm(data['ext_candidate_id'])}",
                                  "name": st["data"].get("candidate_name") or data["ext_candidate_id"],
                                  "batch_id": "", "_staged": True}
            _link("candidate", data["ext_candidate_id"], st, "ext_candidate_id")

    if entity == "wo_target" and not refs.get("work_order_id") and _staged(refs, "work_order"):
        st = ctx.staged_parent("work_order", data.get("work_order_no"))
        for k in ("project_id", "center_id", "company_id"):
            if st.get("refs", {}).get(k):
                refs.setdefault(k, st["refs"][k])
        if st.get("refs", {}).get("fy"):
            refs.setdefault("fy", st["refs"]["fy"])
        if not data.get("target_year"):
            data["target_year"] = str(st.get("data", {}).get("fy") or "")

    if entity == "wo_target" and refs.get("work_order_id"):
        wo = await ctx.db.work_orders.find_one({"id": refs["work_order_id"]}, {"_id": 0})
        if wo:
            refs.setdefault("project_id", wo.get("project_id") or "")
            refs.setdefault("center_id", wo.get("center_id") or "")
            refs.setdefault("company_id", wo.get("company_id") or "")
            refs.setdefault("fy", wo.get("fy") or "")
            data.setdefault("target_year", str(wo.get("fy") or ""))
            refs = {k: v for k, v in refs.items() if v or k.startswith("_")}

    # ---- what already exists for this identity
    ext_key = "|".join(str(data.get(k) or "") for k in report["identity"])
    ident = await _find_identity(ctx, entity, ext_key) if ext_key.strip("|") else None
    existing, prov = None, (ident or {}).get("field_sources") or {}
    if entity == "batch":
        existing = refs.get("_batch")
    elif entity == "candidate":
        existing = await _candidate_by_ext(ctx, data.get("ext_candidate_id") or "", refs.get("_batch"))
        if existing:
            refs["candidate_id"] = existing["id"]
    elif entity in ("assessment", "certification", "placement"):
        existing = refs.get("_candidate")
    elif entity == "attendance":
        if refs.get("candidate_id") and data.get("attendance_date"):
            existing = await ctx.db.attendance.find_one(
                {"candidate_id": refs["candidate_id"], "date": data["attendance_date"]}, {"_id": 0})
    elif entity in ("milestone", "payment"):
        existing = await ctx.db.pi_recon.find_one(
            {"entity": entity, "portal": ctx.portal, "external_id": ext_key}, {"_id": 0})
    elif entity == "work_order":
        existing = await ctx.db.work_orders.find_one(
            {"wo_number": data.get("wo_number") or data.get("work_order_no")}, {"_id": 0})
        if existing:
            refs["work_order_id"] = existing["id"]
    elif entity == "bank_guarantee":
        existing = await ctx.db.bank_guarantees.find_one(
            {"bg_number": data.get("bg_number"), "is_deleted": {"$ne": True}}, {"_id": 0})
    elif entity == "target" and refs.get("project_id") and refs.get("center_id"):
        existing = await ctx.db.batch_targets.find_one(
            {"project_id": refs["project_id"], "center_id": refs["center_id"],
             "target_year": str(data.get("target_year") or "")}, {"_id": 0})
    elif entity == "wo_target" and refs.get("project_id") and refs.get("center_id"):
        doc = await ctx.db.batch_targets.find_one(
            {"project_id": refs["project_id"], "center_id": refs["center_id"],
             "target_year": str(data.get("target_year") or "")}, {"_id": 0})
        role_row = next((x for x in ((doc or {}).get("job_role_targets") or [])
                         if norm(x.get("job_role")) == norm(data.get("job_role"))), None)
        if role_row is not None:
            existing, refs["_role_row"] = doc, role_row
    elif ident:
        existing = None

    await _rules(ctx, entity, data, refs, existing, errors, holds)

    # ---- center scope — a user may never touch another center's data
    cid = refs.get("center_id") or (existing or {}).get("center_id")
    if cid and ctx.m.center_ids is not None and cid not in ctx.m.center_ids:
        errors.append("This row belongs to a training center you are not mapped to.")

    diffs = _diffs(entity, data, existing, ctx, prov) if existing else []
    if entity == "wo_target" and existing:
        cur = refs.get("_role_row") or {}
        by_wo = cur.get("by_work_order") or {}
        wo_key = (data.get("work_order_no") or "").replace(".", "_")
        prev = int((by_wo.get(wo_key) if by_wo else cur.get("count")) or 0)
        if prev != int(data.get("target_count") or 0):
            diffs = [{"field": "target_count", "db_field": "count",
                      "label": "Training Target (Beneficiaries)",
                      "existing": prev, "imported": data.get("target_count"),
                      "lower_priority": False, "source_portal": ""}]
    blocked = [d for d in diffs if d["lower_priority"]]
    note = ""

    if errors:
        status = "invalid"
    elif holds:
        status = "pending_mapping"
    elif ext_key.strip("|") and ext_key in ctx.seen:
        status = "duplicate"
    elif blocked:
        status = "conflict"
    elif existing and entity in ("attendance", "milestone", "payment"):
        status = "duplicate"
    elif existing and entity == "bank_guarantee":
        status = "duplicate"
        note = ("This Bank Guarantee is already recorded. Changes to a BG must be made in "
                "Bank Guarantee Management so its approval workflow runs.")
    elif existing and not diffs:
        status = "unchanged"
    elif existing:
        status = "update"
    else:
        status = "new"
    if ext_key.strip("|"):
        ctx.seen.setdefault(ext_key, row_no)

    return {
        "file_idx": file_idx, "row_no": row_no, "report_key": report["key"], "portal": report["portal"],
        "entity": entity, "dep_order": report["dep_order"], "ext_key": ext_key,
        "raw": raw, "data": data,
        "refs": {k: v for k, v in refs.items() if not k.startswith("_")},
        "status": status,
        "note": note,
        "errors": errors[:8],
        "unresolved": [{"kind": k, "value": v, "field": f, "label": LABELS.get(f, f),
                        "reason": ctx.m.why(k, v)} for k, v, f in dict.fromkeys(holds)],
        "linked_in_import": linked,
        "diffs": diffs,
        "existing_id": (existing or {}).get("id") or "",
        "existing_label": (existing or {}).get("name") or (existing or {}).get("wo_number")
        or (existing or {}).get("bg_number")
        or (data.get("job_role") if entity == "wo_target" and existing else "") or "",
        "decision": "pending",
    }


def financial_impact(rows: list) -> dict:
    gross = tds = net = 0.0
    for r in rows:
        if r["entity"] == "payment" and r["status"] in ("new", "update"):
            gross += float(r["data"].get("gross_amount") or r["data"].get("amount_received") or 0)
            tds += float(r["data"].get("tds_deducted") or 0)
            net += float(r["data"].get("amount_received") or 0)
        elif r["entity"] == "milestone" and r["status"] in ("new", "update"):
            gross += float(r["data"].get("claimed_amount") or 0)
    return {"gross": round(gross, 2), "tds": round(tds, 2), "net": round(net, 2)}
