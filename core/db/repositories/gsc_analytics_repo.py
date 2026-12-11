"""
SerpTect — Google Search Console Analytics Cache Repository
"""

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.db.repositories.base import BaseRepository


class GSCAnalyticsRepository(BaseRepository):
    """Persistent SQLite cache repository for Google Search Console analytics, inspections, and sitemaps."""

    _GSC_TABLES_DDL = """
    CREATE TABLE IF NOT EXISTS gsc_sync_snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        snapshot_key TEXT UNIQUE NOT NULL,
        tenant_slug TEXT NOT NULL,
        property_id TEXT NOT NULL,
        period_days INTEGER NOT NULL DEFAULT 14,
        country_filter TEXT NOT NULL DEFAULT 'ALL',
        device_filter TEXT NOT NULL DEFAULT 'ALL',
        date_from TEXT NOT NULL,
        date_to TEXT NOT NULL,
        prior_from TEXT NOT NULL,
        prior_to TEXT NOT NULL,
        data_through_date TEXT,
        last_synced_at TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'SUCCESS',
        summary_json TEXT
    );
    CREATE TABLE IF NOT EXISTS gsc_daily_series (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tenant_slug TEXT NOT NULL,
        property_id TEXT NOT NULL,
        metric_date TEXT NOT NULL,
        country_filter TEXT NOT NULL DEFAULT 'ALL',
        device_filter TEXT NOT NULL DEFAULT 'ALL',
        clicks INTEGER DEFAULT 0,
        impressions INTEGER DEFAULT 0,
        ctr REAL DEFAULT 0.0,
        position REAL DEFAULT 0.0,
        updated_at TEXT NOT NULL,
        UNIQUE(tenant_slug, property_id, metric_date, country_filter, device_filter)
    );
    CREATE TABLE IF NOT EXISTS gsc_dimension_metrics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        snapshot_key TEXT NOT NULL,
        tenant_slug TEXT NOT NULL,
        property_id TEXT NOT NULL,
        period_role TEXT NOT NULL,
        dim_type TEXT NOT NULL,
        dim_key TEXT NOT NULL,
        secondary_key TEXT NOT NULL DEFAULT '',
        clicks INTEGER DEFAULT 0,
        impressions INTEGER DEFAULT 0,
        ctr REAL DEFAULT 0.0,
        position REAL DEFAULT 0.0,
        updated_at TEXT NOT NULL,
        UNIQUE(snapshot_key, period_role, dim_type, dim_key, secondary_key)
    );
    CREATE TABLE IF NOT EXISTS gsc_url_inspections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tenant_slug TEXT NOT NULL,
        property_id TEXT NOT NULL,
        url TEXT NOT NULL,
        indexing_state TEXT,
        coverage_state TEXT,
        last_crawl_time TEXT,
        crawled_as TEXT,
        google_canonical TEXT,
        user_declared_canonical TEXT,
        robots_state TEXT,
        status TEXT NOT NULL DEFAULT 'SUCCESS',
        inspected_at TEXT NOT NULL,
        raw_json TEXT,
        UNIQUE(tenant_slug, property_id, url)
    );
    CREATE TABLE IF NOT EXISTS gsc_sitemaps_cache (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tenant_slug TEXT NOT NULL,
        property_id TEXT NOT NULL,
        path TEXT NOT NULL,
        last_submitted TEXT,
        is_pending INTEGER DEFAULT 0,
        is_sitemaps_index INTEGER DEFAULT 0,
        last_downloaded TEXT,
        warnings INTEGER DEFAULT 0,
        errors INTEGER DEFAULT 0,
        contents_json TEXT,
        synced_at TEXT NOT NULL,
        UNIQUE(tenant_slug, property_id, path)
    );
    CREATE INDEX IF NOT EXISTS idx_gsc_daily_series_lookup ON gsc_daily_series(tenant_slug, property_id, country_filter, device_filter, metric_date);
    CREATE INDEX IF NOT EXISTS idx_gsc_dim_metrics_lookup ON gsc_dimension_metrics(snapshot_key, period_role, dim_type);
    CREATE INDEX IF NOT EXISTS idx_gsc_inspections_lookup ON gsc_url_inspections(tenant_slug, property_id, inspected_at);
    """

    def _ensure_tables(self, conn: sqlite3.Connection) -> None:
        conn.executescript(self._GSC_TABLES_DDL)

    def get_snapshot(self, tenant_slug: str, snapshot_key: str) -> Optional[Dict[str, Any]]:
        clean = tenant_slug.lower().strip()
        with self._conn(clean) as conn:
            self._ensure_tables(conn)
            cur = conn.execute(
                "SELECT * FROM gsc_sync_snapshots WHERE tenant_slug = ? AND snapshot_key = ?",
                (clean, snapshot_key),
            )
            row = cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["summary"] = json.loads(d.get("summary_json") or "{}")
            return d

    def upsert_snapshot(
        self,
        tenant_slug: str,
        snapshot_key: str,
        property_id: str,
        period_days: int,
        country_filter: str,
        device_filter: str,
        date_from: str,
        date_to: str,
        prior_from: str,
        prior_to: str,
        data_through_date: Optional[str],
        status: str,
        summary: Dict[str, Any],
    ) -> None:
        clean = tenant_slug.lower().strip()
        now = datetime.now(timezone.utc).isoformat()
        with self._conn(clean) as conn:
            self._ensure_tables(conn)
            conn.execute(
                """
                INSERT INTO gsc_sync_snapshots (
                    snapshot_key, tenant_slug, property_id, period_days, country_filter, device_filter,
                    date_from, date_to, prior_from, prior_to, data_through_date, last_synced_at, status, summary_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(snapshot_key) DO UPDATE SET
                    property_id = excluded.property_id,
                    date_from = excluded.date_from,
                    date_to = excluded.date_to,
                    prior_from = excluded.prior_from,
                    prior_to = excluded.prior_to,
                    data_through_date = excluded.data_through_date,
                    last_synced_at = excluded.last_synced_at,
                    status = excluded.status,
                    summary_json = excluded.summary_json
                """,
                (
                    snapshot_key, clean, property_id, period_days, country_filter, device_filter,
                    date_from, date_to, prior_from, prior_to, data_through_date, now, status,
                    json.dumps(summary or {}, ensure_ascii=False),
                ),
            )

    def upsert_daily_series(
        self,
        tenant_slug: str,
        property_id: str,
        country_filter: str,
        device_filter: str,
        rows: List[Dict[str, Any]],
    ) -> int:
        clean = tenant_slug.lower().strip()
        now = datetime.now(timezone.utc).isoformat()
        with self._conn(clean) as conn:
            self._ensure_tables(conn)
            payload = []
            for r in rows:
                d_str = r.get("date") or (r.get("keys", [""])[0] if r.get("keys") else "")
                if not d_str:
                    continue
                payload.append((
                    clean,
                    property_id,
                    d_str,
                    country_filter,
                    device_filter,
                    int(round(float(r.get("clicks", 0)))),
                    int(round(float(r.get("impressions", 0)))),
                    float(r.get("ctr", 0.0)),
                    float(r.get("position", 0.0)),
                    now,
                ))
            if payload:
                conn.executemany(
                    """
                    INSERT INTO gsc_daily_series (
                        tenant_slug, property_id, metric_date, country_filter, device_filter,
                        clicks, impressions, ctr, position, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(tenant_slug, property_id, metric_date, country_filter, device_filter) DO UPDATE SET
                        clicks = excluded.clicks,
                        impressions = excluded.impressions,
                        ctr = excluded.ctr,
                        position = excluded.position,
                        updated_at = excluded.updated_at
                    """,
                    payload,
                )
            return len(payload)

    def get_daily_series(
        self,
        tenant_slug: str,
        property_id: str,
        date_from: str,
        date_to: str,
        country_filter: str = "ALL",
        device_filter: str = "ALL",
    ) -> List[Dict[str, Any]]:
        clean = tenant_slug.lower().strip()
        with self._conn(clean) as conn:
            self._ensure_tables(conn)
            cur = conn.execute(
                """
                SELECT metric_date AS date, clicks, impressions, ctr, position
                FROM gsc_daily_series
                WHERE tenant_slug = ? AND property_id = ? AND country_filter = ? AND device_filter = ?
                  AND metric_date >= ? AND metric_date <= ?
                ORDER BY metric_date ASC
                """,
                (clean, property_id, country_filter, device_filter, date_from, date_to),
            )
            return [dict(r) for r in cur.fetchall()]

    def get_recent_daily_series(
        self,
        tenant_slug: str,
        property_id: str,
        limit: int = 120,
        country_filter: str = "ALL",
        device_filter: str = "ALL",
    ) -> List[Dict[str, Any]]:
        clean = tenant_slug.lower().strip()
        with self._conn(clean) as conn:
            self._ensure_tables(conn)
            cur = conn.execute(
                """
                SELECT metric_date AS date, clicks, impressions, ctr, position
                FROM gsc_daily_series
                WHERE tenant_slug = ? AND property_id = ? AND country_filter = ? AND device_filter = ?
                ORDER BY metric_date DESC
                LIMIT ?
                """,
                (clean, property_id, country_filter, device_filter, limit),
            )
            rows = [dict(r) for r in cur.fetchall()]
            rows.reverse()
            return rows

    def replace_dimension_metrics(
        self,
        tenant_slug: str,
        property_id: str,
        snapshot_key: str,
        period_role: str,
        dim_type: str,
        rows: List[Dict[str, Any]],
    ) -> int:
        clean = tenant_slug.lower().strip()
        now = datetime.now(timezone.utc).isoformat()
        with self._conn(clean) as conn:
            self._ensure_tables(conn)
            conn.execute(
                "DELETE FROM gsc_dimension_metrics WHERE snapshot_key = ? AND period_role = ? AND dim_type = ?",
                (snapshot_key, period_role, dim_type),
            )
            payload = []
            for r in rows:
                keys = r.get("keys") or []
                dim_key = str(r.get("dim_key") or (keys[0] if len(keys) > 0 else "")).strip()
                secondary_key = str(r.get("secondary_key") or (keys[1] if len(keys) > 1 else "")).strip()
                if not dim_key:
                    continue
                payload.append((
                    snapshot_key,
                    clean,
                    property_id,
                    period_role,
                    dim_type,
                    dim_key,
                    secondary_key,
                    int(round(float(r.get("clicks", 0)))),
                    int(round(float(r.get("impressions", 0)))),
                    float(r.get("ctr", 0.0)),
                    float(r.get("position", 0.0)),
                    now,
                ))
            if payload:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO gsc_dimension_metrics (
                        snapshot_key, tenant_slug, property_id, period_role, dim_type,
                        dim_key, secondary_key, clicks, impressions, ctr, position, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    payload,
                )
            return len(payload)

    def get_dimension_metrics(
        self,
        tenant_slug: str,
        snapshot_key: str,
        period_role: str,
        dim_type: str,
    ) -> List[Dict[str, Any]]:
        clean = tenant_slug.lower().strip()
        with self._conn(clean) as conn:
            self._ensure_tables(conn)
            cur = conn.execute(
                """
                SELECT dim_key, secondary_key, clicks, impressions, ctr, position
                FROM gsc_dimension_metrics
                WHERE snapshot_key = ? AND period_role = ? AND dim_type = ?
                ORDER BY clicks DESC, impressions DESC
                """,
                (snapshot_key, period_role, dim_type),
            )
            return [dict(r) for r in cur.fetchall()]

    def upsert_url_inspection(self, tenant_slug: str, property_id: str, inspection: Dict[str, Any]) -> None:
        clean = tenant_slug.lower().strip()
        now = datetime.now(timezone.utc).isoformat()
        with self._conn(clean) as conn:
            self._ensure_tables(conn)
            conn.execute(
                """
                INSERT INTO gsc_url_inspections (
                    tenant_slug, property_id, url, indexing_state, coverage_state,
                    last_crawl_time, crawled_as, google_canonical, user_declared_canonical,
                    robots_state, status, inspected_at, raw_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(tenant_slug, property_id, url) DO UPDATE SET
                    indexing_state = excluded.indexing_state,
                    coverage_state = excluded.coverage_state,
                    last_crawl_time = excluded.last_crawl_time,
                    crawled_as = excluded.crawled_as,
                    google_canonical = excluded.google_canonical,
                    user_declared_canonical = excluded.user_declared_canonical,
                    robots_state = excluded.robots_state,
                    status = excluded.status,
                    inspected_at = excluded.inspected_at,
                    raw_json = excluded.raw_json
                """,
                (
                    clean,
                    property_id,
                    inspection.get("inspection_url") or inspection.get("url") or "",
                    inspection.get("indexing_state", "UNKNOWN"),
                    inspection.get("coverage_state", "UNKNOWN"),
                    inspection.get("last_crawl_time"),
                    inspection.get("crawled_as"),
                    inspection.get("google_canonical"),
                    inspection.get("user_declared_canonical"),
                    inspection.get("robots_information") or inspection.get("robots_state"),
                    inspection.get("status", "SUCCESS"),
                    inspection.get("checked_at") or now,
                    json.dumps(inspection, ensure_ascii=False),
                ),
            )

    def list_url_inspections(self, tenant_slug: str, property_id: str, limit: int = 500) -> List[Dict[str, Any]]:
        clean = tenant_slug.lower().strip()
        with self._conn(clean) as conn:
            self._ensure_tables(conn)
            cur = conn.execute(
                """
                SELECT url, indexing_state, coverage_state, last_crawl_time, crawled_as,
                       google_canonical, user_declared_canonical, robots_state, status, inspected_at
                FROM gsc_url_inspections
                WHERE tenant_slug = ? AND property_id = ?
                ORDER BY inspected_at DESC
                LIMIT ?
                """,
                (clean, property_id, limit),
            )
            return [dict(r) for r in cur.fetchall()]

    def replace_sitemaps(self, tenant_slug: str, property_id: str, sitemaps: List[Dict[str, Any]]) -> None:
        clean = tenant_slug.lower().strip()
        now = datetime.now(timezone.utc).isoformat()
        with self._conn(clean) as conn:
            self._ensure_tables(conn)
            conn.execute(
                "DELETE FROM gsc_sitemaps_cache WHERE tenant_slug = ? AND property_id = ?",
                (clean, property_id),
            )
            payload = []
            for sm in sitemaps:
                payload.append((
                    clean,
                    property_id,
                    sm.get("path", ""),
                    sm.get("lastSubmitted"),
                    1 if sm.get("isPending") else 0,
                    1 if sm.get("isSitemapsIndex") else 0,
                    sm.get("lastDownloaded"),
                    int(sm.get("warnings") or 0),
                    int(sm.get("errors") or 0),
                    json.dumps(sm.get("contents") or [], ensure_ascii=False),
                    now,
                ))
            if payload:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO gsc_sitemaps_cache (
                        tenant_slug, property_id, path, last_submitted, is_pending,
                        is_sitemaps_index, last_downloaded, warnings, errors, contents_json, synced_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    payload,
                )

    def list_sitemaps(self, tenant_slug: str, property_id: str) -> List[Dict[str, Any]]:
        clean = tenant_slug.lower().strip()
        with self._conn(clean) as conn:
            self._ensure_tables(conn)
            cur = conn.execute(
                "SELECT * FROM gsc_sitemaps_cache WHERE tenant_slug = ? AND property_id = ? ORDER BY path ASC",
                (clean, property_id),
            )
            res = []
            for r in cur.fetchall():
                d = dict(r)
                d["contents"] = json.loads(d.get("contents_json") or "[]")
                res.append(d)
            return res
