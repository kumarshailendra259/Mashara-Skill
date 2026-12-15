"""HTTP surface for the HRMS workspace."""
from fastapi import APIRouter

from . import org, reporting
from .core import D, ensure_indexes


def build(deps: dict):
    d = D(deps)
    router = APIRouter(prefix="/api/hrms", tags=["hrms"])
    org.mount(router, d)
    reporting.mount(router, d)

    async def startup():
        await ensure_indexes(d)

    return router, startup
