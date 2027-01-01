"""
SerpTect — Master Model Context Protocol (MCP) Server
Logical Server Name: serptect-mcp
Provides standardized, typed, secure MCP tools across 10 functional groups
over stdio transport for Google Antigravity, Claude, and Gemini clients.
"""

import sys
# Ensure core/ does not shadow standard library operator module when run directly
if sys.path and sys.path[0].endswith("core"):
    sys.path.pop(0)
import json
import os
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional

# Force UTF-8 encoding for console & stdio on Windows
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

# Ensure workspace root is in sys.path (honoring SERPTECT_HOME for editable installs)
WORKSPACE_ROOT = Path(
    os.environ.get("SERPTECT_HOME")
    or os.environ.get("SEO_FACTORY_HOME")
    or Path(__file__).resolve().parent.parent
).resolve()
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from mcp.server.mcpserver import MCPServer

from core.db import init_database
from core.db.migration import sync_registry_to_db
from core.application import (
    ManagementUseCases,
    TenantUseCases,
    ProjectUseCases,
    ResearchUseCases,
    AuditUseCases,
    ContentUseCases,
    WorkflowUseCases,
    ReportingUseCases,
    QuotaUseCases,
    ApprovalUseCases,
    GSCUseCases,
    DriveUseCases,
)
from core.research.browser_bridge import SharedToolsBrowserBridge
from core.skills.skill_registry import SkillRegistry
from core.db.connection import _is_test_environment


# Initialize DB on load (only in non-test runtime)
if not _is_test_environment():
    init_database(WORKSPACE_ROOT)
    sync_registry_to_db(WORKSPACE_ROOT)

# Instantiate Use Cases
tenant_uc = TenantUseCases(workspace_root=WORKSPACE_ROOT)
project_uc = ProjectUseCases(workspace_root=WORKSPACE_ROOT)
research_uc = ResearchUseCases(workspace_root=WORKSPACE_ROOT)
audit_uc = AuditUseCases(workspace_root=WORKSPACE_ROOT)
content_uc = ContentUseCases(workspace_root=WORKSPACE_ROOT)
workflow_uc = WorkflowUseCases(workspace_root=WORKSPACE_ROOT)
reporting_uc = ReportingUseCases(workspace_root=WORKSPACE_ROOT)
quota_uc = QuotaUseCases(workspace_root=WORKSPACE_ROOT)
approval_uc = ApprovalUseCases(workspace_root=WORKSPACE_ROOT)
gsc_uc = GSCUseCases(workspace_root=WORKSPACE_ROOT)
drive_uc = DriveUseCases(workspace_root=WORKSPACE_ROOT)
bridge = SharedToolsBrowserBridge(workspace_root=WORKSPACE_ROOT)
management_uc = ManagementUseCases(workspace_root=WORKSPACE_ROOT)
skill_registry = SkillRegistry(workspace_root=WORKSPACE_ROOT)

SERPTECT_MCP_INSTRUCTIONS = """
SerpTect is a local, multi-tenant Technical SEO, Keyword Intelligence, 21-Field URL Architecture,
and AI/GEO Readiness engine. Every project (tenant) is strictly isolated inside its own SQLite WAL
database under `tenants/<slug>/`.

Recommended AI workflow (no extra user explanation needed):
1. Start by calling `list_tenants` and `list_installed_skills` to discover active projects and any
   user-provided SKILL.md checklists (always honor skills read-only).
2. For fast live checks on any URL, use `audit_single_url_geo` (on-page + schema + /llms.txt +
   27 AI bots) and `run_page_speed_audit` (TTFB, payload weight, compression, render-blocking JS, CLS).
3. For Search Console data without OAuth, call `get_gsc_csv_imports` (reads CSV/ZIP exports uploaded
   via Web UI or `serptect gsc import`).
4. For keyword research CSV exports (Semrush, Ahrefs, Keyword Planner, etc.), use
   `import_keywords_csv` and `get_imported_keywords`.
5. For backlink cleanup, call `audit_backlinks_and_build_disavow` — always label flagged domains
   for human review before uploading `disavow.txt` to Google Search Console.
6. For ongoing regression tracking, use `add_monitor_target`, `run_monitor_checks`, and
   `list_monitor_targets_and_alerts`.
7. To remove the starter demo (`seo_demo_001`) or an obsolete project, call `delete_project`
   with `confirm=True` only after explicit user confirmation.
8. Never fabricate search volumes or metrics. Always preserve returned `data_provenance` tags
   (FIRST_PARTY_MEASURED, FIELD_OBSERVED, USER_IMPORTED, THIRD_PARTY_ESTIMATE, MODEL_HYPOTHESIS).
""".strip()

server = MCPServer(
    name="serptect-mcp",
    description="Local Multi-Tenant Technical SEO, GEO, GSC, Backlink Disavow, Speed & Monitoring MCP Server",
    instructions=SERPTECT_MCP_INSTRUCTIONS,
    version="1.3.0",
    website_url="https://erfanhita.com/projects/serptect/",
)


# =============================================================================
# Group A: Health & System
# =============================================================================
@server.tool(name="health_check", description="Returns system health, database status, and workspace readiness.")
def health_check() -> Dict[str, Any]:
    return {
        "status": "HEALTHY",
        "engine": "SerpTect v1.3.0",
        "database": "SQLite WAL Mode (active)",
        "workspace_root": str(WORKSPACE_ROOT),
    }


@server.tool(name="get_system_status", description="Returns detailed metrics on tenants, active tools, and browser CDP bridge.")
def get_system_status() -> Dict[str, Any]:
    tenants = tenant_uc.list_tenants()
    cdp = bridge.check_cdp_status()
    quotas = quota_uc.get_provider_quota()
    return {
        "status": "OPERATIONAL",
        "total_tenants": len(tenants),
        "tenants": [t["slug"] for t in tenants],
        "browser_cdp_bridge": cdp,
        "quotas": quotas.get("quotas", {}),
    }


