"""Background browser worker for External Portal Synchronization.

Runs beside the API as its own process:  python -m portal_sync.worker
One browser at a time. Reads portals only: opens pages, pages through tables, downloads reports.
"""
import asyncio
import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import timedelta
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH") and os.path.isdir("/pw-browsers"):
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/pw-browsers"

from bson.binary import Binary  # noqa: E402
from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402
from pymongo.errors import DuplicateKeyError  # noqa: E402

from . import alerts, ingest, screen, store  # noqa: E402
from .relay import Relay  # noqa: E402
from .common import (DATA_TYPE_LABELS, DATA_TYPES, LIVE_IDLE_SECONDS, LIVE_MAX_SECONDS, MAX_PAGES,  # noqa: E402
                     NOT_SERVED_MSG,
                     PACE_SECONDS, PORTALS, USER_AGENT, VIEWPORT, WORKER_STALE_SECONDS, browser_proxy, dec, enc,
                     friendly_error, host_is_public, new_id, now_iso, parse_iso, path_of, proxy_for, utcnow)

log = logging.getLogger("portal_worker")
OWNER = new_id()
IDLE_EXIT_SECONDS = 300
AUTO_MAX_PAGES = 30         # pages followed when a screen is read automatically while browsing
ALLOWED_KEYS = {"Enter", "Tab", "Backspace", "Delete", "Escape", "ArrowUp", "ArrowDown", "ArrowLeft",
                "ArrowRight", "Home", "End", "PageUp", "PageDown", "Control+a", "Shift+Tab", "Space"}
TYPE_ORDER = {"batches": 0, "enrollment": 1, "attendance": 2, "completion": 3}

EXTRACT_JS = r"""() => {
  const vis = e => !!(e && (e.offsetWidth || e.offsetHeight || e.getClientRects().length));
  const txt = e => (e.innerText || e.textContent || '').replace(/\s+/g, ' ').trim();
  const out = [];
  document.querySelectorAll('table').forEach(t => {
    if (!vis(t) || t.querySelector('table')) return;
    const all = Array.from(t.rows).filter(vis);
    if (all.length < 2) return;
    const head = t.tHead && t.tHead.rows.length ? t.tHead.rows[t.tHead.rows.length - 1] : null;
    const body = all.filter(r => !(t.tHead && t.tHead.contains(r)) && !(t.tFoot && t.tFoot.contains(r)))
      .map(r => Array.from(r.cells).map(txt)).filter(r => r.some(Boolean));
    if (!body.length) return;
    out.push({has_head: !!head, grid: head ? [Array.from(head.cells).map(txt)].concat(body) : body});
  });
  document.querySelectorAll('[role=table],[role=grid],[role=treegrid]').forEach(g => {
    if (!vis(g) || g.tagName === 'TABLE') return;
    const rows = Array.from(g.querySelectorAll('[role=row]')).filter(vis);
    const hrow = rows.find(r => r.querySelector('[role=columnheader]'));
    if (!hrow) return;
    const headers = Array.from(hrow.querySelectorAll('[role=columnheader]')).map(txt);
    const body = rows.filter(r => r !== hrow)
      .map(r => Array.from(r.querySelectorAll('[role=cell],[role=gridcell]')).map(txt))
      .filter(r => r.length && r.some(Boolean));
    if (!body.length) return;
    out.push({has_head: true, grid: [headers].concat(body)});
  });
  return out;
}"""

NEXT_JS = r"""() => {
  document.querySelectorAll('[data-ps-next]').forEach(e => e.removeAttribute('data-ps-next'));
  const vis = e => !!(e && (e.offsetWidth || e.offsetHeight || e.getClientRects().length));
  const off = e => !!e && (e.disabled || e.getAttribute('aria-disabled') === 'true'
    || /(^|[\s_-])disabled([\s_-]|$)/i.test((e.className || '').toString()));
  const score = e => {
    const t = ((e.innerText || e.value || '') + '').trim().toLowerCase();
    const al = ((e.getAttribute('aria-label') || '') + ' ' + (e.getAttribute('title') || '')).toLowerCase();
    const cls = (e.className || '').toString().toLowerCase();
    if (/^(next|next page|next ›|next >|›|>|अगला)$/.test(t)) return 3;
    if (/next/.test(al)) return 3;
    if (/(^|[\s_-])next([\s_-]|$)/.test(cls) && t.length < 12) return 2;
    return 0;
  };
  let best = null, bs = 0;
  document.querySelectorAll('a,button,[role=button],li,input[type=button],input[type=submit]').forEach(e => {
    if (!vis(e)) return;
    const s = score(e);
    if (s > bs) { best = e; bs = s; }
  });
  if (!best) return 'none';
  const target = best.tagName === 'LI' ? (best.querySelector('a,button') || best) : best;
  if (off(best) || off(target) || off(target.parentElement)) return 'end';
  target.setAttribute('data-ps-next', '1');
  return 'ok';
}"""

PROBE_JS = r"""([x, y]) => {
  const el = document.elementFromPoint(x, y);
  if (!el) return null;
  const c = el.closest('a,button,[role=button],[role=tab],[role=menuitem],[role=option],input,select,label,summary,li') || el;
  const text = ((c.innerText || c.value || c.getAttribute('aria-label') || '') + '').replace(/\s+/g, ' ').trim().slice(0, 80);
  const path = [];
  let n = c;
  while (n && n.nodeType === 1 && path.length < 8) {
    if (n.id && document.querySelectorAll('#' + CSS.escape(n.id)).length === 1) { path.unshift('#' + CSS.escape(n.id)); break; }
    let i = 1, s = n;
    while ((s = s.previousElementSibling)) if (s.tagName === n.tagName) i++;
    path.unshift(n.tagName.toLowerCase() + ':nth-of-type(' + i + ')');
    n = n.parentElement;
  }
  const out = {tag: c.tagName.toLowerCase(), text, sel: path.join(' > '), iframe: el.tagName === 'IFRAME'};
  if (c.tagName === 'SELECT') {
    out.options = Array.from(c.options).map(o => ({value: o.value, label: (o.text || '').trim(), selected: o.selected}));
    out.text = '';
  }
  return out;
}"""

CHALLENGE_JS = r"""() => {
  const vis = e => !!(e && (e.offsetWidth || e.offsetHeight || e.getClientRects().length));
  const ins = Array.from(document.querySelectorAll('input')).filter(vis);
  if (ins.some(i => i.type === 'password')) return 'login';
  const rx = /captcha|otp|one.?time/i;
  if (ins.some(i => rx.test([i.name, i.id, i.placeholder, i.getAttribute('aria-label'),
      i.getAttribute('formcontrolname')].join(' ')))) return 'challenge';
  return '';
}"""

