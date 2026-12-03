"""Committing approved rows — always through the module that owns the data.

Every write here calls the same service function the screens call (create_batch,
add_batch_candidate, mark_batch_attendance, …), so batch capacity, target limits,
centre scoping and every other rule run exactly once, in one place. Financial reports
never post anything: they produce a reconciliation against Mashara's own figures.
"""
from datetime import datetime, timezone

from . import catalog
from .mapping import norm
from .masters import KIND_LABEL
from .validate import ERP_FIELDS, STAGED_PARENTS as STAGED_FIELD


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


MILESTONE_ALIAS = {"1": "1st", "2": "2nd", "3": "3rd", "first": "1st", "second": "2nd", "third": "3rd"}


def _ms(v) -> str:
    s = str(v or "").strip().lower()
    return MILESTONE_ALIAS.get(s, s)


def _changes(entity: str, data: dict, diffs: list) -> dict:
    """{db_field: value} for the differences an administrator approved."""
    out = {}
    for d in diffs:
        if d.get("lower_priority"):
            continue
        out[d["db_field"]] = d["imported"]
    if not diffs:
        for fkey, dbkey in ERP_FIELDS.get(entity, {}).items():
            if data.get(fkey) not in (None, ""):
                out[dbkey] = data[fkey]
    return out


