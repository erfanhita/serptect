"""
SerpTect — Web UI Task Management, Multi-Client Overview & Read-Only Diagnostic Findings API
Built directly on existing `ManagementUseCases`, `TaskRepository`, `TaskEngine`, and `AuditUseCases`
with ZERO schema migrations and ZERO duplicated domain logic.

Task Ownership Policy:
- Only explicit user actions create tasks (`POST /api/v1/projects/{slug}/tasks`).
- Diagnostic findings endpoints are strictly Read-Only and NEVER generate or auto-insert tasks.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from core.application import AuditUseCases, ManagementUseCases, ProjectUseCases
from core.db.repository import (
    AnomalyRepository,
    ChangeHistoryRepository,
    KeywordMappingRepository,
    TaskRepository,
)
from core.management import KeywordMapper, TaskEngine
from core.management.task_engine import TaskStatus

router = APIRouter(tags=["Tasks"])

NON_PRODUCTION_SLUGS = {
    "hypothetical_shop",
    "seo_demo_001",
    "temp_tenant_iso_a",
    "temp_tenant_iso_b",
}

CANONICAL_STATUSES = [s.value for s in TaskStatus]


class CreateTaskRequest(BaseModel):
    title: str = Field(..., min_length=2, description="Task title")
    category: str = Field("TECHNICAL_SEO", description="Task category")
    description: str = Field("", description="Detailed task description")
    priority: str = Field("MEDIUM", description="CRITICAL | HIGH | MEDIUM | LOW")
    impact: int = Field(3, ge=1, le=5)
    effort: int = Field(3, ge=1, le=5)
    confidence: int = Field(4, ge=1, le=5)
    urgency: int = Field(3, ge=1, le=5)
    owner: str = Field("UNASSIGNED")
    due_date: Optional[str] = Field(None, description="YYYY-MM-DD")
    dependencies: List[str] = Field(default_factory=list)
    related_keywords: List[str] = Field(default_factory=list)
    related_urls: List[str] = Field(default_factory=list)
    source_finding: str = Field("")
    approval_required: bool = Field(False)
    artifact_refs: List[str] = Field(default_factory=list)
    project_id: Optional[str] = Field(None)
    actor: str = Field("HUMAN_OPERATOR_WEB_UI")


class UpdateTaskRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    priority: Optional[str] = None
    impact: Optional[int] = Field(None, ge=1, le=5)
    effort: Optional[int] = Field(None, ge=1, le=5)
    confidence: Optional[int] = Field(None, ge=1, le=5)
    urgency: Optional[int] = Field(None, ge=1, le=5)
    status: Optional[str] = None
    owner: Optional[str] = None
    due_date: Optional[str] = None
    dependencies: Optional[List[str]] = None
    related_keywords: Optional[List[str]] = None
    related_urls: Optional[List[str]] = None
    source_finding: Optional[str] = None
    approval_required: Optional[bool] = None
    artifact_refs: Optional[List[str]] = None
    completion_notes: Optional[str] = None
    force_status: bool = Field(False, description="Allow direct user-initiated Kanban column move across valid states")
    actor: str = Field("HUMAN_OPERATOR_WEB_UI")


class BulkUpdateTasksRequest(BaseModel):
    task_ids: List[str] = Field(..., min_length=1, description="Explicit user-selected task IDs")
    status: Optional[str] = None
    owner: Optional[str] = None
    priority: Optional[str] = None
    due_date: Optional[str] = None
    actor: str = Field("HUMAN_OPERATOR_WEB_UI")


def _resolve_project_id(tenant_slug: str, explicit_project_id: Optional[str] = None) -> str:
    if explicit_project_id:
        return explicit_project_id
    try:
        projs = ProjectUseCases().list_projects()
        for p in projs:
            if p.get("tenant_slug") == tenant_slug:
                return str(p["project_id"])
    except Exception:
        pass
    return f"prj_{tenant_slug}_001"


def _is_overdue(task: Dict[str, Any], today_str: str) -> bool:
    st = str(task.get("status") or "").upper()
    due = str(task.get("due_date") or "").strip()
    return bool(due and st not in ("COMPLETED", "CANCELLED") and due < today_str)


@router.get("/api/v1/projects/{tenant_slug}/tasks")
def list_tasks_paginated(
    tenant_slug: str,
    status: Optional[str] = Query(None),
    priority: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    owner: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    overdue_only: bool = Query(False),
    sort_by: str = Query("score"),
    sort_dir: str = Query("desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    """
    Paginated, filterable, searchable SEO Task API built directly on `TaskRepository`.
    Returns true total counts across all tenant tasks, per-status breakdown,
    overdue count, facets (categories & owners), and current page slice.
    """
    slug = tenant_slug.lower().strip()
    repo = TaskRepository(tenant_slug=slug)
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    status_counts = repo.count_tasks_by_status(slug)
    total_all = sum(status_counts.values())
    overdue_list = repo.get_overdue_tasks(slug)
    facets = repo.list_distinct_facets(slug)

    filtered_total = repo.count_tasks(
        tenant_slug=slug,
        status=status,
        category=category,
        priority=priority,
        owner=owner,
        search=search,
        overdue_only=overdue_only,
    )
    offset = (page - 1) * page_size
    tasks = repo.list_tasks(
        tenant_slug=slug,
        status=status,
        category=category,
        priority=priority,
        owner=owner,
        search=search,
        overdue_only=overdue_only,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=page_size,
        offset=offset,
    )
    for t in tasks:
        t["is_overdue"] = _is_overdue(t, today_str)

    completed_count = int(status_counts.get("COMPLETED", 0))
    completion_pct = round((completed_count / total_all * 100.0), 1) if total_all > 0 else 0.0
    total_pages = max(1, math.ceil(filtered_total / page_size))

    return {
        "status": "SUCCESS",
        "tenant_slug": slug,
        "data_provenance": "FIRST_PARTY_MEASURED",
        "total_tasks": total_all,
        "filtered_count": filtered_total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "completion_percentage": completion_pct,
        "overdue_count": len(overdue_list),
        "status_counts": status_counts,
        "canonical_statuses": CANONICAL_STATUSES,
        "facets": facets,
        "tasks": tasks,
    }


@router.get("/api/v1/projects/{tenant_slug}/tasks/findings-report")
def get_readonly_findings_report(
    tenant_slug: str,
    max_items: int = Query(25, ge=1, le=100),
):
    """
    Pure Read-Only diagnostic report of real Crawl findings, Indexability/Canonical issues,
    and Keyword Cannibalization.

    Task Ownership Policy:
    - Strictly diagnostic and Read-Only.
    - NEVER creates tasks, NEVER generates automatic Task Drafts, and NEVER writes to `seo_tasks`.
    - Only an explicit single-item user command may create a task via `POST /api/v1/projects/{slug}/tasks`.
    """
    slug = tenant_slug.lower().strip()
    a_uc = AuditUseCases()
    m_repo = KeywordMappingRepository(tenant_slug=slug)

    crawl_res = a_uc.get_crawl_results(slug)
    crawl_findings: List[Dict[str, Any]] = []
    for f in (crawl_res.get("findings") or [])[:max_items]:
        if not isinstance(f, dict):
            continue
        crawl_findings.append({
            "source": "CRAWL",
            "issue": str(f.get("issue_type") or f.get("issue") or f.get("type") or "Technical Issue").strip(),
            "severity": str(f.get("severity") or "MEDIUM").upper(),
            "url": str(f.get("url") or f.get("page_url") or "").strip(),
            "detail": str(f.get("recommendation") or f.get("description") or f.get("details") or "").strip(),
        })

    idx_res = a_uc.analyze_indexability(slug)
    indexability_issues: List[Dict[str, Any]] = []
    for item in (idx_res.get("issues") or [])[:max_items]:
        if not isinstance(item, dict):
            continue
        indexability_issues.append({
            "source": "INDEXABILITY",
            "issue": str(item.get("reason") or item.get("issue") or "Indexability Issue").strip(),
            "severity": str(item.get("severity") or "HIGH").upper(),
            "url": str(item.get("url") or "").strip(),
            "detail": str(item.get("details") or item.get("reason") or "").strip(),
        })

    mappings = m_repo.list_mappings(slug)
    cann_warnings = KeywordMapper.detect_cannibalization(mappings)
    cannibalization_issues: List[Dict[str, Any]] = []
    for cw in cann_warnings[:max_items]:
        kw = str(cw.get("keyword") or cw.get("primary_keyword") or "").strip()
        urls = [str(u) for u in (cw.get("urls") or cw.get("conflicting_urls") or []) if u]
        cannibalization_issues.append({
            "source": "CANNIBALIZATION",
            "keyword": kw,
            "urls": urls[:5],
            "detail": f"{len(urls)} conflicting URLs competing for keyword '{kw}'",
        })

    return {
        "status": "SUCCESS",
        "tenant_slug": slug,
        "data_provenance": "FIELD_OBSERVED",
        "read_only": True,
        "auto_created_tasks": 0,
        "task_generation_disabled": True,
        "summary": {
            "crawl_findings_count": len(crawl_findings),
            "indexability_issues_count": len(indexability_issues),
            "cannibalization_issues_count": len(cannibalization_issues),
            "total_findings": len(crawl_findings) + len(indexability_issues) + len(cannibalization_issues),
        },
        "crawl_findings": crawl_findings,
        "indexability_issues": indexability_issues,
        "cannibalization_issues": cannibalization_issues,
    }


@router.get("/api/v1/projects/{tenant_slug}/tasks/{task_id}")
def get_task_detail(tenant_slug: str, task_id: str):
    """Return full task record + change_history timeline for a single task."""
    slug = tenant_slug.lower().strip()
    repo = TaskRepository(tenant_slug=slug)
    task = repo.get_task(task_id, slug)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found for tenant '{slug}'.")

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    task["is_overdue"] = _is_overdue(task, today_str)

    history: List[Dict[str, Any]] = []
    try:
        ch_repo = ChangeHistoryRepository(tenant_slug=slug)
        all_events = ch_repo.list_events(tenant_slug=slug, limit=200)
        history = [
            e for e in all_events
            if e.get("object_id") == task_id or e.get("related_task_id") == task_id
        ][:50]
    except Exception:
        pass

    return {
        "status": "SUCCESS",
        "tenant_slug": slug,
        "data_provenance": "FIRST_PARTY_MEASURED",
        "task": task,
        "history": history,
        "valid_next_statuses": sorted(
            s.value for s in TaskEngine.VALID_TRANSITIONS.get(TaskStatus(task["status"].upper()), set())
        ) if task.get("status", "").upper() in CANONICAL_STATUSES else CANONICAL_STATUSES,
    }


@router.post("/api/v1/projects/{tenant_slug}/tasks")
def create_task(tenant_slug: str, req: CreateTaskRequest):
    """Create a new SEO task through `ManagementUseCases.create_seo_task`."""
    slug = tenant_slug.lower().strip()
    m_uc = ManagementUseCases()
    proj_id = _resolve_project_id(slug, req.project_id)

    res = m_uc.create_seo_task(
        tenant_slug=slug,
        project_id=proj_id,
        title=req.title.strip(),
        category=req.category.strip(),
        description=req.description.strip(),
        priority=req.priority.upper().strip(),
        impact=req.impact,
        effort=req.effort,
        confidence=req.confidence,
        urgency=req.urgency,
        owner=req.owner.strip() or "UNASSIGNED",
        due_date=req.due_date.strip() if req.due_date else None,
        dependencies=req.dependencies,
        related_keywords=req.related_keywords,
        related_urls=req.related_urls,
        source_finding=req.source_finding.strip(),
        approval_required=req.approval_required,
        artifact_refs=req.artifact_refs,
        actor=req.actor,
    )
    return {
        "status": "SUCCESS",
        "tenant_slug": slug,
        "data_provenance": "FIRST_PARTY_MEASURED",
        "task": res.get("task"),
    }


@router.patch("/api/v1/projects/{tenant_slug}/tasks/{task_id}")
def update_task(tenant_slug: str, task_id: str, req: UpdateTaskRequest):
    """Update a task's fields or transition its status through `ManagementUseCases` + `TaskEngine`."""
    slug = tenant_slug.lower().strip()
    repo = TaskRepository(tenant_slug=slug)
    existing = repo.get_task(task_id, slug)
    if not existing:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found for tenant '{slug}'.")

    updates: Dict[str, Any] = {}
    payload = req.model_dump(exclude_unset=True)
    actor = str(payload.pop("actor", "HUMAN_OPERATOR_WEB_UI"))
    force_status = bool(payload.pop("force_status", False))

    for k, v in payload.items():
        if k == "status" and v is not None:
            st_up = str(v).upper().strip()
            if st_up not in CANONICAL_STATUSES:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid status '{st_up}'. Allowed: {', '.join(CANONICAL_STATUSES)}",
                )
            updates["status"] = st_up
        elif k == "priority" and v is not None:
            updates["priority"] = str(v).upper().strip()
        else:
            updates[k] = v

    if not updates:
        return {"status": "SUCCESS", "tenant_slug": slug, "task": existing}

    m_uc = ManagementUseCases()
    if "status" in updates and force_status:
        # User-initiated explicit status change (e.g., Kanban drag/drop across columns)
        old_val = {k: existing.get(k) for k in updates.keys()}
        updated = repo.update_task(task_id, slug, **updates)
        try:
            ChangeHistoryRepository(tenant_slug=slug).record_event(
                tenant_slug=slug,
                project_id=existing["project_id"],
                event_type="TASK_UPDATED",
                object_type="TASK",
                object_id=task_id,
                actor=actor,
                previous_value=old_val,
                new_value=updates,
                source="WEB_UI",
                related_task_id=task_id,
            )
        except Exception:
            pass
        return {
            "status": "SUCCESS",
            "tenant_slug": slug,
            "data_provenance": "FIRST_PARTY_MEASURED",
            "task": updated,
        }

    res = m_uc.update_seo_task(task_id=task_id, tenant_slug=slug, actor=actor, **updates)
    if res.get("status") == "NOT_FOUND":
        raise HTTPException(status_code=404, detail=res.get("message"))
    if res.get("status") == "INVALID_TRANSITION":
        raise HTTPException(status_code=400, detail=res.get("message"))

    return {
        "status": "SUCCESS",
        "tenant_slug": slug,
        "data_provenance": "FIRST_PARTY_MEASURED",
        "task": res.get("task"),
    }


