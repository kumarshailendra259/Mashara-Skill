"""The import job: read the files, recognise them, map the columns, validate every row
and — only after approval — commit. Long steps run in the background with live progress,
so a 50 000-row workbook never blocks the application.
"""
import asyncio
import hashlib
import logging
import uuid
from datetime import datetime, timedelta, timezone

from fastapi.concurrency import run_in_threadpool

from . import catalog, commit, mapping, masters as masters_mod, parsing, validate

log = logging.getLogger("portal_import")
CHUNK = 500
RAW_TTL_HOURS = 72
JOB_TTL_DAYS = 120

EMPTY = {"files": 0, "rows": 0, "new": 0, "update": 0, "unchanged": 0, "duplicate": 0,
         "conflict": 0, "invalid": 0, "pending_mapping": 0, "created": 0, "updated": 0,
         "skipped": 0, "failed": 0, "reconciled": 0, "linked": 0}


def auto_saveable(settings: dict, report_keys) -> set:
    """Reports this company saves without waiting for somebody to approve the preview.

    Automatic mode (the default) covers every operational report; money reports always
    keep their approval step. Review mode saves nothing until a person approves.
    """
    keys = set(report_keys)
    if (settings.get("import_mode") or "auto") != "auto":
        return keys & set(settings.get("auto_approve_reports") or [])
    risky = catalog.FINANCIAL_ENTITIES | {"bank_guarantee"}
    return {k for k in keys if catalog.BY_KEY[k]["entity"] not in risky}


async def auto_commit_cleared(db, deps, user: dict, job_ids):
    """In Automatic mode, rows freed by a mapping correction are saved straight away."""
    for jid in set(job_ids or []):
        job = await db.pi_jobs.find_one({"id": jid}, {"_id": 0})
        if not job or job.get("status") not in ("preview", "needs_mapping", "partial"):
            continue
        settings = await db.pi_settings.find_one({"company_id": job.get("company_id")},
                                                 {"_id": 0}) or {}
        keys = auto_saveable(settings, [f["report_key"] for f in job.get("files") or []
                                        if f.get("report_key") in catalog.BY_KEY])
        if not keys:
            continue
        if await db.pi_rows.count_documents({"job_id": jid, "decision": "pending",
                                             "status": {"$in": ["new", "update"]},
                                             "report_key": {"$in": sorted(keys)}}):
            await run_commit(db, deps, user, jid, report_keys=sorted(keys), all_valid=True,
                             auto=True)


def _scope(job: dict) -> list:
    """Companies this job's values may resolve against (empty = every company)."""
    if "scope_company_ids" in job:
        return list(job.get("scope_company_ids") or [])
    return [job["company_id"]] if job.get("company_id") else []


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return str(uuid.uuid4())


def _missing_required(rep: dict, headers: list, cols: list) -> tuple:
    """Required fields still unmapped, allowing for an attendance grid with one column per date."""
    miss = mapping.blocking(cols)
    wide = []
    if rep and rep["entity"] == "attendance":
        used = set(mapping.applied(cols).values())
        wide = parsing.wide_date_columns(headers, used)
        if wide:
            miss = [m for m in miss if m not in ("Attendance Date", "Attendance Status")]
    return miss, [d for _, d in wide]


async def ensure_indexes(db):
    await db.pi_jobs.create_index([("company_id", 1), ("created_at", -1)])
    await db.pi_jobs.create_index("status")
    await db.pi_rows.create_index([("job_id", 1), ("status", 1)])
    await db.pi_rows.create_index([("job_id", 1), ("row_no", 1)])
    await db.pi_rows.create_index("id", unique=True)
    await db.pi_rows.create_index([("job_id", 1), ("decision", 1)])
    await db.pi_raw.create_index([("job_id", 1), ("file_idx", 1), ("chunk", 1)])
    await db.pi_raw.create_index("expire_at", expireAfterSeconds=0)
    await db.pi_identity.create_index([("entity", 1), ("portal", 1), ("external_id", 1)], unique=True)
    await db.pi_identity.create_index([("company_id", 1), ("entity", 1)])
    await db.pi_profiles.create_index([("company_id", 1), ("portal", 1), ("report_key", 1)])
    await db.pi_profiles.create_index("format_version")
    await db.pi_master_links.create_index([("company_id", 1), ("kind", 1), ("portal", 1),
                                           ("source_norm", 1)], unique=True)
    await db.pi_recon.create_index([("entity", 1), ("portal", 1), ("external_id", 1)], unique=True)
    await db.pi_recon.create_index([("company_id", 1), ("status", 1)])


