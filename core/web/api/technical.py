"""
SerpTect — Web UI Technical SEO API
Exposes crawl findings, indexability issues, PageRank graph, Soft 404, Faceted traps, and engine statuses.
"""

from pathlib import Path
from typing import Optional, List, Dict, Any
import json
import yaml
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from core.application import AuditUseCases, TagAuditService
from core.crawler.full_site_audit_pipeline import FullSiteAuditPipeline
from core.db.connection import resolve_workspace_root
from core.security.path_guard import PathGuard

router = APIRouter(prefix="/api/v1/projects/{tenant_slug}/technical", tags=["Technical SEO"])


class RunCrawlRequest(BaseModel):
    engine: str = Field(
        default="scrapy_seo",
        description="Crawler engine: 'scrapy_seo' (default), 'siteone', 'siteone_browser', 'native', 'screaming_frog'",
    )
    max_urls: int = Field(default=50, ge=0, le=50000, description="Max URLs to crawl (0 = unlimited/full site)")
    max_depth: int = Field(default=0, ge=0, le=50, description="Max crawl depth (0 = unlimited)")
    timeout_sec: int = Field(default=600, ge=30, le=3600, description="Crawl timeout in seconds")
    mock_mode: bool = Field(default=False, description="Whether to use mock mode for demonstration")
    js_render: str = Field(default="auto", description="JS rendering mode: 'auto', 'always', 'off'")
    custom_extractors: Optional[Dict[str, str]] = Field(default=None, description="Optional CSS/XPath/Regex extractors")
    resume_run_id: Optional[str] = Field(default=None, description="Optional crawl run_id to resume")


class FullAuditRequest(BaseModel):
    max_urls: int = Field(default=250, ge=1, le=10000, description="Maximum HTML URLs for Scrapy backbone")
    max_depth: int = Field(default=0, ge=0, le=50, description="Maximum crawl depth (0 = unlimited)")
    js_render: str = Field(default="sample", description="JS mode: 'sample', 'auto', 'always', 'off'")
    js_sample_limit: int = Field(default=5, ge=1, le=20, description="Template URLs for mobile Playwright diagnostics")
    run_siteone_assets: bool = Field(default=True, description="Run SiteOne HTTP asset & infra check when installed")
    check_outbound_links: bool = Field(default=True, description="Run lychee/httpx external link audit")
    outbound_max_urls: int = Field(default=200, ge=1, le=1000)
    run_geo_audit: bool = Field(default=True, description="Run AI bot robots.txt & /llms.txt check")
    run_cwv: bool = Field(default=True, description="Run local Lighthouse Core Web Vitals on templates when installed")
    cwv_max_urls: int = Field(default=4, ge=1, le=10)


@router.get("/engines")
def get_crawler_engines(tenant_slug: str):
    """
    Returns consolidated status, capabilities, and active crawl state for all crawler engines.
    """
    a_uc = AuditUseCases()
    res = a_uc.get_crawler_engines_status()
    res["tenant_slug"] = tenant_slug
    res["data_provenance"] = "FIELD_OBSERVED"
    return res


@router.get("/crawl-status")
def get_crawl_status(tenant_slug: str):
    """
    Returns active crawl runs and optional Screaming Frog MCP status.
    """
    a_uc = AuditUseCases()
    sf_health = a_uc.get_screaming_frog_status()
    runs = a_uc.list_crawl_runs(tenant_slug, limit=5)
    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "default_engine": "scrapy_seo",
        "active_runs": [r for r in runs if r.get("status") in ("RUNNING", "CANCELLING")],
        "recent_runs": runs,
        "screaming_frog": sf_health,
        "data_provenance": "FIELD_OBSERVED"
    }


@router.get("/crawl-runs")
def list_crawl_runs(tenant_slug: str, limit: int = 20):
    """Lists historical crawl runs stored in tenant SQLite WAL database."""
    a_uc = AuditUseCases()
    runs = a_uc.list_crawl_runs(tenant_slug, limit=limit)
    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "total_runs": len(runs),
        "runs": runs,
        "data_provenance": "FIELD_OBSERVED",
    }


