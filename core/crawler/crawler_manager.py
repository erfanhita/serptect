"""
SerpTect — Unified Crawler Manager
Single entry point orchestrating all crawler engines through standardized adapters:
1. ScrapySeoEngine (Scrapy + lxml/parsel + extruct + trafilatura + Protego + Playwright) — Primary & Default
2. SiteOne Crawler CLI (Rust HTTP & Chromium CDP Browser) — Secondary Complementary
3. Native SafeLiveCrawler / ControlledCrawler — Fallback & Offline Testing
4. Screaming Frog SEO Spider (MCP) — Optional External Reference Engine
Normalizes all crawler executions into the Unified Crawl Data Model (UnifiedCrawlPage / LiveCrawlResult & findings)
and persists runs into per-tenant SQLite WAL databases.
"""

import logging
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.crawler.crawler_engine import ControlledCrawler
from core.crawler.cwv_auditor import LocalCwvAuditor
from core.crawler.outbound_link_checker import OutboundLinkChecker
from core.crawler.engines.playwright_renderer import PlaywrightRendererPool
from core.crawler.engines.screaming_frog import (
    ScreamingFrogAdapter,
    ScreamingFrogMcpClient,
)
from core.crawler.engines.scrapy_seo import ScrapySeoAdapter
from core.crawler.engines.siteone import SiteOneAdapter
from core.crawler.live_crawler import LiveCrawlResult, SafeLiveCrawler
from core.db.crawl_repository import CrawlRepository

logger = logging.getLogger(__name__)


class CrawlerEngineType:
    SCRAPY_SEO = "scrapy_seo"
    SITEONE = "siteone"
    SITEONE_BROWSER = "siteone_browser"
    NATIVE = "native"
    SCREAMING_FROG = "screaming_frog"

    DEFAULT = SCRAPY_SEO
    ALL = [SCRAPY_SEO, SITEONE, SITEONE_BROWSER, NATIVE, SCREAMING_FROG]


