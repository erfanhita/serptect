"""
SerpTect — Core Platform Repositories (Tenants, Projects, Workflows, Artifacts, Approvals, Audit, Cache, Quota)
"""

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from core.db.repositories.base import BaseRepository


class TenantRepository(BaseRepository):
    def create(self, slug: str, brand_name_fa: str, primary_domain: str, profile: Optional[Dict[str, Any]] = None, status: str = "ACTIVE") -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        profile_json = json.dumps(profile or {}, ensure_ascii=False)
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO tenants (slug, brand_name_fa, primary_domain, status, created_at, updated_at, profile_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    brand_name_fa=excluded.brand_name_fa,
                    primary_domain=excluded.primary_domain,
                    status=excluded.status,
                    updated_at=excluded.updated_at,
                    profile_json=excluded.profile_json
                """,
                (slug.lower().strip(), brand_name_fa, primary_domain, status, now, now, profile_json)
            )
        return self.get(slug)

    def get(self, slug: str) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            cur = conn.execute("SELECT * FROM tenants WHERE slug = ?", (slug.lower().strip(),))
            row = cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["profile"] = json.loads(d["profile_json"] or "{}")
            return d

    def list_all(self) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            cur = conn.execute("SELECT * FROM tenants ORDER BY created_at DESC")
            results = []
            for row in cur.fetchall():
                d = dict(row)
                d["profile"] = json.loads(d["profile_json"] or "{}")
                results.append(d)
            return results


class ProjectRepository(BaseRepository):
    def create_or_update(
        self,
        project_id: str,
        tenant_slug: str,
        name: str,
        status: str = "IN_PROGRESS",
        current_stage: str = "ONBOARDING",
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        meta_json = json.dumps(metadata or {}, ensure_ascii=False)
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO projects (project_id, tenant_slug, name, status, current_stage, created_at, updated_at, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    status=excluded.status,
                    current_stage=excluded.current_stage,
                    updated_at=excluded.updated_at,
                    metadata_json=excluded.metadata_json
                """,
                (project_id, tenant_slug.lower().strip(), name, status, current_stage, now, now, meta_json)
            )
        return self.get(project_id)

    def get(self, project_id: str) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            cur = conn.execute("SELECT * FROM projects WHERE project_id = ?", (project_id,))
            row = cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["metadata"] = json.loads(d["metadata_json"] or "{}")
            return d

    def get_by_tenant(self, tenant_slug: str) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            cur = conn.execute("SELECT * FROM projects WHERE tenant_slug = ? ORDER BY created_at DESC", (tenant_slug.lower().strip(),))
            results = []
            for row in cur.fetchall():
                d = dict(row)
                d["metadata"] = json.loads(d["metadata_json"] or "{}")
                results.append(d)
            return results


