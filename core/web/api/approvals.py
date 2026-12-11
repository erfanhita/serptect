"""
SerpTect — Web UI Human Approvals & Review Center API
Exposes the approval queue for sensitive actions and human-in-the-loop review of AI deliverables.
Records decisions and feedback into SQLite and tenants/<slug>/knowledge/feedback_log.json for Antigravity.
"""

import json
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel, Field
from core.application import ApprovalUseCases
from core.db.repository import ApprovalRepository, TaskRepository, AuditRepository
from core.operator.feedback_log import FeedbackTracker, FeedbackEntry

router = APIRouter(prefix="/api/v1/approvals", tags=["Approvals & Review Center"])


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(..., description="Decision choice: APPROVED, REJECTED, or REVISE_REQUESTED")
    decided_by: Optional[str] = Field("HUMAN_OPERATOR_WEB_UI", description="Operator identifier")
    feedback_notes: Optional[str] = Field(None, description="Detailed operator feedback, rationale or revision instructions")
    target_item_id: Optional[str] = Field(None, description="Specific item or deliverable identifier")


class ItemReviewRequest(BaseModel):
    item_id: str = Field(..., description="Unique item identifier (e.g. appr_xxx, task_xxx, or deliverable id)")
    tenant_slug: str = Field(..., description="Target tenant slug")
    decision: str = Field(..., description="Decision: APPROVED, REJECTED, or REVISE_REQUESTED")
    item_type: Optional[str] = Field("DELIVERABLE_ITEM", description="Type of item reviewed (MAPPING, LANDING, CONTENT_BRIEF, TASK, SYSTEM)")
    item_title: Optional[str] = Field("", description="Human-readable title or description of item")
    feedback_notes: Optional[str] = Field("", description="Feedback, revision notes or rejection rationale")
    decided_by: Optional[str] = Field("HUMAN_OPERATOR_WEB_UI", description="Operator identifier")


@router.get("")
def list_approvals(
    tenant_slug: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200)
):
    """Lists sensitive action approval requests across all tenants or filtered."""
    appr_repo = ApprovalRepository()

    query = "SELECT * FROM approvals"
    clauses = []
    params: List[Any] = []

    if tenant_slug:
        clauses.append("tenant_slug = ?")
        params.append(tenant_slug.lower().strip())
    if status:
        clauses.append("status = ?")
        params.append(status.upper().strip())

    if clauses:
        query += " WHERE " + " AND ".join(clauses)

    query += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    results = []
    with appr_repo._conn() as conn:
        cur = conn.execute(query, tuple(params))
        for r in cur.fetchall():
            d = dict(r)
            d["payload"] = json.loads(d.get("payload_json") or "{}")
            results.append(d)

    return {
        "status": "SUCCESS",
        "data_provenance": "FIRST_PARTY_MEASURED",
        "total": len(results),
        "approvals": results
    }