STATE_JS = r"""() => {
  const vis = e => !!(e && (e.offsetWidth || e.offsetHeight || e.getClientRects().length));
  const ins = Array.from(document.querySelectorAll('input')).filter(vis);
  const rx = /captcha|otp|one.?time/i;
  let challenge = '';
  if (ins.some(i => i.type === 'password')) challenge = 'login';
  else if (ins.some(i => rx.test([i.name, i.id, i.placeholder, i.getAttribute('aria-label'),
      i.getAttribute('formcontrolname')].join(' ')))) challenge = 'challenge';
  const login_control = Array.from(document.querySelectorAll('a,button,[role=button],input[type=submit],input[type=button]'))
    .filter(vis).some(e => /^(log\s*in|sign\s*in|register|sign\s*up)$/i.test(((e.innerText || e.value || '') + '').trim()));
  const text = (document.body ? document.body.innerText : '').replace(/\s+/g, ' ').trim().slice(0, 6000);
  return {challenge, login_control, text};
}"""

SESSION_DUMP_JS = "() => { const o = {}; for (let i = 0; i < sessionStorage.length; i++) { const k = sessionStorage.key(i); o[k] = sessionStorage.getItem(k); } return o; }"
SESSION_RESTORE_JS = """(data) => { try { const s = data[location.origin]; if (s) { for (const k in s) { if (sessionStorage.getItem(k) === null) sessionStorage.setItem(k, s[k]); } } } catch (e) {} }"""


class SessionExpired(Exception):
    pass


class RecipeBroken(Exception):
    pass


def _temporary(exc: Exception) -> bool:
    s = str(exc).lower()
    return any(k in s for k in ("timeout", "err_connection", "err_network", "err_timed_out", "err_internet",
                                "err_empty_response", "err_aborted", "net::"))


