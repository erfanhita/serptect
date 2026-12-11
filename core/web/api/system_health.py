"""
SerpTect — Web UI System Health & Infrastructure API
Thin REST router delegating diagnostics to `SystemHealthService`.
"""

from typing import Optional
from fastapi import APIRouter, Query
from core.application.system_health_service import SystemHealthService

router = APIRouter(prefix="/api/v1/system-health", tags=["System Health"])


@router.get("")
def get_system_health(tenant_slug: Optional[str] = Query(None)):
    """Returns infrastructure health, database metrics, crawler readiness, and security boundaries."""
    return SystemHealthService().get_system_health(tenant_slug=tenant_slug)
