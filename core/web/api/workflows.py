"""
SerpTect — Web UI Workflows & DAG Stages API
Exposes DAG execution runs, stage checkpoints, selective reruns, and status tracking.
"""

import json
from pathlib import Path
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from core.db.repository import WorkflowRepository, AuditRepository, TaskRepository

router = APIRouter(prefix="/api/v1/projects/{tenant_slug}/workflows", tags=["Workflows"])


class RetryStageRequest(BaseModel):
    stage_id: str = Field(..., description="ID of stage to retry (e.g. WF-04, WF-08)")


DAG_STANDARD_STAGES = [
    {
        "stage_id": "WF-01",
        "name": "Project Onboarding & Intake",
        "description": "Configure domain, brand profile, business model, GSC property, and directory workspace",
        "dependencies": []
    },
    {
        "stage_id": "WF-04",
        "name": "Technical Crawl & Link Graph Analysis",
        "description": "Crawl via SafeLiveCrawler, extract status codes, evaluate PageRank, and detect Soft 404s",
        "dependencies": ["WF-01"]
    },
    {
        "stage_id": "WF-08",
        "name": "Seed Expansion, Clustering & Mapping",
        "description": "Expand keywords via KeyBERT/Suggest, cluster topics, and map targets to landing pages",
        "dependencies": ["WF-01"]
    },
    {
        "stage_id": "WF-11",
        "name": "Content Strategy & Competitor Briefs",
        "description": "Extract top competitor headings via Trafilatura and required keyphrases via BM25s",
        "dependencies": ["WF-08"]
    },
    {
        "stage_id": "WF-18",
        "name": "SEO QA Verification & Deliverable Reports",
        "description": "Run 5-gate QA audit, cannibalization checks, and generate final Markdown/HTML reports",
        "dependencies": ["WF-04", "WF-11"]
    }
]


@router.get("")
def get_workflow_overview(tenant_slug: str):
    """
    Returns the DAG pipeline stages and recent execution runs for the tenant.
    """
    wf_repo = WorkflowRepository()
    audit_repo = AuditRepository()

    # Load from projects_registry.json
    registry_file = Path.cwd() / "data" / "projects_registry.json"
    tenant_reg = {}
    if registry_file.exists():
        try:
            with open(registry_file, encoding="utf-8") as f:
                data = json.load(f)
                tenant_reg = data.get(tenant_slug, {})
        except Exception:
            pass

    completed_stages = set(tenant_reg.get("completed_workflows", []))

    # Enrich DAG stages with live status
    enriched_stages = []
    for s in DAG_STANDARD_STAGES:
        sid = s["stage_id"]
        is_completed = sid in completed_stages
        status = "COMPLETED" if is_completed else "PENDING"
        if tenant_reg.get("current_stage") == "ONBOARDING" and sid == "WF-01":
            status = "COMPLETED"

        enriched_stages.append({
            "stage_id": sid,
            "name": s["name"],
            "description": s["description"],
            "dependencies": s["dependencies"],
            "status": status,
            "can_retry": True
        })

    # Recent workflow runs from DB
    runs = []
    with wf_repo._conn(tenant_slug.lower().strip()) as conn:
        cur = conn.execute(
            "SELECT * FROM workflow_runs WHERE tenant_slug = ? ORDER BY id DESC LIMIT 10",
            (tenant_slug.lower().strip(),)
        )
        for r in cur.fetchall():
            d = dict(r)
            d["summary"] = json.loads(d.get("summary_json") or "{}")
            runs.append(d)

    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "data_provenance": "FIRST_PARTY_MEASURED",
        "current_stage": tenant_reg.get("current_stage", "UNKNOWN"),
        "dag_stages": enriched_stages,
        "recent_runs": runs
    }


@router.post("/retry-stage")
def retry_workflow_stage(tenant_slug: str, req: RetryStageRequest):
    """
    Executes selective DAG stage re-execution through `WorkflowUseCases.run_selective_stage`.
    Reports honest execution outcome (never pretends a stage ran if it failed).
    """
    from core.application import WorkflowUseCases

    audit_repo = AuditRepository()
    valid_stages = {s["stage_id"] for s in DAG_STANDARD_STAGES}
    if req.stage_id not in valid_stages:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid stage '{req.stage_id}'. Valid stages: {', '.join(sorted(valid_stages))}",
        )

    try:
        wf_uc = WorkflowUseCases()
        res = wf_uc.run_selective_stage(client_slug=tenant_slug.lower().strip(), stage_id=req.stage_id, force=True)
        audit_repo.log(
            tenant_slug=tenant_slug,
            actor="HUMAN_OPERATOR_WEB_UI",
            action=f"RETRY_WORKFLOW_STAGE_{req.stage_id}",
            status="SUCCESS" if res.get("status") == "SUCCESS" else "FAILED",
            details={"stage_id": req.stage_id, "result_status": res.get("status")},
        )
        return {
            "status": res.get("status", "SUCCESS"),
            "tenant_slug": tenant_slug,
            "stage_id": req.stage_id,
            "executed_real_engine": True,
            "result": res,
            "message": f"Stage '{req.stage_id}' executed via WorkflowUseCases.",
        }
    except Exception as e:
        audit_repo.log(
            tenant_slug=tenant_slug,
            actor="HUMAN_OPERATOR_WEB_UI",
            action=f"RETRY_WORKFLOW_STAGE_{req.stage_id}",
            status="FAILED",
            details={"stage_id": req.stage_id, "error": str(e)},
        )
        return {
            "status": "FAILED",
            "tenant_slug": tenant_slug,
            "stage_id": req.stage_id,
            "executed_real_engine": True,
            "error": str(e),
            "message": f"Execution of stage '{req.stage_id}' failed: {e}",
        }


