"""
SerpTect — SiteOne Crawler Output Normalizer
Maps SiteOne JSON output into canonical LiveCrawlResult objects and structured findings.
Preserves strict source provenance (SITEONE_HTTP / SITEONE_BROWSER).
"""

import re
import urllib.parse
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple, Set

from core.crawler.live_crawler import LiveCrawlResult
from core.providers.provenance import DataProvenance


class SiteOneNormalizer:
    """Normalizes raw SiteOne JSON crawl reports into unified SerpTect structures."""

    def __init__(self, primary_domain: str, engine_source: str = "SITEONE_HTTP"):
        self.primary_domain = primary_domain.rstrip("/").lower()
        if not self.primary_domain.startswith(("http://", "https://")):
            self.primary_domain = "https://" + self.primary_domain
        self.parsed_primary = urllib.parse.urlparse(self.primary_domain)
        self.engine_source = engine_source

    def normalize(self, raw_data: Dict[str, Any]) -> Tuple[List[LiveCrawlResult], List[Dict[str, Any]], Dict[str, Any]]:
        """
        Parses SiteOne JSON output into:
        1. List of LiveCrawlResult objects
        2. List of normalized technical finding records
        3. Metadata summary dict
        """
        timestamp = datetime.now(timezone.utc).isoformat()
        tables = raw_data.get("tables", {})
        results_list = raw_data.get("results", [])
        summary_items = raw_data.get("summary", {}).get("items", [])
        quality_scores = raw_data.get("qualityScores", {})

        # Index tables by URL path/query for fast O(1) lookup
        seo_map: Dict[str, Dict[str, Any]] = {}
        for row in tables.get("seo", {}).get("rows", []):
            pq = row.get("urlPathAndQuery")
            if pq:
                seo_map[pq] = row

        headings_map: Dict[str, Dict[str, Any]] = {}
        for row in tables.get("seo-headings", {}).get("rows", []):
            pq = row.get("urlPathAndQuery")
            if pq:
                headings_map[pq] = row

        # Index redirects
        redirect_map: Dict[str, str] = {}
        for row in tables.get("redirects", {}).get("rows", []):
            src = row.get("sourceUqId") or row.get("url")
            tgt = row.get("targetUrl") or row.get("destination") or row.get("redirectUrl")
            if src and tgt:
                redirect_map[src] = tgt

        # Index external links by source URL
        external_links_map: Dict[str, List[str]] = {}
        for row in tables.get("external-urls", {}).get("rows", []):
            found_on = row.get("foundOn")
            ext_url = row.get("url")
            if found_on and ext_url:
                external_links_map.setdefault(found_on, []).append(ext_url)

        # Build LiveCrawlResult list
        crawl_results: List[LiveCrawlResult] = []
        all_internal_urls: Set[str] = set()

        for item in results_list:
            url = item.get("url", "")
            if not url:
                continue

            parsed_url = urllib.parse.urlparse(url)
            pq = parsed_url.path + (("?" + parsed_url.query) if parsed_url.query else "")
            if not pq:
                pq = "/"

            seo_row = seo_map.get(pq) or seo_map.get(url, {})
            headings_row = headings_map.get(pq) or headings_map.get(url, {})

            # Parse status code
            raw_status = str(item.get("status", "200"))
            status_code = self._parse_status_code(raw_status)

            # Response time in milliseconds
            elapsed_sec = float(item.get("elapsedTime", 0.0) or 0.0)
            response_time_ms = round(elapsed_sec * 1000, 1)

            # Title and description
            title = (seo_row.get("title") or "").strip()
            meta_description = (seo_row.get("description") or "").strip()

            # Headings
            h1_list, h2_list = self._extract_headings(headings_row, seo_row)

            # Robots directive (including X-Robots-Tag if returned via --extra-columns)
            robots_directive = self._build_robots_directive(seo_row)

            # Canonical and X-Robots-Tag (from extras or empty)
            canonical = ""
            extras = item.get("extras")
            if isinstance(extras, dict):
                canonical = extras.get("Canonical") or ""
                x_robots = extras.get("X-Robots-Tag") or ""
                if x_robots and "noindex" in x_robots.lower() and "noindex" not in robots_directive.lower():
                    robots_directive = f"{robots_directive}, {x_robots}".strip(", ")

            # Actual content type (avoid hardcoding text/html for non-HTML assets)
            content_type = (item.get("contentType") or "text/html").split(";")[0].strip() or "text/html"

            # Redirect
            redirect_url = redirect_map.get(url)

            # External links for this page
            ext_links = external_links_map.get(url, [])

            # Issues for this page
            issues: List[str] = []
            if status_code >= 400:
                issues.append(f"HTTP Error {status_code}: Resource not accessible.")
            elif status_code in {301, 302, 307, 308} and redirect_url:
                issues.append(f"Redirect {status_code} to {redirect_url}.")

            if status_code == 200:
                if not title:
                    issues.append("Missing Title Tag.")
                elif len(title) < 15:
                    issues.append(f"Short Title Tag ({len(title)} chars).")

                if not h1_list:
                    issues.append("Missing H1 Heading.")
                elif len(h1_list) > 1:
                    issues.append(f"Multiple H1 Headings ({len(h1_list)} found).")

                if not meta_description:
                    issues.append("Missing Meta Description Tag.")

                if "noindex" in robots_directive.lower():
                    issues.append("Noindex Directive: Page contains noindex robots instruction.")

            crawl_res = LiveCrawlResult(
                url=url,
                status_code=status_code,
                content_type=content_type,
                title=title,
                meta_description=meta_description,
                h1=h1_list,
                h2=h2_list,
                canonical=canonical,
                robots_directive=robots_directive,
                internal_links=[],  # SiteOne JSON only emits source_uq_id, never fabricate links
                external_links=ext_links,
                redirect_url=redirect_url,
                response_time_ms=response_time_ms,
                fetch_timestamp=timestamp,
                issues=issues,
                is_live=True,
                engine_source=self.engine_source
            )
            crawl_results.append(crawl_res)
            if self._is_internal(url):
                all_internal_urls.add(url)

        # ---------------------------------------------------------------------
        # 2. Extract Normalized Findings
        # ---------------------------------------------------------------------
        findings = self._extract_findings(crawl_results, summary_items, tables, timestamp)

        # ---------------------------------------------------------------------
        # 3. Build Summary Metadata
        # ---------------------------------------------------------------------
        summary_meta = {
            "engine": self.engine_source,
            "total_urls": len(crawl_results),
            "quality_scores": quality_scores,
            "stats": raw_data.get("stats", {}),
            "executed_at": timestamp,
        }

        return crawl_results, findings, summary_meta

    def _parse_status_code(self, raw_status: str) -> int:
        """Converts SiteOne status strings like '200', '404', '-1:CONN-FAIL' to int."""
        clean = raw_status.strip()
        if clean.isdigit():
            return int(clean)
        # Handle formats like '404 Not Found'
        m = re.match(r"^(\d{3})\b", clean)
        if m:
            return int(m.group(1))
        if "CONN-FAIL" in clean or "TIMEOUT" in clean or clean.startswith("-"):
            return 500
        return 0

    def _extract_headings(self, headings_row: Dict[str, Any], seo_row: Dict[str, Any]) -> Tuple[List[str], List[str]]:
        """Extracts H1 and H2 lists from SiteOne headings tables."""
        h1_list: List[str] = []
        h2_list: List[str] = []

        raw_headings = headings_row.get("headings", "")
        if raw_headings:
            h1s = re.findall(r"<h1>\s*([^<]+)", raw_headings)
            h2s = re.findall(r"<h2>\s*([^<]+)", raw_headings)
            h1_list = [h.strip() for h in h1s if h.strip()]
            h2_list = [h.strip() for h in h2s if h.strip()]

        if not h1_list and seo_row.get("h1"):
            h1_val = str(seo_row.get("h1", "")).strip()
            if h1_val:
                h1_list = [h1_val]

        return h1_list, h2_list

    def _build_robots_directive(self, seo_row: Dict[str, Any]) -> str:
        """Constructs robots directive string from SiteOne SEO fields."""
        directives = []
        robots_index = str(seo_row.get("robotsIndex", "1")).strip()
        if robots_index == "0":
            directives.append("noindex")
        elif robots_index == "1":
            directives.append("index")

        denied = str(seo_row.get("deniedByRobotsTxt", "false")).lower()
        if denied == "true":
            directives.append("disallowed-by-robots.txt")

        indexing_note = seo_row.get("indexing", "")
        if indexing_note:
            directives.append(indexing_note)

        return ", ".join(directives) if directives else "index, follow"

    def _is_internal(self, url: str) -> bool:
        """Checks if URL belongs to the crawled target domain."""
        parsed = urllib.parse.urlparse(url)
        return parsed.netloc.lower() == self.parsed_primary.netloc.lower()

    def _extract_findings(
        self,
        crawl_results: List[LiveCrawlResult],
        summary_items: List[Dict[str, Any]],
        tables: Dict[str, Any],
        timestamp: str
    ) -> List[Dict[str, Any]]:
        """Generates structured findings with provenance and remediation recommendations."""
        findings: List[Dict[str, Any]] = []

        # 1. Per-page crawl issues
        for r in crawl_results:
            for issue in r.issues:
                severity = "HIGH" if r.status_code >= 400 or "Missing Title" in issue or "Canonical" in issue else "MEDIUM"
                findings.append({
                    "finding_id": f"SITEONE-{len(findings)+1:03d}",
                    "category": "TECHNICAL_SEO",
                    "severity": severity,
                    "url": r.url,
                    "status_code": r.status_code,
                    "issue_summary": issue,
                    "data_provenance": DataProvenance.LIVE_OBSERVED.value,
                    "source": self.engine_source,
                    "fetch_timestamp": timestamp,
                    "remediation_recommendation": self._recommend_remediation(issue)
                })

        # 2. 404 links table
        for row in tables.get("404", {}).get("rows", []):
            url = row.get("url", "")
            src = row.get("sourceUqId", "")
            if url and not any(f.get("url") == url and "404" in f.get("issue_summary", "") for f in findings):
                findings.append({
                    "finding_id": f"SITEONE-{len(findings)+1:03d}",
                    "category": "TECHNICAL_SEO",
                    "severity": "HIGH",
                    "url": url,
                    "status_code": 404,
                    "issue_summary": f"Broken Link (404 Not Found) linked from {src}.",
                    "data_provenance": DataProvenance.LIVE_OBSERVED.value,
                    "source": self.engine_source,
                    "fetch_timestamp": timestamp,
                    "remediation_recommendation": "Remove broken link or configure 301 redirect to valid resource."
                })

        # 3. High-level summary alerts (Security, Performance, Accessibility)
        for item in summary_items:
            status = item.get("status", "NOTICE").upper()
            if status in {"CRITICAL", "WARNING"}:
                text = item.get("text", "")
                apl_code = item.get("aplCode", "")
                severity = "HIGH" if status == "CRITICAL" else "MEDIUM"
                category = "SECURITY" if "security" in apl_code else ("ACCESSIBILITY" if "accessibility" in apl_code or "lang" in apl_code else "TECHNICAL_SEO")
                findings.append({
                    "finding_id": f"SITEONE-{len(findings)+1:03d}",
                    "category": category,
                    "severity": severity,
                    "url": self.primary_domain,
                    "status_code": 200,
                    "issue_summary": f"[{apl_code}] {text}",
                    "data_provenance": DataProvenance.LIVE_OBSERVED.value,
                    "source": self.engine_source,
                    "fetch_timestamp": timestamp,
                    "remediation_recommendation": self._recommend_remediation(text)
                })

        return findings

    @staticmethod
    def _recommend_remediation(issue: str) -> str:
        """Maps diagnostic issue description to an actionable remediation recommendation."""
        issue_lower = issue.lower()
        if "404" in issue_lower or "broken" in issue_lower:
            return "Remove broken URL from internal navigation/sitemap or implement 301 redirect."
        elif "title" in issue_lower and "missing" in issue_lower:
            return "Provide a unique, descriptive <title> tag (40-60 characters) matching target keywords."
        elif "title" in issue_lower and "short" in issue_lower:
            return "Expand page title to be descriptive (between 40 and 60 characters)."
        elif "meta description" in issue_lower:
            return "Add a concise, compelling meta description tag (130-160 characters) with a clear call-to-action."
        elif "multiple h1" in issue_lower:
            return "Consolidate into a single H1 heading representing the primary topical entity of the page."
        elif "missing h1" in issue_lower or "without h1" in issue_lower:
            return "Add an H1 heading reflecting the primary subject matter of the page."
        elif "canonical" in issue_lower:
            return "Declare an authoritative rel='canonical' tag to prevent duplicate content risks."
        elif "noindex" in issue_lower:
            return "Verify intentionality of noindex directive; remove directive if page is intended for organic indexing."
        elif "lang" in issue_lower:
            return "Declare correct language attribute on the root HTML element (e.g., <html lang='fa'> or <html lang='en'>)."
        elif "security" in issue_lower or "csp" in issue_lower:
            return "Configure standard security headers including Content-Security-Policy and Strict-Transport-Security."
        return "Review technical SEO audit diagnostics and align with search engine best practices."

