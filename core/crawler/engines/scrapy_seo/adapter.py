"""
SerpTect — Scrapy SEO Crawler Adapter
Orchestrates isolated Scrapy subprocess crawling, selective Playwright JS rendering,
site-wide TechnicalIssueAuditor checks, and SQLite WAL persistence via CrawlRepository.
"""

import importlib.metadata
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
import urllib.parse
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from core.db.connection import resolve_env_value, resolve_workspace_root
from core.crawler.live_crawler import LiveCrawlResult
from core.crawler.models import LinkEdge, RedirectHop, UnifiedCrawlPage
from core.crawler.security import SSRFGuard, SecurityCrawlerError
from core.db.crawl_repository import CrawlRepository
from .extractor import normalize_url_key

logger = logging.getLogger(__name__)


@dataclass
class ScrapyCrawlExecution:
    """Execution output container for ScrapySeoEngine."""
    success: bool
    engine_source: str = "SCRAPY_SEO"
    run_id: Optional[str] = None
    cancelled: bool = False
    pages: List[UnifiedCrawlPage] = field(default_factory=list)
    crawl_results: List[LiveCrawlResult] = field(default_factory=list)
    links: List[LinkEdge] = field(default_factory=list)
    redirects: List[RedirectHop] = field(default_factory=list)
    findings: List[Dict[str, Any]] = field(default_factory=list)
    summary: Dict[str, Any] = field(default_factory=dict)
    sitemap_urls: List[str] = field(default_factory=list)
    blocked_by_robots: List[str] = field(default_factory=list)
    execution_time_sec: float = 0.0
    error_message: Optional[str] = None


def _dict_to_unified_page(d: Dict[str, Any]) -> UnifiedCrawlPage:
    return UnifiedCrawlPage(
        url=d.get("url", ""),
        final_url=d.get("final_url") or d.get("url", ""),
        status_code=int(d.get("status_code", 0)),
        content_type=d.get("content_type", "text/html"),
        response_time_ms=float(d.get("response_time_ms", 0.0)),
        size_bytes=int(d.get("size_bytes", 0)),
        crawl_depth=int(d.get("crawl_depth", 0)),
        fetch_timestamp=d.get("fetch_timestamp") or "",
        engine_source=d.get("engine_source", "SCRAPY_SEO"),
        title=d.get("title", ""),
        title_length=int(d.get("title_length", len(d.get("title", "")))),
        title_pixel_width=int(d.get("title_pixel_width", 0)),
        title_count=int(d.get("title_count", 0)),
        meta_description=d.get("meta_description", ""),
        meta_desc_length=int(d.get("meta_desc_length", len(d.get("meta_description", "")))),
        meta_desc_pixel_width=int(d.get("meta_desc_pixel_width", 0)),
        meta_desc_count=int(d.get("meta_desc_count", 0)),
        h1=list(d.get("h1") or []),
        h2=list(d.get("h2") or []),
        h3=list(d.get("h3") or []),
        h4=list(d.get("h4") or []),
        h5=list(d.get("h5") or []),
        h6=list(d.get("h6") or []),
        lang=d.get("lang", ""),
        charset=d.get("charset", ""),
        viewport=d.get("viewport", ""),
        canonical=d.get("canonical", ""),
        canonicals=list(d.get("canonicals") or []),
        canonical_header=d.get("canonical_header", ""),
        meta_robots=d.get("meta_robots", ""),
        x_robots_tag=d.get("x_robots_tag", ""),
        blocked_by_robots_txt=bool(d.get("blocked_by_robots_txt", False)),
        indexability=d.get("indexability", "Indexable"),
        indexability_status=d.get("indexability_status", ""),
        redirect_url=d.get("redirect_url"),
        redirect_type=d.get("redirect_type", ""),
        redirect_chain=list(d.get("redirect_chain") or []),
        redirect_hops_count=int(d.get("redirect_hops_count", 0)),
        is_redirect_loop=bool(d.get("is_redirect_loop", False)),
        hreflang=list(d.get("hreflang") or []),
        pagination_next=d.get("pagination_next", ""),
        pagination_prev=d.get("pagination_prev", ""),
        is_paginated=bool(d.get("is_paginated", False)),
        word_count=int(d.get("word_count", 0)),
        clean_text_hash=d.get("clean_text_hash", ""),
        simhash_64=d.get("simhash_64", ""),
        text_html_ratio=float(d.get("text_html_ratio", 0.0)),
        in_sitemap=bool(d.get("in_sitemap", False)),
        internal_links=list(d.get("internal_links") or []),
        external_links=list(d.get("external_links") or []),
        inlinks_count=int(d.get("inlinks_count", 0)),
        unique_inlinks_count=int(d.get("unique_inlinks_count", 0)),
        outlinks_count=int(d.get("outlinks_count", 0)),
        external_outlinks_count=int(d.get("external_outlinks_count", 0)),
        images=list(d.get("images") or []),
        images_total=int(d.get("images_total", 0)),
        images_missing_alt=int(d.get("images_missing_alt", 0)),
        schemas=dict(d.get("schemas") or {}),
        security_headers=dict(d.get("security_headers") or {}),
        response_headers=dict(d.get("response_headers") or {}),
        js_rendered=bool(d.get("js_rendered", False)),
        js_dependent=bool(d.get("js_dependent", False)),
        js_diff=d.get("js_diff"),
        custom_extractions=dict(d.get("custom_extractions") or {}),
        issues=list(d.get("issues") or []),
    )