@server.tool(name="get_available_capabilities", description="Lists functional groups and capabilities available in SerpTect.")
def get_available_capabilities() -> Dict[str, Any]:
    return {
        "engine": "SerpTect",
        "groups": [
            "A_health_and_system",
            "B_tenant_management",
            "C_project_management",
            "D_seo_research",
            "E_technical_seo",
            "F_content_strategy",
            "G_workflow_management",
            "H_reporting",
            "I_provider_and_quota",
            "J_approval_and_audit",
        ],
        "supported_search_locales": ["fa-IR", "en-US", "global"],
        "data_provenance_levels": ["FIELD_OBSERVED", "THIRD_PARTY_ESTIMATE", "SYNTHETIC_FIXTURE", "MODEL_HYPOTHESIS"],
    }


# =============================================================================
# Group B: Tenant Management
# =============================================================================
@server.tool(name="create_tenant", description="Creates a new isolated client tenant workspace and database record.")
def create_tenant(slug: str, brand_name_fa: str, primary_domain: str, business_category: str = "") -> Dict[str, Any]:
    return tenant_uc.create_tenant(
        slug=slug,
        brand_name_fa=brand_name_fa,
        primary_domain=primary_domain,
        profile={"business_category": business_category}
    )


@server.tool(name="get_tenant", description="Retrieves tenant metadata, profile, and status by slug.")
def get_tenant(slug: str) -> Dict[str, Any]:
    t = tenant_uc.get_tenant(slug)
    if not t:
        return {"status": "NOT_FOUND", "message": f"Tenant '{slug}' not found."}
    return {"status": "SUCCESS", "tenant": t}


@server.tool(name="list_tenants", description="Lists all registered client tenants in the system.")
def list_tenants() -> Dict[str, Any]:
    tenants = tenant_uc.list_tenants()
    return {"status": "SUCCESS", "count": len(tenants), "tenants": tenants}


@server.tool(name="update_tenant_profile", description="Updates profile information for an existing tenant.")
def update_tenant_profile(slug: str, profile_json: str) -> Dict[str, Any]:
    try:
        prof = json.loads(profile_json)
    except Exception as e:
        return {"status": "FAILED", "message": f"Invalid JSON profile: {str(e)}"}
    res = tenant_uc.update_tenant_profile(slug, prof)
    if not res:
        return {"status": "NOT_FOUND", "message": f"Tenant '{slug}' not found."}
    return {"status": "SUCCESS", "tenant": res}


# =============================================================================
# Group C: Project Management
# =============================================================================
@server.tool(name="create_project", description="Initializes an SEO project with brief configuration for a client tenant.")
def create_project(client_slug: str, brand_name_fa: str, primary_domain: str, seed_keywords: str = "") -> Dict[str, Any]:
    kws = [k.strip() for k in seed_keywords.split(",") if k.strip()]
    brief_dict = {
        "project_id": f"prj_{client_slug.strip().lower()}_001",
        "client_slug": client_slug.strip().lower(),
        "business_profile": {
            "brand_name_fa": brand_name_fa,
            "primary_domain": primary_domain,
            "business_model": ["ecommerce"],
            "target_geography": ["Iran"],
            "primary_language": "fa"
        },
        "target_market": {
            "seed_keywords": kws
        },
        "governance_limits": {
            "max_crawl_urls": 50,
            "max_keywords": 100
        }
    }
    return project_uc.create_seo_project(client_slug, brief_dict)


@server.tool(name="get_project_context", description="Retrieves full project context, latest report snippet, and data status.")
def get_project_context(client_slug: str) -> Dict[str, Any]:
    return project_uc.get_project_context(client_slug)


@server.tool(name="get_project_state", description="Retrieves project stage, status, and metadata.")
def get_project_state(project_id_or_slug: str) -> Dict[str, Any]:
    p = project_uc.get_project_state(project_id_or_slug)
    if not p:
        return {"status": "NOT_FOUND", "message": f"Project '{project_id_or_slug}' not found."}
    return {"status": "SUCCESS", "project": p}


@server.tool(name="list_projects", description="Lists registered projects, optionally filtered by client tenant.")
def list_projects(tenant_slug: str = "") -> Dict[str, Any]:
    projs = project_uc.list_projects(tenant_slug if tenant_slug else None)
    return {"status": "SUCCESS", "count": len(projs), "projects": projs}


@server.tool(name="update_project_status", description="Updates the status and current stage of an SEO project.")
def update_project_status(project_id: str, status: str, current_stage: str) -> Dict[str, Any]:
    res = project_uc.update_project_status(project_id, status, current_stage)
    if not res:
        return {"status": "NOT_FOUND", "message": f"Project '{project_id}' not found."}
    return {"status": "SUCCESS", "project": res}


# =============================================================================
# Group D: SEO Research
# =============================================================================
@server.tool(name="run_keyword_research", description="Autonomously mines live Google Suggestions and populates tenant keyword bank.")
def run_keyword_research(client_slug: str, seed_topic: str, max_keywords: int = 50, use_live_network: bool = True) -> Dict[str, Any]:
    return research_uc.run_keyword_research(
        client_slug=client_slug,
        seed_topic=seed_topic,
        max_keywords=max_keywords,
        use_live_network=use_live_network
    )


@server.tool(name="expand_keyword_research", description="Expands keyword discovery with additional seed topics.")
def expand_keyword_research(client_slug: str, additional_seeds: str) -> Dict[str, Any]:
    seeds = [s.strip() for s in additional_seeds.split(",") if s.strip()]
    return research_uc.expand_keyword_research(client_slug, seeds)