async def set_progress(db, job_id: str, stage: str, message: str, done: int = 0, total: int = 0):
    await db.pi_jobs.update_one({"id": job_id}, {"$set": {"progress": {
        "stage": stage, "message": message, "done": done, "total": total,
        "pct": round(done * 100 / total) if total else (100 if stage == "done" else 0)}}})


# ------------------------------------------------------------------ 1. upload + recognise
async def ingest_upload(db, user: dict, job: dict, uploads: list, portal_hint: str = "") -> dict:
    """uploads = [(filename, bytes)]. Expands ZIPs, reads every worksheet and records
    what each one looks like. Nothing is validated yet."""
    profiles = await db.pi_profiles.find(
        {"company_id": {"$in": [job.get("company_id"), ""]}}, {"_id": 0}).to_list(500)
    files, errors = list(job.get("files") or []), []
    expire = datetime.now(timezone.utc) + timedelta(hours=RAW_TTL_HOURS)
    for filename, data in uploads:
        try:
            members = parsing.expand(filename, data)
        except parsing.BadFile as e:
            errors.append(str(e))
            continue
        for mname, mdata in members:
            stamp = await run_in_threadpool(parsing.template_stamp, mname, mdata)
            try:
                sheets = await run_in_threadpool(parsing.tables, mname, mdata)
            except parsing.BadFile as e:
                errors.append(str(e))
                continue
            picks = parsing.pick_sheet(mname, sheets, portal_hint, profiles)
            if stamp.get("report key") in catalog.BY_KEY and picks:
                key = stamp["report key"]
                all_picks = picks
                data_sheet = next((p for p in picks if p["name"] == parsing.DATA_SHEET), picks[0])
                data_sheet = dict(data_sheet,
                                  rows=parsing.drop_example_row(key, data_sheet["headers"],
                                                                data_sheet["rows"]))
                picks = [dict(data_sheet, detection={
                    "report_key": key, "portal": catalog.BY_KEY[key]["portal"], "confidence": 1.0,
                    "reason": f"Mashara standard template {stamp.get('template id', '')}".strip(),
                    "alternatives": [], "profile_id": None, "mode": "template"})]
                companion = catalog.COMPANION.get(key)
                if companion:
                    extra = next((p for p in all_picks if p["name"] == companion[1]), None)
                    if extra and extra["rows"]:
                        ckey = companion[0]
                        picks.append(dict(
                            extra, rows=parsing.drop_example_row(ckey, extra["headers"],
                                                                 extra["rows"]),
                            detection={"report_key": ckey,
                                       "portal": catalog.BY_KEY[ckey]["portal"], "confidence": 1.0,
                                       "reason": f"Mashara standard template · {companion[1]} sheet",
                                       "alternatives": [], "profile_id": None, "mode": "template"}))
            for p in picks:
                if not p["rows"]:
                    continue
                idx = len(files)
                det = p["detection"]
                rep = catalog.BY_KEY.get(det["report_key"])
                saved = {}
                prof_id = det.get("profile_id")
                if rep:
                    prof = next((x for x in profiles if x["id"] == prof_id), None) if prof_id else \
                        next((x for x in profiles
                              if x["report_key"] == rep["key"]
                              and x.get("format_version") == mapping.signature(p["headers"])), None)
                    if prof:
                        saved = prof.get("map") or {}
                        prof_id = prof["id"]
                samples = {i: [r[i] if i < len(r) else "" for r in p["rows"][:12]]
                           for i in range(len(p["headers"]))}
                cols = mapping.suggest(p["headers"], rep["key"], samples, saved) if rep else []
                miss, wide_dates = _missing_required(rep, p["headers"], cols)
                files.append({
                    "idx": idx, "filename": mname, "source_file": filename if filename != mname else "",
                    "sheet": p["name"], "size": len(mdata),
                    "sha256": hashlib.sha256(mdata).hexdigest(),
                    "headers": p["headers"], "n_rows": len(p["rows"]),
                    "dropped_columns": p.get("dropped_columns") or [],
                    "blanked_values": p.get("blanked_values") or 0,
                    "portal": det["portal"], "report_key": det["report_key"],
                    "report_label": rep["label"] if rep else "",
                    "module": catalog.MODULES.get(rep["entity"], "") if rep else "",
                    "entity": rep["entity"] if rep else "",
                    "dep_order": rep["dep_order"] if rep else 999,
                    "mode": det["mode"], "detection": det, "profile_id": prof_id,
                    "format_version": mapping.signature(p["headers"]),
                    "mapping": cols,
                    "missing_required": miss if rep else ["Report type"],
                    "wide_dates": wide_dates,
                    "unused_columns": mapping.unused_columns(p["headers"], cols) if rep else p["headers"],
                    "state": "ready" if (rep and not miss and det["confidence"] >= 0.6)
                             else "needs_mapping",
                })
                docs = [{"job_id": job["id"], "file_idx": idx, "chunk": c // CHUNK,
                         "rows": p["rows"][c:c + CHUNK], "expire_at": expire}
                        for c in range(0, len(p["rows"]), CHUNK)]
                if docs:
                    await db.pi_raw.insert_many(docs)
    dup_hashes = {}
    for f in files:
        dup_hashes.setdefault(f["sha256"], []).append(f["idx"])
    prior = {}
    async for d in db.pi_jobs.find({"company_id": job.get("company_id"), "id": {"$ne": job["id"]},
                                    "status": {"$in": ["committed", "partial"]}},
                                   {"_id": 0, "id": 1, "files.sha256": 1, "created_at": 1}):
        for pf in d.get("files") or []:
            prior.setdefault(pf.get("sha256"), d["id"])
    for f in files:
        if prior.get(f["sha256"]):
            f["seen_before_job"] = prior[f["sha256"]]
    await db.pi_jobs.update_one({"id": job["id"]}, {"$set": {
        "files": files, "errors": errors,
        "counters.files": len(files), "counters.rows": sum(f["n_rows"] for f in files),
        "status": "needs_mapping" if any(f["state"] == "needs_mapping" for f in files) else "ready",
        "updated_at": now_iso()}})
    return await db.pi_jobs.find_one({"id": job["id"]}, {"_id": 0})


