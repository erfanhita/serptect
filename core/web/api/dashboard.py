"""
SerpTect — Web UI Dashboard API
Provides high-level system overview, active project summaries, and quota alerts.
Exclusively tracks production projects and isolates test fixtures.
"""

from typing import Optional
from fastapi import APIRouter, Query
from core.application import ManagementUseCases, TenantUseCases, ProjectUseCases
from core.db.repository import ApprovalRepository, AuditRepository, AnomalyRepository, KeywordsBankRepository

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])

NON_PRODUCTION_SLUGS = {
    "hypothetical_shop",
    "seo_demo_001",
    "temp_tenant_iso_a",
    "temp_tenant_iso_b"
}


@router.get("/overview")
def get_dashboard_overview(
    tenant_slug: Optional[str] = Query(None),
    include_fixtures: bool = Query(False)
):
    """
    Returns global system metrics and selected project status.
    Test fixtures and temporary isolation tenants are strictly excluded by default.
    """
    if hasattr(tenant_slug, "default"):
        tenant_slug = tenant_slug.default
    if tenant_slug is not None:
        tenant_slug = str(tenant_slug)

    m_uc = ManagementUseCases()
    t_uc = TenantUseCases()
    p_uc = ProjectUseCases()
    appr_repo = ApprovalRepository()
    audit_repo = AuditRepository()

    all_tenants = t_uc.list_tenants()
    all_projects = p_uc.list_projects()

    is_inc = False
    if isinstance(include_fixtures, bool):
        is_inc = include_fixtures
    elif hasattr(include_fixtures, "default") and isinstance(include_fixtures.default, bool):
        is_inc = include_fixtures.default
    elif str(include_fixtures).lower() in ("true", "1", "yes"):
        is_inc = True

    if not is_inc:
        tenants = [
            t for t in all_tenants
            if t.get("slug") not in NON_PRODUCTION_SLUGS
            and not str(t.get("slug", "")).startswith(("temp_", "test_", "mock_", "demo_"))
            and str(t.get("status", "")).upper() not in ("FIXTURE", "TEST", "TEST_FIXTURE")
            and not (isinstance(t.get("profile"), dict) and t.get("profile", {}).get("is_test_fixture"))
        ]
        production_slugs = {t["slug"] for t in tenants}
        projects = [p for p in all_projects if p.get("tenant_slug") in production_slugs]
    else:
        tenants = all_tenants
        projects = all_projects

    pending_approvals = appr_repo.list_pending()
    recent_audits = audit_repo.get_history(limit=5)

    # Determine target tenant
    selected_slug = tenant_slug
    if not selected_slug and tenants:
        selected_slug = tenants[0]["slug"]
    elif not selected_slug:
        selected_slug = None

    # Active project dashboard
    active_project_data = None
    recent_anomalies = []
    total_keywords_bank = 0

    if selected_slug:
        active_project_data = m_uc.get_project_dashboard(selected_slug)
        anom_repo = AnomalyRepository(tenant_slug=selected_slug)
        recent_anomalies = [
            a for a in anom_repo.list_anomalies(tenant_slug=selected_slug)
            if str(a.get("status") or "").upper() in ("NEW", "DETECTED", "OPEN")
        ][:5]
        kb_repo = KeywordsBankRepository(tenant_slug=selected_slug)
        kws = kb_repo.get_keywords(selected_slug, limit=1000)
        total_keywords_bank = len(kws)

    # Global quota overview
    quota_overview = m_uc.get_global_quota_overview()
    if "global_providers" in quota_overview:
        quota_overview["global_providers"] = {
            k: v for k, v in quota_overview["global_providers"].items()
            if not k.startswith(("mock_", "test_")) and k not in ("motionarray",)
        }
    if "near_limit_alerts" in quota_overview:
        quota_overview["near_limit_alerts"] = [
            a for a in quota_overview["near_limit_alerts"]
            if not any(ign in a.lower() for ign in ("mock_", "test_", "motionarray"))
        ]
    if "usage_by_tenant" in quota_overview:
        quota_overview["usage_by_tenant"] = [
            u for u in quota_overview["usage_by_tenant"]
            if u.get("tenant_slug") not in NON_PRODUCTION_SLUGS
            and not str(u.get("tenant_slug", "")).startswith(("test_", "temp_", "mock_"))
        ]

    return {
        "status": "SUCCESS",
        "data_provenance": "FIRST_PARTY_MEASURED",
        "global_stats": {
            "total_tenants": len(tenants),
            "total_projects": len(projects),
            "total_keywords": total_keywords_bank,
            "pending_approvals_count": len(pending_approvals),
            "total_audit_events": len(audit_repo.get_history(limit=1000)),
            "system_status": "OPERATIONAL",
        },
        "selected_tenant": selected_slug,
        "active_project": active_project_data,
        "quota_summary": quota_overview,
        "recent_anomalies": recent_anomalies,
        "recent_activities": recent_audits,
    }