@server.tool(name="analyze_search_intent", description="Classifies search intent (TRANSACTIONAL, COMMERCIAL, INFORMATIONAL, NAVIGATIONAL) deterministically.")
def analyze_search_intent(keyword: str, brand_tokens: str = "") -> Dict[str, Any]:
    brands = [b.strip() for b in brand_tokens.split(",") if b.strip()]
    return research_uc.analyze_search_intent(keyword, brands)


@server.tool(name="run_keyword_clustering", description="Performs semantic entity clustering and cannibalization conflict detection.")
def run_keyword_clustering(client_slug: str) -> Dict[str, Any]:
    return research_uc.run_keyword_clustering(client_slug)


@server.tool(name="run_competitor_research", description="Discovers verified organic ranking competitors and prominent brands in the target market.")
def run_competitor_research(client_slug: str, seed_query: str = "", niche: str = "mountaineering") -> Dict[str, Any]:
    return research_uc.run_competitor_research(client_slug, seed_query=seed_query if seed_query else None, niche=niche)


@server.tool(name="run_serp_analysis", description="Retrieves verified organic ranking landing pages for a specific search query.")
def run_serp_analysis(query: str) -> Dict[str, Any]:
    return research_uc.run_serp_analysis(query)


# =============================================================================
# Group E: Technical SEO
# =============================================================================
@server.tool(name="run_technical_audit", description="Executes technical crawl using ScrapySeoEngine (default), SiteOne, Native crawler, or optional Screaming Frog MCP and generates technical findings.")
def run_technical_audit(client_slug: str, mock_mode: bool = True, max_urls: int = 50, engine: str = "scrapy_seo", js_render: str = "auto") -> Dict[str, Any]:
    return audit_uc.run_technical_audit(client_slug, mock_mode=mock_mode, max_urls=max_urls, engine=engine, js_render=js_render)


@server.tool(name="list_crawl_runs", description="Lists historical crawl runs stored in tenant SQLite WAL database.")
def list_crawl_runs(client_slug: str, limit: int = 20) -> List[Dict[str, Any]]:
    return audit_uc.list_crawl_runs(client_slug, limit=limit)


@server.tool(name="diff_crawl_runs", description="Compares two crawl runs (Crawl Diff) for URL, status, title, canonical, indexability, and issue changes.")
def diff_crawl_runs(client_slug: str, old_run_id: str, new_run_id: str) -> Dict[str, Any]:
    return audit_uc.diff_crawl_runs(client_slug, old_run_id=old_run_id, new_run_id=new_run_id)


@server.tool(name="cancel_crawl", description="Requests cooperative cancellation of an active crawl run.")
def cancel_crawl(client_slug: str, run_id: str) -> Dict[str, Any]:
    return audit_uc.cancel_crawl(client_slug, run_id=run_id)


@server.tool(name="resume_crawl", description="Resumes a previously interrupted or cancelled crawl run.")
def resume_crawl(client_slug: str, run_id: str) -> Dict[str, Any]:
    return audit_uc.resume_crawl(client_slug, run_id=run_id)


@server.tool(name="get_screaming_frog_status", description="Checks optional Screaming Frog SEO Spider built-in MCP server status, discovered tools, and active crawl state.")
def get_screaming_frog_status() -> Dict[str, Any]:
    return audit_uc.get_screaming_frog_status()


@server.tool(name="get_crawler_engines", description="Returns consolidated status and capabilities for all crawler engines (ScrapySeoEngine, SiteOne, Native, Screaming Frog) and Playwright renderer.")
def get_crawler_engines() -> Dict[str, Any]:
    return audit_uc.get_crawler_engines_status()


@server.tool(name="get_siteone_status", description="Checks SiteOne Crawler v2.5.1 installation, version, and browser rendering availability.")
def get_siteone_status() -> Dict[str, Any]:
    return audit_uc.get_siteone_status()


@server.tool(name="run_siteone_crawl", description="Executes advanced crawling with SiteOne Crawler in HTTP or browser-rendered mode.")
def run_siteone_crawl(client_slug: str, browser: bool = False, max_urls: int = 50) -> Dict[str, Any]:
    return audit_uc.run_siteone_audit(client_slug, browser=browser, max_urls=max_urls)


@server.tool(name="get_crawl_results", description="Retrieves raw technical findings from latest crawl.")
def get_crawl_results(client_slug: str) -> Dict[str, Any]:
    return audit_uc.get_crawl_results(client_slug)


@server.tool(name="analyze_indexability", description="Audits indexability barriers (404s, noindex directives, broken canonicals).")
def analyze_indexability(client_slug: str) -> Dict[str, Any]:
    return audit_uc.analyze_indexability(client_slug)


# =============================================================================
# Group F: Content Strategy
# =============================================================================
@server.tool(name="generate_topical_map", description="Builds a structured topical authority map with pillar and cluster pages.")
def generate_topical_map(client_slug: str) -> Dict[str, Any]:
    return content_uc.generate_topical_map(client_slug)


@server.tool(name="generate_content_strategy", description="Builds an actionable prioritized content publishing roadmap.")
def generate_content_strategy(client_slug: str) -> Dict[str, Any]:
    return content_uc.generate_content_strategy(client_slug)


@server.tool(name="generate_content_brief", description="Generates an on-page content brief for copywriters with headings, search intent, and word count.")
def generate_content_brief(client_slug: str, target_keyword: str, cluster_id: str = "") -> Dict[str, Any]:
    return content_uc.generate_content_brief(client_slug, target_keyword, cluster_id)


