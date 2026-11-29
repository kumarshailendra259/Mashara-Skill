"""Staging, matching, review and apply for portal data. Used by the API and the worker."""
import hashlib
import json
import re
from datetime import timedelta

from pymongo import InsertOne, UpdateOne

from . import ingest
from .common import PORTALS, new_id, now_iso, path_of, utcnow

CHUNK = 500
CAPTURE_MAX_ROWS = 2000
BATCH_DIFF = [("start_date", "start_date", "Start Date"), ("end_date", "end_date", "End Date"),
              ("batch_size", "total_beneficiaries", "Batch Size (capacity)"), ("job_role", "job_role", "Job Role")]
CAND_DIFF = [("candidate_name", "name", "Name"), ("gender", "gender", "Gender"), ("dob", "dob", "Date of Birth"),
             ("mobile", "mobile", "Mobile"), ("email", "email", "Email"), ("father_name", "father_name", "Father's Name")]
MILESTONE_FIELDS = {"total_beneficiaries"}
EMPTY_COUNTERS = {"fetched": 0, "new": 0, "updated": 0, "duplicate": 0, "failed": 0, "pending_mapping": 0}


async def ensure_indexes(db) -> None:
    await db.portal_records.create_index([("account_id", 1), ("kind", 1), ("ext_key", 1)], unique=True)
    await db.portal_records.create_index([("match.internal_id", 1), ("kind", 1)])
    await db.portal_records.create_index([("review.status", 1), ("portal", 1)])
    await db.portal_attendance.create_index([("account_id", 1), ("key", 1)], unique=True)
    await db.portal_attendance.create_index([("account_id", 1), ("ext_batch_id", 1)])
    await db.portal_jobs.create_index([("status", 1), ("created_at", 1)])
    await db.portal_runs.create_index([("account_id", 1), ("started_at", -1)])
    await db.portal_live_actions.create_index([("session_id", 1), ("seq", 1)])
    await db.portal_imports.create_index("expire_at", expireAfterSeconds=0)
    await db.portal_import_rows.create_index("expire_at", expireAfterSeconds=0)
    await db.portal_import_rows.create_index([("import_id", 1), ("table_idx", 1), ("chunk", 1)])
    await db.portal_live_frames.create_index("expire_at", expireAfterSeconds=0)
    await db.portal_live_actions.create_index("expire_at", expireAfterSeconds=0)
    await db.portal_captures.create_index([("account_id", 1), ("key", 1)], unique=True)
    await db.portal_captures.create_index([("company_id", 1), ("last_seen_at", -1)])


# ------------------------------------------------------------------ pages saved as-is
async def save_capture(db, account: dict, *, kind: str, title: str, name: str, url: str, headers: list,
                       rows: list, ext_batch_id: str = "", text: str = "") -> str:
    """Keep a portal screen exactly as read (for data Mashara has no module for). Returns new/updated/unchanged."""
    rows = [[str(c)[:300] for c in r] for r in rows[:CAPTURE_MAX_ROWS]]
    ident = [kind, ext_batch_id or path_of(url), name, [ingest.norm_header(h) for h in headers]]
    key = hashlib.sha1(json.dumps(ident, sort_keys=True).encode()).hexdigest()
    digest = hashlib.sha1(json.dumps([headers, rows, text], sort_keys=True).encode()).hexdigest()
    now = now_iso()
    ex = await db.portal_captures.find_one({"account_id": account["id"], "key": key}, {"_id": 0, "id": 1, "hash": 1})
    if ex and ex["hash"] == digest:
        await db.portal_captures.update_one({"id": ex["id"]}, {"$set": {"last_seen_at": now}})
        return "unchanged"
    doc = {"kind": kind, "title": title[:120], "name": name[:120], "url": url[:500], "ext_batch_id": ext_batch_id,
           "headers": headers, "rows": rows, "n_rows": len(rows), "text": text, "hash": digest,
           "last_seen_at": now, "changed_at": now}
    if ex:
        await db.portal_captures.update_one({"id": ex["id"]}, {"$set": doc})
        return "updated"
    await db.portal_captures.insert_one({
        "id": new_id(), "account_id": account["id"], "portal": account["portal"], "key": key,
        "company_id": account.get("company_id"), "center_id": account.get("center_id"),
        "account_label": account.get("label") or "", "first_seen_at": now, **doc})
    return "new"


# ------------------------------------------------------------------ runs
async def create_run(db, account: dict, source: str, trigger_by: str = None, status: str = "running") -> dict:
    run = {
        "id": new_id(), "account_id": account["id"], "portal": account["portal"],
        "account_label": account.get("label") or "", "company_id": account.get("company_id"),
        "center_id": account.get("center_id"), "source": source, "trigger_by": trigger_by,
        "status": status, "started_at": now_iso(), "finished_at": None,
        "counters": dict(EMPTY_COUNTERS), "by_type": {}, "errors": [],
        "progress": {"stage": "starting", "message": "Starting"}, "checkpoint": {},
    }
    await db.portal_runs.insert_one(dict(run))
    return run


