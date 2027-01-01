"""
SerpTect — Unified Full-Site SEO Audit Pipeline
Orchestrates all specialized SerpTect engines in a zero-overlap layered pipeline:
  Layer 1 (Backbone):    ScrapySeoEngine + TechnicalIssueAuditor + InternalPageRankAnalyzer + SchemaGeoAnalyzer
  Layer 2 (JS/Mobile):   PlaywrightRendererPool (auto SPA + representative template sampling, console errors & robots-blocked CSS/JS)
  Layer 3 (Assets/Infra):SiteOne Crawler (Rust HTTP — broken assets, oversized images >100KB, SSL, caching, Brotli, security)
  Layer 4 (Outbound):    OutboundLinkChecker (`lychee` Rust CLI or `httpx` fallback — broken external links mapped to Inlinks)
  Layer 5 (CWV & GSC):   Optional local Lighthouse Core Web Vitals on templates + optional GSC traffic overlay

Outputs:
  - Structured deck-ready JSON (`audit_report.json`, schema_version="1.0")
  - Executive Technical Markdown Report (`audit_report.md`)
  - Screaming Frog-style Multi-Tab Excel Workbook (`audit_report.xlsx`)
"""

import json
import logging
import time
import urllib.parse
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.crawler.engines.playwright_renderer import PlaywrightRendererPool
from core.crawler.engines.scrapy_seo import ScrapyCrawlExecution, ScrapySeoAdapter
from core.crawler.engines.siteone import SiteOneAdapter, SiteOneCrawlExecution
from core.crawler.issue_auditor import TechnicalIssueAuditor
from core.crawler.models import LinkEdge, RedirectHop, UnifiedCrawlPage
from core.crawler.outbound_link_checker import OutboundCheckReport, OutboundLinkChecker
from core.crawler.pagerank import InternalPageRankAnalyzer
from core.crawler.schema_geo_analyzer import SchemaGeoAnalyzer
from core.providers.provenance import DataProvenance

logger = logging.getLogger(__name__)

_SEVERITY_WEIGHT = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INFO": 0}


def select_representative_templates(
    pages: Sequence[UnifiedCrawlPage],
    root_url: str,
    limit: int = 6,
    gsc_clicks_map: Optional[Dict[str, float]] = None,
) -> List[str]:
    """
    Selects up to `limit` diverse representative 200 HTML pages across URL path templates
    (homepage first, then highest-inlink / highest-traffic URL per structural template bucket).
    """
    if limit <= 0:
        return []
    gsc_clicks_map = gsc_clicks_map or {}
    html_200 = [
        p for p in pages
        if p.status_code == 200 and "html" in (p.content_type or "").lower()
    ]
    if not html_200:
        return []

    root_norm = root_url.rstrip("/").lower()
    selected: List[str] = []
    seen: set = set()

    # 1. Always include homepage if present
    for p in html_200:
        if p.url.rstrip("/").lower() == root_norm:
            selected.append(p.url)
            seen.add(p.url)
            break

    # 2. Bucket remaining URLs by structural path pattern (e.g. "/blog/*", "/fa/projects/*")
    buckets: Dict[str, List[UnifiedCrawlPage]] = {}
    for p in html_200:
        if p.url in seen:
            continue
        segs = [s for s in urllib.parse.urlparse(p.url).path.split("/") if s]
        if not segs:
            bucket = "/"
        elif len(segs) == 1:
            bucket = f"/{segs[0]}"
        elif len(segs) == 2 and segs[0] in ("fa", "en", "ar", "de", "fr", "es"):
            bucket = f"/{segs[0]}/{segs[1]}"
        else:
            bucket = f"/{segs[0]}/{segs[1]}/*" if segs[0] in ("fa", "en", "ar") else f"/{segs[0]}/*"
        buckets.setdefault(bucket, []).append(p)

    # Sort buckets by size descending so major site templates come first
    ranked_buckets = sorted(buckets.items(), key=lambda kv: len(kv[1]), reverse=True)
    for _, b_pages in ranked_buckets:
        if len(selected) >= limit:
            break
        best = max(
            b_pages,
            key=lambda x: (
                gsc_clicks_map.get(x.url, 0.0),
                gsc_clicks_map.get(x.url.rstrip("/"), 0.0),
                x.inlinks_count,
                x.word_count,
            ),
        )
        if best.url not in seen:
            selected.append(best.url)
            seen.add(best.url)

    return selected[:limit]