@router.get("/review-center")
def get_review_center(tenant_slug: str = Query(...)):
    """
    Returns unified Review Center data:
    1. System approvals requiring human consent
    2. Deliverable tasks requiring review or revision
    3. Persistent conversational feedback history from feedback_log.json
    """
    slug = tenant_slug.lower().strip()
    appr_repo = ApprovalRepository()
    task_repo = TaskRepository(tenant_slug=slug)
    tracker = FeedbackTracker(client_slug=slug)

    # 1. Pending System Approvals
    pending_approvals = []
    with appr_repo._conn() as conn:
        cur = conn.execute(
            "SELECT * FROM approvals WHERE tenant_slug = ? AND status = 'PENDING' ORDER BY id DESC LIMIT 50",
            (slug,)
        )
        for r in cur.fetchall():
            d = dict(r)
            d["payload"] = json.loads(d.get("payload_json") or "{}")
            pending_approvals.append(d)

    # 2. Tasks requiring review or revision
    pending_tasks = task_repo.list_tasks(tenant_slug=slug, status="REVIEW_REQUIRED")
    revise_tasks = task_repo.list_tasks(tenant_slug=slug, status="REVISE_REQUESTED")

    # 3. Format items ready for granular review
    review_items = []
    for app in pending_approvals:
        review_items.append({
            "id": app["approval_token"],
            "item_type": "SYSTEM_ACTION",
            "category": app.get("action_type", "SECURITY"),
            "title": f"Authorization Request: {app.get('action_type')}",
            "summary": app.get("payload", {}).get("reason", "Requires explicit human operator approval"),
            "status": "PENDING",
            "confidence": 1.0,
            "created_at": app.get("requested_at"),
            "payload": app.get("payload", {})
        })

    # Gather already decided item IDs from feedback history
    decided_ids = set()
    for e in tracker.entries:
        for art in e.affected_artifacts:
            decided_ids.add(art)
    for r in tracker.rejected_recommendations:
        if isinstance(r, dict) and r.get("item_id"):
            decided_ids.add(r["item_id"])

    for t in pending_tasks:
        if t["task_id"] not in decided_ids:
            review_items.append({
                "id": t["task_id"],
                "item_type": "DELIVERABLE_TASK",
                "category": t.get("category", "SEO"),
                "title": t.get("title", ""),
                "summary": t.get("description", ""),
                "status": "REVIEW_REQUIRED",
                "confidence": 0.9,
                "created_at": t.get("created_at"),
                "payload": t.get("metadata", {})
            })

    for t in revise_tasks:
        review_items.append({
            "id": t["task_id"],
            "item_type": "REVISION_IN_PROGRESS",
            "category": t.get("category", "SEO"),
            "title": f"[Revising]: {t.get('title', '')}",
            "summary": t.get("description", ""),
            "status": "REVISE_REQUESTED",
            "confidence": 0.85,
            "created_at": t.get("created_at"),
            "payload": t.get("metadata", {})
        })

    # If no pending tasks in review, surface candidate tasks requiring operator decision
    if not review_items:
        all_tasks = task_repo.list_tasks(tenant_slug=slug)
        for t in all_tasks:
            if t["task_id"] not in decided_ids and t.get("status") in ("BACKLOG", "READY", "REVIEW_REQUIRED"):
                review_items.append({
                    "id": t["task_id"],
                    "item_type": "DELIVERABLE_TASK",
                    "category": t.get("category", "SEO"),
                    "title": t.get("title", ""),
                    "summary": t.get("description", ""),
                    "status": "PENDING_DECISION",
                    "confidence": 0.92,
                    "created_at": t.get("created_at"),
                    "payload": t.get("metadata", {})
                })

    # Recent Feedback History
    feedback_history = [e.to_dict() for e in reversed(tracker.entries[-20:])]
    rejections = tracker.rejected_recommendations[-20:]

    return {
        "status": "SUCCESS",
        "tenant_slug": slug,
        "data_provenance": "FIRST_PARTY_MEASURED",
        "pending_count": len(review_items),
        "review_items": review_items,
        "feedback_history": feedback_history,
        "rejected_recommendations": rejections
    }


