"""
SerpTect — Crawl Persistence Repository & Reversible Schema Migration
Stores multi-run crawl histories, pages, link graphs, redirect chains, and technical issues
in isolated per-tenant SQLite WAL databases, enabling fast pagination and Crawl Diff.
"""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.db.connection import get_tenant_db_connection
from core.db.schema import CREATE_CRAWL_TABLES_SQL

CRAWL_SCHEMA_VERSION = "v2_crawl_tables"
CRAWL_TABLE_NAMES = (
    "crawl_issues",
    "crawl_redirects",
    "crawl_links",
    "crawled_pages",
    "crawl_runs",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_crawl_schema(conn: sqlite3.Connection) -> bool:
    """
    Idempotently ensures crawl tables and indices exist in a tenant SQLite DB
    without disturbing any existing tables or records.
    Returns True if migration was newly applied, False if already present.
    """
    cur = conn.cursor()
    cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='crawl_runs'"
    )
    has_crawl_runs = cur.fetchone() is not None
    cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
    )
    has_migrations = cur.fetchone() is not None

    if has_crawl_runs and has_migrations:
        cur.execute(
            "SELECT 1 FROM schema_migrations WHERE version = ?",
            (CRAWL_SCHEMA_VERSION,),
        )
        if cur.fetchone() is not None:
            return False

    with conn:
        conn.executescript(CREATE_CRAWL_TABLES_SQL)
        conn.execute(
            """
            INSERT OR IGNORE INTO schema_migrations (version, name, applied_at)
            VALUES (?, ?, ?)
            """,
            (
                CRAWL_SCHEMA_VERSION,
                "Add crawl_runs, crawled_pages, crawl_links, crawl_redirects, crawl_issues",
                _now_iso(),
            ),
        )
    return True


def rollback_crawl_schema(conn: sqlite3.Connection) -> None:
    """
    Safely rolls back ONLY the v2 crawl tables from a tenant database.
    Leaves all pre-existing tenant tables and data completely intact.
    """
    with conn:
        for tbl in CRAWL_TABLE_NAMES:
            conn.execute(f"DROP TABLE IF EXISTS {tbl};")
        try:
            conn.execute(
                "DELETE FROM schema_migrations WHERE version = ?;",
                (CRAWL_SCHEMA_VERSION,),
            )
        except sqlite3.OperationalError:
            pass


