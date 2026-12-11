"""
SerpTect — Production-Grade SSRF-Safe Live Web Crawler
Provides bounded, rate-limited, and SSRF-protected HTTP/HTTPS crawling
with strict robots.txt compliance and on-page technical signal extraction.
"""

import html
import http.client
import ipaddress
import re
import socket
import ssl
import time
import urllib.parse
import urllib.robotparser
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Set, Tuple

from core.crawler.security import SSRFGuard, SecurityCrawlerError, validate_jsonld_offline
from core.providers.provenance import DataProvenance


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Prevents urllib from silently following redirects so 3xx hops can be inspected."""
    def http_error_301(self, req, fp, code, msg, headers):
        return fp

    def http_error_302(self, req, fp, code, msg, headers):
        return fp

    def http_error_303(self, req, fp, code, msg, headers):
        return fp

    def http_error_307(self, req, fp, code, msg, headers):
        return fp

    def http_error_308(self, req, fp, code, msg, headers):
        return fp


@dataclass
class LiveCrawlResult:
    url: str
    status_code: int
    content_type: str = "text/html"
    title: str = ""
    meta_description: str = ""
    h1: List[str] = field(default_factory=list)
    h2: List[str] = field(default_factory=list)
    canonical: str = ""
    robots_directive: str = ""
    internal_links: List[str] = field(default_factory=list)
    external_links: List[str] = field(default_factory=list)
    redirect_url: Optional[str] = None
    response_time_ms: float = 0.0
    fetch_timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    issues: List[str] = field(default_factory=list)
    is_live: bool = True
    resolved_ip: Optional[str] = None
    engine_source: str = "NATIVE_CRAWLER"
    structured_data: Dict[str, Any] = field(default_factory=dict)


class SafeLiveCrawler:
    """
    Controlled, rate-limited, and SSRF-hardened live web crawler.
    Enforces strict network isolation, robots.txt compliance, and size caps.
    """

    RESERVED_DOMAINS = {
        "example.com", "example.org", "example.net",
        "localhost", "local", "invalid", "test"
    }

    # RFC 1918, RFC 3927, loopback, multicast, and cloud metadata blocks
    BLOCKED_IP_NETWORKS = [
        ipaddress.ip_network("0.0.0.0/8"),
        ipaddress.ip_network("10.0.0.0/8"),
        ipaddress.ip_network("127.0.0.0/8"),
        ipaddress.ip_network("169.254.0.0/16"),       # Link-local / Cloud metadata (169.254.169.254)
        ipaddress.ip_network("172.16.0.0/12"),
        ipaddress.ip_network("192.168.0.0/16"),
        ipaddress.ip_network("224.0.0.0/4"),         # Multicast
        ipaddress.ip_network("240.0.0.0/4"),         # Reserved
        ipaddress.ip_network("255.255.255.255/32"),
        # IPv6 blocks
        ipaddress.ip_network("::/128"),
        ipaddress.ip_network("::1/128"),             # IPv6 Loopback
        ipaddress.ip_network("fc00::/7"),            # IPv6 Unique Local
        ipaddress.ip_network("fe80::/10"),           # IPv6 Link-local
    ]

    USER_AGENT = "SerpTect-Auditor/2.0 (+https://serptect.internal; compliant-bot)"
    MAX_RESPONSE_BYTES = 2 * 1024 * 1024             # 2 MB limit per page
    DEFAULT_TIMEOUT_SEC = 10.0

    def __init__(
        self,
        primary_domain: str,
        max_urls: int = 50,
        crawl_delay_sec: float = 0.5,
        respect_robots_txt: bool = True,
        allow_localhost: bool = False,
    ):
        self.primary_domain = primary_domain.rstrip("/").lower()
        if not self.primary_domain.startswith(("http://", "https://")):
            self.primary_domain = "https://" + self.primary_domain

        self.parsed_domain = urllib.parse.urlparse(self.primary_domain)
        self.max_urls = max_urls
        self.crawl_delay_sec = crawl_delay_sec
        self.respect_robots_txt = respect_robots_txt
        self.allow_localhost = allow_localhost

        self.visited_urls: Set[str] = set()
        self.results: List[LiveCrawlResult] = []
        self._robots_parser: Optional[urllib.robotparser.RobotFileParser] = None
        self._last_request_time: float = 0.0
        self._last_response_headers: Dict[str, str] = {}
        self._last_redirect_url: Optional[str] = None
        self._last_resolved_ip: Optional[str] = None

        # Validate domain upfront
        self._validate_domain_safety(self.parsed_domain.hostname or "", allow_localhost=self.allow_localhost)

    # -------------------------------------------------------------------------
    # 1. SSRF & Network Boundary Protection
    # -------------------------------------------------------------------------
    RESERVED_TLDS = SSRFGuard.RESERVED_TLDS

    @classmethod
    def _validate_domain_safety(cls, hostname: str, allow_localhost: bool = False) -> None:
        """Validates that target domain is not a reserved or internal hostname."""
        SSRFGuard.validate_domain_safety(hostname, allow_localhost=allow_localhost)

    _DNS_CACHE: Dict[str, str] = SSRFGuard._DNS_CACHE

    @classmethod
    def _check_ip_safety(cls, ip: ipaddress.IPv4Address | ipaddress.IPv6Address, allow_localhost: bool = False) -> None:
        """Ensures IP does not belong to loopback, private, or link-local ranges."""
        SSRFGuard.check_ip_safety(ip, allow_localhost=allow_localhost)

    @classmethod
    def resolve_and_verify_ip(cls, hostname: str, allow_localhost: bool = False) -> str:
        """Resolves hostname and verifies that none of its addresses violate SSRF boundaries."""
        return SSRFGuard.resolve_and_verify_ip(hostname, allow_localhost=allow_localhost)

    # -------------------------------------------------------------------------
    # 2. Robots.txt Compliance
    # -------------------------------------------------------------------------
    def load_robots_txt(self) -> None:
        """Fetches and parses robots.txt for the primary domain."""
        if not self.respect_robots_txt:
            return

        robots_url = f"{self.parsed_domain.scheme}://{self.parsed_domain.netloc}/robots.txt"
        self._robots_parser = urllib.robotparser.RobotFileParser()
        self._robots_parser.set_url(robots_url)

        try:
            # Safe fetch of robots.txt
            content, _, status = self._fetch_raw(robots_url, is_robots=True)
            if status == 200 and content:
                self._robots_parser.parse(content.splitlines())
            else:
                self._robots_parser = None
        except Exception:
            self._robots_parser = None

    def is_allowed_by_robots(self, url: str) -> bool:
        """Checks if URL path is permitted under robots.txt."""
        if not self.respect_robots_txt or not self._robots_parser:
            return True
        try:
            return self._robots_parser.can_fetch(self.USER_AGENT, url)
        except Exception:
            return True

    # -------------------------------------------------------------------------
    # 3. HTTP Fetch with Rate Limiting & Size Caps
    # -------------------------------------------------------------------------
    def _fetch_raw(self, url: str, is_robots: bool = False) -> Tuple[str, str, int]:
        """Low-level safe HTTP fetch with DNS verification and size boundary."""
        parsed = urllib.parse.urlparse(url)
        host = parsed.hostname or ""

        # Validate domain safety
        if self.allow_localhost:
            self._validate_domain_safety(host, allow_localhost=True)
        else:
            self._validate_domain_safety(host)

        # Enforce rate-limiting
        now = time.time()
        elapsed = now - self._last_request_time
        if elapsed < self.crawl_delay_sec and not is_robots:
            time.sleep(self.crawl_delay_sec - elapsed)
        self._last_request_time = time.time()

        # Resolve & verify IP address
        if self.allow_localhost:
            resolved_ip = self.resolve_and_verify_ip(host, allow_localhost=True)
        else:
            resolved_ip = self.resolve_and_verify_ip(host)
        self._last_resolved_ip = resolved_ip
        self._last_response_headers = {}
        self._last_redirect_url = None

        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": self.USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "fa,en-US;q=0.8,en;q=0.6",
                "Connection": "close"
            }
        )

        ssl_ctx = ssl.create_default_context()
        opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ssl_ctx),
            _NoRedirectHandler(),
        )
        try:
            with opener.open(req, timeout=self.DEFAULT_TIMEOUT_SEC) as resp:
                status_code = resp.getcode()
                content_type = resp.headers.get_content_type() or "text/html"
                self._last_response_headers = {k.lower(): v for k, v in resp.headers.items()}
                loc = resp.headers.get("Location")
                if loc and status_code in {301, 302, 303, 307, 308}:
                    self._last_redirect_url = urllib.parse.urljoin(url, loc.strip())

                # Check content length if provided by server
                header_len = resp.headers.get("Content-Length")
                if header_len and int(header_len) > self.MAX_RESPONSE_BYTES:
                    raise SecurityCrawlerError(
                        f"Response size {header_len} bytes exceeds maximum limit ({self.MAX_RESPONSE_BYTES} bytes)."
                    )

                # Read capped bytes
                raw_bytes = resp.read(self.MAX_RESPONSE_BYTES + 1)
                if len(raw_bytes) > self.MAX_RESPONSE_BYTES:
                    raise SecurityCrawlerError(
                        f"Streamed response exceeded limit of {self.MAX_RESPONSE_BYTES} bytes."
                    )

                encoding = resp.headers.get_content_charset() or "utf-8"
                content = raw_bytes.decode(encoding, errors="replace")
                return content, content_type, status_code
        except urllib.error.HTTPError as http_err:
            if http_err.headers:
                self._last_response_headers = {k.lower(): v for k, v in http_err.headers.items()}
            return "", "text/html", http_err.code
        except Exception as e:
            if isinstance(e, SecurityCrawlerError):
                raise
            raise RuntimeError(f"HTTP Connection Exception: {str(e)}")

    # -------------------------------------------------------------------------
    # 4. On-Page HTML Signal Extraction
    # -------------------------------------------------------------------------
    @classmethod
    def extract_signals(cls, raw_html: str, base_url: str) -> Dict[str, Any]:
        """Extracts title, meta description, canonical, robots, headings, and links."""
        signals = {
            "title": "",
            "meta_description": "",
            "canonical": "",
            "robots_directive": "index, follow",
            "h1": [],
            "h2": [],
            "internal_links": [],
            "external_links": []
        }

        # 1. Title
        title_m = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.IGNORECASE | re.DOTALL)
        if title_m:
            signals["title"] = html.unescape(title_m.group(1).strip())

        # 2. Meta Description
        meta_desc_m = re.search(
            r"""<meta[^>]+name=['"]description['"][^>]+content=['"](.*?)['"]""",
            raw_html,
            re.IGNORECASE | re.DOTALL
        )
        if not meta_desc_m:
            meta_desc_m = re.search(
                r"""<meta[^>]+content=['"](.*?)['"][^>]+name=['"]description['"]""",
                raw_html,
                re.IGNORECASE | re.DOTALL
            )
        if meta_desc_m:
            signals["meta_description"] = html.unescape(meta_desc_m.group(1).strip())

        # 3. Canonical Link
        canon_m = re.search(
            r"""<link[^>]+rel=['"]canonical['"][^>]+href=['"](.*?)['"]""",
            raw_html,
            re.IGNORECASE | re.DOTALL
        )
        if not canon_m:
            canon_m = re.search(
                r"""<link[^>]+href=['"](.*?)['"][^>]+rel=['"]canonical['"]""",
                raw_html,
                re.IGNORECASE | re.DOTALL
            )
        if canon_m:
            signals["canonical"] = urllib.parse.urljoin(base_url, canon_m.group(1).strip())

        # 4. Robots Meta Directive
        robots_m = re.search(
            r"""<meta[^>]+name=['"]robots['"][^>]+content=['"](.*?)['"]""",
            raw_html,
            re.IGNORECASE | re.DOTALL
        )
        if robots_m:
            signals["robots_directive"] = robots_m.group(1).strip().lower()

        # 5. H1 & H2 Headings
        h1_matches = re.findall(r"<h1[^>]*>(.*?)</h1>", raw_html, re.IGNORECASE | re.DOTALL)
        signals["h1"] = [html.unescape(re.sub(r"<[^>]+>", "", h).strip()) for h in h1_matches if h.strip()]

        h2_matches = re.findall(r"<h2[^>]*>(.*?)</h2>", raw_html, re.IGNORECASE | re.DOTALL)
        signals["h2"] = [html.unescape(re.sub(r"<[^>]+>", "", h).strip()) for h in h2_matches if h.strip()]

        # 6. Links
        parsed_base = urllib.parse.urlparse(base_url)
        link_matches = re.findall(r"""<a[^>]+href=['"](.*?)['"]""", raw_html, re.IGNORECASE)
        for raw_link in link_matches:
            clean_link = raw_link.split("#")[0].strip()
            if not clean_link or clean_link.startswith(("javascript:", "mailto:", "tel:")):
                continue
            abs_link = urllib.parse.urljoin(base_url, clean_link)
            parsed_link = urllib.parse.urlparse(abs_link)
            if parsed_link.netloc.lower() == parsed_base.netloc.lower():
                if abs_link not in signals["internal_links"]:
                    signals["internal_links"].append(abs_link)
            else:
                if abs_link not in signals["external_links"]:
                    signals["external_links"].append(abs_link)

        # 7. Extract structured data with extruct & validate with PyLD offline
        structured_data = {"json-ld": [], "opengraph": [], "microdata": []}
        try:
            import extruct
            extracted = extruct.extract(
                raw_html,
                base_url=base_url or None,
                uniform=True,
                syntaxes=["json-ld", "opengraph", "microdata"]
            )
            if extracted:
                structured_data.update(extracted)
                jsonld_items = extracted.get("json-ld") or []
                if jsonld_items:
                    is_valid, pyld_err = validate_jsonld_offline(jsonld_items)
                    structured_data["json_ld_valid"] = is_valid
                    if not is_valid and pyld_err:
                        structured_data["json_ld_error"] = pyld_err
        except Exception:
            pass
        signals["structured_data"] = structured_data

        return signals

    def crawl(self, seed_urls: Optional[List[str]] = None) -> List[LiveCrawlResult]:
        """Executes polite crawl adhering to limits and boundary checks."""
        self.load_robots_txt()

        queue = [self.primary_domain]
        if seed_urls:
            for s in seed_urls:
                if s and s not in queue:
                    queue.append(s)

        results: List[LiveCrawlResult] = []

        while queue and len(results) < self.max_urls:
            curr_url = queue.pop(0)
            if curr_url in self.visited_urls:
                continue

            self.visited_urls.add(curr_url)

            # Robots.txt check
            if not self.is_allowed_by_robots(curr_url):
                results.append(LiveCrawlResult(
                    url=curr_url,
                    status_code=403,
                    title="Blocked by robots.txt",
                    issues=["Robots.txt Disallow: Crawl disallowed by webmaster directive."]
                ))
                continue

            start_t = time.time()
            try:
                content, content_type, status = self._fetch_raw(curr_url)
                elapsed_ms = round((time.time() - start_t) * 1000, 1)

                x_robots = (self._last_response_headers.get("x-robots-tag") or "").strip().lower()
                if status == 200 and "text/html" in content_type:
                    signals = self.extract_signals(content, curr_url)
                    robots_dir = signals["robots_directive"]
                    if x_robots:
                        robots_dir = f"{robots_dir}, {x_robots}" if robots_dir else x_robots
                    res = LiveCrawlResult(
                        url=curr_url,
                        status_code=status,
                        content_type=content_type,
                        title=signals["title"],
                        meta_description=signals["meta_description"],
                        h1=signals["h1"],
                        h2=signals["h2"],
                        canonical=signals["canonical"],
                        robots_directive=robots_dir,
                        internal_links=signals["internal_links"],
                        external_links=signals["external_links"],
                        response_time_ms=elapsed_ms,
                        resolved_ip=self._last_resolved_ip,
                        structured_data=signals.get("structured_data", {}),
                    )
                    setattr(res, "raw_html", content)
                    self._diagnose_issues(res)
                    results.append(res)

                    # Add newly discovered internal links to queue
                    for link in signals["internal_links"]:
                        if link not in self.visited_urls and link not in queue:
                            if len(queue) + len(results) < self.max_urls:
                                queue.append(link)
                else:
                    res = LiveCrawlResult(
                        url=curr_url,
                        status_code=status,
                        content_type=content_type,
                        robots_directive=x_robots,
                        redirect_url=self._last_redirect_url,
                        response_time_ms=elapsed_ms,
                        resolved_ip=self._last_resolved_ip,
                    )
                    self._diagnose_issues(res)
                    results.append(res)
                    if self._last_redirect_url and self._last_redirect_url not in self.visited_urls and self._last_redirect_url not in queue:
                        parsed_redir = urllib.parse.urlparse(self._last_redirect_url)
                        if parsed_redir.netloc.lower() == self.parsed_domain.netloc.lower():
                            if len(queue) + len(results) < self.max_urls:
                                queue.append(self._last_redirect_url)

            except Exception as e:
                elapsed_ms = round((time.time() - start_t) * 1000, 1)
                results.append(LiveCrawlResult(
                    url=curr_url,
                    status_code=500,
                    response_time_ms=elapsed_ms,
                    issues=[f"Crawl Exception: {str(e)}"]
                ))

        self.results = results
        return results

    @classmethod
    def _diagnose_issues(cls, res: LiveCrawlResult) -> None:
        """Evaluates on-page SEO factors and records findings."""
        if res.status_code >= 400:
            res.issues.append(f"HTTP Error {res.status_code}: Resource not accessible.")
        elif res.status_code in {301, 302, 307, 308}:
            res.issues.append(f"Redirect {res.status_code} to {res.redirect_url}.")

        if res.status_code == 200:
            if not res.canonical:
                res.issues.append("Missing Canonical Tag: Page has no declared canonical link.")
            elif "?" in res.url and res.canonical == res.url:
                res.issues.append("Faceted Navigation Canonical Risk: Parameter URL self-canonicalizes.")

            if not res.title:
                res.issues.append("Missing Title Tag.")
            elif len(res.title) < 15:
                res.issues.append(f"Short Title Tag ({len(res.title)} chars).")

            if not res.h1:
                res.issues.append("Missing H1 Heading.")
            elif len(res.h1) > 1:
                res.issues.append(f"Multiple H1 Headings ({len(res.h1)} found).")

            if not res.meta_description:
                res.issues.append("Missing Meta Description Tag.")

            if res.structured_data and res.structured_data.get("json_ld_valid") is False:
                res.issues.append(f"Invalid JSON-LD Syntax: {res.structured_data.get('json_ld_error', 'Offline PyLD validation failed')}")

            if "noindex" in res.robots_directive:
                res.issues.append("Noindex Directive: Page contains noindex robots instruction.")

    def to_findings_list(self) -> List[Dict[str, Any]]:
        """Transforms crawl results into structured findings with strict LIVE_OBSERVED provenance."""
        findings = []
        for r in self.results:
            for issue in r.issues:
                severity = "HIGH" if r.status_code >= 400 or "Canonical" in issue or "Missing Title" in issue else "MEDIUM"
                findings.append({
                    "finding_id": f"TECH-LIVE-{len(findings)+1:03d}",
                    "category": "TECHNICAL_SEO",
                    "severity": severity,
                    "url": r.url,
                    "status_code": r.status_code,
                    "issue_summary": issue,
                    "data_provenance": DataProvenance.LIVE_OBSERVED.value,
                    "source": getattr(r, "engine_source", "SafeLiveCrawlerEngine"),
                    "fetch_timestamp": r.fetch_timestamp,
                    "remediation_recommendation": self._recommend_remediation(issue)
                })
        return findings

    @staticmethod
    def _recommend_remediation(issue: str) -> str:
        if "404" in issue:
            return "Remove broken URL from XML sitemap and internal navigation, or restore content."
        elif "Canonical" in issue:
            return "Point canonical tag to the authoritative base URL."
        elif "Multiple H1" in issue:
            return "Consolidate multiple H1 elements into a single clear H1 heading."
        elif "Missing Title" in issue:
            return "Provide a concise, descriptive title tag (40-60 characters)."
        elif "Missing Meta Description" in issue:
            return "Add a compelling meta description tag (130-160 characters)."
        elif "Noindex" in issue:
            return "Remove noindex directive if page is intended for organic search indexing."
        return "Review on-page HTML configuration and align with Google Search Essentials."
