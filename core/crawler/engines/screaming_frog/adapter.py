"""
SerpTect — Screaming Frog Crawler Adapter
Full crawl lifecycle management for Screaming Frog via built-in MCP server.
Enforces multi-worker process locking, polite polling, memory-efficient NDJSON streaming,
and full persistence of structured crawl data for SerpTect analysis engines.
"""

import json
import logging
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Any, List, Optional, Iterable

from core.crawler.live_crawler import LiveCrawlResult
from .client import ScreamingFrogMcpClient, ScreamingFrogMcpError
from .normalizer import ScreamingFrogNormalizer
from .lock import ScreamingFrogProcessLock, ScreamingFrogLockError

logger = logging.getLogger(__name__)


@dataclass
class ScreamingFrogCrawlExecution:
    """Execution output container for a Screaming Frog crawl run."""
    success: bool
    engine_source: str = "SCREAMING_FROG"
    crawl_results: List[LiveCrawlResult] = field(default_factory=list)
    findings: List[Dict[str, Any]] = field(default_factory=list)
    summary: Dict[str, Any] = field(default_factory=dict)
    raw_records_count: int = 0
    error_message: Optional[str] = None
    execution_time_sec: float = 0.0
    export_file_path: Optional[str] = None


class ScreamingFrogAdapter:
    """
    Subprocess-less, direct Streamable HTTP adapter for Screaming Frog SEO Spider MCP.
    Serves as the primary, default crawling engine for SerpTect.
    """

    DEFAULT_TIMEOUT_SEC = 180
    DEFAULT_MAX_URLS = 100
    POLL_INTERVAL_SEC = 1.0

    def __init__(
        self,
        mcp_url: str = ScreamingFrogMcpClient.DEFAULT_MCP_URL,
        workspace_root: Optional[Path] = None
    ):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.client = ScreamingFrogMcpClient(mcp_url=mcp_url)

    def check_health(self) -> Dict[str, Any]:
        """Checks whether Screaming Frog MCP server is reachable and reports status."""
        health = self.client.check_health()
        lock_file = self.workspace_root / "data" / ScreamingFrogProcessLock.DEFAULT_LOCK_FILENAME
        lock_info = None
        if lock_file.exists():
            try:
                lock_info = json.loads(lock_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        health["active_job_lock"] = lock_info
        return health

    def is_available(self) -> bool:
        """Returns True if Screaming Frog MCP server is operational."""
        h = self.check_health()
        return h.get("status") == "OPERATIONAL"

    def crawl(
        self,
        url: str,
        max_urls: Optional[int] = DEFAULT_MAX_URLS,
        timeout_sec: int = DEFAULT_TIMEOUT_SEC,
        crawl_name: Optional[str] = None,
        config_path: Optional[str] = None,
        project_name: Optional[str] = None
    ) -> ScreamingFrogCrawlExecution:
        """
        Executes a complete crawl lifecycle in Screaming Frog via MCP:
        1. Checks connectivity (FAIL-CLOSED if offline; no silent fallback)
        2. Acquires cross-process lock across workers
        3. Initiates crawl (sf_crawl) with isolated tenant crawl name
        4. Monitors progress until 100% completion or timeout
        5. Exports on-page data (sf_export_seo_element_urls) via streaming NDJSON
        6. Normalizes into Unified Crawl Data Model (LiveCrawlResult + canonical findings)
        7. Persists structured pages and raw export in tenant storage for SerpTect engines
        """
        start_time = time.time()
        tenant_slug = project_name or "default"
        logger.info("Initiating Screaming Frog crawl for URL: %s (tenant=%s, max_urls=%s)",
                    url, tenant_slug, max_urls if (max_urls and max_urls > 0) else "UNLIMITED")

        # 1. Connectivity Check (Fail-closed)
        if not self.is_available():
            err_msg = (
                f"Unable to connect to Screaming Frog MCP server at {self.client.mcp_url}. "
                f"Ensure Screaming Frog is running with its MCP server enabled, "
                f"or explicitly select another engine (Native or SiteOne)."
            )
            logger.error(err_msg)
            return ScreamingFrogCrawlExecution(
                success=False,
                error_message=err_msg,
                execution_time_sec=round(time.time() - start_time, 2)
            )

        # 2. Cross-Process Concurrency Lock
        lock = ScreamingFrogProcessLock(
            lock_dir=self.workspace_root / "data",
            tenant_slug=tenant_slug,
            url=url,
            timeout_sec=timeout_sec
        )

        try:
            lock.acquire()
        except ScreamingFrogLockError as lock_err:
            logger.warning("Lock acquisition rejected: %s", lock_err)
            return ScreamingFrogCrawlExecution(
                success=False,
                error_message=str(lock_err),
                execution_time_sec=round(time.time() - start_time, 2)
            )

        try:
            # Check if SEO Spider GUI itself has an active crawl
            prog = self.client.get_crawl_progress()
            if prog.get("active", 0) > 0:
                err_msg = (
                    f"Screaming Frog currently has an active crawl in progress "
                    f"(active pages: {prog.get('active')}, progress: {prog.get('percentComplete')}%). "
                    f"Parallel crawls are not supported."
                )
                logger.warning(err_msg)
                return ScreamingFrogCrawlExecution(
                    success=False,
                    error_message=err_msg,
                    execution_time_sec=round(time.time() - start_time, 2)
                )

            # 3. Start Crawl with isolated unique name
            c_name = crawl_name or f"sf_{tenant_slug}_{int(time.time())}"
            try:
                self.client.start_crawl(
                    crawl_url=url,
                    crawl_name=c_name,
                    config_path=config_path,
                    project_name=tenant_slug
                )
            except Exception as start_err:
                err_msg = f"Failed to start Screaming Frog crawl: {start_err}"
                logger.error(err_msg)
                return ScreamingFrogCrawlExecution(
                    success=False,
                    error_message=err_msg,
                    execution_time_sec=round(time.time() - start_time, 2)
                )

            # 4. Monitor Progress with polite polling
            poll_deadline = time.time() + timeout_sec
            is_completed = False
            last_progress_info = {}

            while time.time() < poll_deadline:
                time.sleep(self.POLL_INTERVAL_SEC)
                prog = self.client.get_crawl_progress()
                last_progress_info = prog

                active = prog.get("active", 0)
                percent = prog.get("percentComplete", 0)

                logger.debug("Screaming Frog crawl progress: %s", prog)

                # Completion check: 100% complete, active == 0, and waiting == 0
                waiting = prog.get("waiting", 0)
                if percent >= 100 and active == 0 and waiting == 0:
                    is_completed = True
                    break

            if not is_completed:
                err_msg = (
                    f"Screaming Frog crawl timed out after {timeout_sec}s. "
                    f"Last progress status: {last_progress_info}"
                )
                logger.error(err_msg)
                try:
                    self.client.pause_crawl()
                except Exception:
                    pass
                return ScreamingFrogCrawlExecution(
                    success=False,
                    error_message=err_msg,
                    execution_time_sec=round(time.time() - start_time, 2)
                )

            # 5. Export Crawl Data via Streaming NDJSON
            allowed_dir = self.client.get_allowed_base_dir()
            rel_export_path = f"exports/sf_{tenant_slug}_{int(time.time())}.ndjson"
            raw_records: List[Dict[str, Any]] = []
            final_saved_ndjson: Optional[Path] = None
            export_max_rows = max_urls if (max_urls is not None and max_urls > 0) else None
            export_timeout = 180.0 if export_max_rows is None or export_max_rows > 500 else 90.0

            if allowed_dir:
                try:
                    # Request Screaming Frog to write directly to file in allowed directory
                    self.client.export_seo_element_urls(
                        seo_element_name="Internal",
                        filter_name="All",
                        max_rows=export_max_rows,
                        file_path=rel_export_path,
                        timeout=export_timeout
                    )
                    full_export_path = Path(allowed_dir) / rel_export_path
                    if full_export_path.exists():
                        # Stream process records line-by-line
                        with open(full_export_path, "r", encoding="utf-8") as f:
                            for line in f:
                                line_str = line.strip()
                                if line_str:
                                    try:
                                        raw_records.append(json.loads(line_str))
                                    except Exception:
                                        pass
                        # Copy export to tenant data directory for audit trail
                        tenant_data_dir = self.workspace_root / "tenants" / tenant_slug / "data"
                        tenant_data_dir.mkdir(parents=True, exist_ok=True)
                        dest_ndjson = tenant_data_dir / "crawled_pages.ndjson"
                        shutil.copy2(full_export_path, dest_ndjson)
                        final_saved_ndjson = dest_ndjson
                except Exception as file_exp_err:
                    logger.warning("File export attempt failed (%s), falling back to in-memory export...", file_exp_err)

            if not raw_records:
                try:
                    res_in_memory = self.client.export_seo_element_urls(
                        seo_element_name="Internal",
                        filter_name="All",
                        max_rows=export_max_rows,
                        timeout=export_timeout
                    )
                    if isinstance(res_in_memory, list):
                        raw_records = res_in_memory
                except Exception as exp_err:
                    err_msg = f"Crawl completed, but exporting page records failed: {exp_err}"
                    logger.error(err_msg)
                    return ScreamingFrogCrawlExecution(
                        success=False,
                        error_message=err_msg,
                        execution_time_sec=round(time.time() - start_time, 2)
                    )

            # 6. Fetch Issues Overview Report
            issues_csv = ""
            try:
                issues_csv = self.client.generate_report(category="Issues Overview", export_type="CSV")
            except Exception as rep_err:
                logger.warning("Could not retrieve Issues Overview report: %s", rep_err)

            # 7. Normalize Records to Unified Model
            normalizer = ScreamingFrogNormalizer(primary_domain=url, engine_source="SCREAMING_FROG")
            crawl_results, findings, summary = normalizer.normalize_records(raw_records, issues_csv_text=issues_csv)

            # 8. Persist structured page results in tenant data directory
            try:
                tenant_data_dir = self.workspace_root / "tenants" / tenant_slug / "data"
                tenant_data_dir.mkdir(parents=True, exist_ok=True)
                pages_json_path = tenant_data_dir / "crawled_pages.json"
                pages_data = [
                    {
                        "url": r.url,
                        "status_code": r.status_code,
                        "content_type": r.content_type,
                        "title": r.title,
                        "meta_description": r.meta_description,
                        "h1": r.h1,
                        "h2": r.h2,
                        "canonical": r.canonical,
                        "robots_directive": r.robots_directive,
                        "response_time_ms": r.response_time_ms,
                        "issues": r.issues,
                        "engine_source": r.engine_source,
                        "structured_data": r.structured_data
                    }
                    for r in crawl_results
                ]
                with open(pages_json_path, "w", encoding="utf-8") as f:
                    json.dump(pages_data, f, indent=2, ensure_ascii=False)
            except Exception as save_err:
                logger.warning("Could not persist crawled_pages.json for tenant '%s': %s", tenant_slug, save_err)

            elapsed = round(time.time() - start_time, 2)
            logger.info("Screaming Frog crawl finished successfully in %.2fs: %d URLs, %d findings",
                        elapsed, len(crawl_results), len(findings))

            return ScreamingFrogCrawlExecution(
                success=True,
                engine_source="SCREAMING_FROG",
                crawl_results=crawl_results,
                findings=findings,
                summary=summary,
                raw_records_count=len(raw_records),
                execution_time_sec=elapsed,
                export_file_path=str(final_saved_ndjson) if final_saved_ndjson else None
            )

        finally:
            lock.release()
