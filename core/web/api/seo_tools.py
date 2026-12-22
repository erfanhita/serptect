"""
SerpTect — Real-World SEO Tools REST Router
Exposes Keywords CSV import, Backlink Spam Audit / Disavow Builder,
SSRF-guarded Speed & CWV Readiness Audit, and Scheduled Regression Monitor APIs.
"""

from __future__ import annotations

import base64
import re
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from core.application.backlink_disavow import audit_backlinks_csv
from core.application.keywords_csv_importer import KeywordsCSVImporter
from core.application.monitor_service import AuditMonitorService
from core.application.speed_audit import run_speed_audit
from core.crawler.security import SecurityCrawlerError

router = APIRouter(prefix="/api/v1/projects/{tenant_slug}", tags=["SEO Toolkit"])


def _clean_slug(slug: str) -> str:
    clean = (slug or "").lower().strip()
    if not re.fullmatch(r"[a-z0-9_-]+", clean):
        raise HTTPException(status_code=400, detail="Invalid tenant slug.")
    return clean


class KeywordsCSVRequest(BaseModel):
    filename: str = Field("keywords.csv")
    content_text: Optional[str] = None
    content_base64: Optional[str] = None


class DisavowAuditRequest(BaseModel):
    csv_text: Optional[str] = None
    content_base64: Optional[str] = None
    threshold: int = Field(50, ge=10, le=100)
    previous_disavow: str = ""


class SpeedAuditRequest(BaseModel):
    url: str = Field(..., min_length=1)
    strategy: str = Field("mobile")


class MonitorTargetRequest(BaseModel):
    url: str = Field(..., min_length=1)
    cadence: str = Field("weekly")


def _decode_csv_body(text: Optional[str], b64: Optional[str]) -> str:
    if b64:
        try:
            raw = base64.b64decode(b64)
            return raw.decode("utf-8-sig", errors="replace")
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid base64 payload: {exc}")
    if text is not None:
        return text
    raise HTTPException(status_code=400, detail="Provide CSV text or base64 content.")


@router.post("/keywords/import-csv")
def import_keywords_csv(tenant_slug: str, req: KeywordsCSVRequest):
    clean = _clean_slug(tenant_slug)
    csv_text = _decode_csv_body(req.content_text, req.content_base64)
    try:
        return KeywordsCSVImporter().import_text(clean, csv_text, filename=req.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/keywords/imported")
def get_imported_keywords(
    tenant_slug: str,
    intent: str = Query(""),
    search: str = Query(""),
    limit: int = Query(200, ge=1, le=2000),
):
    clean = _clean_slug(tenant_slug)
    return KeywordsCSVImporter().list_keywords(clean, intent=intent, search=search, limit=limit)


@router.post("/backlinks/disavow")
def build_disavow_file(tenant_slug: str, req: DisavowAuditRequest):
    _clean_slug(tenant_slug)
    csv_text = _decode_csv_body(req.csv_text, req.content_base64)
    try:
        return audit_backlinks_csv(csv_text, threshold=req.threshold, previous_disavow=req.previous_disavow)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/audit/speed")
def speed_audit_endpoint(tenant_slug: str, req: SpeedAuditRequest):
    _clean_slug(tenant_slug)
    try:
        return run_speed_audit(req.url, strategy=req.strategy)
    except SecurityCrawlerError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Speed audit fetch failed: {exc}")


@router.get("/monitor")
def get_monitor_status(tenant_slug: str):
    clean = _clean_slug(tenant_slug)
    return AuditMonitorService().list_targets(clean)


@router.post("/monitor/targets")
def add_monitor_target(tenant_slug: str, req: MonitorTargetRequest):
    clean = _clean_slug(tenant_slug)
    return AuditMonitorService().add_target(clean, req.url, cadence=req.cadence)


@router.post("/monitor/run")
def run_monitor_checks(tenant_slug: str):
    clean = _clean_slug(tenant_slug)
    return AuditMonitorService().run_checks(clean)