async def run_progress(db, run_id: str, stage: str, message: str) -> None:
    await db.portal_runs.update_one({"id": run_id}, {"$set": {"progress": {"stage": stage, "message": message}}})


async def run_error(db, run_id: str, message: str, where: str = "") -> None:
    await db.portal_runs.update_one({"id": run_id}, {"$push": {"errors": {
        "at": now_iso(), "message": message, "where": where}}})


async def run_add_counters(db, run_id: str, data_type: str, counters: dict) -> None:
    inc = {f"counters.{k}": int(v) for k, v in counters.items() if v and k in EMPTY_COUNTERS}
    inc.update({f"by_type.{data_type}.{k}": int(v) for k, v in counters.items() if v and k in EMPTY_COUNTERS})
    if inc:
        await db.portal_runs.update_one({"id": run_id}, {"$inc": inc})


async def finish_run(db, run_id: str, status: str, message: str = "") -> dict:
    run = await db.portal_runs.find_one({"id": run_id}, {"_id": 0})
    pending = await db.portal_records.count_documents({"last_run_id": run_id, "review.status": "mapping"})
    await db.portal_runs.update_one({"id": run_id}, {"$set": {
        "status": status, "finished_at": now_iso(), "counters.pending_mapping": pending,
        "progress": {"stage": "done", "message": message or status}}})
    if run and status in ("success", "partial"):
        await db.portal_accounts.update_one({"id": run["account_id"]}, {"$set": {"last_success_at": now_iso()}})
    return await db.portal_runs.find_one({"id": run_id}, {"_id": 0})


# ------------------------------------------------------------------ imports (temporary, deleted once processed)
async def store_import(db, account: dict, run_id: str, source: str, filename: str, tables: list) -> dict:
    expire = utcnow() + timedelta(hours=24)
    imp = {
        "id": new_id(), "account_id": account["id"], "portal": account["portal"], "run_id": run_id,
        "company_id": account.get("company_id"), "source": source, "filename": filename or "",
        "status": "stored", "created_at": now_iso(), "expire_at": expire,
        "tables": [{"idx": i, "name": t["name"], "headers": t["headers"], "n_rows": len(t["rows"]),
                    "dropped_columns": t.get("dropped_columns", []), "blanked_values": t.get("blanked_values", 0),
                    "state": "stored"} for i, t in enumerate(tables)],
    }
    await db.portal_imports.insert_one(dict(imp))
    docs = []
    for i, t in enumerate(tables):
        for c in range(0, len(t["rows"]), CHUNK):
            docs.append({"import_id": imp["id"], "table_idx": i, "chunk": c // CHUNK,
                         "rows": t["rows"][c:c + CHUNK], "expire_at": expire})
    if docs:
        await db.portal_import_rows.insert_many(docs)
    return imp


async def _import_rows(db, import_id: str, table_idx: int) -> list:
    rows = []
    async for d in db.portal_import_rows.find({"import_id": import_id, "table_idx": table_idx}).sort("chunk", 1):
        rows.extend(d["rows"])
    return rows


