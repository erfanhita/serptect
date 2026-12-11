"""
Deliverable Reporting & Versioning Use Cases
"""

from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path
import shutil
from typing import Dict, Any, List, Optional

from core.db.repository import (
    ArtifactRepository,
    AuditRepository,
    AnomalyRepository,
    MonthlyPerformanceRepository,
)
from core.pipeline import SEOPipeline
from core.providers.gsc_provider import GSCProvider


class ReportingUseCases:
    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.artifact_repo = ArtifactRepository(workspace_root=self.workspace_root)
        self.audit_repo = AuditRepository(workspace_root=self.workspace_root)

    def generate_report(self, client_slug: str) -> Dict[str, Any]:
        pipeline = SEOPipeline(workspace_root=self.workspace_root, client_slug=client_slug, mock_crawl=True)
        summary = pipeline.execute()

        report_file = self.workspace_root / "tenants" / client_slug / "reports" / "seo_deliverable_report.md"
        report_text = report_file.read_text(encoding="utf-8") if report_file.exists() else ""
        content_hash = hashlib.sha256(report_text.encode("utf-8")).hexdigest()

        self.artifact_repo.record_artifact(
            tenant_slug=client_slug,
            project_id=f"prj_{client_slug}_001",
            artifact_type="DELIVERABLE_REPORT",
            file_path=str(report_file),
            content_hash=content_hash,
            version=1,
            change_summary="Initial deliverable report generation"
        )

        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "report_path": str(report_file),
            "content_hash": content_hash,
            "pipeline_summary": summary
        }

    def get_latest_report(self, client_slug: str) -> Dict[str, Any]:
        reports_dir = self.workspace_root / "tenants" / client_slug / "reports"
        main_report = reports_dir / "seo_deliverable_report.md"
        if not main_report.exists():
            return {"status": "NOT_FOUND", "message": f"Report not found for tenant '{client_slug}'"}

        text = main_report.read_text(encoding="utf-8")
        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "report_path": str(main_report),
            "report_markdown": text,
            "total_lines": len(text.splitlines())
        }

    def create_report_version(self, client_slug: str, change_summary: str) -> Dict[str, Any]:
        reports_dir = self.workspace_root / "tenants" / client_slug / "reports"
        main_report = reports_dir / "seo_deliverable_report.md"
        if not main_report.exists():
            return {"status": "NOT_FOUND", "message": "Base report does not exist"}

        latest = self.artifact_repo.get_latest_version(client_slug, "DELIVERABLE_REPORT")
        new_v = (latest["version"] + 1) if latest else 2
        backup_file = reports_dir / f"seo_deliverable_report_v{new_v}.md"

        shutil.copy2(main_report, backup_file)
        content_hash = hashlib.sha256(backup_file.read_bytes()).hexdigest()

        self.artifact_repo.record_artifact(
            tenant_slug=client_slug,
            project_id=f"prj_{client_slug}_001",
            artifact_type="DELIVERABLE_REPORT",
            file_path=str(backup_file),
            content_hash=content_hash,
            version=new_v,
            change_summary=change_summary,
            parent_version=latest["version"] if latest else 1
        )

        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "new_version": new_v,
            "archived_path": str(backup_file),
            "change_summary": change_summary
        }

    def list_report_versions(self, client_slug: str) -> Dict[str, Any]:
        reports_dir = self.workspace_root / "tenants" / client_slug / "reports"
        files = list(reports_dir.glob("seo_deliverable_report*.md"))
        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "version_files": [str(f.name) for f in files]
        }

    def compare_report_versions(self, client_slug: str, v1: int = 1, v2: int = 2) -> Dict[str, Any]:
        reports_dir = self.workspace_root / "tenants" / client_slug / "reports"
        f1 = reports_dir / f"seo_deliverable_report_v{v1}.md" if v1 > 1 else reports_dir / "seo_deliverable_report.md"
        f2 = reports_dir / f"seo_deliverable_report_v{v2}.md" if v2 > 1 else reports_dir / "seo_deliverable_report.md"

        if not f1.exists() or not f2.exists():
            return {"status": "NOT_FOUND", "message": "One or both report versions do not exist"}

        lines1 = f1.read_text(encoding="utf-8").splitlines()
        lines2 = f2.read_text(encoding="utf-8").splitlines()
        diff = list(difflib.unified_diff(lines1, lines2, fromfile=f"v{v1}", tofile=f"v{v2}"))

        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "v1": v1,
            "v2": v2,
            "diff_lines_count": len(diff),
            "diff": "\n".join(diff[:50])
        }

    def sync_gsc_performance_and_anomalies(
        self,
        client_slug: str,
        project_id: str = "",
        daily_rows: Optional[List[Dict[str, Any]]] = None,
        query_page_rows: Optional[List[Dict[str, Any]]] = None,
        current_period_pages: Optional[List[Dict[str, Any]]] = None,
        prior_period_pages: Optional[List[Dict[str, Any]]] = None,
        month_str: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Synchronizes Google Search Console performance data, runs HHI cannibalization,
        weekday Z-score click anomalies, and Content Decay analysis, auto-recording
        findings into SQLite seo_anomalies and monthly_performance tables.
        """
        pid = project_id or f"prj_{client_slug}_001"
        target_month = month_str or datetime.now(timezone.utc).strftime("%Y-%m")
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        anomaly_repo = AnomalyRepository(workspace_root=self.workspace_root)
        monthly_repo = MonthlyPerformanceRepository(workspace_root=self.workspace_root)

        recorded_anomalies = []

        # 1. Weekday Z-Score Click Anomalies
        if daily_rows:
            weekday_anomalies = GSCProvider.detect_weekday_zscore_anomalies(daily_rows)
            for wa in weekday_anomalies:
                try:
                    rec = anomaly_repo.record_anomaly(
                        tenant_slug=client_slug,
                        project_id=pid,
                        metric="CLICKS",
                        detection_date=wa.get("date", today_str),
                        baseline_period=f"Weekday {wa.get('weekday')} Baseline",
                        comparison_period=wa.get("date", today_str),
                        observed_change=wa.get("z_score", 0.0),
                        confidence=0.95,
                        evidence=f"Click Anomaly {wa.get('anomaly_type')}: Clicks={wa.get('clicks')} vs Mean={wa.get('weekday_mean')} (Z={wa.get('z_score')})",
                        possible_explanations="Unusual traffic shift or algorithmic ranking fluctuation on specific weekday",
                        recommended_investigation="Check top queries and landing page changes for this date in GSC",
                        status="NEW"
                    )
                    recorded_anomalies.append(rec)
                except Exception:
                    pass

        # 2. Query Cannibalization HHI Analysis
        hhi_results = {}
        if query_page_rows:
            hhi_results = GSCProvider.calculate_query_cannibalization_hhi(query_page_rows)
            for q, h_info in hhi_results.items():
                if h_info.get("risk_level") == "HIGH_CANNIBALIZATION_RISK":
                    try:
                        rec = anomaly_repo.record_anomaly(
                            tenant_slug=client_slug,
                            project_id=pid,
                            metric="CANNIBALIZATION_HHI",
                            detection_date=today_str,
                            baseline_period="Target 1 URL",
                            comparison_period=f"{h_info.get('pages_competing_count')} URLs",
                            observed_change=h_info.get("hhi_index", 0.0),
                            confidence=0.88,
                            evidence=f"Query '{q}' cannibalized across {h_info.get('pages_competing_count')} pages with HHI={h_info.get('hhi_index')}",
                            possible_explanations="Multiple internal landing pages competing for identical search intent",
                            recommended_investigation="Designate clear canonical page and consolidate internal anchor texts",
                            status="NEW"
                        )
                        recorded_anomalies.append(rec)
                    except Exception:
                        pass

        # 3. Content Decay Detection
        decay_results = []
        if current_period_pages and prior_period_pages:
            decay_results = GSCProvider.detect_content_decay(
                current_period_rows=current_period_pages,
                prior_period_rows=prior_period_pages,
                clicks_drop_ratio=0.20,
                position_drop_threshold=2.0
            )
            for dec in decay_results:
                try:
                    rec = anomaly_repo.record_anomaly(
                        tenant_slug=client_slug,
                        project_id=pid,
                        metric="ORGANIC_DECAY",
                        detection_date=today_str,
                        baseline_period="Prior Period",
                        comparison_period="Current Period",
                        observed_change=-dec.get("drop_percentage", 0.0),
                        confidence=0.90,
                        evidence=f"URL '{dec.get('url')}' lost {dec.get('drop_percentage')}% clicks and position dropped by {dec.get('position_worsened_by')}",
                        possible_explanations="Outdated content freshness, loss of backlinks, or competitor content upgrades",
                        recommended_investigation="Review content brief, update entities and refresh headings with recent information",
                        status="NEW"
                    )
                    recorded_anomalies.append(rec)
                except Exception:
                    pass

        # 4. Upsert Monthly Performance Snapshot
        total_clicks = 0
        total_impressions = 0
        avg_pos_weighted = 0.0

        if daily_rows:
            total_clicks = int(sum(float(r.get("clicks", 0)) for r in daily_rows))
            total_impressions = int(sum(float(r.get("impressions", 0)) for r in daily_rows))
        elif current_period_pages:
            total_clicks = int(sum(float(r.get("clicks", 0)) for r in current_period_pages))
            total_impressions = int(sum(float(r.get("impressions", 0)) for r in current_period_pages))

        ctr = round((total_clicks / max(total_impressions, 1)) * 100.0, 2)
        if current_period_pages:
            valid_pos = [float(p.get("position", 0)) for p in current_period_pages if float(p.get("position", 0)) > 0]
            avg_pos_weighted = round(sum(valid_pos) / max(len(valid_pos), 1), 1)

        snapshot = monthly_repo.upsert_snapshot(
            tenant_slug=client_slug,
            project_id=pid,
            month_str=target_month,
            is_complete_month=True,
            data_status="MEASURED",
            organic_clicks=total_clicks,
            impressions=total_impressions,
            ctr=ctr,
            average_position=avg_pos_weighted,
            summary_notes=f"Auto-synced via GSCProvider: {len(recorded_anomalies)} anomalies detected."
        )

        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "project_id": pid,
            "month_str": target_month,
            "anomalies_recorded_count": len(recorded_anomalies),
            "anomalies": recorded_anomalies,
            "cannibalization_queries_count": len([q for q, h in hhi_results.items() if h.get("risk_level") == "HIGH_CANNIBALIZATION_RISK"]),
            "content_decay_count": len(decay_results),
            "snapshot": snapshot,
        }