@router.post("/api/v1/projects/{tenant_slug}/tasks/bulk")
def bulk_update_tasks(tenant_slug: str, req: BulkUpdateTasksRequest):
    """Apply explicit user-selected bulk changes to a chosen subset of task IDs."""
    slug = tenant_slug.lower().strip()
    repo = TaskRepository(tenant_slug=slug)
    ch_repo = ChangeHistoryRepository(tenant_slug=slug)

    updates: Dict[str, Any] = {}
    if req.status:
        st_up = req.status.upper().strip()
        if st_up not in CANONICAL_STATUSES:
            raise HTTPException(status_code=400, detail=f"Invalid status '{st_up}'.")
        updates["status"] = st_up
    if req.owner is not None and req.owner != "":
        updates["owner"] = req.owner.strip()
    if req.priority:
        updates["priority"] = req.priority.upper().strip()
    if req.due_date is not None:
        updates["due_date"] = req.due_date.strip() or None

    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided for bulk update.")

    updated_ids: List[str] = []
    missing_ids: List[str] = []
    for tid in req.task_ids:
        existing = repo.get_task(tid, slug)
        if not existing:
            missing_ids.append(tid)
            continue
        old_vals = {k: existing.get(k) for k in updates.keys()}
        repo.update_task(tid, slug, **updates)
        updated_ids.append(tid)
        try:
            ch_repo.record_event(
                tenant_slug=slug,
                project_id=existing["project_id"],
                event_type="TASK_BULK_UPDATED",
                object_type="TASK",
                object_id=tid,
                actor=req.actor,
                previous_value=old_vals,
                new_value=updates,
                source="WEB_UI_BULK",
                related_task_id=tid,
            )
        except Exception:
            pass

    return {
        "status": "SUCCESS",
        "tenant_slug": slug,
        "updated_count": len(updated_ids),
        "updated_ids": updated_ids,
        "missing_ids": missing_ids,
    }


