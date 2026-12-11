"""
Technical SEO Audit & Crawl Use Cases
Unified single-entry orchestration via CrawlerManager:
- ScrapySeoEngine (Primary Default) + Playwright JS Rendering Pool
- SiteOne Crawler v2.5.1 (Secondary Rust CLI & Browser)
- Native SafeLiveCrawler / ControlledCrawler (Fallback & Mock)
- Screaming Frog SEO Spider MCP (Optional External Reference)
"""

import csv
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional
import yaml

from core.crawler import (
    ControlledCrawler,
    Crawl4AiAdapter,
    CrawlerEngineType,
    CrawlerManager,
    InternalPageRankAnalyzer,
    PlaywrightRendererPool,
    SafeLiveCrawler,
    ScreamingFrogAdapter,
    SitemapParser,
)
from core.crawler.engines.siteone import SiteOneAdapter
from core.db.crawl_repository import CrawlRepository
from core.db.repository import AuditRepository


class AuditUseCases:
    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.audit_repo = AuditRepository(workspace_root=self.workspace_root)
        self.crawl_repo = CrawlRepository(workspace_root=self.workspace_root)
        self.crawler_manager = CrawlerManager(workspace_root=self.workspace_root)

    @property
    def siteone_adapter(self) -> SiteOneAdapter:
        return self.crawler_manager.siteone_adapter

    @siteone_adapter.setter
    def siteone_adapter(self, value: SiteOneAdapter) -> None:
        self.crawler_manager.siteone_adapter = value

    @property
    def sf_adapter(self) -> ScreamingFrogAdapter:
        return self.crawler_manager.sf_adapter

    @sf_adapter.setter
    def sf_adapter(self, value: ScreamingFrogAdapter) -> None:
        self.crawler_manager.sf_adapter = value

    def get_screaming_frog_status(self) -> Dict[str, Any]:
        """Returns Screaming Frog MCP server connectivity, tools count, and active job status."""
        return self.sf_adapter.check_health()

    def get_siteone_status(self) -> Dict[str, Any]:
        """Returns SiteOne installation, version, and browser engine status."""
        return self.siteone_adapter.check_health()

    def get_crawler_engines_status(self) -> Dict[str, Any]:
        """Returns consolidated health, capabilities, and statuses of all crawler engines."""
        return self.crawler_manager.get_available_engines()

    def run_screaming_frog_audit(
        self,
        client_slug: str,
        max_urls: Optional[int] = 50,
        timeout_sec: int = 600
    ) -> Dict[str, Any]:
        """Dedicated convenience method for Screaming Frog MCP crawling."""
        return self.run_technical_audit(
            client_slug=client_slug,
            mock_mode=False,
            max_urls=max_urls,
            engine="screaming_frog",
            timeout_sec=timeout_sec
        )

    def run_technical_audit(
        self,
        client_slug: str,
        mock_mode: bool = False,
        max_urls: Optional[int] = 50,
        engine: str = CrawlerEngineType.DEFAULT,
        timeout_sec: int = 600,
        js_render: str = "auto",
        custom_extractors: Optional[Dict[str, str]] = None,
        allow_localhost: bool = False,
        resume_run_id: Optional[str] = None,
        max_depth: int = 0,
        concurrency: int = 12,
        download_delay: float = 0.0,
    ) -> Dict[str, Any]:
        """
        Executes technical crawl through the unified CrawlerManager.execute_crawl() entry point:
        - 'scrapy_seo' (DEFAULT): ScrapySeoEngine + lxml/parsel/extruct/trafilatura + Playwright
        - 'siteone': SiteOne Crawler in Rust HTTP CLI mode
        - 'siteone_browser': SiteOne Crawler with Chromium CDP rendering (--browser)
        - 'native': Native SafeLiveCrawler (or ControlledCrawler for mock/demo)
        - 'screaming_frog': Screaming Frog SEO Spider via built-in MCP server (optional external reference, fail-closed)
        """
        tenant_dir = self.workspace_root / "tenants" / client_slug
        brief_file = tenant_dir / "project_brief.yaml"
        if not brief_file.exists():
            return {"status": "FAILED", "message": f"project_brief.yaml not found for tenant '{client_slug}'"}

        brief_data = yaml.safe_load(brief_file.read_text(encoding="utf-8"))
        domain = brief_data.get("business_profile", {}).get("primary_domain", "https://example.com")

        # Parse sitemap if present
        sitemap_path = tenant_dir / "data" / "sitemap_sample.xml"
        seed_urls = [domain]
        if sitemap_path.exists():
            entries = SitemapParser.parse_file(str(sitemap_path))
            seed_urls.extend([e["loc"] for e in entries if "loc" in e])

        active_engine = (engine or CrawlerEngineType.DEFAULT).lower().strip()
        exec_res = self.crawler_manager.execute_crawl(
            domain_or_url=domain,
            engine=active_engine,
            max_urls=max_urls,
            max_depth=max_depth,
            mock_mode=mock_mode,
            seed_urls=seed_urls,
            tenant_slug=client_slug,
            timeout_sec=timeout_sec,
            js_render=js_render,
            custom_extractors=custom_extractors,
            allow_localhost=allow_localhost,
            resume_run_id=resume_run_id,
            persist_to_db=not mock_mode,
            concurrency=concurrency,
            download_delay=download_delay,
        )

        if not exec_res.get("success"):
            err_msg = exec_res.get("error_message") or "Technical crawl execution failed."
            self.audit_repo.log(client_slug, "APPLICATION", "RUN_TECHNICAL_AUDIT", "FAILED", {
                "engine_requested": active_engine,
                "error_message": err_msg,
            })
            return {
                "status": "FAILED",
                "client_slug": client_slug,
                "primary_domain": domain,
                "engine_requested": active_engine,
                "engine_executed": exec_res.get("engine_executed", "NONE"),
                "run_id": exec_res.get("run_id"),
                "error_message": err_msg,
                "message": err_msg,
                "urls_crawled_count": 0,
                "findings_count": 0,
                "findings": [],
            }

        crawl_results = exec_res.get("crawl_results", [])
        findings = list(exec_res.get("findings", []))
        executed_engine = exec_res.get("engine_executed", "SCRAPY_SEO")
        siteone_raw_report = exec_res.get("siteone_raw_report")
        engine_summary = exec_res.get("summary", {})
        run_id = exec_res.get("run_id")

        # Enrich legacy non-Scrapy engines with Advanced Technical SEO checks (ScrapySeoEngine runs TechnicalIssueAuditor natively)
        if crawl_results and executed_engine != "SCRAPY_SEO":
            try:
                graph_analysis = self.analyze_link_graph(crawl_results, root_url=domain)
                orphan_idx = 1
                if graph_analysis.get("total_internal_links", 0) > 0:
                    clean_root = domain.rstrip("/").lower()
                    for orphan in graph_analysis.get("orphan_pages", []):
                        if orphan.rstrip("/").lower() == clean_root:
                            continue
                        findings.append({
                            "finding_id": f"TECH-ORPHAN-{orphan_idx:03d}",
                            "issue_id": "TECH-ORPHAN-001",
                            "category": "INTERNAL_LINKING",
                            "url": orphan,
                            "severity": "MEDIUM",
                            "issue_summary": f"Orphan page discovered with zero internal inlinks: {orphan}",
                            "data_provenance": "FIELD_OBSERVED",
                            "suggested_action": "Add internal links from relevant pages or site navigation menus.",
                            "source": "ADVANCED_AUDIT",
                        })
                        orphan_idx += 1
                else:
                    clean_root = domain.rstrip("/").lower()
                    for r in crawl_results:
                        r_url = getattr(r, "url", None) or (r.get("url") if isinstance(r, dict) else "")
                        r_ct = getattr(r, "content_type", "") or (r.get("content_type", "") if isinstance(r, dict) else "")
                        r_status = getattr(r, "status_code", 200) or (r.get("status_code", 200) if isinstance(r, dict) else 200)
                        s_data = getattr(r, "structured_data", None) or (r.get("structured_data", {}) if isinstance(r, dict) else {})
                        inlinks = s_data.get("inlinks_count") if isinstance(s_data, dict) else None
                        if (
                            r_url
                            and r_url.rstrip("/").lower() != clean_root
                            and "text/html" in r_ct.lower()
                            and r_status == 200
                            and inlinks is not None
                        ):
                            try:
                                if int(inlinks) == 0:
                                    findings.append({
                                        "finding_id": f"TECH-ORPHAN-{orphan_idx:03d}",
                                        "issue_id": "TECH-ORPHAN-001",
                                        "category": "INTERNAL_LINKING",
                                        "url": r_url,
                                        "severity": "MEDIUM",
                                        "issue_summary": f"Orphan page discovered with zero internal inlinks: {r_url}",
                                        "data_provenance": "FIELD_OBSERVED",
                                        "suggested_action": "Add internal links from relevant pages or site navigation menus.",
                                        "source": executed_engine,
                                    })
                                    orphan_idx += 1
                            except (TypeError, ValueError):
                                pass
            except Exception:
                pass

            for idx_r, r in enumerate(crawl_results, 1):
                r_url = getattr(r, "url", None) or (r.get("url") if isinstance(r, dict) else "")
                raw_status = getattr(r, "status_code", None) if not isinstance(r, dict) else r.get("status_code")
                r_status = 200 if raw_status is None else raw_status
                r_title = getattr(r, "title", "") or (r.get("title", "") if isinstance(r, dict) else "")
                r_can = getattr(r, "canonical", "") or (r.get("canonical", "") if isinstance(r, dict) else "")
                r_redir = getattr(r, "redirect_url", None) or (r.get("redirect_url") if isinstance(r, dict) else None)

                s404 = self.detect_soft_404(r_url, status_code=r_status, title=r_title)
                if s404:
                    s404["finding_id"] = f"TECH-SOFT-404-{idx_r:03d}"
                    findings.append(s404)

                trap = self.detect_faceted_navigation_traps(r_url)
                if trap:
                    trap["finding_id"] = f"TECH-FACET-{idx_r:03d}"
                    findings.append(trap)

                chains = self.detect_canonical_and_redirect_chains(r_url, canonical_url=r_can, redirect_url=r_redir)
                for c_idx, ch in enumerate(chains, 1):
                    ch["finding_id"] = f"{ch.get('finding_id', 'TECH-CHAIN')}-{idx_r:03d}-{c_idx}"
                    findings.append(ch)

        # Save findings to reports/technical_findings.csv with full provenance
        csv_out = tenant_dir / "reports" / "technical_findings.csv"
        csv_out.parent.mkdir(parents=True, exist_ok=True)
        with open(csv_out, mode="w", encoding="utf-8-sig", newline="") as f:
            fieldnames = ["issue_id", "url", "status_code", "issue_type", "category", "severity", "issue_summary", "data_provenance", "suggested_action", "source"]
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for idx, f_item in enumerate(findings, 1):
                writer.writerow({
                    "issue_id": f_item.get("finding_id") or f_item.get("issue_id", f"TECH-{idx:03d}"),
                    "url": f_item.get("url", domain),
                    "status_code": f_item.get("status_code", ""),
                    "issue_type": f_item.get("issue_type", ""),
                    "category": f_item.get("category", "TECHNICAL"),
                    "severity": f_item.get("severity", "MEDIUM"),
                    "issue_summary": f_item.get("issue_summary", ""),
                    "data_provenance": f_item.get("data_provenance", "FIELD_OBSERVED"),
                    "suggested_action": f_item.get("remediation_recommendation") or f_item.get("suggested_action", ""),
                    "source": f_item.get("source", executed_engine),
                })

        # Persist structured crawled pages for downstream SerpTect engines
        try:
            pages_json = tenant_dir / "data" / "crawled_pages.json"
            pages_json.parent.mkdir(parents=True, exist_ok=True)
            pages_payload = [
                {
                    "url": getattr(r, "url", None) or (r.get("url") if isinstance(r, dict) else ""),
                    "status_code": (r.get("status_code", 200) if isinstance(r, dict) else (200 if getattr(r, "status_code", None) is None else getattr(r, "status_code"))),
                    "content_type": (r.get("content_type", "") if isinstance(r, dict) else ("" if getattr(r, "content_type", None) is None else getattr(r, "content_type"))),
                    "title": getattr(r, "title", "") or (r.get("title", "") if isinstance(r, dict) else ""),
                    "meta_description": getattr(r, "meta_description", "") or (r.get("meta_description", "") if isinstance(r, dict) else ""),
                    "h1": getattr(r, "h1", []) or (r.get("h1", []) if isinstance(r, dict) else []),
                    "h2": getattr(r, "h2", []) or (r.get("h2", []) if isinstance(r, dict) else []),
                    "canonical": getattr(r, "canonical", "") or (r.get("canonical", "") if isinstance(r, dict) else ""),
                    "robots_directive": getattr(r, "robots_directive", "") or (r.get("robots_directive", "") if isinstance(r, dict) else ""),
                    "redirect_url": getattr(r, "redirect_url", None) or (r.get("redirect_url") if isinstance(r, dict) else None),
                    "response_time_ms": getattr(r, "response_time_ms", 0.0) or (r.get("response_time_ms", 0.0) if isinstance(r, dict) else 0.0),
                    "engine_source": getattr(r, "engine_source", executed_engine) or executed_engine,
                    "structured_data": getattr(r, "structured_data", {}) or (r.get("structured_data", {}) if isinstance(r, dict) else {})
                }
                for r in crawl_results
            ]
            with open(pages_json, "w", encoding="utf-8") as f:
                json.dump(pages_payload, f, indent=2, ensure_ascii=False)
        except Exception as e:
            pass

        sync_report: Optional[Dict[str, Any]] = None
        if not mock_mode and (os.environ.get("SERPTECT_ENV") or os.environ.get("SEO_FACTORY_ENV")) != "test" and crawl_results:
            try:
                from core.crawler.live_sync import reconcile_post_crawl

                sync_report = reconcile_post_crawl(
                    tenant_slug=client_slug,
                    domain=domain,
                    pages=exec_res.get("pages") or crawl_results,
                    links=exec_res.get("links") or [],
                    redirects=exec_res.get("redirects") or [],
                    workspace_root=self.workspace_root,
                )
            except Exception as sync_err:
                sync_report = {"status": "ERROR", "error": str(sync_err)}

        self.audit_repo.log(client_slug, "APPLICATION", "RUN_TECHNICAL_AUDIT", "SUCCESS", {
            "engine_requested": active_engine,
            "engine_executed": executed_engine,
            "run_id": run_id,
            "urls_crawled": len(crawl_results),
            "findings_count": len(findings),
            "mock_mode": mock_mode,
            "siteone_report": siteone_raw_report,
            "engine_summary": engine_summary
        })

        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "primary_domain": domain,
            "engine_requested": active_engine,
            "engine_executed": executed_engine,
            "run_id": run_id,
            "urls_crawled_count": len(crawl_results),
            "findings_count": len(findings),
            "findings": findings[:10],
            "report_csv_path": str(csv_out),
            "siteone_raw_report": siteone_raw_report,
            "engine_summary": engine_summary,
            "sync_report": sync_report,
        }

    def run_siteone_audit(
        self,
        client_slug: str,
        browser: bool = False,
        max_urls: int = 50
    ) -> Dict[str, Any]:
        """Dedicated convenience method for SiteOne crawling in HTTP or Browser mode."""
        engine = "siteone_browser" if browser else "siteone"
        return self.run_technical_audit(
            client_slug=client_slug,
            mock_mode=False,
            max_urls=max_urls,
            engine=engine
        )

    def get_crawl_results(self, client_slug: str, run_id: Optional[str] = None) -> Dict[str, Any]:
        try:
            db_issues = self.crawl_repo.get_issues(client_slug, run_id=run_id)
            if db_issues:
                return {
                    "status": "SUCCESS",
                    "client_slug": client_slug,
                    "findings_count": len(db_issues),
                    "findings": db_issues,
                }
        except Exception:
            pass

        csv_path = self.workspace_root / "tenants" / client_slug / "reports" / "technical_findings.csv"
        findings = []
        if csv_path.exists():
            with open(csv_path, mode="r", encoding="utf-8-sig") as f:
                findings = list(csv.DictReader(f))
        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "findings_count": len(findings),
            "findings": findings
        }

    def get_crawled_pages(
        self,
        client_slug: str,
        limit: int = 100,
        offset: int = 0,
        run_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Returns structured crawled pages with full On-Page signals for SerpTect analysis.
        Reads from SQLite WAL CrawlRepository first, seamlessly falling back to historical
        crawled_pages.json if no SQLite crawl run exists yet for the tenant.
        """
        try:
            total, db_pages = self.crawl_repo.get_pages(
                client_slug, run_id=run_id, limit=limit, offset=offset
            )
            if total > 0:
                return {
                    "status": "SUCCESS",
                    "client_slug": client_slug,
                    "total_pages": total,
                    "pages": db_pages,
                    "storage": "sqlite_wal",
                }
        except Exception:
            pass

        pages_file = self.workspace_root / "tenants" / client_slug / "data" / "crawled_pages.json"
        pages = []
        if pages_file.exists():
            try:
                with open(pages_file, "r", encoding="utf-8") as f:
                    pages = json.load(f)
            except Exception:
                pass
        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "total_pages": len(pages),
            "pages": pages[offset:offset + limit],
            "storage": "json_fallback",
        }

    def list_crawl_runs(self, client_slug: str, limit: int = 20) -> List[Dict[str, Any]]:
        return self.crawl_repo.list_runs(client_slug, limit=limit)

    def diff_crawl_runs(self, client_slug: str, old_run_id: str, new_run_id: str) -> Dict[str, Any]:
        return self.crawl_repo.diff_runs(client_slug, old_run_id, new_run_id)

    def cancel_crawl(self, client_slug: str, run_id: str) -> Dict[str, Any]:
        return self.crawler_manager.cancel_crawl(client_slug, run_id)

    def resume_crawl(self, client_slug: str, run_id: str, **kwargs) -> Dict[str, Any]:
        return self.crawler_manager.resume_crawl(client_slug, run_id, **kwargs)

    def get_crawled_redirects(self, client_slug: str, run_id: Optional[str] = None) -> Dict[str, Any]:
        """Returns hop-by-hop redirects, grouped chains, loops, and broken redirect targets."""
        hops = self.crawl_repo.get_redirects(client_slug, run_id=run_id)
        chains_map: Dict[str, List[Dict[str, Any]]] = {}
        for h in hops:
            chains_map.setdefault(h["initial_url"], []).append(h)

        chains: List[Dict[str, Any]] = []
        for init_u, h_list in chains_map.items():
            h_list.sort(key=lambda x: int(x.get("hop_index") or 0))
            chains.append({
                "initial_url": init_u,
                "hops_count": len(h_list),
                "is_chain": len(h_list) >= 2,
                "is_loop": any(bool(x.get("is_loop")) for x in h_list),
                "final_target": h_list[-1]["to_url"] if h_list else "",
                "first_status": h_list[0]["status_code"] if h_list else 0,
                "hops": h_list,
            })

        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "total_hops": len(hops),
            "chains_count": sum(1 for c in chains if c["is_chain"]),
            "loops_count": sum(1 for c in chains if c["is_loop"]),
            "hops": hops,
            "chains": chains,
        }

    def sync_tags_live(self, client_slug: str, force_recheck_all: bool = False) -> Dict[str, Any]:
        from core.crawler.live_sync import sync_tenant_tag_live_statuses

        pages_res = self.get_crawled_pages(client_slug, limit=50000, offset=0)
        return sync_tenant_tag_live_statuses(
            tenant_slug=client_slug,
            crawl_pages=pages_res.get("pages", []),
            force_recheck_all=force_recheck_all,
            workspace_root=self.workspace_root,
        )

    def sync_all_live(self, client_slug: str) -> Dict[str, Any]:
        from core.crawler.live_sync import reconcile_post_crawl

        domain = ""
        brief_file = self.workspace_root / "tenants" / client_slug / "project_brief.yaml"
        if brief_file.exists():
            try:
                bdata = yaml.safe_load(brief_file.read_text(encoding="utf-8")) or {}
                domain = (bdata.get("business_profile") or {}).get("primary_domain", "")
            except Exception:
                pass
        pages_res = self.get_crawled_pages(client_slug, limit=50000, offset=0)
        links = self.crawl_repo.get_links(client_slug)
        redirects = self.crawl_repo.get_redirects(client_slug)
        return reconcile_post_crawl(
            tenant_slug=client_slug,
            domain=domain or f"https://{client_slug}",
            pages=pages_res.get("pages", []),
            links=links,
            redirects=redirects,
            workspace_root=self.workspace_root,
        )

    def get_freshness(self, client_slug: str) -> Dict[str, Any]:
        from core.crawler.live_sync import get_tenant_freshness

        return get_tenant_freshness(client_slug, workspace_root=self.workspace_root)

    def get_link_graph(self, client_slug: str, run_id: Optional[str] = None) -> Dict[str, Any]:
        """Builds real internal link graph & PageRank from stored crawl_links or crawled_pages."""
        links = []
        try:
            links = self.crawl_repo.get_links(client_slug, run_id=run_id)
        except Exception:
            links = []

        pages_res = self.get_crawled_pages(client_slug, limit=50000, offset=0, run_id=run_id)
        pages = pages_res.get("pages", [])
        if links:
            edges_by_src: Dict[str, List[str]] = {}
            for l in links:
                if l.get("is_internal", 1):
                    edges_by_src.setdefault(l["source_url"], []).append(l["target_url"])
            for p in pages:
                p["internal_links"] = edges_by_src.get(p["url"], [])

        domain_root = ""
        brief_file = self.workspace_root / "tenants" / client_slug / "project_brief.yaml"
        if brief_file.exists():
            try:
                bdata = yaml.safe_load(brief_file.read_text(encoding="utf-8")) or {}
                domain_root = (bdata.get("business_profile") or {}).get("primary_domain", "")
            except Exception:
                pass
        return self.analyze_link_graph(pages, root_url=domain_root)

    def analyze_indexability(self, client_slug: str) -> Dict[str, Any]:
        crawl = self.get_crawl_results(client_slug)
        findings = crawl.get("findings", [])
        blocked = [f for f in findings if "noindex" in f.get("issue_summary", "").lower() or "404" in f.get("issue_summary", "")]
        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "total_urls_checked": len(findings),
            "indexability_issues_count": len(blocked),
            "issues": blocked
        }

    def analyze_link_graph(self, crawl_results: List[Any], root_url: str = "") -> Dict[str, Any]:
        """Calculates PageRank, click depths, and orphan pages using NetworkX."""
        return InternalPageRankAnalyzer.calculate_pagerank(crawl_results, root_url=root_url)

    @staticmethod
    def detect_soft_404(
        url: str,
        status_code: int,
        title: str,
        html: str = "",
        word_count: int = 0
    ) -> Optional[Dict[str, Any]]:
        """Detects 200 OK responses that actually present a 404 page (Soft 404)."""
        if status_code != 200:
            return None

        indicators = [
            "\u0635\u0641\u062d\u0647 \u0645\u0648\u0631\u062f \u0646\u0638\u0631 \u06cc\u0627\u0641\u062a \u0646\u0634\u062f",
            "\u0645\u0637\u0644\u0628 \u06cc\u0627\u0641\u062a \u0646\u0634\u062f",
            "\u06f4\u06f0\u06f4",
            "404 not found",
            "page not found",
        ]
        title_lower = (title or "").lower()
        html_lower = (html or "").lower()

        found_in_title = any(ind in title_lower for ind in indicators)
        found_in_body = any(ind in html_lower for ind in indicators)

        if found_in_title or (found_in_body and word_count < 40):
            return {
                "finding_id": "TECH-SOFT-404",
                "issue_id": "TECH-SOFT-404",
                "category": "INDEXABILITY",
                "url": url,
                "severity": "HIGH",
                "issue_summary": "Page returned HTTP 200 OK but content indicates a 404 error (Soft 404).",
                "data_provenance": "FIELD_OBSERVED",
                "suggested_action": "Return an actual HTTP 404/410 status or 301-redirect to a relevant page.",
                "source": "ADVANCED_AUDIT",
            }
        return None

    @staticmethod
    def detect_faceted_navigation_traps(url: str) -> Optional[Dict[str, Any]]:
        """Detects faceted navigation query traps with 3+ query parameters."""
        import urllib.parse
        parsed = urllib.parse.urlparse(url)
        if not parsed.query:
            return None

        query_params = urllib.parse.parse_qs(parsed.query)
        if len(query_params) >= 3:
            return {
                "finding_id": "TECH-FACET-001",
                "issue_id": "TECH-FACET-001",
                "category": "CRAWLABILITY",
                "url": url,
                "severity": "MEDIUM",
                "issue_summary": f"Faceted navigation crawl trap detected with {len(query_params)} query parameters.",
                "data_provenance": "FIELD_OBSERVED",
                "suggested_action": "Canonicalize non-essential filter parameters to the parent category or apply noindex.",
                "source": "ADVANCED_AUDIT",
            }
        return None

    @staticmethod
    def detect_canonical_and_redirect_chains(
        url: str,
        canonical_url: Optional[str] = None,
        redirect_hops: Optional[List[str]] = None,
        redirect_url: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Detects multi-hop redirect chains and canonical tags pointing to redirecting URLs."""
        findings = []

        if redirect_hops and len(redirect_hops) > 1:
            findings.append({
                "finding_id": "TECH-REDIR-CHAIN",
                "issue_id": "TECH-REDIR-CHAIN",
                "category": "REDIRECTS",
                "url": url,
                "severity": "HIGH",
                "issue_summary": f"Multi-hop redirect chain detected with {len(redirect_hops)} steps ({' -> '.join(redirect_hops[:3])}).",
                "data_provenance": "FIELD_OBSERVED",
                "suggested_action": "Flatten the redirect chain so it points directly to the final destination via 301.",
                "source": "ADVANCED_AUDIT",
            })

        if canonical_url and redirect_url and canonical_url == redirect_url:
            findings.append({
                "finding_id": "TECH-CANON-REDIR",
                "issue_id": "TECH-CANON-REDIR",
                "category": "CANONICAL",
                "url": url,
                "severity": "HIGH",
                "issue_summary": "Canonical tag points to a URL that itself redirects.",
                "data_provenance": "FIELD_OBSERVED",
                "suggested_action": "Update the Canonical URL to point directly to the final HTTP 200 destination page.",
                "source": "ADVANCED_AUDIT",
            })

        return findings

    def inspect_spa_dom_diff(
        self,
        url: str,
        raw_html: str,
        rendered_html: Optional[str] = None
    ) -> Dict[str, Any]:
        """Compares raw static HTML with rendered DOM to identify JavaScript rendering issues."""
        if rendered_html is not None:
            diff = PlaywrightRendererPool.compare_raw_vs_rendered(url, raw_html=raw_html, rendered_html=rendered_html)
            diff.pop("rendered_page", None)
            return diff
        return Crawl4AiAdapter.compare_raw_vs_rendered(url, raw_html=raw_html, rendered_html=rendered_html)