class Committer:
    def __init__(self, db, deps, user: dict, job: dict):
        self.db = db
        self.d = deps
        self.user = user
        self.job = job
        self.touched_batches = set()
        self.made: dict = {}          # (kind, normalised id) -> record saved in this run

    # ------------------------------------------------------------------ in-import parents
    async def _parent_id(self, kind: str, value: str, portal: str) -> str:
        hit = self.made.get((kind, norm(value)))
        if hit:
            return hit
        if kind == "work_order":
            d = await self.db.work_orders.find_one({"wo_number": value}, {"_id": 0, "id": 1})
        elif kind == "batch":
            d = await self.db.batches.find_one(
                {"$or": [{"sdms_batch_id": value}, {f"external_ids.{portal}": value}]},
                {"_id": 0, "id": 1})
        elif kind == "candidate":
            d = await self.db.candidates.find_one(
                {"$or": [{"candidate_id": value}, {f"external_ids.{portal}": value}],
                 "is_deleted": {"$ne": True}}, {"_id": 0, "id": 1})
        else:
            d = None
        return (d or {}).get("id", "")

    async def resolve_links(self, row: dict) -> str:
        """Point a row at the parent that was saved earlier in this same approval."""
        for lk in row.get("linked_in_import") or []:
            kind, value = lk["kind"], lk["value"]
            iid = await self._parent_id(kind, value, row["portal"])
            if not iid:
                return (f"{KIND_LABEL.get(kind, kind)} “{value}” was not saved in this import, so "
                        "this row was left out. Approve its row first, or correct it.")
            row["refs"][f"{kind}_id"] = iid
            if kind == "work_order" and row["entity"] == "wo_target":
                wo = await self.db.work_orders.find_one({"id": iid}, {"_id": 0})
                for k, src in (("project_id", "project_id"), ("center_id", "center_id"),
                               ("company_id", "company_id"), ("fy", "fy")):
                    if not row["refs"].get(k) and (wo or {}).get(src):
                        row["refs"][k] = wo[src]
                if not row["data"].get("target_year"):
                    row["data"]["target_year"] = str((wo or {}).get("fy") or "")
            if kind == "batch":
                row["refs"]["batch_id"] = iid
                b = await self.db.batches.find_one({"id": iid}, {"_id": 0, "center_id": 1,
                                                                 "project_id": 1})
                for k in ("center_id", "project_id"):
                    if not row["refs"].get(k) and (b or {}).get(k):
                        row["refs"][k] = b[k]
            if kind == "candidate":
                row["refs"]["candidate_id"] = iid
        return ""

    def remember(self, row: dict, internal_id: str):
        kf = STAGED_FIELD.get(row["entity"])
        if kf and internal_id:
            self.made[(kf[0], norm(row["data"].get(kf[1])))] = internal_id

    # ------------------------------------------------------------------ helpers
    async def _identity(self, row: dict, internal_id: str, created: bool):
        if not row["ext_key"].strip("|"):
            return
        sources = {f: row["portal"] for f in row["data"] if f in ERP_FIELDS.get(row["entity"], {})}
        await self.db.pi_identity.update_one(
            {"entity": row["entity"], "portal": row["portal"], "external_id": row["ext_key"]},
            {"$set": {"internal_id": internal_id, "company_id": self.job.get("company_id"),
                      "center_id": row["refs"].get("center_id"), "batch_id": row["refs"].get("batch_id"),
                      "work_order_id": row["refs"].get("work_order_id"),
                      "last_imported_at": now_iso(), "last_job_id": self.job["id"],
                      **{f"field_sources.{k}": v for k, v in sources.items()}},
             "$setOnInsert": {"id": row["id"], "first_seen_at": now_iso(),
                              "created_by_import": created}},
            upsert=True)

    async def _link_external(self, coll, internal_id: str, portal: str, ext: str):
        if ext:
            await coll.update_one({"id": internal_id}, {"$set": {f"external_ids.{portal}": ext}})

    # ------------------------------------------------------------------ entities
    async def work_order(self, row):
        d, refs = row["data"], row["refs"]
        existing = await self.db.work_orders.find_one({"id": refs.get("work_order_id")}, {"_id": 0}) \
            if refs.get("work_order_id") else None
        payload = {"company_id": refs.get("company_id") or (existing or {}).get("company_id"),
                   "project_id": refs.get("project_id") or (existing or {}).get("project_id"),
                   "center_id": refs.get("center_id") or (existing or {}).get("center_id"),
                   "fy": refs.get("fy") or (existing or {}).get("fy"),
                   "wo_number": d.get("work_order_no") or (existing or {}).get("wo_number")}
        for k in ("loi_number", "issue_date", "expiry_date", "scheme", "nature_of_training",
                  "district_block", "status", "remarks"):
            if d.get(k) not in (None, ""):
                payload[k] = d[k]
        if d.get("pbg_percent") is not None:
            payload.update(pbg_mode="manual", pbg_percent=float(d["pbg_percent"]))
        if d.get("work_order_value") is not None:
            payload["work_order_value_override"] = float(d["work_order_value"])
        if existing:
            before = {k: existing.get(k) for k in payload}
            merged = {**existing, **payload}
            await self.d["update_work_order"](existing["id"], self.d["WorkOrderIn"](**merged),
                                              user=self.user)
            return existing["id"], False, before, payload
        created = await self.d["create_work_order"](self.d["WorkOrderIn"](**payload), user=self.user)
        wid = created.id if hasattr(created, "id") else created["id"]
        return wid, True, {}, payload

    async def target(self, row):
        d, refs = row["data"], row["refs"]
        year = str(d.get("target_year") or "")
        role, count = d.get("job_role") or "", int(d.get("target_count") or 0)
        existing = await self.db.batch_targets.find_one(
            {"project_id": refs["project_id"], "center_id": refs["center_id"], "target_year": year},
            {"_id": 0})
        if existing:
            roles = [dict(r) for r in (existing.get("job_role_targets") or [])]
            hit = next((r for r in roles if str(r.get("job_role")) == role), None)
            before = {"job_role_targets": existing.get("job_role_targets"),
                      "total_target": existing.get("total_target")}
            if hit:
                hit["count"] = count
            else:
                roles.append({"job_role": role, "count": count})
            total = sum(int(r.get("count") or 0) for r in roles)
            await self.db.batch_targets.update_one({"id": existing["id"]}, {"$set": {
                "job_role_targets": roles, "total_target": total,
                "remaining": max(0, total - int(existing.get("allocated") or 0)),
                "updated_at": now_iso()}})
            return existing["id"], False, before, {"job_role_targets": roles, "total_target": total}
        body = self.d["BatchTargetIn"](
            project_id=refs["project_id"], center_id=refs["center_id"],
            company_id=refs.get("company_id"), target_year=year, fy=refs.get("fy") or "",
            training_type=d.get("training_type") or "", state=refs.get("state") or d.get("state") or "",
            territory=refs.get("district") or d.get("territory") or "",
            job_role_targets=[{"job_role": role, "count": count}], total_target=count,
            remarks=d.get("remarks") or "")
        created = await self.d["create_batch_target"](body, user=self.user)
        return (created.id if hasattr(created, "id") else created["id"]), True, {}, body.model_dump()

    async def wo_target(self, row):
        """One job role of a Work Order -> its line in that centre's Target Allocation."""
        d, refs = row["data"], row["refs"]
        year = str(d.get("target_year") or refs.get("fy") or "")
        role = d.get("job_role") or ""
        count = int(d.get("target_count") or 0)
        line = {"job_role": role, "count": count, "qp_code": d.get("qp_code") or "",
                "sector": d.get("sector") or "", "sub_sector": d.get("sub_sector") or "",
                "category": d.get("category") or "", "nsqf_level": d.get("nsqf_level") or "",
                "course_hours": d.get("course_hours"), "cost_per_hour": d.get("cost_per_hour"),
                "boarding_cost_per_day": d.get("boarding_cost_per_day"),
                "total_boarding_cost": d.get("total_boarding_cost"),
                "total_classroom_fee": d.get("total_classroom_fee"),
                "total_fee": d.get("total_fee"),
                "work_order_id": refs.get("work_order_id") or "",
                "work_order_no": d.get("work_order_no") or ""}
        line = {k: v for k, v in line.items() if v not in (None, "")}
        existing = await self.db.batch_targets.find_one(
            {"project_id": refs.get("project_id"), "center_id": refs.get("center_id"),
             "target_year": year}, {"_id": 0})
        wo_key = (d.get("work_order_no") or "").replace(".", "_") or "manual"
        if existing:
            roles = [dict(r) for r in (existing.get("job_role_targets") or [])]
            hit = next((i for i, r in enumerate(roles)
                        if str(r.get("job_role") or "").strip().lower() == role.strip().lower()), None)
            before = {"job_role_targets": existing.get("job_role_targets"),
                      "total_target": existing.get("total_target")}
            created = hit is None
            if created:
                roles.append({**line, "by_work_order": {wo_key: count}})
            else:
                # each work order keeps its own contribution, so the same sheet can be
                # uploaded twice without inflating the target, and a second work order
                # for the same year adds to it.
                by_wo = dict(roles[hit].get("by_work_order") or {})
                if not by_wo and int(roles[hit].get("count") or 0):
                    by_wo = {"manual": int(roles[hit]["count"])}
                by_wo[wo_key] = count
                roles[hit] = {**roles[hit], **line, "by_work_order": by_wo,
                              "count": sum(int(v or 0) for v in by_wo.values())}
            total = sum(int(r.get("count") or 0) for r in roles)
            await self.db.batch_targets.update_one({"id": existing["id"]}, {"$set": {
                "job_role_targets": roles, "total_target": total,
                "remaining": max(0, total - int(existing.get("allocated") or 0)),
                "work_order_id": refs.get("work_order_id") or existing.get("work_order_id") or "",
                "updated_at": now_iso()}})
            return existing["id"], created, before, {"job_role_targets": roles,
                                                     "total_target": total}
        body = self.d["BatchTargetIn"](
            project_id=refs["project_id"], center_id=refs["center_id"],
            company_id=refs.get("company_id"), target_year=year, fy=refs.get("fy") or year,
            training_type="", state="", territory="",
            job_role_targets=[{**line, "by_work_order": {wo_key: count}}], total_target=count,
            remarks=d.get("remarks") or "")
        created = await self.d["create_batch_target"](body, user=self.user)
        tid = created.id if hasattr(created, "id") else created["id"]
        await self.db.batch_targets.update_one({"id": tid}, {"$set": {
            "work_order_id": refs.get("work_order_id") or ""}})
        return tid, True, {}, body.model_dump()

    async def batch(self, row):
        d, refs = row["data"], row["refs"]
        existing = await self.db.batches.find_one({"id": refs["batch_id"]}, {"_id": 0}) \
            if refs.get("batch_id") else None
        changes = _changes("batch", d, row["diffs"] if existing else [])
        if existing:
            before = {k: existing.get(k) for k in changes}
            if changes:
                await self.d["update_batch"](existing["id"], self.d["BatchIn"](**{**existing, **changes}),
                                             user=self.user)
            await self._link_external(self.db.batches, existing["id"], row["portal"],
                                      d.get("ext_batch_id") or "")
            return existing["id"], False, before, changes
        body = self.d["BatchIn"](
            project_id=refs["project_id"], center_id=refs["center_id"],
            company_id=refs.get("company_id"),
            work_order_id=refs.get("work_order_id") or None,
            name=d.get("batch_name") or d.get("ext_batch_id"),
            sdms_batch_id=d.get("ext_batch_id") or "",
            start_date=d.get("start_date") or "", end_date=d.get("end_date") or "",
            total_beneficiaries=int(d.get("batch_size") or d.get("enrolled_count") or 0),
            job_role=d.get("job_role") or "", training_type=d.get("training_type") or "",
            state=refs.get("state") or d.get("state") or "",
            territory=refs.get("district") or d.get("district") or "",
            target_year=str(d.get("target_year") or ""), fy_year=refs.get("fy") or "",
            uniform_cost=float(d.get("uniform_cost") or 0), description=d.get("remarks") or "")
        created = await self.d["create_batch"](body, user=self.user)
        bid = created.id if hasattr(created, "id") else created["id"]
        await self._link_external(self.db.batches, bid, row["portal"], d.get("ext_batch_id") or "")
        return bid, True, {}, body.model_dump()

    async def candidate(self, row):
        d, refs = row["data"], row["refs"]
        existing = await self.db.candidates.find_one(
            {"id": refs["candidate_id"], "is_deleted": {"$ne": True}}, {"_id": 0}) \
            if refs.get("candidate_id") else None
        if existing:
            changes = _changes("candidate", d, row["diffs"])
            before = {k: existing.get(k) for k in changes}
            if changes:
                await self.db.candidates.update_one({"id": existing["id"]}, {"$set": {
                    **changes, "updated_at": now_iso(), "updated_by": self.user["id"]}})
            await self._link_external(self.db.candidates, existing["id"], row["portal"],
                                      d.get("ext_candidate_id") or "")
            return existing["id"], False, before, changes
        body = self.d["BulkCandidateRow"](
            name=d.get("candidate_name") or d.get("ext_candidate_id"), mobile=d.get("mobile") or "",
            email=d.get("email") or "", gender=d.get("gender") or "", dob=d.get("dob") or "",
            father_name=d.get("father_name") or "", address=d.get("address") or "",
            job_role=d.get("job_role") or "")
        created = await self.d["add_batch_candidate"](refs["batch_id"], body, user=self.user)
        cid = created["candidate"]["id"] if isinstance(created, dict) else created.id
        upd = {"external_ids": {row["portal"]: d.get("ext_candidate_id") or ""}}
        if d.get("enrollment_date"):
            upd["enrollment_date"] = d["enrollment_date"]
        if d.get("category"):
            upd["category"] = d["category"]
        await self.db.candidates.update_one({"id": cid}, {"$set": upd})
        self.touched_batches.add(refs["batch_id"])
        return cid, True, {}, body.model_dump()

    async def certification(self, row):
        d, refs = row["data"], row["refs"]
        cand = await self.db.candidates.find_one({"id": refs["candidate_id"]}, {"_id": 0})
        before = {k: cand.get(k) for k in ("certificate_no", "certificate_date", "certified")}
        upd = {"certificate_no": d["certificate_number"],
               "certificate_date": d.get("certificate_date") or "",
               "certified": True, "certificate_updated_at": now_iso(),
               "certificate_updated_by": self.user["id"]}
        await self.db.candidates.update_one({"id": cand["id"]}, {"$set": upd})
        if cand.get("batch_id"):
            self.touched_batches.add(cand["batch_id"])
        return cand["id"], False, before, upd

    async def reconcile(self, row):
        """Milestone / payment: compare the portal figure with Mashara's own and store it."""
        d, refs = row["data"], row["refs"]
        entity = row["entity"]
        mashara, ref_label = 0.0, ""
        if entity == "milestone":
            ms = _ms(d.get("milestone"))
            inv = await self.db.invoices.find_one(
                {"batch_id": refs.get("batch_id"), "milestone_type": ms,
                 "status": {"$nin": ["cancelled"]}},
                {"_id": 0, "invoice_no": 1, "gross_amount": 1, "net_payable": 1}, sort=[("created_at", -1)])
            if inv:
                mashara, ref_label = float(inv.get("gross_amount") or 0), inv.get("invoice_no") or ""
            else:
                legacy = await self.db.batch_payments.find_one(
                    {"batch_id": refs.get("batch_id"), "milestone": ms}, {"_id": 0, "amount": 1})
                if legacy:
                    mashara, ref_label = float(legacy.get("amount") or 0), "Programs milestone"
            portal_amount = float(d.get("approved_amount") or d.get("claimed_amount") or 0)
        else:
            rec = await self.db.income_receipts.find_one(
                {"reference_no": d.get("payment_reference")}, {"_id": 0, "amount": 1, "receipt_no": 1})
            if rec:
                mashara, ref_label = float(rec.get("amount") or 0), rec.get("receipt_no") or ""
            portal_amount = float(d.get("amount_received") or 0)
        diff = round(portal_amount - mashara, 2)
        doc = {
            "id": row["id"], "job_id": self.job["id"], "company_id": self.job.get("company_id"),
            "entity": entity, "portal": row["portal"], "report_key": row["report_key"],
            "external_id": row["ext_key"], "center_id": refs.get("center_id"),
            "batch_id": refs.get("batch_id"), "work_order_id": refs.get("work_order_id"),
            "milestone": _ms(d.get("milestone")) if d.get("milestone") else "",
            "portal_amount": round(portal_amount, 2), "mashara_amount": round(mashara, 2),
            "difference": diff, "matched": abs(diff) < 1.0,
            "mashara_reference": ref_label, "portal_reference": d.get("payment_reference")
            or d.get("invoice_number") or "",
            "portal_date": d.get("payment_date") or d.get("milestone_date") or "",
            "tds_deducted": float(d.get("tds_deducted") or 0),
            "other_deduction": float(d.get("other_deduction") or 0),
            "candidate_count": int(d.get("candidate_count") or 0),
            "status": "matched" if abs(diff) < 1.0 else "difference",
            "remarks": d.get("remarks") or "", "created_at": now_iso(),
            "created_by": self.user["id"],
        }
        await self.db.pi_recon.update_one({"entity": entity, "portal": row["portal"],
                                           "external_id": row["ext_key"]},
                                          {"$set": doc}, upsert=True)
        return row["id"], True, {}, {"portal_amount": doc["portal_amount"],
                                     "mashara_amount": doc["mashara_amount"],
                                     "difference": diff}

    async def bank_guarantee(self, row):
        d, refs = row["data"], row["refs"]
        payload = {"work_order_id": refs["work_order_id"], "bg_number": d["bg_number"],
                   "issued_by": d["issued_by"], "amount": float(d["amount"]),
                   "date_of_issuance": d["date_of_issuance"], "valid_till": d["valid_till"],
                   "bg_claim_expiry_date": d["bg_claim_expiry_date"],
                   "applicant": d.get("applicant") or "", "in_favour_of": d.get("in_favour_of") or "",
                   "location": d.get("location") or "",
                   "remarks": (d.get("remarks") or "") + " · Imported from JSDMS BG Report"}
        created = await self.d["create_bank_guarantee"](payload, user=self.user)
        bid = created["id"] if isinstance(created, dict) else created.id
        return bid, True, {}, payload

    # ------------------------------------------------------------------ grouped entities
    async def assessment_group(self, rows):
        done = []
        by_batch = {}
        for r in rows:
            by_batch.setdefault(r["refs"].get("batch_id"), []).append(r)
        for bid, group in by_batch.items():
            if not bid:
                for r in group:
                    done.append((r, None, "This candidate's batch could not be determined."))
                continue
            payload = {"rows": [{"candidate_id": r["refs"]["candidate_id"],
                                 "status": r["data"]["assessment_status"],
                                 "marks": r["data"].get("marks"),
                                 "remarks": r["data"].get("remarks")} for r in group]}
            try:
                await self.d["bulk_assess"](bid, payload, user=self.user)
                for r in group:
                    done.append((r, r["refs"]["candidate_id"], ""))
            except Exception as e:  # noqa: BLE001
                for r in group:
                    done.append((r, None, str(getattr(e, "detail", e))))
        return done

    async def placement_group(self, rows):
        done, by_batch = [], {}
        for r in rows:
            by_batch.setdefault(r["refs"].get("batch_id"), []).append(r)
        for bid, group in by_batch.items():
            if not bid:
                for r in group:
                    done.append((r, None, "This candidate's batch could not be determined."))
                continue
            payload = {"rows": []}
            for r in group:
                line = {"candidate_id": r["refs"]["candidate_id"]}
                for fkey, dbkey in ERP_FIELDS["placement"].items():
                    if r["data"].get(fkey) not in (None, ""):
                        line[dbkey] = r["data"][fkey]
                payload["rows"].append(line)
            try:
                await self.d["bulk_place"](bid, payload, user=self.user)
                for r in group:
                    done.append((r, r["refs"]["candidate_id"], ""))
            except Exception as e:  # noqa: BLE001
                for r in group:
                    done.append((r, None, str(getattr(e, "detail", e))))
        return done

    async def attendance_group(self, rows):
        done, groups = [], {}
        for r in rows:
            key = (r["refs"].get("batch_id"), r["data"]["attendance_date"],
                   r["data"]["attendance_status"])
            groups.setdefault(key, []).append(r)
        for (bid, day, status), group in groups.items():
            if not bid:
                for r in group:
                    done.append((r, None, "This candidate's batch could not be determined."))
                continue
            payload = {"dates": [day], "status": status, "overwrite": False,
                       "candidate_ids": [r["refs"]["candidate_id"] for r in group]}
            try:
                await self.d["mark_attendance"](bid, payload, user=self.user)
                for r in group:
                    done.append((r, r["refs"]["candidate_id"], ""))
            except Exception as e:  # noqa: BLE001
                for r in group:
                    done.append((r, None, str(getattr(e, "detail", e))))
        return done