def _norm_key(url: str) -> str:
    return normalize_url_key(url)


class ScrapySeoAdapter:
    """
    Primary crawling engine adapter for SerpTect.
    Executes Scrapy in an isolated subprocess, enriches SPA pages via PlaywrightRendererPool,
    runs TechnicalIssueAuditor, and persists runs to tenant SQLite WAL databases.
    """

    DEFAULT_TIMEOUT_SEC = 600
    DEFAULT_MAX_URLS = 50

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or resolve_workspace_root()).resolve()
        self.project_root = resolve_workspace_root(Path(__file__).resolve().parents[4])

    def check_health(self) -> Dict[str, Any]:
        deps = {}
        all_ok = True
        for pkg in ("Scrapy", "lxml", "parsel", "extruct", "trafilatura", "Protego"):
            try:
                deps[pkg.lower()] = importlib.metadata.version(pkg)
            except Exception:
                deps[pkg.lower()] = None
                all_ok = False

        from core.crawler.engines.playwright_renderer import PlaywrightRendererPool

        pw_health = PlaywrightRendererPool.check_health()
        return {
            "status": "OPERATIONAL" if all_ok else "DEGRADED",
            "installed": all_ok,
            "version": deps.get("scrapy"),
            "dependencies": deps,
            "playwright_renderer": pw_health,
            "features": [
                "Async Twisted/Scrapy High-Speed Crawling",
                "lxml/parsel Metadata, H1-H6, Hreflang & Pagination",
                "Full Internal Link Graph (Anchor Text, Rel & Zones)",
                "Hop-by-Hop Redirect Chain & Loop Tracing",
                "Offline JSON-LD / Microdata / OpenGraph Validation",
                "Selective Playwright JS Rendering + Raw vs Rendered Diff",
                "SQLite WAL Multi-Run Persistence, Resume, Cancel & Crawl Diff",
            ],
        }

    def _get_job_base_dir(self, tenant_slug: Optional[str], run_id: str) -> Path:
        env_tenants = resolve_env_value("SERPTECT_TENANTS_DIR")
        if tenant_slug:
            if env_tenants:
                base = Path(env_tenants) / tenant_slug / "data" / "crawl_jobs" / run_id
            else:
                base = self.workspace_root / "tenants" / tenant_slug / "data" / "crawl_jobs" / run_id
            base.mkdir(parents=True, exist_ok=True)
            return base
        base = Path(tempfile.gettempdir()) / "serptect_crawl_jobs" / run_id
        base.mkdir(parents=True, exist_ok=True)
        return base

    def cancel_crawl(self, tenant_slug: str, run_id: str) -> Dict[str, Any]:
        """Requests cooperative cancellation for an active crawl run."""
        repo = CrawlRepository(self.workspace_root)
        run_info = repo.get_run(tenant_slug, run_id)
        if not run_info:
            return {"status": "NOT_FOUND", "run_id": run_id}

        job_dir = Path(run_info.get("job_dir") or self._get_job_base_dir(tenant_slug, run_id))
        job_dir.mkdir(parents=True, exist_ok=True)
        cancel_file = job_dir / ".cancel"
        cancel_file.write_text("cancelled", encoding="utf-8")

        pid = run_info.get("pid")
        if pid and int(pid) > 0:
            try:
                os.kill(int(pid), 15)  # SIGTERM -> triggers cooperative CloseSpider
            except OSError:
                pass

        repo.update_run(tenant_slug, run_id, status="CANCELLING")
        return {"status": "CANCELLING", "run_id": run_id, "cancel_file": str(cancel_file)}

    def crawl(
        self,
        url: str,
        max_urls: Optional[int] = DEFAULT_MAX_URLS,
        max_depth: int = 0,
        timeout_sec: int = DEFAULT_TIMEOUT_SEC,
        tenant_slug: Optional[str] = None,
        seed_urls: Optional[List[str]] = None,
        respect_robots_txt: bool = True,
        concurrency: int = 16,
        download_delay: float = 0.0,
        js_render: str = "auto",
        custom_extractors: Optional[Dict[str, str]] = None,
        allow_localhost: bool = False,
        resume_run_id: Optional[str] = None,
        run_id: Optional[str] = None,
        persist_to_db: bool = True,
        user_agent: Optional[str] = None,
        request_timeout: float = 15.0,
        retry_times: int = 2,
    ) -> ScrapyCrawlExecution:
        start_t = time.perf_counter()

        clean_url = (url or "").strip()
        if not clean_url.startswith(("http://", "https://")):
            clean_url = "https://" + clean_url

        # Fail-closed SSRF upfront check
        parsed_target = urllib.parse.urlparse(clean_url)
        try:
            SSRFGuard.validate_domain_safety(parsed_target.hostname or "", allow_localhost=allow_localhost)
            SSRFGuard.resolve_and_verify_ip(parsed_target.hostname or "", allow_localhost=allow_localhost)
        except SecurityCrawlerError as sec_err:
            return ScrapyCrawlExecution(
                success=False,
                error_message=str(sec_err),
                execution_time_sec=round(time.perf_counter() - start_t, 2),
            )

        repo = CrawlRepository(self.workspace_root) if (tenant_slug and persist_to_db) else None

        # Determine run_id and job_dir (support resume!)
        prev_run = None
        if resume_run_id:
            active_run_id = resume_run_id
            prev_run = repo.get_run(tenant_slug, resume_run_id) if (repo and tenant_slug) else None
            job_dir = Path(prev_run["job_dir"]) if (prev_run and prev_run.get("job_dir")) else self._get_job_base_dir(tenant_slug, active_run_id)
            cancel_file = job_dir / ".cancel"
            if cancel_file.exists():
                cancel_file.unlink()
        else:
            active_run_id = run_id or f"run_{int(time.time())}_{uuid.uuid4().hex[:8]}"
            job_dir = self._get_job_base_dir(tenant_slug, active_run_id)
            cancel_file = job_dir / ".cancel"

        scrapy_state_dir = job_dir / "scrapy_jobdir"
        output_ndjson = job_dir / "stream.ndjson"
        stats_output = job_dir / "stats.json"
        config_path = job_dir / "config.json"

        if not resume_run_id and output_ndjson.exists():
            output_ndjson.unlink()

        effective_max_urls = int(max_urls) if (max_urls is not None and int(max_urls) > 0) else 0
        cfg = {
            "start_url": clean_url,
            "seed_urls": seed_urls or [],
            "max_urls": effective_max_urls,
            "max_depth": int(max_depth or 0),
            "respect_robots_txt": respect_robots_txt,
            "concurrency": int(concurrency),
            "download_delay": float(download_delay),
            "js_render": js_render,
            "custom_extractors": custom_extractors or {},
            "allow_localhost": allow_localhost,
            "job_dir": str(scrapy_state_dir),
            "cancel_file": str(cancel_file),
            "output_ndjson": str(output_ndjson),
            "stats_output": str(stats_output),
            "user_agent": user_agent,
            "request_timeout": float(request_timeout),
            "retry_times": int(retry_times),
            "resume": bool(resume_run_id),
            "autothrottle": download_delay > 0,
        }
        config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

        if repo and tenant_slug:
            if resume_run_id and prev_run:
                repo.update_run(tenant_slug, active_run_id, status="RUNNING", pid=None)
            else:
                repo.create_run(
                    run_id=active_run_id,
                    tenant_slug=tenant_slug,
                    engine="SCRAPY_SEO",
                    start_url=clean_url,
                    config=cfg,
                    job_dir=str(job_dir),
                    status="RUNNING",
                )

        env = os.environ.copy()
        existing_pp = env.get("PYTHONPATH", "")
        pp_parts = [str(self.project_root)] + ([existing_pp] if existing_pp else [])
        env["PYTHONPATH"] = os.pathsep.join(pp_parts)

        # IMPORTANT: Do NOT .resolve() sys.executable — keeps .venv symlink intact!
        cmd = [sys.executable, "-m", "core.crawler.engines.scrapy_seo.runner", "--config", str(config_path)]

        proc = subprocess.Popen(
            cmd,
            cwd=str(self.project_root),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        if repo and tenant_slug:
            repo.update_run(tenant_slug, active_run_id, pid=proc.pid)

        timed_out = False
        try:
            stdout, stderr = proc.communicate(timeout=timeout_sec)
        except subprocess.TimeoutExpired:
            timed_out = True
            cancel_file.write_text("timeout", encoding="utf-8")
            proc.terminate()
            try:
                stdout, stderr = proc.communicate(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, stderr = proc.communicate()

        if proc.returncode not in (0, None) and not output_ndjson.exists():
            err_msg = f"Scrapy runner exited with code {proc.returncode}: {(stderr or stdout)[-600:]}"
            if repo and tenant_slug:
                repo.update_run(tenant_slug, active_run_id, status="FAILED", error_message=err_msg, mark_completed=True)
            return ScrapyCrawlExecution(
                success=False,
                run_id=active_run_id,
                error_message=err_msg,
                execution_time_sec=round(time.perf_counter() - start_t, 2),
            )

        # Parse streamed NDJSON
        pages_by_url: Dict[str, UnifiedCrawlPage] = {}
        pages_by_key: Dict[str, UnifiedCrawlPage] = {}
        pages: List[UnifiedCrawlPage] = []
        edges: List[LinkEdge] = []
        redirects: List[RedirectHop] = []
        raw_html_candidates: Dict[str, str] = {}
        js_candidate_urls: List[str] = []
        js_candidate_seen: Set[str] = set()

        if output_ndjson.exists():
            with open(output_ndjson, "r", encoding="utf-8") as fp:
                for line in fp:
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        rec = json.loads(s)
                    except Exception:
                        continue
                    p_dict = rec.get("page") or {}
                    u_page = _dict_to_unified_page(p_dict)
                    u_key = _norm_key(u_page.url)
                    if u_key in pages_by_key:
                        # Update existing entry (in case resumed or re-emitted)
                        idx_existing = next(i for i, x in enumerate(pages) if _norm_key(x.url) == u_key)
                        pages[idx_existing] = u_page
                    else:
                        pages.append(u_page)
                    pages_by_url[u_page.url] = u_page
                    pages_by_key[u_key] = u_page

                    for l_dict in rec.get("links") or []:
                        edges.append(LinkEdge(**l_dict))

                    hop = rec.get("redirect_hop")
                    if hop:
                        redirects.append(RedirectHop(**hop))

                    raw_snip = rec.get("raw_html_snippet") or ""
                    if raw_snip and u_page.url:
                        raw_html_candidates[u_page.url] = raw_snip
                        u_page.raw_html = raw_snip
                    if (rec.get("js_render_candidate") or raw_snip) and u_page.url:
                        if u_page.url not in js_candidate_seen:
                            js_candidate_seen.add(u_page.url)
                            js_candidate_urls.append(u_page.url)

        stats_meta: Dict[str, Any] = {}
        if stats_output.exists():
            try:
                stats_meta = json.loads(stats_output.read_text(encoding="utf-8"))
            except Exception:
                pass

        cancelled = bool(stats_meta.get("cancelled") or cancel_file.exists() or timed_out)
        sitemap_urls_list: List[str] = list(stats_meta.get("sitemap_urls") or [])
        sitemap_set: Set[str] = set(sitemap_urls_list)
        blocked_robots_list: List[str] = list(stats_meta.get("blocked_by_robots") or [])

        # Selective Playwright JS Rendering + Raw vs Rendered Diff + JS Link Discovery
        js_mode = (js_render or "auto").lower().strip()
        if js_mode in ("auto", "always") and js_candidate_urls and not cancelled:
            from core.crawler.engines.playwright_renderer import PlaywrightRendererPool

            pw_health = PlaywrightRendererPool.check_health()
            if pw_health.get("browser_available"):
                pool = PlaywrightRendererPool()
                candidate_urls = list(js_candidate_urls)
                # Bound auto-rendering to avoid runaway cost on giant sites
                if js_mode == "auto" and len(candidate_urls) > 40:
                    candidate_urls = candidate_urls[:40]
                raw_pages_map = {u: pages_by_url[u] for u in candidate_urls if u in pages_by_url}
                try:
                    rendered_map = pool.render_urls_sync(
                        urls=candidate_urls,
                        raw_html_map=raw_html_candidates,
                        raw_pages_map=raw_pages_map,
                        base_domain=clean_url,
                        max_contexts=4,
                        wait_until="load" if allow_localhost else "networkidle",
                        allow_localhost=allow_localhost,
                    )
                    discovered_js_urls: List[str] = []
                    for r_url, r_info in rendered_map.items():
                        if not r_info.get("success"):
                            continue
                        page_obj = pages_by_url.get(r_url) or pages_by_key.get(_norm_key(r_url))
                        diff = r_info.get("diff") or {}
                        if page_obj:
                            page_obj.js_rendered = True
                            page_obj.js_dependent = bool(diff.get("js_dependent", False))
                            # Store JSON-serializable diff (strip rendered_page dataclass)
                            clean_diff = {k: v for k, v in diff.items() if k != "rendered_page"}
                            page_obj.js_diff = clean_diff
                            ren_page: Optional[UnifiedCrawlPage] = diff.get("rendered_page")
                            if ren_page and page_obj.js_dependent:
                                if ren_page.title and (not page_obj.title or diff.get("title_changed")):
                                    page_obj.title = ren_page.title
                                    page_obj.title_length = ren_page.title_length
                                    page_obj.title_pixel_width = ren_page.title_pixel_width
                                if ren_page.h1 and not page_obj.h1:
                                    page_obj.h1 = ren_page.h1
                                if ren_page.word_count > page_obj.word_count:
                                    page_obj.word_count = ren_page.word_count
                                if ren_page.canonical and not page_obj.canonical:
                                    page_obj.canonical = ren_page.canonical
                                existing_targets = {_norm_key(t) for t in page_obj.internal_links}
                                for new_link in ren_page.internal_links:
                                    nk = _norm_key(new_link)
                                    if nk not in existing_targets:
                                        existing_targets.add(nk)
                                        page_obj.internal_links.append(new_link)
                                        edges.append(LinkEdge(source_url=r_url, target_url=new_link, is_internal=True, zone="body"))
                                        if nk not in pages_by_key and new_link not in discovered_js_urls:
                                            discovered_js_urls.append(new_link)

                    # Follow newly discovered JS links (up to budget)
                    if discovered_js_urls:
                        remaining = (effective_max_urls - len(pages)) if effective_max_urls > 0 else 25
                        to_crawl_js = discovered_js_urls[: max(0, min(remaining, 25))]
                        if to_crawl_js:
                            js_extra = pool.render_urls_sync(
                                urls=to_crawl_js,
                                base_domain=clean_url,
                                max_contexts=4,
                                wait_until="load",
                                allow_localhost=allow_localhost,
                            )
                            for extra_url, extra_info in js_extra.items():
                                if extra_info.get("success"):
                                    ep = (extra_info.get("diff") or {}).get("rendered_page")
                                    ek = _norm_key(extra_url)
                                    if isinstance(ep, UnifiedCrawlPage) and ek not in pages_by_key:
                                        ep.js_rendered = True
                                        ep.crawl_depth = 2
                                        ep.engine_source = "SCRAPY_SEO"
                                        pages.append(ep)
                                        pages_by_url[extra_url] = ep
                                        pages_by_key[ek] = ep
                except Exception as js_err:
                    logger.warning("Selective Playwright rendering error: %s", js_err)

        # Compute accurate inlinks / unique_inlinks / outlinks across full edge set
        inlinks_total: Dict[str, int] = {}
        inlinks_unique: Dict[str, Set[str]] = {}
        outlinks_internal: Dict[str, Set[str]] = {}
        outlinks_external: Dict[str, Set[str]] = {}

        for e in edges:
            src_k = _norm_key(e.source_url)
            tgt_k = _norm_key(e.target_url)
            if e.is_internal:
                inlinks_total[tgt_k] = inlinks_total.get(tgt_k, 0) + 1
                inlinks_unique.setdefault(tgt_k, set()).add(src_k)
                outlinks_internal.setdefault(src_k, set()).add(tgt_k)
            else:
                outlinks_external.setdefault(src_k, set()).add(tgt_k)

        for p in pages:
            pk = _norm_key(p.url)
            p.inlinks_count = inlinks_total.get(pk, 0)
            p.unique_inlinks_count = len(inlinks_unique.get(pk, set()))
            if outlinks_internal.get(pk):
                p.outlinks_count = len(outlinks_internal[pk])
            if outlinks_external.get(pk):
                p.external_outlinks_count = len(outlinks_external[pk])
            if pk in {_norm_key(u) for u in sitemap_set}:
                p.in_sitemap = True

        # Run site-wide deterministic TechnicalIssueAuditor
        from core.crawler.issue_auditor import TechnicalIssueAuditor

        findings = TechnicalIssueAuditor.audit(
            pages=pages,
            links=edges,
            redirects=redirects,
            root_url=clean_url,
            sitemap_urls=sitemap_set,
            engine_source="SCRAPY_SEO",
        )

        # Convert to backward-compatible LiveCrawlResult list
        crawl_results = [p.to_live_crawl_result() for p in pages]

        elapsed = round(time.perf_counter() - start_t, 2)
        status_counts: Dict[int, int] = {}
        for p in pages:
            status_counts[p.status_code] = status_counts.get(p.status_code, 0) + 1

        summary = {
            "engine": "SCRAPY_SEO",
            "run_id": active_run_id,
            "cancelled": cancelled,
            "timed_out": timed_out,
            "total_urls": len(pages),
            "urls_discovered": stats_meta.get("urls_discovered", len(pages)),
            "indexable_urls": sum(1 for p in pages if p.indexability == "Indexable"),
            "non_indexable_urls": sum(1 for p in pages if p.indexability != "Indexable"),
            "js_rendered_pages": sum(1 for p in pages if p.js_rendered),
            "js_dependent_pages": sum(1 for p in pages if p.js_dependent),
            "internal_edges_count": sum(1 for e in edges if e.is_internal),
            "redirects_hops_count": len(redirects),
            "sitemap_urls_count": len(sitemap_urls_list),
            "blocked_by_robots_count": len(blocked_robots_list),
            "status_codes": status_counts,
            "findings_count": len(findings),
            "execution_time_sec": elapsed,
        }

        # Persist to SQLite WAL
        if repo and tenant_slug:
            repo.save_pages_batch(tenant_slug, active_run_id, pages)
            repo.save_links_batch(tenant_slug, active_run_id, edges)
            repo.save_redirects_batch(tenant_slug, active_run_id, redirects)
            repo.save_issues_batch(tenant_slug, active_run_id, findings)
            final_status = "CANCELLED" if cancelled else "COMPLETED"
            repo.update_run(
                tenant_slug,
                active_run_id,
                status=final_status,
                urls_discovered=summary["urls_discovered"],
                urls_crawled=len(pages),
                issues_count=len(findings),
                summary=summary,
                mark_completed=True,
            )

        return ScrapyCrawlExecution(
            success=len(pages) > 0,
            engine_source="SCRAPY_SEO",
            run_id=active_run_id,
            cancelled=cancelled,
            pages=pages,
            crawl_results=crawl_results,
            links=edges,
            redirects=redirects,
            findings=findings,
            summary=summary,
            sitemap_urls=sitemap_urls_list,
            blocked_by_robots=blocked_robots_list,
            execution_time_sec=elapsed,
        )
