"""Multi-portal Excel / CSV import for SIDH, Sankalp and JSDMS.

Sits next to portal_sync (browser synchronisation) and reuses the same portal
definitions, the same Aadhaar/biometric stripping and the same audit log. Nothing
reaches a live ERP collection without passing the module's own service layer.
"""
from .router import build_router as build  # noqa: F401