async def process_import(db, account: dict, import_id: str, run_id: str, *, table_idx: int = None,
                         data_type: str = None, column_map: dict = None) -> dict:
    """Turn stored report rows into staged records. Tables whose columns are not
    recognised are kept (max 24h) until an admin maps the columns."""
    imp = await db.portal_imports.find_one({"id": import_id}, {"_id": 0})
    summary, touched_all = [], []
    for t in imp["tables"]:
        if t["state"] == "processed" or (table_idx is not None and t["idx"] != table_idx):
            continue
        explicit = table_idx is not None or len(imp["tables"]) == 1
        dt = (data_type if explicit else None) or ingest.detect_type(t["headers"])
        saved = None
        if dt:
            saved = (await db.portal_column_maps.find_one(
                {"portal": account["portal"], "data_type": dt}, {"_id": 0}) or {}).get("map")
        cmap = {**(saved or {}), **((column_map or {}) if explicit else {})}
        mapping = ingest.resolve_map(t["headers"], dt, cmap) if dt else {}
        missing = ingest.missing_required(mapping, dt, t["headers"]) if dt else ["data_type"]
        if missing:
            await db.portal_imports.update_one({"id": import_id, "tables.idx": t["idx"]}, {"$set": {
                "tables.$.state": "needs_mapping", "tables.$.detected_type": dt or "",
                "tables.$.missing": missing}})
            summary.append({"idx": t["idx"], "name": t["name"], "state": "needs_mapping", "data_type": dt or "",
                            "missing": missing, "headers": t["headers"], "n_rows": t["n_rows"]})
            continue
        rows = await _import_rows(db, import_id, t["idx"])
        built = ingest.build_records(t["headers"], rows, dt, mapping)
        counters, touched = await stage_records(db, account, dt, built["records"], run_id)
        counters["failed"] += built["failed"]
        counters["fetched"] = len(rows)
        touched_all.extend(touched)
        await run_add_counters(db, run_id, dt, counters)
        if explicit and column_map:
            await db.portal_column_maps.update_one(
                {"portal": account["portal"], "data_type": dt},
                {"$set": {"map": cmap, "updated_at": now_iso()}}, upsert=True)
        await db.portal_import_rows.delete_many({"import_id": import_id, "table_idx": t["idx"]})
        await db.portal_imports.update_one({"id": import_id, "tables.idx": t["idx"]}, {"$set": {
            "tables.$.state": "processed", "tables.$.data_type": dt, "tables.$.counters": counters}})
        summary.append({"idx": t["idx"], "name": t["name"], "state": "processed", "data_type": dt,
                        "counters": counters, "n_rows": t["n_rows"],
                        "dropped_columns": t.get("dropped_columns", []), "blanked_values": t.get("blanked_values", 0)})
    await rematch(db, account, only_ids=touched_all)
    imp = await db.portal_imports.find_one({"id": import_id}, {"_id": 0})
    left = [t for t in imp["tables"] if t["state"] != "processed"]
    await db.portal_imports.update_one({"id": import_id}, {"$set": {
        "status": "needs_mapping" if left else "processed"}})
    return {"import_id": import_id, "tables": summary, "needs_mapping": bool(left)}


# ------------------------------------------------------------------ staging
def _base_record(account: dict, kind: str, key: str, payload: dict, run_id: str, now: str) -> dict:
    return {
        "id": new_id(), "account_id": account["id"], "portal": account["portal"], "kind": kind,
        "ext_key": key, "ext_batch_id": str(payload.get("ext_batch_id") or ""), "payload": payload,
        "hash": ingest.record_hash(payload), "company_id": account.get("company_id"),
        "center_id": account.get("center_id"), "linked": False,
        "match": {"status": "new"}, "review": {"status": "new", "diffs": [], "ignored": {}},
        "first_seen_at": now, "last_seen_at": now, "changed_at": now, "last_run_id": run_id,
    }


async def stage_records(db, account: dict, data_type: str, records: list, run_id: str):
    counters = {"fetched": len(records), "new": 0, "updated": 0, "duplicate": 0, "failed": 0}
    if data_type == "attendance":
        return await _stage_attendance(db, account, records, run_id, counters), []
    kind = "batch" if data_type == "batches" else "candidate"
    key_field = "ext_batch_id" if kind == "batch" else "ext_candidate_id"
    merged: dict = {}
    for r in records:
        merged.setdefault(str(r[key_field]).strip(), {}).update(r)
    counters["duplicate"] += len(records) - len(merged)
    keys = list(merged)
    existing = {}
    for i in range(0, len(keys), 1000):
        async for d in db.portal_records.find(
                {"account_id": account["id"], "kind": kind, "ext_key": {"$in": keys[i:i + 1000]}},
                {"_id": 0, "id": 1, "ext_key": 1, "payload": 1, "hash": 1}):
            existing[d["ext_key"]] = d
    now, ops, touched, seen = now_iso(), [], [], []
    for k, rec in merged.items():
        ex = existing.get(k)
        payload = {**(ex["payload"] if ex else {}), **rec}
        h = ingest.record_hash(payload)
        if ex and ex["hash"] == h:
            counters["duplicate"] += 1
            seen.append(k)
            continue
        if ex:
            counters["updated"] += 1
            touched.append(ex["id"])
            ops.append(UpdateOne({"id": ex["id"]}, {"$set": {
                "payload": payload, "hash": h, "ext_batch_id": str(payload.get("ext_batch_id") or ""),
                "last_seen_at": now, "changed_at": now, "last_run_id": run_id}}))
        else:
            counters["new"] += 1
            doc = _base_record(account, kind, k, payload, run_id, now)
            touched.append(doc["id"])
            ops.append(InsertOne(doc))
    for i in range(0, len(ops), 1000):
        await db.portal_records.bulk_write(ops[i:i + 1000], ordered=False)
    for i in range(0, len(seen), 1000):
        await db.portal_records.update_many(
            {"account_id": account["id"], "kind": kind, "ext_key": {"$in": seen[i:i + 1000]}},
            {"$set": {"last_seen_at": now, "last_run_id": run_id}})
    if kind == "candidate":
        touched.extend(await _derive_batches(db, account, merged.values(), run_id, now))
    return counters, touched


