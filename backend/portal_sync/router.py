"""HTTP API for External Portal Synchronization (mounted by server.py)."""
import asyncio
import io
import os
import re
import subprocess
import sys
from datetime import timedelta, timezone
from pathlib import Path
from typing import List, Optional

import httpx
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from . import alerts, ingest, store
from .common import (DATA_TYPE_LABELS, DATA_TYPES, PORTALS, USER_AGENT, WORKER_STALE_SECONDS, dec, enc,
                     PROXY_TRIES, REFUSED_MSG, friendly_error, new_id, now_iso, origin_of, parse_iso, proxy_for, proxy_urls,
                     utcnow,
                     validate_portal_url)

SIDH_ADMIN_PROBE = "https://admin.skillindiadigital.gov.in/favicon.ico"

BACKEND_DIR = Path(__file__).resolve().parent.parent
WORKER_LOG = "/var/log/supervisor/portal_worker.log" if os.access("/var/log/supervisor", os.W_OK) \
    else "/tmp/portal_worker.log"
ADMIN_ROLES = {"admin", "super_admin", "company_admin"}
BATCH_VIEW_ALL = {"admin", "super_admin", "manager", "senior_manager", "hr", "accountant"}
MAX_UPLOAD = 20 * 1024 * 1024
_worker_proc = None


class AccountIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    portal: str
    label: str = Field(min_length=1, max_length=80)
    login_id: str = ""
    password: str = ""
    portal_url: str = ""
    account_type: str = ""
    company_id: str
    partner_id: Optional[str] = None
    project_id: Optional[str] = None
    state: str = ""
    district: str = ""
    center_id: Optional[str] = None
    work_order_id: Optional[str] = None
    authorised: bool = False


class AutoSyncIn(BaseModel):
    enabled: bool
    interval_hours: int = Field(default=6, ge=1, le=168)


class ActionIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    type: str
    x: Optional[float] = None
    y: Optional[float] = None
    text: Optional[str] = None
    key: Optional[str] = None
    dy: Optional[float] = None
    w: Optional[int] = None
    h: Optional[int] = None
    data_type: Optional[str] = None
    remember: bool = False
    follow_pages: bool = True
    sel: Optional[str] = None
    value: Optional[str] = None
    auto: Optional[bool] = None


class IdsIn(BaseModel):
    ids: List[str]
    fields: Optional[dict] = None
    reason: str = ""


class LinkIn(BaseModel):
    internal_id: str


class CreateIn(BaseModel):
    project_id: Optional[str] = None
    center_id: Optional[str] = None


class MapIn(BaseModel):
    table_idx: int
    data_type: str
    column_map: dict = Field(default_factory=dict)


class PortalUrlIn(BaseModel):
    base_url: str


LIVE_ACTIONS = {"click", "type", "key", "scroll", "fill_login", "fill_password", "back", "reload", "save",
                "close", "read_tables", "select", "set_remember", "set_auto", "resize"}


