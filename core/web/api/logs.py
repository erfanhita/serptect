"""
SerpTect — Web UI Activity, Audit & Communications API
Handles change history, system audit trail, and client communication records.
"""

from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel, Field
from core.application import ManagementUseCases
from core.db.repository import AuditRepository, ChangeHistoryRepository, ClientCommunicationRepository

router = APIRouter(prefix="/api/v1/logs", tags=["Logs & Activity"])


class LogCommunicationRequest(BaseModel):
    tenant_slug: str = Field(..., description="Target tenant slug")
    project_id: Optional[str] = Field(None, description="Project ID (default: prj_{slug}_001)")
    communication_type: str = Field(..., description="MEETING, PHONE_CALL, EMAIL, TELEGRAM, FEEDBACK")
    subject: str = Field(..., description="Brief topic of communication")
    summary: str = Field(..., description="Detailed summary of discussion")
    customer_request: Optional[str] = Field("", description="Client requests or feedback")
    decision: Optional[str] = Field("", description="Agreed decision or alignment")
    follow_up_task_id: Optional[str] = Field(None, description="Linked task ID")
    due_date: Optional[str] = Field(None, description="Action follow up due date (YYYY-MM-DD)")


@router.get("/changes")
def get_change_history(tenant_slug: str, limit: int = Query(50, ge=1, le=200)):
    """Returns change history and object mutations for a tenant."""
    ch_repo = ChangeHistoryRepository(tenant_slug=tenant_slug)
    events = ch_repo.list_events(tenant_slug=tenant_slug, limit=limit)
    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "data_provenance": "FIRST_PARTY_MEASURED",
        "total": len(events),
        "changes": events
    }


@router.get("/audit")
def get_system_audit_trail(tenant_slug: Optional[str] = Query(None), limit: int = Query(100, ge=1, le=500)):
    """Returns system-wide or tenant-scoped audit trail."""
    audit_repo = AuditRepository()
    logs = audit_repo.get_history(tenant_slug=tenant_slug, limit=limit)
    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "data_provenance": "FIRST_PARTY_MEASURED",
        "total": len(logs),
        "logs": logs
    }


@router.get("/communications")
def get_client_communications(tenant_slug: str):
    """Returns client meetings, call notes, and feedback logs."""
    m_uc = ManagementUseCases()
    res = m_uc.get_client_communications(tenant_slug=tenant_slug)
    return res


@router.post("/communications")
def log_new_communication(req: LogCommunicationRequest):
    """Registers a new client communication event."""
    m_uc = ManagementUseCases()
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    resolved_proj = req.project_id or f"prj_{req.tenant_slug}_001"

    res = m_uc.log_client_communication(
        tenant_slug=req.tenant_slug,
        project_id=resolved_proj,
        date=today_str,
        communication_type=req.communication_type,
        subject=req.subject,
        summary=req.summary,
        customer_request=req.customer_request or "",
        decision=req.decision or "",
        follow_up_task_id=req.follow_up_task_id,
        due_date=req.due_date,
        actor="HUMAN_OPERATOR_WEB_UI"
    )

    return res

