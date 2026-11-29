"""Shared constants + helpers for External Portal Synchronization (API process and worker)."""
import os
import socket
import ipaddress
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import quote, unquote, urlparse

import httpx
from cryptography.fernet import Fernet

PORTALS = {
    "sidh": {"label": "SIDH", "name": "Skill India Digital Hub",
             "default_url": "https://www.skillindiadigital.gov.in/home"},
    "sankalp": {"label": "Sankalp", "name": "Sankalp Skill Attendance",
                "default_url": "https://sankalp.skillattendance.ac.in/"},
    "jsdms": {"label": "JSDMS", "name": "Jharkhand Skill Development Mission",
              "default_url": "https://jsdm.jharkhand.gov.in/jsdm/cms/en/"},
}
PORTAL_KEYS = list(PORTALS.keys())
DATA_TYPES = ["batches", "enrollment", "attendance", "completion"]
DATA_TYPE_LABELS = {"batches": "Batch details", "enrollment": "Candidate enrollment",
                    "attendance": "Daily attendance", "completion": "Training completion"}

PACE_SECONDS = 2.0          # fixed gentle pause between portal page loads
MAX_PAGES = 200             # hard stop for page-by-page table reading
LIVE_IDLE_SECONDS = 300     # live portal window closes after this long without admin input
LIVE_MAX_SECONDS = 1800
WORKER_STALE_SECONDS = 25
USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/126.0.0.0 Safari/537.36")
VIEWPORT = {"width": 1280, "height": 800}
NOT_SERVED_MSG = ("This portal screen did not load: the portal's own servers sent an empty page instead of the screen. "
                  "This is a fault on the portal's side (seen on the SIDH admin site). Try again later, or download the "
                  "report on the portal yourself and use 'Upload report'.")
NOT_SERVED_PROXY_MSG = NOT_SERVED_MSG
REFUSED_MSG = ("The India connection service does not allow this government (.gov.in) website, and the portal did not "
               "answer a direct connection from this server because it accepts Indian connections only. Use an India "
               "connection that allows government sites, or upload the report file instead.")
ROUTE_TTL_SECONDS = 600


def proxy_url() -> str:
    """India connection (proxy) for the background browser: http://user:pass@host:port or host:port:user:pass."""
    u = (os.environ.get("PORTAL_SYNC_PROXY_URL") or "").strip()
    if not u or "://" in u:
        return u
    parts = u.split(":")
    if len(parts) >= 4 and parts[1].isdigit():
        user, pw = quote(parts[2], safe=""), quote(":".join(parts[3:]), safe="")
        return f"http://{user}:{pw}@{parts[0]}:{parts[1]}"
    return f"http://{u}"


def browser_proxy():
    u = proxy_url()
    if not u:
        return None
    p = urlparse(u)
    out = {"server": f"{p.scheme}://{p.hostname}" + (f":{p.port}" if p.port else "")}
    if p.username:
        out.update(username=unquote(p.username), password=unquote(p.password or ""))
    return out


_ROUTE_CACHE: dict = {}


async def use_proxy_for(url: str) -> bool:
    """False when no India connection is set, or when the proxy service itself refuses this site (then go direct)."""
    proxy = proxy_url()
    host = urlparse(url or "").hostname
    if not proxy or not host:
        return False
    hit = _ROUTE_CACHE.get(host)
    if hit and time.monotonic() - hit[0] < ROUTE_TTL_SECONDS:
        return hit[1]
    via = True
    try:
        async with httpx.AsyncClient(timeout=15, verify=False, proxy=proxy, headers={"User-Agent": USER_AGENT}) as c:
            async with c.stream("GET", f"https://{host}/"):
                pass
    except httpx.ProxyError as e:
        low = str(e).lower()
        via = not ("403" in low or "not allowed" in low)
    except Exception:  # noqa: BLE001
        pass
    _ROUTE_CACHE[host] = (time.monotonic(), via)
    return via


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return utcnow().isoformat()


def new_id() -> str:
    return str(uuid.uuid4())


def parse_iso(ts):
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _fernet() -> Fernet:
    return Fernet(os.environ["PORTAL_SYNC_KEY"].encode())


def enc(value: str) -> str:
    return _fernet().encrypt((value or "").encode()).decode()


def dec(token: str) -> str:
    if not token:
        return ""
    return _fernet().decrypt(token.encode()).decode()


_HOST_CACHE: dict = {}


def host_is_public(host: str) -> bool:
    """False for loopback / private / link-local targets (blocks the browser from internal services)."""
    if os.environ.get("PORTAL_SYNC_ALLOW_PRIVATE_HOSTS") == "1":
        return True
    if not host:
        return False
    if host in _HOST_CACHE:
        return _HOST_CACHE[host]
    ok = True
    try:
        infos = socket.getaddrinfo(host, None)
        if not infos:
            ok = False
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                    or ip.is_multicast or ip.is_unspecified):
                ok = False
                break
    except (socket.gaierror, ValueError):
        ok = False
    _HOST_CACHE[host] = ok
    return ok


def validate_portal_url(url: str) -> str:
    u = (url or "").strip()
    p = urlparse(u)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("Enter a full web address starting with https://")
    if not host_is_public(p.hostname):
        raise ValueError("This address is not a public website and cannot be used as a portal address.")
    return u


def origin_of(url: str) -> str:
    p = urlparse(url or "")
    return f"{p.scheme}://{p.netloc}" if p.scheme and p.netloc else ""


def path_of(url: str) -> str:
    return (urlparse(url or "").path or "/").rstrip("/") or "/"


def friendly_error(exc) -> str:
    """Plain-language message for an automation failure (no technical codes)."""
    s = str(exc or "")
    low = s.lower()
    if "err_name_not_resolved" in low or "getaddrinfo" in low or "name or service not known" in low:
        return "The portal address could not be found. Check the web address saved for this portal."
    if ("timeout" in low or "timed out" in low or "err_connection" in low or "err_timed_out" in low
            or "connecterror" in low or "err_address_unreachable" in low):
        return ("The portal did not respond from this server. It may be down, or it may not accept "
                "connections from outside India. You can upload the report file instead.")
    if "err_cert" in low or "ssl" in low:
        return "The portal's security certificate could not be verified, so the page was not opened."
    if "executable doesn't exist" in low or "browser_unavailable" in low:
        return "The background browser is not available on this server, so the portal could not be opened."
    if "download" in low and "fail" in low:
        return "The portal did not provide the report file. Please try again."
    if "target closed" in low or "browser has been closed" in low or "target page" in low:
        return "The portal window closed unexpectedly. Please try again."
    return "Something went wrong while working with the portal. Please try again; if it repeats, reconnect the account."
