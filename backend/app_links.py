"""One source of truth for the host used in outbound links.

Production traffic reaches the app on the default deploy domain as well as the
customer's own domain, so every emailed or messaged link must carry the branded
host (CANONICAL_APP_URL). A preview origin keeps its own host, otherwise test
mails sent from preview would point at production.
"""
import os

PREVIEW_MARKERS = ("preview.emergentagent.com", "localhost", "127.0.0.1")


def public_base(origin: str = "") -> str:
    canonical = (os.environ.get("CANONICAL_APP_URL") or "").strip().rstrip("/")
    o = (origin or "").strip().rstrip("/")
    if o and any(m in o for m in PREVIEW_MARKERS):
        return o
    if canonical:
        return canonical
    return o or (os.environ.get("PUBLIC_APP_URL") or "").strip().rstrip("/")


def public_link(path: str = "", origin: str = "") -> str:
    base = public_base(origin)
    if not path:
        return base
    return f"{base}{path}" if path.startswith("/") else f"{base}/{path}"
