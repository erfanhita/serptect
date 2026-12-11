"""
SerpTect — Web UI AI Operations & MCP Tool Audit API
Provides traceable audit logs of Antigravity skill invocations, MCP tool executions,
parameters, results, and corrections. Strictly adheres to Script-First, LLM-Second invariants
without fabricating simulated private thoughts.
"""

import json
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Query
from core.db.repository import AuditRepository

router = APIRouter(prefix="/api/v1/ai-operations", tags=["AI Operations"])


@router.get("")
def get_ai_operations(
    tenant_slug: Optional[str] = Query(None),
    actor: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500)
):
    """
    Returns authentic audit records of Antigravity agent operations and MCP tools.
    Strictly displays factual parameters, timestamps, status, and outputs.
    """
    audit_repo = AuditRepository()

    query = "SELECT * FROM audit_logs"
    clauses = []
    params: List[Any] = []

    if tenant_slug:
        clauses.append("tenant_slug = ?")
        params.append(tenant_slug.lower().strip())
    if actor:
        clauses.append("actor = ?")
        params.append(actor.strip())
    if status:
        clauses.append("status = ?")
        params.append(status.upper().strip())

    if clauses:
        query += " WHERE " + " AND ".join(clauses)

    query += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    operations = []
    with audit_repo._conn() as conn:
        cur = conn.execute(query, tuple(params))
        for r in cur.fetchall():
            d = dict(r)
            d["details"] = json.loads(d.get("details_json") or "{}")
            operations.append(d)

    # Aggregated metrics
    total_count = len(operations)
    success_count = sum(1 for o in operations if o.get("status") == "SUCCESS")
    failed_count = sum(1 for o in operations if o.get("status") == "FAILED")
    pending_count = sum(1 for o in operations if o.get("status") == "PENDING")

    return {
        "status": "SUCCESS",
        "data_provenance": "FIRST_PARTY_MEASURED",
        "summary": {
            "total_logged_operations": total_count,
            "successful_operations": success_count,
            "failed_operations": failed_count,
            "pending_operations": pending_count,
        },
        "operations": operations
    }

