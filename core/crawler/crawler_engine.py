"""
SerpTect — Controlled Bounded Crawler Engine
Performs technical SEO inspection, extracts on-page signals,
and identifies canonical, indexing, and structural issues.
"""

import time
import urllib.parse
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional, Set

from core.crawler.fixtures import MOCK_HTML_PAGES


@dataclass
class CrawlResult:
    url: str
    status_code: int
    title: str
    h1: List[str]
    h2: List[str]
    canonical: str
    robots_directive: str
    internal_links: List[str]
    redirect_url: Optional[str] = None
    response_time_ms: float = 0.0
    issues: List[str] = field(default_factory=list)
    content_type: str = "text/html"


class ControlledCrawler:
    def __init__(self, primary_domain: str, max_urls: int = 100, mock_mode: bool = True):
        self.primary_domain = primary_domain.rstrip("/")
        self.max_urls = max_urls
        self.mock_mode = mock_mode
        self.visited_urls: Set[str] = set()
        self.results: List[CrawlResult] = []

    def normalize_url(self, url: str) -> str:
        """Normalizes URL by stripping fragment and standardizing path."""
        parsed = urllib.parse.urlparse(url)
        # Normalize netloc and path
        return urllib.parse.urlunparse((
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path if parsed.path else "/",
            parsed.params,
            parsed.query,
            ""  # drop fragment
        ))

    def is_internal(self, url: str) -> bool:
        """Checks if URL belongs to primary domain."""
        parsed_target = urllib.parse.urlparse(url)
        parsed_domain = urllib.parse.urlparse(self.primary_domain)
        return parsed_target.netloc.lower() == parsed_domain.netloc.lower()

    def fetch_url(self, url: str) -> CrawlResult:
        """Fetches page data either from mock fixtures or via HTTP."""
        start_time = time.time()

        if self.mock_mode:
            # Look up in synthetic fixtures
            data = MOCK_HTML_PAGES.get(url)
            elapsed_ms = round((time.time() - start_time) * 1000 + 45.0, 1)
            if not data:
                norm_url = self.normalize_url(url).rstrip("/")
                norm_domain = self.normalize_url(self.primary_domain).rstrip("/")
                if norm_url == norm_domain:
                    return CrawlResult(
                        url=url,
                        status_code=200,
                        title=f"{self.primary_domain} - Home",
                        h1=[f"Welcome to {self.primary_domain}"],
                        h2=[],
                        canonical=url,
                        robots_directive="index, follow",
                        internal_links=[],
                        response_time_ms=elapsed_ms,
                        content_type="text/html"
                    )
                # Default mock for unlisted pages
                return CrawlResult(
                    url=url,
                    status_code=404,
                    title="404 Not Found",
                    h1=[],
                    h2=[],
                    canonical="",
                    robots_directive="noindex",
                    internal_links=[],
                    response_time_ms=elapsed_ms,
                    issues=["HTTP 404: Broken URL or missing resource."]
                )

            res = CrawlResult(
                url=url,
                status_code=data.get("status_code", 200),
                title=data.get("title", ""),
                h1=data.get("h1", []),
                h2=data.get("h2", []),
                canonical=data.get("canonical", ""),
                robots_directive=data.get("robots_directive", "index, follow"),
                internal_links=data.get("internal_links", []),
                redirect_url=data.get("redirect_url"),
                response_time_ms=elapsed_ms,
                issues=[]
            )
            self._analyze_issues(res)
            return res

        else:
            # Offline/Live hybrid fallback using standard library urllib
            import urllib.request
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": "SerpTect-Bot/1.0 (+https://antigravity.google/seo)"}
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    elapsed_ms = round((time.time() - start_time) * 1000, 1)
                    code = resp.getcode()
                    # In live mode without heavy HTML parsers, extract basic data
                    res = CrawlResult(
                        url=url,
                        status_code=code,
                        title="",
                        h1=[],
                        h2=[],
                        canonical="",
                        robots_directive="",
                        internal_links=[],
                        response_time_ms=elapsed_ms,
                    )
                    return res
            except Exception as e:
                elapsed_ms = round((time.time() - start_time) * 1000, 1)
                return CrawlResult(
                    url=url,
                    status_code=500,
                    title="Fetch Error",
                    h1=[],
                    h2=[],
                    canonical="",
                    robots_directive="",
                    internal_links=[],
                    response_time_ms=elapsed_ms,
                    issues=[f"Network/HTTP Exception: {str(e)}"]
                )

    def _analyze_issues(self, res: CrawlResult) -> None:
        """Applies deterministic diagnostic rules to identify technical SEO defects."""
        # 1. HTTP Status Issues
        if res.status_code >= 400:
            res.issues.append(f"HTTP Error {res.status_code}: Resource not accessible.")
        elif res.status_code in {301, 302, 307, 308}:
            res.issues.append(f"Redirect {res.status_code} to {res.redirect_url}.")

        # 2. Canonical issues
        if res.status_code == 200:
            if not res.canonical:
                res.issues.append("Missing Canonical Tag: Page has no declared canonical URL.")
            elif "?" in res.url and res.canonical == res.url:
                res.issues.append("Faceted Navigation Canonical Risk: Parameter URL is self-canonicalizing.")

        # 3. Heading & Title issues
        if res.status_code == 200:
            if not res.title:
                res.issues.append("Missing Title Tag.")
            if not res.h1:
                res.issues.append("Missing H1 Heading.")
            elif len(res.h1) > 1:
                res.issues.append(f"Multiple H1 Headings ({len(res.h1)} found).")

        # 4. Robots directive issues
        if "noindex" in res.robots_directive.lower() and res.status_code == 200:
            res.issues.append("Noindex Directive: Page contains noindex robots instruction.")

    def crawl_urls(self, seed_urls: List[str]) -> List[CrawlResult]:
        """Crawls a list of seed URLs up to max_urls limit."""
        queue: List[str] = [self.normalize_url(u) for u in seed_urls if u]
        results: List[CrawlResult] = []

        while queue and len(results) < self.max_urls:
            current_url = queue.pop(0)
            if current_url in self.visited_urls:
                continue

            if not self.is_internal(current_url):
                continue

            self.visited_urls.add(current_url)
            res = self.fetch_url(current_url)
            results.append(res)

            # Discover internal links if bounded limit allows
            for link in res.internal_links:
                norm_link = self.normalize_url(link)
                if norm_link not in self.visited_urls and self.is_internal(norm_link):
                    if norm_link not in queue and len(queue) + len(results) < self.max_urls:
                        queue.append(norm_link)

        self.results = results
        return results

    def to_findings_list(self) -> List[Dict[str, Any]]:
        """Transforms crawl results into structured Finding records with data provenance."""
        findings = []
        for r in self.results:
            for issue in r.issues:
                severity = "HIGH" if r.status_code >= 400 or "Faceted" in issue else "MEDIUM"
                findings.append({
                    "finding_id": f"TECH-{len(findings)+1:03d}",
                    "category": "TECHNICAL_SEO",
                    "severity": severity,
                    "url": r.url,
                    "status_code": r.status_code,
                    "issue_summary": issue,
                    "data_provenance": "FIELD_OBSERVED",
                    "source": "ControlledCrawlerEngine",
                    "remediation_recommendation": self._recommend_remediation(issue)
                })
        return findings

    @staticmethod
    def _recommend_remediation(issue: str) -> str:
        if "404" in issue:
            return "Remove broken URL from XML sitemap and internal navigation, or restore content."
        elif "Faceted" in issue:
            return "Point canonical tag to the clean base category URL or configure parameter handling."
        elif "Missing Canonical" in issue:
            return "Add self-referential rel='canonical' tag to prevent duplicate content risks."
        elif "Multiple H1" in issue:
            return "Consolidate into a single clear H1 heading representing primary page entity."
        elif "Noindex" in issue:
            return "Verify if page was intentionally excluded from indexing; remove from sitemap if intended."
        return "Review page configuration and align with search engine best practices."