def build_routers(deps: dict):
    db = deps["db"]
    get_current_user = deps["get_current_user"]
    r = APIRouter(prefix="/api/portal-sync")
    cron = APIRouter()

    # ------------------------------------------------------------ access
    async def admin_user(user: dict = Depends(get_current_user)) -> dict:
        if user.get("role") not in ADMIN_ROLES:
            raise HTTPException(403, "Only Admins can manage portal synchronization.")
        return user

    def is_super(u: dict) -> bool:
        return u.get("role") in ("admin", "super_admin")

    def cq(u: dict) -> dict:
        return {} if is_super(u) else {"company_id": u.get("company_id") or "__none__"}

    async def get_account(aid: str, user: dict) -> dict:
        a = await db.portal_accounts.find_one({"id": aid, "deleted": {"$ne": True}, **cq(user)}, {"_id": 0})
        if not a:
            raise HTTPException(404, "Portal account not found")
        return a

    async def get_record(rid: str, user: dict) -> dict:
        rec = await db.portal_records.find_one({"id": rid, **cq(user)}, {"_id": 0})
        if not rec:
            raise HTTPException(404, "Record not found")
        return rec

    # ------------------------------------------------------------ worker
    async def worker_state() -> dict:
        lock = await db.portal_worker.find_one({"_id": "lock"}) or {}
        hb = lock.get("heartbeat_at")
        if hb and hb.tzinfo is None:
            hb = hb.replace(tzinfo=timezone.utc)
        alive = bool(hb and (utcnow() - hb).total_seconds() < WORKER_STALE_SECONDS)
        return {"alive": alive, "browser_ok": lock.get("browser_ok"), "browser_detail": lock.get("browser_detail") or ""}

    async def ensure_worker() -> None:
        global _worker_proc
        if (await worker_state())["alive"]:
            return
        if _worker_proc is not None and _worker_proc.poll() is None:
            return
        logf = open(WORKER_LOG, "ab")
        _worker_proc = subprocess.Popen(
            [sys.executable, "-m", "portal_sync.worker"], cwd=str(BACKEND_DIR),
            stdout=logf, stderr=logf, start_new_session=True, env=os.environ.copy())

    async def enqueue(jtype: str, account: dict, user_id: str, **extra) -> dict:
        job = {"id": new_id(), "type": jtype, "priority": {"login": 0, "test": 1}.get(jtype, 2),
               "account_id": account["id"], "portal": account["portal"], "status": "queued",
               "created_at": now_iso(), "created_by": user_id, **extra}
        await db.portal_jobs.insert_one(dict(job))
        await ensure_worker()
        return job

    async def enqueue_sync(account: dict, user_id: str, source: str) -> dict:
        active = await db.portal_jobs.find_one(
            {"account_id": account["id"], "type": "sync", "status": {"$in": ["queued", "running"]}}, {"_id": 0})
        if active:
            return active
        run = await store.create_run(db, account, source, trigger_by=user_id, status="queued")
        await db.portal_runs.update_one({"id": run["id"]}, {"$set": {
            "progress": {"stage": "queued", "message": "Waiting for the background browser"}}})
        await db.portal_accounts.update_one({"id": account["id"]}, {"$set": {
            "sync_state": "queued", "state_message": "", "last_sync_at": now_iso()}})
        return await enqueue("sync", account, user_id, run_id=run["id"])

    # ------------------------------------------------------------ portals + reachability
    async def portal_url(portal: str) -> str:
        s = await db.portal_settings.find_one({"portal": portal}, {"_id": 0})
        return (s or {}).get("base_url") or PORTALS[portal]["default_url"]

    async def effective_url(account: dict) -> str:
        return account.get("portal_url") or await portal_url(account["portal"])

    async def check_reach(url: str) -> dict:
        try:
            validate_portal_url(url)
        except ValueError as e:
            res = {"reachable": False, "detail": str(e)}
        else:
            res = None
            via = await proxy_for(url)
            proxy = {"proxy": via} if via else {}
            verify, tries = True, 0
            while res is None:
                try:
                    async with httpx.AsyncClient(timeout=20, follow_redirects=True, verify=verify,
                                                 headers={"User-Agent": USER_AGENT}, **proxy) as c:
                        resp = await c.get(url)
                    res = {"reachable": resp.status_code < 500,
                           "detail": "" if resp.status_code < 500 else "The portal returned an error page."}
                except httpx.ProxyError as e:
                    tries += 1
                    if tries < PROXY_TRIES:
                        await asyncio.sleep(0.4 * tries)
                        continue
                    res = {"reachable": False, "detail": friendly_error(f"{type(e).__name__} {e}")}
                except httpx.ConnectError as e:
                    if verify and "certificate" in str(e).lower():
                        verify = False
                        continue
                    res = {"reachable": False, "detail": friendly_error(f"{type(e).__name__} {e}")}
                except Exception as e:  # noqa: BLE001
                    res = {"reachable": False, "detail": friendly_error(f"{type(e).__name__} {e}")}
            res.update(via="india" if via else "direct", connection=proxy_urls().index(via) + 1 if via else 0,
                       refused=bool(proxy_urls()) and not via)
            if res["refused"] and not res["reachable"]:
                res["detail"] = REFUSED_MSG
        await db.portal_reach.update_one({"origin": origin_of(url)}, {"$set": {
            **res, "url": url, "checked_at": now_iso()}}, upsert=True)
        return res

    def display_status(a: dict) -> str:
        if a.get("sync_state") in ("queued", "syncing"):
            return "syncing"
        if a.get("session_status", "none") == "none":
            return "awaiting_login"
        if a.get("session_status") == "expired":
            return "session_expired"
        if a.get("sync_state") == "paused":
            return "paused"
        if a.get("sync_state") == "failed":
            return "failed"
        return "connected"

    def hint(login_id: str) -> str:
        return login_id if len(login_id) <= 4 else f"{login_id[:2]}{'•' * 4}{login_id[-2:]}"

    def account_view(a: dict) -> dict:
        keys = ["id", "portal", "label", "portal_url", "account_type", "company_id", "partner_id", "project_id",
                "state", "district", "center_id", "work_order_id", "session_status", "session_saved_at",
                "session_checked_at", "auto_sync", "interval_hours", "next_sync_at", "last_sync_at",
                "last_success_at", "sync_state", "state_message", "created_at"]
        v = {k: a.get(k) for k in keys}
        v["login_id_hint"] = hint(dec(a.get("login_id_enc") or "")) if a.get("login_id_enc") else ""
        v["has_password"] = bool(a.get("password_enc"))
        v["status"] = display_status(a)
        return v

    @r.get("/meta")
    async def meta(_: dict = Depends(admin_user)):
        return {
            "portals": [{"key": k, **v} for k, v in PORTALS.items()],
            "data_types": [{"key": k, "label": DATA_TYPE_LABELS[k]} for k in DATA_TYPES],
            "fields": {dt: [{"field": f, "label": ingest.FIELD_LABELS.get(f, f),
                             "required": f in ingest.REQUIRED[dt]} for f in ingest.TYPE_FIELDS[dt]]
                       for dt in DATA_TYPES},
        }

    @r.get("/overview")
    async def overview(user: dict = Depends(admin_user)):
        accounts = await db.portal_accounts.find({"deleted": {"$ne": True}, **cq(user)}, {"_id": 0}).sort(
            "created_at", 1).to_list(500)
        ids = [a["id"] for a in accounts]
        last_runs, recipes = {}, {}
        async for run in db.portal_runs.aggregate([
                {"$match": {"account_id": {"$in": ids}}}, {"$sort": {"started_at": -1}},
                {"$group": {"_id": "$account_id", "run": {"$first": "$$ROOT"}}}]):
            run["run"].pop("_id", None)
            last_runs[run["_id"]] = run["run"]
        async for g in db.portal_recipes.aggregate([
                {"$match": {"account_id": {"$in": ids}, "deleted": {"$ne": True}}},
                {"$group": {"_id": "$account_id", "types": {"$addToSet": "$data_type"}}}]):
            recipes[g["_id"]] = sorted(g["types"])
        reach = {d["origin"]: d async for d in db.portal_reach.find({}, {"_id": 0})}
        live = await db.portal_live.find_one({"status": {"$in": ["starting", "live"]}}, {"_id": 0, "id": 1, "account_id": 1})
        portals = []
        for key, info in PORTALS.items():
            base = await portal_url(key)
            accs = []
            for a in accounts:
                if a["portal"] != key:
                    continue
                v = account_view(a)
                url = a.get("portal_url") or base
                rc = reach.get(origin_of(url)) or {}
                v.update({"effective_url": url, "reachable": rc.get("reachable"), "reach_detail": rc.get("detail") or "",
                          "last_run": last_runs.get(a["id"]), "recipe_types": recipes.get(a["id"], []),
                          "live_session_id": live["id"] if live and live["account_id"] == a["id"] else None})
                accs.append(v)
            rc = reach.get(origin_of(base)) or {}
            succ = [a["last_success_at"] for a in accs if a.get("last_success_at")]
            nxt = [a["next_sync_at"] for a in accs if a.get("auto_sync") and a.get("next_sync_at")
                   and a["status"] in ("connected", "failed", "syncing")]
            portals.append({
                "key": key, "label": info["label"], "name": info["name"], "base_url": base,
                "default_url": info["default_url"], "reachable": rc.get("reachable"),
                "reach_detail": rc.get("detail") or "", "reach_checked_at": rc.get("checked_at"),
                "accounts": accs, "last_success_at": max(succ) if succ else None,
                "next_sync_at": min(nxt) if nxt else None,
            })
        counts = {}
        for st in ("pending", "mapping"):
            counts[st] = await db.portal_records.count_documents({"review.status": st, **cq(user)})
        counts["captures"] = await db.portal_captures.count_documents(cq(user))
        if await db.portal_jobs.find_one({"status": "queued"}, {"_id": 0, "id": 1}):
            await ensure_worker()
        return {"portals": portals, "worker": await worker_state(), "counts": counts,
                "can_edit_portal_urls": is_super(user), "india_connection": bool(proxy_urls())}

    @r.get("/india-connection")
    async def india_connection(_: dict = Depends(admin_user)):
        proxies = proxy_urls()
        configured = bool(proxies)
        out = {"configured": configured, "working": False, "unstable": False, "country": "", "city": "", "org": "",
               "sidh_admin_ok": False, "detail": "", "portals": [], "connections": []}

        async def exit_of(px: str) -> dict:
            c_out = {"working": False, "unstable": False, "country": "", "city": "", "org": ""}
            async with httpx.AsyncClient(timeout=25, headers={"User-Agent": USER_AGENT},
                                         **({"proxy": px} if px else {})) as c:
                for attempt in range(3):
                    try:
                        j = (await c.get("https://ipinfo.io/json")).json()
                    except Exception:  # noqa: BLE001
                        continue
                    c_out.update(working=True, unstable=attempt > 0, country=j.get("country") or "",
                                 city=j.get("city") or "", org=re.sub(r"^AS\d+\s*", "", j.get("org") or ""))
                    break
            return c_out

        conns = await asyncio.gather(*[exit_of(px) for px in (proxies or [""])])
        first = next((c for c in conns if c["working"]), conns[0])
        out.update(working=first["working"], country=first["country"], city=first["city"], org=first["org"],
                   unstable=any(c["unstable"] for c in conns))
        if configured:
            out["connections"] = [{"n": i + 1, **c} for i, c in enumerate(conns)]
        try:
            px = await proxy_for(SIDH_ADMIN_PROBE)
            async with httpx.AsyncClient(timeout=25, follow_redirects=True, headers={"User-Agent": USER_AGENT},
                                         **({"proxy": px} if px else {})) as c:
                pr = await c.get(SIDH_ADMIN_PROBE)
            out["sidh_admin_ok"] = pr.status_code < 400 and "text/html" not in pr.headers.get("content-type", "")
        except Exception:  # noqa: BLE001
            pass
        urls = [await portal_url(k) for k in PORTALS]
        for k, res in zip(PORTALS, await asyncio.gather(*[check_reach(u) for u in urls])):
            out["portals"].append({"portal": k, "label": PORTALS[k]["label"], "via": res.get("via", "direct"),
                                   "connection": res.get("connection", 0),
                                   "refused": bool(res.get("refused")), "reachable": bool(res.get("reachable")),
                                   "detail": res.get("detail", "")})
        if not out["working"]:
            out["detail"] = ("The India connection did not respond. Check the address, user name and password given "
                             "by the proxy service." if configured else "This server could not reach the internet.")
        return out

    @r.put("/portals/{portal}")
    async def set_portal_url(portal: str, body: PortalUrlIn, user: dict = Depends(admin_user)):
        if portal not in PORTALS:
            raise HTTPException(404, "Unknown portal")
        if not is_super(user):
            raise HTTPException(403, "Only a Super Admin can change the portal address.")
        try:
            url = validate_portal_url(body.base_url)
        except ValueError as e:
            raise HTTPException(400, str(e))
        await db.portal_settings.update_one({"portal": portal}, {"$set": {
            "base_url": url, "updated_at": now_iso(), "updated_by": user["id"]}}, upsert=True)
        return {"base_url": url, **(await check_reach(url))}

    @r.post("/portals/{portal}/check")
    async def check_portal(portal: str, _: dict = Depends(admin_user)):
        if portal not in PORTALS:
            raise HTTPException(404, "Unknown portal")
        return await check_reach(await portal_url(portal))

    # ------------------------------------------------------------ accounts
    async def _validate_mapping(body: AccountIn, user: dict) -> dict:
        if body.portal not in PORTALS:
            raise HTTPException(400, "Choose SIDH, Sankalp or JSDMS.")
        company_id = body.company_id if is_super(user) else user.get("company_id")
        if not company_id or not await db.companies.find_one({"id": company_id}, {"_id": 0, "id": 1}):
            raise HTTPException(400, "Choose the company this portal account belongs to.")
        if body.center_id:
            c = await db.centers.find_one({"id": body.center_id}, {"_id": 0, "company_id": 1})
            if not c:
                raise HTTPException(400, "The selected training center was not found.")
            if c.get("company_id") and c["company_id"] != company_id:
                raise HTTPException(400, "The selected training center belongs to a different company.")
        for coll, val, name in ((db.partners, body.partner_id, "training partner"),
                                (db.projects, body.project_id, "project"),
                                (db.work_orders, body.work_order_id, "work order")):
            if val and not await coll.find_one({"id": val}, {"_id": 0, "id": 1}):
                raise HTTPException(400, f"The selected {name} was not found.")
        url = ""
        if body.portal_url.strip():
            try:
                url = validate_portal_url(body.portal_url)
            except ValueError as e:
                raise HTTPException(400, str(e))
        return {"portal": body.portal, "label": body.label.strip(), "portal_url": url,
                "account_type": body.account_type.strip(), "company_id": company_id,
                "partner_id": body.partner_id or None, "project_id": body.project_id or None,
                "state": body.state.strip(), "district": body.district.strip(),
                "center_id": body.center_id or None, "work_order_id": body.work_order_id or None}

    @r.get("/accounts")
    async def list_accounts(user: dict = Depends(admin_user)):
        docs = await db.portal_accounts.find({"deleted": {"$ne": True}, **cq(user)}, {"_id": 0}).to_list(500)
        return [account_view(a) for a in docs]

    @r.post("/accounts", status_code=201)
    async def create_account(body: AccountIn, user: dict = Depends(admin_user)):
        if not body.authorised:
            raise HTTPException(400, "Please confirm that your organisation is authorised to access this account.")
        if not body.login_id.strip() or not body.password:
            raise HTTPException(400, "Enter the portal login ID and password.")
        doc = await _validate_mapping(body, user)
        doc.update({
            "id": new_id(), "login_id_enc": enc(body.login_id.strip()), "password_enc": enc(body.password),
            "authorised": True, "authorised_by": user["id"],
            "authorised_by_name": user.get("name") or user.get("email"), "authorised_at": now_iso(),
            "session_enc": None, "session_status": "none", "session_saved_at": None, "session_checked_at": None,
            "home_url": "", "valid_sig": {}, "auto_sync": False, "interval_hours": 6, "next_sync_at": None,
            "last_sync_at": None, "last_success_at": None, "sync_state": "idle", "state_message": "",
            "expiry_alerted_at": None, "deleted": False, "created_at": now_iso(), "created_by": user["id"],
        })
        await db.portal_accounts.insert_one(dict(doc))
        asyncio.create_task(check_reach(doc["portal_url"] or await portal_url(doc["portal"])))
        return account_view(doc)

    @r.put("/accounts/{aid}")
    async def update_account(aid: str, body: AccountIn, user: dict = Depends(admin_user)):
        a = await get_account(aid, user)
        body.portal = a["portal"]
        upd = await _validate_mapping(body, user)
        upd["updated_at"] = now_iso()
        reset = upd["portal_url"] != (a.get("portal_url") or "")
        if body.login_id.strip() and body.login_id.strip() != dec(a.get("login_id_enc") or ""):
            upd["login_id_enc"] = enc(body.login_id.strip())
            reset = True
        if body.password:
            upd["password_enc"] = enc(body.password)
        if reset:
            upd.update({"session_enc": None, "session_status": "none", "home_url": "", "valid_sig": {},
                        "sync_state": "idle", "state_message": ""})
        await db.portal_accounts.update_one({"id": aid}, {"$set": upd})
        return account_view(await get_account(aid, user))

    @r.delete("/accounts/{aid}")
    async def delete_account(aid: str, user: dict = Depends(admin_user)):
        await get_account(aid, user)
        await db.portal_accounts.update_one({"id": aid}, {"$set": {
            "deleted": True, "deleted_at": now_iso(), "deleted_by": user["id"], "session_enc": None,
            "password_enc": None, "login_id_enc": None, "auto_sync": False, "session_status": "none"}})
        await db.portal_records.update_many(
            {"account_id": aid, "review.status": {"$in": ["pending", "mapping", "waiting"]}},
            {"$set": {"review.status": "account_removed"}})
        return {"ok": True}

    @r.post("/accounts/{aid}/disconnect")
    async def disconnect(aid: str, user: dict = Depends(admin_user)):
        await get_account(aid, user)
        await db.portal_accounts.update_one({"id": aid}, {"$set": {
            "session_enc": None, "session_status": "none", "sync_state": "idle", "home_url": "", "valid_sig": {},
            "state_message": "Disconnected. Connect again to resume.", "expiry_alerted_at": None}})
        return account_view(await get_account(aid, user))

    @r.put("/accounts/{aid}/auto-sync")
    async def set_auto_sync(aid: str, body: AutoSyncIn, user: dict = Depends(admin_user)):
        await get_account(aid, user)
        await db.portal_accounts.update_one({"id": aid}, {"$set": {
            "auto_sync": body.enabled, "interval_hours": body.interval_hours,
            "next_sync_at": now_iso() if body.enabled else None}})
        return account_view(await get_account(aid, user))

    @r.post("/accounts/{aid}/test")
    async def test_connection(aid: str, user: dict = Depends(admin_user)):
        a = await get_account(aid, user)
        reach = await check_reach(await effective_url(a))
        out = {"reachable": reach["reachable"], "detail": reach["detail"], "session": a.get("session_status", "none")}
        if not reach["reachable"]:
            out["message"] = reach["detail"] or "The portal could not be reached from this server."
        elif a.get("session_status") == "none":
            out["message"] = "The portal can be reached. This account has not logged in yet — choose Connect."
        else:
            await enqueue("test", a, user["id"])
            out["message"] = "The portal can be reached. Checking whether the saved login is still valid…"
            out["checking_session"] = True
        return out

    @r.post("/accounts/{aid}/sync")
    async def sync_now(aid: str, user: dict = Depends(admin_user)):
        a = await get_account(aid, user)
        if a.get("session_status") != "connected":
            raise HTTPException(400, "This account is not connected. Choose Connect and complete the portal login first.")
        job = await enqueue_sync(a, user["id"], "manual")
        return {"run_id": job.get("run_id")}

    @r.post("/sync-all")
    async def sync_all(user: dict = Depends(admin_user)):
        started, skipped = [], []
        async for a in db.portal_accounts.find({"deleted": {"$ne": True}, **cq(user)}, {"_id": 0}):
            if a.get("session_status") == "connected":
                await enqueue_sync(a, user["id"], "manual")
                started.append(a["label"])
            else:
                skipped.append(a["label"])
        return {"started": started, "skipped_not_connected": skipped}

    @r.get("/accounts/{aid}/recipes")
    async def list_recipes(aid: str, user: dict = Depends(admin_user)):
        await get_account(aid, user)
        docs = await db.portal_recipes.find({"account_id": aid, "deleted": {"$ne": True}},
                                            {"_id": 0, "trail_enc": 0}).sort("created_at", 1).to_list(50)
        return docs

    @r.delete("/recipes/{rid}")
    async def delete_recipe(rid: str, user: dict = Depends(admin_user)):
        rec = await db.portal_recipes.find_one({"id": rid}, {"_id": 0, "account_id": 1})
        if not rec:
            raise HTTPException(404, "Not found")
        await get_account(rec["account_id"], user)
        await db.portal_recipes.update_one({"id": rid}, {"$set": {"deleted": True, "deleted_at": now_iso()}})
        return {"ok": True}

    # ------------------------------------------------------------ live portal window
    @r.post("/accounts/{aid}/connect")
    async def connect(aid: str, user: dict = Depends(admin_user)):
        a = await get_account(aid, user)
        live = await db.portal_live.find_one({"status": {"$in": ["starting", "live"]}}, {"_id": 0})
        if live:
            if live["account_id"] == aid:
                return {"session_id": live["id"]}
            raise HTTPException(409, "The portal window is already open for another account. Close it first.")
        reach = await check_reach(await effective_url(a))
        if not reach["reachable"]:
            raise HTTPException(400, reach["detail"] or "The portal could not be reached from this server.")
        mode = "open" if a.get("session_status") == "connected" else "login"
        sid = new_id()
        await db.portal_live.insert_one({
            "id": sid, "account_id": aid, "portal": a["portal"], "company_id": a.get("company_id"),
            "status": "starting", "mode": mode, "message": "Opening the portal…", "seq": 0, "url": "", "title": "",
            "saved": mode == "open", "events": [], "created_at": now_iso(), "created_by": user["id"],
            "last_input_at": now_iso()})
        await enqueue("login", a, user["id"], session_id=sid)
        return {"session_id": sid}

    async def get_live(sid: str, user: dict) -> dict:
        live = await db.portal_live.find_one({"id": sid, **cq(user)}, {"_id": 0})
        if not live:
            raise HTTPException(404, "Portal window not found")
        return live

    @r.get("/sessions/{sid}")
    async def live_state(sid: str, user: dict = Depends(admin_user)):
        live = await get_live(sid, user)
        if live["status"] == "starting":
            await ensure_worker()
        return live

    @r.get("/sessions/{sid}/frame")
    async def live_frame(sid: str, user: dict = Depends(admin_user)):
        await get_live(sid, user)
        f = await db.portal_live_frames.find_one({"_id": sid})
        if not f:
            raise HTTPException(404, "No picture yet")
        return Response(content=bytes(f["jpeg"]), media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @r.post("/sessions/{sid}/action")
    async def live_action(sid: str, body: ActionIn, user: dict = Depends(admin_user)):
        live = await get_live(sid, user)
        if live["status"] not in ("starting", "live"):
            raise HTTPException(409, "The portal window has closed.")
        if body.type not in LIVE_ACTIONS:
            raise HTTPException(400, "Unknown action")
        payload = body.model_dump(exclude={"type"}, exclude_none=True)
        if payload.get("text"):
            payload["text_enc"] = enc(payload.pop("text"))
        now = utcnow()
        await db.portal_live_actions.insert_one({
            "id": new_id(), "session_id": sid, "seq": now.timestamp(), "type": body.type, "payload": payload,
            "status": "queued", "by": user["id"], "expire_at": now + timedelta(hours=1)})
        await db.portal_live.update_one({"id": sid}, {"$set": {"last_input_at": now_iso()}})
        return {"ok": True}

    # ------------------------------------------------------------ manual report upload
    @r.post("/accounts/{aid}/upload")
    async def upload_report(aid: str, file: UploadFile = File(...), data_type: str = Form(""),
                            user: dict = Depends(admin_user)):
        a = await get_account(aid, user)
        data = await file.read()
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "This file is larger than 20 MB. Please split the report and upload in parts.")
        if data_type and data_type not in DATA_TYPES:
            raise HTTPException(400, "Unknown report type")
        try:
            tables = await run_in_threadpool(ingest.parse_file, file.filename or "", data)
        except Exception:  # noqa: BLE001
            raise HTTPException(400, "This file could not be read. Upload the Excel or CSV report exactly as "
                                     "downloaded from the portal.")
        if not tables:
            raise HTTPException(400, "No table of data was found in this file.")
        run = await store.create_run(db, a, "upload", trigger_by=user["id"])
        imp = await store.store_import(db, a, run["id"], "upload", file.filename or "", tables)
        result = await store.process_import(db, a, imp["id"], run["id"], data_type=data_type or None)
        done = [t for t in result["tables"] if t["state"] == "processed"]
        status = "success" if not result["needs_mapping"] else ("partial" if done else "needs_columns")
        msg = "Report read" if status == "success" else "Some columns need to be matched before this report can be read"
        if status != "success":
            await store.run_error(db, run["id"], "The columns in this report were not recognised. "
                                                 "Match the columns to continue.", file.filename or "")
        run = await store.finish_run(db, run["id"], status, msg)
        return {"run": run, "result": result}

    @r.get("/imports/{iid}")
    async def get_import(iid: str, user: dict = Depends(admin_user)):
        imp = await db.portal_imports.find_one({"id": iid, **cq(user)}, {"_id": 0, "expire_at": 0})
        if not imp:
            raise HTTPException(404, "This report is no longer available. Please upload or read it again.")
        return imp

    @r.post("/imports/{iid}/map")
    async def map_import(iid: str, body: MapIn, user: dict = Depends(admin_user)):
        imp = await db.portal_imports.find_one({"id": iid, **cq(user)}, {"_id": 0})
        if not imp:
            raise HTTPException(404, "This report is no longer available. Please upload or read it again.")
        if body.data_type not in DATA_TYPES:
            raise HTTPException(400, "Choose what this report contains.")
        a = await get_account(imp["account_id"], user)
        result = await store.process_import(db, a, iid, imp["run_id"], table_idx=body.table_idx,
                                            data_type=body.data_type, column_map=body.column_map)
        t = next((x for x in result["tables"] if x["idx"] == body.table_idx), None)
        if t and t["state"] != "processed":
            labels = ", ".join(ingest.FIELD_LABELS.get(m, m) for m in t.get("missing", []))
            raise HTTPException(400, f"Still missing: {labels}. Choose the matching column for each.")
        await store.finish_run(db, imp["run_id"], "partial" if result["needs_mapping"] else "success", "Report read")
        return result

    # ------------------------------------------------------------ runs / history
    @r.get("/runs")
    async def list_runs(account_id: Optional[str] = None, portal: Optional[str] = None, limit: int = 60,
                        user: dict = Depends(admin_user)):
        q = {**cq(user)}
        if account_id:
            q["account_id"] = account_id
        if portal:
            q["portal"] = portal
        return await db.portal_runs.find(q, {"_id": 0}).sort("started_at", -1).to_list(min(limit, 200))

    @r.get("/runs/{rid}/report.xlsx")
    async def run_report(rid: str, user: dict = Depends(admin_user)):
        run = await db.portal_runs.find_one({"id": rid, **cq(user)}, {"_id": 0})
        if not run:
            raise HTTPException(404, "Sync run not found")
        recs = await db.portal_records.find({"last_run_id": rid}, {"_id": 0}).to_list(20000)

        def build() -> bytes:
            import openpyxl
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Summary"
            c = run["counters"]
            for row in [("Portal", PORTALS[run["portal"]]["label"]), ("Account", run.get("account_label")),
                        ("Source", run.get("source")), ("Status", run.get("status")),
                        ("Started", run.get("started_at")), ("Finished", run.get("finished_at")), ("", ""),
                        ("Total fetched", c.get("fetched", 0)), ("New", c.get("new", 0)),
                        ("Updated", c.get("updated", 0)), ("Duplicate (unchanged)", c.get("duplicate", 0)),
                        ("Failed", c.get("failed", 0)), ("Pending mapping", c.get("pending_mapping", 0))]:
                ws.append(row)
            ws.append(("", ""))
            ws.append(("By report type", "Fetched", "New", "Updated", "Duplicate", "Failed"))
            for dt, v in (run.get("by_type") or {}).items():
                ws.append((DATA_TYPE_LABELS.get(dt, dt), v.get("fetched", 0), v.get("new", 0), v.get("updated", 0),
                           v.get("duplicate", 0), v.get("failed", 0)))
            we = wb.create_sheet("Errors")
            we.append(("Time", "What happened", "Where"))
            for e in run.get("errors") or []:
                we.append((e.get("at"), e.get("message"), e.get("where")))
            wr = wb.create_sheet("Records")
            wr.append(("Type", "Portal ID", "Portal Batch ID", "Name", "Matched to Mashara", "Matched by",
                       "Review status", "Differences"))
            for x in recs:
                p, m, rv = x["payload"], x.get("match") or {}, x.get("review") or {}
                wr.append((x["kind"], x["ext_key"], x.get("ext_batch_id"),
                           p.get("batch_name") or p.get("candidate_name") or "", m.get("internal_label") or "",
                           m.get("by") or m.get("status") or "", rv.get("status") or "",
                           "; ".join(f"{d['label']}: portal {d['portal']} / Mashara {d['mashara']}"
                                     for d in rv.get("diffs") or [])))
            buf = io.BytesIO()
            wb.save(buf)
            return buf.getvalue()

        data = await run_in_threadpool(build)
        return Response(content=data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="sync-report-{rid[:8]}.xlsx"'})

    # ------------------------------------------------------------ review + pending mapping
    @r.get("/records")
    async def list_records(state: str = "pending", portal: Optional[str] = None, account_id: Optional[str] = None,
                           kind: Optional[str] = None, q: Optional[str] = None, only_diffs: bool = False,
                           skip: int = 0, limit: int = 50, user: dict = Depends(admin_user)):
        qry = {**cq(user), "review.status": state}
        if portal:
            qry["portal"] = portal
        if account_id:
            qry["account_id"] = account_id
        if kind in ("batch", "candidate"):
            qry["kind"] = kind
        if only_diffs:
            qry["review.diffs.0"] = {"$exists": True}
        if q:
            rx = {"$regex": re.escape(q.strip()), "$options": "i"}
            qry["$or"] = [{"ext_key": rx}, {"payload.batch_name": rx}, {"payload.candidate_name": rx},
                          {"ext_batch_id": rx}, {"match.internal_label": rx}]
        total = await db.portal_records.count_documents(qry)
        rows = await db.portal_records.find(qry, {"_id": 0}).sort([("kind", 1), ("changed_at", -1)]).skip(
            max(skip, 0)).limit(min(limit, 200)).to_list(200)
        labels = {a["id"]: a["label"] async for a in db.portal_accounts.find({}, {"_id": 0, "id": 1, "label": 1})}
        for x in rows:
            x["account_label"] = labels.get(x["account_id"], "")
        return {"total": total, "rows": rows}

    @r.get("/records/counts")
    async def record_counts(user: dict = Depends(admin_user)):
        out = {}
        async for g in db.portal_records.aggregate([
                {"$match": cq(user)}, {"$group": {"_id": "$review.status", "n": {"$sum": 1}}}]):
            out[g["_id"]] = g["n"]
        return out

    @r.post("/records/approve")
    async def approve(body: IdsIn, user: dict = Depends(admin_user)):
        done, failed = 0, []
        for rid in body.ids[:500]:
            rec = await db.portal_records.find_one({"id": rid, **cq(user)}, {"_id": 0})
            if not rec:
                continue
            try:
                await store.approve_record(db, deps, user, rec, (body.fields or {}).get(rid))
                done += 1
            except HTTPException as e:
                failed.append({"id": rid, "ext_key": rec["ext_key"], "error": str(e.detail)})
            except ValueError as e:
                failed.append({"id": rid, "ext_key": rec["ext_key"], "error": str(e)})
        return {"approved": done, "failed": failed}

    @r.post("/records/reject")
    async def reject(body: IdsIn, user: dict = Depends(admin_user)):
        n = 0
        for rid in body.ids[:500]:
            rec = await db.portal_records.find_one({"id": rid, **cq(user)}, {"_id": 0})
            if rec:
                await store.reject_record(db, user, rec, body.reason)
                n += 1
        return {"rejected": n}

    @r.get("/records/{rid}/options")
    async def link_options(rid: str, q: str = "", user: dict = Depends(admin_user)):
        rec = await get_record(rid, user)
        account = await db.portal_accounts.find_one({"id": rec["account_id"]}, {"_id": 0})
        center_ids = await store.account_center_ids(db, account)
        portal = rec["portal"]
        rx = {"$regex": re.escape(q.strip()), "$options": "i"} if q.strip() else None
        if rec["kind"] == "batch":
            qry = {"center_id": {"$in": center_ids}}
            if rx:
                qry["$or"] = [{"name": rx}, {"sdms_batch_id": rx}]
            docs = await db.batches.find(qry, {"_id": 0, "id": 1, "name": 1, "start_date": 1, "end_date": 1,
                                               "center_id": 1, "external_ids": 1}).sort("created_at", -1).to_list(40)
            cnames = {c["id"]: c["name"] async for c in db.centers.find({"id": {"$in": center_ids}}, {"_id": 0, "id": 1, "name": 1})}
            return [{"id": d["id"], "label": d["name"],
                     "sub": f"{cnames.get(d.get('center_id'), '')} · {d.get('start_date') or '—'} to {d.get('end_date') or '—'}",
                     "linked_to": (d.get("external_ids") or {}).get(portal)} for d in docs]
        qry = {"is_deleted": {"$ne": True}}
        bid = (rec.get("match") or {}).get("internal_batch_id")
        if bid:
            qry["$and"] = [{"$or": [{"batch_id": bid}, {"batch_ref_id": bid}]}]
        else:
            qry["center_id"] = {"$in": center_ids}
        if rx:
            qry.setdefault("$and", []).append({"$or": [{"name": rx}, {"candidate_id": rx}, {"mobile": rx}]})
        docs = await db.candidates.find(qry, {"_id": 0, "id": 1, "name": 1, "candidate_id": 1, "mobile": 1,
                                              "external_ids": 1}).sort("name", 1).to_list(40)
        return [{"id": d["id"], "label": d.get("name") or "", "sub": f"{d.get('candidate_id') or ''} · {d.get('mobile') or ''}",
                 "linked_to": (d.get("external_ids") or {}).get(portal)} for d in docs]

    @r.post("/records/{rid}/link")
    async def link(rid: str, body: LinkIn, user: dict = Depends(admin_user)):
        rec = await get_record(rid, user)
        try:
            await store.link_record(db, user, rec, body.internal_id)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return await get_record(rid, user)

    @r.post("/records/{rid}/create")
    async def create_new(rid: str, body: CreateIn, user: dict = Depends(admin_user)):
        rec = await get_record(rid, user)
        if rec["review"]["status"] != "mapping":
            raise HTTPException(400, "This record is already linked.")
        try:
            new_internal = await store.create_from_record(db, deps, user, rec, body.project_id, body.center_id)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return {"internal_id": new_internal}

    # ------------------------------------------------------------ portal pages saved as-is
    @r.get("/captures")
    async def list_captures(portal: Optional[str] = None, q: Optional[str] = None, skip: int = 0, limit: int = 50,
                            user: dict = Depends(admin_user)):
        qry = dict(cq(user))
        if portal:
            qry["portal"] = portal
        if q and q.strip():
            rx = {"$regex": re.escape(q.strip()), "$options": "i"}
            qry["$or"] = [{"title": rx}, {"name": rx}, {"ext_batch_id": rx}, {"account_label": rx}]
        total = await db.portal_captures.count_documents(qry)
        rows = await db.portal_captures.find(qry, {"_id": 0, "rows": 0, "text": 0, "hash": 0, "key": 0}).sort(
            "last_seen_at", -1).skip(max(0, skip)).limit(max(1, min(limit, 200))).to_list(200)
        return {"total": total, "rows": rows}

    async def get_capture(cid: str, user: dict) -> dict:
        c = await db.portal_captures.find_one({"id": cid, **cq(user)}, {"_id": 0, "hash": 0, "key": 0})
        if not c:
            raise HTTPException(404, "Saved page not found")
        return c

    @r.get("/captures/{cid}")
    async def capture_detail(cid: str, user: dict = Depends(admin_user)):
        return await get_capture(cid, user)

    @r.delete("/captures/{cid}")
    async def delete_capture(cid: str, user: dict = Depends(admin_user)):
        c = await get_capture(cid, user)
        await db.portal_captures.delete_one({"id": c["id"]})
        return {"ok": True}

    @r.get("/audit")
    async def audit(limit: int = 200, portal: Optional[str] = None, user: dict = Depends(admin_user)):
        q = {**cq(user)}
        if portal:
            q["portal"] = portal
        return await db.portal_sync_audit.find(q, {"_id": 0}).sort("at", -1).to_list(min(limit, 500))

    # ------------------------------------------------------------ batch screens (all batch roles)
    @r.get("/batch-status")
    async def batch_status(user: dict = Depends(get_current_user)):
        role = user.get("role")
        linked = await db.portal_records.distinct("match.internal_id", {"kind": "batch", "linked": True})
        if not linked:
            return {}
        q = {"id": {"$in": linked}}
        if role in BATCH_VIEW_ALL:
            pass
        elif role in ("center_manager", "center_staff"):
            q["center_id"] = {"$in": list(user.get("assigned_center_ids") or [])}
        elif role in ("partner", "company_admin"):
            await deps["enrich_user"](user)
            q["center_id"] = {"$in": list(user.get("_associated_center_ids") or [])}
        else:
            return {}
        ids = [b["id"] async for b in db.batches.find(q, {"_id": 0, "id": 1})]
        return await store.batch_portal_status(db, ids)

    # ------------------------------------------------------------ scheduler tick (platform cron)
    @cron.post("/api/cron/portal-sync", status_code=202)
    async def cron_portal_sync(authorization: Optional[str] = Header(None),
                               x_webhook_id: Optional[str] = Header(None, alias="X-Webhook-Id")):
        # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
        deps["check_cron_auth"](authorization)
        asyncio.create_task(_tick(x_webhook_id))
        return {"accepted": True}

    async def _tick(run_id: Optional[str]) -> None:
        try:
            if run_id:
                if await db.portal_cron_runs.find_one({"run_id": run_id}):
                    return
                await db.portal_cron_runs.insert_one({"run_id": run_id, "at": utcnow(),
                                                      "expire_at": utcnow() + timedelta(days=7)})
            now = utcnow()
            due = []
            async for a in db.portal_accounts.find({"deleted": {"$ne": True}, "auto_sync": True}, {"_id": 0}):
                nxt = parse_iso(a.get("next_sync_at"))
                if nxt and nxt > now:
                    continue
                url = await effective_url(a)
                rc = await db.portal_reach.find_one({"origin": origin_of(url)}, {"_id": 0}) or {}
                chk = parse_iso(rc.get("checked_at"))
                if not chk or (now - chk) > timedelta(minutes=55):
                    rc = await check_reach(url)
                step = timedelta(hours=int(a.get("interval_hours") or 6))
                if a.get("session_status") != "connected":
                    if a.get("session_status") == "expired":
                        await alerts.session_expired(db, a, "")
                    continue
                await db.portal_accounts.update_one({"id": a["id"]}, {"$set": {"next_sync_at": (now + step).isoformat()}})
                if not rc.get("reachable"):
                    await db.portal_accounts.update_one({"id": a["id"]}, {"$set": {
                        "state_message": rc.get("detail") or "The portal could not be reached from this server."}})
                    continue
                due.append(a)
            for a in due:
                await enqueue_sync(a, "scheduler", "auto")
        except Exception:  # noqa: BLE001
            import logging
            logging.getLogger("portal_sync").exception("portal sync scheduler tick failed")

    async def startup() -> None:
        await store.ensure_indexes(db)
        await db.portal_cron_runs.create_index("expire_at", expireAfterSeconds=0)
        if await db.portal_jobs.find_one({"status": "queued"}, {"_id": 0, "id": 1}):
            await ensure_worker()

    return r, cron, startup