async def remap_file(db, job: dict, file_idx: int, report_key: str = "", overrides: dict = None):
    """An administrator confirms the report type and/or individual columns."""
    f = next(x for x in job["files"] if x["idx"] == file_idx)
    key = report_key or f["report_key"]
    if key not in catalog.BY_KEY:
        raise ValueError("Choose which report this sheet holds.")
    rep = catalog.BY_KEY[key]
    rows = await _raw_rows(db, job["id"], file_idx, limit=12)
    samples = {i: [r[i] if i < len(r) else "" for r in rows] for i in range(len(f["headers"]))}
    prof = await db.pi_profiles.find_one(
        {"company_id": {"$in": [job.get("company_id"), ""]}, "report_key": key,
         "format_version": f["format_version"]}, {"_id": 0})
    cols = mapping.suggest(f["headers"], key, samples, (prof or {}).get("map") or {}, overrides or {})
    miss, wide_dates = _missing_required(rep, f["headers"], cols)
    upd = {
        "report_key": key, "portal": rep["portal"], "report_label": rep["label"],
        "entity": rep["entity"], "dep_order": rep["dep_order"],
        "module": catalog.MODULES.get(rep["entity"], ""), "mapping": cols,
        "missing_required": miss, "wide_dates": wide_dates,
        "unused_columns": mapping.unused_columns(f["headers"], cols),
        "state": "ready" if not miss else "needs_mapping",
        "mode": "manual", "profile_id": (prof or {}).get("id"),
    }
    await db.pi_jobs.update_one({"id": job["id"], "files.idx": file_idx},
                                {"$set": {f"files.$.{k}": v for k, v in upd.items()}})
    fresh = await db.pi_jobs.find_one({"id": job["id"]}, {"_id": 0})
    await db.pi_jobs.update_one({"id": job["id"]}, {"$set": {
        "status": "needs_mapping" if any(x["state"] == "needs_mapping" for x in fresh["files"])
        else "ready"}})
    return await db.pi_jobs.find_one({"id": job["id"]}, {"_id": 0})


