"""Live ERP master data: what a user is allowed to see, and how a portal value finds it.

Everything here reads the same collections the rest of the ERP writes — there is no
copy of any master inside the import module. A value that cannot be resolved inside the
user's own company and centers is never guessed: the row goes to Pending Mapping.
"""
import re

from .mapping import norm

IGNORE = "__ignore__"   # an administrator chose "import these rows without this value"

KIND_LABEL = {
    "company": "Company", "center": "Training Center", "project": "Project", "partner": "Partner",
    "work_order": "Work Order", "job_role": "Job Role", "batch": "Batch", "candidate": "Candidate",
    "fy": "Financial Year", "state": "State", "district": "District", "status": "Status",
}


class Masters:
    """Master lookups for one company scope. Built once per import job."""

    def __init__(self, db, company_ids: list, center_ids, fy_values: list):
        self.db = db
        self.company_ids = list(company_ids or [])
        self.center_ids = None if center_ids is None else list(center_ids)
        self.fy_values = list(fy_values or [])
        self.data: dict = {}
        self.links: dict = {}
        self._index: dict = {}
        self._ambig: dict = {}

    # ------------------------------------------------------------------ loading
    async def load(self, portal: str = ""):
        db = self.db
        cq = {"id": {"$in": self.company_ids}} if self.company_ids else {}
        companies = await db.companies.find(cq, {"_id": 0, "id": 1, "name": 1,
                                                 "company_code": 1}).to_list(500)
        centre_q = {}
        if self.center_ids is not None:
            centre_q["id"] = {"$in": self.center_ids}
        centers = await db.centers.find(centre_q, {"_id": 0, "id": 1, "name": 1, "center_code": 1,
                                                   "state": 1, "city": 1, "company_id": 1,
                                                   "mappings": 1}).to_list(3000)
        if self.company_ids:
            centers = [c for c in centers if not c.get("company_id")
                       or c["company_id"] in self.company_ids
                       or any(m.get("company_id") in self.company_ids for m in (c.get("mappings") or []))]
        cids = [c["id"] for c in centers]
        projects = await db.projects.find({}, {"_id": 0, "id": 1, "name": 1,
                                               "entity_uid": 1}).to_list(2000)
        partners = await db.partners.find({}, {"_id": 0, "id": 1, "name": 1,
                                               "entity_uid": 1}).to_list(2000)
        wo_q = {"center_id": {"$in": cids}} if self.center_ids is not None else {}
        if self.company_ids:
            wo_q = {"$and": [wo_q or {}, {"$or": [{"company_id": {"$in": self.company_ids}},
                                                  {"company_id": {"$in": [None, ""]}}]}]}
        work_orders = await db.work_orders.find(wo_q, {
            "_id": 0, "id": 1, "wo_number": 1, "loi_number": 1, "project_id": 1, "center_id": 1,
            "company_id": 1, "fy": 1, "status": 1, "expiry_date": 1}).to_list(5000)
        roles = await db.job_role_master.find({}, {"_id": 0, "id": 1, "name": 1, "qp_code": 1,
                                                   "active": 1}).to_list(5000)
        self.data = {
            "company": [{"id": c["id"], "code": c.get("company_code") or "", "name": c.get("name") or ""}
                        for c in companies],
            "center": [{"id": c["id"], "code": c.get("center_code") or "", "name": c.get("name") or "",
                        "state": c.get("state") or "", "district": c.get("city") or "",
                        "company_id": c.get("company_id") or ""} for c in centers],
            "project": [{"id": p["id"], "code": p.get("entity_uid") or "", "name": p.get("name") or ""}
                        for p in projects],
            "partner": [{"id": p["id"], "code": p.get("entity_uid") or "", "name": p.get("name") or ""}
                        for p in partners],
            "work_order": [{"id": w["id"], "code": w.get("wo_number") or "",
                            "name": w.get("wo_number") or "", "loi": w.get("loi_number") or "",
                            "project_id": w.get("project_id") or "", "center_id": w.get("center_id") or "",
                            "company_id": w.get("company_id") or "", "fy": w.get("fy") or "",
                            "status": w.get("status") or ""} for w in work_orders],
            "job_role": [{"id": r["id"], "code": r.get("qp_code") or "", "name": r.get("name") or ""}
                         for r in roles if r.get("active") is not False],
            "fy": [{"id": v, "code": v, "name": v} for v in self.fy_values],
            "state": [{"id": s, "code": s, "name": s} for s in sorted(
                {c.get("state") for c in centers if c.get("state")})],
            "district": [{"id": s, "code": s, "name": s} for s in sorted(
                {c.get("city") for c in centers if c.get("city")})],
        }
        self._ambig = {}
        index = {}
        for k, v in self.data.items():
            self._ambig[k] = set()
            idx, dup = {}, set()
            for r in v:
                for key in (r["id"], r.get("code"), r.get("name"), r.get("loi")):
                    nk = norm(key)
                    if not nk:
                        continue
                    if nk in idx:
                        if idx[nk] != r["id"]:
                            dup.add(nk)
                        continue
                    idx[nk] = r["id"]
            for nk in dup:
                idx.pop(nk, None)
            self._ambig[k] = dup
            index[k] = idx
        self._index = index
        if portal:
            await self.load_links(portal)

    def why(self, kind: str, value) -> str:
        """Why a value did not resolve: nothing matched, or more than one record did."""
        return "ambiguous" if norm(value) in self._ambig.get(kind, set()) else "not_found"

    def suggest(self, kind: str, value, limit: int = 5) -> list:
        """Close matches for a value that did not resolve. Never applied automatically."""
        from difflib import SequenceMatcher
        n = norm(value)
        if not n:
            return []
        out = []
        for r in self.data.get(kind, []):
            best = max((SequenceMatcher(None, n, norm(x)).ratio()
                        for x in (r.get("code"), r.get("name")) if x), default=0.0)
            if best >= 0.62:
                out.append({"id": r["id"], "label": r.get("name") or r.get("code") or r["id"],
                            "sub": r.get("code") or "", "score": round(best, 3)})
        out.sort(key=lambda x: -x["score"])
        return out[:limit]

    async def load_links(self, portal: str):
        """Administrator-confirmed links between a portal's own value and a Mashara master."""
        q = {"portal": {"$in": [portal, ""]}}
        if self.company_ids:
            q["company_id"] = {"$in": self.company_ids + [""]}
        self.links = {}
        async for d in self.db.pi_master_links.find(q, {"_id": 0}):
            self.links[(d["kind"], d["source_norm"])] = d["internal_id"]

    # ------------------------------------------------------------------ resolving
    def resolve(self, kind: str, value) -> str:
        """Internal id for a portal value, or '' when it cannot be resolved with certainty."""
        v = str(value or "").strip()
        if not v or kind not in self._index:
            return ""
        n = norm(v)
        hit = self.links.get((kind, n))
        if hit == IGNORE:
            return ""
        if hit and any(r["id"] == hit for r in self.data.get(kind, [])):
            return hit
        if kind == "fy":
            m = re.match(r"^(\d{4})\s*[-/]\s*(\d{2,4})$", v)
            if m:
                n = norm(f"{m.group(1)}-{m.group(2)[-2:]}")
            elif re.fullmatch(r"\d{4}", v):
                n = norm(f"{v}-{str(int(v) + 1)[-2:]}")
        return self._index[kind].get(n, "")

    def label(self, kind: str, internal_id: str) -> str:
        for r in self.data.get(kind, []):
            if r["id"] == internal_id:
                return r.get("name") or r.get("code") or internal_id
        return internal_id or ""

    def row(self, kind: str, internal_id: str) -> dict:
        for r in self.data.get(kind, []):
            if r["id"] == internal_id:
                return r
        return {}

    def options(self, kind: str, q: str = "", limit: int = 40) -> list:
        rows = self.data.get(kind, [])
        if q.strip():
            n = norm(q)
            rows = [r for r in rows if n in norm(f"{r.get('code')} {r.get('name')}")]
        return [{"id": r["id"], "label": r.get("name") or r.get("code") or r["id"],
                 "sub": r.get("code") or ""} for r in rows[:limit]]

    # --- batches and candidates are far too many to hold in memory: they are looked up
    #     straight from the collections, always inside the centers this user may touch.
    def _center_filter(self) -> dict:
        if self.center_ids is None:
            return {}
        return {"center_id": {"$in": [c["id"] for c in self.data.get("center", [])]
                                     or self.center_ids}}

    async def big_options(self, kind: str, q: str = "", limit: int = 40) -> list:
        rx = {"$regex": re.escape(q.strip()), "$options": "i"} if q.strip() else None
        if kind == "batch":
            qry = dict(self._center_filter())
            if rx:
                qry["$or"] = [{"name": rx}, {"sdms_batch_id": rx}]
            docs = await self.db.batches.find(qry, {"_id": 0, "id": 1, "name": 1, "start_date": 1,
                                                    "sdms_batch_id": 1}).sort(
                "created_at", -1).to_list(limit)
            return [{"id": d["id"], "label": d.get("name") or d["id"],
                     "sub": f"{d.get('sdms_batch_id') or ''} {d.get('start_date') or ''}".strip()}
                    for d in docs]
        if kind == "candidate":
            qry = {"is_deleted": {"$ne": True}, **self._center_filter()}
            if rx:
                qry["$or"] = [{"name": rx}, {"candidate_id": rx}, {"mobile": rx}]
            docs = await self.db.candidates.find(qry, {"_id": 0, "id": 1, "name": 1,
                                                       "candidate_id": 1, "mobile": 1}).sort(
                "name", 1).to_list(limit)
            return [{"id": d["id"], "label": d.get("name") or d["id"],
                     "sub": f"{d.get('candidate_id') or ''} {d.get('mobile') or ''}".strip()}
                    for d in docs]
        return []

    async def verify_big(self, kind: str, internal_id: str) -> dict:
        coll = {"batch": self.db.batches, "candidate": self.db.candidates}.get(kind)
        if coll is None:
            return {}
        doc = await coll.find_one({"id": internal_id, "is_deleted": {"$ne": True}},
                                  {"_id": 0, "id": 1, "name": 1, "center_id": 1})
        if not doc:
            return {}
        if self.center_ids is not None and doc.get("center_id") not in set(self.center_ids):
            return {}
        return doc

    def sheet_rows(self, kind: str) -> list:
        """[[code, name]] for the Master Data worksheet of a template."""
        return [[r.get("code") or r.get("name") or r["id"], r.get("name") or ""]
                for r in self.data.get(kind, [])]


async def build(db, deps, user: dict, company_ids=None):
    """Masters for the signed-in user: their companies and the centers they may touch."""
    await deps["enrich_user"](user)
    role = user.get("role")
    if role in ("admin", "super_admin"):
        comps = list(company_ids or [])
    else:
        own = user.get("company_id")
        comps = [own] if own else []
        if company_ids:
            comps = [c for c in comps if c in company_ids] or comps
    centers = deps["scoped_center_ids"](user)
    fy = deps["fy_values"]()
    m = Masters(db, comps, centers, fy)
    return m
