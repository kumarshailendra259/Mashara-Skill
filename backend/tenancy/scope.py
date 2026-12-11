"""Company scope — the single place that decides what is global and what is a tenant's.

* Super Admin  → GLOBAL. Every company, every record, plus the platform-level
  surfaces listed in `GLOBAL_EXCLUSIVE_PREFIXES`.
* Company Admin → the SAME dashboards, menus, modules and operations as the
  Super Admin, restricted to its own company, minus those platform surfaces.

A new feature therefore needs no extra wiring: a Company Admin inherits it the
moment the Super Admin has it, and only an explicitly listed global surface
stays out of reach.
"""
from __future__ import annotations

import re
from contextvars import ContextVar
from typing import Optional

from motor.motor_asyncio import AsyncIOMotorCollection

SUPER_ROLES = {"admin", "super_admin"}
COMPANY_ADMIN_ROLES = {"company_admin"}

# Platform-level administration: Super Admin only, through the UI, a direct URL
# or the raw API.
GLOBAL_EXCLUSIVE_PREFIXES = (
    "/api/companies-admin",      # tenant console (companies + company admins)
    "/api/company-admins",       # company admin accounts
    "/api/tenancy",              # company mapping / isolation console
    "/api/subscription/admin",   # platform pricing, coupons, grants, global audit
    "/api/admin/",               # cross-tenant data maintenance utilities
)

# Companies themselves are created and managed by the Super Admin. Reading is
# allowed so a Company Admin can still see its own company profile.
_COMPANY_WRITE = re.compile(r"^/api/(entities/company|companies)(/|$)")
_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def is_global_exclusive(path: str, method: str = "GET") -> bool:
    if path.startswith(GLOBAL_EXCLUSIVE_PREFIXES):
        return True
    return method.upper() in _WRITE_METHODS and bool(_COMPANY_WRITE.match(path))


# ---------------------------------------------------------------------------
# Automatic company stamping
# ---------------------------------------------------------------------------
# Set once per request from the authenticated user (never for a Super Admin, who
# picks the company explicitly). Every document written while it is set gets the
# company_id, so a record created by a Company Admin can never land in another
# tenant — including from collections that do not exist yet.
CURRENT_COMPANY: ContextVar[Optional[str]] = ContextVar("current_company", default=None)

# Documents that are not owned by one company.
NO_STAMP = {"companies", "tenancy_settings", "subscription_catalog", "subscription_pricing"}


class _Collection:
    """Motor collection proxy that stamps company_id on inserts."""

    def __init__(self, coll, name: str):
        object.__setattr__(self, "_coll", coll)
        object.__setattr__(self, "_name", name)

    def __getattr__(self, item):
        return getattr(object.__getattribute__(self, "_coll"), item)

    def _stamp(self, doc):
        cid = CURRENT_COMPANY.get()
        name = object.__getattribute__(self, "_name")
        if cid and name not in NO_STAMP and isinstance(doc, dict) and not doc.get("company_id"):
            doc["company_id"] = cid
        return doc

    def insert_one(self, doc, *args, **kwargs):
        return object.__getattribute__(self, "_coll").insert_one(self._stamp(doc), *args, **kwargs)

    def insert_many(self, docs, *args, **kwargs):
        return object.__getattribute__(self, "_coll").insert_many(
            [self._stamp(d) for d in docs], *args, **kwargs)


class TenantDB:
    """Motor database proxy returning stamping collections."""

    def __init__(self, database):
        object.__setattr__(self, "_db", database)

    @property
    def raw(self):
        return object.__getattribute__(self, "_db")

    def __getattr__(self, name):
        attr = getattr(object.__getattribute__(self, "_db"), name)
        return _Collection(attr, name) if isinstance(attr, AsyncIOMotorCollection) else attr

    def __getitem__(self, name):
        return _Collection(object.__getattribute__(self, "_db")[name], name)
