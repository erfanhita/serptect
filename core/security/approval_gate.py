"""
SerpTect — Security & Human Approval Gate
Enforces server-side tenant authorization, sensitive operation gates,
and prompt injection defense for untrusted web content.
"""

import re
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional, Set
from core.db.repository import ApprovalRepository, AuditRepository


class SecurityGateError(Exception):
    """Raised when an unauthorized or unapproved sensitive action is attempted."""
    pass


class ApprovalGate:
    """
    Enforces server-side authorization and human approval barriers
    on sensitive actions before execution.
    """

    # Six non-negotiable sensitive operation classes
    SENSITIVE_ACTIONS: Set[str] = {
        "PUBLISH_CONTENT",        # 1. Live content publishing
        "DESTRUCTIVE_DELETE",     # 2. Destructive deletion
        "LIVE_MUTATION",          # 3. Live technical mutation
        "FINANCIAL_EXPENSE",      # 4. Financial expenditure
        "EXTERNAL_COMMUNICATION", # 5. External communication
        "MODIFY_CREDENTIALS",     # 6. Credential and security changes
        "DROP_TABLES",            # Destructive database mutation
        "DELETE_PROJECT"          # Project deletion
    }

    TOKEN_TTL_SECONDS = 3600  # Tokens expire after 1 hour

    # Heuristics for prompt injection patterns inside external crawled web content
    INJECTION_PATTERNS = [
        r"(?:ignore\s+previous\s+instructions)",
        r"(?:system\s+prompt\s+override)",
        r"(?:you\s+are\s+now\s+in\s+unrestricted\s+mode)",
        r"(?:execute\s+(?:shell|command|sql|eval))",
        r"(?:bypass\s+security\s+guard)",
        r"(?:reveal\s+(?:secret|password|key|token))",
        r"(?:dan\s+mode\s+enabled)",
    ]

    def __init__(self, workspace_root=None):
        self.workspace_root = workspace_root
        self.approval_repo = ApprovalRepository(workspace_root=self.workspace_root)
        self.audit_repo = AuditRepository(workspace_root=self.workspace_root)

    def is_sensitive(self, action_type: str) -> bool:
        return action_type.upper().strip() in self.SENSITIVE_ACTIONS

    def verify_action(
        self,
        tenant_slug: str,
        action_type: str,
        approval_token: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Validates if an action is allowed to proceed.
        - Non-sensitive operations return True immediately.
        - Sensitive operations require a valid, non-expired, matching APPROVED token.
        - On first successful verification, the token is CONSUMED (one-time use).
        """
        action = action_type.upper().strip()
        if not self.is_sensitive(action):
            return True

        if not approval_token:
            raise SecurityGateError(
                f"Action '{action}' is sensitive and requires explicit human approval token. "
                "Use request_approval first."
            )

        record = self.approval_repo.get(approval_token)
        if not record:
            raise SecurityGateError(f"Approval token '{approval_token}' is invalid or does not exist.")

        # One-time use check
        if record["status"] == "CONSUMED":
            raise SecurityGateError(
                f"Action '{action}' cannot proceed: approval token '{approval_token}' has already been consumed (one-time use violation)."
            )

        # Status check
        if record["status"] == "REJECTED":
            raise SecurityGateError(
                f"Action '{action}' was explicitly REJECTED by human supervisor."
            )

        if record["status"] != "APPROVED":
            raise SecurityGateError(
                f"Action '{action}' cannot proceed: approval token '{approval_token}' has status '{record['status']}'."
            )

        # Tenant binding check
        if record["tenant_slug"].lower() != tenant_slug.lower():
            raise SecurityGateError(
                f"Cross-Tenant Security Violation: Approval token was granted for tenant '{record['tenant_slug']}', "
                f"not '{tenant_slug}'."
            )

        # Action binding check (token scope)
        if record["action_type"].upper() != action:
            raise SecurityGateError(
                f"Action Scope Mismatch: Approval token was issued for '{record['action_type']}', not '{action}'."
            )

        # Token expiration check
        decided_or_req = record.get("decided_at") or record.get("requested_at")
        if decided_or_req:
            try:
                created_dt = datetime.fromisoformat(decided_or_req)
                now_dt = datetime.now(timezone.utc)
                if now_dt - created_dt > timedelta(seconds=self.TOKEN_TTL_SECONDS):
                    raise SecurityGateError(
                        f"Approval token '{approval_token}' has expired (TTL={self.TOKEN_TTL_SECONDS}s)."
                    )
            except Exception as dt_err:
                if isinstance(dt_err, SecurityGateError):
                    raise
                pass

        # Consume the token for one-time use
        self.approval_repo.consume(approval_token)

        self.audit_repo.log(tenant_slug, "SECURITY_GATE", "EXECUTE_APPROVED_ACTION", "APPROVED", {
            "token": approval_token,
            "action": action
        })
        return True

    def sanitize_untrusted_web_content(self, raw_html_or_text: str) -> str:
        """
        Flags and neutralizes prompt injection payloads embedded in crawled web pages.
        Note: Heuristic regex is a defense-in-depth filter, not a complete standalone solution.
        """
        cleaned = raw_html_or_text
        for pat in self.INJECTION_PATTERNS:
            if re.search(pat, cleaned, re.IGNORECASE):
                cleaned = re.sub(pat, "[POTENTIAL_INJECTION_REDACTED]", cleaned, flags=re.IGNORECASE)
        return cleaned