@router.get("/crawl-diff")
def get_crawl_diff(tenant_slug: str, old_run_id: str, new_run_id: str):
    """Compares two crawl runs for URL, status, title, canonical, indexability, and issue changes."""
    a_uc = AuditUseCases()
    diff = a_uc.diff_crawl_runs(tenant_slug, old_run_id=old_run_id, new_run_id=new_run_id)
    diff["status"] = "SUCCESS"
    return diff


@router.post("/crawl/{run_id}/cancel")
def cancel_crawl_run(tenant_slug: str, run_id: str):
    """Requests cooperative cancellation for a running crawl job."""
    a_uc = AuditUseCases()
    return a_uc.cancel_crawl(tenant_slug, run_id)


@router.post("/crawl/{run_id}/resume")
def resume_crawl_run(tenant_slug: str, run_id: str):
    """Resumes a previously paused/cancelled/interrupted Scrapy crawl job."""
    a_uc = AuditUseCases()
    return a_uc.resume_crawl(tenant_slug, run_id)


@router.post("/crawl")
def trigger_crawl(tenant_slug: str, req: RunCrawlRequest):
    """
    Executes a technical crawl for the tenant using the specified engine (defaults to scrapy_seo).
    Fails closed if the chosen engine is unavailable (no silent fallback).
    """
    a_uc = AuditUseCases()
    result = a_uc.run_technical_audit(
        client_slug=tenant_slug,
        mock_mode=req.mock_mode,
        max_urls=req.max_urls,
        max_depth=req.max_depth,
        engine=req.engine,
        timeout_sec=req.timeout_sec,
        js_render=req.js_render,
        custom_extractors=req.custom_extractors,
        resume_run_id=req.resume_run_id,
    )
    if result.get("status") == "FAILED":
        err_msg = result.get("error_message") or result.get("message") or "Crawl execution failed"
        status_code = 404 if "not found" in err_msg.lower() else (503 if "mcp" in err_msg.lower() or "connection" in err_msg.lower() else 400)
        raise HTTPException(status_code=status_code, detail=err_msg)
    return result


@router.get("/freshness")
def get_technical_freshness(tenant_slug: str):
    """Returns real freshness timestamps across crawls, tag checks, live sitemaps, and URL migration."""
    a_uc = AuditUseCases()
    return {"status": "SUCCESS", **a_uc.get_freshness(tenant_slug)}


@router.post("/sync-all")
def sync_all_live_state(tenant_slug: str):
    """Synchronizes live XML sitemaps, live /tag/ statuses, and URL migration master automatically."""
    a_uc = AuditUseCases()
    res = a_uc.sync_all_live(tenant_slug)
    return {"status": "SUCCESS", "tenant_slug": tenant_slug, "sync_report": res, "data_provenance": "FIELD_OBSERVED"}


@router.post("/tags/sync")
def sync_tag_live_statuses(tenant_slug: str, force: bool = Query(False)):
    """Runs live HTTP checks on /tag/ URLs and updates tag_audit_and_redirect_plan.json immediately."""
    a_uc = AuditUseCases()
    res = a_uc.sync_tags_live(tenant_slug, force_recheck_all=force)
    return {"status": "SUCCESS", "tenant_slug": tenant_slug, "sync_result": res, "data_provenance": "FIELD_OBSERVED"}


@router.get("/redirects")
def get_crawl_redirects(tenant_slug: str, run_id: Optional[str] = None):
    """Returns hop-by-hop redirects, multi-hop chains, loops, and broken targets for the latest or chosen run."""
    a_uc = AuditUseCases()
    res = a_uc.get_crawled_redirects(tenant_slug, run_id=run_id)
    res["data_provenance"] = "FIELD_OBSERVED"
    return res