SINGLE = {"work_order": "work_order", "target": "target", "wo_target": "wo_target",
          "batch": "batch", "candidate": "candidate",
          "certification": "certification", "bank_guarantee": "bank_guarantee",
          "milestone": "reconcile", "payment": "reconcile"}
GROUPED = {"assessment": "assessment_group", "placement": "placement_group",
           "attendance": "attendance_group"}


async def commit(db, deps, user: dict, job: dict, rows: list) -> dict:
    """Write the approved rows, in dependency order. Returns a counter summary."""
    c = Committer(db, deps, user, job)
    counters = {"created": 0, "updated": 0, "skipped": 0, "failed": 0, "reconciled": 0}
    rows = sorted(rows, key=lambda r: (r["dep_order"], r["row_no"]))
    by_entity: dict = {}
    for r in rows:
        by_entity.setdefault((r["dep_order"], r["entity"]), []).append(r)

    async def finish(row, internal_id, created, before, after, error=""):
        if error:
            counters["failed"] += 1
            await db.pi_rows.update_one({"id": row["id"]}, {"$set": {
                "decision": "failed", "commit": {"error": error[:400], "at": now_iso()}}})
            return
        if row["entity"] in catalog.FINANCIAL_ENTITIES:
            counters["reconciled"] += 1
        elif created:
            counters["created"] += 1
        else:
            counters["updated"] += 1
        await c._identity(row, internal_id, created)
        c.remember(row, internal_id)
        await db.pi_rows.update_one({"id": row["id"]}, {"$set": {
            "decision": "committed",
            "commit": {"internal_id": internal_id, "created": created, "before": before,
                       "after": after, "at": now_iso()}}})
        await db.portal_sync_audit.insert_one({
            "id": f"imp-{row['id']}", "at": now_iso(), "by": user["id"],
            "by_name": user.get("name") or user.get("email"), "source": "import",
            "action": "import_create" if created else "import_update",
            "entity": row["entity"], "internal_id": internal_id, "portal": row["portal"],
            "account_id": None, "company_id": job.get("company_id"), "ext_key": row["ext_key"],
            "record_id": row["id"], "job_id": job["id"], "report_key": row["report_key"],
            "changes": [{"field": k, "label": k, "before": before.get(k, ""), "after": v}
                        for k, v in (after or {}).items()],
            "note": f"Excel import · {catalog.BY_KEY[row['report_key']]['label']}",
        })

    for key in sorted(by_entity):
        entity = key[1]
        group = by_entity[key]
        if entity in GROUPED:
            ok_rows = []
            for row in group:
                blocked = await c.resolve_links(row)
                if blocked:
                    await finish(row, "", False, {}, {}, blocked)
                else:
                    ok_rows.append(row)
            for row, internal_id, err in await getattr(c, GROUPED[entity])(ok_rows):
                after = {k: v for k, v in row["data"].items() if k in ERP_FIELDS.get(entity, {})}
                await finish(row, internal_id or "", row["status"] == "new", {}, after, err)
            continue
        for row in group:
            try:
                blocked = await c.resolve_links(row)
                if blocked:
                    await finish(row, "", False, {}, {}, blocked)
                    continue
                internal_id, created, before, after = await getattr(c, SINGLE[entity])(row)
                await finish(row, internal_id, created, before, after)
            except Exception as e:  # noqa: BLE001
                await finish(row, "", False, {}, {}, str(getattr(e, "detail", e)) or type(e).__name__)
    for bid in c.touched_batches:
        try:
            await deps["resync_assessment"](bid)
        except Exception:  # noqa: BLE001
            pass
    return counters