async def _raw_rows(db, job_id: str, file_idx: int, limit: int = 0) -> list:
    out = []
    async for d in db.pi_raw.find({"job_id": job_id, "file_idx": file_idx}).sort("chunk", 1):
        out.extend(d["rows"])
        if limit and len(out) >= limit:
            return out[:limit]
    return out


# ------------------------------------------------------------------ 2. validate (background)
async def analyze(db, deps, user: dict, job_id: str):
    job = await db.pi_jobs.find_one({"id": job_id}, {"_id": 0})
    if not job:
        return
    try:
        await db.pi_jobs.update_one({"id": job_id}, {"$set": {"status": "validating"}})
        await db.pi_rows.delete_many({"job_id": job_id, "decision": {"$in": ["pending", "rejected"]}})
        settings = await db.pi_settings.find_one({"company_id": job.get("company_id")}, {"_id": 0}) or {}
        comp = _scope(job)
        m = masters_mod.Masters(db, comp, deps["scoped_center_ids"](user), deps["fy_values"]())
        staged: dict = {}
        counters = dict(EMPTY)
        counters["files"] = len(job["files"])
        ready = sorted([f for f in job["files"] if f["state"] == "ready"],
                       key=lambda f: (f["dep_order"], f["idx"]))
        total = sum(f["n_rows"] for f in ready) or 1
        done = 0
        loaded_portal = None
        for f in ready:
            rep = catalog.BY_KEY[f["report_key"]]
            if loaded_portal != rep["portal"]:
                await m.load(rep["portal"])
                loaded_portal = rep["portal"]
            ctx = validate.Context(db, m, user, settings, rep["portal"], staged=staged,
                                   job_id=job_id)
            cols = mapping.applied(f["mapping"])
            raw_rows = await _raw_rows(db, job_id, f["idx"])
            wide = parsing.wide_date_columns(f["headers"], set(cols.values())) \
                if rep["entity"] == "attendance" and "attendance_date" not in cols else []
            pending_rows = []
            for n, r in enumerate(raw_rows, start=1):
                base_raw = {f["headers"][i]: (r[i] if i < len(r) else "")
                            for i in range(len(f["headers"]))}
                variants = []
                if wide:
                    for col, day in wide:
                        mark = str(r[col] if col < len(r) else "").strip()
                        if mark:
                            variants.append(({k: (r[i] if i < len(r) else "")
                                              for k, i in cols.items()}
                                             | {"attendance_date": day, "attendance_status": mark}))
                else:
                    variants.append({k: (r[i] if i < len(r) else "") for k, i in cols.items()})
                for v in variants:
                    row = await validate.validate_row(ctx, rep, base_raw, v, n, f["idx"])
                    row.update(id=new_id(), job_id=job_id, company_id=job.get("company_id"),
                               created_at=now_iso())
                    validate.stage_row(staged, job_id, row)
                    pending_rows.append(row)
                    counters[row["status"]] = counters.get(row["status"], 0) + 1
                    counters["rows"] += 1
                    if row.get("linked_in_import"):
                        counters["linked"] = counters.get("linked", 0) + 1
                if len(pending_rows) >= CHUNK:
                    await db.pi_rows.insert_many(pending_rows)
                    pending_rows = []
                done += 1
                if done % 200 == 0:
                    await set_progress(db, job_id, "validating",
                                       f"Checking {f['filename']} · {f['report_label']}", done, total)
                    await asyncio.sleep(0)
            if pending_rows:
                await db.pi_rows.insert_many(pending_rows)
        impact = validate.financial_impact(
            await db.pi_rows.find({"job_id": job_id}, {"_id": 0, "entity": 1, "status": 1,
                                                       "data": 1}).to_list(50000))
        auto_keys = auto_saveable(settings, [f["report_key"] for f in ready])
        await db.pi_jobs.update_one({"id": job_id}, {"$set": {
            "status": "preview", "counters": counters, "financial_impact": impact,
            "auto_approve_candidates": sorted(auto_keys), "validated_at": now_iso()}})
        await set_progress(db, job_id, "done", "Ready for review", total, total)
        if auto_keys and (counters.get("new") or counters.get("update")):
            await run_commit(db, deps, user, job_id, report_keys=sorted(auto_keys),
                             all_valid=True, auto=True)
    except Exception as e:  # noqa: BLE001
        log.exception("import analyze failed")
        await db.pi_jobs.update_one({"id": job_id}, {"$set": {
            "status": "failed", "progress": {"stage": "failed", "message": str(e)[:300],
                                             "done": 0, "total": 0, "pct": 0}}})