class WorkflowRepository(BaseRepository):
    def record_run(self, run_id: str, tenant_slug: str, project_id: str, status: str, summary: Optional[Dict[str, Any]] = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn(tenant_slug) as conn:
            conn.execute(
                """
                INSERT INTO workflow_runs (run_id, tenant_slug, project_id, status, started_at, summary_json)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    status=excluded.status,
                    completed_at=?,
                    summary_json=excluded.summary_json
                """,
                (run_id, tenant_slug, project_id, status, now, json.dumps(summary or {}, ensure_ascii=False), now)
            )

    def record_stage(self, run_id: str, stage_id: str, status: str, idempotency_key: Optional[str] = None, output: Optional[Dict[str, Any]] = None, error: Optional[str] = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO stage_states (run_id, stage_id, status, idempotency_key, output_json, error_message, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id, stage_id) DO UPDATE SET
                    status=excluded.status,
                    output_json=excluded.output_json,
                    error_message=excluded.error_message,
                    updated_at=excluded.updated_at
                """,
                (run_id, stage_id, status, idempotency_key, json.dumps(output or {}, ensure_ascii=False), error, now)
            )

    def get_stages(self, run_id: str) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            cur = conn.execute("SELECT * FROM stage_states WHERE run_id = ?", (run_id,))
            return [dict(r) for r in cur.fetchall()]


class ArtifactRepository(BaseRepository):
    def record_artifact(self, tenant_slug: str, project_id: str, artifact_type: str, file_path: str, content_hash: str, version: int = 1, change_summary: str = "", parent_version: Optional[int] = None) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(
                """
                INSERT INTO artifacts (tenant_slug, project_id, artifact_type, version, file_path, content_hash, created_at, change_summary, parent_version)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (tenant_slug, project_id, artifact_type, version, file_path, content_hash, now, change_summary, parent_version)
            )
            return cur.lastrowid

    def get_latest_version(self, tenant_slug: str, artifact_type: str) -> Optional[Dict[str, Any]]:
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(
                "SELECT * FROM artifacts WHERE tenant_slug = ? AND artifact_type = ? ORDER BY version DESC LIMIT 1",
                (tenant_slug, artifact_type)
            )
            row = cur.fetchone()
            return dict(row) if row else None


class ApprovalRepository(BaseRepository):
    def create_request(self, token: str, tenant_slug: str, action_type: str, payload: Dict[str, Any]) -> str:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO approvals (approval_token, tenant_slug, action_type, status, requested_at, payload_json)
                VALUES (?, ?, ?, 'PENDING', ?, ?)
                """,
                (token, tenant_slug, action_type, now, json.dumps(payload, ensure_ascii=False))
            )
        return token

    def decide(self, token: str, decision: str, decided_by: str = "HUMAN_OPERATOR") -> bool:
        now = datetime.now(timezone.utc).isoformat()
        status = "APPROVED" if decision.upper() == "APPROVED" else "REJECTED"
        with self._conn() as conn:
            cur = conn.execute(
                "UPDATE approvals SET status = ?, decided_at = ?, decided_by = ? WHERE approval_token = ? AND status = 'PENDING'",
                (status, now, decided_by, token)
            )
            return cur.rowcount > 0

    def consume(self, token: str) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            cur = conn.execute(
                "UPDATE approvals SET status = 'CONSUMED', decided_at = ? WHERE approval_token = ? AND status = 'APPROVED'",
                (now, token)
            )
            return cur.rowcount > 0

    def get(self, token: str) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            cur = conn.execute("SELECT * FROM approvals WHERE approval_token = ?", (token,))
            row = cur.fetchone()
            return dict(row) if row else None

    def list_pending(self, tenant_slug: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            if tenant_slug:
                cur = conn.execute("SELECT * FROM approvals WHERE status = 'PENDING' AND tenant_slug = ?", (tenant_slug,))
            else:
                cur = conn.execute("SELECT * FROM approvals WHERE status = 'PENDING'")
            return [dict(r) for r in cur.fetchall()]


class AuditRepository(BaseRepository):
    def log(self, tenant_slug: str, actor: str, action: str, status: str, details: Optional[Dict[str, Any]] = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO audit_logs (timestamp, tenant_slug, actor, action, status, details_json) VALUES (?, ?, ?, ?, ?, ?)",
                (now, tenant_slug, actor, action, status, json.dumps(details or {}, ensure_ascii=False))
            )

    def get_history(self, tenant_slug: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            if tenant_slug:
                cur = conn.execute("SELECT * FROM audit_logs WHERE tenant_slug = ? ORDER BY id DESC LIMIT ?", (tenant_slug, limit))
            else:
                cur = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,))
            return [dict(r) for r in cur.fetchall()]


class CacheRepository(BaseRepository):
    def get(self, cache_key: str) -> Optional[Dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            cur = conn.execute("SELECT * FROM provider_cache WHERE cache_key = ? AND expires_at > ?", (cache_key, now))
            row = cur.fetchone()
            if row:
                return json.loads(row["response_json"])
            return None

    def set(self, cache_key: str, provider: str, query: str, target_market: str, data: Dict[str, Any], ttl_seconds: int = 86400) -> None:
        now = datetime.now(timezone.utc)
        expires = now + timedelta(seconds=ttl_seconds)
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO provider_cache (cache_key, provider, query, target_market, response_json, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    response_json=excluded.response_json,
                    expires_at=excluded.expires_at
                """,
                (cache_key, provider, query, target_market, json.dumps(data, ensure_ascii=False), now.isoformat(), expires.isoformat())
            )


class QuotaRepository(BaseRepository):
    def get_status(self, provider: str) -> Dict[str, Any]:
        with self._conn() as conn:
            cur = conn.execute("SELECT * FROM quota_limits WHERE provider = ?", (provider.lower(),))
            row = cur.fetchone()
            if row:
                return dict(row)
            return {"provider": provider, "daily_limit": 20, "current_usage": 0, "reset_at": ""}
