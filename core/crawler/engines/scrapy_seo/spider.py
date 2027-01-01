"""
SerpTect — Scrapy SEO Spider, SSRF Middleware & Streaming Pipeline
Supports hop-by-hop redirect chain/loop tracing, Protego robots.txt tracking,
sitemap orphan discovery, AutoThrottle, JOBDIR resume, and cooperative cancellation.
"""

import json
import logging
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import scrapy
from scrapy import Request, signals
from scrapy.downloadermiddlewares.robotstxt import RobotsTxtMiddleware
from scrapy.exceptions import CloseSpider, DontCloseSpider, IgnoreRequest

from core.crawler.security import SSRFGuard, SecurityCrawlerError
from core.crawler.sitemap_parser import SitemapParser
from .extractor import _is_same_site, extract_page_signals, normalize_url_key

logger = logging.getLogger(__name__)

_NON_HTML_ASSET_EXTS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico", ".bmp", ".avif",
    ".mp4", ".mp3", ".avi", ".mov", ".webm", ".mkv", ".wav", ".ogg",
    ".zip", ".rar", ".tar", ".gz", ".7z",
    ".woff", ".woff2", ".ttf", ".eot", ".otf",
    ".pdf", ".css", ".js", ".map",
}


def _is_non_html_asset(url: str) -> bool:
    path = urllib.parse.urlparse(url).path.lower()
    if "." not in path.rsplit("/", 1)[-1]:
        return False
    ext = "." + path.rsplit(".", 1)[-1]
    return ext in _NON_HTML_ASSET_EXTS


class SSRFDownloaderMiddleware:
    """Enforces SSRFGuard domain and resolved-IP checks on every outgoing Scrapy request."""

    def __init__(self, allow_localhost: bool = False):
        self.allow_localhost = allow_localhost

    @classmethod
    def from_crawler(cls, crawler):
        return cls(allow_localhost=bool(crawler.settings.getbool("ALLOW_LOCALHOST", False)))

    def process_request(self, request: Request, spider: scrapy.Spider) -> None:
        parsed = urllib.parse.urlparse(request.url)
        host = parsed.hostname or ""
        try:
            SSRFGuard.validate_domain_safety(host, allow_localhost=self.allow_localhost)
            SSRFGuard.resolve_and_verify_ip(host, allow_localhost=self.allow_localhost)
        except SecurityCrawlerError as exc:
            logger.warning("SSRF blocked request %s: %s", request.url, exc)
            if hasattr(spider, "record_ssrf_block"):
                spider.record_ssrf_block(request.url, str(exc))
            raise IgnoreRequest(str(exc))


class RecordingRobotsTxtMiddleware(RobotsTxtMiddleware):
    """Extends Scrapy's Protego-backed RobotsTxtMiddleware to record blocked URLs."""

    def process_request_2(self, rp, request):
        try:
            return super().process_request_2(rp, request)
        except IgnoreRequest:
            spider = getattr(self.crawler, "spider", None)
            if spider and hasattr(spider, "record_robots_block"):
                spider.record_robots_block(request.url)
            raise


class NdjsonStreamingPipeline:
    """Streams extracted page records directly to an NDJSON file for O(1) memory footprint."""

    def __init__(self, output_path: str):
        self.output_path = Path(output_path)
        self._fp = None

    @classmethod
    def from_crawler(cls, crawler):
        out = crawler.settings.get("SEO_NDJSON_OUTPUT")
        if not out:
            raise RuntimeError("SEO_NDJSON_OUTPUT setting is required")
        return cls(out)

    def open_spider(self, spider):
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self._fp = open(self.output_path, "a", encoding="utf-8")

    def close_spider(self, spider):
        if self._fp:
            self._fp.flush()
            self._fp.close()
            self._fp = None

    def process_item(self, item, spider):
        if self._fp and isinstance(item, dict):
            self._fp.write(json.dumps(item, ensure_ascii=False) + "\n")
            self._fp.flush()
        return item


def _normalize_crawl_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url.strip())
    path = parsed.path or "/"
    return urllib.parse.urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        path,
        parsed.params,
        parsed.query,
        "",
    ))


def _is_spa_candidate_html(raw_html: str, word_count: int, h1_list: List[str]) -> bool:
    if not raw_html:
        return False
    low = raw_html.lower()
    if word_count < 80 and any(
        marker in low
        for marker in ('id="root"', "id='root'", 'id="app"', "id='app'", 'id="__next"', 'id="__nuxt"', "ng-app", "data-reactroot")
    ):
        return True
    has_script = "<script" in low
    if has_script and ((word_count < 40) or (not h1_list)):
        return True
    if "<noscript" in low and ("javascript" in low or "\u062c\u0627\u0648\u0627\u0627\u0633\u06a9\u0631\u06cc\u067e\u062a" in low):
        return True
    return False


