"""Center Management actions: certificates, placement letters and verification, reassessment, result and attendance
imports, import history, per-project closure rules and checklist-gated batch closure. Every action re-checks the
caller's page permission and that the batch sits at one of their mapped centers."""
import asyncio
import csv
import io
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from pymongo import UpdateOne

from center_ops import DEFAULT_REQ, LOW_ATTENDANCE_PCT, _fy_of, _pct, is_closed, is_locked, is_role, to_csv, today_ist

FILE_KINDS = {"certificate": ("certification", "certificate_file", "Certificate"),
              "offer_letter": ("placement", "offer_letter_file", "Offer letter"),
              "joining_letter": ("placement", "joining_letter_file", "Joining letter")}
FILE_TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
MAX_FILE = 5 * 1024 * 1024
VERIFY_ROLES = {"admin", "manager", "senior_manager", "hr"}
RULE_ROLES = {"admin", "manager", "senior_manager"}
RESULTS = {"passed", "failed", "absent"}
VERIFY_MODES = {"phone", "visit", "document", "employer"}
ALL_LOCKS = {"basic_locked": True, "attendance_locked": True, "assessment_locked": True, "placement_locked": True}


class CertificateIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    certificate_no: str = ""
    certificate_date: str = ""


class VerifyIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    verified: bool = True
    mode: str = "phone"
    remarks: str = ""


class ReassessScheduleIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    candidate_ids: List[str] = Field(min_length=1)
    date: str
    agency: str = ""
    remarks: str = ""


class ReassessResultIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    status: str
    marks: Optional[float] = None
    remarks: str = ""


class ClosureRuleIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    min_attendance_pct: float = Field(ge=0, le=100)
    min_placement_pct: float = Field(ge=0, le=100)
    require_assessment: bool = True
    require_certification: bool = True
    required_documents: List[str] = Field(default_factory=list, max_length=20)


class CloseIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    remarks: str = ""
    override: bool = False
    override_reason: str = ""


class ReopenIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    reason: str = Field(min_length=5)


def iso_date(v: str) -> str:
    """YYYY-MM-DD, DD-MM-YYYY or DD/MM/YYYY -> ISO date, '' when blank, None when unreadable."""
    v = (v or "").strip()[:10]
    if not v:
        return ""
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def read_table(raw: bytes, filename: str) -> List[dict]:
    """CSV / XLSX -> rows keyed by lower-cased header."""
    try:
        if (filename or "").lower().endswith(".xlsx"):
            import openpyxl
            rows = list(openpyxl.load_workbook(io.BytesIO(raw), data_only=True).active.iter_rows(values_only=True))
            heads = [str(h or "").strip().lower() for h in (rows[0] if rows else [])]
            return [{heads[i]: "" if v is None else str(v).strip() for i, v in enumerate(r) if i < len(heads) and heads[i]}
                    for r in rows[1:] if any(v not in (None, "") for v in r)]
        text = raw.decode("utf-8-sig", errors="ignore")
        return [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(io.StringIO(text))]
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Could not read the file: {e}")


def pick(row: dict, *names) -> str:
    for n in names:
        if row.get(n):
            return row[n]
    return ""