async def _derive_batches(db, account: dict, cand_recs, run_id: str, now: str) -> list:
    """A candidate report names its batch; make sure that batch is staged too."""
    by_batch: dict = {}
    for r in cand_recs:
        b = str(r.get("ext_batch_id") or "").strip()
        if b:
            by_batch.setdefault(b, {"ext_batch_id": b}).update(
                {k: r[k] for k in ("batch_name", "start_date", "end_date", "job_role", "qp_code",
                                   "center_name", "center_code") if r.get(k)})
    if not by_batch:
        return []
    have = set()
    async for d in db.portal_records.find(
            {"account_id": account["id"], "kind": "batch", "ext_key": {"$in": list(by_batch)}},
            {"_id": 0, "ext_key": 1}):
        have.add(d["ext_key"])
    docs = [_base_record(account, "batch", k, p, run_id, now) for k, p in by_batch.items() if k not in have]
    if docs:
        await db.portal_records.insert_many([dict(d) for d in docs])
    return [d["id"] for d in docs]


async def _stage_attendance(db, account: dict, records: list, run_id: str, counters: dict) -> dict:
    need = list({str(r["ext_candidate_id"]) for r in records if r.get("ext_candidate_id") and not r.get("ext_batch_id")})
    cand_batch = {}
    for i in range(0, len(need), 1000):
        async for d in db.portal_records.find(
                {"account_id": account["id"], "kind": "candidate", "ext_key": {"$in": need[i:i + 1000]}},
                {"_id": 0, "ext_key": 1, "ext_batch_id": 1}):
            cand_batch[d["ext_key"]] = d.get("ext_batch_id") or ""
    docs = {}
    for r in records:
        b = str(r.get("ext_batch_id") or cand_batch.get(str(r.get("ext_candidate_id") or ""), "") or "")
        c = str(r.get("ext_candidate_id") or "")
        d = r.get("attendance_date") or "summary"
        body = {k: r[k] for k in ("candidate_name", "attendance_status", "in_time", "out_time",
                                  "present_days", "total_days", "attendance_pct") if r.get(k) not in (None, "")}
        docs[f"{b}|{c}|{d}"] = {"ext_batch_id": b, "ext_candidate_id": c,
                                "date": None if d == "summary" else d, **body}
    counters["duplicate"] += len(records) - len(docs)
    keys, existing = list(docs), {}
    for i in range(0, len(keys), 1000):
        async for d in db.portal_attendance.find(
                {"account_id": account["id"], "key": {"$in": keys[i:i + 1000]}}, {"_id": 0, "key": 1, "hash": 1}):
            existing[d["key"]] = d["hash"]
    now, ops = now_iso(), []
    for k, body in docs.items():
        h = ingest.record_hash(body)
        if existing.get(k) == h:
            counters["duplicate"] += 1
            continue
        counters["updated" if k in existing else "new"] += 1
        ops.append(UpdateOne({"account_id": account["id"], "key": k}, {
            "$set": {**body, "hash": h, "portal": account["portal"], "company_id": account.get("company_id"),
                     "updated_at": now, "last_run_id": run_id},
            "$setOnInsert": {"id": new_id(), "created_at": now}}, upsert=True))
    for i in range(0, len(ops), 1000):
        await db.portal_attendance.bulk_write(ops[i:i + 1000], ordered=False)
    return counters


# ------------------------------------------------------------------ matching
def _ci(v: str) -> dict:
    return {"$regex": f"^{re.escape(str(v).strip())}$", "$options": "i"}


async def account_center_ids(db, account: dict):
    if account.get("center_id"):
        return [account["center_id"]]
    if account.get("company_id"):
        return [c["id"] async for c in db.centers.find({"company_id": account["company_id"]}, {"_id": 0, "id": 1})]
    return []


async def _batch_scope(db, account: dict) -> dict:
    q = {"center_id": {"$in": await account_center_ids(db, account)}}
    if account.get("project_id"):
        q["project_id"] = account["project_id"]
    return q


def _norm(field: str, v) -> str:
    if v is None:
        return ""
    s = str(v).strip()
    if field in ("start_date", "end_date", "dob"):
        return ingest.to_date(s) or s
    if field == "total_beneficiaries":
        try:
            return str(int(float(s or 0)))
        except ValueError:
            return s
    if field == "mobile":
        return re.sub(r"\D", "", s)[-10:]
    if field == "gender":
        return s[:1].upper()
    return re.sub(r"\s+", " ", s).lower()