@router.get("/workboard")
def get_workboard(
    tenant_slug: str,
    page: int = 1,
    page_size: int = 50,
    category: Optional[str] = None,
    priority: Optional[str] = None,
    owner: Optional[str] = None,
    search: Optional[str] = None,
    overdue_only: bool = False,
):
    """
    Returns visual Kanban workboard aligned with canonical `TaskStatus` State Machine:
    BACKLOG, READY, IN_PROGRESS, IN_REVIEW, BLOCKED, COMPLETED, CANCELLED.
    Returns true SQL total counts (never silently truncated to 100) + paginated card slice.
    """
    import math
    from datetime import datetime, timezone

    slug = tenant_slug.lower().strip()
    task_repo = TaskRepository(tenant_slug=slug)
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    status_counts = task_repo.count_tasks_by_status(slug)
    total_tasks = sum(status_counts.values())
    overdue_tasks = task_repo.get_overdue_tasks(slug)
    facets = task_repo.list_distinct_facets(slug)

    eff_page = max(1, int(page))
    eff_size = max(1, min(200, int(page_size)))
    offset = (eff_page - 1) * eff_size

    filtered_total = task_repo.count_tasks(
        tenant_slug=slug,
        category=category,
        priority=priority,
        owner=owner,
        search=search,
        overdue_only=overdue_only,
    )
    page_tasks = task_repo.list_tasks(
        tenant_slug=slug,
        category=category,
        priority=priority,
        owner=owner,
        search=search,
        overdue_only=overdue_only,
        limit=eff_size,
        offset=offset,
    )

    kanban: Dict[str, List[Dict[str, Any]]] = {
        "backlog": [],
        "ready": [],
        "in_progress": [],
        "in_review": [],
        "review_required": [],  # Backwards-compatible alias mirroring in_review
        "blocked": [],
        "completed": [],
        "cancelled": [],
    }
    for t in page_tasks:
        st = (t.get("status") or "BACKLOG").upper()
        due = str(t.get("due_date") or "").strip()
        t["is_overdue"] = bool(due and st not in ("COMPLETED", "CANCELLED") and due < today_str)
        if st in ("COMPLETED", "DONE"):
            kanban["completed"].append(t)
        elif st == "IN_PROGRESS":
            kanban["in_progress"].append(t)
        elif st in ("IN_REVIEW", "REVIEW_REQUIRED"):
            kanban["in_review"].append(t)
            kanban["review_required"].append(t)
        elif st == "READY":
            kanban["ready"].append(t)
        elif st == "BLOCKED":
            kanban["blocked"].append(t)
        elif st == "CANCELLED":
            kanban["cancelled"].append(t)
        else:
            kanban["backlog"].append(t)

    completed_count = int(status_counts.get("COMPLETED", 0))
    pct = round((completed_count / total_tasks * 100), 1) if total_tasks > 0 else 0.0

    return {
        "status": "SUCCESS",
        "tenant_slug": slug,
        "data_provenance": "FIRST_PARTY_MEASURED",
        "total_tasks": total_tasks,
        "filtered_count": filtered_total,
        "page": eff_page,
        "page_size": eff_size,
        "total_pages": max(1, math.ceil(filtered_total / eff_size)),
        "completion_percentage": pct,
        "overdue_count": len(overdue_tasks),
        "facets": facets,
        "kanban": kanban,
        "status_counts": status_counts,
        "summary": {
            "backlog_count": status_counts.get("BACKLOG", 0),
            "ready_count": status_counts.get("READY", 0),
            "in_progress_count": status_counts.get("IN_PROGRESS", 0),
            "in_review_count": status_counts.get("IN_REVIEW", 0),
            "review_required_count": status_counts.get("IN_REVIEW", 0),
            "blocked_count": status_counts.get("BLOCKED", 0),
            "completed_count": completed_count,
            "cancelled_count": status_counts.get("CANCELLED", 0),
            "overdue_count": len(overdue_tasks),
        },
    }