def compute_health_score(
    pages_crawled: int,
    findings: Sequence[Dict[str, Any]],
    asset_health: Dict[str, Any],
    outbound_broken_count: int,
    geo_access_rate: Optional[float] = None,
) -> Tuple[int, str, Dict[str, int]]:
    """
    Computes an explainable 0-100 health score and A-F grade across 5 technical SEO pillars.
    """
    n = max(pages_crawled, 1)
    by_sev = Counter((f.get("severity") or "INFO").upper() for f in findings)
    by_cat = Counter((f.get("category") or "OTHER").upper() for f in findings)

    # Pillar deductions (capped per pillar so one noisy low-severity rule cannot zero the whole site)
    crit_http = sum(
        1 for f in findings
        if (f.get("severity") or "").upper() in ("CRITICAL", "HIGH")
        and (f.get("category") or "").upper() in ("HTTP_STATUS", "INDEXABILITY", "CANONICAL", "SITEMAP", "REDIRECTS")
    )
    index_score = max(0, 100 - min(70, int(round((crit_http / n) * 140))))

    onpage_issues = sum(
        1 for f in findings
        if (f.get("category") or "").upper() in ("ON_PAGE", "CONTENT", "MOBILE")
        and (f.get("severity") or "").upper() in ("CRITICAL", "HIGH", "MEDIUM")
    )
    onpage_low = sum(
        1 for f in findings
        if (f.get("category") or "").upper() in ("ON_PAGE", "CONTENT", "URL_HYGIENE", "SOCIAL")
        and (f.get("severity") or "").upper() == "LOW"
    )
    onpage_score = max(0, 100 - min(60, int(round((onpage_issues / n) * 90 + (onpage_low / n) * 20))))

    link_high = sum(
        1 for f in findings
        if (f.get("category") or "").upper() in ("INTERNAL_LINKING", "LINKS", "ARCHITECTURE")
        and (f.get("severity") or "").upper() in ("CRITICAL", "HIGH", "MEDIUM")
    ) + outbound_broken_count
    arch_score = max(0, 100 - min(65, int(round((link_high / n) * 100))))

    broken_assets = int(asset_health.get("broken_assets_count", 0) or 0)
    oversized_imgs = int(asset_health.get("oversized_images_count", 0) or 0)
    sec_high = sum(
        1 for f in findings
        if (f.get("category") or "").upper() == "SECURITY"
        and (f.get("severity") or "").upper() in ("CRITICAL", "HIGH")
    )
    sec_low = 1 if by_cat.get("SECURITY", 0) > 0 else 0
    infra_score = max(0, 100 - min(45, broken_assets * 12) - min(20, oversized_imgs * 2) - min(25, sec_high * 10) - sec_low * 5)

    js_schema_bad = sum(
        1 for f in findings
        if (f.get("category") or "").upper() in ("JAVASCRIPT", "STRUCTURED_DATA", "INTERNATIONAL")
        and (f.get("severity") or "").upper() in ("CRITICAL", "HIGH", "MEDIUM")
    )
    geo_pen = 0
    if geo_access_rate is not None and geo_access_rate < 70.0:
        geo_pen = 15
    geo_js_score = max(0, 100 - min(60, int(round((js_schema_bad / n) * 120))) - geo_pen)

    overall = int(round(
        index_score * 0.30
        + onpage_score * 0.20
        + arch_score * 0.20
        + infra_score * 0.15
        + geo_js_score * 0.15
    ))
    overall = max(0, min(100, overall))

    if overall >= 90:
        grade = "A"
    elif overall >= 80:
        grade = "B"
    elif overall >= 70:
        grade = "C"
    elif overall >= 55:
        grade = "D"
    else:
        grade = "F"

    pillars = {
        "indexability_and_crawl": index_score,
        "onpage_and_content": onpage_score,
        "architecture_and_links": arch_score,
        "assets_and_infrastructure": infra_score,
        "js_schema_and_geo": geo_js_score,
    }
    return overall, grade, pillars


def group_findings_for_report(
    findings: Sequence[Dict[str, Any]],
    gsc_clicks_map: Optional[Dict[str, float]] = None,
) -> List[Dict[str, Any]]:
    """Groups granular findings by (issue_type, severity, category) ranked by Severity x Traffic x Volume."""
    gsc_clicks_map = gsc_clicks_map or {}
    groups: Dict[Tuple[str, str, str], Dict[str, Any]] = {}

    for f in findings:
        itype = f.get("issue_type") or f.get("issue_id") or f.get("issue_summary", "UNKNOWN")[:48]
        sev = (f.get("severity") or "INFO").upper()
        cat = (f.get("category") or "TECHNICAL_SEO").upper()
        key = (itype, sev, cat)
        url = f.get("url") or ""
        clicks = gsc_clicks_map.get(url, 0.0) or gsc_clicks_map.get(url.rstrip("/"), 0.0)

        if key not in groups:
            groups[key] = {
                "issue_type": itype,
                "severity": sev,
                "category": cat,
                "affected_count": 0,
                "affected_gsc_clicks": 0.0,
                "recommendation": f.get("remediation_recommendation") or f.get("suggested_action") or "",
                "source": f.get("source") or "",
                "sample_urls": [],
                "sample_summaries": [],
            }
        g = groups[key]
        g["affected_count"] += 1
        g["affected_gsc_clicks"] = round(g["affected_gsc_clicks"] + clicks, 1)
        if url and url not in g["sample_urls"] and len(g["sample_urls"]) < 10:
            g["sample_urls"].append(url)
        summ = f.get("issue_summary") or ""
        if summ and len(g["sample_summaries"]) < 3 and summ not in g["sample_summaries"]:
            g["sample_summaries"].append(summ)

    ranked = sorted(
        groups.values(),
        key=lambda g: (
            _SEVERITY_WEIGHT.get(g["severity"], 0),
            1 if g["affected_gsc_clicks"] > 0 else 0,
            g["affected_gsc_clicks"],
            g["affected_count"],
        ),
        reverse=True,
    )
    return ranked


@dataclass
class FullSiteAuditResult:
    success: bool
    target_url: str
    report: Dict[str, Any] = field(default_factory=dict)
    json_path: Optional[str] = None
    markdown_path: Optional[str] = None
    xlsx_path: Optional[str] = None
    execution_time_sec: float = 0.0
    error_message: Optional[str] = None


