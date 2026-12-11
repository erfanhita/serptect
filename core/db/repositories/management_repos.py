"""
SerpTect — SEO Operations Management Repositories
(Tasks, Content Items, Change History, Client Communications, Anomalies, Monthly Performance)
"""

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.db.repositories.base import BaseRepository


def _hydrate_task_row(row: Any) -> Dict[str, Any]:
    d = dict(row)
    d["dependencies"] = json.loads(d.get("dependencies_json") or "[]")
    d["related_keywords"] = json.loads(d.get("related_keywords_json") or "[]")
    d["related_urls"] = json.loads(d.get("related_urls_json") or "[]")
    d["artifact_refs"] = json.loads(d.get("artifact_refs_json") or "[]")
    return d


class TaskRepository(BaseRepository):
    def create_task(
        self,
        tenant_slug: str,
        project_id: str,
        title: str,
        category: str,
        description: str = "",
        priority: str = "MEDIUM",
        impact: int = 3,
        effort: int = 3,
        confidence: int = 4,
        urgency: int = 3,
        owner: str = "UNASSIGNED",
        due_date: Optional[str] = None,
        dependencies: Optional[List[str]] = None,
        related_keywords: Optional[List[str]] = None,
        related_urls: Optional[List[str]] = None,
        source_finding: str = "",
        approval_required: bool = False,
        artifact_refs: Optional[List[str]] = None,
        completion_notes: str = ""
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        task_id = f"task_{uuid.uuid4().hex[:8]}"

        eff = max(1, effort)
        score = round((impact * confidence * urgency) / eff, 2)

        with self._conn(tenant_slug) as conn:
            conn.execute(
                """
                INSERT INTO seo_tasks (
                    task_id, tenant_slug, project_id, title, description, category,
                    priority, impact, effort, confidence, urgency, score, status,
                    owner, created_at, due_date, dependencies_json, related_keywords_json,
                    related_urls_json, source_finding, approval_required, artifact_refs_json, completion_notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'BACKLOG', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id, tenant_slug.lower().strip(), project_id, title, description, category,
                    priority.upper(), impact, effort, confidence, urgency, score,
                    owner, now, due_date,
                    json.dumps(dependencies or [], ensure_ascii=False),
                    json.dumps(related_keywords or [], ensure_ascii=False),
                    json.dumps(related_urls or [], ensure_ascii=False),
                    source_finding,
                    1 if approval_required else 0,
                    json.dumps(artifact_refs or [], ensure_ascii=False),
                    completion_notes
                )
            )
        return self.get_task(task_id, tenant_slug)

    def get_task(self, task_id: str, tenant_slug: str) -> Optional[Dict[str, Any]]:
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(
                "SELECT * FROM seo_tasks WHERE task_id = ? AND tenant_slug = ?",
                (task_id, tenant_slug.lower().strip())
            )
            row = cur.fetchone()
            return _hydrate_task_row(row) if row else None

    def update_task(self, task_id: str, tenant_slug: str, **updates) -> Optional[Dict[str, Any]]:
        existing = self.get_task(task_id, tenant_slug)
        if not existing:
            return None

        allowed_fields = {
            "title", "description", "category", "priority", "impact", "effort",
            "confidence", "urgency", "status", "owner", "due_date", "completed_at",
            "completion_notes", "source_finding", "approval_required"
        }
        set_clauses = []
        params = []
        for k, v in updates.items():
            if k in allowed_fields:
                if k == "status" and v == "COMPLETED" and "completed_at" not in updates:
                    set_clauses.append("completed_at = ?")
                    params.append(datetime.now(timezone.utc).isoformat())
                set_clauses.append(f"{k} = ?")
                params.append(1 if isinstance(v, bool) and k == "approval_required" else v)

        for json_key in ("dependencies", "related_keywords", "related_urls", "artifact_refs"):
            if json_key in updates:
                set_clauses.append(f"{json_key}_json = ?")
                params.append(json.dumps(updates[json_key], ensure_ascii=False))

        imp = updates.get("impact", existing["impact"])
        conf = updates.get("confidence", existing["confidence"])
        urg = updates.get("urgency", existing["urgency"])
        eff = max(1, updates.get("effort", existing["effort"]))
        new_score = round((imp * conf * urg) / eff, 2)
        set_clauses.append("score = ?")
        params.append(new_score)

        if not set_clauses:
            return existing

        params.extend([task_id, tenant_slug.lower().strip()])
        query = f"UPDATE seo_tasks SET {', '.join(set_clauses)} WHERE task_id = ? AND tenant_slug = ?"
        with self._conn(tenant_slug) as conn:
            conn.execute(query, tuple(params))
        return self.get_task(task_id, tenant_slug)

    def list_tasks(
        self,
        tenant_slug: str,
        project_id: Optional[str] = None,
        status: Optional[str] = None,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        owner: Optional[str] = None,
        search: Optional[str] = None,
        overdue_only: bool = False,
        sort_by: str = "score",
        sort_dir: str = "desc",
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        query, params = self._build_tasks_filter_query(
            tenant_slug=tenant_slug,
            project_id=project_id,
            status=status,
            category=category,
            priority=priority,
            owner=owner,
            search=search,
            overdue_only=overdue_only,
        )
        sort_cols = {
            "score": "score",
            "created_at": "created_at",
            "due_date": "CASE WHEN due_date IS NULL OR due_date = '' THEN 1 ELSE 0 END, due_date",
            "priority": "CASE priority WHEN 'CRITICAL' THEN 4 WHEN 'HIGH' THEN 3 WHEN 'MEDIUM' THEN 2 WHEN 'LOW' THEN 1 ELSE 0 END",
            "title": "title",
            "status": "status",
        }
        col_sql = sort_cols.get((sort_by or "score").lower(), "score")
        dir_sql = "ASC" if (sort_dir or "desc").lower() == "asc" else "DESC"
        query = f"SELECT * FROM seo_tasks WHERE {query} ORDER BY {col_sql} {dir_sql}, created_at DESC LIMIT ? OFFSET ?"
        params.extend([max(1, int(limit)), max(0, int(offset))])

        with self._conn(tenant_slug) as conn:
            cur = conn.execute(query, tuple(params))
            return [_hydrate_task_row(row) for row in cur.fetchall()]

    def _build_tasks_filter_query(
        self,
        tenant_slug: str,
        project_id: Optional[str] = None,
        status: Optional[str] = None,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        owner: Optional[str] = None,
        search: Optional[str] = None,
        overdue_only: bool = False,
    ) -> tuple[str, List[Any]]:
        clauses = ["tenant_slug = ?"]
        params: List[Any] = [tenant_slug.lower().strip()]
        if project_id:
            clauses.append("project_id = ?")
            params.append(project_id)
        if status:
            clauses.append("UPPER(status) = ?")
            params.append(status.upper().strip())
        if category:
            clauses.append("UPPER(category) = ?")
            params.append(category.upper().strip())
        if priority:
            clauses.append("UPPER(priority) = ?")
            params.append(priority.upper().strip())
        if owner:
            clauses.append("owner = ?")
            params.append(owner.strip())
        if search:
            like = f"%{search.strip()}%"
            clauses.append(
                "(title LIKE ? OR COALESCE(description, '') LIKE ? OR task_id LIKE ? "
                "OR COALESCE(related_urls_json, '') LIKE ? OR COALESCE(related_keywords_json, '') LIKE ? "
                "OR COALESCE(source_finding, '') LIKE ?)"
            )
            params.extend([like, like, like, like, like, like])
        if overdue_only:
            now_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            clauses.append("UPPER(status) NOT IN ('COMPLETED', 'CANCELLED') AND due_date IS NOT NULL AND due_date != '' AND due_date < ?")
            params.append(now_date)
        return " AND ".join(clauses), params

    def count_tasks(
        self,
        tenant_slug: str,
        project_id: Optional[str] = None,
        status: Optional[str] = None,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        owner: Optional[str] = None,
        search: Optional[str] = None,
        overdue_only: bool = False,
    ) -> int:
        where_sql, params = self._build_tasks_filter_query(
            tenant_slug=tenant_slug,
            project_id=project_id,
            status=status,
            category=category,
            priority=priority,
            owner=owner,
            search=search,
            overdue_only=overdue_only,
        )
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(f"SELECT COUNT(*) FROM seo_tasks WHERE {where_sql}", tuple(params))
            row = cur.fetchone()
            return int(row[0]) if row else 0

    def list_distinct_facets(self, tenant_slug: str) -> Dict[str, List[str]]:
        slug = tenant_slug.lower().strip()
        with self._conn(slug) as conn:
            cats = [
                r[0] for r in conn.execute(
                    "SELECT DISTINCT category FROM seo_tasks WHERE tenant_slug = ? AND category IS NOT NULL AND category != '' ORDER BY category",
                    (slug,),
                ).fetchall()
            ]
            owners = [
                r[0] for r in conn.execute(
                    "SELECT DISTINCT owner FROM seo_tasks WHERE tenant_slug = ? AND owner IS NOT NULL AND owner != '' ORDER BY owner",
                    (slug,),
                ).fetchall()
            ]
        return {"categories": cats, "owners": owners}

    def count_tasks_by_status(self, tenant_slug: str, project_id: Optional[str] = None) -> Dict[str, int]:
        query = "SELECT UPPER(status) as st, COUNT(*) as cnt FROM seo_tasks WHERE tenant_slug = ?"
        params: List[Any] = [tenant_slug.lower().strip()]
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        query += " GROUP BY UPPER(status)"
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(query, tuple(params))
            counts = {r["st"]: r["cnt"] for r in cur.fetchall()}
            for st in ["BACKLOG", "READY", "IN_PROGRESS", "BLOCKED", "IN_REVIEW", "COMPLETED", "CANCELLED"]:
                counts.setdefault(st, 0)
            return counts

    def get_overdue_tasks(self, tenant_slug: str, project_id: Optional[str] = None) -> List[Dict[str, Any]]:
        now_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        query = "SELECT * FROM seo_tasks WHERE tenant_slug = ? AND UPPER(status) NOT IN ('COMPLETED', 'CANCELLED') AND due_date IS NOT NULL AND due_date != '' AND due_date < ?"
        params: List[Any] = [tenant_slug.lower().strip(), now_date]
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        query += " ORDER BY due_date ASC"
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(query, tuple(params))
            return [_hydrate_task_row(r) for r in cur.fetchall()]


class ContentItemRepository(BaseRepository):
    def create_item(
        self,
        tenant_slug: str,
        project_id: str,
        title: str,
        primary_keyword: str,
        content_type: str = "ARTICLE",
        related_keywords: Optional[List[str]] = None,
        cluster_id: Optional[str] = None,
        target_url: Optional[str] = None,
        search_intent: str = "INFORMATIONAL",
        brief_data: Optional[Dict[str, Any]] = None,
        writer: str = "UNASSIGNED",
        editor: str = "UNASSIGNED",
        status: str = "IDEA",
        priority: str = "MEDIUM",
        due_date: Optional[str] = None,
        word_count: int = 0,
        published_url: Optional[str] = None,
        related_tasks: Optional[List[str]] = None,
        notes: str = ""
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        content_id = f"cnt_{uuid.uuid4().hex[:8]}"

        with self._conn(tenant_slug) as conn:
            conn.execute(
                """
                INSERT INTO content_items (
                    content_id, tenant_slug, project_id, title, content_type,
                    primary_keyword, related_keywords_json, cluster_id, target_url,
                    search_intent, brief_json, writer, editor, status, priority,
                    due_date, word_count, published_url, related_tasks_json,
                    related_artifacts_json, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    content_id, tenant_slug.lower().strip(), project_id, title, content_type,
                    primary_keyword, json.dumps(related_keywords or [], ensure_ascii=False),
                    cluster_id, target_url, search_intent,
                    json.dumps(brief_data or {}, ensure_ascii=False),
                    writer, editor, status.upper(), priority.upper(), due_date,
                    word_count, published_url,
                    json.dumps(related_tasks or [], ensure_ascii=False),
                    json.dumps([], ensure_ascii=False),
                    notes, now, now
                )
            )
        return self.get_item(content_id, tenant_slug)

    def get_item(self, content_id: str, tenant_slug: str) -> Optional[Dict[str, Any]]:
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(
                "SELECT * FROM content_items WHERE content_id = ? AND tenant_slug = ?",
                (content_id, tenant_slug.lower().strip())
            )
            row = cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["related_keywords"] = json.loads(d.get("related_keywords_json") or "[]")
            d["brief"] = json.loads(d.get("brief_json") or "{}")
            d["related_tasks"] = json.loads(d.get("related_tasks_json") or "[]")
            d["related_artifacts"] = json.loads(d.get("related_artifacts_json") or "[]")
            return d

    def update_item(self, content_id: str, tenant_slug: str, **updates) -> Optional[Dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat()
        allowed = {
            "title", "content_type", "primary_keyword", "cluster_id", "target_url",
            "search_intent", "writer", "editor", "status", "priority", "due_date",
            "word_count", "published_url", "notes"
        }
        set_clauses = ["updated_at = ?"]
        params: List[Any] = [now]
        for k, v in updates.items():
            if k in allowed:
                set_clauses.append(f"{k} = ?")
                params.append(v)
            elif k == "brief":
                set_clauses.append("brief_json = ?")
                params.append(json.dumps(v, ensure_ascii=False))
            elif k == "related_keywords":
                set_clauses.append("related_keywords_json = ?")
                params.append(json.dumps(v, ensure_ascii=False))
            elif k == "related_tasks":
                set_clauses.append("related_tasks_json = ?")
                params.append(json.dumps(v, ensure_ascii=False))

        params.extend([content_id, tenant_slug.lower().strip()])
        query = f"UPDATE content_items SET {', '.join(set_clauses)} WHERE content_id = ? AND tenant_slug = ?"
        with self._conn(tenant_slug) as conn:
            conn.execute(query, tuple(params))
        return self.get_item(content_id, tenant_slug)

    def list_items(
        self,
        tenant_slug: str,
        project_id: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM content_items WHERE tenant_slug = ?"
        params: List[Any] = [tenant_slug.lower().strip()]
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        if status:
            query += " AND status = ?"
            params.append(status.upper())

        query += " ORDER BY due_date ASC, created_at DESC"
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(query, tuple(params))
            results = []
            for row in cur.fetchall():
                d = dict(row)
                d["related_keywords"] = json.loads(d.get("related_keywords_json") or "[]")
                d["brief"] = json.loads(d.get("brief_json") or "{}")
                d["related_tasks"] = json.loads(d.get("related_tasks_json") or "[]")
                results.append(d)
            return results


class ChangeHistoryRepository(BaseRepository):
    def record_event(
        self,
        tenant_slug: str,
        project_id: str,
        event_type: str,
        object_type: str,
        object_id: str,
        actor: str,
        previous_value: Optional[Dict[str, Any]] = None,
        new_value: Optional[Dict[str, Any]] = None,
        source: str = "MANUAL",
        related_task_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
        notes: str = ""
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        event_id = f"evt_{uuid.uuid4().hex[:8]}"

        def sanitize_dict(d: Optional[Dict[str, Any]]) -> Dict[str, Any]:
            if not isinstance(d, dict):
                return {}
            sanitized = {}
            for k, v in d.items():
                if any(sec in k.lower() for sec in ["token", "password", "secret", "auth", "credential", "cookie"]):
                    sanitized[k] = "[REDACTED]"
                else:
                    sanitized[k] = v
            return sanitized

        prev_json = json.dumps(sanitize_dict(previous_value), ensure_ascii=False)
        new_json = json.dumps(sanitize_dict(new_value), ensure_ascii=False)

        with self._conn(tenant_slug) as conn:
            conn.execute(
                """
                INSERT INTO change_history (
                    event_id, tenant_slug, project_id, event_type, object_type,
                    object_id, actor, timestamp, previous_value_json, new_value_json,
                    source, related_task_id, correlation_id, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id, tenant_slug.lower().strip(), project_id, event_type,
                    object_type, object_id, actor, now, prev_json, new_json,
                    source, related_task_id, correlation_id, notes
                )
            )
        return {
            "event_id": event_id,
            "tenant_slug": tenant_slug,
            "project_id": project_id,
            "event_type": event_type,
            "object_type": object_type,
            "object_id": object_id,
            "actor": actor,
            "timestamp": now
        }

    def list_events(
        self,
        tenant_slug: str,
        project_id: Optional[str] = None,
        object_type: Optional[str] = None,
        object_id: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM change_history WHERE tenant_slug = ?"
        params: List[Any] = [tenant_slug.lower().strip()]
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        if object_type:
            query += " AND object_type = ?"
            params.append(object_type)
        if object_id:
            query += " AND object_id = ?"
            params.append(object_id)

        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)

        with self._conn(tenant_slug) as conn:
            cur = conn.execute(query, tuple(params))
            results = []
            for row in cur.fetchall():
                d = dict(row)
                d["previous_value"] = json.loads(d.get("previous_value_json") or "{}")
                d["new_value"] = json.loads(d.get("new_value_json") or "{}")
                results.append(d)
            return results


class ClientCommunicationRepository(BaseRepository):
    def log_communication(
        self,
        tenant_slug: str,
        project_id: str,
        date: str,
        communication_type: str,
        subject: str,
        summary: str,
        customer_request: str = "",
        decision: str = "",
        follow_up_task_id: Optional[str] = None,
        due_date: Optional[str] = None,
        related_artifact: str = "",
        notes: str = ""
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        comm_id = f"comm_{uuid.uuid4().hex[:8]}"

        with self._conn(tenant_slug) as conn:
            conn.execute(
                """
                INSERT INTO client_communications (
                    communication_id, tenant_slug, project_id, date, communication_type,
                    subject, summary, customer_request, decision, follow_up_task_id,
                    due_date, related_artifact, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    comm_id, tenant_slug.lower().strip(), project_id, date, communication_type,
                    subject, summary, customer_request, decision, follow_up_task_id,
                    due_date, related_artifact, notes, now
                )
            )
        return {
            "communication_id": comm_id,
            "tenant_slug": tenant_slug,
            "project_id": project_id,
            "subject": subject,
            "date": date,
            "communication_type": communication_type
        }

    def list_communications(
        self,
        tenant_slug: str,
        project_id: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM client_communications WHERE tenant_slug = ?"
        params: List[Any] = [tenant_slug.lower().strip()]
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        query += " ORDER BY date DESC, id DESC LIMIT ?"
        params.append(limit)

        with self._conn(tenant_slug) as conn:
            cur = conn.execute(query, tuple(params))
            return [dict(r) for r in cur.fetchall()]


class AnomalyRepository(BaseRepository):
    def record_anomaly(
        self,
        tenant_slug: str,
        project_id: str,
        metric: str,
        detection_date: str,
        baseline_period: str,
        comparison_period: str,
        observed_change: float,
        confidence: float,
        evidence: str,
        possible_explanations: str,
        recommended_investigation: str,
        status: str = "NEW"
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        anomaly_id = f"anom_{uuid.uuid4().hex[:8]}"

        with self._conn(tenant_slug) as conn:
            conn.execute(
                """
                INSERT INTO seo_anomalies (
                    anomaly_id, tenant_slug, project_id, metric, detection_date,
                    baseline_period, comparison_period, observed_change, confidence,
                    evidence, possible_explanations, recommended_investigation,
                    status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    anomaly_id, tenant_slug.lower().strip(), project_id, metric.upper(),
                    detection_date, baseline_period, comparison_period, observed_change,
                    confidence, evidence, possible_explanations, recommended_investigation,
                    status.upper(), now
                )
            )
        return {
            "anomaly_id": anomaly_id,
            "tenant_slug": tenant_slug,
            "project_id": project_id,
            "metric": metric,
            "status": status,
            "observed_change": observed_change
        }

    def list_anomalies(
        self,
        tenant_slug: str,
        project_id: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM seo_anomalies WHERE tenant_slug = ?"
        params: List[Any] = [tenant_slug.lower().strip()]
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        if status:
            query += " AND status = ?"
            params.append(status.upper())
        query += " ORDER BY detection_date DESC, id DESC"

        with self._conn(tenant_slug) as conn:
            cur = conn.execute(query, tuple(params))
            return [dict(r) for r in cur.fetchall()]

    def update_anomaly_status(self, anomaly_id: str, tenant_slug: str, status: str) -> bool:
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(
                "UPDATE seo_anomalies SET status = ? WHERE anomaly_id = ? AND tenant_slug = ?",
                (status.upper(), anomaly_id, tenant_slug.lower().strip())
            )
            return cur.rowcount > 0


class MonthlyPerformanceRepository(BaseRepository):
    def upsert_snapshot(
        self,
        tenant_slug: str,
        project_id: str,
        month_str: str,
        is_complete_month: bool = True,
        data_status: str = "MEASURED",
        organic_clicks: int = 0,
        impressions: int = 0,
        ctr: float = 0.0,
        average_position: float = 0.0,
        query_growth_pct: float = 0.0,
        tasks_completed: int = 0,
        content_published: int = 0,
        content_updated: int = 0,
        metrics: Optional[Dict[str, Any]] = None,
        summary_notes: str = ""
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        snapshot_id = f"snap_{tenant_slug}_{month_str.replace('-', '_')}"

        with self._conn(tenant_slug) as conn:
            conn.execute(
                """
                INSERT INTO monthly_performance (
                    snapshot_id, tenant_slug, project_id, month_str, is_complete_month,
                    data_status, organic_clicks, impressions, ctr, average_position,
                    query_growth_pct, tasks_completed, content_published, content_updated,
                    metrics_json, summary_notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(tenant_slug, project_id, month_str) DO UPDATE SET
                    is_complete_month = excluded.is_complete_month,
                    data_status = excluded.data_status,
                    organic_clicks = excluded.organic_clicks,
                    impressions = excluded.impressions,
                    ctr = excluded.ctr,
                    average_position = excluded.average_position,
                    query_growth_pct = excluded.query_growth_pct,
                    tasks_completed = excluded.tasks_completed,
                    content_published = excluded.content_published,
                    content_updated = excluded.content_updated,
                    metrics_json = excluded.metrics_json,
                    summary_notes = excluded.summary_notes
                """,
                (
                    snapshot_id, tenant_slug.lower().strip(), project_id, month_str,
                    1 if is_complete_month else 0, data_status, organic_clicks, impressions,
                    ctr, average_position, query_growth_pct, tasks_completed,
                    content_published, content_updated,
                    json.dumps(metrics or {}, ensure_ascii=False),
                    summary_notes, now
                )
            )
        return self.get_snapshot(tenant_slug, project_id, month_str)

    def get_snapshot(self, tenant_slug: str, project_id: str, month_str: str) -> Optional[Dict[str, Any]]:
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(
                "SELECT * FROM monthly_performance WHERE tenant_slug = ? AND project_id = ? AND month_str = ?",
                (tenant_slug.lower().strip(), project_id, month_str)
            )
            row = cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["metrics"] = json.loads(d.get("metrics_json") or "{}")
            return d

    def list_snapshots(self, tenant_slug: str, project_id: Optional[str] = None) -> List[Dict[str, Any]]:
        query = "SELECT * FROM monthly_performance WHERE tenant_slug = ?"
        params: List[Any] = [tenant_slug.lower().strip()]
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        query += " ORDER BY month_str DESC"

        with self._conn(tenant_slug) as conn:
            cur = conn.execute(query, tuple(params))
            results = []
            for row in cur.fetchall():
                d = dict(row)
                d["metrics"] = json.loads(d.get("metrics_json") or "{}")
                results.append(d)
            return results
