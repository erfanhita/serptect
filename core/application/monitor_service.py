"""
SerpTect — Scheduled SEO Watchlist & Regression Alert Service
Stores watched URLs and baselines inside each tenant's isolated SQLite DB,
re-checks them through the SSRF-guarded live auditor, and records concrete
regressions (status changes, lost canonical, added noindex, H1 drops, GEO drops).
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.db.connection import get_tenant_db_connection
from core.providers.provenance import DataProvenance


class AuditMonitorService:
    """Manages watched URLs, baseline snapshots, and SEO regression alerts per tenant."""

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()

    def _ensure_schema(self, conn) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS monitor_targets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_slug TEXT NOT NULL,
                url TEXT NOT NULL,
                cadence TEXT DEFAULT 'weekly',
                last_status INTEGER,
                last_title TEXT,
                last_canonical TEXT,
                last_h1 TEXT,
                last_robots TEXT,
                last_geo_score INTEGER,
                last_checked_at TEXT,
                UNIQUE(tenant_slug, url)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS monitor_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_slug TEXT NOT NULL,
                url TEXT NOT NULL,
                severity TEXT NOT NULL,
                alert_type TEXT NOT NULL,
                message TEXT NOT NULL,
                detected_at TEXT NOT NULL
            )
            """
        )

    def add_target(self, tenant_slug: str, url: str, cadence: str = "weekly") -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        target_url = (url or "").strip()
        if not target_url.startswith(("http://", "https://")):
            target_url = "https://" + target_url
        cad = cadence.lower().strip() if cadence.lower().strip() in ("daily", "weekly", "monthly") else "weekly"

        with get_tenant_db_connection(clean, self.workspace_root) as conn:
            self._ensure_schema(conn)
            conn.execute(
                "INSERT OR REPLACE INTO monitor_targets (tenant_slug, url, cadence) VALUES (?, ?, ?)",
                (clean, target_url, cad),
            )
            conn.commit()
        return {"status": "SUCCESS", "tenant_slug": clean, "url": target_url, "cadence": cad}

    def list_targets(self, tenant_slug: str) -> Dict[str, Any]:
        clean = tenant_slug.lower().strip()
        with get_tenant_db_connection(clean, self.workspace_root) as conn:
            self._ensure_schema(conn)
            targets = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM monitor_targets WHERE tenant_slug = ? ORDER BY url", (clean,)
                ).fetchall()
            ]
            alerts = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM monitor_alerts WHERE tenant_slug = ? ORDER BY id DESC LIMIT 100", (clean,)
                ).fetchall()
            ]
        return {
            "status": "SUCCESS",
            "tenant_slug": clean,
            "targets": targets,
            "alerts": alerts,
            "data_provenance": DataProvenance.FIELD_OBSERVED.value,
        }

    def compare_and_record(self, tenant_slug: str, url: str, current_report: Dict[str, Any]) -> List[Dict[str, str]]:
        """Compares a freshly audited report dict against stored baseline and records regressions."""
        clean = tenant_slug.lower().strip()
        onpage = current_report.get("onpage") or {}
        geo = current_report.get("geo") or {}
        cur_status = int(current_report.get("status_code") or 0)
        cur_title = str(onpage.get("title") or "")
        cur_canon = str(onpage.get("canonical") or "")
        cur_h1 = " | ".join(onpage.get("h1") or [])
        cur_robots = str(onpage.get("robots_meta") or "")
        cur_geo = int(geo.get("score")) if geo and geo.get("score") is not None else None
        now_iso = datetime.now(timezone.utc).isoformat()

        new_alerts: List[Dict[str, str]] = []
        with get_tenant_db_connection(clean, self.workspace_root) as conn:
            self._ensure_schema(conn)
            row = conn.execute(
                "SELECT * FROM monitor_targets WHERE tenant_slug = ? AND url = ?",
                (clean, url),
            ).fetchone()
            if row and row["last_checked_at"]:
                prev = dict(row)
                if prev["last_status"] == 200 and cur_status >= 400:
                    new_alerts.append({"severity": "CRITICAL", "alert_type": "STATUS_REGRESSION", "message": f"HTTP status changed from 200 to {cur_status}."})
                if prev["last_canonical"] and not cur_canon:
                    new_alerts.append({"severity": "HIGH", "alert_type": "CANONICAL_REMOVED", "message": f"Canonical removed (was {prev['last_canonical']})."})
                elif prev["last_canonical"] and cur_canon and prev["last_canonical"] != cur_canon:
                    new_alerts.append({"severity": "MEDIUM", "alert_type": "CANONICAL_CHANGED", "message": f"Canonical changed from {prev['last_canonical']} to {cur_canon}."})
                if "noindex" not in (prev["last_robots"] or "").lower() and "noindex" in cur_robots.lower():
                    new_alerts.append({"severity": "CRITICAL", "alert_type": "NOINDEX_ADDED", "message": f"Meta robots gained noindex ({cur_robots})."})
                if prev["last_h1"] and not cur_h1:
                    new_alerts.append({"severity": "HIGH", "alert_type": "H1_REMOVED", "message": f"H1 removed (was '{prev['last_h1']}')."})
                if prev["last_geo_score"] is not None and cur_geo is not None and (prev["last_geo_score"] - cur_geo) >= 10:
                    new_alerts.append({"severity": "MEDIUM", "alert_type": "GEO_DROP", "message": f"GEO score dropped from {prev['last_geo_score']} to {cur_geo}."})

                for a in new_alerts:
                    conn.execute(
                        "INSERT INTO monitor_alerts (tenant_slug, url, severity, alert_type, message, detected_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (clean, url, a["severity"], a["alert_type"], a["message"], now_iso),
                    )

            conn.execute(
                """
                INSERT OR REPLACE INTO monitor_targets
                    (tenant_slug, url, cadence, last_status, last_title, last_canonical, last_h1, last_robots, last_geo_score, last_checked_at)
                VALUES (?, ?, COALESCE((SELECT cadence FROM monitor_targets WHERE tenant_slug=? AND url=?), 'weekly'), ?, ?, ?, ?, ?, ?, ?)
                """,
                (clean, url, clean, url, cur_status, cur_title, cur_canon, cur_h1, cur_robots, cur_geo, now_iso),
            )
            conn.commit()

        return new_alerts

    def run_checks(self, tenant_slug: str, allow_localhost: bool = False) -> Dict[str, Any]:
        """Runs live SSRF-guarded checks across all monitored URLs for a tenant."""
        from core.cli import run_live_audit

        data = self.list_targets(tenant_slug)
        checked = 0
        total_new_alerts: List[Dict[str, Any]] = []
        for t in data["targets"]:
            url = t["url"]
            try:
                report = run_live_audit(url, include_geo=True, timeout=15.0, allow_localhost=allow_localhost)
                alerts = self.compare_and_record(tenant_slug, url, report)
                for a in alerts:
                    total_new_alerts.append({"url": url, **a})
                checked += 1
            except Exception as exc:
                total_new_alerts.append({"url": url, "severity": "HIGH", "alert_type": "CHECK_FAILED", "message": str(exc)})
        return {
            "status": "SUCCESS",
            "tenant_slug": tenant_slug,
            "checked_count": checked,
            "new_alerts_count": len(total_new_alerts),
            "new_alerts": total_new_alerts,
        }