class Worker:
    def __init__(self):
        self.db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        self.pw = None
        self.browser = None
        self.browser_ok = None
        self.browser_detail = ""
        self.relays = {}

    # ------------------------------------------------------------ process plumbing
    async def acquire(self) -> bool:
        now = utcnow()
        try:
            res = await self.db.portal_worker.find_one_and_update(
                {"_id": "lock", "$or": [{"heartbeat_at": {"$lt": now - timedelta(seconds=WORKER_STALE_SECONDS)}},
                                        {"heartbeat_at": {"$exists": False}}]},
                {"$set": {"owner": OWNER, "pid": os.getpid(), "heartbeat_at": now, "started_at": now}},
                upsert=True, return_document=True)
            return bool(res and res.get("owner") == OWNER)
        except DuplicateKeyError:
            return False

    async def heartbeat(self) -> None:
        while True:
            await asyncio.sleep(5)
            res = await self.db.portal_worker.update_one({"_id": "lock", "owner": OWNER}, {"$set": {
                "heartbeat_at": utcnow(), "browser_ok": self.browser_ok, "browser_detail": self.browser_detail}})
            if not res.matched_count:
                log.warning("lost worker lock; exiting")
                os._exit(0)

    async def recover(self) -> None:
        msg = "The previous run was interrupted. It will continue on the next sync."
        async for j in self.db.portal_jobs.find({"status": "running"}, {"_id": 0}):
            await self.db.portal_jobs.update_one({"id": j["id"]}, {"$set": {"status": "failed", "error": "interrupted"}})
            if j.get("run_id"):
                await store.run_error(self.db, j["run_id"], msg)
                await store.finish_run(self.db, j["run_id"], "failed", msg)
            await self.db.portal_accounts.update_one(
                {"id": j["account_id"], "sync_state": {"$in": ["queued", "syncing"]}},
                {"$set": {"sync_state": "failed", "state_message": msg}})
        waiting = [j["session_id"] async for j in self.db.portal_jobs.find(
            {"status": "queued", "type": "login"}, {"_id": 0, "session_id": 1})]
        await self.db.portal_live.update_many(
            {"status": {"$in": ["starting", "live"]}, "id": {"$nin": waiting}},
            {"$set": {"status": "closed", "message": "The portal window was closed."}})

    async def start_browser(self) -> None:
        if self.browser:
            return
        self.pw = await async_playwright().start()
        args = ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]
        try:
            try:
                self.browser = await self.pw.chromium.launch(headless=True, args=args)
            except Exception as e:  # noqa: BLE001
                if "Executable doesn't exist" not in str(e):
                    raise
                log.info("browser missing; installing")
                await asyncio.to_thread(subprocess.run, [sys.executable, "-m", "playwright", "install",
                                                         "chromium-headless-shell"], timeout=600, check=False)
                self.browser = await self.pw.chromium.launch(headless=True, args=args)
            self.browser_ok, self.browser_detail = True, ""
        except Exception as e:  # noqa: BLE001
            self.browser_ok = False
            self.browser_detail = "The background browser could not be started on this server."
            log.exception("browser launch failed")
            await self.stop_browser()
            raise RuntimeError("browser_unavailable") from e

    async def stop_browser(self) -> None:
        try:
            if self.browser:
                await self.browser.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            if self.pw:
                await self.pw.stop()
        except Exception:  # noqa: BLE001
            pass
        self.browser = self.pw = None

    async def new_context(self, session: dict = None, url: str = ""):
        px = await proxy_for(url)
        proxy = browser_proxy(px)
        if px.startswith("http://"):
            if px not in self.relays:
                self.relays[px] = Relay(px)
                await self.relays[px].start()
            proxy = {"server": f"http://127.0.0.1:{self.relays[px].local_port}"}
        ctx = await self.browser.new_context(
            user_agent=USER_AGENT, viewport=VIEWPORT, locale="en-IN", timezone_id="Asia/Kolkata", proxy=proxy,
            accept_downloads=True, storage_state=(session or {}).get("storage_state") or None)
        ctx.set_default_timeout(30000)
        ctx.set_default_navigation_timeout(60000)

        async def guard(route):
            url = route.request.url
            try:
                if url.startswith(("data:", "blob:", "about:")) or host_is_public(urlparse(url).hostname or ""):
                    await route.continue_()
                else:
                    await route.abort()
            except Exception:  # noqa: BLE001
                pass

        await ctx.route("**/*", guard)
        if (session or {}).get("session_storage"):
            await ctx.add_init_script(f"({SESSION_RESTORE_JS})({json.dumps(session['session_storage'])})")
        return ctx

    @staticmethod
    async def goto(page, url: str) -> None:
        """Open a page; one more try when the portal or the India connection was slow to answer."""
        try:
            await page.goto(url, wait_until="domcontentloaded")
        except Exception as e:  # noqa: BLE001
            if not _temporary(e):
                raise
            await asyncio.sleep(2)
            await page.goto(url, wait_until="domcontentloaded")

    async def settle(self, page, extra: float = 1.2) -> None:
        try:
            await page.wait_for_load_state("domcontentloaded", timeout=30000)
        except Exception:  # noqa: BLE001
            pass
        try:
            await page.wait_for_load_state("networkidle", timeout=6000)
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(extra)

    async def account_url(self, account: dict) -> str:
        if account.get("portal_url"):
            return account["portal_url"]
        s = await self.db.portal_settings.find_one({"portal": account["portal"]}, {"_id": 0})
        return (s or {}).get("base_url") or PORTALS[account["portal"]]["default_url"]

    # ------------------------------------------------------------ table reading
    async def read_tables(self, page) -> list:
        """All data tables visible on the screen (every frame), sanitised. Largest first."""
        found = []
        for frame in page.frames:
            try:
                raw = await frame.evaluate(EXTRACT_JS)
            except Exception:  # noqa: BLE001
                continue
            for t in raw:
                if t["has_head"]:
                    tb = {"name": "", "headers": t["grid"][0], "rows": t["grid"][1:]}
                else:
                    tb = ingest._grid_to_table("", t["grid"])
                if not tb or len([h for h in tb["headers"] if h]) < 2:
                    continue
                width = len(tb["headers"])
                tb["rows"] = [r for r in tb["rows"] if len(r) == width] or tb["rows"]
                clean = ingest.sanitize_table(tb["headers"], tb["rows"])
                if clean["rows"]:
                    found.append({"frame": frame, **clean})
        found.sort(key=lambda t: -(len(t["rows"]) * len(t["headers"])))
        return found

    @staticmethod
    def _same_headers(a: list, b: list) -> bool:
        sa, sb = {ingest.norm_header(x) for x in a if x}, {ingest.norm_header(x) for x in b if x}
        return bool(sa) and len(sa & sb) >= 0.8 * max(len(sa), len(sb))

    async def read_paged(self, page, headers_sig: list = None, follow: bool = True, start_page: int = 1,
                         on_page=None, max_pages: int = MAX_PAGES) -> dict:
        """Read the main table, then keep pressing the portal's own Next control."""
        tables = await self.read_tables(page)
        if headers_sig:
            tables = [t for t in tables if self._same_headers(t["headers"], headers_sig)]
        if not tables:
            raise RecipeBroken("no_table")
        main = tables[0]
        headers, frame = main["headers"], main["frame"]
        rows, dropped, blanked = [], set(main["dropped_columns"]), main["blanked_values"]
        all_rows = list(main["rows"])
        if start_page <= 1:
            rows = list(main["rows"])
        last_sig = hashlib.sha1(json.dumps(main["rows"][:5]).encode()).hexdigest()
        page_no = 1
        while follow and page_no < max_pages:
            try:
                state = await frame.evaluate(NEXT_JS)
            except Exception:  # noqa: BLE001
                break
            if state != "ok":
                break
            await asyncio.sleep(PACE_SECONDS)
            await frame.locator('[data-ps-next="1"]').first.click(timeout=15000)
            await self.settle(page, 0.8)
            if await page.evaluate(CHALLENGE_JS):
                raise SessionExpired("challenge")
            nxt = [t for t in await self.read_tables(page) if self._same_headers(t["headers"], headers)]
            if not nxt:
                break
            sig = hashlib.sha1(json.dumps(nxt[0]["rows"][:5]).encode()).hexdigest()
            if sig == last_sig:
                break
            last_sig, frame = sig, nxt[0]["frame"]
            page_no += 1
            all_rows.extend(nxt[0]["rows"])
            if page_no >= start_page:
                rows.extend(nxt[0]["rows"])
            dropped.update(nxt[0]["dropped_columns"])
            blanked += nxt[0]["blanked_values"]
            if on_page:
                await on_page(page_no, len(rows))
        if page_no < start_page:
            rows = all_rows
        return {"headers": headers, "rows": rows, "pages": page_no, "dropped_columns": sorted(dropped),
                "blanked_values": blanked}

    # ------------------------------------------------------------ live portal window
    async def run_login(self, job: dict) -> None:
        db, sid = self.db, job["session_id"]
        account = await db.portal_accounts.find_one({"id": job["account_id"]}, {"_id": 0})
        live = await db.portal_live.find_one({"id": sid}, {"_id": 0})
        if not account or not live or live["status"] != "starting":
            return

        async def event(kind: str, message: str, level: str = "info", data: dict = None) -> None:
            await db.portal_live.update_one({"id": sid}, {"$push": {"events": {"$each": [{
                "id": new_id(), "at": now_iso(), "kind": kind, "level": level, "message": message,
                "data": data or {}}], "$slice": -30}}})

        ctx = None
        try:
            await self.start_browser()
            session = json.loads(dec(account["session_enc"])) if live["mode"] == "open" and account.get("session_enc") else None
            ctx = await self.new_context(session, await self.account_url(account))
            state = {"page": None, "trail": [], "trail_start": account.get("home_url") if session else "",
                     "saved": False, "remember": False, "closed": False, "tmp": tempfile.mkdtemp(prefix="psync_"),
                     "busy": None, "sid": sid, "bad_scripts": 0, "nav_at": utcnow(), "blocked": False,
                     "auto": True, "seen": set(), "dirty": False, "dirty_since": utcnow(), "changed_at": utcnow(),
                     "viewport": None}

            async def on_dialog(d):
                try:
                    await event("portal_message", f"The portal says: {d.message[:300]}", "warn")
                    await d.accept()
                except Exception:  # noqa: BLE001
                    pass

            async def on_download(dl):
                state["busy"] = asyncio.ensure_future(self._live_download(account, dl, state, event))

            def on_response(r):
                # a page whose program files come back as web pages cannot draw itself (portal refusing this server)
                if r.request.resource_type == "script" and "text/html" in (r.headers.get("content-type") or ""):
                    state["bad_scripts"] += 1

            def on_nav(p, f):
                if f == p.main_frame:
                    state.update(bad_scripts=0, nav_at=utcnow())

            def wire(p):
                state["page"] = p
                if state["viewport"]:  # a screen the portal opens itself gets the same size as the person's window
                    asyncio.ensure_future(p.set_viewport_size(state["viewport"]))
                p.on("dialog", lambda d: asyncio.ensure_future(on_dialog(d)))
                p.on("download", lambda d: asyncio.ensure_future(on_download(d)))
                p.on("response", on_response)
                p.on("framenavigated", lambda f: on_nav(p, f))
                p.on("close", lambda _: state.update(page=ctx.pages[-1] if ctx.pages else None))

            ctx.on("page", wire)
            page = await ctx.new_page()
            start = (account.get("home_url") if session else "") or await self.account_url(account)
            try:
                await self.goto(page, start)
            except Exception as e:  # noqa: BLE001
                await db.portal_live.update_one({"id": sid}, {"$set": {"status": "failed", "message": friendly_error(e)}})
                return
            await self.settle(page, 0.5)
            if session:
                st, sig = await self.page_state(page), account.get("valid_sig") or {}
                state["saved"] = (not st["challenge"] and st["path"] == sig.get("path")
                                  and st["login_control"] == bool(sig.get("login_control")))
                await db.portal_live.update_one({"id": sid}, {"$set": {"saved": state["saved"]}})
                if not state["saved"]:
                    session = None
                    await self._expire(account, "")
            hint = ("Use the portal exactly as you normally would. Type the CAPTCHA and OTP yourself, then choose "
                    "'Save login' once you are inside." if not session else
                    "You are using the saved login. Every screen you open is read automatically. "
                    "Use 'Read this screen' to read or save one yourself.")
            await db.portal_live.update_one({"id": sid}, {"$set": {"status": "live", "message": hint}})
            started, last_hash, seq = utcnow(), "", 0
            while not state["closed"]:
                acts = await db.portal_live_actions.find({"session_id": sid, "status": "queued"}).sort("seq", 1).to_list(20)
                for a in acts:
                    try:
                        await self._live_action(account, a, state, event, sid)
                    except SessionExpired:
                        await event("error", "The portal is asking for a login again.", "error")
                    except Exception as e:  # noqa: BLE001
                        log.exception("live action failed")
                        await event("error", friendly_error(e), "error")
                    await db.portal_live_actions.update_one({"id": a["id"]}, {"$set": {"status": "done", "payload": {}}})
                cur = await db.portal_live.find_one({"id": sid}, {"_id": 0, "last_input_at": 1})
                idle = (utcnow() - (parse_iso(cur.get("last_input_at")) or started)).total_seconds()
                if idle > LIVE_IDLE_SECONDS or (utcnow() - started).total_seconds() > LIVE_MAX_SECONDS:
                    await event("closed", "The portal window was closed after a period without activity.", "warn")
                    break
                page = state["page"]
                if page is None:
                    break
                try:
                    shot = await page.screenshot(type="jpeg", quality=50, timeout=5000)
                    h = hashlib.sha1(shot).hexdigest()
                    if h != last_hash:
                        last_hash, seq = h, seq + 1
                        if not state["dirty"]:
                            state["dirty_since"] = utcnow()
                        state["dirty"], state["changed_at"] = True, utcnow()
                        try:
                            title = (await page.title())[:120]
                        except Exception:  # noqa: BLE001
                            title = ""
                        await db.portal_live_frames.update_one({"_id": sid}, {"$set": {
                            "jpeg": Binary(shot), "seq": seq, "expire_at": utcnow() + timedelta(hours=1)}}, upsert=True)
                        await db.portal_live.update_one({"id": sid}, {"$set": {"seq": seq, "url": page.url, "title": title}})
                except Exception:  # noqa: BLE001
                    pass
                await self._check_not_served(page, state, event, hint)
                if state["saved"] and state["auto"] and state["dirty"] and not acts and not state["blocked"]:
                    now = utcnow()
                    if (now - state["changed_at"]).total_seconds() >= 1.5 or \
                            (now - state["dirty_since"]).total_seconds() >= 8:
                        state["dirty"] = False
                        try:
                            await self._read_and_store(account, state, event, follow=True, as_is=False,
                                                       max_pages=AUTO_MAX_PAGES, auto=True)
                        except SessionExpired:
                            await event("error", "The portal is asking for a login again.", "error")
                        except Exception:  # noqa: BLE001
                            log.exception("automatic read failed")
                await asyncio.sleep(0.1)
            if state.get("busy"):
                try:
                    await asyncio.wait_for(state["busy"], 60)
                except Exception:  # noqa: BLE001
                    pass
        except Exception as e:  # noqa: BLE001
            log.exception("live session failed")
            await db.portal_live.update_one({"id": sid}, {"$set": {"status": "failed", "message": friendly_error(e)}})
        finally:
            if ctx:
                try:
                    await ctx.close()
                except Exception:  # noqa: BLE001
                    pass
            await db.portal_live.update_one({"id": sid, "status": {"$in": ["starting", "live"]}}, {"$set": {
                "status": "closed", "message": "The portal window is closed."}})
            await db.portal_live_frames.update_one({"_id": sid}, {"$set": {"expire_at": utcnow()}})
            shutil.rmtree(locals().get("state", {}).get("tmp", "") or "/nonexistent", ignore_errors=True)

    async def _check_not_served(self, page, state: dict, event, hint: str) -> None:
        """Tell the person when the portal sends only an empty page to this server, instead of a silent white screen."""
        if (utcnow() - state["nav_at"]).total_seconds() < 5:
            return
        sid = state["sid"]
        if state["bad_scripts"] and not state["blocked"]:
            try:
                empty = await page.evaluate("() => !(document.body && document.body.innerText.trim())")
            except Exception:  # noqa: BLE001
                return
            if empty:
                state["blocked"] = True
                msg = NOT_SERVED_MSG
                await event("not_served", msg, "error")
                await self.db.portal_live.update_one({"id": sid}, {"$set": {"message": msg, "blocked": True}})
        elif state["blocked"] and not state["bad_scripts"]:
            state["blocked"] = False
            await self.db.portal_live.update_one({"id": sid}, {"$set": {"message": hint, "blocked": False}})

    async def _live_action(self, account: dict, a: dict, state: dict, event, sid: str) -> None:
        page, p, t = state["page"], a.get("payload") or {}, a["type"]
        text = dec(p["text_enc"]) if p.get("text_enc") else ""
        record = state["saved"] and len(state["trail"]) < 80
        if t == "close":
            state["closed"] = True
        elif t == "resize":
            vp = {"width": max(800, min(1920, int(p.get("w") or 0))), "height": max(500, min(1200, int(p.get("h") or 0)))}
            if vp != state["viewport"]:
                state["viewport"] = vp
                await page.set_viewport_size(vp)
        elif t == "set_remember":
            state["remember"] = bool(p.get("remember"))
        elif t == "set_auto":
            state.update(auto=bool(p.get("auto")), dirty=True, dirty_since=utcnow(),
                         changed_at=utcnow() - timedelta(seconds=2))
        elif t == "click":
            x, y = float(p.get("x") or 0), float(p.get("y") or 0)
            probe = None
            try:
                probe = await page.evaluate(PROBE_JS, [x, y])
            except Exception:  # noqa: BLE001
                pass
            if probe and probe.get("options") is not None:
                await event("select", "Choose an option", "info", {"sel": probe["sel"], "options": probe["options"][:300]})
                return
            await page.mouse.click(x, y)
            if record:
                state["trail"].append({"t": "click", "x": x, "y": y, **{k: (probe or {}).get(k) for k in ("sel", "text", "tag", "iframe")}})
            await asyncio.sleep(0.15)
        elif t == "select":
            await page.locator(p.get("sel") or "").select_option(p.get("value") or "")
            if record:
                state["trail"].append({"t": "select", "sel": p.get("sel"), "value": p.get("value")})
        elif t == "type" and text:
            await page.keyboard.type(text, delay=8)
            if record:
                state["trail"].append({"t": "type", "text": text})
        elif t == "key" and p.get("key") in ALLOWED_KEYS:
            await page.keyboard.press(p["key"])
            if record:
                state["trail"].append({"t": "key", "key": p["key"]})
            await asyncio.sleep(0.1)
        elif t == "scroll":
            await page.mouse.wheel(0, max(-2000, min(2000, float(p.get("dy") or 0))))
        elif t == "fill_login":
            await page.keyboard.type(dec(account.get("login_id_enc") or ""), delay=15)
        elif t == "fill_password":
            await page.keyboard.type(dec(account.get("password_enc") or ""), delay=15)
        elif t == "back":
            await page.go_back()
        elif t == "reload":
            await page.reload()
        elif t == "save":
            await self._live_save(account, state, event)
        elif t == "read_tables":
            await self._live_read(account, p, state, event)

    async def page_state(self, page) -> dict:
        st = await page.evaluate(STATE_JS)
        st["path"] = path_of(page.url)
        return st

    async def _open_state(self, session, url: str) -> dict:
        ctx = await self.new_context(session, url)
        try:
            pg = await ctx.new_page()
            await self.goto(pg, url)
            await self.settle(pg, 1.5)
            return await self.page_state(pg)
        finally:
            await ctx.close()

    async def _live_save(self, account: dict, state: dict, event) -> None:
        """Save the login only when the portal itself shows that a person has logged in."""
        db, page = self.db, state["page"]
        mine = await self.page_state(page)
        if mine["challenge"]:
            await event("error", "The portal is still asking for login details. Finish logging in first.", "error")
            return
        home = page.url
        await event("checking", "Checking with the portal that you are logged in…", "info")
        try:
            anon = await self._open_state(None, home)
        except Exception:  # noqa: BLE001
            anon = None
        proof = anon is None or anon["path"] != mine["path"] or bool(anon["challenge"]) \
            or (anon["login_control"] and not mine["login_control"]) \
            or SequenceMatcher(None, anon["text"], mine["text"]).ratio() < 0.8
        if not proof:
            await event("error", "This screen looks the same to someone who is not logged in, so the login could not "
                                 "be confirmed. Finish the login (CAPTCHA / OTP), open your dashboard inside the "
                                 "portal, then choose Save login again.", "error")
            return
        ctx = page.context
        session = {"storage_state": await ctx.storage_state(), "session_storage": {}, "saved_at": now_iso()}
        try:
            origin = "{0.scheme}://{0.netloc}".format(urlparse(page.url))
            session["session_storage"][origin] = await page.evaluate(SESSION_DUMP_JS)
        except Exception:  # noqa: BLE001
            pass
        sig = {"path": mine["path"], "login_control": mine["login_control"]}
        try:
            again = await self._open_state(session, home)
            reusable = (not again["challenge"] and again["path"] == sig["path"]
                        and again["login_control"] == sig["login_control"])
        except Exception:  # noqa: BLE001
            reusable = False
        upd = {"session_enc": enc(json.dumps(session)), "session_saved_at": now_iso(), "session_checked_at": now_iso(),
               "home_url": home, "valid_sig": sig, "expiry_alerted_at": None, "sync_state": "idle"}
        if reusable:
            upd.update({"session_status": "connected", "state_message": ""})
            await event("saved", "Login confirmed and saved. This account is now connected.", "success")
        else:
            upd.update({"session_status": "expired", "state_message":
                        "This portal does not keep the login after the window closes, so automatic sync cannot run. "
                        "Read report screens while this window is open, or upload report files."})
            await event("saved", "You are logged in, but the portal did not accept this login when reopened, so "
                                 "automatic sync cannot run for this account. You can still read report screens "
                                 "in this window.", "warn")
        await db.portal_accounts.update_one({"id": account["id"]}, {"$set": upd})
        account.update(upd)
        state.update(saved=True, trail=[], trail_start=home)
        await db.portal_live.update_one({"id": state["sid"]}, {"$set": {"saved": True}})

    async def _import_tables(self, account: dict, tables: list, source: str, data_type: str = None,
                             filename: str = "") -> dict:
        db = self.db
        run = await store.create_run(db, account, source)
        imp = await store.store_import(db, account, run["id"], source, filename, tables)
        result = await store.process_import(db, account, imp["id"], run["id"], data_type=data_type or None)
        done = [t for t in result["tables"] if t["state"] == "processed"]
        status = "success" if not result["needs_mapping"] else ("partial" if done else "needs_columns")
        if status != "success":
            await store.run_error(db, run["id"], "The columns in this report were not recognised. "
                                                 "Match the columns to continue.", filename)
        await store.finish_run(db, run["id"], status, "Report read" if done else "Columns need to be matched")
        return result

    async def _save_recipe(self, account: dict, data_type: str, kind: str, state: dict, page_url: str,
                           headers: list, deep_link: bool) -> None:
        db = self.db
        await db.portal_recipes.update_many(
            {"account_id": account["id"], "data_type": data_type, "deleted": {"$ne": True}},
            {"$set": {"deleted": True, "deleted_at": now_iso(), "replaced": True}})
        await db.portal_recipes.insert_one({
            "id": new_id(), "account_id": account["id"], "portal": account["portal"], "data_type": data_type,
            "kind": kind, "start_url": page_url if deep_link else (state.get("trail_start") or account.get("home_url")),
            "trail_enc": enc(json.dumps([] if deep_link else state["trail"])),
            "steps": 0 if deep_link else len(state["trail"]), "headers": headers, "page_title": "",
            "screen_url": page_url, "created_at": now_iso(), "deleted": False})

    async def read_screen(self, page) -> dict:
        """Everything readable on the screen now: tables (the page shown) and label/value fields."""
        tables = await self.read_tables(page)
        pairs, text = [], ""
        try:
            raw = await page.evaluate(screen.FIELDS_JS)
            pairs, text = screen.pair_fields(raw["tokens"]), screen.scrub_text(raw["text"])
        except Exception:  # noqa: BLE001
            log.exception("reading the fields of a screen failed")
        batch_id = screen.batch_id_of(page.url, pairs)
        ft = screen.fields_table(pairs, batch_id)
        fields = ingest.sanitize_table(ft["headers"], ft["rows"]) if ft["headers"] else None
        try:
            title = (await page.title())[:80]
        except Exception:  # noqa: BLE001
            title = ""
        return {"tables": tables, "fields": fields if fields and fields["rows"] else None, "text": text,
                "batch_id": batch_id, "title": title, "url": page.url}

    @staticmethod
    def _screen_sig(sc: dict) -> str:
        parts = [[t["headers"], len(t["rows"]), t["rows"][:1], t["rows"][-1:]] for t in sc["tables"]]
        if sc["fields"]:
            parts.append([sc["fields"]["headers"], sc["fields"]["rows"]])
        return hashlib.sha1(json.dumps(parts).encode()).hexdigest() if parts else ""

    async def _classify(self, account: dict, headers: list) -> str:
        """The report type a table can be read as without asking anyone, or ''."""
        dt = ingest.detect_type(headers)
        if not dt:
            return ""
        saved = (await self.db.portal_column_maps.find_one(
            {"portal": account["portal"], "data_type": dt}, {"_id": 0}) or {}).get("map")
        mapping = ingest.resolve_map(headers, dt, saved)
        return "" if ingest.missing_required(mapping, dt, headers) else dt

    async def _read_and_store(self, account: dict, state: dict, event, *, follow: bool, as_is: bool,
                              max_pages: int, remember: bool = False, auto: bool = False) -> bool:
        """Read the screen: known reports go to Review as records, anything else is kept as-is under Other Pages."""
        page = state["page"]
        sc = await self.read_screen(page)
        if auto:
            sig = self._screen_sig(sc)
            if not sig or sig in state["seen"]:
                return False
            state["seen"].add(sig)
        bid, title, url = sc["batch_id"], sc["title"] or "Screen", sc["url"]
        typed, plain, notes, paged = [], [], [], False
        for n, t in enumerate(sc["tables"]):
            dt = "" if as_is else await self._classify(account, t["headers"])
            data = {"pages": 1, **{k: t[k] for k in ("headers", "rows", "dropped_columns", "blanked_values")}}
            if follow and n == 0 and (dt or not auto):
                try:
                    data = await self.read_paged(page, headers_sig=t["headers"], follow=True, max_pages=max_pages)
                    paged = data["pages"] > 1
                    if auto and data["pages"] >= max_pages:
                        notes.append(f"only the first {max_pages} pages were read, use 'Read this screen' for all")
                except RecipeBroken:
                    pass
            if dt:
                if bid and dt != "batches" and "ext_batch_id" not in ingest.auto_map(data["headers"], dt):
                    data = {**data, "headers": data["headers"] + ["Batch ID"],
                            "rows": [r + [bid] for r in data["rows"]]}
                typed.append({"name": title, "dt": dt, "main": n == 0, **data})
            elif data["rows"]:
                plain.append(data)
        f = sc["fields"]
        fdt = await self._classify(account, f["headers"]) if f and not as_is else ""
        if fdt and len(ingest.auto_map(f["headers"], fdt)) < 3:   # an ID alone is not a detail screen
            fdt = ""
        if fdt:
            typed.append({"name": f"{title} (details)", "dt": fdt, "main": False, "pages": 1, **f})
        if typed:
            result = await self._import_tables(account, [
                {k: t[k] for k in ("name", "headers", "rows", "dropped_columns", "blanked_values")} for t in typed],
                "live", None)
            for t, res in zip(typed, result["tables"]):
                if res["state"] != "processed":
                    if t is not typed[-1] or not fdt:
                        plain.append(t)
                    continue
                c = res["counters"]
                notes.insert(0, f"{DATA_TYPE_LABELS[res['data_type']]}: {c['new']} new, {c['updated']} updated, "
                                f"{c['duplicate']} unchanged")
                if remember and t["main"] and state["saved"]:
                    await self._remember(account, state, event, res["data_type"], url, t["headers"])
        kept = []
        for t in plain:
            name = ", ".join(h for h in t["headers"][:4] if h)[:100] or "Table"
            await store.save_capture(self.db, account, kind="table", title=title, name=name, url=url,
                                     headers=t["headers"], rows=t["rows"], ext_batch_id=bid)
            kept.append(f"{name} ({len(t['rows'])} row(s))")
        if f and (as_is or fdt):
            await store.save_capture(self.db, account, kind="details", title=title, name="Page details", url=url,
                                     headers=f["headers"], rows=f["rows"], ext_batch_id=bid,
                                     text=sc["text"] if as_is else "")
            kept.append(f"Page details ({len(f['headers'])} field(s))")
        elif as_is and sc["text"]:
            await store.save_capture(self.db, account, kind="details", title=title, name="Page text", url=url,
                                     headers=[], rows=[], ext_batch_id=bid, text=sc["text"])
            kept.append("Page text")
        if kept:
            notes.append("Kept as-is under 'Other Pages': " + "; ".join(kept[:4]) + (" …" if len(kept) > 4 else ""))
        if auto and paged:
            try:
                state["seen"].add(self._screen_sig(await self.read_screen(page)))
            except Exception:  # noqa: BLE001
                pass
        if not typed and not kept:
            return False
        await event("imported" if typed else "captured",
                    ("Read automatically. " if auto else "") + ". ".join(notes) + ".", "success")
        return True

    async def _remember(self, account: dict, state: dict, event, data_type: str, screen_url: str,
                        headers: list) -> None:
        page, deep = state["page"], False
        if screen_url != state.get("trail_start"):
            try:
                chk = await page.context.new_page()
                try:
                    await self.goto(chk, screen_url)
                    await self.settle(chk, 1.5)
                    deep = any(self._same_headers(x["headers"], headers) for x in await self.read_tables(chk))
                finally:
                    await chk.close()
                    state["page"] = page
            except Exception:  # noqa: BLE001
                deep = False
        await self._save_recipe(account, data_type, "table", state, screen_url, headers, deep)
        await event("remembered", f"This screen will be read automatically for {data_type} on every sync.", "success")

    async def _live_read(self, account: dict, p: dict, state: dict, event) -> None:
        page = state["page"]
        screen_url = page.url
        if p.get("data_type") not in DATA_TYPES:
            done = await self._read_and_store(account, state, event, follow=bool(p.get("follow_pages", True)),
                                              as_is=p.get("data_type") == "other", max_pages=MAX_PAGES,
                                              remember=bool(p.get("remember")))
            if not done:
                await event("error", "Nothing readable was found on this screen.", "error")
            return
        try:
            data = await self.read_paged(page, follow=bool(p.get("follow_pages", True)))
        except RecipeBroken:
            await event("error", "No table of data was found on this screen.", "error")
            return
        result = await self._import_tables(account, [{"name": (await page.title())[:60] or "Screen", **data}],
                                           "live", p.get("data_type"))
        t = result["tables"][0]
        if t["state"] != "processed":
            await event("needs_columns", "The columns on this screen were not recognised. Match them to continue.",
                        "warn", {"import_id": result["import_id"]})
            return
        c = t["counters"]
        note = f" ({len(data['dropped_columns'])} sensitive column(s) left out)" if data["dropped_columns"] else ""
        await event("imported", f"Read {len(data['rows'])} row(s) over {data['pages']} page(s) as "
                                f"{t['data_type']}: {c['new']} new, {c['updated']} updated, {c['duplicate']} unchanged{note}.",
                    "success", {"data_type": t["data_type"]})
        if p.get("remember") and state["saved"]:
            await self._remember(account, state, event, t["data_type"], screen_url, data["headers"])

    async def _live_download(self, account: dict, dl, state: dict, event) -> None:
        path = os.path.join(state["tmp"], new_id())
        try:
            await dl.save_as(path)
            with open(path, "rb") as f:
                data = f.read()
            tables = await asyncio.to_thread(ingest.parse_file, dl.suggested_filename or "", data)
            if not tables:
                await event("error", "The downloaded file did not contain a table of data.", "error")
                return
            result = await self._import_tables(account, tables, "live", None, dl.suggested_filename or "")
            done = [t for t in result["tables"] if t["state"] == "processed"]
            if not done:
                await event("needs_columns", f"Downloaded '{dl.suggested_filename}'. Its columns were not recognised. "
                                             "Match them to continue.", "warn", {"import_id": result["import_id"]})
                return
            parts = [f"{t['data_type']}: {t['counters']['new']} new, {t['counters']['updated']} updated" for t in done]
            await event("imported", f"Downloaded '{dl.suggested_filename}' and read it ({'; '.join(parts)}).", "success")
            if state["remember"] and state["saved"] and state["trail"]:
                for t in done:
                    await self._save_recipe(account, t["data_type"], "download", state, state["page"].url, [], False)
                await event("remembered", "This report download will be repeated automatically on every sync.", "success")
        except Exception as e:  # noqa: BLE001
            log.exception("download handling failed")
            await event("error", friendly_error(e), "error")
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    # ------------------------------------------------------------ unattended sync
    async def check_session(self, ctx, account: dict):
        page = await ctx.new_page()
        await self.goto(page, account["home_url"])
        await self.settle(page, 1.5)
        st, sig = await self.page_state(page), account.get("valid_sig") or {}
        ok = (not st["challenge"] and st["path"] == sig.get("path")
              and st["login_control"] == bool(sig.get("login_control")))
        return page, ok

    async def _expire(self, account: dict, reason: str) -> None:
        await self.db.portal_accounts.update_one({"id": account["id"]}, {"$set": {
            "session_status": "expired", "sync_state": "paused", "session_checked_at": now_iso(),
            "state_message": "The portal login has expired. Choose Reconnect to continue syncing."}})
        await alerts.session_expired(self.db, account, reason)

    async def _replay(self, page, recipe: dict, trail: list, home_url: str):
        """Repeat the admin's recorded steps to reach the report. Returns a Download for download recipes."""
        await self.goto(page, recipe.get("start_url") or home_url)
        await self.settle(page)
        if await page.evaluate(CHALLENGE_JS):
            raise SessionExpired("challenge")
        download = None
        for i, step in enumerate(trail):
            last = i == len(trail) - 1
            await asyncio.sleep(PACE_SECONDS / 2)
            if step["t"] == "click":
                if last and recipe["kind"] == "download":
                    async with page.expect_download(timeout=90000) as info:
                        await self._replay_click(page, step)
                    download = await info.value
                else:
                    await self._replay_click(page, step)
                    await self.settle(page, 0.6)
            elif step["t"] == "select":
                await page.locator(step["sel"]).select_option(step["value"])
            elif step["t"] == "type":
                await page.keyboard.type(step["text"], delay=15)
            elif step["t"] == "key":
                await page.keyboard.press(step["key"])
                await self.settle(page, 0.6)
            if await page.evaluate(CHALLENGE_JS):
                raise SessionExpired("challenge")
        return download

    @staticmethod
    async def _replay_click(page, step: dict) -> None:
        loc = None
        if step.get("sel") and not step.get("iframe"):
            cand = page.locator(step["sel"])
            try:
                if await cand.count() == 1:
                    loc = cand
            except Exception:  # noqa: BLE001
                loc = None
        if loc is None and step.get("text"):
            cand = page.get_by_text(step["text"], exact=True)
            if await cand.count():
                loc = cand.first
        if loc is not None:
            await loc.click(timeout=15000)
        elif step.get("iframe"):
            await page.mouse.click(step["x"], step["y"])
        else:
            raise RecipeBroken("step_not_found")

    async def run_sync(self, job: dict) -> None:
        db, run_id = self.db, job["run_id"]
        account = await db.portal_accounts.find_one({"id": job["account_id"], "deleted": {"$ne": True}}, {"_id": 0})
        if not account:
            await store.finish_run(db, run_id, "failed", "This portal account no longer exists.")
            return
        label = PORTALS[account["portal"]]["label"]
        await db.portal_runs.update_one({"id": run_id}, {"$set": {"status": "running"}})
        await db.portal_accounts.update_one({"id": account["id"]}, {"$set": {"sync_state": "syncing", "state_message": ""}})

        async def done(status: str, message: str, state: str = "idle") -> None:
            await store.finish_run(db, run_id, status, message)
            await db.portal_accounts.update_one({"id": account["id"]}, {"$set": {
                "sync_state": state, "state_message": "" if status == "success" else message}})

        if account.get("session_status") != "connected" or not account.get("session_enc"):
            await store.run_error(db, run_id, "This account is not connected to the portal.")
            await done("paused", "Not connected. Choose Connect and complete the portal login.", "paused")
            return
        recipes = await db.portal_recipes.find({"account_id": account["id"], "deleted": {"$ne": True}}, {"_id": 0}).to_list(20)
        recipes.sort(key=lambda r: TYPE_ORDER.get(r["data_type"], 9))
        if not recipes:
            msg = (f"Connected to {label}, but no report screen has been set up for this account yet. Open the portal "
                   "window, go to the report and choose 'Read this screen' with 'Repeat on every sync' ticked — or "
                   "upload the report file.")
            await store.run_error(db, run_id, msg)
            await done("needs_setup", msg)
            return
        ctx = None
        try:
            await store.run_progress(db, run_id, "session", "Checking the saved portal login")
            await self.start_browser()
            ctx = await self.new_context(json.loads(dec(account["session_enc"])), await self.account_url(account))
            page, ok = await self.check_session(ctx, account)
            await db.portal_accounts.update_one({"id": account["id"]}, {"$set": {"session_checked_at": now_iso()}})
            if not ok:
                await store.run_error(db, run_id, "The portal login has expired. Reconnect this account to continue.")
                await store.finish_run(db, run_id, "paused", "Session expired")
                await self._expire(account, "")
                return
            await page.close()
            imported, errors = 0, 0
            resume = account.get("resume") or {}
            for rc in recipes:
                dt = rc["data_type"]
                await store.run_progress(db, run_id, dt, f"Reading {dt} from {label}")
                trail = json.loads(dec(rc["trail_enc"])) if rc.get("trail_enc") else []
                data, attempt = None, 0
                while True:
                    attempt += 1
                    page = await ctx.new_page()
                    try:
                        dl = await self._replay(page, rc, trail, account["home_url"])
                        if rc["kind"] == "download":
                            path = os.path.join(tempfile.gettempdir(), f"psync_{new_id()}")
                            try:
                                await dl.save_as(path)
                                with open(path, "rb") as f:
                                    raw = f.read()
                            finally:
                                if os.path.exists(path):
                                    os.remove(path)
                            tables = await asyncio.to_thread(ingest.parse_file, dl.suggested_filename or "", raw)
                            if not tables:
                                raise RecipeBroken("empty_file")
                            data = {"tables": tables, "filename": dl.suggested_filename or ""}
                        else:
                            start_page = int(resume.get(rc["id"], 1))

                            async def on_page(n, total, _dt=dt, _rid=rc["id"]):
                                await store.run_progress(db, run_id, _dt, f"Reading {_dt}: page {n}, {total} row(s) so far")
                                await db.portal_runs.update_one({"id": run_id}, {"$set": {f"checkpoint.{_rid}": n}})

                            got = await self.read_paged(page, rc.get("headers"), True, start_page, on_page)
                            data = {"tables": [{"name": dt, **got}], "filename": ""}
                        break
                    except SessionExpired:
                        raise
                    except RecipeBroken:
                        data = None
                        await store.run_error(db, run_id, f"The {dt} report screen could not be reached the way it "
                                              "was set up. Open the portal window and set up that screen again.", dt)
                        break
                    except Exception as e:  # noqa: BLE001
                        if _temporary(e) and attempt < 3:
                            await store.run_progress(db, run_id, dt, f"The portal was slow to answer. Trying again ({attempt}/2)")
                            await asyncio.sleep(5 * attempt * attempt)
                            continue
                        log.exception("recipe failed")
                        cp = (await db.portal_runs.find_one({"id": run_id}, {"_id": 0, "checkpoint": 1}) or {}).get("checkpoint") or {}
                        if cp.get(rc["id"]):
                            await db.portal_accounts.update_one({"id": account["id"]}, {"$set": {f"resume.{rc['id']}": cp[rc["id"]]}})
                        await store.run_error(db, run_id, friendly_error(e), dt)
                        break
                    finally:
                        try:
                            await page.close()
                        except Exception:  # noqa: BLE001
                            pass
                if data is None:
                    errors += 1
                    continue
                imp = await store.store_import(db, account, run_id, "sync", data["filename"], data["tables"])
                res = await store.process_import(db, account, imp["id"], run_id, data_type=dt if len(data["tables"]) == 1 else None)
                if any(t["state"] != "processed" for t in res["tables"]):
                    errors += 1
                    await store.run_error(db, run_id, f"The columns of the {dt} report were not recognised. "
                                          "Open Sync History and match the columns.", dt)
                if any(t["state"] == "processed" for t in res["tables"]):
                    imported += 1
                await db.portal_accounts.update_one({"id": account["id"]}, {"$unset": {f"resume.{rc['id']}": ""}})
                await asyncio.sleep(PACE_SECONDS)
            if errors and not imported:
                await done("failed", "Nothing could be read from the portal in this run.", "failed")
            elif errors:
                await done("partial", "Some reports were read; others need attention.")
            else:
                await done("success", "Sync complete")
        except SessionExpired:
            await store.run_error(db, run_id, "The portal asked for a login, CAPTCHA or OTP in the middle of the sync. "
                                              "Reconnect this account to continue.")
            await store.finish_run(db, run_id, "paused", "The portal asked for a login again")
            await self._expire(account, "The portal asked for a login again during a sync.")
        except Exception as e:  # noqa: BLE001
            log.exception("sync failed")
            msg = friendly_error(e)
            await store.run_error(db, run_id, msg)
            await done("failed", msg, "paused" if "browser_unavailable" in str(e) else "failed")
        finally:
            if ctx:
                try:
                    await ctx.close()
                except Exception:  # noqa: BLE001
                    pass

    async def run_test(self, job: dict) -> None:
        db = self.db
        account = await db.portal_accounts.find_one({"id": job["account_id"], "deleted": {"$ne": True}}, {"_id": 0})
        if not account or not account.get("session_enc") or not account.get("home_url"):
            return
        ctx = None
        try:
            await self.start_browser()
            ctx = await self.new_context(json.loads(dec(account["session_enc"])), await self.account_url(account))
            _, ok = await self.check_session(ctx, account)
            if ok:
                await db.portal_accounts.update_one({"id": account["id"]}, {"$set": {
                    "session_status": "connected", "session_checked_at": now_iso(), "expiry_alerted_at": None,
                    "state_message": "Connection test passed: the saved login is still valid."}})
            else:
                await self._expire(account, "")
        except Exception as e:  # noqa: BLE001
            log.exception("test failed")
            await db.portal_accounts.update_one({"id": account["id"]}, {"$set": {"state_message": friendly_error(e)}})
        finally:
            if ctx:
                try:
                    await ctx.close()
                except Exception:  # noqa: BLE001
                    pass

    # ------------------------------------------------------------ main loop
    @staticmethod
    def sweep_tmp() -> None:
        """Only one job runs at a time, so any psync_* left in the temp folder is a leftover."""
        import glob
        for path in glob.glob(os.path.join(tempfile.gettempdir(), "psync_*")):
            if os.path.isdir(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                try:
                    os.remove(path)
                except OSError:
                    pass

    async def main(self) -> None:
        for _ in range(9):
            if await self.acquire():
                break
            await asyncio.sleep(5)
        else:
            log.info("another worker is active; exiting")
            return
        beat = asyncio.ensure_future(self.heartbeat())
        await store.ensure_indexes(self.db)
        await self.recover()
        self.sweep_tmp()
        log.info("portal worker started pid=%s", os.getpid())
        idle_since = utcnow()
        while True:
            job = await self.db.portal_jobs.find_one_and_update(
                {"status": "queued"}, {"$set": {"status": "running", "started_at": now_iso(), "worker": OWNER}},
                sort=[("priority", 1), ("created_at", 1)])
            if not job:
                if (utcnow() - idle_since).total_seconds() > IDLE_EXIT_SECONDS:
                    beat.cancel()
                    await self.db.portal_worker.update_one({"_id": "lock", "owner": OWNER},
                                                           {"$unset": {"heartbeat_at": ""}})
                    if not await self.db.portal_jobs.find_one({"status": "queued"}, {"_id": 0, "id": 1}):
                        log.info("idle; exiting")
                        return
                    await self.db.portal_worker.update_one({"_id": "lock", "owner": OWNER},
                                                           {"$set": {"heartbeat_at": utcnow()}})
                    beat = asyncio.ensure_future(self.heartbeat())
                    idle_since = utcnow()
                    continue
                await asyncio.sleep(1.5)
                continue
            status, err = "done", ""
            try:
                await {"login": self.run_login, "sync": self.run_sync, "test": self.run_test}[job["type"]](job)
            except Exception as e:  # noqa: BLE001
                log.exception("job failed")
                status, err = "failed", str(e)[:300]
                if job["type"] == "login":
                    await self.db.portal_live.update_one({"id": job.get("session_id")}, {"$set": {
                        "status": "failed", "message": friendly_error(e)}})
            finally:
                await self.stop_browser()
                self.sweep_tmp()
            await self.db.portal_jobs.update_one({"id": job["id"]}, {"$set": {
                "status": status, "error": err, "finished_at": now_iso()}})
            idle_since = utcnow()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s - %(message)s")
    asyncio.run(Worker().main())
