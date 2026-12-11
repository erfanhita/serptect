"""
Security & Human Approval Use Cases
"""

import secrets
from pathlib import Path
from typing import Dict, Any, List, Optional
from core.db.repository import ApprovalRepository, AuditRepository


class ApprovalUseCases:
    SENSITIVE_ACTIONS = {
        "PUBLISH_CONTENT",
        "DESTRUCTIVE_DELETE",
        "LIVE_MUTATION",
        "FINANCIAL_EXPENSE",
        "MODIFY_CREDENTIALS"
    }

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.approval_repo = ApprovalRepository(workspace_root=self.workspace_root)
        self.audit_repo = AuditRepository(workspace_root=self.workspace_root)

    def request_approval(self, tenant_slug: str, action_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        token = f"appr_{secrets.token_hex(8)}"
        self.approval_repo.create_request(
            token=token,
            tenant_slug=tenant_slug,
            action_type=action_type,
            payload=payload
        )
        self.audit_repo.log(tenant_slug, "APPLICATION", "REQUEST_APPROVAL", "PENDING", {
            "token": token,
            "action_type": action_type
        })
        return {
            "status": "APPROVAL_REQUIRED",
            "approval_token": token,
            "action_type": action_type,
            "tenant_slug": tenant_slug,
            "message": f"Action '{action_type}' is sensitive and requires explicit human operator approval."
        }

    def get_pending_approvals(self, tenant_slug: Optional[str] = None) -> List[Dict[str, Any]]:
        return self.approval_repo.list_pending(tenant_slug)

    def decide_approval(self, approval_token: str, decision: str, decided_by: str = "HUMAN_OPERATOR") -> Dict[str, Any]:
        success = self.approval_repo.decide(approval_token, decision, decided_by)
        record = self.approval_repo.get(approval_token)
        slug = record["tenant_slug"] if record else "system"
        self.audit_repo.log(slug, decided_by, "DECIDE_APPROVAL", decision.upper(), {
            "token": approval_token,
            "success": success
        })
        return {
            "status": "DECIDED" if success else "INVALID_OR_ALREADY_DECIDED",
            "approval_token": approval_token,
            "decision": decision.upper(),
            "success": success
        }

    def get_audit_history(self, tenant_slug: Optional[str] = None, limit: int = 50) -> Dict[str, Any]:
        logs = self.audit_repo.get_history(tenant_slug, limit)
        return {
            "status": "SUCCESS",
            "tenant_slug": tenant_slug or "ALL",
            "logs_count": len(logs),
            "logs": logs
        }