def compute_diffs(rec: dict, internal: dict) -> list:
    spec = BATCH_DIFF if rec["kind"] == "batch" else CAND_DIFF
    ignored = (rec.get("review") or {}).get("ignored") or {}
    out = []
    for pf, inf, label in spec:
        pv = rec["payload"].get(pf)
        if pv in (None, ""):
            continue
        if _norm(inf, pv) == _norm(inf, internal.get(inf)):
            continue
        if str(ignored.get(inf)) == str(pv):
            continue
        out.append({"field": inf, "label": label, "portal": pv, "mashara": internal.get(inf) or "",
                    "affects_milestones": inf in MILESTONE_FIELDS})
    return out


async def _match_batch(db, account: dict, rec: dict, scope: dict) -> dict:
    portal, key = rec["portal"], rec["ext_key"]
    b = await db.batches.find_one({f"external_ids.{portal}": key}, {"_id": 0, "id": 1})
    if b:
        return {"status": "matched", "internal_id": b["id"], "by": "external_id"}
    ors = [{"sdms_batch_id": _ci(key)}, {"name": _ci(key)}]
    name = rec["payload"].get("batch_name")
    if name:
        ors.append({"name": _ci(name)})
    cands = await db.batches.find({**scope, "$or": ors}, {
        "_id": 0, "id": 1, "name": 1, "sdms_batch_id": 1, "external_ids": 1, "work_order_id": 1}).to_list(10)
    cands = [c for c in cands if not (c.get("external_ids") or {}).get(portal)]
    if len(cands) > 1 and account.get("work_order_id"):
        wo = [c for c in cands if c.get("work_order_id") == account["work_order_id"]]
        cands = wo or cands
    if len(cands) == 1:
        c = cands[0]
        by = "batch_id" if key.lower() in (str(c.get("sdms_batch_id") or "").lower(), c["name"].lower()) else "name"
        return {"status": "matched", "internal_id": c["id"], "by": by}
    sugg = [{"id": c["id"], "label": c["name"]} for c in cands[:5]]
    note = "More than one Mashara batch fits this portal batch." if cands else ""
    return {"status": "unmatched", "note": note, "suggestions": sugg}


async def rematch(db, account: dict, only_ids: list = None) -> None:
    """(Re)match staged records to Mashara records and refresh their differences."""
    acc_q = {"account_id": account["id"]}
    sel = {"$or": [{"match.status": {"$in": ["new", "unmatched", "waiting_batch"]}}]}
    if only_ids:
        sel["$or"].append({"id": {"$in": only_ids}})
    portal = account["portal"]
    scope = await _batch_scope(db, account)
    # ---- batches
    async for rec in db.portal_records.find({**acc_q, "kind": "batch", **sel}, {"_id": 0}):
        if rec.get("linked") and (rec.get("match") or {}).get("internal_id"):
            match = rec["match"]
        else:
            match = await _match_batch(db, account, rec, scope)
        await _save_match(db, rec, match, db.batches)
    # ---- candidates
    links = {}
    async for b in db.portal_records.find({**acc_q, "kind": "batch", "linked": True},
                                          {"_id": 0, "ext_key": 1, "match.internal_id": 1}):
        links[b["ext_key"]] = b["match"]["internal_id"]
    recs = await db.portal_records.find({**acc_q, "kind": "candidate", **sel}, {"_id": 0}).to_list(50000)
    if not recs:
        return
    bids = list({links[r["ext_batch_id"]] for r in recs if links.get(r.get("ext_batch_id"))})
    roster: dict = {}
    if bids:
        async for c in db.candidates.find(
                {"is_deleted": {"$ne": True}, "$or": [{"batch_id": {"$in": bids}}, {"batch_ref_id": {"$in": bids}}]},
                {"_id": 0, "id": 1, "candidate_id": 1, "name": 1, "mobile": 1, "batch_id": 1,
                 "batch_ref_id": 1, "external_ids": 1}):
            bk = c.get("batch_ref_id") if c.get("batch_ref_id") in bids else c.get("batch_id")
            roster.setdefault(bk, []).append(c)
    ext_hits = {}
    keys = [r["ext_key"] for r in recs]
    for i in range(0, len(keys), 1000):
        async for c in db.candidates.find(
                {f"external_ids.{portal}": {"$in": keys[i:i + 1000]}, "is_deleted": {"$ne": True}},
                {"_id": 0, "id": 1, "external_ids": 1}):
            ext_hits[c["external_ids"][portal]] = c["id"]
    for rec in recs:
        key, ext_b = rec["ext_key"], rec.get("ext_batch_id") or ""
        bid = links.get(ext_b)
        if rec.get("linked") and (rec.get("match") or {}).get("internal_id"):
            match = rec["match"]
        elif key in ext_hits:
            match = {"status": "matched", "internal_id": ext_hits[key], "by": "external_id"}
        elif ext_b and not bid:
            match = {"status": "waiting_batch", "note": f"Link portal batch {ext_b} first."}
        elif bid:
            pool = [c for c in roster.get(bid, []) if not (c.get("external_ids") or {}).get(portal)]
            hit = [c for c in pool if str(c.get("candidate_id") or "").lower() == key.lower()]
            if len(hit) == 1:
                match = {"status": "matched", "internal_id": hit[0]["id"], "by": "candidate_id"}
            else:
                nm = _norm("name", rec["payload"].get("candidate_name"))
                mob = rec["payload"].get("mobile") or ""
                sugg = [c for c in pool if (nm and _norm("name", c.get("name")) == nm)
                        or (mob and _norm("mobile", c.get("mobile")) == mob)]
                match = {"status": "unmatched", "suggestions": [
                    {"id": c["id"], "label": f"{c.get('name')} · {c.get('candidate_id') or ''}"} for c in sugg[:5]]}
        else:
            match = {"status": "unmatched", "note": "The report does not say which batch this candidate is in."}
        if bid:
            match["internal_batch_id"] = bid
        await _save_match(db, rec, match, db.candidates)