class FullSiteAuditPipeline:
    """
    Production layered SEO audit pipeline orchestrating Scrapy, Playwright, SiteOne HTTP,
    lychee Outbound Checker, Internal PageRank, Schema/GEO, local Lighthouse CWV, and GSC overlay.
    """

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.scrapy_adapter = ScrapySeoAdapter(workspace_root=self.workspace_root)
        self.siteone_adapter = SiteOneAdapter(workspace_root=self.workspace_root)
        self.outbound_checker = OutboundLinkChecker(workspace_root=self.workspace_root)
        self.playwright_pool = PlaywrightRendererPool()

    def run(
        self,
        url: str,
        max_urls: int = 500,
        max_depth: int = 0,
        js_render: str = "sample",
        js_sample_limit: int = 6,
        js_mobile: bool = True,
        run_siteone_assets: bool = True,
        siteone_max_urls: Optional[int] = None,
        check_outbound_links: bool = True,
        outbound_max_urls: int = 250,
        run_geo_audit: bool = True,
        run_cwv: bool = True,
        cwv_max_urls: int = 5,
        gsc_property: Optional[str] = None,
        gsc_credentials_path: Optional[Path] = None,
        gsc_days: int = 28,
        tenant_slug: Optional[str] = None,
        persist_to_db: bool = False,
        respect_robots_txt: bool = True,
        allow_localhost: bool = False,
        output_dir: Optional[Path] = None,
    ) -> FullSiteAuditResult:
        t0 = time.perf_counter()
        clean_url = (url or "").strip()
        if not clean_url.startswith(("http://", "https://")):
            clean_url = "https://" + clean_url
        parsed_root = urllib.parse.urlparse(clean_url)
        origin = f"{parsed_root.scheme}://{parsed_root.netloc}"

        engines_used: List[str] = []
        timings: Dict[str, float] = {}

        # ------------------------------------------------------------------
        # LAYER 1: ScrapySeoEngine Backbone (HTML, Link Graph, Canonicals, Hreflang, Schema)
        # ------------------------------------------------------------------
        t1 = time.perf_counter()
        scrapy_js_mode = js_render if js_render in ("off", "auto", "always") else "auto"
        sc_exec: ScrapyCrawlExecution = self.scrapy_adapter.crawl(
            url=clean_url,
            max_urls=max_urls,
            max_depth=max_depth,
            timeout_sec=max(120, min(900, max_urls * 2)),
            tenant_slug=tenant_slug,
            respect_robots_txt=respect_robots_txt,
            js_render=scrapy_js_mode,
            allow_localhost=allow_localhost,
            persist_to_db=persist_to_db,
        )
        timings["layer1_scrapy_sec"] = round(time.perf_counter() - t1, 2)
        if not sc_exec.success or not sc_exec.pages:
            return FullSiteAuditResult(
                success=False,
                target_url=clean_url,
                execution_time_sec=round(time.perf_counter() - t0, 2),
                error_message=sc_exec.error_message or "Scrapy backbone crawl produced 0 pages.",
            )
        engines_used.append("SCRAPY_SEO")

        pages: List[UnifiedCrawlPage] = list(sc_exec.pages)
        edges: List[LinkEdge] = list(sc_exec.links)
        redirects: List[RedirectHop] = list(sc_exec.redirects)
        pages_by_url: Dict[str, UnifiedCrawlPage] = {p.url: p for p in pages}

        # ------------------------------------------------------------------
        # OPTIONAL GSC OVERLAY (run early so template sampling & findings prioritize traffic!)
        # ------------------------------------------------------------------
        gsc_overlay: Dict[str, Any] = {"connected": False, "property": gsc_property, "pages_matched": 0}
        gsc_page_metrics: Dict[str, Dict[str, Any]] = {}
        gsc_clicks_map: Dict[str, float] = {}
        if gsc_property:
            t_gsc = time.perf_counter()
            gsc_overlay, gsc_page_metrics, gsc_clicks_map = self._fetch_gsc_overlay(
                gsc_property=gsc_property,
                credentials_path=gsc_credentials_path,
                days=gsc_days,
            )
            timings["gsc_overlay_sec"] = round(time.perf_counter() - t_gsc, 2)
            if gsc_overlay.get("connected"):
                engines_used.append("GSC_API")

        # ------------------------------------------------------------------
        # LAYER 2: Playwright Template Sampling & Mobile JS Diagnostics
        # ------------------------------------------------------------------
        t2 = time.perf_counter()
        js_summary: Dict[str, Any] = {
            "mode": js_render,
            "emulated_device": "mobile" if js_mobile else "desktop",
            "rendered_urls": [],
            "js_dependent_urls": [],
            "console_error_pages": [],
            "robots_blocked_resource_pages": [],
        }
        already_rendered = {p.url for p in pages if p.js_rendered}
        if js_render == "sample" and PlaywrightRendererPool.check_health().get("browser_available"):
            sample_targets = select_representative_templates(
                pages=pages,
                root_url=clean_url,
                limit=js_sample_limit,
                gsc_clicks_map=gsc_clicks_map,
            )
            to_render = [u for u in sample_targets if u not in already_rendered]
            if to_render:
                engines_used.append("PLAYWRIGHT_TEMPLATE_AUDIT")
                raw_pages_map = {u: pages_by_url[u] for u in to_render if u in pages_by_url}
                pw_map = self.playwright_pool.render_urls_sync(
                    urls=to_render,
                    raw_pages_map=raw_pages_map,
                    base_domain=clean_url,
                    max_contexts=min(4, len(to_render)),
                    page_timeout_ms=20000,
                    wait_until="load" if allow_localhost else "networkidle",
                    allow_localhost=allow_localhost,
                    mobile=js_mobile,
                    check_robots_resources=True,
                )
                for r_url, r_info in pw_map.items():
                    if not r_info.get("success"):
                        continue
                    p_obj = pages_by_url.get(r_url)
                    diff = r_info.get("diff") or {}
                    if p_obj:
                        p_obj.js_rendered = True
                        p_obj.js_dependent = bool(diff.get("js_dependent", False))
                        p_obj.js_diff = {k: v for k, v in diff.items() if k != "rendered_page"}
        elif already_rendered:
            engines_used.append("PLAYWRIGHT_AUTO")

        for p in pages:
            if p.js_rendered:
                js_summary["rendered_urls"].append(p.url)
                if p.js_dependent:
                    js_summary["js_dependent_urls"].append(p.url)
                jd = p.js_diff or {}
                c_errs = list(jd.get("console_errors") or []) + list(jd.get("page_errors") or [])
                if c_errs:
                    js_summary["console_error_pages"].append({"url": p.url, "errors": c_errs[:5]})
                b_res = list(jd.get("blocked_by_robots_resources") or [])
                if b_res:
                    js_summary["robots_blocked_resource_pages"].append({"url": p.url, "resources": b_res[:10]})
        timings["layer2_playwright_sec"] = round(time.perf_counter() - t2, 2)

        # Re-run TechnicalIssueAuditor after Layer 2 so newly discovered JS console errors & blocked CSS/JS are audited!
        base_findings = TechnicalIssueAuditor.audit(
            pages=pages,
            links=edges,
            redirects=redirects,
            root_url=clean_url,
            sitemap_urls=set(sc_exec.sitemap_urls or []),
        )

        # Internal PageRank & Click Depth
        pr = InternalPageRankAnalyzer.calculate_pagerank(sc_exec.crawl_results, root_url=clean_url)

        # ------------------------------------------------------------------
        # LAYER 3: SiteOne Crawler (Rust HTTP) — Asset Health, Caching, SSL, Security
        # ------------------------------------------------------------------
        t3 = time.perf_counter()
        siteone_summary: Dict[str, Any] = {"executed": False}
        asset_health: Dict[str, Any] = {}
        infra_summary: Dict[str, Any] = {}
        siteone_findings: List[Dict[str, Any]] = []
        if run_siteone_assets and self.siteone_adapter.detect_installation():
            so_limit = siteone_max_urls or min(max(max_urls * 3, 250), 1500)
            so_out_dir = (output_dir / "_siteone_raw") if output_dir else None
            so_exec: SiteOneCrawlExecution = self.siteone_adapter.crawl(
                url=clean_url,
                browser=False,
                max_urls=so_limit,
                max_depth=max_depth,
                timeout_sec=180,
                respect_robots_txt=respect_robots_txt,
                output_dir=so_out_dir,
            )
            if so_exec.success:
                engines_used.append("SITEONE_HTTP")
                asset_health = dict((so_exec.summary or {}).get("asset_health") or {})
                infra_summary = dict((so_exec.summary or {}).get("infrastructure") or {})
                siteone_summary = {
                    "executed": True,
                    "quality_scores": (so_exec.summary or {}).get("quality_scores"),
                    "stats": (so_exec.summary or {}).get("stats"),
                    "asset_health": asset_health,
                    "infrastructure": infra_summary,
                }
                # Only import non-overlapping SiteOne findings (ASSETS, PERFORMANCE, Brotli/Compression, SSL/Security summary)
                for sf in so_exec.findings:
                    cat = (sf.get("category") or "").upper()
                    summ = sf.get("issue_summary") or ""
                    if cat in ("ASSETS", "PERFORMANCE") or "[brotli-support]" in summ or "[ssl" in summ.lower():
                        sf_norm = dict(sf)
                        if "Oversized Image" in summ:
                            sf_norm["issue_type"] = "OVERSIZED_IMAGE"
                        elif "Oversized" in summ:
                            sf_norm["issue_type"] = "OVERSIZED_ASSET_BUNDLE"
                        elif "Broken Asset" in summ:
                            sf_norm["issue_type"] = "BROKEN_ASSET"
                        elif "[brotli-support]" in summ:
                            sf_norm["issue_type"] = "NO_BROTLI_COMPRESSION"
                            sf_norm["category"] = "PERFORMANCE"
                        else:
                            sf_norm["issue_type"] = "SITEONE_INFRA_NOTICE"
                        siteone_findings.append(sf_norm)
            else:
                siteone_summary = {"executed": False, "error": so_exec.error_message}
        timings["layer3_siteone_sec"] = round(time.perf_counter() - t3, 2)

        # ------------------------------------------------------------------
        # LAYER 4: Outbound External Link Audit (`lychee` Rust CLI / `httpx` fallback)
        # ------------------------------------------------------------------
        t4 = time.perf_counter()
        outbound_report: Optional[OutboundCheckReport] = None
        outbound_findings: List[Dict[str, Any]] = []
        if check_outbound_links:
            ext_inlinks = OutboundLinkChecker.build_external_inlinks_map(pages, edges)
            outbound_report = self.outbound_checker.check_external_links(
                external_inlinks=ext_inlinks,
                max_urls=outbound_max_urls,
                timeout_sec=12,
                allow_localhost=allow_localhost,
            )
            if outbound_report.engine not in ("SKIPPED",):
                engines_used.append(outbound_report.engine)
            outbound_findings = list(outbound_report.findings)
        timings["layer4_outbound_sec"] = round(time.perf_counter() - t4, 2)

        # ------------------------------------------------------------------
        # LAYER 5a: GEO & AI Search Readiness (`robots.txt` AI bots + `llms.txt` + Schema)
        # ------------------------------------------------------------------
        t5 = time.perf_counter()
        geo_summary: Dict[str, Any] = {"executed": False}
        geo_findings: List[Dict[str, Any]] = []
        if run_geo_audit:
            ai_bots = SchemaGeoAnalyzer.audit_ai_bots_in_robotstxt(robotstxt_url=f"{origin}/robots.txt")
            llms_info = SchemaGeoAnalyzer.check_llms_txt(origin)
            schema_pages_cnt = sum(1 for p in pages if (p.schemas or {}).get("schema_types"))
            schema_types_counter: Counter = Counter()
            for p in pages:
                for st in (p.schemas or {}).get("schema_types") or []:
                    schema_types_counter[st] += 1
            geo_summary = {
                "executed": True,
                "ai_bots_total": ai_bots.get("total_bots", 0),
                "ai_bots_allowed_count": len(ai_bots.get("allowed_bots") or []),
                "ai_bots_blocked_count": len(ai_bots.get("blocked_bots") or []),
                "ai_bots_blocked": ai_bots.get("blocked_bots") or [],
                "ai_bot_access_rate": ai_bots.get("bot_access_rate", 100.0),
                "llms_txt_status": llms_info.get("status", "MISSING"),
                "llms_txt_exists": bool(llms_info.get("exists")),
                "schema_pages_count": schema_pages_cnt,
                "schema_coverage_pct": round(schema_pages_cnt / max(len(pages), 1) * 100.0, 1),
                "schema_types_distribution": dict(schema_types_counter.most_common(15)),
            }
            if not llms_info.get("exists"):
                geo_findings.append({
                    "finding_id": "GEO-001",
                    "issue_id": "GEO-LLMS-MISSING",
                    "category": "GEO",
                    "issue_type": "MISSING_LLMS_TXT",
                    "severity": "LOW",
                    "url": f"{origin}/llms.txt",
                    "status_code": 404,
                    "issue_summary": f"No /llms.txt file published on {origin}.",
                    "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                    "source": "SCHEMA_GEO_ANALYZER",
                    "remediation_recommendation": "Publish a concise /llms.txt index guiding AI assistants to canonical docs and services.",
                })
            if geo_summary["ai_bots_blocked_count"] > 0:
                geo_findings.append({
                    "finding_id": "GEO-002",
                    "issue_id": "GEO-AI-BOTS-BLOCKED",
                    "category": "GEO",
                    "issue_type": "AI_BOTS_BLOCKED_IN_ROBOTS",
                    "severity": "MEDIUM",
                    "url": f"{origin}/robots.txt",
                    "status_code": 200,
                    "issue_summary": (
                        f"{geo_summary['ai_bots_blocked_count']} AI crawler(s) blocked in robots.txt: "
                        + ", ".join(geo_summary["ai_bots_blocked"][:8])
                    ),
                    "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                    "source": "SCHEMA_GEO_ANALYZER",
                    "remediation_recommendation": "Review robots.txt rules if AI search citation visibility (ChatGPT/Perplexity/Gemini) is desired.",
                })
        timings["layer5a_geo_sec"] = round(time.perf_counter() - t5, 2)

        # ------------------------------------------------------------------
        # LAYER 5b: Optional Local Core Web Vitals (Lighthouse CLI on templates)
        # ------------------------------------------------------------------
        t_cwv = time.perf_counter()
        cwv_summary: Dict[str, Any] = {"executed": False}
        cwv_findings: List[Dict[str, Any]] = []
        if run_cwv:
            try:
                from core.crawler.cwv_auditor import LocalCwvAuditor

                cwv_auditor = LocalCwvAuditor(workspace_root=self.workspace_root)
                if cwv_auditor.is_available():
                    cwv_targets = select_representative_templates(
                        pages=pages,
                        root_url=clean_url,
                        limit=cwv_max_urls,
                        gsc_clicks_map=gsc_clicks_map,
                    )
                    cwv_rep = cwv_auditor.audit_urls(
                        urls=cwv_targets,
                        form_factor="mobile",
                        allow_localhost=allow_localhost,
                    )
                    cwv_summary = cwv_rep.to_dict()
                    cwv_findings = list(cwv_rep.findings)
                    if cwv_rep.success and cwv_rep.results:
                        engines_used.append(cwv_rep.engine)
                else:
                    cwv_summary = {"executed": False, "reason": "Local Lighthouse CLI not installed."}
            except Exception as exc:
                cwv_summary = {"executed": False, "error": str(exc)}
        timings["layer5b_cwv_sec"] = round(time.perf_counter() - t_cwv, 2)

        # ------------------------------------------------------------------
        # MERGE, SCORE & ASSEMBLE CANVA-READY REPORT
        # ------------------------------------------------------------------
        all_findings = base_findings + siteone_findings + outbound_findings + geo_findings + cwv_findings
        sev_counts = Counter((f.get("severity") or "INFO").upper() for f in all_findings)
        grouped_issues = group_findings_for_report(all_findings, gsc_clicks_map=gsc_clicks_map)

        html_pages = [p for p in pages if "html" in (p.content_type or "").lower()]
        indexable_cnt = sum(1 for p in html_pages if p.indexability == "Indexable")
        non_indexable_cnt = len(html_pages) - indexable_cnt
        broken_internal_cnt = sum(1 for p in pages if p.status_code >= 400 or p.status_code == 0)
        outbound_broken_cnt = len(outbound_report.broken_links) if outbound_report else 0

        overall_score, health_grade, pillar_scores = compute_health_score(
            pages_crawled=len(html_pages) or len(pages),
            findings=all_findings,
            asset_health=asset_health,
            outbound_broken_count=outbound_broken_cnt,
            geo_access_rate=geo_summary.get("ai_bot_access_rate") if geo_summary.get("executed") else None,
        )

        # TTFB / response time percentiles
        latencies = sorted(p.response_time_ms for p in html_pages if p.response_time_ms > 0)
        avg_ttfb = round(sum(latencies) / len(latencies), 1) if latencies else 0.0
        p90_ttfb = latencies[min(len(latencies) - 1, int(len(latencies) * 0.9))] if latencies else 0.0

        depth_hist = dict(sorted(Counter(p.crawl_depth for p in html_pages).items()))
        status_hist = dict(sorted(Counter(str(p.status_code) for p in pages).items()))

        total_sec = round(time.perf_counter() - t0, 2)
        timings["total_sec"] = total_sec

        kpis = {
            "overall_health_score": overall_score,
            "health_grade": health_grade,
            "pillar_scores": pillar_scores,
            "pages_crawled_html": len(html_pages),
            "urls_crawled_total": len(pages),
            "sitemap_urls_found": len(sc_exec.sitemap_urls or []),
            "indexable_pages": indexable_cnt,
            "non_indexable_pages": non_indexable_cnt,
            "broken_internal_urls": broken_internal_cnt,
            "redirect_hops_total": len(redirects),
            "broken_external_links": outbound_broken_cnt,
            "broken_assets": int(asset_health.get("broken_assets_count", 0) or 0),
            "oversized_images": int(asset_health.get("oversized_images_count", 0) or 0),
            "orphan_pages": len(pr.get("orphan_pages") or []),
            "internal_link_edges": len(edges),
            "avg_response_ms": avg_ttfb,
            "p90_response_ms": p90_ttfb,
            "js_rendered_pages": len(js_summary["rendered_urls"]),
            "js_dependent_pages": len(js_summary["js_dependent_urls"]),
            "geo_ai_bot_access_rate": geo_summary.get("ai_bot_access_rate"),
            "llms_txt_status": geo_summary.get("llms_txt_status"),
            "cwv_avg_performance": cwv_summary.get("avg_performance_score") if cwv_summary.get("executed") else None,
            "cwv_avg_lcp_ms": cwv_summary.get("avg_lcp_ms") if cwv_summary.get("executed") else None,
            "cwv_avg_cls": cwv_summary.get("avg_cls") if cwv_summary.get("executed") else None,
            "findings_total": len(all_findings),
            "findings_by_severity": {
                "CRITICAL": sev_counts.get("CRITICAL", 0),
                "HIGH": sev_counts.get("HIGH", 0),
                "MEDIUM": sev_counts.get("MEDIUM", 0),
                "LOW": sev_counts.get("LOW", 0),
                "INFO": sev_counts.get("INFO", 0),
            },
        }

        slide_cards = self._build_slide_cards(
            domain=parsed_root.netloc,
            kpis=kpis,
            grouped_issues=grouped_issues,
            asset_health=asset_health,
            geo_summary=geo_summary,
            cwv_summary=cwv_summary,
        )

        # Compact per-page records (merged with GSC metrics when available)
        page_rows: List[Dict[str, Any]] = []
        pr_dist = pr.get("pagerank_distribution") or {}
        for p in pages:
            gm = gsc_page_metrics.get(p.url) or gsc_page_metrics.get(p.url.rstrip("/")) or {}
            page_rows.append({
                "url": p.url,
                "status_code": p.status_code,
                "content_type": p.content_type,
                "indexability": p.indexability,
                "indexability_status": p.indexability_status,
                "title": p.title,
                "title_length": p.title_length,
                "title_pixel_width": p.title_pixel_width,
                "meta_desc_length": p.meta_desc_length,
                "h1": p.h1[0] if p.h1 else "",
                "h1_count": len(p.h1),
                "canonical": p.canonical,
                "meta_robots": p.meta_robots,
                "crawl_depth": p.crawl_depth,
                "inlinks_count": p.inlinks_count,
                "outlinks_count": p.outlinks_count,
                "external_outlinks_count": p.external_outlinks_count,
                "word_count": p.word_count,
                "images_total": p.images_total,
                "images_missing_alt": p.images_missing_alt,
                "hreflang_count": len(p.hreflang or []),
                "schema_types": (p.schemas or {}).get("schema_types") or [],
                "response_time_ms": p.response_time_ms,
                "pagerank": round(float(pr_dist.get(p.url, 0.0)), 6),
                "js_rendered": p.js_rendered,
                "js_dependent": p.js_dependent,
                "in_sitemap": p.in_sitemap,
                "gsc_clicks": gm.get("clicks"),
                "gsc_impressions": gm.get("impressions"),
                "gsc_position": gm.get("position"),
            })

        report: Dict[str, Any] = {
            "schema_version": "1.0",
            "deck_ready": True,
            "meta": {
                "target_url": clean_url,
                "domain": parsed_root.netloc,
                "audited_at": datetime.now(timezone.utc).isoformat(),
                "engines_used": engines_used,
                "timings": timings,
                "data_provenance": DataProvenance.FIELD_OBSERVED.value,
            },
            "executive_kpis": kpis,
            "slide_cards": slide_cards,
            "issues_grouped": grouped_issues,
            "architecture": {
                "status_distribution": status_hist,
                "depth_distribution": depth_hist,
                "top_pagerank_hubs": (pr.get("top_hubs") or [])[:15],
                "orphan_pages": (pr.get("orphan_pages") or [])[:50],
                "blocked_by_robots": list(sc_exec.blocked_by_robots or [])[:50],
                "redirects_count": len(redirects),
                "redirects_sample": [r.to_dict() for r in redirects[:50]],
            },
            "js_rendering": js_summary,
            "assets_and_infra": siteone_summary,
            "outbound_links": outbound_report.to_dict() if outbound_report else {"executed": False},
            "geo_ai_readiness": geo_summary,
            "cwv": cwv_summary,
            "gsc_overlay": gsc_overlay,
            "pages": page_rows,
            "findings": all_findings,
        }

        json_path = md_path = xlsx_path = None
        if output_dir is not None:
            output_dir = Path(output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)
            jp = output_dir / "audit_report.json"
            mp = output_dir / "audit_report.md"
            xp = output_dir / "audit_report.xlsx"

            jp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            mp.write_text(self.render_markdown(report), encoding="utf-8")
            self.export_xlsx(report, xp)

            json_path = str(jp)
            md_path = str(mp)
            xlsx_path = str(xp)

        return FullSiteAuditResult(
            success=True,
            target_url=clean_url,
            report=report,
            json_path=json_path,
            markdown_path=md_path,
            xlsx_path=xlsx_path,
            execution_time_sec=total_sec,
        )

    def _fetch_gsc_overlay(
        self,
        gsc_property: str,
        credentials_path: Optional[Path],
        days: int,
    ) -> Tuple[Dict[str, Any], Dict[str, Dict[str, Any]], Dict[str, float]]:
        try:
            from datetime import timedelta
            from core.providers.gsc_provider import GoogleSearchConsoleProvider

            provider = GoogleSearchConsoleProvider(
                workspace_root=self.workspace_root,
                credentials_path=credentials_path,
            )
            end_d = datetime.now(timezone.utc).date() - timedelta(days=2)
            start_d = end_d - timedelta(days=max(1, days))
            resp = provider.query_search_analytics(
                property_id=gsc_property,
                start_date=start_d.isoformat(),
                end_date=end_d.isoformat(),
                dimensions=["page"],
                row_limit=1000,
            )
            rows = resp.get("rows") or []
            metrics: Dict[str, Dict[str, Any]] = {}
            clicks_map: Dict[str, float] = {}
            total_clicks = 0.0
            total_impr = 0.0
            for r in rows:
                keys = r.get("keys") or []
                if not keys:
                    continue
                u = keys[0]
                c = float(r.get("clicks", 0) or 0)
                imp = float(r.get("impressions", 0) or 0)
                pos = round(float(r.get("position", 0) or 0), 1)
                ctr = round(float(r.get("ctr", 0) or 0) * 100.0, 2)
                metrics[u] = {"clicks": int(c), "impressions": int(imp), "ctr_pct": ctr, "position": pos}
                clicks_map[u] = c
                total_clicks += c
                total_impr += imp
            overlay = {
                "connected": True,
                "property": gsc_property,
                "date_range": f"{start_d.isoformat()} .. {end_d.isoformat()}",
                "pages_in_gsc": len(metrics),
                "total_clicks": int(total_clicks),
                "total_impressions": int(total_impr),
                "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
            }
            return overlay, metrics, clicks_map
        except Exception as exc:
            logger.warning("GSC overlay skipped: %s", exc)
            return {"connected": False, "property": gsc_property, "error": str(exc)}, {}, {}

    @staticmethod
    def _build_slide_cards(
        domain: str,
        kpis: Dict[str, Any],
        grouped_issues: List[Dict[str, Any]],
        asset_health: Dict[str, Any],
        geo_summary: Dict[str, Any],
        cwv_summary: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Pre-structured executive summary cards ready for presentation or reporting tools."""
        top_actions = [
            {
                "priority": g["severity"],
                "issue": g["issue_type"],
                "count": g["affected_count"],
                "action": g["recommendation"],
            }
            for g in grouped_issues[:6]
        ]
        return [
            {
                "slide_id": "overview",
                "title": f"Technical SEO Health — {domain}",
                "headline_metric": f"{kpis['overall_health_score']}/100 (Grade {kpis['health_grade']})",
                "metrics": [
                    {"label": "HTML Pages Crawled", "value": kpis["pages_crawled_html"]},
                    {"label": "Indexable Pages", "value": kpis["indexable_pages"]},
                    {"label": "Critical + High Issues", "value": kpis["findings_by_severity"]["CRITICAL"] + kpis["findings_by_severity"]["HIGH"]},
                    {"label": "Avg Response (ms)", "value": kpis["avg_response_ms"]},
                ],
            },
            {
                "slide_id": "pillars",
                "title": "5-Pillar Technical Breakdown",
                "metrics": [
                    {"label": k.replace("_", " ").title(), "value": v}
                    for k, v in kpis["pillar_scores"].items()
                ],
            },
            {
                "slide_id": "assets_and_cwv",
                "title": "Assets, Speed & Core Web Vitals",
                "metrics": [
                    {"label": "Broken Assets", "value": asset_health.get("broken_assets_count", 0)},
                    {"label": "Oversized Images (>100KB)", "value": asset_health.get("oversized_images_count", 0)},
                    {"label": "Mobile Lighthouse Perf", "value": cwv_summary.get("avg_performance_score") if cwv_summary.get("executed") else "N/A"},
                    {"label": "Avg Mobile LCP (ms)", "value": cwv_summary.get("avg_lcp_ms") if cwv_summary.get("executed") else "N/A"},
                ],
            },
            {
                "slide_id": "geo_ai",
                "title": "AI Search & GEO Readiness",
                "metrics": [
                    {"label": "AI Bots Allowed", "value": f"{geo_summary.get('ai_bot_access_rate', 'N/A')}%"},
                    {"label": "llms.txt Status", "value": geo_summary.get("llms_txt_status", "N/A")},
                    {"label": "Schema Coverage", "value": f"{geo_summary.get('schema_coverage_pct', 'N/A')}%"},
                    {"label": "JS-Dependent Pages", "value": kpis["js_dependent_pages"]},
                ],
            },
            {
                "slide_id": "priority_roadmap",
                "title": "Top Priority Remediation Roadmap",
                "items": top_actions,
            },
        ]

    @staticmethod
    def render_markdown(report: Dict[str, Any]) -> str:
        meta = report["meta"]
        kpis = report["executive_kpis"]
        sev = kpis["findings_by_severity"]
        lines = [
            f"# Full-Site Technical SEO Audit — `{meta['domain']}`",
            "",
            f"- **Target:** {meta['target_url']}",
            f"- **Audited At:** {meta['audited_at']}",
            f"- **Engines Used:** {', '.join(meta['engines_used'])}",
            f"- **Total Time:** {meta['timings'].get('total_sec')}s",
            "",
            "## 1. Executive Health Score",
            "",
            f"**Overall Health Score:** **{kpis['overall_health_score']}/100 (Grade {kpis['health_grade']})**",
            "",
            "| Pillar | Score |",
            "| :--- | :---: |",
        ]
        for pk, pv in kpis["pillar_scores"].items():
            lines.append(f"| {pk.replace('_', ' ').title()} | {pv}/100 |")

        lines.extend([
            "",
            "### Key Crawl KPIs",
            "",
            "| Metric | Value |",
            "| :--- | :---: |",
            f"| HTML Pages Crawled / Sitemap URLs | {kpis['pages_crawled_html']} / {kpis['sitemap_urls_found']} |",
            f"| Indexable / Non-Indexable | {kpis['indexable_pages']} / {kpis['non_indexable_pages']} |",
            f"| Internal Link Edges / Orphan Pages | {kpis['internal_link_edges']} / {kpis['orphan_pages']} |",
            f"| Broken Internal / Broken External Links | {kpis['broken_internal_urls']} / {kpis['broken_external_links']} |",
            f"| Broken Assets / Oversized Images (>100KB) | {kpis['broken_assets']} / {kpis['oversized_images']} |",
            f"| Avg / P90 HTML Response Time | {kpis['avg_response_ms']} ms / {kpis['p90_response_ms']} ms |",
            f"| JS Rendered / JS-Dependent Pages | {kpis['js_rendered_pages']} / {kpis['js_dependent_pages']} |",
            f"| GEO AI Bot Access / `llms.txt` | {kpis['geo_ai_bot_access_rate']}% / `{kpis['llms_txt_status']}` |",
            f"| Findings (Critical / High / Med / Low / Info) | {sev['CRITICAL']} / {sev['HIGH']} / {sev['MEDIUM']} / {sev['LOW']} / {sev['INFO']} |",
            "",
            "## 2. Prioritized Issues Summary",
            "",
            "| Severity | Category | Issue Type | Affected | Recommendation |",
            "| :---: | :--- | :--- | :---: | :--- |",
        ])
        for g in report.get("issues_grouped", [])[:25]:
            lines.append(
                f"| **{g['severity']}** | {g['category']} | `{g['issue_type']}` | {g['affected_count']} | {g['recommendation']} |"
            )

        cwv = report.get("cwv") or {}
        if cwv.get("executed") and cwv.get("results"):
            lines.extend([
                "",
                "## 3. Core Web Vitals (Local Mobile Lighthouse Templates)",
                "",
                "| URL | Perf | SEO | A11y | LCP (ms) | CLS | TBT (ms) |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
            ])
            for r in cwv["results"]:
                lines.append(
                    f"| {r['url']} | {r.get('performance_score')} | {r.get('seo_score')} | {r.get('accessibility_score')} | {r.get('lcp_ms')} | {r.get('cls')} | {r.get('tbt_ms')} |"
                )

        out = report.get("outbound_links") or {}
        if out.get("total_external_checked", 0) > 0:
            lines.extend([
                "",
                "## 4. Outbound External Link Audit",
                "",
                f"- Checked: **{out['total_external_checked']}** | OK: **{out['successful_count']}** | Broken: **{out['broken_count']}** | Timeout: **{out['timeout_count']}** | Bot-Gated (403/429/999): **{out['bot_gated_count']}**",
            ])
            for b in (out.get("broken_links") or [])[:15]:
                lines.append(f"  - `[BROKEN {b.get('status_code')}]` {b['url']} (linked from {b['inlinks_count']} page(s): `{b['inlinks'][0] if b['inlinks'] else ''}`)")

        return "\n".join(lines) + "\n"

    @staticmethod
    def export_xlsx(report: Dict[str, Any], out_path: Path) -> None:
        """Exports a Screaming Frog-style multi-sheet Excel workbook."""
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill

        wb = Workbook()
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="1F2937", end_color="1F2937", fill_type="solid")

        def _style_header(ws):
            for cell in ws[1]:
                cell.font = header_font
                cell.fill = header_fill
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions

        # Sheet 1: Executive Summary
        ws_exec = wb.active
        ws_exec.title = "Executive Summary"
        ws_exec.append(["Metric", "Value"])
        kpis = report["executive_kpis"]
        ws_exec.append(["Domain", report["meta"]["domain"]])
        ws_exec.append(["Audited At", report["meta"]["audited_at"]])
        ws_exec.append(["Engines Used", ", ".join(report["meta"]["engines_used"])])
        ws_exec.append(["Overall Health Score", f"{kpis['overall_health_score']}/100 (Grade {kpis['health_grade']})"])
        for k, v in kpis.items():
            if not isinstance(v, dict):
                ws_exec.append([k, v])
        _style_header(ws_exec)

        # Sheet 2: Issues Summary
        ws_grp = wb.create_sheet("Issues Summary")
        ws_grp.append(["Severity", "Category", "Issue Type", "Affected Count", "Affected GSC Clicks", "Recommendation", "Sample URLs"])
        for g in report.get("issues_grouped", []):
            ws_grp.append([
                g["severity"], g["category"], g["issue_type"], g["affected_count"],
                g.get("affected_gsc_clicks", 0), g["recommendation"], "\n".join(g.get("sample_urls") or [])
            ])
        _style_header(ws_grp)

        # Sheet 3: All Pages (Internal)
        ws_pages = wb.create_sheet("All Pages")
        ws_pages.append([
            "URL", "Status", "Indexability", "Indexability Status", "Title", "Title Len", "Title Px",
            "Meta Desc Len", "H1", "H1 Count", "Canonical", "Depth", "Inlinks", "Outlinks", "Ext Links",
            "Words", "Imgs", "Missing Alt", "Hreflang", "Schemas", "TTFB ms", "PageRank",
            "JS Rendered", "JS Dependent", "In Sitemap", "GSC Clicks", "GSC Impr", "GSC Pos"
        ])
        for p in report.get("pages", []):
            ws_pages.append([
                p["url"], p["status_code"], p["indexability"], p["indexability_status"], p["title"],
                p["title_length"], p["title_pixel_width"], p["meta_desc_length"], p["h1"], p["h1_count"],
                p["canonical"], p["crawl_depth"], p["inlinks_count"], p["outlinks_count"],
                p["external_outlinks_count"], p["word_count"], p["images_total"], p["images_missing_alt"],
                p["hreflang_count"], ", ".join(p.get("schema_types") or []), p["response_time_ms"],
                p["pagerank"], p["js_rendered"], p["js_dependent"], p["in_sitemap"],
                p.get("gsc_clicks"), p.get("gsc_impressions"), p.get("gsc_position"),
            ])
        _style_header(ws_pages)

        # Sheet 4: All Findings
        ws_f = wb.create_sheet("All Findings")
        ws_f.append(["Severity", "Category", "Issue Type", "URL", "Status", "Source", "Summary", "Recommendation"])
        for f in report.get("findings", []):
            ws_f.append([
                f.get("severity"), f.get("category"), f.get("issue_type") or f.get("issue_id"),
                f.get("url"), f.get("status_code"), f.get("source"),
                f.get("issue_summary"), f.get("remediation_recommendation") or f.get("suggested_action"),
            ])
        _style_header(ws_f)

        # Sheet 5: Outbound Links
        ws_ext = wb.create_sheet("Outbound Links")
        ws_ext.append(["Classification", "Severity", "Status Code", "External URL", "Inlinks Count", "Source Pages", "Detail"])
        ob = report.get("outbound_links") or {}
        for bucket in ("broken_links", "timed_out_links", "bot_gated_links"):
            for item in ob.get(bucket) or []:
                ws_ext.append([
                    item.get("classification"), item.get("severity"), item.get("status_code"),
                    item.get("url"), item.get("inlinks_count"), "\n".join(item.get("inlinks") or []),
                    item.get("status_text"),
                ])
        _style_header(ws_ext)

        # Sheet 6: Assets & Images
        ws_ast = wb.create_sheet("Assets & Images")
        ws_ast.append(["Type", "URL", "Status / Size KB"])
        ah = (report.get("assets_and_infra") or {}).get("asset_health") or {}
        for ba in ah.get("broken_assets") or []:
            ws_ast.append([f"BROKEN_{ba.get('asset_type', '').upper()}", ba.get("url"), f"HTTP {ba.get('status_code')}"])
        for oi in ah.get("oversized_images") or []:
            ws_ast.append(["OVERSIZED_IMAGE", oi.get("url"), f"{oi.get('size_kb')} KB"])
        for os_item in ah.get("oversized_scripts_styles") or []:
            ws_ast.append([f"OVERSIZED_{os_item.get('asset_type', '').upper()}", os_item.get("url"), f"{os_item.get('size_kb')} KB"])
        _style_header(ws_ast)

        # Sheet 7: CWV & Templates
        ws_cwv = wb.create_sheet("CWV & Templates")
        ws_cwv.append(["URL", "Form Factor", "Performance", "SEO", "Accessibility", "Best Practices", "LCP ms", "CLS", "TBT ms", "FCP ms"])
        for r in (report.get("cwv") or {}).get("results") or []:
            ws_cwv.append([
                r.get("url"), r.get("form_factor"), r.get("performance_score"), r.get("seo_score"),
                r.get("accessibility_score"), r.get("best_practices_score"), r.get("lcp_ms"),
                r.get("cls"), r.get("tbt_ms"), r.get("fcp_ms"),
            ])
        _style_header(ws_cwv)

        wb.save(str(out_path))