def csv_response(columns: list, rows: list, name: str) -> Response:
    return Response(content=to_csv(columns, rows), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


def build(d: dict, core, router):
    db = d["db"]
    get_current_user = d["get_current_user"]

    def who(user: dict) -> dict:
        return {"by": user["id"], "by_name": user.get("name") or user.get("email") or ""}

    def now() -> str:
        return datetime.now(timezone.utc).isoformat()

    async def gate(user: dict, page: str, bid: str, write: bool = False) -> tuple:
        c = await core.ctx(user, page)
        b = await db.batches.find_one({"id": bid}, {"_id": 0})
        if not b:
            raise HTTPException(404, "Batch not found")
        if c["ids"] is not None and b.get("center_id") not in c["ids"]:
            raise HTTPException(403, "This batch belongs to a center that is not mapped to you")
        if write and not c["can"]["write"]:
            raise HTTPException(403, "Your role cannot make changes on this page")
        if write and page != "placement" and is_locked(b):
            raise HTTPException(400, "This batch is closed. Reopen it from Batch Closure to change its records.")
        return c, b

    def in_batch(bid: str, extra: Optional[dict] = None) -> dict:
        return {"is_deleted": {"$ne": True}, "$or": [{"batch_id": bid}, {"batch_ref_id": bid}], **(extra or {})}

    async def candidate(bid: str, cid: str) -> dict:
        doc = await db.candidates.find_one(in_batch(bid, {"id": cid}), {"_id": 0})
        if not doc:
            raise HTTPException(404, "Candidate not found in this batch")
        return doc

    async def derived(bid: str) -> dict:
        rows = await core.collect({"ids": None, "project_id": None, "work_order_id": None, "fy": None, "today": today_ist()},
                                  att=True, only=[bid])
        if not rows:
            raise HTTPException(404, "Batch not found")
        return rows[0]

    def file_meta(f: Optional[dict]):
        return {"name": f.get("name"), "size": f.get("size"), "uploaded_at": f.get("uploaded_at"),
                "uploaded_by_name": f.get("uploaded_by_name")} if isinstance(f, dict) else None

    async def store(upload: UploadFile, folder: str, user: dict) -> dict:
        name = upload.filename or "file"
        ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in FILE_TYPES:
            raise HTTPException(400, "Only PDF, JPG or PNG files are accepted")
        data = await upload.read()
        if not data:
            raise HTTPException(400, "The file is empty")
        if len(data) > MAX_FILE:
            raise HTTPException(413, "The file is larger than 5 MB")
        path = f"{d['storage_prefix']}/center-ops/{folder}/{uuid.uuid4()}{ext}"
        try:
            await asyncio.to_thread(d["put_object"], path, data, FILE_TYPES[ext])
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"The file could not be stored: {e}")
        return {"path": path, "name": name, "content_type": FILE_TYPES[ext], "size": len(data), "uploaded_at": now(),
                "uploaded_by": user["id"], "uploaded_by_name": user.get("name") or user.get("email") or ""}

    async def send(f: Optional[dict]) -> Response:
        if not isinstance(f, dict) or not f.get("path"):
            raise HTTPException(404, "No file has been uploaded")
        try:
            data, ctype = await asyncio.to_thread(d["get_object"], f["path"])
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"The file could not be read: {e}")
        name = (f.get("file_name") or f.get("name") or "file").replace('"', "")
        return Response(content=data, media_type=f.get("content_type") or ctype,
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    # ------------------------------------------------------------------ batch detail + roster
    @router.get("/batches/{bid}")
    async def batch_detail(bid: str, page: str = "batches", user: dict = Depends(get_current_user)):
        c, b = await gate(user, page, bid)
        row = await derived(bid)
        row.pop("low_cands", None)
        row["closure_documents"] = [{**x, "path": None} for x in row["closure_documents"]]
        history = [{k: h.get(k) for k in ("from", "to", "at", "by_user_name", "remarks")} for h in b.get("lifecycle_history") or []]
        return {"batch": row, "raw": {k: v for k, v in b.items() if k not in ("lifecycle_history", "closure_history", "closure_documents")},
                "history": history, "closure_history": b.get("closure_history") or [], "can": c["can"], "pages": c["pages"]}

    @router.get("/batches/{bid}/roster")
    async def roster(bid: str, page: str = "enrollment", user: dict = Depends(get_current_user)):
        c, b = await gate(user, page, bid)
        req = (await core.requirements([b.get("project_id")])).get(b.get("project_id")) or DEFAULT_REQ
        att = {}
        async for g in db.attendance.aggregate([{"$match": {"batch_id": bid}}, {"$group": {
                "_id": "$candidate_id", "p": {"$sum": {"$cond": [{"$eq": ["$status", "P"]}, 1, 0]}},
                "a": {"$sum": {"$cond": [{"$eq": ["$status", "A"]}, 1, 0]}}}}]):
            att[g["_id"]] = (g["p"], g["a"])
        keep = ("id", "candidate_id", "name", "mobile", "gender", "job_role", "assessment_status", "assessment_marks",
                "assessment_remarks", "certified", "certificate_no", "certificate_date", "placement_status", "employer",
                "job_location", "designation", "joining_date", "ctc", "retention_month_1", "retention_month_2",
                "retention_month_3", "remarks", "placement_verified", "placement_verified_at", "placement_verified_by_name",
                "placement_verification_mode", "placement_verification_remarks", "reassessment_status", "reassessment_date",
                "reassessment_agency", "reassessment_remarks", "assessment_attempts")
        rows = []
        async for x in db.candidates.find(in_batch(bid), {"_id": 0}).sort("name", 1):
            p, a = att.get(x["id"], (0, 0))
            pct = _pct(p, p + a)
            rows.append({**{k: x.get(k) for k in keep}, "att_present": p, "att_absent": a, "att_pct": pct,
                         "eligible": pct is None or pct >= req["min_attendance_pct"],
                         "low_attendance": pct is not None and pct < LOW_ATTENDANCE_PCT,
                         "certificate_file": file_meta(x.get("certificate_file")),
                         "offer_letter_file": file_meta(x.get("offer_letter_file")),
                         "joining_letter_file": file_meta(x.get("joining_letter_file"))})
        return {"rows": rows, "requirement": req, "can": {**c["can"], "verify": c["can"]["write"] and is_role(user, VERIFY_ROLES)}}

    # ------------------------------------------------------------------ certification
    async def set_certificate(bid: str, cand: dict, number: str, issued: str, user: dict):
        number = number.strip()
        if number:
            if cand.get("assessment_status") != "passed" and not cand.get("certified"):
                raise HTTPException(400, f"{cand.get('name')} has not passed the assessment")
            clash = await db.candidates.find_one({"certificate_no": number, "id": {"$ne": cand["id"]}, "is_deleted": {"$ne": True}}, {"_id": 0, "name": 1})
            if clash:
                raise HTTPException(409, f"Certificate number {number} is already recorded for {clash.get('name')}")
        upd = {"certificate_no": number, "certificate_date": issued if number else "", "certificate_updated_at": now(),
               "certificate_updated_by": user["id"]}
        if number:
            upd["certified"] = True
        await db.candidates.update_one({"id": cand["id"]}, {"$set": upd})

    @router.patch("/batches/{bid}/candidates/{cid}/certificate")
    async def save_certificate(bid: str, cid: str, body: CertificateIn, user: dict = Depends(get_current_user)):
        await gate(user, "certification", bid, write=True)
        issued = iso_date(body.certificate_date)
        if issued is None:
            raise HTTPException(400, "Issue date must be a valid date")
        await set_certificate(bid, await candidate(bid, cid), body.certificate_no, issued or today_ist(), user)
        await d["resync_assessment"](bid)
        return {"ok": True}

    @router.post("/batches/{bid}/certificates/generate")
    async def generate_certificates(bid: str, user: dict = Depends(get_current_user)):
        """Give an internal certificate number to every passed candidate who does not have one yet."""
        _, b = await gate(user, "certification", bid, write=True)
        fy = b.get("fy_year") or b.get("target_year") or _fy_of(b.get("start_date") or today_ist()) or _fy_of(today_ist())
        pending = await db.candidates.find(in_batch(bid, {"assessment_status": "passed", "certificate_no": {"$in": [None, ""]}}),
                                           {"_id": 0, "id": 1}).sort("name", 1).to_list(5000)
        if not pending:
            return {"generated": 0}
        last = await db.counters.find_one_and_update({"key": f"certificate_no:{fy}"}, {"$inc": {"seq": len(pending)}},
                                                     upsert=True, return_document=True)
        first, stamp, today = last["seq"] - len(pending) + 1, now(), today_ist()
        await db.candidates.bulk_write([UpdateOne({"id": x["id"]}, {"$set": {
            "certificate_no": f"CERT/{fy}/{first + i:05d}", "certificate_date": today, "certified": True,
            "certificate_updated_at": stamp, "certificate_updated_by": user["id"]}}) for i, x in enumerate(pending)])
        await d["resync_assessment"](bid)
        return {"generated": len(pending)}

    @router.post("/batches/{bid}/certificates/import")
    async def import_certificates(bid: str, file: UploadFile = File(...), user: dict = Depends(get_current_user)):
        """CSV / XLSX with columns: candidate_id, certificate_no, certificate_date."""
        await gate(user, "certification", bid, write=True)
        rows = read_table(await file.read(), file.filename)
        people = {x.get("candidate_id"): x async for x in db.candidates.find(in_batch(bid), {"_id": 0})}
        done, errors = 0, []
        for i, r in enumerate(rows, start=2):
            code, number = pick(r, "candidate_id", "candidate id"), pick(r, "certificate_no", "certificate no", "certificate number")
            issued = iso_date(pick(r, "certificate_date", "issue date", "certificate date"))
            cand = people.get(code)
            if not number:
                continue
            if not cand:
                errors.append({"row": i, "reason": f"Candidate ID {code or '(blank)'} is not in this batch"})
            elif issued is None:
                errors.append({"row": i, "reason": "Issue date is not a valid date"})
            else:
                try:
                    await set_certificate(bid, cand, number, issued or today_ist(), user)
                    done += 1
                except HTTPException as e:
                    errors.append({"row": i, "reason": e.detail})
        await d["resync_assessment"](bid)
        return {"updated": done, "errors": errors}

    @router.get("/batches/{bid}/certificates/template.csv")
    async def certificate_template(bid: str, user: dict = Depends(get_current_user)):
        await gate(user, "certification", bid)
        rows = [{"candidate_id": x.get("candidate_id"), "name": x.get("name"), "certificate_no": x.get("certificate_no") or "",
                 "certificate_date": x.get("certificate_date") or ""}
                async for x in db.candidates.find(in_batch(bid, {"assessment_status": "passed"}), {"_id": 0}).sort("name", 1)]
        cols = [{"key": k, "label": k, "type": "text"} for k in ("candidate_id", "name", "certificate_no", "certificate_date")]
        return csv_response(cols, rows, "certificate_numbers.csv")

    # ------------------------------------------------------------------ candidate files (certificate, offer / joining letter)
    @router.post("/batches/{bid}/candidates/{cid}/files/{kind}")
    async def upload_file(bid: str, cid: str, kind: str, file: UploadFile = File(...), user: dict = Depends(get_current_user)):
        if kind not in FILE_KINDS:
            raise HTTPException(404, "Unknown document")
        page, field, label = FILE_KINDS[kind]
        await gate(user, page, bid, write=True)
        cand = await candidate(bid, cid)
        if kind == "certificate" and not cand.get("certificate_no"):
            raise HTTPException(400, "Record the certificate number before uploading the certificate")
        if kind != "certificate" and cand.get("placement_status") != "placed":
            raise HTTPException(400, f"{label} can be uploaded only for a placed candidate")
        meta = await store(file, f"{kind}/{bid}", user)
        await db.candidates.update_one({"id": cid}, {"$set": {field: meta}})
        return {"file": file_meta(meta)}

    @router.get("/batches/{bid}/candidates/{cid}/files/{kind}")
    async def download_file(bid: str, cid: str, kind: str, user: dict = Depends(get_current_user)):
        if kind not in FILE_KINDS:
            raise HTTPException(404, "Unknown document")
        await gate(user, FILE_KINDS[kind][0], bid)
        return await send((await candidate(bid, cid)).get(FILE_KINDS[kind][1]))

    @router.delete("/batches/{bid}/candidates/{cid}/files/{kind}")
    async def remove_file(bid: str, cid: str, kind: str, user: dict = Depends(get_current_user)):
        if kind not in FILE_KINDS:
            raise HTTPException(404, "Unknown document")
        await gate(user, FILE_KINDS[kind][0], bid, write=True)
        cand = await candidate(bid, cid)
        if kind != "certificate" and cand.get("placement_verified"):
            raise HTTPException(400, "This placement is verified. Remove the verification before removing its letters")
        await db.candidates.update_one({"id": cid}, {"$unset": {FILE_KINDS[kind][1]: ""}})
        return {"ok": True}

    # ------------------------------------------------------------------ placement verification
    @router.post("/batches/{bid}/candidates/{cid}/placement-verification")
    async def verify_placement(bid: str, cid: str, body: VerifyIn, user: dict = Depends(get_current_user)):
        await gate(user, "placement", bid, write=True)
        if not is_role(user, VERIFY_ROLES):
            raise HTTPException(403, "Placements are verified by HR or a manager, not by the center that recorded them")
        cand = await candidate(bid, cid)
        if body.verified:
            if cand.get("placement_status") != "placed":
                raise HTTPException(400, "Only a placed candidate can be verified")
            if body.mode not in VERIFY_MODES:
                raise HTTPException(400, "Choose how the placement was verified")
            missing = [lab for k, (_, field, lab) in FILE_KINDS.items() if k != "certificate" and not isinstance(cand.get(field), dict)]
            if missing:
                raise HTTPException(400, f"Upload the {' and '.join(m.lower() for m in missing)} before verifying")
            if not (cand.get("employer") or "").strip() or not cand.get("joining_date"):
                raise HTTPException(400, "Employer and joining date are required before verifying")
        upd = {"placement_verified": body.verified, "placement_verified_at": now() if body.verified else None,
               "placement_verified_by": user["id"] if body.verified else None,
               "placement_verified_by_name": who(user)["by_name"] if body.verified else None,
               "placement_verification_mode": body.mode if body.verified else None,
               "placement_verification_remarks": body.remarks.strip()}
        await db.candidates.update_one({"id": cid}, {"$set": upd})
        return {"ok": True}

    # ------------------------------------------------------------------ reassessment
    @router.post("/batches/{bid}/reassessment/schedule")
    async def schedule_reassessment(bid: str, body: ReassessScheduleIn, user: dict = Depends(get_current_user)):
        await gate(user, "assessment", bid, write=True)
        when = iso_date(body.date)
        if not when:
            raise HTTPException(400, "Reassessment date is required")
        res = await db.candidates.update_many(
            in_batch(bid, {"id": {"$in": body.candidate_ids}, "assessment_status": {"$in": ["failed", "absent"]}}),
            {"$set": {"reassessment_status": "scheduled", "reassessment_date": when, "reassessment_agency": body.agency.strip(),
                      "reassessment_remarks": body.remarks.strip(), "reassessment_scheduled_by": user["id"], "reassessment_scheduled_at": now()}})
        if not res.matched_count:
            raise HTTPException(400, "Only candidates who failed or were absent can be scheduled for reassessment")
        return {"scheduled": res.matched_count}

    @router.post("/batches/{bid}/candidates/{cid}/reassessment/result")
    async def reassessment_result(bid: str, cid: str, body: ReassessResultIn, user: dict = Depends(get_current_user)):
        await gate(user, "assessment", bid, write=True)
        if body.status not in RESULTS:
            raise HTTPException(400, "Result must be passed, failed or absent")
        cand = await candidate(bid, cid)
        if cand.get("reassessment_status") != "scheduled":
            raise HTTPException(400, "Schedule the reassessment before recording its result")
        previous = {"attempt": len(cand.get("assessment_attempts") or []) + 1, "status": cand.get("assessment_status"),
                    "marks": cand.get("assessment_marks"), "recorded_at": cand.get("assessment_updated_at"), "archived_at": now()}
        upd = {"assessment_status": body.status, "certified": body.status == "passed", "assessment_updated_at": now(),
               "assessment_marks": body.marks, "assessment_remarks": body.remarks.strip(), "reassessment_status": "completed",
               "reassessment_completed_at": now(), "reassessment_completed_by": user["id"]}
        await db.candidates.update_one({"id": cid}, {"$set": upd, "$push": {"assessment_attempts": previous}})
        await d["resync_assessment"](bid)
        return {"ok": True}

    @router.post("/batches/{bid}/candidates/{cid}/reassessment/cancel")
    async def cancel_reassessment(bid: str, cid: str, user: dict = Depends(get_current_user)):
        await gate(user, "assessment", bid, write=True)
        res = await db.candidates.update_one(in_batch(bid, {"id": cid, "reassessment_status": "scheduled"}),
                                             {"$set": {"reassessment_status": "", "reassessment_date": ""}})
        if not res.matched_count:
            raise HTTPException(400, "No reassessment is scheduled for this candidate")
        return {"ok": True}

    # ------------------------------------------------------------------ result upload
    @router.post("/batches/{bid}/assessment/results-upload")
    async def upload_results(bid: str, file: UploadFile = File(...), user: dict = Depends(get_current_user)):
        """CSV / XLSX with columns: candidate_id, result (passed / failed / absent), marks, remarks."""
        await gate(user, "assessment", bid, write=True)
        rows = read_table(await file.read(), file.filename)
        people = {x.get("candidate_id"): x async for x in db.candidates.find(in_batch(bid), {"_id": 0, "id": 1, "candidate_id": 1})}
        ops, errors, stamp = [], [], now()
        for i, r in enumerate(rows, start=2):
            code, result = pick(r, "candidate_id", "candidate id"), pick(r, "result", "status").lower()
            result = {"pass": "passed", "fail": "failed"}.get(result, result)
            if not result:
                continue
            marks = pick(r, "marks", "score")
            if code not in people:
                errors.append({"row": i, "reason": f"Candidate ID {code or '(blank)'} is not in this batch"})
            elif result not in RESULTS:
                errors.append({"row": i, "reason": f"Result '{result}' must be passed, failed or absent"})
            elif marks and not marks.replace(".", "", 1).isdigit():
                errors.append({"row": i, "reason": f"Marks '{marks}' is not a number"})
            else:
                upd = {"assessment_status": result, "certified": result == "passed", "assessment_updated_at": stamp}
                if marks:
                    upd["assessment_marks"] = float(marks)
                if pick(r, "remarks"):
                    upd["assessment_remarks"] = pick(r, "remarks")
                ops.append(UpdateOne({"id": people[code]["id"]}, {"$set": upd}))
        if ops:
            await db.candidates.bulk_write(ops, ordered=False)
            await d["resync_assessment"](bid)
        return {"updated": len(ops), "errors": errors}

    @router.get("/batches/{bid}/assessment/results-template.csv")
    async def results_template(bid: str, user: dict = Depends(get_current_user)):
        await gate(user, "assessment", bid)
        rows = [{"candidate_id": x.get("candidate_id"), "name": x.get("name"), "result": x.get("assessment_status") or "",
                 "marks": x.get("assessment_marks") if x.get("assessment_marks") is not None else "", "remarks": ""}
                async for x in db.candidates.find(in_batch(bid), {"_id": 0}).sort("name", 1)]
        cols = [{"key": k, "label": k, "type": "text"} for k in ("candidate_id", "name", "result", "marks", "remarks")]
        return csv_response(cols, rows, "assessment_results.csv")

    # ------------------------------------------------------------------ attendance import
    @router.post("/batches/{bid}/attendance/import")
    async def import_attendance(bid: str, file: UploadFile = File(...), user: dict = Depends(get_current_user)):
        """Same layout as the attendance export: Candidate ID, Name, Mobile, then one column per date holding P / A / H."""
        _, b = await gate(user, "attendance", bid, write=True)
        rows = read_table(await file.read(), file.filename)
        people = {x.get("candidate_id"): x["id"] async for x in db.candidates.find(in_batch(bid), {"_id": 0, "id": 1, "candidate_id": 1})}
        start, end, today = b.get("start_date") or "", b.get("end_date") or "", today_ist()
        ops, errors, stamp, bad_dates = [], [], now(), set()
        for i, r in enumerate(rows, start=2):
            code = pick(r, "candidate id", "candidate_id")
            if code not in people:
                errors.append({"row": i, "reason": f"Candidate ID {code or '(blank)'} is not in this batch"})
                continue
            for head, val in r.items():
                day, val = iso_date(head) if head[:1].isdigit() else None, val.upper()
                if not day or not val:
                    continue
                if val not in ("P", "A", "H"):
                    errors.append({"row": i, "reason": f"{day}: '{val}' must be P, A or H"})
                elif (start and day < start) or (end and day > end) or day > today:
                    bad_dates.add(day)
                else:
                    ops.append(UpdateOne({"batch_id": bid, "candidate_id": people[code], "date": day},
                                         {"$set": {"status": val, "marked_by": user["id"], "marked_at": stamp},
                                          "$setOnInsert": {"id": str(uuid.uuid4()), "created_at": stamp}}, upsert=True))
        for day in sorted(bad_dates):
            errors.append({"row": 1, "reason": f"{day} is outside the batch dates or in the future — column skipped"})
        if ops:
            await db.attendance.bulk_write(ops, ordered=False)
        return {"saved": len(ops), "errors": errors}

    # ------------------------------------------------------------------ enrollment import history
    async def import_log(user: dict, iid: str) -> dict:
        c = await core.ctx(user, "enrollment")
        log = await db.candidate_import_logs.find_one({"id": iid}, {"_id": 0})
        if not log or (c["ids"] is not None and log.get("center_id") not in c["ids"]):
            raise HTTPException(404, "Import not found")
        return log

    @router.get("/imports/{iid}")
    async def import_detail(iid: str, user: dict = Depends(get_current_user)):
        log = await import_log(user, iid)
        batch = await db.batches.find_one({"id": log["batch_id"]}, {"_id": 0, "name": 1})
        return {**log, "batch": (batch or {}).get("name") or "—"}

    @router.get("/imports/{iid}/rejected.csv")
    async def import_rejected(iid: str, user: dict = Depends(get_current_user)):
        log = await import_log(user, iid)
        cols = [{"key": k, "label": lab, "type": "text"} for k, lab in (("row", "Row"), ("name", "Name"), ("mobile", "Mobile"),
                                                                       ("aadhaar", "Aadhaar"), ("reason", "Reason"))]
        return csv_response(cols, log.get("errors") or [], "rejected_rows.csv")

    # ------------------------------------------------------------------ closure rules (per project)
    async def project_scope(user: dict, project_id: str, write: bool):
        c = await core.ctx(user, "closure")
        if not await db.projects.find_one({"id": project_id}, {"_id": 0, "id": 1}):
            raise HTTPException(404, "Project not found")
        if c["ids"] is not None and not await db.batches.find_one({"project_id": project_id, "center_id": {"$in": sorted(c["ids"])}}, {"_id": 0, "id": 1}):
            raise HTTPException(403, "This project has no batch at your centers")
        if write and not is_role(user, RULE_ROLES):
            raise HTTPException(403, "Closure rules are set by an administrator or manager")

    @router.get("/closure-requirements/{project_id}")
    async def get_rule(project_id: str, user: dict = Depends(get_current_user)):
        await project_scope(user, project_id, write=False)
        saved = (await core.requirements([project_id])).get(project_id)
        return {"project_id": project_id, **(saved or DEFAULT_REQ), "is_default": saved is None, "can_edit": is_role(user, RULE_ROLES)}

    @router.put("/closure-requirements/{project_id}")
    async def save_rule(project_id: str, body: ClosureRuleIn, user: dict = Depends(get_current_user)):
        await project_scope(user, project_id, write=True)
        docs = list(dict.fromkeys(x.strip() for x in body.required_documents if x.strip()))
        rule = {**body.model_dump(), "required_documents": docs}
        await db.closure_requirements.update_one({"project_id": project_id}, {
            "$set": {**rule, "updated_at": now(), "updated_by": user["id"], "updated_by_name": who(user)["by_name"]},
            "$setOnInsert": {"id": str(uuid.uuid4()), "project_id": project_id, "created_at": now()}}, upsert=True)
        return {"project_id": project_id, **rule, "is_default": False}

    # ------------------------------------------------------------------ closure documents
    @router.post("/batches/{bid}/closure-documents")
    async def add_closure_document(bid: str, name: str = Form(...), file: UploadFile = File(...), user: dict = Depends(get_current_user)):
        c, b = await gate(user, "closure", bid)
        if not (c["can"]["write"] or is_role(user, {"center_manager", "hr"})):
            raise HTTPException(403, "Your role cannot upload closure documents")
        if is_closed(b):
            raise HTTPException(400, "This batch is closed")
        name = name.strip()
        if not name:
            raise HTTPException(400, "Document name is required")
        stored = await store(file, f"closure/{bid}", user)
        meta = {**stored, "id": str(uuid.uuid4()), "file_name": stored["name"], "name": name}
        await db.batches.update_one({"id": bid}, {"$pull": {"closure_documents": {"name": name}}})
        await db.batches.update_one({"id": bid}, {"$push": {"closure_documents": meta}})
        return {"ok": True}

    @router.get("/batches/{bid}/closure-documents/{doc_id}")
    async def get_closure_document(bid: str, doc_id: str, user: dict = Depends(get_current_user)):
        _, b = await gate(user, "closure", bid)
        return await send(next((x for x in b.get("closure_documents") or [] if x.get("id") == doc_id), None))

    @router.delete("/batches/{bid}/closure-documents/{doc_id}")
    async def remove_closure_document(bid: str, doc_id: str, user: dict = Depends(get_current_user)):
        c, b = await gate(user, "closure", bid)
        if not (c["can"]["write"] or is_role(user, {"center_manager", "hr"})):
            raise HTTPException(403, "Your role cannot remove closure documents")
        if is_closed(b):
            raise HTTPException(400, "This batch is closed")
        await db.batches.update_one({"id": bid}, {"$pull": {"closure_documents": {"id": doc_id}}})
        return {"ok": True}

    # ------------------------------------------------------------------ closure approval
    async def close(bid: str, user: dict, remarks: str = "", override: bool = False, override_reason: str = "") -> dict:
        """Close a batch: every closure check must pass, or an administrator overrides with a reason."""
        row = await derived(bid)
        if row["status"] == "Closed":
            raise HTTPException(400, "This batch is already closed")
        failed = [x for x in row["checks"] if not x["ok"]]
        reason = (override_reason or "").strip()
        if failed:
            pending = "; ".join(f"{x['label']} ({x['note']})" for x in failed)
            if not override:
                raise HTTPException(400, f"The closure checklist is not complete — {pending}. Complete these in Batch Closure, "
                                         "or ask an administrator to override.")
            if not is_role(user, {"admin"}):
                raise HTTPException(403, "Only an administrator can close a batch with an incomplete checklist")
            if len(reason) < 10:
                raise HTTPException(400, "Give a reason of at least 10 characters for the override")
        stamp = now()
        approval = {"status": "approved", **who(user), "at": stamp, "remarks": (remarks or "").strip(), "override": bool(failed),
                    "override_reason": reason if failed else "", "failed_checks": [x["label"] for x in failed],
                    "checks": row["checks"], "requirement": row["requirement"]}
        note = f"Closed with admin override: {reason}" if failed else "Closed after the closure checklist was completed"
        await db.batches.update_one({"id": bid}, {
            "$set": {"closed": True, "lifecycle_status": "Closed", **ALL_LOCKS, "closure_approval": approval, "updated_at": stamp},
            "$push": {"lifecycle_history": {"from": row["lifecycle"] or None, "to": "Closed", "at": stamp, "by_user_id": user["id"],
                                            "by_user_name": approval["by_name"], "remarks": note},
                      "closure_history": {"action": "closed", **who(user), "at": stamp, "override": bool(failed),
                                          "reason": reason if failed else approval["remarks"], "failed_checks": approval["failed_checks"]}}})
        return approval

    async def reopen(bid: str, user: dict, reason: str) -> None:
        b = await db.batches.find_one({"id": bid}, {"_id": 0, "closed": 1, "lifecycle_status": 1})
        if not b:
            raise HTTPException(404, "Batch not found")
        if not is_closed(b):
            raise HTTPException(400, "This batch is not closed")
        stamp = now()
        await db.batches.update_one({"id": bid}, {
            "$set": {"closed": False, "lifecycle_status": "Training Completed", "basic_locked": True, "attendance_locked": True,
                     "assessment_locked": False, "placement_locked": False, "closure_approval.status": "reopened", "updated_at": stamp},
            "$push": {"lifecycle_history": {"from": "Closed", "to": "Training Completed", "at": stamp, "by_user_id": user["id"],
                                            "by_user_name": who(user)["by_name"], "remarks": f"Reopened: {reason}"},
                      "closure_history": {"action": "reopened", **who(user), "at": stamp, "reason": reason}}})

    @router.post("/batches/{bid}/close")
    async def close_endpoint(bid: str, body: CloseIn, user: dict = Depends(get_current_user)):
        c, _ = await gate(user, "closure", bid)
        if not c["can"]["approve"]:
            raise HTTPException(403, "Your role cannot approve batch closure")
        return await close(bid, user, body.remarks, body.override, body.override_reason)

    @router.post("/batches/{bid}/reopen")
    async def reopen_endpoint(bid: str, body: ReopenIn, user: dict = Depends(get_current_user)):
        await gate(user, "closure", bid)
        if not is_role(user, {"admin"}):
            raise HTTPException(403, "Only an administrator can reopen a closed batch")
        await reopen(bid, user, body.reason.strip())
        return {"ok": True}

    return {"close": close, "reopen": reopen}