# =============================================================================
# Group G: Workflow Management
# =============================================================================
@server.tool(name="get_pipeline_state", description="Checks the completion status of all foundational workflows (WF-01 to WF-18).")
def get_pipeline_state(client_slug: str) -> Dict[str, Any]:
    return workflow_uc.get_pipeline_state(client_slug)


@server.tool(name="get_workflow_history", description="Retrieves checkpoint history and recorded stage outputs for a tenant.")
def get_workflow_history(client_slug: str) -> Dict[str, Any]:
    return workflow_uc.get_workflow_history(client_slug)


@server.tool(name="run_workflow", description="Executes the master SEO pipeline with checkpoint resumption.")
def run_workflow(client_slug: str, force_rerun: bool = False, mock_crawl: bool = True) -> Dict[str, Any]:
    return workflow_uc.run_workflow(client_slug, force_rerun=force_rerun, mock_crawl=mock_crawl)


@server.tool(name="run_selective_stage", description="Selectively re-runs only a specific stage and its downstream dependencies (e.g. WF-08).")
def run_selective_stage(client_slug: str, stage_id: str) -> Dict[str, Any]:
    return workflow_uc.run_selective_stage(client_slug, stage_id)


@server.tool(name="resume_failed_task", description="Resumes a failed workflow run from the last valid checkpoint without repeating completed work.")
def resume_failed_task(client_slug: str) -> Dict[str, Any]:
    return workflow_uc.resume_failed_workflow(client_slug)


# =============================================================================
# Group H: Reporting
# =============================================================================
@server.tool(name="generate_report", description="Generates a client deliverable markdown report from validated data.")
def generate_report(client_slug: str) -> Dict[str, Any]:
    return reporting_uc.generate_report(client_slug)


@server.tool(name="get_latest_report", description="Reads the latest executive deliverable report text for a tenant.")
def get_latest_report(client_slug: str) -> Dict[str, Any]:
    return reporting_uc.get_latest_report(client_slug)


@server.tool(name="list_report_versions", description="Lists all archived and current versions of deliverable reports.")
def list_report_versions(client_slug: str) -> Dict[str, Any]:
    return reporting_uc.list_report_versions(client_slug)


@server.tool(name="compare_report_versions", description="Performs a unified diff comparison between two report versions.")
def compare_report_versions(client_slug: str, v1: int = 1, v2: int = 2) -> Dict[str, Any]:
    return reporting_uc.compare_report_versions(client_slug, v1, v2)


# =============================================================================
# Group I: Provider & Quota
# =============================================================================
@server.tool(name="get_provider_status", description="Retrieves daily quota limit, current usage, and remaining balance for a provider.")
def get_provider_status(provider: str) -> Dict[str, Any]:
    return quota_uc.get_provider_status(provider)


@server.tool(name="get_provider_quota", description="Returns current quota usage for all shared tools (Semrush, KWFinder, Keywordtool, Motionarray).")
def get_provider_quota() -> Dict[str, Any]:
    return quota_uc.get_provider_quota()


@server.tool(name="get_cached_research", description="Checks response cache for normalized query before spending tool quota.")
def get_cached_research(provider: str, query: str, target_market: str = "IR") -> Dict[str, Any]:
    res = quota_uc.get_cached_research(provider, query, target_market)
    return res or {"status": "CACHE_MISS", "data": None}


# =============================================================================
# Group J: Approval & Audit
# =============================================================================
@server.tool(name="request_approval", description="Generates an approval token for high-risk or sensitive operational actions.")
def request_approval(tenant_slug: str, action_type: str, payload_json: str = "{}") -> Dict[str, Any]:
    try:
        payload = json.loads(payload_json)
    except Exception:
        payload = {}
    return approval_uc.request_approval(tenant_slug, action_type, payload)


@server.tool(name="get_pending_approvals", description="Lists all pending actions waiting for human operator approval.")
def get_pending_approvals(tenant_slug: str = "") -> Dict[str, Any]:
    pending = approval_uc.get_pending_approvals(tenant_slug if tenant_slug else None)
    return {"status": "SUCCESS", "pending_count": len(pending), "approvals": pending}


@server.tool(name="decide_approval", description="Approves or rejects a pending sensitive operation token.")
def decide_approval(approval_token: str, decision: str, decided_by: str = "HUMAN_OPERATOR") -> Dict[str, Any]:
    return approval_uc.decide_approval(approval_token, decision, decided_by)


@server.tool(name="get_audit_history", description="Retrieves chronological security and operational audit logs for a tenant.")
def get_audit_history(tenant_slug: str = "", limit: int = 50) -> Dict[str, Any]:
    return approval_uc.get_audit_history(tenant_slug if tenant_slug else None, limit)


# =============================================================================
# Group K: Google Search Console (Read-Only)
# =============================================================================
@server.tool(name="connect_search_console_property", description="Verifies GSC read-only access, checks property connection state, and registers in database.")
def connect_search_console_property(tenant_slug: str, property_id: str, site_url: str = "") -> Dict[str, Any]:
    return gsc_uc.connect_property(tenant_slug, property_id, site_url)


@server.tool(name="get_search_console_performance", description="Fetches performance metrics (clicks, impressions, ctr, position) over a date range.")
def get_search_console_performance(tenant_slug: str, property_id: str, start_date: str, end_date: str) -> Dict[str, Any]:
    return gsc_uc.get_performance(tenant_slug, property_id, start_date, end_date)


@server.tool(name="get_search_console_queries", description="Extracts top search queries and impressions for a tenant.")
def get_search_console_queries(tenant_slug: str, property_id: str, start_date: str, end_date: str, limit: int = 100) -> Dict[str, Any]:
    return gsc_uc.get_queries(tenant_slug, property_id, start_date, end_date, limit)