class CrawlerManager:
    """
    Central unified manager for all SerpTect crawling engines.
    ScrapySeoEngine is the primary default engine; SiteOne (Rust), Native SafeLiveCrawler,
    and optional external Screaming Frog MCP remain independently selectable.
    """

    def __init__(
        self,
        workspace_root: Optional[Path] = None,
        sf_mcp_url: Optional[str] = None,
        siteone_binary_path: Optional[Path] = None,
    ):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.scrapy_adapter = ScrapySeoAdapter(workspace_root=self.workspace_root)
        self.playwright_pool = PlaywrightRendererPool()
        self.sf_adapter = ScreamingFrogAdapter(
            mcp_url=sf_mcp_url or ScreamingFrogMcpClient.DEFAULT_MCP_URL,
            workspace_root=self.workspace_root,
        )
        self.siteone_adapter = SiteOneAdapter(
            workspace_root=self.workspace_root,
            custom_binary_path=siteone_binary_path,
        )

    def get_available_engines(self) -> Dict[str, Any]:
        """Queries and returns live availability, versions, and capabilities of all engines."""
        scrapy_health = self.scrapy_adapter.check_health()
        sf_health = self.sf_adapter.check_health()
        siteone_health = self.siteone_adapter.check_health()
        pw_health = PlaywrightRendererPool.check_health()
        outbound_health = OutboundLinkChecker(workspace_root=self.workspace_root).check_health()
        cwv_health = LocalCwvAuditor(workspace_root=self.workspace_root).check_health()

        engines = {
            CrawlerEngineType.SCRAPY_SEO: {
                "id": CrawlerEngineType.SCRAPY_SEO,
                "name": "SerpTect Scrapy Engine (Primary)",
                "is_default": True,
                "status": scrapy_health.get("status", "OPERATIONAL"),
                "connected": scrapy_health.get("installed", True),
                "version": scrapy_health.get("version"),
                "dependencies": scrapy_health.get("dependencies", {}),
                "playwright_renderer": pw_health,
                "features": scrapy_health.get("features", []),
            },
            CrawlerEngineType.SITEONE: {
                "id": CrawlerEngineType.SITEONE,
                "name": "SiteOne Crawler (Rust CLI)",
                "is_default": False,
                "status": siteone_health.get("status", "NOT_INSTALLED"),
                "installed": siteone_health.get("installed", False),
                "version": siteone_health.get("version"),
                "features": [
                    "High-Speed Rust Engine",
                    "Security Headers, SSL/TLS & Caching Audit",
                    "Accessibility & CI/CD Quality Scoring",
                    "Subprocess-Isolated CLI Execution",
                ],
            },
            CrawlerEngineType.SITEONE_BROWSER: {
                "id": CrawlerEngineType.SITEONE_BROWSER,
                "name": "SiteOne Crawler (Chromium Browser)",
                "is_default": False,
                "status": siteone_health.get("status", "NOT_INSTALLED")
                if siteone_health.get("browser_supported")
                else "NO_BROWSER",
                "browser_supported": siteone_health.get("browser_supported", False),
                "detected_browser": siteone_health.get("detected_browser"),
                "features": [
                    "Headless Chromium CDP Rendering",
                    "SPA & Client-side JS DOM Extraction",
                ],
            },
            CrawlerEngineType.NATIVE: {
                "id": CrawlerEngineType.NATIVE,
                "name": "Native SafeLiveCrawler (Fallback)",
                "is_default": False,
                "status": "OPERATIONAL",
                "connected": True,
                "features": [
                    "SSRF-Hardened Network Isolation",
                    "Polite Rate-Limiting & NoRedirect Hop Capture",
                    "Strict Robots.txt Compliance",
                    "Offline Synthetic Mock Engine",
                ],
            },
            CrawlerEngineType.SCREAMING_FROG: {
                "id": CrawlerEngineType.SCREAMING_FROG,
                "name": "Screaming Frog SEO Spider (MCP — External Reference)",
                "is_default": False,
                "optional_external_reference": True,
                "status": sf_health.get("status", "OFFLINE"),
                "connected": sf_health.get("connected", False),
                "mcp_url": sf_health.get("mcp_url", "http://127.0.0.1:11435/mcp"),
                "tools_count": sf_health.get("tools_count", 0),
                "active_crawl": sf_health.get("active_crawl", False),
                "server_version": sf_health.get("server_version", "1.0.0"),
                "allowed_base_dir": sf_health.get("allowed_base_dir"),
                "features": [
                    "Optional External Reference Comparison",
                    "Native Streamable HTTP MCP",
                    "Issues Overview & On-Page Exports",
                ],
            },
        }

        return {
            "default_engine": CrawlerEngineType.DEFAULT,
            "playwright_renderer": pw_health,
            "outbound_checker": outbound_health,
            "cwv_auditor": cwv_health,
            "engines": engines,
        }

    def _persist_non_scrapy_run(
        self,
        tenant_slug: str,
        engine_label: str,
        start_url: str,
        crawl_results: List[LiveCrawlResult],
        findings: List[Dict[str, Any]],
        summary: Dict[str, Any],
    ) -> str:
        run_id = f"run_{int(time.time())}_{uuid.uuid4().hex[:8]}"
        repo = CrawlRepository(self.workspace_root)
        repo.create_run(
            run_id=run_id,
            tenant_slug=tenant_slug,
            engine=engine_label,
            start_url=start_url,
            config={"engine": engine_label},
            status="RUNNING",
        )
        repo.save_pages_batch(tenant_slug, run_id, crawl_results)
        repo.save_issues_batch(tenant_slug, run_id, findings)
        repo.update_run(
            tenant_slug,
            run_id,
            status="COMPLETED",
            urls_discovered=len(crawl_results),
            urls_crawled=len(crawl_results),
            issues_count=len(findings),
            summary=summary,
            mark_completed=True,
        )
        return run_id

    def cancel_crawl(self, tenant_slug: str, run_id: str) -> Dict[str, Any]:
        return self.scrapy_adapter.cancel_crawl(tenant_slug, run_id)

    def resume_crawl(self, tenant_slug: str, run_id: str, **kwargs) -> Dict[str, Any]:
        repo = CrawlRepository(self.workspace_root)
        run_info = repo.get_run(tenant_slug, run_id)
        if not run_info:
            return {
                "success": False,
                "error_message": f"Crawl run '{run_id}' not found for tenant '{tenant_slug}'.",
                "crawl_results": [],
                "findings": [],
                "summary": {},
            }
        cfg = run_info.get("config") or {}
        return self.execute_crawl(
            domain_or_url=run_info["start_url"],
            engine=CrawlerEngineType.SCRAPY_SEO,
            max_urls=kwargs.get("max_urls", cfg.get("max_urls", 50)),
            max_depth=kwargs.get("max_depth", cfg.get("max_depth", 0)),
            seed_urls=cfg.get("seed_urls"),
            tenant_slug=tenant_slug,
            timeout_sec=kwargs.get("timeout_sec", 600),
            js_render=kwargs.get("js_render", cfg.get("js_render", "auto")),
            custom_extractors=cfg.get("custom_extractors"),
            allow_localhost=kwargs.get("allow_localhost", cfg.get("allow_localhost", False)),
            resume_run_id=run_id,
        )

    def execute_crawl(
        self,
        domain_or_url: str,
        engine: str = CrawlerEngineType.DEFAULT,
        max_urls: Optional[int] = 50,
        max_depth: int = 0,
        mock_mode: bool = False,
        seed_urls: Optional[List[str]] = None,
        tenant_slug: Optional[str] = None,
        fallback_to_native: bool = True,
        timeout_sec: int = 600,
        js_render: str = "auto",
        custom_extractors: Optional[Dict[str, str]] = None,
        allow_localhost: bool = False,
        resume_run_id: Optional[str] = None,
        persist_to_db: bool = True,
        respect_robots_txt: bool = True,
        concurrency: int = 16,
        download_delay: float = 0.0,
    ) -> Dict[str, Any]:
        """
        Unified crawl execution entry point across all engines.
        Returns standardized dict with crawl_results, pages, links, redirects, findings, summary, run_id.
        """
        normalized_engine = (engine or CrawlerEngineType.DEFAULT).lower().strip()
        if normalized_engine == "default":
            normalized_engine = CrawlerEngineType.DEFAULT
        elif normalized_engine == "sf":
            normalized_engine = CrawlerEngineType.SCREAMING_FROG

        is_demo_domain = any(
            domain_or_url.endswith(s) for s in [".example", ".local", "example.com", "localhost"]
        )
        use_mock = mock_mode or (is_demo_domain and not allow_localhost)
        seeds = seed_urls or [domain_or_url]
        non_sf_max_urls = max_urls if (max_urls is not None and max_urls > 0) else 5000

        crawl_results: List[LiveCrawlResult] = []
        pages: List[Any] = []
        links: List[Any] = []
        redirects: List[Any] = []
        findings: List[Dict[str, Any]] = []
        executed_engine = "NATIVE_CRAWLER"
        summary: Dict[str, Any] = {}
        error_msg: Optional[str] = None
        run_id: Optional[str] = None
        extra_meta: Dict[str, Any] = {}

        # -------------------------------------------------------------
        # ENGINE 1: ScrapySeoEngine (Primary / Default)
        # -------------------------------------------------------------
        if normalized_engine == CrawlerEngineType.SCRAPY_SEO:
            if use_mock:
                crawler = ControlledCrawler(primary_domain=domain_or_url, max_urls=non_sf_max_urls, mock_mode=True)
                crawl_results = crawler.crawl_urls(seeds)
                findings = crawler.to_findings_list()
                for f in findings:
                    f["issue_summary"] += " (Mock mode requested; using synthetic fixtures)"
                    f["source"] = "NATIVE_CRAWLER"
                executed_engine = "NATIVE_CRAWLER"
                summary = {"engine": "NATIVE_CRAWLER", "mock_mode": True, "total_urls": len(crawl_results)}
            else:
                exec_res = self.scrapy_adapter.crawl(
                    url=domain_or_url,
                    max_urls=max_urls,
                    max_depth=max_depth,
                    timeout_sec=timeout_sec,
                    tenant_slug=tenant_slug,
                    seed_urls=seed_urls,
                    respect_robots_txt=respect_robots_txt,
                    concurrency=concurrency,
                    download_delay=download_delay,
                    js_render=js_render,
                    custom_extractors=custom_extractors,
                    allow_localhost=allow_localhost,
                    resume_run_id=resume_run_id,
                    persist_to_db=persist_to_db,
                )
                if exec_res.success and exec_res.crawl_results:
                    crawl_results = exec_res.crawl_results
                    pages = exec_res.pages
                    links = exec_res.links
                    redirects = exec_res.redirects
                    findings = exec_res.findings
                    summary = exec_res.summary
                    executed_engine = exec_res.engine_source
                    run_id = exec_res.run_id
                    extra_meta["cancelled"] = exec_res.cancelled
                    extra_meta["sitemap_urls"] = exec_res.sitemap_urls
                    extra_meta["blocked_by_robots"] = exec_res.blocked_by_robots
                else:
                    error_msg = exec_res.error_message or "ScrapySeoEngine crawl failed"
                    return {
                        "success": False,
                        "error_message": error_msg,
                        "engine_requested": normalized_engine,
                        "engine_executed": "NONE",
                        "run_id": exec_res.run_id,
                        "crawl_results": [],
                        "pages": [],
                        "links": [],
                        "redirects": [],
                        "findings": [],
                        "summary": {"error": error_msg},
                    }

        # -------------------------------------------------------------
        # ENGINE 2: Screaming Frog (Optional External Reference)
        # -------------------------------------------------------------
        elif normalized_engine == CrawlerEngineType.SCREAMING_FROG:
            if mock_mode:
                crawler = ControlledCrawler(primary_domain=domain_or_url, max_urls=non_sf_max_urls, mock_mode=True)
                crawl_results = crawler.crawl_urls(seeds)
                findings = crawler.to_findings_list()
                for f in findings:
                    f["issue_summary"] += " (Mock mode requested; using synthetic fixtures)"
                    f["source"] = "NATIVE_CRAWLER"
                executed_engine = "NATIVE_CRAWLER"
                summary = {"engine": "NATIVE_CRAWLER", "mock_mode": True, "total_urls": len(crawl_results)}
            else:
                sf_res = self.sf_adapter.crawl(
                    url=domain_or_url,
                    max_urls=max_urls,
                    timeout_sec=timeout_sec,
                    project_name=tenant_slug,
                )
                if sf_res.success and sf_res.crawl_results:
                    crawl_results = sf_res.crawl_results
                    findings = sf_res.findings
                    summary = sf_res.summary
                    executed_engine = sf_res.engine_source
                else:
                    # STRICT FAIL-CLOSED: No silent fallback to Native Crawler!
                    error_msg = sf_res.error_message or "Screaming Frog crawl failed"
                    logger.error("Screaming Frog crawl failed: %s. Halting without fallback.", error_msg)
                    return {
                        "success": False,
                        "error_message": error_msg,
                        "engine_requested": normalized_engine,
                        "engine_executed": "NONE",
                        "run_id": None,
                        "crawl_results": [],
                        "pages": [],
                        "links": [],
                        "redirects": [],
                        "findings": [],
                        "summary": {"error": error_msg},
                    }

        # -------------------------------------------------------------
        # ENGINE 3: SiteOne Crawler (CLI or Browser)
        # -------------------------------------------------------------
        elif normalized_engine in {CrawlerEngineType.SITEONE, CrawlerEngineType.SITEONE_BROWSER}:
            if not self.siteone_adapter.detect_installation():
                crawler = ControlledCrawler(primary_domain=domain_or_url, max_urls=non_sf_max_urls, mock_mode=True)
                crawl_results = crawler.crawl_urls(seeds)
                findings = crawler.to_findings_list()
                for f in findings:
                    f["issue_summary"] += " (SiteOne requested but binary not found; fell back to Native Crawler)"
                    f["source"] = "NATIVE_CRAWLER"
                executed_engine = "NATIVE_CRAWLER"
                summary = {"engine": "NATIVE_CRAWLER", "siteone_missing": True, "total_urls": len(crawl_results)}
            elif use_mock:
                crawler = ControlledCrawler(primary_domain=domain_or_url, max_urls=non_sf_max_urls, mock_mode=True)
                crawl_results = crawler.crawl_urls(seeds)
                findings = crawler.to_findings_list()
                for f in findings:
                    f["issue_summary"] += f" (SiteOne skipped for demo domain '{domain_or_url}'; using Native Mock)"
                    f["source"] = "NATIVE_CRAWLER"
                executed_engine = "NATIVE_CRAWLER"
                summary = {"engine": "NATIVE_CRAWLER", "mock_mode": True, "total_urls": len(crawl_results)}
            else:
                is_browser = normalized_engine == CrawlerEngineType.SITEONE_BROWSER
                output_dir = (
                    (self.workspace_root / "tenants" / tenant_slug / "reports" / "siteone_runs")
                    if tenant_slug
                    else None
                )
                exec_res = self.siteone_adapter.crawl(
                    url=domain_or_url,
                    browser=is_browser,
                    max_urls=non_sf_max_urls,
                    max_depth=max_depth,
                    timeout_sec=timeout_sec,
                    respect_robots_txt=respect_robots_txt,
                    output_dir=output_dir,
                )
                if exec_res.success and exec_res.crawl_results:
                    crawl_results = exec_res.crawl_results
                    findings = exec_res.findings
                    summary = exec_res.summary
                    executed_engine = exec_res.engine_source
                    extra_meta["siteone_raw_report"] = exec_res.report_json_path
                elif fallback_to_native:
                    logger.warning(
                        "SiteOne crawl failed: %s; falling back to Native LiveCrawler", exec_res.error_message
                    )
                    try:
                        live_crawler = SafeLiveCrawler(
                            primary_domain=domain_or_url,
                            max_urls=non_sf_max_urls,
                            allow_localhost=allow_localhost,
                        )
                        crawl_results = live_crawler.crawl(seeds)
                        findings = live_crawler.to_findings_list()
                        for f in findings:
                            f["issue_summary"] += f" (SiteOne fallback: {exec_res.error_message})"
                        executed_engine = "NATIVE_CRAWLER"
                        summary = {
                            "engine": "NATIVE_CRAWLER",
                            "fallback_from": "SITEONE",
                            "total_urls": len(crawl_results),
                        }
                    except Exception as fb_err:
                        crawler = ControlledCrawler(
                            primary_domain=domain_or_url, max_urls=non_sf_max_urls, mock_mode=True
                        )
                        crawl_results = crawler.crawl_urls(seeds)
                        findings = crawler.to_findings_list()
                        for f in findings:
                            f["issue_summary"] += (
                                f" (SiteOne error: {exec_res.error_message}; Fallback error: {fb_err})"
                            )
                        executed_engine = "NATIVE_CRAWLER"
                        summary = {
                            "engine": "NATIVE_CRAWLER",
                            "fallback_mock": True,
                            "total_urls": len(crawl_results),
                        }
                else:
                    return {
                        "success": False,
                        "error_message": exec_res.error_message,
                        "engine_requested": normalized_engine,
                        "engine_executed": "NONE",
                        "run_id": None,
                        "crawl_results": [],
                        "pages": [],
                        "links": [],
                        "redirects": [],
                        "findings": [],
                        "summary": {"error": exec_res.error_message},
                    }

        # -------------------------------------------------------------
        # ENGINE 4: Native SafeLiveCrawler (Fallback)
        # -------------------------------------------------------------
        else:
            if not use_mock:
                try:
                    live_crawler = SafeLiveCrawler(
                        primary_domain=domain_or_url,
                        max_urls=non_sf_max_urls,
                        respect_robots_txt=respect_robots_txt,
                        allow_localhost=allow_localhost,
                    )
                    crawl_results = live_crawler.crawl(seeds)
                    findings = live_crawler.to_findings_list()
                    executed_engine = "NATIVE_CRAWLER"
                    summary = {"engine": "NATIVE_CRAWLER", "total_urls": len(crawl_results)}
                except Exception as e:
                    crawler = ControlledCrawler(
                        primary_domain=domain_or_url, max_urls=non_sf_max_urls, mock_mode=True
                    )
                    crawl_results = crawler.crawl_urls(seeds)
                    findings = crawler.to_findings_list()
                    for f in findings:
                        f["issue_summary"] += f" (Live crawl fallback: {str(e)})"
                    executed_engine = "NATIVE_CRAWLER"
                    summary = {
                        "engine": "NATIVE_CRAWLER",
                        "live_crawl_error": str(e),
                        "total_urls": len(crawl_results),
                    }
            else:
                crawler = ControlledCrawler(
                    primary_domain=domain_or_url, max_urls=non_sf_max_urls, mock_mode=True
                )
                crawl_results = crawler.crawl_urls(seeds)
                findings = crawler.to_findings_list()
                executed_engine = "NATIVE_CRAWLER"
                summary = {"engine": "NATIVE_CRAWLER", "mock_mode": True, "total_urls": len(crawl_results)}

        # Persist non-Scrapy executions into SQLite WAL when requested
        if (
            normalized_engine != CrawlerEngineType.SCRAPY_SEO
            and persist_to_db
            and tenant_slug
            and crawl_results
            and not use_mock
        ):
            try:
                run_id = self._persist_non_scrapy_run(
                    tenant_slug=tenant_slug,
                    engine_label=executed_engine,
                    start_url=domain_or_url,
                    crawl_results=crawl_results,
                    findings=findings,
                    summary=summary,
                )
            except Exception as db_err:
                logger.warning("Could not persist %s crawl run to SQLite: %s", executed_engine, db_err)

        out = {
            "success": len(crawl_results) > 0,
            "engine_requested": normalized_engine,
            "engine_executed": executed_engine,
            "run_id": run_id,
            "crawl_results": crawl_results,
            "pages": pages,
            "links": links,
            "redirects": redirects,
            "findings": findings,
            "summary": summary,
            "error_message": error_msg,
        }
        out.update(extra_meta)
        return out