# ------------------------------------------------------------------ 3. commit (background)
async def run_commit(db, deps, user: dict, job_id: str, row_ids=None, statuses=None,
                     all_valid: bool = False, report_keys=None, auto: bool = False):
    job = await db.pi_jobs.find_one({"id": job_id}, {"_id": 0})
    if not job:
        return
    try:
        await db.pi_jobs.update_one({"id": job_id}, {"$set": {"status": "committing"}})
        counters = dict.fromkeys(("created", "updated", "skipped", "failed", "reconciled"), 0)
        n_rows = 0
        for attempt in range(4):
            q = {"job_id": job_id, "decision": "pending"}
            if row_ids and attempt == 0:
                q["id"] = {"$in": list(row_ids)}
            if report_keys is not None:
                q["report_key"] = {"$in": list(report_keys)}
            q["status"] = {"$in": list(statuses or ["new", "update"])}
            rows = await db.pi_rows.find(q, {"_id": 0}).to_list(50000)
            if not rows:
                break
            n_rows += len(rows)
            await set_progress(db, job_id, "committing", f"Saving {len(rows)} row(s)", 0, len(rows))
            part = await commit.commit(db, deps, user, job, rows)
            for k, v in part.items():
                counters[k] = counters.get(k, 0) + v
            # A row held for a missing parent is re-checked now that the parent exists, and
            # saved in the same approval when the whole import was approved.
            res = await revalidate(db, deps, user, [job_id])
            if not (all_valid or row_ids is None) or not res.get("cleared"):
                break
        agg = {k: 0 for k in validate.STATUSES}
        async for g in db.pi_rows.aggregate([{"$match": {"job_id": job_id}},
                                             {"$group": {"_id": "$status", "n": {"$sum": 1}}}]):
            agg[g["_id"]] = g["n"]
        left = await db.pi_rows.count_documents({"job_id": job_id, "decision": "pending",
                                                 "status": {"$in": ["new", "update"]}})
        inc = {f"counters.{k}": v for k, v in counters.items()}
        # Rows that were deliberately left for a person (money reports in Automatic mode)
        # keep the import open for approval instead of closing it as partly done.
        status = "partial" if (left or counters["failed"]) else "committed"
        if auto and left and not counters["failed"]:
            status = "preview"
        await db.pi_jobs.update_one({"id": job_id}, {"$inc": inc, "$set": {
            **{f"counters.{k}": v for k, v in agg.items() if k in EMPTY},
            "status": status, "auto_saved": bool(auto),
            "approved_by": user["id"], "approved_by_name": user.get("name") or user.get("email"),
            "approved_at": now_iso(), "finished_at": now_iso()}})
        await set_progress(db, job_id, "done",
                           "Saved automatically" if auto else "Import finished",
                           n_rows or 1, n_rows or 1)
    except Exception as e:  # noqa: BLE001
        log.exception("import commit failed")
        await db.pi_jobs.update_one({"id": job_id}, {"$set": {
            "status": "failed", "progress": {"stage": "failed", "message": str(e)[:300],
                                             "done": 0, "total": 0, "pct": 0}}})