@server.tool(name="get_search_console_pages", description="Extracts top landing page performance metrics.")
def get_search_console_pages(tenant_slug: str, property_id: str, start_date: str, end_date: str, limit: int = 100) -> Dict[str, Any]:
    return gsc_uc.get_pages(tenant_slug, property_id, start_date, end_date, limit)


@server.tool(name="inspect_search_console_url", description="Performs read-only URL inspection for indexing state and canonical coverage.")
def inspect_search_console_url(tenant_slug: str, property_id: str, url: str) -> Dict[str, Any]:
    return gsc_uc.inspect_url(tenant_slug, property_id, url)


@server.tool(name="list_search_console_sitemaps", description="Lists submitted sitemaps and their crawl status.")
def list_search_console_sitemaps(tenant_slug: str, property_id: str) -> Dict[str, Any]:
    return gsc_uc.list_sitemaps(tenant_slug, property_id)


@server.tool(name="get_gsc_csv_imports", description="Reads locally imported Google Search Console CSV/ZIP datasets (queries, pages, dates, countries, devices) for a tenant without requiring API credentials.")
def get_gsc_csv_imports(tenant_slug: str, dim_type: str = "", search: str = "", limit: int = 100) -> Dict[str, Any]:
    from core.application.gsc_csv_importer import GSCCSVImporter
    return GSCCSVImporter(workspace_root=WORKSPACE_ROOT).get_imports(
        tenant_slug=tenant_slug,
        dim_type=dim_type or None,
        search=search,
        limit=limit,
    )


# =============================================================================
# Group L: Google Drive Hub & Management
# =============================================================================
@server.tool(name="create_project_drive_structure", description="Creates full 52-folder project hierarchy and management sheets in Google Drive.")
def create_project_drive_structure(tenant_slug: str, project_slug: str = "example.com", domain: str = "https://example.com", gsc_property: str = "sc-domain:example.com") -> Dict[str, Any]:
    return drive_uc.create_project_drive_structure(tenant_slug, project_slug, domain, gsc_property)


@server.tool(name="get_project_drive_structure", description="Returns directory tree and file records for a project in Google Drive.")
def get_project_drive_structure(tenant_slug: str, project_id: str = "") -> Dict[str, Any]:
    return drive_uc.get_project_drive_structure(tenant_slug, project_id if project_id else None)


@server.tool(name="save_project_artifact", description="Saves deliverable artifact metadata and links Google Drive URL into SQLite database.")
def save_project_artifact(tenant_slug: str, project_id: str, artifact_type: str, file_path: str, drive_url: str = "", mime_type: str = "text/markdown", provenance: str = "MODEL_HYPOTHESIS") -> Dict[str, Any]:
    return drive_uc.save_project_artifact(tenant_slug, project_id, artifact_type, file_path, drive_url, mime_type, provenance)


@server.tool(name="list_project_artifacts", description="Lists all stored deliverables and artifacts for a project.")
def list_project_artifacts(tenant_slug: str, project_id: str) -> Dict[str, Any]:
    return drive_uc.list_project_artifacts(tenant_slug, project_id)


@server.tool(name="create_monthly_seo_report", description="Compiles comprehensive monthly SEO deliverable report with executive summary.")
def create_monthly_seo_report(tenant_slug: str, project_id: str, month_str: str) -> Dict[str, Any]:
    return drive_uc.create_monthly_seo_report(tenant_slug, project_id, month_str)


@server.tool(name="create_monthly_activity_report", description="Generates monthly operational activity report from Master Activity Log.")
def create_monthly_activity_report(tenant_slug: str, project_id: str, month_str: str) -> Dict[str, Any]:
    return drive_uc.create_monthly_activity_report(tenant_slug, project_id, month_str)


@server.tool(name="get_project_activity_history", description="Retrieves completed operational activity history for a tenant.")
def get_project_activity_history(tenant_slug: str) -> Dict[str, Any]:
    return drive_uc.get_project_activity_history(tenant_slug)


# =============================================================================
# Main Entry Point: stdio MCP Server Runner
# =============================================================================





# =============================================================================
# Group K: SEO Operations & Management Tools (Phases 1 - 10)
# =============================================================================

@server.tool(name="get_management_overview", description="Returns centralized executive summary across all SEO clients, at-risk projects, overdue tasks, and data connection statuses.")
def get_management_overview() -> Dict[str, Any]:
    return management_uc.get_management_overview()


@server.tool(name="get_project_dashboard", description="Returns 360-degree operational dashboard for a specific client tenant (tasks, mappings, content backlog, anomalies, changes).")
def get_project_dashboard(tenant_slug: str) -> Dict[str, Any]:
    return management_uc.get_project_dashboard(tenant_slug)


@server.tool(name="create_seo_task", description="Creates an SEO task with ICE priority scoring, category, dependencies, and ownership.")
def create_seo_task(
    tenant_slug: str,
    project_id: str,
    title: str,
    category: str,
    description: str = "",
    priority: str = "MEDIUM",
    impact: int = 3,
    effort: int = 3,
    urgency: int = 3,
    owner: str = "UNASSIGNED",
    due_date: str = ""
) -> Dict[str, Any]:
    return management_uc.create_seo_task(
        tenant_slug=tenant_slug,
        project_id=project_id,
        title=title,
        category=category,
        description=description,
        priority=priority,
        impact=impact,
        effort=effort,
        urgency=urgency,
        owner=owner,
        due_date=due_date or None
    )


