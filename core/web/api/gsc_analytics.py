"""
SerpTect — Web UI Google Search Console Analytics Router
Exposes cached + live-synced Search Console Overview, Performance, Changes,
Insights (HHI + Striking Distance + CTR + Drops), Index Health, and Explorer APIs.
"""

from __future__ import annotations

import base64
import re
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from core.application.gsc_analytics_service import GSCAnalyticsService
from core.application.gsc_csv_importer import GSCCSVImporter

router = APIRouter(prefix="/api/v1/projects/{tenant_slug}/gsc", tags=["Search Console Analytics"])


def _validate_slug(tenant_slug: str) -> str:
    clean = tenant_slug.lower().strip()
    if not re.fullmatch(r"[a-z0-9_-]+", clean):
        raise HTTPException(status_code=400, detail="Invalid tenant slug")
    return clean


class SyncRequest(BaseModel):
    days: int = Field(14, ge=7, le=90)
    country: str = Field("ALL")
    device: str = Field("ALL")
    force: bool = Field(True)


class InspectUrlRequest(BaseModel):
    url: str = Field(..., min_length=1, description="Full URL or site-relative path to inspect")


class ImportCSVRequest(BaseModel):
    filename: str = Field(..., min_length=1, description="Original .csv or .zip filename")
    content_text: Optional[str] = Field(None, description="UTF-8 CSV text payload")
    content_base64: Optional[str] = Field(None, description="Base64-encoded .csv or .zip payload")
    data_type: Optional[str] = Field(None, description="Optional override: queries, pages, dates, countries, devices")


@router.get("/overview")
def gsc_overview(
    tenant_slug: str,
    days: int = Query(14, ge=7, le=90),
    country: str = Query("ALL"),
    device: str = Query("ALL"),
    sync_if_empty: bool = Query(True),
):
    clean = _validate_slug(tenant_slug)
    svc = GSCAnalyticsService()
    return svc.get_overview(clean, days=days, country=country, device=device, sync_if_empty=sync_if_empty)


@router.get("/performance")
def gsc_performance(
    tenant_slug: str,
    days: int = Query(14, ge=7, le=90),
    country: str = Query("ALL"),
    device: str = Query("ALL"),
    brand_filter: str = Query("ALL"),
    search: str = Query(""),
    limit: int = Query(100, ge=1, le=5000),
):
    clean = _validate_slug(tenant_slug)
    svc = GSCAnalyticsService()
    return svc.get_performance(
        clean,
        days=days,
        country=country,
        device=device,
        brand_filter=brand_filter,
        search=search,
        limit=limit,
    )


@router.get("/changes")
def gsc_changes(
    tenant_slug: str,
    days: int = Query(14, ge=7, le=90),
    country: str = Query("ALL"),
    device: str = Query("ALL"),
):
    clean = _validate_slug(tenant_slug)
    svc = GSCAnalyticsService()
    return svc.get_changes(clean, days=days, country=country, device=device)


@router.get("/insights")
def gsc_insights(
    tenant_slug: str,
    days: int = Query(14, ge=7, le=90),
    country: str = Query("ALL"),
    device: str = Query("ALL"),
):
    clean = _validate_slug(tenant_slug)
    svc = GSCAnalyticsService()
    return svc.get_insights(clean, days=days, country=country, device=device)


@router.get("/index-health")
def gsc_index_health(tenant_slug: str):
    clean = _validate_slug(tenant_slug)
    svc = GSCAnalyticsService()
    return svc.get_index_health(clean)


@router.post("/index-health/inspect")
def gsc_inspect_url(tenant_slug: str, req: InspectUrlRequest):
    clean = _validate_slug(tenant_slug)
    svc = GSCAnalyticsService()
    return svc.inspect_url_live(clean, req.url)


@router.get("/explorer")
def gsc_explorer(
    tenant_slug: str,
    target_type: str = Query("query"),
    q: str = Query(""),
    days: int = Query(14, ge=7, le=90),
):
    clean = _validate_slug(tenant_slug)
    svc = GSCAnalyticsService()
    return svc.explore_target(clean, target_type=target_type, q=q, days=days)


@router.post("/sync")
def gsc_sync(tenant_slug: str, req: Optional[SyncRequest] = None):
    clean = _validate_slug(tenant_slug)
    payload = req or SyncRequest()
    svc = GSCAnalyticsService()
    return svc.sync_snapshot(
        clean,
        days=payload.days,
        country=payload.country,
        device=payload.device,
        force=payload.force,
    )


@router.post("/import-csv")
def gsc_import_csv(tenant_slug: str, req: ImportCSVRequest):
    """Imports an official Google Search Console .csv or .zip export into local tenant SQLite DB."""
    clean = _validate_slug(tenant_slug)
    if req.content_base64:
        try:
            raw_bytes = base64.b64decode(req.content_base64)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid base64 payload: {exc}")
    elif req.content_text is not None:
        raw_bytes = req.content_text.encode("utf-8")
    else:
        raise HTTPException(status_code=400, detail="Provide either content_text or content_base64.")

    try:
        return GSCCSVImporter().import_bytes(clean, raw_bytes, filename=req.filename, override_type=req.data_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/imports")
def gsc_get_imports(
    tenant_slug: str,
    dim_type: Optional[str] = Query(None),
    search: str = Query(""),
    limit: int = Query(200, ge=1, le=2000),
):
    """Returns imported Google Search Console CSV/ZIP summaries and rows for a tenant."""
    clean = _validate_slug(tenant_slug)
    return GSCCSVImporter().get_imports(clean, dim_type=dim_type, search=search, limit=limit)
