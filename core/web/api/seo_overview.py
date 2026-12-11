"""
SerpTect — Web UI SEO Overview API
Provides comprehensive 360-degree SEO health, task tracking, anomalies, and performance metrics.
"""

from fastapi import APIRouter, HTTPException
from core.application import ManagementUseCases, AuditUseCases
from core.db.repository import AnomalyRepository, MonthlyPerformanceRepository, TaskRepository

router = APIRouter(prefix="/api/v1/projects/{tenant_slug}/overview", tags=["SEO Overview"])


@router.get("")
def get_seo_overview(tenant_slug: str):
    """
    Returns full 360-degree operational and strategic SEO overview for a tenant.
    Every metric declares its provenance strictly.
    """
    m_uc = ManagementUseCases()
    a_uc = AuditUseCases()
    anom_repo = AnomalyRepository(tenant_slug=tenant_slug)
    perf_repo = MonthlyPerformanceRepository(tenant_slug=tenant_slug)
    task_repo = TaskRepository(tenant_slug=tenant_slug)

    dashboard = m_uc.get_project_dashboard(tenant_slug)
    if not dashboard or dashboard.get("status") == "TENANT_NOT_FOUND":
        raise HTTPException(status_code=404, detail=f"Project/Tenant '{tenant_slug}' not found.")

    # Technical audit summary
    crawl_res = a_uc.get_crawl_results(tenant_slug)
    indexability_res = a_uc.analyze_indexability(tenant_slug)

    # Performance snapshots
    snapshots = perf_repo.list_snapshots(tenant_slug)

    # Active anomalies (canonical schema default is 'NEW'; also support legacy 'DETECTED')
    anomalies = [
        a for a in anom_repo.list_anomalies(tenant_slug=tenant_slug)
        if str(a.get("status") or "").upper() in ("NEW", "DETECTED", "OPEN")
    ]

    # High priority / active tasks using real `score` column (not non-existent `ice_score`)
    all_tasks = task_repo.list_tasks(tenant_slug=tenant_slug, limit=2000)
    critical_tasks = [
        t for t in all_tasks
        if float(t.get("score") or 0) >= 7.0 and str(t.get("status") or "").upper() not in ("COMPLETED", "CANCELLED")
    ]
    overdue_tasks = task_repo.get_overdue_tasks(tenant_slug=tenant_slug)

    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "brand_name": dashboard.get("brand_name"),
        "primary_domain": dashboard.get("primary_domain"),
        "project_status": dashboard.get("project", {}).get("status", "ACTIVE"),
        "current_stage": dashboard.get("project", {}).get("current_stage", "ONBOARDING"),
        "metrics": {
            "total_keyword_mappings": {
                "value": dashboard.get("total_keyword_mappings", 0),
                "provenance": "FIRST_PARTY_MEASURED"
            },
            "unassigned_mappings": {
                "value": dashboard.get("unassigned_mappings_count", 0),
                "provenance": "FIRST_PARTY_MEASURED"
            },
            "cannibalization_warnings": {
                "value": dashboard.get("cannibalization_warnings_count", 0),
                "provenance": "MODEL_HYPOTHESIS"
            },
            "technical_findings_count": {
                "value": crawl_res.get("findings_count", 0),
                "provenance": "FIELD_OBSERVED"
            },
            "indexability_issues_count": {
                "value": indexability_res.get("indexability_issues_count", 0),
                "provenance": "FIELD_OBSERVED"
            },
            "active_anomalies_count": {
                "value": len(anomalies),
                "provenance": "FIRST_PARTY_MEASURED"
            },
            "content_backlog_count": {
                "value": dashboard.get("content_backlog_count", 0),
                "provenance": "FIRST_PARTY_MEASURED"
            },
            "overdue_tasks_count": {
                "value": len(overdue_tasks),
                "provenance": "FIRST_PARTY_MEASURED"
            }
        },
        "task_counts": dashboard.get("task_counts", {}),
        "critical_tasks": critical_tasks[:5],
        "recent_anomalies": anomalies[:5],
        "performance_snapshots": snapshots[:6],
        "recent_changes": dashboard.get("recent_changes", []),
        "recent_communications": dashboard.get("recent_communications", [])
    }

