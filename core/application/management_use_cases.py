"""
SerpTect — SEO Management & Operations Use Cases
Provides end-to-end management capabilities across:
- Centralized multi-client management dashboard
- SEO Task Management (ICE prioritization & lifecycle)
- Keyword-to-URL Master Mapping
- Content Production Management (11-stage lifecycle)
- Change History / Audit Trail
- Client Communication Log
- Global Shared Quota Calculator
- SEO Anomaly Detection
- SEO Quality Assurance
- Monthly Performance Snapshots
"""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Dict, Any, List, Optional

from core.db.repository import (
    TenantRepository,
    ProjectRepository,
    TaskRepository,
    KeywordMappingRepository,
    ContentItemRepository,
    ChangeHistoryRepository,
    ClientCommunicationRepository,
    AnomalyRepository,
    MonthlyPerformanceRepository,
    GSCRepository,
    DriveRepository,
    AuditRepository,
)
from core.management import (
    TaskEngine,
    KeywordMapper,
    ContentManager,
    QAEngine,
    AnomalyDetector,
    QuotaCalculator,
)


class ManagementUseCases:
    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.tenant_repo = TenantRepository(workspace_root=self.workspace_root)
        self.project_repo = ProjectRepository(workspace_root=self.workspace_root)
        self.task_repo = TaskRepository(workspace_root=self.workspace_root)
        self.mapping_repo = KeywordMappingRepository(workspace_root=self.workspace_root)
        self.content_repo = ContentItemRepository(workspace_root=self.workspace_root)
        self.change_repo = ChangeHistoryRepository(workspace_root=self.workspace_root)
        self.comm_repo = ClientCommunicationRepository(workspace_root=self.workspace_root)
        self.anomaly_repo = AnomalyRepository(workspace_root=self.workspace_root)
        self.monthly_repo = MonthlyPerformanceRepository(workspace_root=self.workspace_root)
        self.gsc_repo = GSCRepository(workspace_root=self.workspace_root)
        self.drive_repo = DriveRepository(workspace_root=self.workspace_root)
        self.audit_repo = AuditRepository(workspace_root=self.workspace_root)

    # =========================================================================
    # Phase 1: Centralized Management Dashboard
    # =========================================================================
    def get_management_overview(self) -> Dict[str, Any]:
        """
        Returns high-level multi-tenant executive summary across all clients.
        Includes at-risk projects, overdue tasks, pending reports, and data connection statuses.
        """
        all_tenants = self.tenant_repo.list_all()
        total_tenants = len(all_tenants)
        active_projects_count = 0
        paused_projects_count = 0
        at_risk_projects = []
        total_open_tasks = 0
        total_overdue_tasks = 0

        tenants_summary = []

        for t in all_tenants:
            slug = t["slug"]
            projects = self.project_repo.get_by_tenant(slug) or []
            active_proj = projects[0] if projects else None
            proj_id = active_proj["project_id"] if active_proj else f"prj_{slug}_001"
            proj_status = active_proj["status"] if active_proj else "NO_PROJECT"

            if proj_status in ("IN_PROGRESS", "ACTIVE"):
                active_projects_count += 1
            elif proj_status in ("PAUSED", "BLOCKED"):
                paused_projects_count += 1

            # Task metrics
            counts = self.task_repo.count_tasks_by_status(slug)
            open_tasks = sum(counts.get(s, 0) for s in ["BACKLOG", "READY", "IN_PROGRESS", "BLOCKED", "IN_REVIEW"])
            overdue = self.task_repo.get_overdue_tasks(slug)
            overdue_count = len(overdue)

            total_open_tasks += open_tasks
            total_overdue_tasks += overdue_count

            # External connections status
            gsc_prop = self.gsc_repo.get_property(slug, slug)
            gsc_connected = gsc_prop.get("connection_status") == "CONNECTED" if gsc_prop else False
            drive_items = self.drive_repo.list_items(slug)
            drive_connected = len(drive_items) > 0

            # Last report artifact check
            report_path = self.workspace_root / "tenants" / slug / "reports" / "seo_deliverable_report.md"
            has_report = report_path.exists()
            last_report_date = datetime.fromtimestamp(report_path.stat().st_mtime, tz=timezone.utc).strftime("%Y-%m-%d") if has_report else None

            # Risk evaluation: overdue tasks > 2 or paused
            is_at_risk = overdue_count > 2 or proj_status in ("PAUSED", "BLOCKED")
            if is_at_risk:
                at_risk_projects.append({
                    "tenant_slug": slug,
                    "brand_name": t.get("brand_name_fa", slug),
                    "reason": f"{overdue_count} overdue tasks, project status: {proj_status}"
                })

            profile = t.get("profile", {})
            tenants_summary.append({
                "tenant_slug": slug,
                "brand_name": t.get("brand_name_fa", slug),
                "primary_domain": t.get("primary_domain"),
                "project_id": proj_id,
                "status": proj_status,
                "created_at": t.get("created_at", "")[:10],
                "business_category": profile.get("business_category", "General"),
                "seo_goal": profile.get("seo_goal", "Organic Growth"),
                "gsc_connected": gsc_connected,
                "drive_connected": drive_connected,
                "open_tasks": open_tasks,
                "overdue_tasks": overdue_count,
                "latest_report": last_report_date or "NONE",
                "priority": "HIGH" if is_at_risk else "MEDIUM"
            })

        return {
            "status": "SUCCESS",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "total_tenants": total_tenants,
            "active_projects": active_projects_count,
            "paused_projects": paused_projects_count,
            "at_risk_projects_count": len(at_risk_projects),
            "at_risk_projects": at_risk_projects,
            "total_open_tasks": total_open_tasks,
            "total_overdue_tasks": total_overdue_tasks,
            "tenants": tenants_summary
        }

    def get_project_dashboard(self, tenant_slug: str, project_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Returns full operational 360-degree dashboard for a specific client tenant.
        """
        t = self.tenant_repo.get(tenant_slug)
        if not t:
            return {"status": "NOT_FOUND", "message": f"Tenant '{tenant_slug}' not found."}

        projects = self.project_repo.get_by_tenant(tenant_slug) or []
        active_proj = projects[0] if projects else None
        proj_id = project_id or (active_proj["project_id"] if active_proj else f"prj_{tenant_slug}_001")

        # Tasks
        task_counts = self.task_repo.count_tasks_by_status(tenant_slug, project_id)
        critical_tasks = self.task_repo.list_tasks(tenant_slug, project_id, priority="CRITICAL", limit=5)
        overdue_tasks = self.task_repo.get_overdue_tasks(tenant_slug, project_id)

        # Mappings
        mappings = self.mapping_repo.list_mappings(tenant_slug, project_id)
        unassigned_mappings = [m for m in mappings if not m.get("target_url") or m.get("status") == "UNASSIGNED"]
        cannibalization_warnings = KeywordMapper.detect_cannibalization(mappings)

        # Content
        content_items = self.content_repo.list_items(tenant_slug, project_id)
        waiting_writer = [c for c in content_items if c.get("status") == "WAITING_FOR_WRITER"]

        # Recent change history
        recent_changes = self.change_repo.list_events(tenant_slug, proj_id, limit=5)

        # Recent communications
        recent_comms = self.comm_repo.list_communications(tenant_slug, proj_id, limit=3)

        # Anomalies
        anomalies = self.anomaly_repo.list_anomalies(tenant_slug, proj_id, status="NEW")

        return {
            "status": "SUCCESS",
            "tenant_slug": tenant_slug,
            "brand_name": t.get("brand_name_fa"),
            "primary_domain": t.get("primary_domain"),
            "project": active_proj,
            "task_counts": task_counts,
            "critical_tasks": critical_tasks,
            "overdue_tasks_count": len(overdue_tasks),
            "total_keyword_mappings": len(mappings),
            "unassigned_mappings_count": len(unassigned_mappings),
            "cannibalization_warnings_count": len(cannibalization_warnings),
            "content_backlog_count": len(content_items),
            "content_waiting_writer_count": len(waiting_writer),
            "recent_changes": recent_changes,
            "recent_communications": recent_comms,
            "active_anomalies_count": len(anomalies)
        }

    # =========================================================================
    # Phase 2: SEO Task Management
    # =========================================================================
    def create_seo_task(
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
        actor: str = "HUMAN_OPERATOR"
    ) -> Dict[str, Any]:
        task = self.task_repo.create_task(
            tenant_slug=tenant_slug,
            project_id=project_id,
            title=title,
            category=category,
            description=description,
            priority=priority,
            impact=impact,
            effort=effort,
            confidence=confidence,
            urgency=urgency,
            owner=owner,
            due_date=due_date,
            dependencies=dependencies,
            related_keywords=related_keywords,
            related_urls=related_urls,
            source_finding=source_finding,
            approval_required=approval_required,
            artifact_refs=artifact_refs
        )
        self.change_repo.record_event(
            tenant_slug=tenant_slug,
            project_id=project_id,
            event_type="TASK_CREATED",
            object_type="TASK",
            object_id=task["task_id"],
            actor=actor,
            previous_value=None,
            new_value={"title": title, "category": category, "priority": priority},
            source="ANTIGRAVITY_CHAT",
            related_task_id=task["task_id"]
        )
        return {"status": "SUCCESS", "task": task}

    def update_seo_task(
        self,
        task_id: str,
        tenant_slug: str,
        actor: str = "HUMAN_OPERATOR",
        **updates
    ) -> Dict[str, Any]:
        old_task = self.task_repo.get_task(task_id, tenant_slug)
        if not old_task:
            return {"status": "NOT_FOUND", "message": f"Task '{task_id}' not found."}

        # Check status transition validity if status is changing
        if "status" in updates:
            if not TaskEngine.validate_transition(old_task["status"], updates["status"]):
                return {
                    "status": "INVALID_TRANSITION",
                    "message": f"Cannot transition task from {old_task['status']} to {updates['status']}."
                }

        updated = self.task_repo.update_task(task_id, tenant_slug, **updates)
        self.change_repo.record_event(
            tenant_slug=tenant_slug,
            project_id=old_task["project_id"],
            event_type="TASK_UPDATED",
            object_type="TASK",
            object_id=task_id,
            actor=actor,
            previous_value={k: old_task.get(k) for k in updates.keys()},
            new_value=updates,
            source="ANTIGRAVITY_CHAT",
            related_task_id=task_id
        )
        return {"status": "SUCCESS", "task": updated}

    def list_project_tasks(
        self,
        tenant_slug: str,
        project_id: Optional[str] = None,
        status: Optional[str] = None,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        return self.task_repo.list_tasks(
            tenant_slug=tenant_slug,
            project_id=project_id,
            status=status,
            category=category,
            priority=priority,
            limit=limit
        )

    # =========================================================================
    # Phase 3: Keyword-to-URL Master Mapping
    # =========================================================================
    def create_keyword_mapping(
        self,
        tenant_slug: str,
        project_id: str,
        primary_keyword: str,
        target_url: Optional[str] = None,
        recommended_page_type: str = "BLOG_GUIDE",
        search_intent: str = "INFORMATIONAL",
        search_volume: int = 0,
        volume_source: str = "THIRD_PARTY_ESTIMATE",
        cluster_id: Optional[str] = None,
        current_ranking_url: Optional[str] = None,
        cannibalization_risk: str = "LOW",
        evidence: str = "",
        status: str = "SUGGESTED",
        actor: str = "HUMAN_OPERATOR"
    ) -> Dict[str, Any]:
        notes_payload = ""
        confidence_val = 0.8
        if not target_url:
            domain = "https://example.com"
            try:
                proj = self.project_repo.get_project(project_id) if project_id else None
                if proj and proj.get("primary_domain"):
                    domain = proj["primary_domain"]
                elif tenant_slug:
                    t = self.tenant_repo.get_tenant(tenant_slug)
                    if t and t.get("primary_domain"):
                        domain = t["primary_domain"]
            except Exception:
                pass
            if domain and not domain.startswith("http"):
                domain = f"https://{domain}"

            existing = self.mapping_repo.list_mappings(tenant_slug=tenant_slug, project_id=project_id)
            existing_urls = [m["target_url"] for m in existing if m.get("target_url")]

            rec = KeywordMapper.recommend_target_url(
                keyword=primary_keyword,
                intent=search_intent,
                domain=domain,
                existing_urls=existing_urls,
                search_volume=search_volume
            )
            target_url = rec.get("target_url")
            recommended_page_type = rec.get("recommended_page_type", recommended_page_type)
            confidence_val = rec.get("confidence", 0.8)
            if not evidence:
                evidence = rec.get("evidence", "")
            if rec.get("canonical_21_record"):
                notes_payload = json.dumps(rec.get("canonical_21_record"), ensure_ascii=False)

        mapping = self.mapping_repo.upsert_mapping(
            tenant_slug=tenant_slug,
            project_id=project_id,
            primary_keyword=primary_keyword,
            target_url=target_url,
            recommended_page_type=recommended_page_type,
            search_intent=search_intent,
            search_volume=search_volume,
            volume_source=volume_source,
            cluster_id=cluster_id,
            current_ranking_url=current_ranking_url,
            cannibalization_risk=cannibalization_risk,
            confidence=confidence_val,
            evidence=evidence,
            status=status,
            notes=notes_payload
        )
        self.change_repo.record_event(
            tenant_slug=tenant_slug,
            project_id=project_id,
            event_type="KEYWORD_MAPPING_UPDATED",
            object_type="KEYWORD_MAPPING",
            object_id=mapping["mapping_id"],
            actor=actor,
            previous_value=None,
            new_value={"primary_keyword": primary_keyword, "target_url": target_url, "status": status},
            source="ANTIGRAVITY_CHAT"
        )
        return {"status": "SUCCESS", "mapping": mapping}

    def run_page_architecture(
        self,
        tenant_slug: str,
        project_id: str = "",
        primary_domain: str = "",
        use_live_serp: bool = False
    ) -> Dict[str, Any]:
        """
        Executes canonical 12-step decision order via PageArchitectureAdapter,
        generating 21-field Master Mapping and syncing to DB and CSV.
        """
        from core.keywords.page_architecture_adapter import PageArchitectureAdapter
        from core.db.repository import KeywordsBankRepository

        adapter = PageArchitectureAdapter(workspace_root=self.workspace_root)

        domain = primary_domain
        if not domain:
            try:
                if project_id:
                    proj = self.project_repo.get_project(project_id)
                    if proj and proj.get("primary_domain"):
                        domain = proj["primary_domain"]
                if not domain and tenant_slug:
                    t = self.tenant_repo.get_tenant(tenant_slug)
                    if t and t.get("primary_domain"):
                        domain = t["primary_domain"]
            except Exception:
                pass
        if not domain:
            domain = "https://example.com"
        if not domain.startswith("http"):
            domain = f"https://{domain}"

        kb_repo = KeywordsBankRepository(workspace_root=self.workspace_root)
        bank_kws = kb_repo.get_keywords(tenant_slug=tenant_slug, limit=1000)
        kw_list = []
        if bank_kws:
            for bk in bank_kws:
                kw_list.append({
                    "keyword": bk.get("keyword"),
                    "search_volume": bk.get("search_volume", 0),
                    "search_intent": bk.get("intent", "INFORMATIONAL"),
                    "target_cluster": bk.get("target_cluster", ""),
                    "data_provenance": bk.get("data_provenance", "THIRD_PARTY_ESTIMATE"),
                    "cpc_usd": bk.get("cpc_usd", 0.0)
                })
        else:
            maps = self.mapping_repo.list_mappings(tenant_slug=tenant_slug, project_id=project_id)
            for m in maps:
                kw_list.append({
                    "keyword": m.get("primary_keyword"),
                    "search_volume": m.get("search_volume", 0),
                    "search_intent": m.get("search_intent", "INFORMATIONAL"),
                    "target_cluster": m.get("cluster_id", ""),
                    "data_provenance": m.get("volume_source", "THIRD_PARTY_ESTIMATE"),
                })

        existing_pages = []
        findings_csv = self.workspace_root / "tenants" / tenant_slug / "reports" / "technical_findings.csv"
        if findings_csv.exists():
            import csv
            try:
                with open(findings_csv, "r", encoding="utf-8") as f:
                    r_csv = csv.DictReader(f)
                    seen_urls = set()
                    for row in r_csv:
                        u = row.get("url")
                        if u and u not in seen_urls:
                            seen_urls.add(u)
                            existing_pages.append({"url": u, "title": "", "status_code": 200})
            except Exception:
                pass

        if not existing_pages:
            existing_pages = [{"url": domain, "title": "Homepage", "status_code": 200}]

        res = adapter.run_architecture_pipeline(
            client_slug=tenant_slug,
            domain=domain,
            keywords=kw_list,
            existing_pages=existing_pages,
            sync_to_db=True,
            create_tasks=True
        )

        return res

    def review_keyword_mapping(
        self,
        mapping_id: str,
        tenant_slug: str,
        decision: str,
        target_url: Optional[str] = None,
        notes: str = "",
        actor: str = "HUMAN_OPERATOR"
    ) -> Dict[str, Any]:
        old_map = self.mapping_repo.get_mapping(mapping_id, tenant_slug)
        if not old_map:
            return {"status": "NOT_FOUND", "message": f"Mapping '{mapping_id}' not found."}

        updates: Dict[str, Any] = {"status": decision.upper(), "notes": notes}
        if target_url:
            updates["target_url"] = target_url

        updated = self.mapping_repo.update_mapping(mapping_id, tenant_slug, **updates)
        self.change_repo.record_event(
            tenant_slug=tenant_slug,
            project_id=old_map["project_id"],
            event_type="KEYWORD_MAPPING_REVIEWED",
            object_type="KEYWORD_MAPPING",
            object_id=mapping_id,
            actor=actor,
            previous_value={"status": old_map["status"], "target_url": old_map.get("target_url")},
            new_value=updates,
            source="ANTIGRAVITY_CHAT"
        )
        return {"status": "SUCCESS", "mapping": updated}

    def get_keyword_url_map(self, tenant_slug: str, project_id: Optional[str] = None) -> Dict[str, Any]:
        mappings = self.mapping_repo.list_mappings(tenant_slug, project_id)
        cannibalization = KeywordMapper.detect_cannibalization(mappings)
        return {
            "status": "SUCCESS",
            "tenant_slug": tenant_slug,
            "total_mappings": len(mappings),
            "cannibalization_warnings": cannibalization,
            "mappings": mappings
        }

    # =========================================================================
    # Phase 4: Content Production Management
    # =========================================================================
    def create_content_item(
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
        notes: str = "",
        actor: str = "HUMAN_OPERATOR"
    ) -> Dict[str, Any]:
        item = self.content_repo.create_item(
            tenant_slug=tenant_slug,
            project_id=project_id,
            title=title,
            primary_keyword=primary_keyword,
            content_type=content_type,
            related_keywords=related_keywords,
            cluster_id=cluster_id,
            target_url=target_url,
            search_intent=search_intent,
            brief_data=brief_data,
            writer=writer,
            editor=editor,
            status=status,
            priority=priority,
            due_date=due_date,
            word_count=word_count,
            notes=notes
        )
        self.change_repo.record_event(
            tenant_slug=tenant_slug,
            project_id=project_id,
            event_type="CONTENT_CREATED",
            object_type="CONTENT",
            object_id=item["content_id"],
            actor=actor,
            previous_value=None,
            new_value={"title": title, "primary_keyword": primary_keyword, "status": status},
            source="ANTIGRAVITY_CHAT"
        )
        return {"status": "SUCCESS", "content_item": item}

    def update_content_status(
        self,
        content_id: str,
        tenant_slug: str,
        target_status: str,
        notes: str = "",
        actor: str = "HUMAN_OPERATOR"
    ) -> Dict[str, Any]:
        old_item = self.content_repo.get_item(content_id, tenant_slug)
        if not old_item:
            return {"status": "NOT_FOUND", "message": f"Content item '{content_id}' not found."}

        if not ContentManager.can_transition(old_item["status"], target_status):
            return {
                "status": "INVALID_TRANSITION",
                "message": f"Cannot transition content item from '{old_item['status']}' to '{target_status}'."
            }

        updates: Dict[str, Any] = {"status": target_status.upper()}
        if notes:
            updates["notes"] = notes

        updated = self.content_repo.update_item(content_id, tenant_slug, **updates)
        self.change_repo.record_event(
            tenant_slug=tenant_slug,
            project_id=old_item["project_id"],
            event_type="CONTENT_STATUS_CHANGED",
            object_type="CONTENT",
            object_id=content_id,
            actor=actor,
            previous_value={"status": old_item["status"]},
            new_value=updates,
            source="ANTIGRAVITY_CHAT"
        )
        return {"status": "SUCCESS", "content_item": updated}

    def get_content_backlog(
        self,
        tenant_slug: str,
        project_id: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        return self.content_repo.list_items(tenant_slug, project_id, status)

    # =========================================================================
    # Phase 5: Change History / Audit Trail
    # =========================================================================
    def get_project_change_history(
        self,
        tenant_slug: str,
        project_id: Optional[str] = None,
        object_type: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        return self.change_repo.list_events(tenant_slug, project_id, object_type=object_type, limit=limit)

    # =========================================================================
    # Phase 6: Client Communication Log
    # =========================================================================
    def log_client_communication(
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
        notes: str = "",
        actor: str = "HUMAN_OPERATOR"
    ) -> Dict[str, Any]:
        comm = self.comm_repo.log_communication(
            tenant_slug=tenant_slug,
            project_id=project_id,
            date=date,
            communication_type=communication_type,
            subject=subject,
            summary=summary,
            customer_request=customer_request,
            decision=decision,
            follow_up_task_id=follow_up_task_id,
            due_date=due_date,
            notes=notes
        )
        self.change_repo.record_event(
            tenant_slug=tenant_slug,
            project_id=project_id,
            event_type="COMMUNICATION_LOGGED",
            object_type="COMMUNICATION",
            object_id=comm["communication_id"],
            actor=actor,
            previous_value=None,
            new_value={"subject": subject, "type": communication_type, "date": date},
            source="ANTIGRAVITY_CHAT"
        )
        return {"status": "SUCCESS", "communication": comm}

    def get_client_communications(
        self,
        tenant_slug: str,
        project_id: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        return self.comm_repo.list_communications(tenant_slug, project_id, limit=limit)

    # =========================================================================
    # Phase 7: Global Shared Quota Overview
    # =========================================================================
    def get_global_quota_overview(self) -> Dict[str, Any]:
        from core.db.connection import get_db_connection
        with get_db_connection(self.workspace_root) as conn:
            cur = conn.execute("SELECT provider, daily_limit, current_usage, reset_at FROM quota_limits")
            limits_data = [dict(r) for r in cur.fetchall()]

            # Aggregate ledger by tenant
            cur = conn.execute(
                """
                SELECT tenant_slug, provider, COUNT(*) as tx_count, SUM(units) as total_units
                FROM quota_ledger
                WHERE status IN ('COMMITTED', 'RESERVED')
                GROUP BY tenant_slug, provider
                """
            )
            usage_by_tenant = [dict(r) for r in cur.fetchall()]

        return QuotaCalculator.evaluate_global_quotas(limits_data, usage_by_tenant)

    # =========================================================================
    # Phase 8: SEO Anomaly Detection
    # =========================================================================
    def detect_and_record_anomalies(
        self,
        tenant_slug: str,
        project_id: str,
        metric: str,
        baseline_val: float,
        comparison_val: float,
        detection_date: str,
        baseline_period: str,
        comparison_period: str
    ) -> Optional[Dict[str, Any]]:
        anomaly = AnomalyDetector.evaluate_metric_change(
            metric_name=metric,
            baseline_val=baseline_val,
            comparison_val=comparison_val,
            detection_date=detection_date,
            baseline_period=baseline_period,
            comparison_period=comparison_period
        )
        if anomaly:
            recorded = self.anomaly_repo.record_anomaly(
                tenant_slug=tenant_slug,
                project_id=project_id,
                metric=anomaly["metric"],
                detection_date=anomaly["detection_date"],
                baseline_period=anomaly["baseline_period"],
                comparison_period=anomaly["comparison_period"],
                observed_change=anomaly["observed_change"],
                confidence=anomaly["confidence"],
                evidence=anomaly["evidence"],
                possible_explanations=anomaly["possible_explanations"],
                recommended_investigation=anomaly["recommended_investigation"],
                status="NEW"
            )
            return recorded
        return None

    def get_seo_anomalies(
        self,
        tenant_slug: str,
        project_id: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        return self.anomaly_repo.list_anomalies(tenant_slug, project_id, status)

    # =========================================================================
    # Phase 9: SEO Quality Assurance
    # =========================================================================
    def run_project_quality_check(self, tenant_slug: str, project_id: Optional[str] = None) -> Dict[str, Any]:
        # Fetch keywords
        from core.db.connection import get_db_connection
        with get_db_connection(self.workspace_root, tenant_slug=tenant_slug) as conn:
            cur = conn.execute("SELECT keyword, data_provenance, search_volume FROM keywords_bank WHERE tenant_slug = ?", (tenant_slug.lower().strip(),))
            keywords = [dict(r) for r in cur.fetchall()]

        # Fetch mappings
        mappings = self.mapping_repo.list_mappings(tenant_slug, project_id)

        # Optional crawl findings check
        report_file = self.workspace_root / "tenants" / tenant_slug / "reports" / "seo_deliverable_report.md"
        has_report = report_file.exists()

        qa_result = QAEngine.run_full_project_qa(keywords, mappings)
        qa_result["tenant_slug"] = tenant_slug
        qa_result["has_deliverable_report"] = has_report
        return qa_result

    # =========================================================================
    # Phase 10: Monthly Performance Snapshots
    # =========================================================================
    def create_monthly_performance_report(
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
        summary_notes: str = ""
    ) -> Dict[str, Any]:
        # Count tasks and content completed in this month
        tasks = self.task_repo.list_tasks(tenant_slug, project_id, status="COMPLETED")
        tasks_count = len(tasks)
        content_items = self.content_repo.list_items(tenant_slug, project_id, status="PUBLISHED")
        content_count = len(content_items)

        snapshot = self.monthly_repo.upsert_snapshot(
            tenant_slug=tenant_slug,
            project_id=project_id,
            month_str=month_str,
            is_complete_month=is_complete_month,
            data_status=data_status,
            organic_clicks=organic_clicks,
            impressions=impressions,
            ctr=ctr,
            average_position=average_position,
            query_growth_pct=query_growth_pct,
            tasks_completed=tasks_count,
            content_published=content_count,
            content_updated=0,
            metrics={"organic_clicks": organic_clicks, "impressions": impressions},
            summary_notes=summary_notes
        )
        return {"status": "SUCCESS", "monthly_performance": snapshot}

    def get_monthly_performance_history(self, tenant_slug: str, project_id: Optional[str] = None) -> List[Dict[str, Any]]:
        return self.monthly_repo.list_snapshots(tenant_slug, project_id)