@router.post("/{token}/decide")
def decide_approval(token: str, req: ApprovalDecisionRequest):
    """
    Executes a human operator decision (APPROVED / REJECTED / REVISE_REQUESTED).
    Updates SQLite approvals, registers feedback in FeedbackTracker for Antigravity, and logs audit.
    """
    clean_decision = req.decision.upper().strip()
    if clean_decision not in ["APPROVED", "REJECTED", "REVISE_REQUESTED"]:
        raise HTTPException(status_code=400, detail="Decision must be 'APPROVED', 'REJECTED', or 'REVISE_REQUESTED'.")

    appr_repo = ApprovalRepository()
    record = appr_repo.get(token)
    if not record:
        raise HTTPException(status_code=404, detail=f"Request with token '{token}' not found.")

    slug = record["tenant_slug"]

    # 1. Update SQLite approval record
    now = record.get("requested_at")
    with appr_repo._conn() as conn:
        payload = json.loads(record.get("payload_json") or "{}")
        if req.feedback_notes:
            payload["operator_feedback"] = req.feedback_notes
        conn.execute(
            """
            UPDATE approvals
            SET status = ?, decided_at = datetime('now'), decided_by = ?, payload_json = ?
            WHERE approval_token = ?
            """,
            (clean_decision, req.decided_by or "HUMAN_OPERATOR_WEB_UI", json.dumps(payload, ensure_ascii=False), token)
        )

    # 2. Record feedback for Antigravity's cognitive loop
    tracker = FeedbackTracker(client_slug=slug)
    tracker.log(FeedbackEntry(
        user_feedback=req.feedback_notes or f"Decision {clean_decision} on {token}",
        action_taken=f"Operator set approval {token} to {clean_decision}",
        affected_artifacts=[token],
        decision=clean_decision,
        rationale=req.feedback_notes or ""
    ))

    if clean_decision == "REJECTED":
        tracker.record_rejection(
            recommendation_text=f"Approval action {record.get('action_type')} ({token})",
            reason=req.feedback_notes or "Rejected by human operator"
        )

    # 3. Audit trail
    audit_repo = AuditRepository()
    audit_repo.log(slug, req.decided_by or "HUMAN_OPERATOR_WEB_UI", "DECIDE_APPROVAL", clean_decision, {
        "token": token,
        "action_type": record.get("action_type"),
        "feedback_notes": req.feedback_notes
    })

    return {
        "status": "SUCCESS",
        "approval_token": token,
        "decision": clean_decision,
        "message": f"Item '{token}' updated to '{clean_decision}' and recorded in the decision audit log."
    }


@router.post("/item-review")
def review_deliverable_item(req: ItemReviewRequest):
    """
    Submits an item-by-item human review decision (APPROVE / REJECT / REVISE) on any deliverable item.
    Synchronizes with TaskRepository and FeedbackTracker.
    """
    clean_decision = req.decision.upper().strip()
    if clean_decision not in ["APPROVED", "REJECTED", "REVISE_REQUESTED"]:
        raise HTTPException(status_code=400, detail="Decision must be 'APPROVED', 'REJECTED', or 'REVISE_REQUESTED'.")

    slug = req.tenant_slug.lower().strip()
    task_repo = TaskRepository(tenant_slug=slug)
    tracker = FeedbackTracker(client_slug=slug)

    # Check if this item is a task in TaskRepository
    task = task_repo.get_task(req.item_id, slug)
    if task:
        new_task_status = "COMPLETED" if clean_decision == "APPROVED" else ("BLOCKED" if clean_decision == "REJECTED" else "REVISE_REQUESTED")
        task_repo.update_task_status(req.item_id, slug, new_task_status, notes=req.feedback_notes)

    # Persist in Antigravity FeedbackTracker
    tracker.log(FeedbackEntry(
        user_feedback=req.feedback_notes or f"Decision {clean_decision} on item {req.item_id}",
        action_taken=f"Review decision {clean_decision} recorded for {req.item_id}",
        affected_artifacts=[req.item_id],
        decision=clean_decision,
        rationale=req.feedback_notes or ""
    ))

    if clean_decision == "REJECTED":
        tracker.record_rejection(
            recommendation_text=f"{req.item_title or req.item_id} ({req.item_type})",
            reason=req.feedback_notes or "Rejected by SEO operator"
        )

    # Log in audit repository
    audit_repo = AuditRepository()
    audit_repo.log(slug, req.decided_by or "HUMAN_OPERATOR_WEB_UI", "ITEM_REVIEW", clean_decision, {
        "item_id": req.item_id,
        "item_type": req.item_type,
        "decision": clean_decision,
        "feedback_notes": req.feedback_notes
    })

    return {
        "status": "SUCCESS",
        "item_id": req.item_id,
        "decision": clean_decision,
        "message": f"Feedback for item '{req.item_id}' recorded and added to the decision review loop."
    }
