"""
SerpTect — URL Management & Site Migration REST API
Exposes the complete URL migration dataset (Redirects 301/410, New Pages CREATE,
Target Site Blueprint, Live Sitemap Audit, Server Rules, Validation QA Gates),
inline override editing, deterministic rebuild, and multi-format downloads
(XLSX, DOCX, CSV, Nginx, Next.js JSON, .htaccess, Markdown).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

from core.url_manager.exporter import (
    export_all_formats,
    export_htaccess_rules,
    export_markdown_spec,
    export_nextjs_redirects_json,
    export_nginx_conf,
    export_redirects_csv,
    export_url_migration_docx,
    export_url_migration_xlsx,
)
from core.url_manager.migration_engine import (
    build_tenant_url_migration,
    load_tenant_url_migration,
    save_url_override,
)

router = APIRouter(
    prefix="/api/v1/projects/{tenant_slug}/url-manager",
    tags=["URL Management & Migration"],
)

PRIORITY_RANK = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}

EXPORT_MIME = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "csv": "text/csv; charset=utf-8",
    "nginx": "text/plain; charset=utf-8",
    "nextjs": "application/json; charset=utf-8",
    "htaccess": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
    "json": "application/json; charset=utf-8",
}


def _validate_slug(tenant_slug: str) -> str:
    clean = tenant_slug.strip().lower()
    if not re.fullmatch(r"[a-z0-9_-]+", clean):
        raise HTTPException(status_code=400, detail="Invalid tenant slug")
    return clean


def _load_or_404(tenant_slug: str) -> Dict[str, Any]:
    clean = _validate_slug(tenant_slug)
    try:
        data = load_tenant_url_migration(clean, auto_build=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=403, detail=f"Tenant access error: {exc}")
    if not data:
        return {}
    return data


class OverrideRequest(BaseModel):
    item_type: str = Field(..., pattern="^(redirect|new_page)$")
    item_key: str = Field(..., min_length=1, description="source_path for redirect or page_id for new_page")
    target_path: Optional[str] = Field(None, description="Clean English target path like /services/microwave-repair")
    http_action: Optional[str] = Field(None, description="KEEP_200, REDIRECT_301, MERGE_301, GONE_410")
    implementation_status: Optional[str] = Field(None, description="PENDING, APPROVED, IMPLEMENTED, VERIFIED")
    notes: Optional[str] = Field(None)


@router.get("/overview")
def get_url_manager_overview(tenant_slug: str):
    """Returns summary KPIs, live sitemap audit, QA validation gates, server rules, and export metadata."""
    clean = _validate_slug(tenant_slug)
    data = _load_or_404(clean)
    if not data:
        return {
            "status": "NOT_FOUND",
            "tenant_slug": clean,
            "message": f"URL migration map has not been generated for project {clean} yet.",
            "summary": {},
            "validation_checks": {},
            "sitemap_audit": {},
            "server_rules": [],
            "deduplication_log": [],
        }

    base_dl = f"/api/v1/projects/{clean}/url-manager/export"
    available_exports = [
        {"format": "xlsx", "label_fa": "4-Sheet Master Workbook (.xlsx)", "badge": "Deliverable", "url": f"{base_dl}/xlsx"},
        {"format": "docx", "label_fa": "Execution Spec Word (.docx)", "badge": "Engineering", "url": f"{base_dl}/docx"},
        {"format": "csv", "label_fa": "Redirect Map (.csv)", "badge": "Raw Data", "url": f"{base_dl}/csv"},
        {"format": "nginx", "label_fa": "Nginx Config (.conf)", "badge": "Developer", "url": f"{base_dl}/nginx"},
        {"format": "nextjs", "label_fa": "Next.js Redirects (.json)", "badge": "Developer", "url": f"{base_dl}/nextjs"},
        {"format": "htaccess", "label_fa": ".htaccess Rules", "badge": "Apache", "url": f"{base_dl}/htaccess"},
    ]

    return {
        "status": "SUCCESS",
        "tenant_slug": clean,
        "domain": data.get("domain", ""),
        "generated_at_utc": data.get("generated_at_utc", ""),
        "migration_direction": data.get("migration_direction", ""),
        "data_provenance": data.get("data_provenance", {}),
        "url_standards": data.get("url_standards", {}),
        "summary": data.get("summary", {}),
        "sitemap_audit": data.get("sitemap_audit", {}),
        "validation_checks": data.get("validation_checks", {}),
        "server_rules": data.get("server_rules", []),
        "deduplication_log": data.get("deduplication_log", []),
        "pruned_dead_rules_log": data.get("pruned_dead_rules_log", []),
        "available_exports": available_exports,
    }


@router.get("/redirects")
def get_url_redirects(
    tenant_slug: str,
    group: str = Query("ALL"),
    action: str = Query("ALL"),
    live_http: str = Query("ALL"),
    section: str = Query("ALL"),
    issue: str = Query("ALL"),
    status: str = Query("ALL"),
    search: Optional[str] = Query(None),
    sort: str = Query("gsc_impressions_desc"),
    limit: int = Query(500, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """Returns filterable, searchable redirect & legacy URL inventory."""
    clean = _validate_slug(tenant_slug)
    data = _load_or_404(clean)
    if not data:
        return {"status": "NOT_FOUND", "tenant_slug": clean, "items": [], "total_filtered": 0}

    rows: List[Dict[str, Any]] = data.get("redirect_map", [])
    filtered: List[Dict[str, Any]] = []
    q = (search or "").strip().lower()

    for r in rows:
        if group and group != "ALL":
            if group == "LIVE_SITEMAP_ALL":
                if not r.get("in_live_sitemap"):
                    continue
            elif group == "CATEGORIES_ALL":
                if r.get("record_group") not in ("LIVE_SITEMAP_CATEGORY", "CATEGORY_PAGINATION"):
                    continue
            elif group == "AUDIT_AND_REMOVED":
                if r.get("record_group") not in ("TRASHED_OR_AUDIT_LEGACY", "LIVE_SITEMAP_TEMPLATE"):
                    continue
            elif r.get("record_group") != group:
                continue
        if action and action != "ALL":
            if action == "ALL_301":
                if r.get("http_action") not in ("REDIRECT_301", "MERGE_301"):
                    continue
            elif r.get("http_action") != action:
                continue
        if live_http and live_http != "ALL":
            lbl = str(r.get("live_http_label") or "200")
            if live_http == "BROKEN_LIVE":
                if lbl not in ("404", "301→404"):
                    continue
            elif lbl != live_http:
                continue
        if section and section != "ALL" and r.get("target_section") != section:
            continue
        if issue and issue != "ALL" and issue not in (r.get("url_issues") or []):
            continue
        if status and status != "ALL" and r.get("implementation_status") != status:
            continue
        if q:
            hay = " ".join([
                str(r.get("rule_id", "")),
                str(r.get("source_path", "")),
                str(r.get("target_path", "")),
                str(r.get("page_title", "")),
                str(r.get("primary_keyword", "")),
                str(r.get("brand", "")),
                str(r.get("decision_reason", "")),
                " ".join(r.get("url_issues_fa") or []),
            ]).lower()
            if q not in hay:
                continue
        filtered.append(r)

    if sort == "gsc_clicks_desc":
        filtered.sort(key=lambda x: (-int(x.get("gsc_clicks_16m") or 0), -int(x.get("gsc_impressions_16m") or 0)))
    elif sort == "wp_hits_desc":
        filtered.sort(key=lambda x: (-int(x.get("wp_redirect_hits") or 0), -int(x.get("gsc_impressions_16m") or 0)))
    elif sort == "priority":
        filtered.sort(key=lambda x: (PRIORITY_RANK.get(x.get("priority", "LOW"), 9), -int(x.get("gsc_impressions_16m") or 0)))
    elif sort == "rule_id_asc":
        filtered.sort(key=lambda x: str(x.get("rule_id", "")))
    else:
        filtered.sort(key=lambda x: (-int(x.get("gsc_impressions_16m") or 0), -int(x.get("wp_redirect_hits") or 0), str(x.get("rule_id", ""))))

    total = len(filtered)
    return {
        "status": "SUCCESS",
        "tenant_slug": clean,
        "total_filtered": total,
        "offset": offset,
        "limit": limit,
        "items": filtered[offset : offset + limit],
        "summary": data.get("summary", {}),
    }


@router.get("/new-pages")
def get_url_new_pages(
    tenant_slug: str,
    section: str = Query("ALL"),
    priority: str = Query("ALL"),
    intent: str = Query("ALL"),
    status: str = Query("ALL"),
    search: Optional[str] = Query(None),
    sort: str = Query("priority"),
    limit: int = Query(500, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """Returns filterable, searchable list of brand-new CREATE pages with clean English URLs."""
    clean = _validate_slug(tenant_slug)
    data = _load_or_404(clean)
    if not data:
        return {"status": "NOT_FOUND", "tenant_slug": clean, "items": [], "total_filtered": 0}

    rows: List[Dict[str, Any]] = data.get("new_pages", [])
    filtered: List[Dict[str, Any]] = []
    q = (search or "").strip().lower()

    for r in rows:
        if section and section != "ALL" and r.get("target_section") != section:
            continue
        if priority and priority != "ALL" and r.get("priority") != priority:
            continue
        if intent and intent != "ALL" and intent not in str(r.get("search_intent") or "").upper():
            continue
        if status and status != "ALL" and r.get("implementation_status") != status:
            continue
        if q:
            hay = " ".join([
                str(r.get("page_id", "")),
                str(r.get("page_name", "")),
                str(r.get("target_path", "")),
                str(r.get("parent_new_path", "")),
                str(r.get("primary_keyword", "")),
                str(r.get("secondary_keywords", "")),
                str(r.get("brand", "")),
                str(r.get("legacy_proposed_url", "")),
            ]).lower()
            if q not in hay:
                continue
        filtered.append(r)

    if sort == "volume_desc":
        filtered.sort(key=lambda x: (-int(x.get("search_volume") or 0), PRIORITY_RANK.get(x.get("priority", "LOW"), 9)))
    elif sort == "path_asc":
        filtered.sort(key=lambda x: str(x.get("target_path", "")))
    else:
        filtered.sort(key=lambda x: (PRIORITY_RANK.get(x.get("priority", "LOW"), 9), -int(x.get("search_volume") or 0), str(x.get("page_id", ""))))

    total = len(filtered)
    return {
        "status": "SUCCESS",
        "tenant_slug": clean,
        "total_filtered": total,
        "offset": offset,
        "limit": limit,
        "items": filtered[offset : offset + limit],
        "deduplication_log": data.get("deduplication_log", []),
    }


@router.get("/blueprint")
def get_target_site_blueprint(
    tenant_slug: str,
    origin: str = Query("ALL"),
    section: str = Query("ALL"),
    search: Optional[str] = Query(None),
    sort: str = Query("path_asc"),
    limit: int = Query(500, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """Returns the unified final HTTP 200 canonical blueprint (new sitemap.xml) for the custom site."""
    clean = _validate_slug(tenant_slug)
    data = _load_or_404(clean)
    if not data:
        return {"status": "NOT_FOUND", "tenant_slug": clean, "items": [], "total_filtered": 0}

    rows: List[Dict[str, Any]] = data.get("target_site_blueprint", [])
    filtered: List[Dict[str, Any]] = []
    q = (search or "").strip().lower()

    for r in rows:
        if origin and origin != "ALL" and r.get("origin") != origin:
            continue
        if section and section != "ALL" and r.get("target_section") != section:
            continue
        if q:
            hay = " ".join([
                str(r.get("target_path", "")),
                str(r.get("page_id", "")),
                str(r.get("page_name", "")),
                str(r.get("primary_keyword", "")),
                str(r.get("brand", "")),
                " ".join(r.get("inbound_sources") or []),
            ]).lower()
            if q not in hay:
                continue
        filtered.append(r)

    if sort == "impressions_desc":
        filtered.sort(key=lambda x: (-int(x.get("inherited_gsc_impressions_16m") or 0), str(x.get("target_path", ""))))
    elif sort == "inbound_desc":
        filtered.sort(key=lambda x: (-int(x.get("inbound_redirects_count") or 0), -int(x.get("inherited_gsc_impressions_16m") or 0)))
    else:
        filtered.sort(key=lambda x: (int(x.get("architecture_level") or 0), str(x.get("target_section", "")), str(x.get("target_path", ""))))

    total = len(filtered)
    return {
        "status": "SUCCESS",
        "tenant_slug": clean,
        "total_filtered": total,
        "offset": offset,
        "limit": limit,
        "items": filtered[offset : offset + limit],
    }


@router.patch("/override")
def update_url_override(tenant_slug: str, req: OverrideRequest):
    """Saves an inline target URL / action / implementation status override and re-validates the entire map."""
    clean = _validate_slug(tenant_slug)
    try:
        updated = save_url_override(
            tenant_slug=clean,
            item_type=req.item_type,
            item_key=req.item_key,
            target_path=req.target_path,
            http_action=req.http_action,
            implementation_status=req.implementation_status,
            notes=req.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to save override: {exc}")

    return {
        "status": "SUCCESS",
        "tenant_slug": clean,
        "summary": updated.get("summary", {}),
        "validation_checks": updated.get("validation_checks", {}),
    }


@router.post("/rebuild")
def rebuild_url_migration(tenant_slug: str):
    """Rebuilds the deterministic URL migration master and regenerates all export files."""
    clean = _validate_slug(tenant_slug)
    try:
        data = build_tenant_url_migration(clean)
        exports = export_all_formats(clean, data)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Rebuild failed: {exc}")

    return {
        "status": "SUCCESS",
        "tenant_slug": clean,
        "summary": data.get("summary", {}),
        "validation_checks": data.get("validation_checks", {}),
        "exports": {k: Path(v).name for k, v in exports.items()},
    }


@router.get("/export/{fmt}")
def download_url_migration_export(tenant_slug: str, fmt: str):
    """Generates (fresh) and streams the requested migration deliverable format."""
    clean = _validate_slug(tenant_slug)
    fmt_clean = fmt.strip().lower()
    if fmt_clean not in EXPORT_MIME:
        raise HTTPException(status_code=400, detail=f"Unsupported export format: {fmt}")

    data = _load_or_404(clean)
    if not data:
        raise HTTPException(status_code=404, detail=f"URL migration data not found for tenant '{clean}'")

    if fmt_clean == "json":
        master_path = Path.cwd() / "tenants" / clean / "data" / "url_migration_master.json"
        return FileResponse(path=str(master_path), filename=f"{clean}_url_migration_master.json", media_type=EXPORT_MIME["json"])

    builders = {
        "xlsx": export_url_migration_xlsx,
        "docx": export_url_migration_docx,
        "csv": export_redirects_csv,
        "nginx": export_nginx_conf,
        "nextjs": export_nextjs_redirects_json,
        "htaccess": export_htaccess_rules,
        "md": export_markdown_spec,
    }
    out_path = builders[fmt_clean](clean, data)
    return FileResponse(
        path=str(out_path),
        filename=out_path.name,
        media_type=EXPORT_MIME[fmt_clean],
    )


@router.get("/spec-md")
def get_url_migration_spec_markdown(tenant_slug: str):
    """Returns the executive Markdown spec for inline viewing inside the Web UI modal."""
    clean = _validate_slug(tenant_slug)
    data = _load_or_404(clean)
    if not data:
        raise HTTPException(status_code=404, detail="URL migration data not found")
    md_path = export_markdown_spec(clean, data)
    return PlainTextResponse(content=md_path.read_text(encoding="utf-8"), media_type="text/markdown; charset=utf-8")