class SerpTectSpider(scrapy.Spider):
    name = "serptect_spider"
    handle_httpstatus_all = True

    def __init__(
        self,
        start_url: str,
        seed_urls: Optional[List[str]] = None,
        max_urls: int = 50,
        max_depth: int = 0,
        respect_robots_txt: bool = True,
        custom_extractors: Optional[Dict[str, str]] = None,
        cancel_file: Optional[str] = None,
        stats_output: Optional[str] = None,
        js_render: str = "auto",
        existing_output_ndjson: Optional[str] = None,
        resume: bool = False,
        *args,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.base_url = start_url.rstrip("/")
        if not self.base_url.startswith(("http://", "https://")):
            self.base_url = "https://" + self.base_url
        parsed_base = urllib.parse.urlparse(self.base_url)
        self.base_origin = f"{parsed_base.scheme}://{parsed_base.netloc}"
        self.base_host = parsed_base.netloc

        self.seed_urls: List[str] = []
        raw_seeds = [self.base_origin + "/"] if not parsed_base.path else [self.base_url]
        if self.base_url not in raw_seeds:
            raw_seeds.append(self.base_url)
        for s in (seed_urls or []):
            if s and s not in raw_seeds:
                raw_seeds.append(s)
        self.seed_urls = [_normalize_crawl_url(s) for s in raw_seeds if s]

        self.max_urls = int(max_urls) if max_urls and int(max_urls) > 0 else 0
        self.max_depth = int(max_depth) if max_depth and int(max_depth) > 0 else 0
        self.respect_robots_txt = bool(respect_robots_txt)
        self.custom_extractors = custom_extractors or {}
        self.cancel_file = Path(cancel_file) if cancel_file else None
        self.stats_output = Path(stats_output) if stats_output else None
        self.js_render = js_render
        self.resume = bool(resume)

        self._scheduled_urls: Set[str] = set()
        self._emitted_urls: Set[str] = set()
        self._blocked_urls: Set[str] = set()
        self._sitemap_urls: Set[str] = set()
        self._sitemap_url_map: Dict[str, str] = {}
        self._sitemaps_checked: Set[str] = set()
        self._sitemap_phase_dispatched = False
        self._resume_discovered_links: Set[str] = set()
        self._resume_discovered_map: Dict[str, str] = {}
        self._resume_recovery_dispatched = False
        self._cancelled = False
        self._ssrf_blocks: List[Dict[str, str]] = []
        self._pending_synthetic_items: List[Dict[str, Any]] = []

        if self.resume and existing_output_ndjson:
            ndjson_path = Path(existing_output_ndjson)
            if ndjson_path.exists():
                try:
                    with open(ndjson_path, "r", encoding="utf-8") as fp:
                        for line in fp:
                            s = line.strip()
                            if not s:
                                continue
                            rec = json.loads(s)
                            p_dict = rec.get("page") or {}
                            p_url = p_dict.get("url")
                            if p_url:
                                norm_key = normalize_url_key(p_url)
                                self._emitted_urls.add(norm_key)
                                self._scheduled_urls.add(norm_key)
                                if p_dict.get("blocked_by_robots_txt"):
                                    self._blocked_urls.add(norm_key)
                                for link_u in p_dict.get("internal_links") or []:
                                    if link_u and not _is_non_html_asset(link_u):
                                        orig_l = _normalize_crawl_url(link_u)
                                        lk = normalize_url_key(orig_l)
                                        self._resume_discovered_links.add(lk)
                                        self._resume_discovered_map.setdefault(lk, orig_l)
                except Exception as exc:
                    logger.warning("Failed preloading resume state from %s: %s", ndjson_path, exc)

    @classmethod
    def from_crawler(cls, crawler, *args, **kwargs):
        spider = super().from_crawler(crawler, *args, **kwargs)
        crawler.signals.connect(spider.on_spider_idle, signal=signals.spider_idle)
        crawler.signals.connect(spider.on_spider_closed, signal=signals.spider_closed)
        return spider

    def _check_cancelled(self) -> None:
        if self.cancel_file and self.cancel_file.exists():
            self._cancelled = True
            raise CloseSpider("cancelled")

    def _can_schedule_more(self) -> bool:
        if self.max_urls <= 0:
            return True
        return len(self._emitted_urls) < self.max_urls

    def record_robots_block(self, url: str) -> None:
        norm = _normalize_crawl_url(url)
        norm_key = normalize_url_key(norm)
        if norm_key in self._blocked_urls or norm_key in self._emitted_urls:
            return
        self._blocked_urls.add(norm_key)
        self._emitted_urls.add(norm_key)
        self._pending_synthetic_items.append({
            "kind": "page",
            "page": {
                "url": norm,
                "final_url": norm,
                "status_code": 403,
                "content_type": "text/html",
                "response_time_ms": 0.0,
                "size_bytes": 0,
                "crawl_depth": 0,
                "title": "Blocked by robots.txt",
                "meta_description": "",
                "h1": [],
                "h2": [],
                "h3": [],
                "h4": [],
                "h5": [],
                "h6": [],
                "canonical": "",
                "meta_robots": "",
                "x_robots_tag": "",
                "blocked_by_robots_txt": True,
                "indexability": "Non-Indexable",
                "indexability_status": "Blocked by robots.txt",
                "in_sitemap": norm_key in self._sitemap_urls,
                "issues": ["Robots.txt Disallow: Blocked by robots.txt directive."],
                "engine_source": "SCRAPY_SEO",
            },
            "links": [],
            "raw_html_snippet": "",
        })

    def record_ssrf_block(self, url: str, reason: str) -> None:
        self._ssrf_blocks.append({"url": url, "reason": reason})

    async def start(self):
        self._check_cancelled()
        # 1. Probe robots.txt for Sitemap directives (dont_obey_robotstxt=True)
        robots_url = f"{self.base_origin}/robots.txt"
        self._sitemaps_checked.add(robots_url)
        yield Request(
            robots_url,
            callback=self.parse_robots_for_sitemaps,
            errback=self.errback_aux,
            priority=200,
            dont_filter=True,
            meta={"dont_obey_robotstxt": True, "dont_redirect": True},
        )
        # 2. Probe default /sitemap.xml
        default_sm = f"{self.base_origin}/sitemap.xml"
        self._sitemaps_checked.add(default_sm)
        yield Request(
            default_sm,
            callback=self.parse_sitemap,
            errback=self.errback_aux,
            priority=150,
            dont_filter=True,
            meta={"dont_obey_robotstxt": True},
        )
        # 3. Enqueue primary seed URLs
        for idx, s in enumerate(self.seed_urls):
            s_key = normalize_url_key(s)
            if s_key not in self._scheduled_urls:
                self._scheduled_urls.add(s_key)
                yield Request(
                    s,
                    callback=self.parse_page,
                    errback=self.errback_page,
                    priority=100 - idx,
                    meta={"depth": 0, "is_start_request": True},
                )

    def parse_robots_for_sitemaps(self, response):
        if response.status == 200 and response.text:
            for line in response.text.splitlines():
                stripped = line.strip()
                if stripped.lower().startswith("sitemap:"):
                    raw_sm = stripped.split(":", 1)[1].strip()
                    if not raw_sm:
                        continue
                    sm_url = urllib.parse.urljoin(response.url, raw_sm)
                    if sm_url and sm_url not in self._sitemaps_checked and _is_same_site(sm_url, self.base_host):
                        self._sitemaps_checked.add(sm_url)
                        yield Request(
                            sm_url,
                            callback=self.parse_sitemap,
                            errback=self.errback_aux,
                            priority=150,
                            dont_filter=True,
                            meta={"dont_obey_robotstxt": True},
                        )

    def parse_sitemap(self, response):
        if response.status != 200 or not response.body:
            return
        try:
            xml_text = response.text
        except Exception:
            xml_text = response.body.decode("utf-8", errors="replace")
        try:
            entries = SitemapParser.parse_xml_content(xml_text)
        except Exception:
            return
        for entry in entries:
            raw_loc = (entry.get("loc") or "").strip()
            if not raw_loc:
                continue
            loc = urllib.parse.urljoin(response.url, raw_loc)
            if entry.get("is_sitemap_index"):
                if loc not in self._sitemaps_checked and len(self._sitemaps_checked) < 25:
                    self._sitemaps_checked.add(loc)
                    yield Request(
                        loc,
                        callback=self.parse_sitemap,
                        errback=self.errback_aux,
                        priority=140,
                        dont_filter=True,
                        meta={"dont_obey_robotstxt": True},
                    )
            else:
                if _is_same_site(loc, self.base_host) and not _is_non_html_asset(loc):
                    loc_norm = _normalize_crawl_url(loc)
                    loc_key = normalize_url_key(loc_norm)
                    self._sitemap_urls.add(loc_key)
                    self._sitemap_url_map.setdefault(loc_key, loc_norm)
        self._write_stats(reason="sitemap_parsed")

    def parse_page(self, response):
        self._check_cancelled()
        # Drain any pending synthetic blocked records first
        while self._pending_synthetic_items:
            yield self._pending_synthetic_items.pop(0)

        url = _normalize_crawl_url(response.url)
        url_key = normalize_url_key(url)
        if url_key in self._emitted_urls and not response.meta.get("redirect_chain_active"):
            return
        if self.max_urls > 0 and len(self._emitted_urls) >= self.max_urls:
            raise CloseSpider("max_urls_reached")

        depth = int(response.meta.get("depth", 0))
        resp_headers = response.headers.to_unicode_dict()
        latency_sec = float(response.meta.get("download_latency") or 0.0)
        page, edges = extract_page_signals(
            url=url,
            status_code=response.status,
            headers=resp_headers,
            body_bytes=response.body or b"",
            depth=depth,
            base_domain=self.base_origin,
            response_time_ms=round(latency_sec * 1000.0, 1),
            custom_extractors=self.custom_extractors,
            engine_source="SCRAPY_SEO",
        )
        page.in_sitemap = url_key in self._sitemap_urls

        redirect_hop_record = None
        if 300 <= response.status < 400 and page.redirect_url:
            chain: List[str] = list(response.meta.get("redirect_chain", [url]))
            chain_keys: List[str] = list(response.meta.get("redirect_chain_keys", [url_key]))
            initial_url: str = response.meta.get("redirect_initial", url)
            hop_index: int = len(chain)
            next_url = _normalize_crawl_url(page.redirect_url)
            next_key = normalize_url_key(next_url)
            is_loop = next_key in chain_keys
            page.is_redirect_loop = is_loop
            page.redirect_chain = chain + [next_url]
            page.redirect_hops_count = hop_index
            redirect_hop_record = {
                "initial_url": initial_url,
                "hop_index": hop_index,
                "from_url": url,
                "to_url": next_url,
                "status_code": response.status,
                "is_loop": is_loop,
                "response_time_ms": page.response_time_ms,
            }

            self._emitted_urls.add(url_key)
            yield {
                "kind": "page",
                "page": page.to_dict(include_raw_html=False),
                "links": [],
                "redirect_hop": redirect_hop_record,
                "raw_html_snippet": "",
            }

            if (
                not is_loop
                and hop_index < 10
                and _is_same_site(next_url, self.base_host)
                and next_key not in self._emitted_urls
                and self._can_schedule_more()
            ):
                self._scheduled_urls.add(next_key)
                yield Request(
                    next_url,
                    callback=self.parse_page,
                    errback=self.errback_page,
                    dont_filter=True,
                    priority=50,
                    meta={
                        "depth": depth,
                        "redirect_initial": initial_url,
                        "redirect_chain": chain + [next_url],
                        "redirect_chain_keys": chain_keys + [next_key],
                        "redirect_chain_active": True,
                    },
                )
            return

        # Normal (200 / 4xx / 5xx) response
        self._emitted_urls.add(url_key)
        if len(self._emitted_urls) % 25 == 0:
            self._write_stats(reason="in_progress")
        raw_snippet = ""
        js_candidate = False
        if response.status == 200 and "html" in page.content_type:
            if self.js_render == "always" or (
                self.js_render == "auto" and _is_spa_candidate_html(page.raw_html, page.word_count, page.h1)
            ):
                js_candidate = True
                raw_snippet = page.raw_html

        yield {
            "kind": "page",
            "page": page.to_dict(include_raw_html=False),
            "links": [e.to_dict() for e in edges],
            "redirect_hop": None,
            "raw_html_snippet": raw_snippet,
            "js_render_candidate": js_candidate,
        }

        # Follow internal HTML links within depth and max_urls limits
        if response.status == 200 and (self.max_depth == 0 or depth < self.max_depth):
            for target in page.internal_links:
                if _is_non_html_asset(target):
                    continue
                norm_t = _normalize_crawl_url(target)
                t_key = normalize_url_key(norm_t)
                if t_key not in self._scheduled_urls and t_key not in self._emitted_urls:
                    if not self._can_schedule_more():
                        break
                    if self.max_urls > 0 and len(self._scheduled_urls) >= self.max_urls * 2:
                        break
                    self._scheduled_urls.add(t_key)
                    yield Request(
                        norm_t,
                        callback=self.parse_page,
                        errback=self.errback_page,
                        meta={"depth": depth + 1},
                    )

    def errback_aux(self, failure):
        return

    def errback_page(self, failure):
        if failure.check(IgnoreRequest):
            while self._pending_synthetic_items:
                yield self._pending_synthetic_items.pop(0)
            return

        req_url = _normalize_crawl_url(failure.request.url)
        req_key = normalize_url_key(req_url)
        if req_key in self._emitted_urls:
            return
        self._emitted_urls.add(req_key)
        err_msg = str(getattr(failure, "value", failure))
        yield {
            "kind": "page",
            "page": {
                "url": req_url,
                "final_url": req_url,
                "status_code": 0,
                "content_type": "",
                "response_time_ms": 0.0,
                "size_bytes": 0,
                "crawl_depth": int(failure.request.meta.get("depth", 0)),
                "title": "",
                "meta_description": "",
                "h1": [],
                "h2": [],
                "h3": [],
                "h4": [],
                "h5": [],
                "h6": [],
                "canonical": "",
                "indexability": "Non-Indexable",
                "indexability_status": "Connection Error / Timeout",
                "issues": [f"Network/Timeout Error: {err_msg[:200]}"],
                "engine_source": "SCRAPY_SEO",
            },
            "links": [],
            "redirect_hop": None,
            "raw_html_snippet": "",
        }

    def on_spider_idle(self, spider):
        if spider is not self:
            return
        # Check cancellation
        if self.cancel_file and self.cancel_file.exists():
            return

        # Recover any in-flight URLs that were dequeued & interrupted by cancellation before finishing parse_page
        if self.resume and not self._resume_recovery_dispatched and self._resume_discovered_map and self._can_schedule_more():
            self._resume_recovery_dispatched = True
            dispatched_resume = 0
            for res_key, res_url in sorted(self._resume_discovered_map.items()):
                if res_key not in self._emitted_urls and res_key not in self._blocked_urls:
                    if self.max_urls > 0 and len(self._emitted_urls) + dispatched_resume >= self.max_urls:
                        break
                    self._scheduled_urls.add(res_key)
                    req = Request(
                        res_url,
                        callback=self.parse_page,
                        errback=self.errback_page,
                        dont_filter=True,
                        meta={"depth": 1, "recovered_on_resume": True},
                    )
                    self.crawler.engine.crawl(req)
                    dispatched_resume += 1
            if dispatched_resume > 0:
                raise DontCloseSpider("Recovering in-flight URLs interrupted before pause/cancel")

        # Dispatch unlinked sitemap URLs once BFS link crawl completes (discovers Sitemap-only Orphan Pages)
        if not self._sitemap_phase_dispatched and self._sitemap_url_map and self._can_schedule_more():
            self._sitemap_phase_dispatched = True
            dispatched = 0
            for sm_key, sm_url in sorted(self._sitemap_url_map.items()):
                if sm_key not in self._scheduled_urls and sm_key not in self._emitted_urls:
                    if self.max_urls > 0 and len(self._emitted_urls) + dispatched >= self.max_urls:
                        break
                    self._scheduled_urls.add(sm_key)
                    req = Request(
                        sm_url,
                        callback=self.parse_page,
                        errback=self.errback_page,
                        meta={"depth": 0, "from_sitemap": True},
                    )
                    self.crawler.engine.crawl(req)
                    dispatched += 1
            if dispatched > 0:
                raise DontCloseSpider("Crawling remaining sitemap URLs for orphan detection")

    def _write_stats(self, reason: str = "in_progress") -> None:
        if not self.stats_output:
            return
        try:
            self.stats_output.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "finish_reason": reason,
                "cancelled": self._cancelled or reason == "cancelled",
                "urls_discovered": len(self._scheduled_urls | self._sitemap_urls),
                "urls_crawled": len(self._emitted_urls),
                "sitemap_urls": sorted(self._sitemap_url_map.values() or self._sitemap_urls),
                "blocked_by_robots": sorted(self._blocked_urls),
                "ssrf_blocks": self._ssrf_blocks,
            }
            self.stats_output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:
            logger.warning("Failed writing spider stats: %s", exc)

    def on_spider_closed(self, spider, reason):
        if spider is not self:
            return
        # Flush any trailing synthetic blocked items directly if pipeline already closed or still open
        ndjson_out = self.settings.get("SEO_NDJSON_OUTPUT")
        if ndjson_out and self._pending_synthetic_items:
            try:
                with open(ndjson_out, "a", encoding="utf-8") as fp:
                    while self._pending_synthetic_items:
                        fp.write(json.dumps(self._pending_synthetic_items.pop(0), ensure_ascii=False) + "\n")
            except Exception:
                pass

        self._write_stats(reason=reason)