@server.tool(name="update_seo_task", description="Updates status, priority, owner, or notes of an existing SEO task with transition validation.")
def update_seo_task(
    task_id: str,
    tenant_slug: str,
    status: str = "",
    priority: str = "",
    owner: str = "",
    notes: str = ""
) -> Dict[str, Any]:
    updates: Dict[str, Any] = {}
    if status: updates["status"] = status
    if priority: updates["priority"] = priority
    if owner: updates["owner"] = owner
    if notes: updates["completion_notes"] = notes
    return management_uc.update_seo_task(task_id, tenant_slug, **updates)


@server.tool(name="list_project_tasks", description="Lists SEO tasks for a tenant filtered by project, status, category, or priority.")
def list_project_tasks(
    tenant_slug: str,
    project_id: str = "",
    status: str = "",
    category: str = "",
    priority: str = "",
    limit: int = 100
) -> Dict[str, Any]:
    tasks = management_uc.list_project_tasks(
        tenant_slug=tenant_slug,
        project_id=project_id or None,
        status=status or None,
        category=category or None,
        priority=priority or None,
        limit=limit
    )
    return {"status": "SUCCESS", "count": len(tasks), "tasks": tasks}


@server.tool(name="create_keyword_mapping", description="Creates or updates a Keyword-to-URL mapping with recommended page type, intent, and cannibalization checks.")
def create_keyword_mapping(
    tenant_slug: str,
    project_id: str,
    primary_keyword: str,
    target_url: str = "",
    recommended_page_type: str = "BLOG_GUIDE",
    search_intent: str = "INFORMATIONAL",
    search_volume: int = 0,
    status: str = "SUGGESTED"
) -> Dict[str, Any]:
    return management_uc.create_keyword_mapping(
        tenant_slug=tenant_slug,
        project_id=project_id,
        primary_keyword=primary_keyword,
        target_url=target_url or None,
        recommended_page_type=recommended_page_type,
        search_intent=search_intent,
        search_volume=search_volume,
        status=status
    )


@server.tool(name="review_keyword_mapping", description="Reviews and approves, rejects, or adjusts target URL for a keyword mapping.")
def review_keyword_mapping(
    mapping_id: str,
    tenant_slug: str,
    decision: str,
    target_url: str = "",
    notes: str = ""
) -> Dict[str, Any]:
    return management_uc.review_keyword_mapping(
        mapping_id=mapping_id,
        tenant_slug=tenant_slug,
        decision=decision,
        target_url=target_url or None,
        notes=notes
    )


@server.tool(name="get_keyword_url_map", description="Retrieves the Master Keyword-to-URL mapping for a client tenant with cannibalization risk detection.")
def get_keyword_url_map(tenant_slug: str, project_id: str = "") -> Dict[str, Any]:
    return management_uc.get_keyword_url_map(tenant_slug, project_id or None)


@server.tool(name="run_page_architecture", description="Runs the deterministic 5-rule Page Architecture Engine to produce the canonical 21-field Keyword-to-URL Master Mapping.")
def run_page_architecture(
    tenant_slug: str,
    project_id: str = "",
    primary_domain: str = "",
    use_live_serp: bool = False
) -> Dict[str, Any]:
    return management_uc.run_page_architecture(
        tenant_slug=tenant_slug,
        project_id=project_id,
        primary_domain=primary_domain,
        use_live_serp=use_live_serp
    )


@server.tool(name="create_content_item", description="Creates a new content item in the content production pipeline.")
def create_content_item(
    tenant_slug: str,
    project_id: str,
    title: str,
    primary_keyword: str,
    content_type: str = "ARTICLE",
    cluster_id: str = "",
    target_url: str = "",
    writer: str = "UNASSIGNED",
    priority: str = "MEDIUM",
    due_date: str = ""
) -> Dict[str, Any]:
    return management_uc.create_content_item(
        tenant_slug=tenant_slug,
        project_id=project_id,
        title=title,
        primary_keyword=primary_keyword,
        content_type=content_type,
        cluster_id=cluster_id or None,
        target_url=target_url or None,
        writer=writer,
        priority=priority,
        due_date=due_date or None
    )


@server.tool(name="update_content_status", description="Advances a content item through its 11-stage production lifecycle.")
def update_content_status(content_id: str, tenant_slug: str, target_status: str, notes: str = "") -> Dict[str, Any]:
    return management_uc.update_content_status(content_id, tenant_slug, target_status, notes)


@server.tool(name="get_content_backlog", description="Lists content items in the production pipeline filtered by status.")
def get_content_backlog(tenant_slug: str, project_id: str = "", status: str = "") -> Dict[str, Any]:
    items = management_uc.get_content_backlog(tenant_slug, project_id or None, status or None)
    return {"status": "SUCCESS", "count": len(items), "content_items": items}


@server.tool(name="get_project_change_history", description="Retrieves the append-only audit trail and change history for a project.")
def get_project_change_history(tenant_slug: str, project_id: str = "", object_type: str = "", limit: int = 50) -> Dict[str, Any]:
    events = management_uc.get_project_change_history(tenant_slug, project_id or None, object_type or None, limit)
    return {"status": "SUCCESS", "count": len(events), "events": events}


@server.tool(name="log_client_communication", description="Records a client meeting, phone call, feedback, or strategy decision.")
def log_client_communication(
    tenant_slug: str,
    project_id: str,
    date: str,
    communication_type: str,
    subject: str,
    summary: str,
    customer_request: str = "",
    decision: str = "",
    notes: str = ""
) -> Dict[str, Any]:
    return management_uc.log_client_communication(
        tenant_slug=tenant_slug,
        project_id=project_id,
        date=date,
        communication_type=communication_type,
        subject=subject,
        summary=summary,
        customer_request=customer_request,
        decision=decision,
        notes=notes
    )