class CrawlRepository:
    """SQLite WAL repository for crawl runs, pages, link edges, redirects, issues, and diffs."""

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = workspace_root

    def _conn(self, tenant_slug: str) -> sqlite3.Connection:
        return get_tenant_db_connection(tenant_slug, self.workspace_root)

    # ------------------------------------------------------------------
    # Crawl Runs Lifecycle
    # ------------------------------------------------------------------
    def create_run(
        self,
        run_id: str,
        tenant_slug: str,
        engine: str,
        start_url: str,
        config: Optional[Dict[str, Any]] = None,
        job_dir: Optional[str] = None,
        pid: Optional[int] = None,
        status: str = "RUNNING",
    ) -> Dict[str, Any]:
        started_at = _now_iso()
        conn = self._conn(tenant_slug)
        try:
            with conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO crawl_runs
                    (run_id, tenant_slug, engine, start_url, status, config_json, job_dir, pid, started_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        tenant_slug,
                        engine,
                        start_url,
                        status,
                        json.dumps(config or {}, ensure_ascii=False),
                        job_dir,
                        pid,
                        started_at,
                    ),
                )
            return {
                "run_id": run_id,
                "tenant_slug": tenant_slug,
                "engine": engine,
                "start_url": start_url,
                "status": status,
                "started_at": started_at,
            }
        finally:
            conn.close()

    def update_run(
        self,
        tenant_slug: str,
        run_id: str,
        status: Optional[str] = None,
        pid: Optional[int] = None,
        urls_discovered: Optional[int] = None,
        urls_crawled: Optional[int] = None,
        issues_count: Optional[int] = None,
        summary: Optional[Dict[str, Any]] = None,
        error_message: Optional[str] = None,
        mark_completed: bool = False,
    ) -> None:
        fields: List[str] = []
        values: List[Any] = []
        if status is not None:
            fields.append("status = ?")
            values.append(status)
        if pid is not None:
            fields.append("pid = ?")
            values.append(pid)
        if urls_discovered is not None:
            fields.append("urls_discovered = ?")
            values.append(urls_discovered)
        if urls_crawled is not None:
            fields.append("urls_crawled = ?")
            values.append(urls_crawled)
        if issues_count is not None:
            fields.append("issues_count = ?")
            values.append(issues_count)
        if summary is not None:
            fields.append("summary_json = ?")
            values.append(json.dumps(summary, ensure_ascii=False))
        if error_message is not None:
            fields.append("error_message = ?")
            values.append(error_message)
        if mark_completed:
            fields.append("completed_at = ?")
            values.append(_now_iso())

        if not fields:
            return

        values.append(run_id)
        conn = self._conn(tenant_slug)
        try:
            with conn:
                conn.execute(
                    f"UPDATE crawl_runs SET {', '.join(fields)} WHERE run_id = ?",
                    values,
                )
        finally:
            conn.close()

    def get_run(self, tenant_slug: str, run_id: str) -> Optional[Dict[str, Any]]:
        conn = self._conn(tenant_slug)
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM crawl_runs WHERE run_id = ?", (run_id,))
            row = cur.fetchone()
            return self._row_to_run(row) if row else None
        finally:
            conn.close()

    def list_runs(self, tenant_slug: str, limit: int = 20) -> List[Dict[str, Any]]:
        conn = self._conn(tenant_slug)
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT * FROM crawl_runs
                WHERE tenant_slug = ?
                ORDER BY started_at DESC
                LIMIT ?
                """,
                (tenant_slug, limit),
            )
            return [self._row_to_run(r) for r in cur.fetchall()]
        finally:
            conn.close()

    def get_latest_completed_run(self, tenant_slug: str) -> Optional[Dict[str, Any]]:
        conn = self._conn(tenant_slug)
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT * FROM crawl_runs
                WHERE tenant_slug = ? AND status IN ('COMPLETED', 'CANCELLED')
                ORDER BY started_at DESC
                LIMIT 1
                """,
                (tenant_slug,),
            )
            row = cur.fetchone()
            if row:
                return self._row_to_run(row)
            cur.execute(
                """
                SELECT * FROM crawl_runs
                WHERE tenant_slug = ?
                ORDER BY started_at DESC
                LIMIT 1
                """,
                (tenant_slug,),
            )
            row2 = cur.fetchone()
            return self._row_to_run(row2) if row2 else None
        finally:
            conn.close()

    @staticmethod
    def _row_to_run(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        try:
            d["config"] = json.loads(d.get("config_json") or "{}")
        except Exception:
            d["config"] = {}
        try:
            d["summary"] = json.loads(d.get("summary_json") or "{}")
        except Exception:
            d["summary"] = {}
        return d

    # ------------------------------------------------------------------
    # Batch Persistence (Pages, Links, Redirects, Issues)
    # ------------------------------------------------------------------
    def save_pages_batch(self, tenant_slug: str, run_id: str, pages: List[Any]) -> int:
        if not pages:
            return 0

        rows = []
        for p in pages:
            if hasattr(p, "to_dict"):
                d = p.to_dict(include_raw_html=False)
                headings_dict = {
                    "h1": d.get("h1", []),
                    "h2": d.get("h2", []),
                    "h3": d.get("h3", []),
                    "h4": d.get("h4", []),
                    "h5": d.get("h5", []),
                    "h6": d.get("h6", []),
                }
                schemas_dict = d.get("schemas", {})
                pagination_dict = {
                    "next": d.get("pagination_next", ""),
                    "prev": d.get("pagination_prev", ""),
                    "is_paginated": d.get("is_paginated", False),
                }
            else:
                # Legacy LiveCrawlResult or dict fallback
                sd = getattr(p, "structured_data", None) or (p.get("structured_data", {}) if isinstance(p, dict) else {}) or {}
                url_val = getattr(p, "url", None) or (p.get("url") if isinstance(p, dict) else "")
                h1_val = getattr(p, "h1", None) if not isinstance(p, dict) else p.get("h1", [])
                h2_val = getattr(p, "h2", None) if not isinstance(p, dict) else p.get("h2", [])
                title_val = getattr(p, "title", "") or (p.get("title", "") if isinstance(p, dict) else "")
                meta_val = getattr(p, "meta_description", "") or (p.get("meta_description", "") if isinstance(p, dict) else "")
                robots_val = getattr(p, "robots_directive", "") or (p.get("robots_directive", "") if isinstance(p, dict) else "")
                d = {
                    "url": url_val,
                    "final_url": sd.get("final_url") or url_val,
                    "status_code": getattr(p, "status_code", 200) if not isinstance(p, dict) else p.get("status_code", 200),
                    "content_type": getattr(p, "content_type", "text/html") if not isinstance(p, dict) else p.get("content_type", "text/html"),
                    "response_time_ms": getattr(p, "response_time_ms", 0.0) if not isinstance(p, dict) else p.get("response_time_ms", 0.0),
                    "size_bytes": int(sd.get("size_bytes") or 0),
                    "crawl_depth": int(sd.get("crawl_depth") or 0),
                    "title": title_val,
                    "title_length": int(sd.get("title_length") or len(title_val)),
                    "title_pixel_width": int(sd.get("title_pixel_width") or 0),
                    "meta_description": meta_val,
                    "meta_desc_length": int(sd.get("meta_desc_length") or len(meta_val)),
                    "meta_desc_pixel_width": int(sd.get("meta_desc_pixel_width") or 0),
                    "h1": h1_val or [],
                    "h2": h2_val or [],
                    "canonical": getattr(p, "canonical", "") if not isinstance(p, dict) else p.get("canonical", ""),
                    "canonical_header": sd.get("canonical_header", ""),
                    "meta_robots": sd.get("meta_robots", robots_val),
                    "x_robots_tag": sd.get("x_robots_tag", ""),
                    "blocked_by_robots_txt": "disallowed-by-robots" in robots_val.lower(),
                    "indexability": sd.get("indexability") or ("Non-Indexable" if "noindex" in robots_val.lower() else "Indexable"),
                    "indexability_status": sd.get("indexability_status", ""),
                    "redirect_url": getattr(p, "redirect_url", None) if not isinstance(p, dict) else p.get("redirect_url"),
                    "is_redirect_loop": False,
                    "word_count": int(sd.get("word_count") or 0),
                    "clean_text_hash": sd.get("hash", ""),
                    "simhash_64": sd.get("simhash_64", ""),
                    "text_html_ratio": float(sd.get("text_html_ratio") or 0.0),
                    "in_sitemap": bool(sd.get("in_sitemap", False)),
                    "inlinks_count": int(sd.get("inlinks_count") or 0),
                    "unique_inlinks_count": int(sd.get("unique_inlinks") or 0),
                    "outlinks_count": int(sd.get("outlinks_count") or len(getattr(p, "internal_links", []) or [])),
                    "external_outlinks_count": int(sd.get("external_outlinks") or len(getattr(p, "external_links", []) or [])),
                    "hreflang": sd.get("hreflang", []),
                    "images": [],
                    "images_missing_alt": int(sd.get("images_missing_alt") or 0),
                    "security_headers": sd.get("security_headers", {}),
                    "js_rendered": bool(sd.get("js_rendered", False)),
                    "js_dependent": bool(sd.get("js_dependent", False)),
                    "js_diff": sd.get("js_diff"),
                    "custom_extractions": sd.get("custom_extractions", {}),
                    "issues": getattr(p, "issues", []) if not isinstance(p, dict) else p.get("issues", []),
                    "engine_source": getattr(p, "engine_source", "UNKNOWN") if not isinstance(p, dict) else p.get("engine_source", "UNKNOWN"),
                    "data_provenance": "FIELD_OBSERVED",
                    "fetch_timestamp": getattr(p, "fetch_timestamp", _now_iso()) if not isinstance(p, dict) else p.get("fetch_timestamp", _now_iso()),
                }
                headings_dict = {
                    "h1": d["h1"],
                    "h2": d["h2"],
                    "h3": sd.get("h3", []),
                    "h4": sd.get("h4", []),
                    "h5": sd.get("h5", []),
                    "h6": sd.get("h6", []),
                }
                schemas_dict = {
                    "json-ld": sd.get("json-ld", []),
                    "opengraph": sd.get("opengraph", []),
                    "microdata": sd.get("microdata", []),
                    "twitter": sd.get("twitter", []),
                    "schema_types": sd.get("schema_types", []),
                    "json_ld_valid": sd.get("json_ld_valid", True),
                    "json_ld_error": sd.get("json_ld_error"),
                }
                pagination_dict = sd.get("pagination", {})

            rows.append((
                run_id,
                tenant_slug,
                d["url"],
                d.get("final_url") or d["url"],
                int(d.get("status_code") or 0),
                d.get("content_type") or "text/html",
                float(d.get("response_time_ms") or 0.0),
                int(d.get("size_bytes") or 0),
                int(d.get("crawl_depth") or 0),
                d.get("title") or "",
                int(d.get("title_length") or 0),
                int(d.get("title_pixel_width") or 0),
                d.get("meta_description") or "",
                int(d.get("meta_desc_length") or 0),
                int(d.get("meta_desc_pixel_width") or 0),
                json.dumps(d.get("h1") or [], ensure_ascii=False),
                json.dumps(d.get("h2") or [], ensure_ascii=False),
                json.dumps(headings_dict, ensure_ascii=False),
                d.get("canonical") or "",
                d.get("canonical_header") or "",
                d.get("meta_robots") or "",
                d.get("x_robots_tag") or "",
                1 if d.get("blocked_by_robots_txt") else 0,
                d.get("indexability") or "Indexable",
                d.get("indexability_status") or "",
                d.get("redirect_url"),
                1 if d.get("is_redirect_loop") else 0,
                int(d.get("word_count") or 0),
                d.get("clean_text_hash") or "",
                d.get("simhash_64") or "",
                float(d.get("text_html_ratio") or 0.0),
                1 if d.get("in_sitemap") else 0,
                int(d.get("inlinks_count") or 0),
                int(d.get("unique_inlinks_count") or 0),
                int(d.get("outlinks_count") or 0),
                int(d.get("external_outlinks_count") or 0),
                json.dumps(d.get("hreflang") or [], ensure_ascii=False),
                json.dumps(pagination_dict, ensure_ascii=False),
                json.dumps(d.get("images") or [], ensure_ascii=False),
                int(d.get("images_missing_alt") or 0),
                json.dumps(schemas_dict, ensure_ascii=False),
                json.dumps(d.get("security_headers") or {}, ensure_ascii=False),
                1 if d.get("js_rendered") else 0,
                1 if d.get("js_dependent") else 0,
                json.dumps(d.get("js_diff"), ensure_ascii=False) if d.get("js_diff") is not None else None,
                json.dumps(d.get("custom_extractions") or {}, ensure_ascii=False),
                json.dumps(d.get("issues") or [], ensure_ascii=False),
                d.get("engine_source") or "SCRAPY_SEO",
                d.get("data_provenance") or "FIELD_OBSERVED",
                d.get("fetch_timestamp") or _now_iso(),
            ))

        conn = self._conn(tenant_slug)
        try:
            with conn:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO crawled_pages (
                        run_id, tenant_slug, url, final_url, status_code, content_type,
                        response_time_ms, size_bytes, crawl_depth, title, title_length,
                        title_pixel_width, meta_description, meta_desc_length, meta_desc_pixel_width,
                        h1_json, h2_json, headings_json, canonical, canonical_header,
                        meta_robots, x_robots_tag, blocked_by_robots_txt, indexability,
                        indexability_status, redirect_url, is_redirect_loop, word_count,
                        clean_text_hash, simhash_64, text_html_ratio, in_sitemap,
                        inlinks_count, unique_inlinks_count, outlinks_count, external_outlinks_count,
                        hreflang_json, pagination_json, images_json, images_missing_alt,
                        schemas_json, security_headers_json, js_rendered, js_dependent,
                        js_diff_json, custom_extractions_json, issues_json, engine_source,
                        data_provenance, fetch_timestamp
                    ) VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                    )
                    """,
                    rows,
                )
            return len(rows)
        finally:
            conn.close()

    def save_links_batch(self, tenant_slug: str, run_id: str, links: List[Any]) -> int:
        if not links:
            return 0
        rows = []
        for l in links:
            d = l.to_dict() if hasattr(l, "to_dict") else l
            rows.append((
                run_id,
                d.get("source_url", ""),
                d.get("target_url", ""),
                (d.get("anchor_text") or "")[:500],
                d.get("rel", ""),
                1 if d.get("is_internal", True) else 0,
                1 if d.get("is_nofollow", False) else 0,
                d.get("zone", "body"),
            ))
        conn = self._conn(tenant_slug)
        try:
            with conn:
                conn.executemany(
                    """
                    INSERT OR IGNORE INTO crawl_links
                    (run_id, source_url, target_url, anchor_text, rel, is_internal, is_nofollow, zone)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )
            return len(rows)
        finally:
            conn.close()

    def save_redirects_batch(self, tenant_slug: str, run_id: str, redirects: List[Any]) -> int:
        if not redirects:
            return 0
        rows = []
        for r in redirects:
            d = r.to_dict() if hasattr(r, "to_dict") else r
            rows.append((
                run_id,
                d.get("initial_url", ""),
                int(d.get("hop_index", 1)),
                d.get("from_url", ""),
                d.get("to_url", ""),
                int(d.get("status_code", 301)),
                1 if d.get("is_loop", False) else 0,
                float(d.get("response_time_ms", 0.0)),
            ))
        conn = self._conn(tenant_slug)
        try:
            with conn:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO crawl_redirects
                    (run_id, initial_url, hop_index, from_url, to_url, status_code, is_loop, response_time_ms)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )
            return len(rows)
        finally:
            conn.close()

    def save_issues_batch(self, tenant_slug: str, run_id: str, findings: List[Dict[str, Any]]) -> int:
        if not findings:
            return 0
        rows = []
        for idx, f in enumerate(findings, 1):
            fid = f.get("finding_id") or f"ISSUE-{idx:05d}"
            rows.append((
                run_id,
                tenant_slug,
                fid,
                f.get("issue_id") or fid,
                f.get("category") or "TECHNICAL_SEO",
                f.get("issue_type") or f.get("issue_id") or "TECHNICAL_ISSUE",
                f.get("severity") or "MEDIUM",
                f.get("url") or "",
                f.get("status_code"),
                f.get("issue_summary") or "",
                f.get("remediation_recommendation") or f.get("suggested_action") or "",
                f.get("data_provenance") or "FIELD_OBSERVED",
                f.get("source") or "SCRAPY_SEO",
                json.dumps(f.get("details") or {}, ensure_ascii=False),
            ))
        conn = self._conn(tenant_slug)
        try:
            with conn:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO crawl_issues (
                        run_id, tenant_slug, finding_id, issue_id, category, issue_type,
                        severity, url, status_code, issue_summary, remediation,
                        data_provenance, source, details_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )
            return len(rows)
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # Queries & Backward-Compatible Serialization
    # ------------------------------------------------------------------
    def get_pages(
        self,
        tenant_slug: str,
        run_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        status_code: Optional[int] = None,
        indexability: Optional[str] = None,
    ) -> Tuple[int, List[Dict[str, Any]]]:
        target_run = run_id
        if not target_run:
            latest = self.get_latest_completed_run(tenant_slug)
            if not latest:
                return 0, []
            target_run = latest["run_id"]

        where = ["run_id = ?"]
        params: List[Any] = [target_run]
        if status_code is not None:
            where.append("status_code = ?")
            params.append(status_code)
        if indexability is not None:
            where.append("indexability = ?")
            params.append(indexability)

        where_sql = " AND ".join(where)
        conn = self._conn(tenant_slug)
        try:
            cur = conn.cursor()
            cur.execute(f"SELECT COUNT(*) FROM crawled_pages WHERE {where_sql}", params)
            total = int(cur.fetchone()[0])

            cur.execute(
                f"""
                SELECT * FROM crawled_pages
                WHERE {where_sql}
                ORDER BY crawl_depth ASC, id ASC
                LIMIT ? OFFSET ?
                """,
                params + [limit, offset],
            )
            pages = [self._row_to_legacy_page(r) for r in cur.fetchall()]
            return total, pages
        finally:
            conn.close()

    @staticmethod
    def _row_to_legacy_page(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        h1 = json.loads(d.get("h1_json") or "[]")
        h2 = json.loads(d.get("h2_json") or "[]")
        headings = json.loads(d.get("headings_json") or "{}")
        hreflang = json.loads(d.get("hreflang_json") or "[]")
        pagination = json.loads(d.get("pagination_json") or "{}")
        images = json.loads(d.get("images_json") or "[]")
        schemas = json.loads(d.get("schemas_json") or "{}")
        sec_hdrs = json.loads(d.get("security_headers_json") or "{}")
        js_diff = json.loads(d["js_diff_json"]) if d.get("js_diff_json") else None
        custom_ext = json.loads(d.get("custom_extractions_json") or "{}")
        issues = json.loads(d.get("issues_json") or "[]")

        directives = ", ".join(filter(None, [d.get("meta_robots"), d.get("x_robots_tag")])) or "index, follow"
        return {
            "run_id": d["run_id"],
            "url": d["url"],
            "final_url": d.get("final_url") or d["url"],
            "status_code": d["status_code"],
            "content_type": d.get("content_type") or "text/html",
            "title": d.get("title") or "",
            "meta_description": d.get("meta_description") or "",
            "h1": h1,
            "h2": h2,
            "canonical": d.get("canonical") or "",
            "robots_directive": directives,
            "redirect_url": d.get("redirect_url"),
            "response_time_ms": d.get("response_time_ms") or 0.0,
            "issues": issues,
            "engine_source": d.get("engine_source") or "SCRAPY_SEO",
            "data_provenance": d.get("data_provenance") or "FIELD_OBSERVED",
            "fetch_timestamp": d.get("fetch_timestamp") or "",
            "structured_data": {
                "size_bytes": d.get("size_bytes") or 0,
                "word_count": d.get("word_count") or 0,
                "crawl_depth": d.get("crawl_depth") or 0,
                "inlinks_count": d.get("inlinks_count") or 0,
                "unique_inlinks": d.get("unique_inlinks_count") or 0,
                "outlinks_count": d.get("outlinks_count") or 0,
                "external_outlinks": d.get("external_outlinks_count") or 0,
                "indexability": d.get("indexability") or "Indexable",
                "indexability_status": d.get("indexability_status") or "",
                "hash": d.get("clean_text_hash") or "",
                "simhash_64": d.get("simhash_64") or "",
                "text_html_ratio": d.get("text_html_ratio") or 0.0,
                "in_sitemap": bool(d.get("in_sitemap")),
                "title_length": d.get("title_length") or 0,
                "title_pixel_width": d.get("title_pixel_width") or 0,
                "meta_desc_length": d.get("meta_desc_length") or 0,
                "meta_desc_pixel_width": d.get("meta_desc_pixel_width") or 0,
                "h3": headings.get("h3", []),
                "h4": headings.get("h4", []),
                "h5": headings.get("h5", []),
                "h6": headings.get("h6", []),
                "meta_robots": d.get("meta_robots") or "",
                "x_robots_tag": d.get("x_robots_tag") or "",
                "canonical_header": d.get("canonical_header") or "",
                "hreflang": hreflang,
                "pagination": pagination,
                "images": images,
                "images_missing_alt": d.get("images_missing_alt") or 0,
                "security_headers": sec_hdrs,
                "js_rendered": bool(d.get("js_rendered")),
                "js_dependent": bool(d.get("js_dependent")),
                "js_diff": js_diff,
                "custom_extractions": custom_ext,
                "json-ld": schemas.get("json-ld", []),
                "opengraph": schemas.get("opengraph", []),
                "microdata": schemas.get("microdata", []),
                "twitter": schemas.get("twitter", []),
                "schema_types": schemas.get("schema_types", []),
                "json_ld_valid": schemas.get("json_ld_valid", True),
                "json_ld_error": schemas.get("json_ld_error"),
            },
        }

    def get_links(self, tenant_slug: str, run_id: Optional[str] = None) -> List[Dict[str, Any]]:
        target_run = run_id
        if not target_run:
            latest = self.get_latest_completed_run(tenant_slug)
            if not latest:
                return []
            target_run = latest["run_id"]
        conn = self._conn(tenant_slug)
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM crawl_links WHERE run_id = ?", (target_run,))
            return [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()

    def get_redirects(self, tenant_slug: str, run_id: Optional[str] = None) -> List[Dict[str, Any]]:
        target_run = run_id
        if not target_run:
            latest = self.get_latest_completed_run(tenant_slug)
            if not latest:
                return []
            target_run = latest["run_id"]
        conn = self._conn(tenant_slug)
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM crawl_redirects WHERE run_id = ? ORDER BY initial_url, hop_index",
                (target_run,),
            )
            return [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()

    def get_issues(self, tenant_slug: str, run_id: Optional[str] = None) -> List[Dict[str, Any]]:
        target_run = run_id
        if not target_run:
            latest = self.get_latest_completed_run(tenant_slug)
            if not latest:
                return []
            target_run = latest["run_id"]
        conn = self._conn(tenant_slug)
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM crawl_issues WHERE run_id = ? ORDER BY id ASC", (target_run,))
            out = []
            for r in cur.fetchall():
                d = dict(r)
                d["suggested_action"] = d.get("remediation", "")
                d["remediation_recommendation"] = d.get("remediation", "")
                out.append(d)
            return out
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # Crawl Diff Between Two Runs
    # ------------------------------------------------------------------
    def diff_runs(self, tenant_slug: str, old_run_id: str, new_run_id: str) -> Dict[str, Any]:
        """Compares two crawl runs and detects added/removed URLs, status, title, canonical, indexability, and issue deltas."""
        conn = self._conn(tenant_slug)
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT url, status_code, title, canonical, indexability, h1_json, word_count
                FROM crawled_pages WHERE run_id = ?
                """,
                (old_run_id,),
            )
            old_map = {r["url"]: dict(r) for r in cur.fetchall()}

            cur.execute(
                """
                SELECT url, status_code, title, canonical, indexability, h1_json, word_count
                FROM crawled_pages WHERE run_id = ?
                """,
                (new_run_id,),
            )
            new_map = {r["url"]: dict(r) for r in cur.fetchall()}

            cur.execute("SELECT issue_type, COUNT(*) AS cnt FROM crawl_issues WHERE run_id = ? GROUP BY issue_type", (old_run_id,))
            old_issues = {r["issue_type"]: r["cnt"] for r in cur.fetchall()}

            cur.execute("SELECT issue_type, COUNT(*) AS cnt FROM crawl_issues WHERE run_id = ? GROUP BY issue_type", (new_run_id,))
            new_issues = {r["issue_type"]: r["cnt"] for r in cur.fetchall()}

            old_urls = set(old_map.keys())
            new_urls = set(new_map.keys())
            added_urls = sorted(new_urls - old_urls)
            removed_urls = sorted(old_urls - new_urls)
            common_urls = sorted(old_urls & new_urls)

            status_changes = []
            title_changes = []
            canonical_changes = []
            indexability_changes = []
            h1_changes = []
            word_count_changes = []

            for u in common_urls:
                o = old_map[u]
                n = new_map[u]
                if o["status_code"] != n["status_code"]:
                    status_changes.append({"url": u, "old": o["status_code"], "new": n["status_code"]})
                if (o["title"] or "") != (n["title"] or ""):
                    title_changes.append({"url": u, "old": o["title"], "new": n["title"]})
                if (o["canonical"] or "") != (n["canonical"] or ""):
                    canonical_changes.append({"url": u, "old": o["canonical"], "new": n["canonical"]})
                if (o["indexability"] or "") != (n["indexability"] or ""):
                    indexability_changes.append({"url": u, "old": o["indexability"], "new": n["indexability"]})
                if (o["h1_json"] or "[]") != (n["h1_json"] or "[]"):
                    h1_changes.append({
                        "url": u,
                        "old": json.loads(o["h1_json"] or "[]"),
                        "new": json.loads(n["h1_json"] or "[]"),
                    })
                ow, nw = int(o["word_count"] or 0), int(n["word_count"] or 0)
                if ow != nw and abs(nw - ow) >= 20:
                    word_count_changes.append({"url": u, "old": ow, "new": nw, "delta": nw - ow})

            all_issue_types = sorted(set(old_issues.keys()) | set(new_issues.keys()))
            issues_delta = {}
            for it in all_issue_types:
                ov = old_issues.get(it, 0)
                nv = new_issues.get(it, 0)
                if ov != nv:
                    issues_delta[it] = {"old": ov, "new": nv, "delta": nv - ov}

            return {
                "tenant_slug": tenant_slug,
                "old_run_id": old_run_id,
                "new_run_id": new_run_id,
                "data_provenance": "FIELD_OBSERVED",
                "summary": {
                    "old_total_urls": len(old_urls),
                    "new_total_urls": len(new_urls),
                    "added_count": len(added_urls),
                    "removed_count": len(removed_urls),
                    "status_changes_count": len(status_changes),
                    "title_changes_count": len(title_changes),
                    "canonical_changes_count": len(canonical_changes),
                    "indexability_changes_count": len(indexability_changes),
                    "h1_changes_count": len(h1_changes),
                    "word_count_changes_count": len(word_count_changes),
                },
                "added_urls": added_urls,
                "removed_urls": removed_urls,
                "status_changes": status_changes,
                "title_changes": title_changes,
                "canonical_changes": canonical_changes,
                "indexability_changes": indexability_changes,
                "h1_changes": h1_changes,
                "word_count_changes": word_count_changes,
                "issues_delta": issues_delta,
            }
        finally:
            conn.close()