async def _save_match(db, rec: dict, match: dict, coll) -> None:
    review = dict(rec.get("review") or {})
    review.setdefault("ignored", {})
    if match["status"] == "matched":
        internal = await coll.find_one({"id": match["internal_id"]}, {"_id": 0})
        if not internal or internal.get("is_deleted"):
            match = {"status": "unmatched", "note": "The linked Mashara record no longer exists."}
            await db.portal_records.update_one({"id": rec["id"]}, {"$set": {
                "match": match, "linked": False, "review.status": "mapping", "review.diffs": []}})
            return
        diffs = compute_diffs({**rec, "review": review}, internal)
        linked = bool(rec.get("linked"))
        if linked and not diffs:
            status = "rejected" if review.get("status") == "rejected" and review.get("ignored") else "no_change"
        elif not linked and review.get("status") == "rejected" and review.get("rejected_hash") == rec["hash"]:
            status = "rejected"
        else:
            status = "pending"
        match["internal_label"] = internal.get("name") or ""
        await db.portal_records.update_one({"id": rec["id"]}, {"$set": {
            "match": match, "review.status": status, "review.diffs": diffs}})
    else:
        status = "waiting" if match["status"] == "waiting_batch" else "mapping"
        await db.portal_records.update_one({"id": rec["id"]}, {"$set": {
            "match": match, "review.status": status, "review.diffs": []}})


# ------------------------------------------------------------------ review / apply
async def _audit(db, user: dict, action: str, rec: dict, internal_id: str, changes: list, note: str = "") -> None:
    await db.portal_sync_audit.insert_one({
        "id": new_id(), "at": now_iso(), "by": user["id"], "by_name": user.get("name") or user.get("email"),
        "action": action, "entity": rec["kind"], "internal_id": internal_id, "portal": rec["portal"],
        "account_id": rec["account_id"], "company_id": rec.get("company_id"), "ext_key": rec["ext_key"],
        "record_id": rec["id"], "changes": changes, "note": note,
    })


def _coll(db, kind: str):
    return db.batches if kind == "batch" else db.candidates


async def _write_link(db, rec: dict, internal: dict) -> list:
    portal = rec["portal"]
    old = (internal.get("external_ids") or {}).get(portal) or ""
    if old == rec["ext_key"]:
        return []
    await _coll(db, rec["kind"]).update_one({"id": internal["id"]}, {"$set": {f"external_ids.{portal}": rec["ext_key"]}})
    return [{"field": f"external_ids.{portal}", "label": f"{PORTALS[portal]['label']} ID",
             "before": old, "after": rec["ext_key"]}]


async def _after_link(db, rec: dict) -> None:
    await db.portal_records.update_one({"id": rec["id"]}, {"$set": {"linked": True}})
    account = await db.portal_accounts.find_one({"id": rec["account_id"]}, {"_id": 0})
    fresh = await db.portal_records.find_one({"id": rec["id"]}, {"_id": 0})
    ids = [rec["id"]]
    if rec["kind"] == "batch":
        ids += [r["id"] async for r in db.portal_records.find(
            {"account_id": rec["account_id"], "kind": "candidate", "ext_batch_id": rec["ext_key"]},
            {"_id": 0, "id": 1})]
    if account and fresh:
        await rematch(db, account, only_ids=ids)