@router.get("/pages")
def get_crawled_pages(
    tenant_slug: str,
    limit: int = 50,
    offset: int = 0,
    run_id: Optional[str] = None,
    status_group: str = Query("all"),
    indexability: str = Query("all"),
    issue: str = Query("all"),
    search: Optional[str] = Query(None),
):
    """
    Returns structured crawled pages with optional server-side filtering and summary KPIs:
    Title, Meta Description, H1-H6, Status Code, Canonical, Directives, Depth, Inlinks, Outlinks, Schemas, etc.
    """
    import urllib.parse

    a_uc = AuditUseCases()
    needs_full = any([
        status_group != "all",
        indexability != "all",
        issue != "all",
        bool((search or "").strip()),
    ])

    all_res = a_uc.get_crawled_pages(tenant_slug, limit=50000, offset=0, run_id=run_id)
    all_pages = all_res.get("pages", [])
    summary = {
        "total": all_res.get("total_pages", len(all_pages)),
        "status_2xx": sum(1 for p in all_pages if 200 <= int(p.get("status_code") or 0) < 300),
        "status_3xx": sum(1 for p in all_pages if 300 <= int(p.get("status_code") or 0) < 400),
        "status_4xx": sum(1 for p in all_pages if 400 <= int(p.get("status_code") or 0) < 500),
        "status_5xx": sum(1 for p in all_pages if int(p.get("status_code") or 0) >= 500 or int(p.get("status_code") or 0) == 0),
        "indexable": sum(1 for p in all_pages if ((p.get("structured_data") or {}).get("indexability") == "Indexable")),
        "non_indexable": sum(1 for p in all_pages if ((p.get("structured_data") or {}).get("indexability") not in (None, "", "Indexable"))),
        "with_schema": sum(1 for p in all_pages if ((p.get("structured_data") or {}).get("schema_types"))),
        "js_rendered": sum(1 for p in all_pages if ((p.get("structured_data") or {}).get("js_rendered"))),
        "missing_h1": sum(1 for p in all_pages if int(p.get("status_code") or 0) == 200 and not (p.get("h1") or [])),
        "missing_alt": sum(1 for p in all_pages if int(((p.get("structured_data") or {}).get("images_missing_alt") or 0)) > 0),
    }

    q = (search or "").strip().lower()
    if not needs_full:
        paged = all_pages[offset:offset + limit]
        total_filtered = len(all_pages)
    else:
        filtered = []
        for p in all_pages:
            st = int(p.get("status_code") or 0)
            sd = p.get("structured_data") or {}
            idx_val = sd.get("indexability") or "Indexable"
            if status_group == "2xx" and not (200 <= st < 300):
                continue
            if status_group == "3xx" and not (300 <= st < 400):
                continue
            if status_group == "4xx" and not (400 <= st < 500):
                continue
            if status_group == "5xx" and not (st >= 500 or st == 0):
                continue
            if indexability != "all" and idx_val != indexability:
                continue
            if issue == "missing_h1" and (st != 200 or bool(p.get("h1"))):
                continue
            if issue == "missing_title" and (st != 200 or bool(p.get("title"))):
                continue
            if issue == "missing_canonical" and (st != 200 or bool(p.get("canonical"))):
                continue
            if issue == "missing_alt" and int(sd.get("images_missing_alt") or 0) <= 0:
                continue
            if issue == "js_dependent" and not sd.get("js_dependent"):
                continue
            if q:
                dec_u = urllib.parse.unquote(p.get("url") or "").lower()
                hay = f"{dec_u} {(p.get('title') or '').lower()} {' '.join(p.get('h1') or []).lower()}"
                if q not in hay:
                    continue
            filtered.append(p)
        total_filtered = len(filtered)
        paged = filtered[offset:offset + limit]

    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "total_pages": total_filtered,
        "pages": paged,
        "storage": all_res.get("storage", "sqlite_wal"),
        "summary": summary,
        "data_provenance": "FIELD_OBSERVED",
    }


@router.get("/tags")
def get_tag_urls(tenant_slug: str, auto_sync: bool = Query(True)):
    """
    Returns all crawled /tag/ archive and paginated URLs for the tenant,
    automatically syncing stale live server statuses when auto_sync=True,
    enriched with GSC indexing status, clicks, impressions, queries,
    and terminal action recommendations (301_REDIRECT vs REMOVE_410).
    """
    return TagAuditService().get_tag_urls(tenant_slug=tenant_slug, auto_sync=auto_sync)


@router.get("/findings")
def get_crawl_findings(tenant_slug: str, run_id: Optional[str] = None):
    """Returns all technical crawl findings and detected errors."""
    a_uc = AuditUseCases()
    res = a_uc.get_crawl_results(tenant_slug, run_id=run_id)
    findings = res.get("findings", [])

    # Group by severity
    critical = [
        f for f in findings
        if f.get("severity") in ("CRITICAL", "HIGH")
        or "404" in str(f.get("status_code", ""))
        or "404" in f.get("issue_summary", "")
        or "404" in f.get("issue_type", "")
    ]
    warning = [
        f for f in findings
        if f.get("severity") in ("WARNING", "MEDIUM")
        and f not in critical
    ]
    info = [
        f for f in findings
        if f.get("severity") in ("INFO", "LOW")
        or (f not in critical and f not in warning)
    ]

    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "data_provenance": "FIELD_OBSERVED",
        "total_findings": len(findings),
        "critical_count": len(critical),
        "warning_count": len(warning),
        "info_count": len(info),
        "findings": findings
    }


