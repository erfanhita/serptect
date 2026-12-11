"""
SerpTect — Screaming Frog Normalizer
Transforms Screaming Frog NDJSON export records and Issues reports into:
1. Canonical LiveCrawlResult objects
2. Normalized technical findings with strict FIELD_OBSERVED data provenance
3. Crawl summary and distribution metrics
"""

import csv
import io
import re
import urllib.parse
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple, Set, Iterable, Union

from core.crawler.live_crawler import LiveCrawlResult
from core.providers.provenance import DataProvenance


class ScreamingFrogNormalizer:
    """
    Normalizes Screaming Frog exported records into SerpTect's Unified Crawl Data Model.
    """

    def __init__(self, primary_domain: str, engine_source: str = "SCREAMING_FROG"):
        self.primary_domain = primary_domain.rstrip("/").lower()
        if not self.primary_domain.startswith(("http://", "https://")):
            self.primary_domain = "https://" + self.primary_domain
        self.parsed_primary = urllib.parse.urlparse(self.primary_domain)
        self.engine_source = engine_source

    def normalize_records(
        self,
        raw_records: Union[List[Dict[str, Any]], Iterable[Dict[str, Any]]],
        issues_csv_text: Optional[str] = None
    ) -> Tuple[List[LiveCrawlResult], List[Dict[str, Any]], Dict[str, Any]]:
        """
        Processes NDJSON list/stream of records and optional Issues Overview CSV.
        Memory-efficient incremental streaming: processes records one by one.
        Returns:
            1. List[LiveCrawlResult]
            2. List[Dict[str, Any]] (canonical findings)
            3. Summary dict
        """
        crawl_results: List[LiveCrawlResult] = []
        findings: List[Dict[str, Any]] = []
        finding_idx = 1

        total_urls = 0
        status_counts: Dict[int, int] = {}
        indexable_count = 0
        non_indexable_count = 0
        html_count = 0

        for item in raw_records:
            total_urls += 1
            url = item.get("Address") or item.get("url") or ""
            if not url:
                continue

            content_type = (item.get("Content Type") or "").strip()
            is_html = "text/html" in content_type.lower()
            if is_html:
                html_count += 1

            # Status Code
            raw_status = item.get("Status Code")
            status_code = self._parse_status_code(raw_status)
            status_counts[status_code] = status_counts.get(status_code, 0) + 1

            # Titles & Descriptions
            title = (item.get("Title 1") or "").strip()
            meta_desc = (item.get("Meta Description 1") or "").strip()

            # Headings
            h1_val = item.get("H1-1")
            h1 = [h1_val.strip()] if h1_val and str(h1_val).strip() else []

            h2_val = item.get("H2-1")
            h2 = [h2_val.strip()] if h2_val and str(h2_val).strip() else []

            # Canonical & Directives
            canonical = (item.get("Canonical Link Element 1") or "").strip()
            robots_meta = item.get("Meta Robots 1") or ""
            x_robots = item.get("X-Robots-Tag 1") or ""
            directives = ", ".join(filter(None, [robots_meta, x_robots]))

            # Redirects
            redirect_url = item.get("Redirect URL") or None

            # Timing
            resp_time_sec = float(item.get("Response Time") or 0.0)
            resp_time_ms = round(resp_time_sec * 1000, 1)

            # Indexability
            indexability = str(item.get("Indexability") or "Indexable")
            indexability_status = str(item.get("Indexability Status") or "")
            if indexability.lower() == "indexable":
                indexable_count += 1
            else:
                non_indexable_count += 1

            # On-page issues detection for this URL
            page_issues: List[str] = []

            # No Response / Connection Timeout (status_code == 0)
            if status_code == 0:
                status_label = str(item.get("Status") or item.get("Indexability Status") or "No Response").strip()
                page_issues.append(f"No Response ({status_label})")
                findings.append({
                    "finding_id": f"TECH-SF-{finding_idx:03d}",
                    "issue_id": "TECH-HTTP-0",
                    "category": "HTTP_STATUS",
                    "url": url,
                    "status_code": 0,
                    "issue_type": "NO_RESPONSE",
                    "severity": "CRITICAL",
                    "issue_summary": f"Server did not respond or connection error ({status_label}): {url}",
                    "data_provenance": "FIELD_OBSERVED",
                    "suggested_action": "Verify server stability, PHP/web-server timeouts, or inbound links pointing to this URL.",
                    "remediation_recommendation": "Verify server stability, PHP/web-server timeouts, or inbound links pointing to this URL.",
                    "source": self.engine_source
                })
                finding_idx += 1

            # 4xx / 5xx
            elif status_code >= 400:
                sev = "CRITICAL" if status_code == 404 or status_code >= 500 else "HIGH"
                desc = f"Page returned HTTP {status_code} error: {url}"
                page_issues.append(f"HTTP {status_code}")
                findings.append({
                    "finding_id": f"TECH-SF-{finding_idx:03d}",
                    "issue_id": f"TECH-HTTP-{status_code}",
                    "category": "HTTP_STATUS",
                    "url": url,
                    "status_code": status_code,
                    "issue_type": f"HTTP_{status_code}",
                    "severity": sev,
                    "issue_summary": desc,
                    "data_provenance": "FIELD_OBSERVED",
                    "suggested_action": "Add a 301 redirect if moved, or fix broken inbound internal links.",
                    "remediation_recommendation": "Add a 301 redirect if moved, or fix broken inbound internal links.",
                    "source": self.engine_source
                })
                finding_idx += 1

            # 3xx Redirects
            elif 300 <= status_code < 400:
                page_issues.append(f"Redirect {status_code}")
                findings.append({
                    "finding_id": f"TECH-SF-{finding_idx:03d}",
                    "issue_id": "TECH-REDIRECT-3XX",
                    "category": "REDIRECTS",
                    "url": url,
                    "status_code": status_code,
                    "issue_type": "REDIRECT_DETECTED",
                    "severity": "INFO",
                    "issue_summary": f"Redirect HTTP {status_code} to target {redirect_url or 'unknown'}",
                    "data_provenance": "FIELD_OBSERVED",
                    "suggested_action": "Update internal links directly to the final canonical URL to eliminate redirect hops.",
                    "remediation_recommendation": "Update internal links directly to the final canonical URL to eliminate redirect hops.",
                    "source": self.engine_source
                })
                finding_idx += 1

            # HTML specific checks
            if is_html and status_code == 200:
                if not title:
                    page_issues.append("Missing Title")
                    findings.append({
                        "finding_id": f"TECH-SF-{finding_idx:03d}",
                        "issue_id": "TECH-TITLE-MISSING",
                        "category": "ON_PAGE",
                        "url": url,
                        "status_code": status_code,
                        "issue_type": "MISSING_TITLE",
                        "severity": "HIGH",
                        "issue_summary": f"Page is missing a <title> tag: {url}",
                        "data_provenance": "FIELD_OBSERVED",
                        "suggested_action": "Add an optimized page title containing the primary keyword (30-60 characters).",
                        "remediation_recommendation": "Add an optimized page title containing the primary keyword (30-60 characters).",
                        "source": self.engine_source
                    })
                    finding_idx += 1
                elif len(title) > 70:
                    page_issues.append("Title Over 70 Chars")
                    findings.append({
                        "finding_id": f"TECH-SF-{finding_idx:03d}",
                        "issue_id": "TECH-TITLE-LENGTH",
                        "category": "ON_PAGE",
                        "url": url,
                        "status_code": status_code,
                        "issue_type": "TITLE_TOO_LONG",
                        "severity": "LOW",
                        "issue_summary": f"Page title exceeds recommended length ({len(title)} chars): {title[:60]}...",
                        "data_provenance": "FIELD_OBSERVED",
                        "suggested_action": "Shorten the title below 60 characters to prevent SERP truncation.",
                        "remediation_recommendation": "Shorten the title below 60 characters to prevent SERP truncation.",
                        "source": self.engine_source
                    })
                    finding_idx += 1

                if not h1:
                    page_issues.append("Missing H1")
                    findings.append({
                        "finding_id": f"TECH-SF-{finding_idx:03d}",
                        "issue_id": "TECH-H1-MISSING",
                        "category": "ON_PAGE",
                        "url": url,
                        "status_code": status_code,
                        "issue_type": "MISSING_H1",
                        "severity": "MEDIUM",
                        "issue_summary": f"Primary H1 heading is missing on page: {url}",
                        "data_provenance": "FIELD_OBSERVED",
                        "suggested_action": "Define a single descriptive H1 aligned with search intent and target keyword.",
                        "remediation_recommendation": "Define a single descriptive H1 aligned with search intent and target keyword.",
                        "source": self.engine_source
                    })
                    finding_idx += 1

                if not meta_desc:
                    page_issues.append("Missing Meta Description")
                    findings.append({
                        "finding_id": f"TECH-SF-{finding_idx:03d}",
                        "issue_id": "TECH-META-DESC-MISSING",
                        "category": "ON_PAGE",
                        "url": url,
                        "status_code": status_code,
                        "issue_type": "MISSING_META_DESCRIPTION",
                        "severity": "LOW",
                        "issue_summary": f"Meta description is empty: {url}",
                        "data_provenance": "FIELD_OBSERVED",
                        "suggested_action": "Write a compelling meta description with a clear call to action (120-155 chars).",
                        "remediation_recommendation": "Write a compelling meta description with a clear call to action (120-155 chars).",
                        "source": self.engine_source
                    })
                    finding_idx += 1

                if "noindex" in directives.lower() or indexability.lower() == "non-indexable":
                    page_issues.append("Noindex / Non-Indexable")
                    findings.append({
                        "finding_id": f"TECH-SF-{finding_idx:03d}",
                        "issue_id": "TECH-INDEXABILITY-BLOCKED",
                        "category": "INDEXABILITY",
                        "url": url,
                        "status_code": status_code,
                        "issue_type": "NON_INDEXABLE_PAGE",
                        "severity": "MEDIUM",
                        "issue_summary": f"Page is non-indexable ({indexability_status or directives}): {url}",
                        "data_provenance": "FIELD_OBSERVED",
                        "suggested_action": "Remove noindex or blocking directives if this page should rank organically.",
                        "remediation_recommendation": "Remove noindex or blocking directives if this page should rank organically.",
                        "source": self.engine_source
                    })
                    finding_idx += 1

                if canonical and canonical.rstrip("/") != url.rstrip("/"):
                    page_issues.append("Canonicalized")
                    findings.append({
                        "finding_id": f"TECH-SF-{finding_idx:03d}",
                        "issue_id": "TECH-CANONICAL-MISMATCH",
                        "category": "CANONICAL",
                        "url": url,
                        "status_code": status_code,
                        "issue_type": "CANONICALIZED_TARGET",
                        "severity": "INFO",
                        "issue_summary": f"Canonical tag points to another URL: {canonical}",
                        "data_provenance": "FIELD_OBSERVED",
                        "suggested_action": "Verify canonical alignment with keyword targeting and cannibalization strategy.",
                        "remediation_recommendation": "Verify canonical alignment with keyword targeting and cannibalization strategy.",
                        "source": self.engine_source
                    })
                    finding_idx += 1

            # Rich structured data container
            structured_data = {
                "size_bytes": item.get("Size (Bytes)"),
                "word_count": item.get("Word Count"),
                "crawl_depth": item.get("Crawl Depth"),
                "inlinks_count": item.get("Inlinks"),
                "unique_inlinks": item.get("Unique Inlinks"),
                "outlinks_count": item.get("Outlinks"),
                "external_outlinks": item.get("External Outlinks"),
                "indexability": indexability,
                "indexability_status": indexability_status,
                "hash": item.get("Hash"),
                "language": item.get("Language"),
                "http_version": item.get("HTTP Version"),
                "redirect_type": item.get("Redirect Type")
            }

            crawl_res = LiveCrawlResult(
                url=url,
                status_code=status_code,
                content_type=content_type,
                title=title,
                meta_description=meta_desc,
                h1=h1,
                h2=h2,
                canonical=canonical,
                robots_directive=directives,
                internal_links=[],
                external_links=[],
                redirect_url=redirect_url,
                response_time_ms=resp_time_ms,
                issues=page_issues,
                is_live=True,
                engine_source=self.engine_source,
                structured_data=structured_data
            )
            crawl_results.append(crawl_res)

        # Parse Issues Overview CSV if provided
        if issues_csv_text:
            csv_findings = self._parse_issues_overview_csv(issues_csv_text, finding_idx)
            findings.extend(csv_findings)

        summary = {
            "engine": self.engine_source,
            "total_urls": total_urls,
            "html_urls": html_count,
            "indexable_urls": indexable_count,
            "non_indexable_urls": non_indexable_count,
            "status_codes": status_counts,
            "findings_count": len(findings)
        }

        return crawl_results, findings, summary

    def _parse_status_code(self, raw_status: Any) -> int:
        if raw_status is None or str(raw_status).strip() == "":
            return 0
        try:
            val = int(str(raw_status).strip())
            return val if (val == 0 or 100 <= val <= 599) else 0
        except Exception:
            return 0

    def _parse_issues_overview_csv(self, csv_text: str, start_idx: int) -> List[Dict[str, Any]]:
        """Parses Screaming Frog Issues Overview CSV into findings."""
        findings = []
        idx = start_idx
        try:
            reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
            for row in reader:
                issue_name = row.get("Issue Name") or ""
                issue_priority = (row.get("Issue Priority") or "Medium").upper()
                urls_affected = row.get("URLs") or "1"
                description = row.get("Description") or ""
                how_to_fix = row.get("How To Fix") or ""

                if not issue_name or urls_affected == "0":
                    continue

                sev_map = {
                    "HIGH": "HIGH",
                    "MEDIUM": "MEDIUM",
                    "LOW": "LOW",
                    "OPPORTUNITY": "INFO"
                }
                sev = sev_map.get(issue_priority, "MEDIUM")

                findings.append({
                    "finding_id": f"TECH-SF-ISSUE-{idx:03d}",
                    "issue_id": f"TECH-SF-{re.sub(r'[^A-Za-z0-9]', '-', issue_name)[:30]}",
                    "category": "ISSUES_OVERVIEW",
                    "url": self.primary_domain,
                    "issue_type": issue_name,
                    "severity": sev,
                    "issue_summary": f"[{issue_name}] {description} (affected URLs: {urls_affected})",
                    "data_provenance": "FIELD_OBSERVED",
                    "suggested_action": how_to_fix or "Review and resolve per Screaming Frog guidance.",
                    "remediation_recommendation": how_to_fix or "Review and resolve per Screaming Frog guidance.",
                    "source": self.engine_source
                })
                idx += 1
        except Exception as e:
            logger.warning("Error parsing Screaming Frog Issues CSV: %s", e)

        return findings

