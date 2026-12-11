"""Routes for the multi-company backbone (mounted by server.py)."""
from __future__ import annotations

import os
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict

from . import backfill, guard
from .admins import AcceptInviteIn, Admins, CompanyAdminIn, CompanyAdminPatch

SUPER_ROLES = {"admin", "super_admin"}


def _origin(request: Request) -> str:
    """Host to put in emailed links.

    Live traffic can arrive on the default deploy domain (*.emergent.host) as well
    as the customer's own domain, but every invitation must carry the branded
    domain, so any non-preview origin is rewritten to CANONICAL_APP_URL. Preview
    keeps its own host, otherwise test invites would point at production.
    """
    canonical = (os.environ.get("CANONICAL_APP_URL") or "").strip().rstrip("/")
    o = (request.headers.get("origin") or "").strip()
    if not o.startswith("http"):
        ref = (request.headers.get("referer") or "").strip()
        parts = ref.split("/")
        o = f"{parts[0]}//{parts[2]}" if ref.startswith("http") and len(parts) >= 3 else ""
    o = o.rstrip("/")
    if not o:
        return canonical
    if canonical and "preview.emergentagent.com" not in o and "localhost" not in o:
        return canonical
    return o


class ModeIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    mode: str = "report"


class ReviewResolveIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    company_id: str


def build(ctx: dict):
    db = ctx["db"]
    get_current_user = ctx["get_current_user"]
    hash_password = ctx["hash_password"]
    menu_registry = ctx["menu_registry"]
    send_invite_email = ctx["send_invite_email"]

    portal = (os.environ.get("PUBLIC_APP_URL") or ctx.get("portal_url") or "").strip()
    admins = Admins(db, hash_password, menu_registry, portal)
    router = APIRouter(prefix="/api", tags=["tenancy"])

    async def super_admin(user: dict = Depends(get_current_user)) -> dict:
        if user.get("role") not in SUPER_ROLES:
            raise HTTPException(403, "Only the Super Admin can manage Company Admins")
        return user

    # ---------------- Company Admin Management (Super Admin only) ----------
    @router.get("/company-admins")
    async def list_company_admins(company_id: Optional[str] = None, status: Optional[str] = None,
                                  _=Depends(super_admin)):
        return await admins.list_admins(company_id, status)

    @router.get("/company-admins/modules")
    async def list_modules(_=Depends(super_admin)):
        return [{"id": m["id"], "label": m["label"], "parent": m.get("parent")} for m in menu_registry]

    @router.post("/company-admins", status_code=201)
    async def create_company_admin(body: CompanyAdminIn, request: Request, actor=Depends(super_admin)):
        res = await admins.create(body, actor, _origin(request))
        if res.get("invite_token"):
            mail = await send_invite_email(
                to_email=res["email"], name=body.name,
                link=res["invite_link"], purpose="invite",
            )
            res["email_sent"] = bool(mail.get("sent"))
            res["email_reason"] = mail.get("reason")
        return res

    @router.patch("/company-admins/{uid}")
    async def update_company_admin(uid: str, body: CompanyAdminPatch, actor=Depends(super_admin)):
        return await admins.update(uid, body, actor)

    @router.post("/company-admins/{uid}/status")
    async def change_status(uid: str, status: str = Body(..., embed=True), actor=Depends(super_admin)):
        return await admins.set_status(uid, status, actor)

    @router.post("/company-admins/{uid}/reset-password")
    async def reset_password(uid: str, request: Request, actor=Depends(super_admin)):
        res = await admins.reset_password(uid, actor, _origin(request))
        mail = await send_invite_email(to_email=res["email"], name="", link=res["invite_link"], purpose="reset")
        res["email_sent"] = bool(mail.get("sent"))
        res["email_reason"] = mail.get("reason")
        return res

    @router.post("/company-admins/{uid}/resend-invite")
    async def resend_invite(uid: str, request: Request, actor=Depends(super_admin)):
        res = await admins.resend_invite(uid, actor, _origin(request))
        mail = await send_invite_email(to_email=res["email"], name="", link=res["invite_link"], purpose="invite")
        res["email_sent"] = bool(mail.get("sent"))
        res["email_reason"] = mail.get("reason")
        return res

    @router.get("/company-admins/{uid}/login-history")
    async def login_history(uid: str, limit: int = Query(100, le=500), _=Depends(super_admin)):
        return await admins.login_history(uid, limit)

    @router.get("/company-admins/{uid}/activity")
    async def activity(uid: str, limit: int = Query(100, le=500), _=Depends(super_admin)):
        return await admins.activity(uid, limit)

    # ---------------- Invitation acceptance (public) -----------------------
    @router.get("/auth/invite/{token}")
    async def check_invite(token: str):
        return await admins.check_invite(token)

    @router.post("/auth/invite/accept")
    async def accept_invite(body: AcceptInviteIn):
        return await admins.accept_invite(body)

    # ---------------- Company mapping / migration --------------------------
    @router.get("/tenancy/analyze")
    async def analyze(_=Depends(super_admin)):
        return await backfill.analyze(db)

    @router.post("/tenancy/apply")
    async def apply(collections: Optional[List[str]] = Body(None, embed=True), actor=Depends(super_admin)):
        return await backfill.apply(db, actor, collections)

    @router.get("/tenancy/runs")
    async def runs(_=Depends(super_admin)):
        return await db[backfill.RUNS].find({}, {"_id": 0}).sort("at", -1).to_list(50)

    @router.get("/tenancy/review")
    async def review(status: str = "pending", limit: int = Query(200, le=1000), _=Depends(super_admin)):
        return await backfill.review_queue(db, status, limit)

    @router.get("/tenancy/review/count")
    async def review_count(_=Depends(super_admin)):
        return {"pending": await db[backfill.REVIEW].count_documents({"status": "pending"})}

    @router.post("/tenancy/review/{review_id}/resolve")
    async def resolve(review_id: str, body: ReviewResolveIn, actor=Depends(super_admin)):
        res = await backfill.resolve_review(db, review_id, body.company_id, actor)
        if not res.get("ok"):
            raise HTTPException(404, "Review item not found")
        return res

    # ---------------- Isolation guard --------------------------------------
    @router.get("/tenancy/isolation")
    async def isolation(_=Depends(super_admin)):
        return await guard.violation_summary(db)

    @router.get("/tenancy/isolation/violations")
    async def isolation_violations(limit: int = Query(200, le=1000), _=Depends(super_admin)):
        return await guard.violations(db, limit)

    @router.post("/tenancy/isolation/mode")
    async def isolation_mode(body: ModeIn, actor=Depends(super_admin)):
        return await guard.set_mode(db, body.mode, actor)

    async def startup() -> None:
        try:
            await db[backfill.REVIEW].create_index([("collection", 1), ("record_id", 1)], unique=True)
            await db["admin_invites"].create_index("token_hash")
            await db[guard.VIOLATIONS].create_index([("at", -1)])
        except Exception:  # noqa: BLE001
            pass

    return router, startup