async def approve_record(db, deps: dict, user: dict, rec: dict, fields: list = None) -> None:
    """Apply the chosen portal values to the Mashara record, exactly like a manual edit."""
    if (rec.get("match") or {}).get("status") != "matched":
        raise ValueError("This record is not linked to a Mashara record yet.")
    coll = _coll(db, rec["kind"])
    internal = await coll.find_one({"id": rec["match"]["internal_id"]}, {"_id": 0})
    if not internal:
        raise ValueError("The Mashara record no longer exists.")
    diffs = compute_diffs(rec, internal)
    chosen = [d for d in diffs if fields is None or d["field"] in fields]
    skipped = [d for d in diffs if d not in chosen]
    changes = {d["field"]: d["portal"] for d in chosen}
    if changes and rec["kind"] == "batch":
        await deps["update_batch"](internal["id"], deps["BatchIn"](**{**internal, **changes}), user=user)
    elif changes:
        if "name" in changes and not str(changes["name"]).strip():
            raise ValueError("Name cannot be empty.")
        await coll.update_one({"id": internal["id"]}, {"$set": {
            **changes, "updated_at": now_iso(), "updated_by": user["id"]}})
    log = [{"field": d["field"], "label": d["label"], "before": d["mashara"], "after": d["portal"]} for d in chosen]
    log += await _write_link(db, rec, internal)
    ignored = {**((rec.get("review") or {}).get("ignored") or {}), **{d["field"]: d["portal"] for d in skipped}}
    await db.portal_records.update_one({"id": rec["id"]}, {"$set": {
        "review.ignored": ignored, "review.status": "approved", "review.decided_by": user["id"],
        "review.decided_by_name": user.get("name") or user.get("email"), "review.decided_at": now_iso()}})
    await _audit(db, user, "approve", rec, internal["id"], log)
    await _after_link(db, rec)


async def reject_record(db, user: dict, rec: dict, reason: str = "") -> None:
    diffs = (rec.get("review") or {}).get("diffs") or []
    ignored = {**((rec.get("review") or {}).get("ignored") or {}), **{d["field"]: d["portal"] for d in diffs}}
    await db.portal_records.update_one({"id": rec["id"]}, {"$set": {
        "review.status": "rejected", "review.ignored": ignored, "review.rejected_hash": rec["hash"],
        "review.diffs": [], "review.reason": reason, "review.decided_by": user["id"],
        "review.decided_by_name": user.get("name") or user.get("email"), "review.decided_at": now_iso()}})
    await _audit(db, user, "reject", rec, (rec.get("match") or {}).get("internal_id") or "",
                 [{"field": d["field"], "label": d["label"], "before": d["mashara"], "after": d["mashara"],
                   "portal_value_not_applied": d["portal"]} for d in diffs], reason)


async def link_record(db, user: dict, rec: dict, internal_id: str) -> None:
    """Pending Mapping: an admin points a portal record at an existing Mashara record."""
    coll = _coll(db, rec["kind"])
    internal = await coll.find_one({"id": internal_id, "is_deleted": {"$ne": True}}, {"_id": 0})
    if not internal:
        raise ValueError("That Mashara record was not found.")
    other = (internal.get("external_ids") or {}).get(rec["portal"])
    if other and other != rec["ext_key"]:
        raise ValueError(f"That record is already linked to {PORTALS[rec['portal']]['label']} ID {other}.")
    account = await db.portal_accounts.find_one({"id": rec["account_id"]}, {"_id": 0})
    center_ids = set(await account_center_ids(db, account))
    if internal.get("center_id") not in center_ids:
        raise ValueError("That record belongs to a center this portal account is not mapped to.")
    log = await _write_link(db, rec, internal)
    await db.portal_records.update_one({"id": rec["id"]}, {"$set": {
        "match": {"status": "matched", "internal_id": internal_id, "by": "manual",
                  "internal_label": internal.get("name") or ""}}})
    await _audit(db, user, "map", rec, internal_id, log)
    await _after_link(db, rec)