# ---------------------------------------------------------------- rollback
SOFT_DELETE = {"candidate": "candidates", "bank_guarantee": "bank_guarantees"}
COLLECTION = {"work_order": "work_orders", "target": "batch_targets", "batch": "batches",
              "wo_target": "batch_targets",
              "candidate": "candidates", "bank_guarantee": "bank_guarantees"}


async def rollback(db, deps, user: dict, job: dict, reason: str) -> dict:
    """Undo an import where it is still safe to do so.

    Field updates are put back only when the stored value is still the one this import
    wrote — a later legitimate edit is never overwritten. Records this import created are
    withdrawn only in collections that support withdrawal; the rest are listed so they can
    be removed in their own module. Financial postings are never reversed here.
    """
    out = {"reverted": 0, "withdrawn": 0, "kept": 0, "manual": [], "skipped_changed": 0}
    rows = await db.pi_rows.find({"job_id": job["id"], "decision": "committed"},
                                 {"_id": 0}).to_list(50000)
    rows.sort(key=lambda r: -r["dep_order"])
    for r in rows:
        cm = r.get("commit") or {}
        entity, iid = r["entity"], cm.get("internal_id")
        if entity in catalog.FINANCIAL_ENTITIES:
            await db.pi_recon.update_one({"id": r["id"]}, {"$set": {
                "status": "withdrawn", "withdrawn_at": now_iso(), "withdrawn_by": user["id"]}})
            out["withdrawn"] += 1
        elif cm.get("created") and entity in SOFT_DELETE:
            await db[SOFT_DELETE[entity]].update_one({"id": iid}, {"$set": {
                "is_deleted": True, "deleted_at": now_iso(), "deleted_by": user["id"],
                "delete_reason": f"Import rolled back: {reason}"[:300]}})
            out["withdrawn"] += 1
        elif cm.get("created") and entity in COLLECTION:
            await db[COLLECTION[entity]].update_one({"id": iid}, {"$set": {
                "import_rolled_back": True, "import_rollback_at": now_iso(),
                "import_rollback_by": user["id"]}})
            out["manual"].append({"entity": entity, "internal_id": iid,
                                  "label": r.get("existing_label") or r["ext_key"],
                                  "module": catalog.MODULES.get(entity, entity)})
            out["kept"] += 1
        elif entity in COLLECTION:
            doc = await db[COLLECTION[entity]].find_one({"id": iid}, {"_id": 0})
            if not doc:
                continue
            restore = {k: v for k, v in (cm.get("before") or {}).items()
                       if str(doc.get(k)) == str((cm.get("after") or {}).get(k))}
            changed_since = [k for k in (cm.get("after") or {})
                             if str(doc.get(k)) != str((cm.get("after") or {}).get(k))]
            if restore:
                await db[COLLECTION[entity]].update_one({"id": iid}, {"$set": {
                    **restore, "updated_at": now_iso(), "updated_by": user["id"]}})
                out["reverted"] += 1
            if changed_since:
                out["skipped_changed"] += 1
        else:
            out["manual"].append({"entity": entity, "internal_id": iid,
                                  "label": r.get("existing_label") or r["ext_key"],
                                  "module": catalog.MODULES.get(entity, entity)})
            out["kept"] += 1
        await db.pi_rows.update_one({"id": r["id"]}, {"$set": {"decision": "rolled_back"}})
        if r["ext_key"].strip("|"):
            await db.pi_identity.update_one(
                {"entity": entity, "portal": r["portal"], "external_id": r["ext_key"]},
                {"$set": {"rolled_back_at": now_iso()}})
    await db.portal_sync_audit.insert_one({
        "id": f"imp-rb-{job['id']}", "at": now_iso(), "by": user["id"],
        "by_name": user.get("name") or user.get("email"), "source": "import",
        "action": "import_rollback", "entity": "job", "internal_id": job["id"],
        "portal": job.get("portal_hint") or "", "company_id": job.get("company_id"),
        "ext_key": "", "record_id": job["id"], "job_id": job["id"],
        "changes": [], "note": f"Import rolled back · {reason}"[:400]})
    return out