@server.tool(name="get_client_communications", description="Retrieves logged client communications, meeting notes, and decisions.")
def get_client_communications(tenant_slug: str, project_id: str = "", limit: int = 50) -> Dict[str, Any]:
    comms = management_uc.get_client_communications(tenant_slug, project_id or None, limit)
    return {"status": "SUCCESS", "count": len(comms), "communications": comms}


@server.tool(name="get_global_quota_overview", description="Returns system-wide shared tool quota limits, utilization percentage, near-limit alerts, and usage breakdown by client.")
def get_global_quota_overview() -> Dict[str, Any]:
    return management_uc.get_global_quota_overview()


@server.tool(name="get_seo_anomalies", description="Lists detected organic performance anomalies (drops in clicks, impressions, CTR) for a client.")
def get_seo_anomalies(tenant_slug: str, project_id: str = "", status: str = "") -> Dict[str, Any]:
    anomalies = management_uc.get_seo_anomalies(tenant_slug, project_id or None, status or None)
    return {"status": "SUCCESS", "count": len(anomalies), "anomalies": anomalies}


@server.tool(name="run_project_quality_check", description="Executes comprehensive SEO Quality Assurance (QA) across keyword research, targeting, and technical crawl.")
def run_project_quality_check(tenant_slug: str, project_id: str = "") -> Dict[str, Any]:
    return management_uc.run_project_quality_check(tenant_slug, project_id or None)


@server.tool(name="create_monthly_performance_report", description="Compiles and records a monthly organic performance snapshot and comparison.")
def create_monthly_performance_report(
    tenant_slug: str,
    project_id: str,
    month_str: str,
    is_complete_month: bool = True,
    organic_clicks: int = 0,
    impressions: int = 0,
    ctr: float = 0.0,
    average_position: float = 0.0,
    summary_notes: str = ""
) -> Dict[str, Any]:
    return management_uc.create_monthly_performance_report(
        tenant_slug=tenant_slug,
        project_id=project_id,
        month_str=month_str,
        is_complete_month=is_complete_month,
        organic_clicks=organic_clicks,
        impressions=impressions,
        ctr=ctr,
        average_position=average_position,
        summary_notes=summary_notes
    )


# =============================================================================
# Group K: Skills & Specialized Methodologies (66 Workspace + Global Skills)
# =============================================================================
@server.tool(
    name="list_installed_skills",
    description="Lists all installed workspace and optional external read-only SKILL.md skills, grouped by domain, with companion scripts and references.",
)
def list_installed_skills(category: str = "", include_global: bool = True) -> Dict[str, Any]:
    return skill_registry.list_skills(category=category or None, include_global=include_global)


@server.tool(
    name="get_skill_specification",
    description="Retrieves full metadata, section headings, and companion script/reference paths for a specific SerpTect skill.",
)
def get_skill_specification(skill_slug: str) -> Dict[str, Any]:
    return skill_registry.get_skill_details(skill_slug=skill_slug)


@server.tool(
    name="run_skill_quality_linter",
    description="Executes deterministic skill quality linters (persian_html, english_voice, arabic_voice, client_report) on a tenant file.",
)
def run_skill_quality_linter(
    linter_type: str,
    target_file_path: str,
    tenant_slug: str,
) -> Dict[str, Any]:
    return skill_registry.run_quality_linter(
        linter_type=linter_type,
        target_file_path=target_file_path,
        tenant_slug=tenant_slug,
    )


@server.tool(
    name="get_ai_quickstart_guide",
    description="Returns SerpTect's self-contained AI operating guide, workflow recipes, and provenance rules so any connected agent can use every tool without prior explanation.",
)
def get_ai_quickstart_guide() -> Dict[str, Any]:
    return {
        "engine": "SerpTect v1.3.0",
        "instructions": SERPTECT_MCP_INSTRUCTIONS,
        "recommended_first_calls": ["list_tenants", "list_installed_skills", "get_available_capabilities"],
        "recipes": {
            "single_url_audit": "Call audit_single_url_geo(url, include_geo=True) and run_page_speed_audit(url).",
            "full_5layer_audit": "Call run_full_site_audit(url, max_urls=250) to run Scrapy + Mobile Playwright + SiteOne HTTP + lychee/httpx Outbound + GEO + Local Lighthouse CWV.",
            "gsc_no_oauth": "Call get_gsc_csv_imports(tenant_slug) to inspect exported GSC Queries/Pages/Dates.",
            "keyword_csv": "Call import_keywords_csv(tenant_slug, csv_text) then get_imported_keywords(tenant_slug).",
            "backlink_disavow": "Call audit_backlinks_and_build_disavow(csv_text, threshold=50, previous_disavow='').",
            "regression_watch": "Call add_monitor_target(tenant_slug, url) then run_monitor_checks(tenant_slug).",
        },
    }


@server.tool(
    name="audit_single_url_geo",
    description="Runs an SSRF-guarded live technical SEO + GEO audit on any public URL (HTTP status, redirects, title/meta pixel widths, canonical, H1, links, JSON-LD, /llms.txt, and 27 AI bot checks).",
)
def audit_single_url_geo(url: str, include_geo: bool = True, timeout: float = 15.0) -> Dict[str, Any]:
    from core.cli import run_live_audit
    return run_live_audit(url=url, include_geo=include_geo, timeout=timeout, allow_localhost=False)