async def create_from_record(db, deps: dict, user: dict, rec: dict, project_id: str = None,
                             center_id: str = None) -> str:
    """Pending Mapping: an admin approves creating a new Mashara record from the portal record."""
    account = await db.portal_accounts.find_one({"id": rec["account_id"]}, {"_id": 0})
    p = rec["payload"]
    if rec["kind"] == "batch":
        project_id = project_id or account.get("project_id")
        center_id = center_id or account.get("center_id")
        if not project_id or not center_id:
            raise ValueError("Choose the project and center for the new batch.")
        if center_id not in set(await account_center_ids(db, account)):
            raise ValueError("That center is not covered by this portal account's mapping.")
        body = deps["BatchIn"](
            project_id=project_id, center_id=center_id, company_id=account.get("company_id"),
            name=p.get("batch_name") or rec["ext_key"], start_date=p.get("start_date") or "",
            end_date=p.get("end_date") or "", total_beneficiaries=int(p.get("batch_size") or 0),
            job_role=p.get("job_role") or "", work_order_id=account.get("work_order_id") or None,
            state=account.get("state") or "")
        created = await deps["create_batch"](body, user=user)
        new_id_ = created.id
    else:
        bid = (rec.get("match") or {}).get("internal_batch_id")
        if not bid:
            raise ValueError("Link this candidate's batch first.")
        body = deps["BulkCandidateRow"](
            name=p.get("candidate_name") or rec["ext_key"], mobile=p.get("mobile") or "",
            email=p.get("email") or "", gender=p.get("gender") or "", dob=p.get("dob") or "",
            father_name=p.get("father_name") or "", job_role=p.get("job_role") or "")
        created = await deps["add_batch_candidate"](bid, body, user=user)
        new_id_ = created["candidate"]["id"]
    internal = await _coll(db, rec["kind"]).find_one({"id": new_id_}, {"_id": 0})
    log = [{"field": "(new record)", "label": "Created from portal", "before": "", "after": internal.get("name")}]
    log += await _write_link(db, rec, internal)
    await db.portal_records.update_one({"id": rec["id"]}, {"$set": {
        "match": {"status": "matched", "internal_id": new_id_, "by": "created",
                  "internal_label": internal.get("name") or ""}}})
    await _audit(db, user, "create", rec, new_id_, log)
    await _after_link(db, rec)
    return new_id_


# ------------------------------------------------------------------ batch screens
async def batch_portal_status(db, batch_ids: list) -> dict:
    out = {}
    if not batch_ids:
        return out
    recs = await db.portal_records.find(
        {"kind": "batch", "linked": True, "match.internal_id": {"$in": batch_ids}}, {"_id": 0}).to_list(5000)
    if not recs:
        return out
    enrolled = {}
    async for g in db.candidates.aggregate([
        {"$match": {"is_deleted": {"$ne": True},
                    "$or": [{"batch_id": {"$in": batch_ids}}, {"batch_ref_id": {"$in": batch_ids}}]}},
        {"$addFields": {"_bk": {"$cond": [{"$in": ["$batch_ref_id", batch_ids]}, "$batch_ref_id", "$batch_id"]}}},
        {"$group": {"_id": "$_bk", "n": {"$sum": 1}}}]):
        enrolled[g["_id"]] = g["n"]
    for r in recs:
        bid, portal = r["match"]["internal_id"], r["portal"]
        cq = {"account_id": r["account_id"], "kind": "candidate", "ext_batch_id": r["ext_key"]}
        portal_cands = await db.portal_records.count_documents(cq)
        cand_pending = await db.portal_records.count_documents({**cq, "review.status": "pending"})
        cand_unmapped = await db.portal_records.count_documents({**cq, "review.status": "mapping"})
        completed = await db.portal_records.count_documents(
            {**cq, "payload.completion_status": {"$regex": "complet|pass|certif", "$options": "i"}})
        att = await db.portal_attendance.aggregate([
            {"$match": {"account_id": r["account_id"], "ext_batch_id": r["ext_key"]}},
            {"$group": {"_id": None,
                        "daily": {"$sum": {"$cond": [{"$ne": ["$date", None]}, 1, 0]}},
                        "present": {"$sum": {"$cond": [{"$and": [
                            {"$ne": ["$date", None]},
                            {"$regexMatch": {"input": {"$ifNull": ["$attendance_status", ""]},
                                             "regex": "^(p|present|yes|1)", "options": "i"}}]}, 1, 0]}},
                        "pct_avg": {"$avg": "$attendance_pct"}}}]).to_list(1)
        att_pct = None
        if att:
            a = att[0]
            att_pct = round(a["present"] * 100 / a["daily"], 1) if a["daily"] else (
                round(a["pct_avg"], 1) if a.get("pct_avg") is not None else None)
        diffs = r["review"].get("diffs") or [] if r["review"]["status"] == "pending" else []
        reasons = []
        if diffs:
            reasons.append(f"{len(diffs)} batch detail(s) differ: " + ", ".join(d["label"] for d in diffs))
        if cand_pending:
            reasons.append(f"{cand_pending} candidate(s) differ")
        if cand_unmapped:
            reasons.append(f"{cand_unmapped} portal candidate(s) not yet mapped")
        p_enr = r["payload"].get("enrolled_count") or portal_cands
        if p_enr and p_enr != enrolled.get(bid, 0):
            reasons.append(f"Enrolled: portal {p_enr}, Mashara {enrolled.get(bid, 0)}")
        out.setdefault(bid, {})[portal] = {
            "ext_id": r["ext_key"], "status": r["payload"].get("batch_status") or "Linked",
            "last_synced": r.get("last_seen_at"), "differs": bool(reasons), "reasons": reasons,
            "portal_enrolled": p_enr or None, "portal_completed": completed or None,
            "portal_attendance_pct": att_pct,
        }
    return out