@router.get("/indexability")
def get_indexability_analysis(tenant_slug: str):
    """Returns indexability status, meta noindex, and canonical issues."""
    a_uc = AuditUseCases()
    res = a_uc.analyze_indexability(tenant_slug)
    res["data_provenance"] = "FIELD_OBSERVED"
    return res


@router.get("/link-graph")
def get_link_graph_analysis(tenant_slug: str, run_id: Optional[str] = None):
    """Calculates internal PageRank, authority hubs, orphan pages, and click depth from real crawl_links."""
    a_uc = AuditUseCases()
    graph_data = a_uc.get_link_graph(tenant_slug, run_id=run_id)
    graph_data["tenant_slug"] = tenant_slug
    graph_data["data_provenance"] = "FIELD_OBSERVED"
    return graph_data


@router.get("/checks")
def get_technical_checks(tenant_slug: str):
    """
    Returns verified engine availability and active technical SEO detector capabilities.
    """
    a_uc = AuditUseCases()
    engines_status = a_uc.get_crawler_engines_status()
    engines_info = engines_status.get("engines", {})
    pw_status = engines_status.get("playwright_renderer", {})
    outbound_status = engines_status.get("outbound_checker", {})
    cwv_status = engines_status.get("cwv_auditor", {})

    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "data_provenance": "FIELD_OBSERVED",
        "default_engine": engines_status.get("default_engine", "scrapy_seo"),
        "outbound_checker": outbound_status,
        "cwv_auditor": cwv_status,
        "engines": {
            "scrapy_seo": engines_info.get("scrapy_seo", {}),
            "playwright_renderer": pw_status,
            "siteone_crawler": engines_info.get("siteone", {}),
            "siteone_browser": engines_info.get("siteone_browser", {}),
            "outbound_checker": outbound_status,
            "cwv_auditor": cwv_status,
            "native_crawler": engines_info.get("native", {}),
            "screaming_frog": engines_info.get("screaming_frog", {}),
        },
        "detectors": {
            "technical_issue_auditor": {
                "active": True,
                "rules_supported": [
                    "HTTP Status & Soft 404",
                    "Redirect Chains, Loops & Meta Refresh",
                    "Canonical & Canonical Chains",
                    "Title & Meta Pixel Width / Duplicates",
                    "H1-H6 Hierarchy & Missing Viewport",
                    "Robots Meta / X-Robots-Tag / robots.txt",
                    "Orphan Pages, Internal Nofollow & Link Graph",
                    "URL Hygiene (Length / Uppercase / Underscores)",
                    "Hreflang Reciprocity & Pagination",
                    "Exact & SimHash Near-Duplicate Content",
                    "JSON-LD / Microdata / OpenGraph",
                    "JS Raw vs Rendered Diff, Console Errors & Blocked CSS/JS",
                    "Mixed Content, Security Headers & Faceted Traps",
                ],
            },
            "outbound_link_checker": {"active": True, "lychee_installed": bool(outbound_status.get("lychee_installed"))},
            "local_cwv_auditor": {"active": bool(cwv_status.get("lighthouse_installed"))},
            "faceted_trap_detector": {"active": True},
            "soft_404_detector": {"active": True},
            "redirect_chain_detector": {"active": True, "supported": True},
        },
    }


def _resolve_full_audit_dir(tenant_slug: str) -> Path:
    ws = resolve_workspace_root()
    out_dir = (ws / "tenants" / tenant_slug / "reports" / "full_audit").resolve()
    guard = PathGuard(workspace_root=ws)
    guard.validate_tenant_access(str(out_dir), active_tenant_slug=tenant_slug, is_write=True)
    return out_dir