@router.get("/api/v1/tasks/all-clients")
def get_all_clients_overview(include_fixtures: bool = Query(False)):
    """
    Multi-client executive SEO management view using `ManagementUseCases.get_management_overview()`,
    enriched with per-status task breakdowns, top priority tasks, active anomalies, and latest changes.
    """
    m_uc = ManagementUseCases()
    overview = m_uc.get_management_overview()
    raw_tenants = overview.get("tenants") or []

    filtered: List[Dict[str, Any]] = []
    for t in raw_tenants:
        slug = str(t.get("tenant_slug") or "")
        if not include_fixtures and (
            slug in NON_PRODUCTION_SLUGS
            or slug.startswith(("temp_", "test_", "mock_", "demo_"))
        ):
            continue

        t_repo = TaskRepository(tenant_slug=slug)
        counts = t_repo.count_tasks_by_status(slug)
        total_t = sum(counts.values())
        top_tasks = t_repo.list_tasks(slug, limit=5, sort_by="score", sort_dir="desc")
        overdue = t_repo.get_overdue_tasks(slug)

        anom_repo = AnomalyRepository(tenant_slug=slug)
        anomalies = [
            a for a in anom_repo.list_anomalies(tenant_slug=slug)
            if str(a.get("status") or "").upper() in ("NEW", "DETECTED", "OPEN")
        ]

        ch_repo = ChangeHistoryRepository(tenant_slug=slug)
        recent_changes = ch_repo.list_events(tenant_slug=slug, limit=5)

        entry = dict(t)
        entry["total_tasks"] = total_t
        entry["status_counts"] = counts
        entry["backlog_count"] = counts.get("BACKLOG", 0)
        entry["in_progress_count"] = counts.get("IN_PROGRESS", 0)
        entry["in_review_count"] = counts.get("IN_REVIEW", 0)
        entry["completed_count"] = counts.get("COMPLETED", 0)
        entry["blocked_count"] = counts.get("BLOCKED", 0)
        entry["overdue_tasks"] = len(overdue)
        entry["active_anomalies_count"] = len(anomalies)
        entry["top_priority_tasks"] = [
            {
                "task_id": x["task_id"],
                "title": x["title"],
                "priority": x["priority"],
                "score": x["score"],
                "status": x["status"],
                "due_date": x.get("due_date"),
            }
            for x in top_tasks[:3]
        ]
        entry["recent_changes_count"] = len(recent_changes)
        filtered.append(entry)

    return {
        "status": "SUCCESS",
        "data_provenance": "FIRST_PARTY_MEASURED",
        "total_clients": len(filtered),
        "total_tasks_all_clients": sum(c["total_tasks"] for c in filtered),
        "total_in_progress": sum(c["in_progress_count"] for c in filtered),
        "total_completed": sum(c["completed_count"] for c in filtered),
        "total_overdue": sum(c["overdue_tasks"] for c in filtered),
        "total_anomalies": sum(c["active_anomalies_count"] for c in filtered),
        "clients": filtered,
    }