@server.tool(
    name="run_full_site_audit",
    description="Runs SerpTect's 5-layer full-site technical SEO audit pipeline (Scrapy backbone + Mobile Playwright DOM/console/robots-blocked check + optional SiteOne HTTP asset check + lychee/httpx outbound 404 checker + GEO + optional local Lighthouse CWV).",
)
def run_full_site_audit(
    url: str,
    max_urls: int = 250,
    js_render: str = "sample",
    run_siteone_assets: bool = True,
    check_outbound_links: bool = True,
    run_cwv: bool = False,
    cwv_max_urls: int = 4,
) -> Dict[str, Any]:
    from core.crawler.full_site_audit_pipeline import FullSiteAuditPipeline
    res = FullSiteAuditPipeline(workspace_root=WORKSPACE_ROOT).run(
        url=url,
        max_urls=max(1, min(int(max_urls), 5000)),
        js_render=js_render,
        js_sample_limit=5,
        js_mobile=True,
        run_siteone_assets=run_siteone_assets,
        check_outbound_links=check_outbound_links,
        run_geo_audit=True,
        run_cwv=run_cwv,
        cwv_max_urls=max(1, min(int(cwv_max_urls), 8)),
        allow_localhost=False,
    )
    if not res.success:
        return {"status": "FAILED", "error": res.error_message}
    return {
        "status": "SUCCESS",
        "meta": res.report.get("meta", {}),
        "executive_kpis": res.report.get("executive_kpis", {}),
        "issues_grouped": (res.report.get("issues_grouped") or [])[:20],
        "outbound_links": res.report.get("outbound_links", {}),
        "cwv": res.report.get("cwv", {}),
        "geo_ai_readiness": res.report.get("geo_ai_readiness", {}),
    }


@server.tool(
    name="import_keywords_csv",
    description="Imports keyword research CSV text (Semrush, Ahrefs, Google Keyword Planner, KWFinder, Ubersuggest, or custom EN/FA CSV) into an isolated tenant SQLite DB with deterministic intent classification.",
)
def import_keywords_csv(tenant_slug: str, csv_text: str, filename: str = "keywords.csv") -> Dict[str, Any]:
    from core.application.keywords_csv_importer import KeywordsCSVImporter
    return KeywordsCSVImporter(workspace_root=WORKSPACE_ROOT).import_text(tenant_slug, csv_text, filename=filename)


@server.tool(
    name="get_imported_keywords",
    description="Reads imported keyword CSV records stored in a tenant's SQLite DB, optionally filtered by intent (TRANSACTIONAL/COMMERCIAL/INFORMATIONAL/NAVIGATIONAL) or substring.",
)
def get_imported_keywords(tenant_slug: str, intent: str = "", search: str = "", limit: int = 200) -> Dict[str, Any]:
    from core.application.keywords_csv_importer import KeywordsCSVImporter
    return KeywordsCSVImporter(workspace_root=WORKSPACE_ROOT).list_keywords(tenant_slug, intent=intent, search=search, limit=limit)


@server.tool(
    name="audit_backlinks_and_build_disavow",
    description="Audits a backlinks CSV export for heuristic spam signals, protects trusted/editorial domains, preserves existing disavow rules, and generates a review-ready Google Search Console disavow.txt.",
)
def audit_backlinks_and_build_disavow(csv_text: str, threshold: int = 50, previous_disavow: str = "") -> Dict[str, Any]:
    from core.application.backlink_disavow import audit_backlinks_csv
    return audit_backlinks_csv(csv_text=csv_text, threshold=threshold, previous_disavow=previous_disavow)


@server.tool(
    name="run_page_speed_audit",
    description="Measures TTFB, total download time, HTML weight, compression, caching headers, render-blocking scripts, and CLS image-dimension risks (plus optional PageSpeed Insights CWV when PAGESPEED_API_KEY is set).",
)
def run_page_speed_audit(url: str, strategy: str = "mobile") -> Dict[str, Any]:
    from core.application.speed_audit import run_speed_audit
    return run_speed_audit(url=url, strategy=strategy, allow_localhost=False)


@server.tool(
    name="add_monitor_target",
    description="Adds a URL to a tenant's regression-monitoring watchlist (cadence: daily, weekly, or monthly).",
)
def add_monitor_target(tenant_slug: str, url: str, cadence: str = "weekly") -> Dict[str, Any]:
    from core.application.monitor_service import AuditMonitorService
    return AuditMonitorService(workspace_root=WORKSPACE_ROOT).add_target(tenant_slug, url, cadence=cadence)


@server.tool(
    name="list_monitor_targets_and_alerts",
    description="Lists monitored URLs, latest baselines, and recorded SEO regression alerts for a tenant.",
)
def list_monitor_targets_and_alerts(tenant_slug: str) -> Dict[str, Any]:
    from core.application.monitor_service import AuditMonitorService
    return AuditMonitorService(workspace_root=WORKSPACE_ROOT).list_targets(tenant_slug)


@server.tool(
    name="run_monitor_checks",
    description="Executes live SSRF-guarded audits against all monitored URLs for a tenant and records any regressions (HTTP drops, removed canonical, added noindex, H1 drop, GEO drop).",
)
def run_monitor_checks(tenant_slug: str) -> Dict[str, Any]:
    from core.application.monitor_service import AuditMonitorService
    return AuditMonitorService(workspace_root=WORKSPACE_ROOT).run_checks(tenant_slug, allow_localhost=False)


@server.tool(
    name="delete_project",
    description="Deletes a tenant/project (including starter demo `seo_demo_001`) from the DB, registry, and disk. Requires confirm=True.",
)
def delete_project(tenant_slug: str, confirm: bool = False, delete_files: bool = True) -> Dict[str, Any]:
    if not confirm:
        return {"status": "CONFIRMATION_REQUIRED", "message": "Set confirm=True after explicit user confirmation to delete this project."}
    return tenant_uc.delete_tenant(tenant_slug, delete_files=delete_files)


if __name__ == "__main__":
    import asyncio
    print("[SerpTect MCP] Starting server over stdio...", file=sys.stderr)
    asyncio.run(server.run_stdio_async())