def _build_full_audit_response(tenant_slug: str, report: Dict[str, Any]) -> Dict[str, Any]:
    base_dl = f"/api/v1/projects/{tenant_slug}/technical/full-audit/download"
    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "meta": report.get("meta", {}),
        "executive_kpis": report.get("executive_kpis", {}),
        "issues_grouped": (report.get("issues_grouped") or [])[:25],
        "outbound_links": report.get("outbound_links", {}),
        "assets_and_infra": report.get("assets_and_infra", {}),
        "cwv": report.get("cwv", {}),
        "geo_ai_readiness": report.get("geo_ai_readiness", {}),
        "js_rendering": report.get("js_rendering", {}),
        "downloads": {
            "xlsx": f"{base_dl}?format=xlsx",
            "json": f"{base_dl}?format=json",
            "md": f"{base_dl}?format=md",
        },
        "data_provenance": "FIELD_OBSERVED",
    }


@router.post("/full-audit")
def run_full_site_audit(tenant_slug: str, req: FullAuditRequest):
    """
    Runs the unified 5-layer FullSiteAuditPipeline (Scrapy + Mobile Playwright + SiteOne HTTP +
    lychee/httpx Outbound + GEO + Local Lighthouse CWV) and writes downloadable XLSX, JSON, and MD exports.
    """
    ws = resolve_workspace_root()
    brief_path = ws / "tenants" / tenant_slug / "project_brief.yaml"
    if not brief_path.is_file():
        raise HTTPException(status_code=404, detail=f"Project brief not found for tenant '{tenant_slug}'.")
    brief = yaml.safe_load(brief_path.read_text(encoding="utf-8")) or {}
    domain = (brief.get("business_profile") or {}).get("primary_domain") or ""
    if not domain or domain.endswith((".example", ".local", "example.com")):
        raise HTTPException(
            status_code=400,
            detail="Set a real live primary_domain on this project before running a 5-layer full site audit.",
        )

    out_dir = _resolve_full_audit_dir(tenant_slug)
    pipeline = FullSiteAuditPipeline(workspace_root=ws)
    res = pipeline.run(
        url=domain,
        max_urls=req.max_urls,
        max_depth=req.max_depth,
        js_render=req.js_render,
        js_sample_limit=req.js_sample_limit,
        js_mobile=True,
        run_siteone_assets=req.run_siteone_assets,
        check_outbound_links=req.check_outbound_links,
        outbound_max_urls=req.outbound_max_urls,
        run_geo_audit=req.run_geo_audit,
        run_cwv=req.run_cwv,
        cwv_max_urls=req.cwv_max_urls,
        tenant_slug=tenant_slug,
        persist_to_db=True,
        output_dir=out_dir,
    )
    if not res.success:
        raise HTTPException(status_code=400, detail=res.error_message or "Full site audit failed.")
    return _build_full_audit_response(tenant_slug, res.report)


@router.get("/full-audit/latest")
def get_latest_full_site_audit(tenant_slug: str):
    """Returns the latest saved 5-layer full audit report for the tenant, if present."""
    ws = resolve_workspace_root()
    json_file = (ws / "tenants" / tenant_slug / "reports" / "full_audit" / "audit_report.json").resolve()
    try:
        PathGuard(workspace_root=ws).validate_tenant_access(str(json_file), active_tenant_slug=tenant_slug, is_write=False)
    except Exception as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    if not json_file.is_file():
        return {"status": "EMPTY", "tenant_slug": tenant_slug}
    report = json.loads(json_file.read_text(encoding="utf-8"))
    return _build_full_audit_response(tenant_slug, report)


@router.get("/full-audit/download")
def download_full_site_audit(
    tenant_slug: str,
    format: str = Query("xlsx", pattern="^(xlsx|json|md)$"),
):
    """Safely serves the latest full audit export (xlsx, json, or md)."""
    ws = resolve_workspace_root()
    fname = f"audit_report.{format}"
    target = (ws / "tenants" / tenant_slug / "reports" / "full_audit" / fname).resolve()
    try:
        PathGuard(workspace_root=ws).validate_tenant_access(str(target), active_tenant_slug=tenant_slug, is_write=False)
    except Exception as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"Full audit export '{fname}' not found. Run a Full Audit first.")
    media_map = {
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "json": "application/json",
        "md": "text/markdown; charset=utf-8",
    }
    return FileResponse(path=str(target), media_type=media_map[format], filename=f"{tenant_slug}_{fname}")

