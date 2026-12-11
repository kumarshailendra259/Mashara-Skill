"""Company Admin Management — Super Admin only.

Creates and governs the tenant-level administrator of one company: invitation,
activation/suspension, password reset, module access, login history and
activity trail. Company Admins can never be created or promoted from here by
anyone other than a Super Admin, and a Company Admin can never reach these
endpoints.
"""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, EmailStr, Field

INVITES = "admin_invites"
AUDIT = "audit_log"
ROLE = "company_admin"
STATUSES = ("active", "inactive", "suspended")
INVITE_DAYS = 7


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


class CompanyAdminIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    company_id: str = Field(min_length=1)
    name: str = Field(min_length=2)
    email: EmailStr
    mobile: str = ""
    designation: str = "Company Admin"
    module_access: List[str] = Field(default_factory=list)
    status: str = "active"
    send_invite: bool = True


class CompanyAdminPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: Optional[str] = None
    mobile: Optional[str] = None
    designation: Optional[str] = None
    company_id: Optional[str] = None
    status: Optional[str] = None
    module_access: Optional[List[str]] = None


class AcceptInviteIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    token: str = Field(min_length=10)
    password: str = Field(min_length=8)


class Admins:
    """All Company Admin operations, kept out of server.py."""

    def __init__(self, db, hash_password, menu_registry, portal_url: str):
        self.db = db
        self.hash_password = hash_password
        self.menus = menu_registry
        self.portal_url = portal_url.rstrip("/")

    # ---- helpers ----------------------------------------------------------
    async def _company(self, company_id: str) -> dict:
        c = await self.db.companies.find_one({"id": company_id}, {"_id": 0, "id": 1, "name": 1, "company_code": 1})
        if not c:
            raise HTTPException(400, "Company not found in Company Master")
        return c

    async def _next_admin_code(self, company_code: Optional[str]) -> str:
        n = await self.db.users.count_documents({"role": ROLE}) + 1
        base = (company_code or "CA").upper()[:8]
        for _ in range(50):
            code = f"{base}-CA{n:03d}"
            if not await self.db.users.find_one({"admin_code": code}, {"_id": 1}):
                return code
            n += 1
        return f"{base}-CA{uuid.uuid4().hex[:4].upper()}"

    async def _audit(self, actor: dict, action: str, target: dict, extra: Optional[dict] = None) -> None:
        await self.db[AUDIT].insert_one({
            "id": str(uuid.uuid4()), "at": now(), "scope": "company_admin",
            "action": action,
            "actor_id": actor.get("id"), "actor_email": actor.get("email"), "actor_role": actor.get("role"),
            "target_user_id": target.get("id"), "target_email": target.get("email"),
            "company_id": target.get("company_id"),
            "details": extra or {},
        })

    async def _issue_invite(self, user: dict, purpose: str = "invite") -> str:
        raw = secrets.token_urlsafe(32)
        await self.db[INVITES].update_one(
            {"user_id": user["id"], "status": "pending"},
            {"$set": {"status": "superseded"}},
        )
        await self.db[INVITES].insert_one({
            "id": str(uuid.uuid4()), "user_id": user["id"], "email": user["email"],
            "token_hash": _hash_token(raw), "purpose": purpose, "status": "pending",
            "created_at": now(),
            "expires_at": (datetime.now(timezone.utc) + timedelta(days=INVITE_DAYS)).isoformat(),
        })
        return raw

    def invite_link(self, raw: str, base: str = "") -> str:
        """Prefer the domain the Super Admin is actually using, so the invitee
        lands on the same host the API is served from (no cross-origin call)."""
        root = (base or self.portal_url or "").rstrip("/")
        return f"{root}/invite/{raw}"

    # ---- queries ----------------------------------------------------------
    async def list_admins(self, company_id: Optional[str] = None, status: Optional[str] = None) -> List[dict]:
        q: dict = {"role": ROLE}
        if company_id:
            q["company_id"] = company_id
        if status:
            q["account_status"] = status
        users = await self.db.users.find(q, {"_id": 0, "password_hash": 0}).sort("created_at", -1).to_list(500)
        cids = [u.get("company_id") for u in users if u.get("company_id")]
        comps = {}
        if cids:
            async for c in self.db.companies.find({"id": {"$in": cids}}, {"_id": 0, "id": 1, "name": 1, "company_code": 1}):
                comps[c["id"]] = c
        out = []
        for u in users:
            comp = comps.get(u.get("company_id")) or {}
            last = await self.db.login_logs.find_one(
                {"user_id": u["id"], "success": True}, {"_id": 0, "at": 1}, sort=[("at", -1)])
            pending = await self.db[INVITES].count_documents({"user_id": u["id"], "status": "pending"})
            out.append({
                "id": u["id"], "admin_code": u.get("admin_code"), "name": u.get("name"),
                "email": u.get("email"), "mobile": u.get("mobile"),
                "designation": u.get("designation") or "Company Admin",
                "company_id": u.get("company_id"), "company_name": comp.get("name"),
                "company_code": comp.get("company_code"),
                "status": u.get("account_status") or ("active" if u.get("is_active", True) else "inactive"),
                "is_active": u.get("is_active", True),
                "module_access": u.get("module_access") or [],
                "created_at": u.get("created_at"),
                "last_login_at": (last or {}).get("at"),
                "invite_pending": pending > 0,
                "password_set": bool(u.get("password_hash_set", True)),
            })
        return out

    async def login_history(self, uid: str, limit: int = 100) -> List[dict]:
        return await self.db.login_logs.find({"user_id": uid}, {"_id": 0}).sort("at", -1).to_list(limit)

    async def activity(self, uid: str, limit: int = 100) -> List[dict]:
        rows = await self.db[AUDIT].find(
            {"$or": [{"actor_id": uid}, {"target_user_id": uid}]}, {"_id": 0},
        ).sort("at", -1).to_list(limit)
        return rows

    # ---- mutations --------------------------------------------------------
    async def create(self, body: CompanyAdminIn, actor: dict, base: str = "") -> dict:
        email = body.email.lower().strip()
        if await self.db.users.find_one({"email": email}, {"_id": 1}):
            raise HTTPException(400, "A user with this email already exists")
        if body.status not in STATUSES:
            raise HTTPException(400, "Invalid status")
        comp = await self._company(body.company_id)
        code = await self._next_admin_code(comp.get("company_code"))
        uid = str(uuid.uuid4())
        temp = secrets.token_urlsafe(16)
        doc = {
            "id": uid, "email": email, "name": body.name.strip(), "role": ROLE,
            "admin_code": code, "designation": body.designation.strip() or "Company Admin",
            "mobile": (body.mobile or "").strip() or None,
            "company_id": comp["id"], "company_code": comp.get("company_code"),
            "active_company_id": comp["id"],
            "assigned_center_ids": [], "assigned_partner_id": None,
            "module_access": body.module_access or [],
            "account_status": body.status,
            "is_active": body.status == "active",
            "password_hash": self.hash_password(temp),
            "password_hash_set": False,
            "created_at": now(), "created_by": actor.get("id"),
        }
        await self.db.users.insert_one(dict(doc))
        invite = None
        if body.send_invite:
            invite = await self._issue_invite(doc, "invite")
        await self._audit(actor, "create", doc, {"admin_code": code, "company": comp.get("name")})
        return {"id": uid, "admin_code": code, "email": email, "company_id": comp["id"],
                "invite_token": invite, "invite_link": self.invite_link(invite, base) if invite else None}

    async def _get(self, uid: str) -> dict:
        u = await self.db.users.find_one({"id": uid}, {"_id": 0, "password_hash": 0})
        if not u:
            raise HTTPException(404, "Company Admin not found")
        if u.get("role") != ROLE:
            raise HTTPException(400, "This user is not a Company Admin")
        return u

    async def update(self, uid: str, body: CompanyAdminPatch, actor: dict) -> dict:
        u = await self._get(uid)
        upd: dict = {}
        if body.name is not None:
            upd["name"] = body.name.strip()
        if body.mobile is not None:
            upd["mobile"] = body.mobile.strip() or None
        if body.designation is not None:
            upd["designation"] = body.designation.strip() or "Company Admin"
        if body.module_access is not None:
            upd["module_access"] = body.module_access
        if body.company_id and body.company_id != u.get("company_id"):
            comp = await self._company(body.company_id)
            upd["company_id"] = comp["id"]
            upd["company_code"] = comp.get("company_code")
            upd["active_company_id"] = comp["id"]
            upd["assigned_center_ids"] = []
            upd["_associated_center_ids"] = None
        if body.status is not None:
            if body.status not in STATUSES:
                raise HTTPException(400, "Invalid status")
            upd["account_status"] = body.status
            upd["is_active"] = body.status == "active"
            if body.status != "active":
                upd["deactivated_reason"] = f"admin_{body.status}"
                upd["deactivated_at"] = now()
        if not upd:
            return {"ok": True, "unchanged": True}
        await self.db.users.update_one({"id": uid}, {"$set": upd})
        await self._audit(actor, "update", u, {"changed": sorted(upd.keys())})
        return {"ok": True, "changed": sorted(upd.keys())}

    async def set_status(self, uid: str, status: str, actor: dict) -> dict:
        return await self.update(uid, CompanyAdminPatch(status=status), actor)

    async def reset_password(self, uid: str, actor: dict, base: str = "") -> dict:
        u = await self._get(uid)
        raw = await self._issue_invite(u, "reset")
        await self.db.users.update_one({"id": uid}, {"$set": {"password_hash_set": False}})
        await self._audit(actor, "reset_password", u)
        return {"ok": True, "invite_token": raw, "invite_link": self.invite_link(raw, base), "email": u["email"]}

    async def resend_invite(self, uid: str, actor: dict, base: str = "") -> dict:
        u = await self._get(uid)
        raw = await self._issue_invite(u, "invite")
        await self._audit(actor, "resend_invite", u)
        return {"ok": True, "invite_token": raw, "invite_link": self.invite_link(raw, base), "email": u["email"]}

    # ---- invitation acceptance (public) ------------------------------------
    async def check_invite(self, raw: str) -> dict:
        inv = await self.db[INVITES].find_one({"token_hash": _hash_token(raw)}, {"_id": 0})
        if not inv or inv.get("status") != "pending":
            return {"valid": False, "reason": "This invitation link is no longer valid"}
        if inv["expires_at"] < now():
            return {"valid": False, "reason": "This invitation link has expired"}
        u = await self.db.users.find_one({"id": inv["user_id"]}, {"_id": 0, "name": 1, "email": 1, "company_id": 1, "role": 1})
        comp = await self.db.companies.find_one({"id": (u or {}).get("company_id")}, {"_id": 0, "name": 1}) if u else None
        return {"valid": True, "purpose": inv.get("purpose"), "name": (u or {}).get("name"),
                "email": (u or {}).get("email"), "company_name": (comp or {}).get("name")}

    async def accept_invite(self, body: AcceptInviteIn) -> dict:
        inv = await self.db[INVITES].find_one({"token_hash": _hash_token(body.token)}, {"_id": 0})
        if not inv or inv.get("status") != "pending" or inv["expires_at"] < now():
            raise HTTPException(400, "This invitation link is no longer valid")
        u = await self.db.users.find_one({"id": inv["user_id"]}, {"_id": 0, "id": 1, "email": 1, "account_status": 1})
        if not u:
            raise HTTPException(400, "Account not found")
        if (u.get("account_status") or "active") == "suspended":
            raise HTTPException(403, "This account is suspended — contact the Super Admin")
        await self.db.users.update_one({"id": u["id"]}, {"$set": {
            "password_hash": self.hash_password(body.password),
            "password_hash_set": True, "is_active": True, "account_status": "active",
            "password_set_at": now(),
        }, "$unset": {"deactivated_reason": "", "deactivated_at": ""}})
        await self.db[INVITES].update_one({"id": inv["id"]}, {"$set": {"status": "used", "used_at": now()}})
        await self.db[AUDIT].insert_one({
            "id": str(uuid.uuid4()), "at": now(), "scope": "company_admin",
            "action": "invite_accepted", "actor_email": u["email"], "target_user_id": u["id"],
            "target_email": u["email"], "details": {"purpose": inv.get("purpose")},
        })
        return {"ok": True, "email": u["email"]}