# ------------------------------------------------------------------ 4. re-check held rows
async def revalidate(db, deps, user: dict, job_ids=None, kinds=None) -> dict:
    """Re-run the checks on rows waiting in Pending Mapping, without the file being
    uploaded again. Called after an administrator links a master or creates the missing
    parent record."""
    q = {"decision": "pending",
         "$or": [{"status": {"$in": ["pending_mapping", "invalid"]}},
                 {"linked_in_import.0": {"$exists": True}}]}
    if job_ids:
        q["job_id"] = {"$in": list(job_ids)}
    rows = await db.pi_rows.find(q, {"_id": 0}).to_list(20000)
    if not rows:
        return {"checked": 0, "cleared": 0}
    jobs = {}
    for j in await db.pi_jobs.find({"id": {"$in": list({r["job_id"] for r in rows})}},
                                   {"_id": 0}).to_list(200):
        jobs[j["id"]] = j
    settings = await db.pi_settings.find_one(
        {"company_id": rows[0].get("company_id")}, {"_id": 0}) or {}
    staged = await validate.load_staged(db, {r["job_id"] for r in rows})
    cleared = 0
    by_job: dict = {}
    for r in rows:
        by_job.setdefault((r["job_id"], r["portal"]), []).append(r)
    for (jid, portal), group in by_job.items():
        m = masters_mod.Masters(db, _scope(jobs.get(jid) or {}),
                                deps["scoped_center_ids"](user), deps["fy_values"]())
        await m.load(portal)
        ctx = validate.Context(db, m, user, settings, portal, staged=staged, job_id=jid)
        for r in group:
            rep = catalog.BY_KEY.get(r["report_key"])
            if not rep:
                continue
            fresh = await validate.validate_row(ctx, rep, r["raw"],
                                                {k: v for k, v in r["data"].items()},
                                                r["row_no"], r["file_idx"])
            if fresh["status"] != r["status"]:
                cleared += 1
            await db.pi_rows.update_one({"id": r["id"]}, {"$set": {
                "status": fresh["status"], "errors": fresh["errors"], "refs": fresh["refs"],
                "unresolved": fresh["unresolved"], "diffs": fresh["diffs"],
                "linked_in_import": fresh["linked_in_import"],
                "existing_id": fresh["existing_id"], "existing_label": fresh["existing_label"],
                "revalidated_at": now_iso()}})
    for jid in {r["job_id"] for r in rows}:
        await recount(db, jid)
    return {"checked": len(rows), "cleared": cleared,
            "job_ids": sorted({r["job_id"] for r in rows})}


async def recount(db, jid: str):
    agg = {k: 0 for k in validate.STATUSES}
    async for g in db.pi_rows.aggregate([{"$match": {"job_id": jid}},
                                         {"$group": {"_id": "$status", "n": {"$sum": 1}}}]):
        agg[g["_id"]] = g["n"]
    agg["linked"] = await db.pi_rows.count_documents(
        {"job_id": jid, "linked_in_import.0": {"$exists": True}})
    await db.pi_jobs.update_one({"id": jid}, {"$set": {
        **{f"counters.{k}": v for k, v in agg.items() if k in EMPTY}}})
