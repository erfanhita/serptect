"""
SerpTect — Deterministic Site-Wide Technical SEO Issue Auditor
Evaluates per-page and cross-page SEO defects across crawled pages, link graphs,
redirect chains, sitemaps, hreflang reciprocity, duplicate/near-duplicate content,
security headers, and JS-dependent DOM changes.
"""

import re
import urllib.parse
from collections import defaultdict
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from core.crawler.engines.scrapy_seo.extractor import hamming_distance_hex, normalize_url_key
from core.crawler.models import LinkEdge, RedirectHop, UnifiedCrawlPage
from core.providers.provenance import DataProvenance

_GENERIC_ANCHORS = {
    "click here", "read more", "more", "here", "link", "this", "learn more",
    "\u0627\u06cc\u0646\u062c\u0627", "\u06a9\u0644\u06cc\u06a9 \u06a9\u0646\u06cc\u062f", "\u0628\u06cc\u0634\u062a\u0631", "\u0627\u062f\u0627\u0645\u0647 \u0645\u0637\u0644\u0628", "\u0627\u062f\u0627\u0645\u0647", "\u0644\u06cc\u0646\u06a9", "\u0645\u0634\u0627\u0647\u062f\u0647",
}
_SOFT_404_INDICATORS = (
    "\u0635\u0641\u062d\u0647 \u0645\u0648\u0631\u062f \u0646\u0638\u0631 \u06cc\u0627\u0641\u062a \u0646\u0634\u062f",
    "\u0645\u0637\u0644\u0628 \u06cc\u0627\u0641\u062a \u0646\u0634\u062f",
    "\u0635\u0641\u062d\u0647 \u067e\u06cc\u062f\u0627 \u0646\u0634\u062f",
    "\u06f4\u06f0\u06f4",
    "404 not found",
    "page not found",
)
_HREFLANG_RE = re.compile(r"^(x-default|[a-z]{2}(?:-[a-zA-Z]{2,4})?)$")


def _norm_url(url: str) -> str:
    return normalize_url_key(url)


class TechnicalIssueAuditor:
    """Runs deterministic per-page and site-wide technical SEO checks."""

    @classmethod
    def audit(
        cls,
        pages: List[UnifiedCrawlPage],
        links: Optional[List[LinkEdge]] = None,
        redirects: Optional[List[RedirectHop]] = None,
        root_url: str = "",
        sitemap_urls: Optional[Set[str]] = None,
        engine_source: str = "SCRAPY_SEO",
    ) -> List[Dict[str, Any]]:
        findings: List[Dict[str, Any]] = []
        links = links or []
        redirects = redirects or []
        sitemap_norm = {_norm_url(u) for u in (sitemap_urls or set()) if u}
        has_sitemap = len(sitemap_norm) > 0
        page_by_norm: Dict[str, UnifiedCrawlPage] = {_norm_url(p.url): p for p in pages}
        clean_root = _norm_url(root_url) if root_url else ""

        def add_finding(
            issue_id: str,
            category: str,
            issue_type: str,
            severity: str,
            url: str,
            status_code: Optional[int],
            summary: str,
            remediation: str,
            page_obj: Optional[UnifiedCrawlPage] = None,
            details: Optional[Dict[str, Any]] = None,
        ) -> None:
            idx = len(findings) + 1
            findings.append({
                "finding_id": f"TECH-{idx:04d}",
                "issue_id": issue_id,
                "category": category,
                "issue_type": issue_type,
                "severity": severity,
                "url": url,
                "status_code": status_code,
                "issue_summary": summary,
                "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                "suggested_action": remediation,
                "remediation_recommendation": remediation,
                "source": engine_source,
                "details": details or {},
            })
            if page_obj is not None and issue_type not in page_obj.issues:
                page_obj.issues.append(issue_type)

        titles_map: Dict[str, List[UnifiedCrawlPage]] = defaultdict(list)
        descs_map: Dict[str, List[UnifiedCrawlPage]] = defaultdict(list)
        h1_map: Dict[str, List[UnifiedCrawlPage]] = defaultdict(list)
        hash_map: Dict[str, List[UnifiedCrawlPage]] = defaultdict(list)
        simhash_pages: List[UnifiedCrawlPage] = []

        # 1. Per-Page Technical Checks
        for p in pages:
            parsed_u = urllib.parse.urlparse(p.url)
            if not cls._audit_http_and_soft_404_precheck(p, parsed_u, sitemap_norm, add_finding):
                continue

            cls._audit_metadata_and_pixels(p, add_finding)
            cls._audit_headings(p, add_finding)
            cls._audit_canonicals_and_indexability(p, page_by_norm, sitemap_norm, has_sitemap, add_finding)
            cls._audit_images_hreflang_security_and_js(p, page_by_norm, parsed_u, add_finding)

            if p.indexability == "Indexable":
                if p.title:
                    titles_map[p.title.strip().lower()].append(p)
                if p.meta_description:
                    descs_map[p.meta_description.strip().lower()].append(p)
                if p.h1:
                    h1_map[" | ".join(p.h1).strip().lower()].append(p)
                if p.clean_text_hash and p.word_count >= 15:
                    hash_map[p.clean_text_hash].append(p)
                if p.simhash_64 and p.word_count >= 30:
                    simhash_pages.append(p)

        # 2. Redirect Chain & Loop Checks
        cls._audit_redirect_chains_and_loops(pages, redirects, page_by_norm, add_finding)

        # 3. Site-Wide Duplicate & Near-Duplicate Checks
        cls._audit_duplicates_and_simhash(titles_map, descs_map, h1_map, hash_map, simhash_pages, add_finding)

        # 4. Link Graph Checks
        cls._audit_links_depth_and_orphans(pages, links, page_by_norm, clean_root, add_finding)

        return findings

    @classmethod
    def _audit_http_and_soft_404_precheck(
        cls,
        p: UnifiedCrawlPage,
        parsed_u: urllib.parse.ParseResult,
        sitemap_norm: Set[str],
        add_finding: Callable[..., None],
    ) -> bool:
        is_html = "html" in (p.content_type or "").lower()

        if p.blocked_by_robots_txt:
            add_finding(
                "TECH-ROBOTS-BLOCKED", "INDEXABILITY", "BLOCKED_BY_ROBOTS_TXT", "MEDIUM",
                p.url, p.status_code,
                f"URL is blocked by robots.txt directive: {p.url}",
                "Verify that blocking this path in robots.txt is intentional.",
                p,
            )
            if p.in_sitemap or _norm_url(p.url) in sitemap_norm:
                add_finding(
                    "TECH-SITEMAP-NONINDEX", "SITEMAP", "NON_INDEXABLE_IN_SITEMAP", "HIGH",
                    p.url, p.status_code,
                    f"URL blocked in robots.txt is listed in the XML Sitemap: {p.url}",
                    "Remove blocked or non-indexable pages from the XML Sitemap.",
                    p,
                )
            return False

        if p.status_code == 0:
            add_finding(
                "TECH-HTTP-0", "HTTP_STATUS", "NO_RESPONSE", "CRITICAL",
                p.url, 0,
                f"Server failed to respond or timed out: {p.url}",
                "Check server availability, DNS resolution, and response timeouts.",
                p,
            )
            return False

        if p.status_code >= 500:
            add_finding(
                f"TECH-HTTP-{p.status_code}", "HTTP_STATUS", f"HTTP_{p.status_code}", "CRITICAL",
                p.url, p.status_code,
                f"Server error HTTP {p.status_code} on page: {p.url}",
                "Inspect server logs and resolve the server-side error.",
                p,
            )
        elif p.status_code >= 400:
            add_finding(
                f"TECH-HTTP-{p.status_code}", "HTTP_STATUS", f"HTTP_{p.status_code}", "HIGH",
                p.url, p.status_code,
                f"Page returned client error HTTP {p.status_code}: {p.url}",
                "Fix broken links or redirect them with a 301 to a valid destination.",
                p,
            )
        elif 300 <= p.status_code < 400:
            if p.status_code in (302, 307):
                add_finding(
                    "TECH-REDIRECT-TEMP", "REDIRECTS", "TEMPORARY_REDIRECT", "MEDIUM",
                    p.url, p.status_code,
                    f"Temporary redirect ({p.status_code}) to {p.redirect_url or 'unknown'}",
                    "Change the status code to 301 if this move is permanent.",
                    p,
                )
            else:
                add_finding(
                    "TECH-REDIRECT-3XX", "REDIRECTS", "REDIRECT_DETECTED", "INFO",
                    p.url, p.status_code,
                    f"Redirect {p.status_code} to {p.redirect_url or 'unknown'}",
                    "Update internal links to point directly to the final destination URL.",
                    p,
                )

        if parsed_u.query and len(urllib.parse.parse_qs(parsed_u.query)) >= 3:
            add_finding(
                "TECH-FACET-001", "CRAWLABILITY", "FACETED_NAVIGATION_TRAP", "MEDIUM",
                p.url, p.status_code,
                f"Faceted navigation crawl trap with {len(urllib.parse.parse_qs(parsed_u.query))} query parameters: {p.url}",
                "Control non-essential filter parameters via Canonical, noindex, or robots.txt.",
                p,
            )

        if p.status_code != 200 or not is_html:
            if (p.in_sitemap or _norm_url(p.url) in sitemap_norm) and p.status_code >= 300:
                add_finding(
                    "TECH-SITEMAP-NONINDEX", "SITEMAP", "NON_INDEXABLE_IN_SITEMAP", "HIGH",
                    p.url, p.status_code,
                    f"Non-200 URL ({p.status_code}) found in XML Sitemap: {p.url}",
                    "Keep only final indexable HTTP 200 URLs inside the XML Sitemap.",
                    p,
                )
            return False

        title_low = (p.title or "").lower()
        if any(ind in title_low for ind in _SOFT_404_INDICATORS) or (
            p.word_count < 25 and any(ind in " ".join(p.h1).lower() for ind in _SOFT_404_INDICATORS)
        ):
            add_finding(
                "TECH-SOFT-404", "INDEXABILITY", "SOFT_404", "HIGH",
                p.url, 200,
                f"Page returned HTTP 200 but content indicates a 404 error (Soft 404): {p.url}",
                "Return an actual 404/410 status code or 301-redirect to a relevant page.",
                p,
            )
        return True

    @classmethod
    def _audit_metadata_and_pixels(cls, p: UnifiedCrawlPage, add_finding: Callable[..., None]) -> None:
        if not p.title:
            add_finding(
                "TECH-TITLE-MISSING", "ON_PAGE", "MISSING_TITLE", "HIGH",
                p.url, 200,
                f"Page is missing a <title> tag: {p.url}",
                "Define a unique, descriptive title (30-60 characters).",
                p,
            )
        else:
            if len(p.title) < 15:
                add_finding(
                    "TECH-TITLE-SHORT", "ON_PAGE", "TITLE_TOO_SHORT", "LOW",
                    p.url, 200,
                    f"Page title is too short ({len(p.title)} chars): {p.title}",
                    "Expand the title with descriptive target keywords.",
                    p,
                )
            elif len(p.title) > 65 or p.title_pixel_width > 580:
                add_finding(
                    "TECH-TITLE-LONG", "ON_PAGE", "TITLE_TOO_LONG", "LOW",
                    p.url, 200,
                    f"Page title exceeds recommended length ({len(p.title)} chars / {p.title_pixel_width}px): {p.title[:60]}",
                    "Shorten the title to under 60 characters (or 580px).",
                    p,
                )
            if p.title_count > 1:
                add_finding(
                    "TECH-TITLE-MULTI", "ON_PAGE", "MULTIPLE_TITLES", "MEDIUM",
                    p.url, 200,
                    f"Found {p.title_count} <title> tags on one page: {p.url}",
                    "Keep only a single <title> tag inside <head>.",
                    p,
                )

        if not p.meta_description:
            add_finding(
                "TECH-META-DESC-MISSING", "ON_PAGE", "MISSING_META_DESCRIPTION", "LOW",
                p.url, 200,
                f"Meta description is empty: {p.url}",
                "Write a unique, compelling meta description (120-155 characters).",
                p,
            )
        elif len(p.meta_description) > 165 or p.meta_desc_pixel_width > 920:
            add_finding(
                "TECH-META-DESC-LONG", "ON_PAGE", "META_DESCRIPTION_TOO_LONG", "LOW",
                p.url, 200,
                f"Meta description is too long ({len(p.meta_description)} chars / {p.meta_desc_pixel_width}px): {p.url}",
                "Trim the meta description to under 155 characters.",
                p,
            )

    @classmethod
    def _audit_headings(cls, p: UnifiedCrawlPage, add_finding: Callable[..., None]) -> None:
        if not p.h1:
            add_finding(
                "TECH-H1-MISSING", "ON_PAGE", "MISSING_H1", "MEDIUM",
                p.url, 200,
                f"Primary H1 heading was not found on page: {p.url}",
                "Add exactly one H1 tag aligned with the page's primary topic.",
                p,
            )
        elif len(p.h1) > 1:
            add_finding(
                "TECH-H1-MULTI", "ON_PAGE", "MULTIPLE_H1", "LOW",
                p.url, 200,
                f"Page has {len(p.h1)} H1 headings: {p.url}",
                "Consolidate the heading structure to a single primary H1.",
                p,
            )
        if p.h1 and p.h3 and not p.h2:
            add_finding(
                "TECH-HEADING-ORDER", "ON_PAGE", "SKIPPED_HEADING_LEVEL", "LOW",
                p.url, 200,
                f"Skipped heading level (H1 to H3 without H2) on page: {p.url}",
                "Follow a logical heading hierarchy (H1 -> H2 -> H3).",
                p,
            )

    @classmethod
    def _audit_canonicals_and_indexability(
        cls,
        p: UnifiedCrawlPage,
        page_by_norm: Dict[str, UnifiedCrawlPage],
        sitemap_norm: Set[str],
        has_sitemap: bool,
        add_finding: Callable[..., None],
    ) -> None:
        if len(p.canonicals) > 1 and len({_norm_url(c) for c in p.canonicals}) > 1:
            add_finding(
                "TECH-CANONICAL-MULTI", "CANONICAL", "MULTIPLE_CANONICALS", "HIGH",
                p.url, 200,
                f"Multiple conflicting Canonical tags found on page: {p.url}",
                "Keep only a single valid Canonical tag on the page.",
                p,
            )
        if not p.canonical:
            add_finding(
                "TECH-CANONICAL-MISSING", "CANONICAL", "MISSING_CANONICAL", "MEDIUM",
                p.url, 200,
                f"Canonical tag is missing on page: {p.url}",
                "Add a self-referencing rel='canonical' tag or valid canonical target.",
                p,
            )
        elif _norm_url(p.canonical) != _norm_url(p.url):
            add_finding(
                "TECH-CANONICAL-MISMATCH", "CANONICAL", "CANONICALIZED_TARGET", "INFO",
                p.url, 200,
                f"Canonical tag points to another URL: {p.canonical}",
                "Verify that this canonical aligns with cannibalization and indexing strategy.",
                p,
            )
            canon_target = page_by_norm.get(_norm_url(p.canonical))
            if canon_target:
                if canon_target.status_code >= 300:
                    add_finding(
                        "TECH-CANON-REDIR", "CANONICAL", "CANONICAL_POINTS_TO_NON_200", "HIGH",
                        p.url, 200,
                        f"Canonical tag points to a non-200 URL ({canon_target.status_code}): {p.canonical}",
                        "Point the Canonical tag directly to the final HTTP 200 URL.",
                        p,
                    )
                elif canon_target.indexability == "Non-Indexable":
                    add_finding(
                        "TECH-CANON-NONINDEX", "CANONICAL", "CANONICAL_POINTS_TO_NON_INDEXABLE", "HIGH",
                        p.url, 200,
                        f"Canonical tag points to a Non-Indexable page: {p.canonical}",
                        "Update the Canonical target to a valid Indexable page.",
                        p,
                    )
                if canon_target.canonical and _norm_url(canon_target.canonical) != _norm_url(canon_target.url):
                    add_finding(
                        "TECH-CANON-CHAIN", "CANONICAL", "CANONICAL_CHAIN", "MEDIUM",
                        p.url, 200,
                        f"Canonical chain detected: {p.url} -> {p.canonical} -> {canon_target.canonical}",
                        "Point the Canonical directly to the final authoritative URL.",
                        p,
                    )

        directives_low = p.build_robots_directive().lower()
        if "noindex" in directives_low:
            add_finding(
                "TECH-INDEXABILITY-NOINDEX", "INDEXABILITY", "NOINDEX_DIRECTIVE", "MEDIUM",
                p.url, 200,
                f"Page has a noindex directive ({p.indexability_status or directives_low}): {p.url}",
                "Remove the noindex directive if this page should be indexed by search engines.",
                p,
            )
            if p.in_sitemap or _norm_url(p.url) in sitemap_norm:
                add_finding(
                    "TECH-SITEMAP-NONINDEX", "SITEMAP", "NON_INDEXABLE_IN_SITEMAP", "HIGH",
                    p.url, 200,
                    f"Page with noindex directive is included in the XML Sitemap: {p.url}",
                    "Remove noindex pages from the XML Sitemap.",
                    p,
                )

        if has_sitemap and p.indexability == "Indexable" and not p.in_sitemap and _norm_url(p.url) not in sitemap_norm:
            add_finding(
                "TECH-SITEMAP-MISSING", "SITEMAP", "INDEXABLE_NOT_IN_SITEMAP", "LOW",
                p.url, 200,
                f"Indexable page was not found in the XML Sitemap: {p.url}",
                "Add this page to the XML Sitemap if it should be prioritized for crawling.",
                p,
            )

    @classmethod
    def _audit_images_hreflang_security_and_js(
        cls,
        p: UnifiedCrawlPage,
        page_by_norm: Dict[str, UnifiedCrawlPage],
        parsed_u: urllib.parse.ParseResult,
        add_finding: Callable[..., None],
    ) -> None:
        if p.images_missing_alt > 0:
            add_finding(
                "TECH-IMG-ALT-MISSING", "IMAGES", "MISSING_IMAGE_ALT", "LOW",
                p.url, 200,
                f"{p.images_missing_alt} image(s) missing alt attribute on page: {p.url}",
                "Add descriptive alt text for content images or alt=\"\" for decorative images.",
                p,
            )

        if p.indexability == "Indexable" and p.word_count < 150:
            add_finding(
                "TECH-THIN-CONTENT", "CONTENT", "THIN_CONTENT", "LOW",
                p.url, 200,
                f"Page has thin text content ({p.word_count} words): {p.url}",
                "Enrich the page with in-depth, valuable content.",
                p,
            )

        if p.schemas.get("json_ld_valid") is False:
            add_finding(
                "TECH-SCHEMA-INVALID", "STRUCTURED_DATA", "INVALID_JSON_LD", "HIGH",
                p.url, 200,
                f"Syntax error in JSON-LD schema: {p.schemas.get('json_ld_error')}",
                "Fix the JSON-LD markup according to Schema.org specifications.",
                p,
            )

        if p.hreflang:
            self_found = False
            for hl in p.hreflang:
                code = (hl.get("lang") or "").strip()
                tgt = _norm_url(hl.get("url") or "")
                if not _HREFLANG_RE.match(code):
                    add_finding(
                        "TECH-HREFLANG-INVALID", "INTERNATIONAL", "INVALID_HREFLANG_CODE", "MEDIUM",
                        p.url, 200,
                        f"Invalid hreflang code ('{code}') on page: {p.url}",
                        "Use standard ISO 639-1 and ISO 3166-1 codes (e.g., en-US or fa-IR).",
                        p,
                    )
                if tgt == _norm_url(p.url):
                    self_found = True
                tgt_page = page_by_norm.get(tgt)
                if tgt_page and tgt_page.status_code == 200:
                    back_urls = {_norm_url(x.get("url") or "") for x in tgt_page.hreflang}
                    if _norm_url(p.url) not in back_urls:
                        add_finding(
                            "TECH-HREFLANG-NORETURN", "INTERNATIONAL", "HREFLANG_MISSING_RETURN_TAG", "HIGH",
                            p.url, 200,
                            f"Missing reciprocal hreflang return tag from {hl.get('url')} back to {p.url}.",
                            "Ensure hreflang annotations are declared bidirectionally across all language variants.",
                            p,
                        )
            if not self_found:
                add_finding(
                    "TECH-HREFLANG-NOSELF", "INTERNATIONAL", "HREFLANG_MISSING_SELF_REF", "MEDIUM",
                    p.url, 200,
                    f"Missing self-referencing hreflang tag on page: {p.url}",
                    "Include the page's own URL in its hreflang annotations.",
                    p,
                )

        for rel_key, pag_url in (("next", p.pagination_next), ("prev", p.pagination_prev)):
            if pag_url:
                tgt_p = page_by_norm.get(_norm_url(pag_url))
                if tgt_p and tgt_p.status_code >= 400:
                    add_finding(
                        "TECH-PAGINATION-BROKEN", "PAGINATION", "BROKEN_PAGINATION_LINK", "HIGH",
                        p.url, 200,
                        f"Pagination tag rel='{rel_key}' points to a broken URL ({tgt_p.status_code}): {pag_url}",
                        "Fix or remove the broken pagination link.",
                        p,
                    )

        sec = p.security_headers or {}
        if parsed_u.scheme == "https" and not sec.get("strict_transport_security"):
            add_finding(
                "TECH-SEC-HSTS", "SECURITY", "MISSING_HSTS_HEADER", "LOW",
                p.url, 200,
                f"Strict-Transport-Security header is not set over HTTPS: {p.url}",
                "Enable the HSTS header on your web server.",
                p,
            )
        if p.crawl_depth == 0 and not sec.get("x_content_type_options"):
            add_finding(
                "TECH-SEC-XCTO", "SECURITY", "MISSING_X_CONTENT_TYPE_OPTIONS", "LOW",
                p.url, 200,
                f"X-Content-Type-Options: nosniff header missing on homepage: {p.url}",
                "Add the X-Content-Type-Options: nosniff HTTP response header.",
                p,
            )

        if p.js_dependent and p.js_diff:
            for js_issue in p.js_diff.get("issues", []):
                add_finding(
                    "TECH-JS-DEPENDENT", "JAVASCRIPT", "JS_DEPENDENT_SEO_ELEMENT", "HIGH",
                    p.url, 200,
                    js_issue,
                    "Serve critical SEO elements (H1, internal links, canonical, primary content) in initial HTML via SSR/SSG.",
                    p,
                )

        if p.js_diff:
            console_errs = list(p.js_diff.get("console_errors") or []) + list(p.js_diff.get("page_errors") or [])
            if console_errs:
                add_finding(
                    "TECH-JS-CONSOLE-ERR", "JAVASCRIPT", "JS_CONSOLE_ERRORS", "MEDIUM",
                    p.url, 200,
                    f"{len(console_errs)} JavaScript runtime/console error(s) detected during rendering: {console_errs[0][:140]}",
                    "Inspect browser console errors and fix uncaught exceptions that may break rendering for Googlebot.",
                    p,
                )
            blocked_res = list(p.js_diff.get("blocked_by_robots_resources") or [])
            critical_blocked = [b for b in blocked_res if b.get("resource_type") in ("script", "stylesheet")]
            if critical_blocked:
                add_finding(
                    "TECH-JS-BLOCKED-RES", "JAVASCRIPT", "BLOCKED_RESOURCE_BY_ROBOTS", "HIGH",
                    p.url, 200,
                    f"{len(critical_blocked)} critical CSS/JS resource(s) blocked by robots.txt for Googlebot (e.g. {critical_blocked[0].get('url')})",
                    "Allow Googlebot to crawl CSS and JS files required to render page layout and content.",
                    p,
                )

        # Mixed Content (HTTP subresources on HTTPS pages)
        if parsed_u.scheme == "https":
            mc_urls = list((p.schemas or {}).get("mixed_content_urls") or [])
            for img in p.images or []:
                src = (img.get("src") or "").strip() if isinstance(img, dict) else ""
                if src.lower().startswith("http://") and src not in mc_urls:
                    mc_urls.append(src)
            if mc_urls:
                add_finding(
                    "TECH-MIXED-CONTENT", "SECURITY", "MIXED_CONTENT", "HIGH",
                    p.url, 200,
                    f"{len(mc_urls)} insecure HTTP resource(s) loaded on HTTPS page (e.g. {mc_urls[0]}): {p.url}",
                    "Update all embedded image, script, stylesheet, and iframe URLs to HTTPS.",
                    p,
                )

        # Meta Refresh redirect detection
        meta_refresh = (p.schemas or {}).get("meta_refresh")
        if meta_refresh:
            add_finding(
                "TECH-META-REFRESH", "REDIRECTS", "META_REFRESH_REDIRECT", "MEDIUM",
                p.url, 200,
                f"HTML <meta http-equiv='refresh'> directive detected ('{meta_refresh[:80]}'): {p.url}",
                "Replace meta refresh redirects with server-side HTTP 301 redirects.",
                p,
            )

        # Mobile Viewport & OpenGraph checks on Indexable HTML pages
        if p.indexability == "Indexable":
            if not p.viewport and (p.lang or p.charset or "opengraph" in (p.schemas or {})):
                add_finding(
                    "TECH-VIEWPORT-MISSING", "MOBILE", "MISSING_VIEWPORT", "MEDIUM",
                    p.url, 200,
                    f"Missing <meta name='viewport'> tag on indexable page: {p.url}",
                    "Add <meta name='viewport' content='width=device-width, initial-scale=1'> for mobile-first indexing.",
                    p,
                )
            if "opengraph" in (p.schemas or {}):
                og_list = p.schemas.get("opengraph") or []
                og_merged = og_list[0] if (og_list and isinstance(og_list[0], dict)) else {}
                if not og_merged.get("og:title") and not og_merged.get("og:description"):
                    add_finding(
                        "TECH-OG-MISSING", "SOCIAL", "MISSING_OPENGRAPH", "LOW",
                        p.url, 200,
                        f"Missing core OpenGraph tags (og:title / og:description) on page: {p.url}",
                        "Add og:title, og:description, og:image, and og:url tags for clean social sharing previews.",
                        p,
                    )

            # URL Hygiene checks (Screaming Frog URL tab parity)
            if len(p.url) > 115:
                add_finding(
                    "TECH-URL-LONG", "URL_HYGIENE", "URL_TOO_LONG", "LOW",
                    p.url, 200,
                    f"URL length exceeds 115 characters ({len(p.url)} chars): {p.url}",
                    "Keep canonical URLs concise, readable, and under ~115 characters where practical.",
                    p,
                )
            # Strip percent-encoded hex escapes (%D8, %A7) before checking ASCII uppercase
            path_no_pct = re.sub(r"%[0-9A-Fa-f]{2}", "", parsed_u.path or "")
            if any("A" <= ch <= "Z" for ch in path_no_pct):
                add_finding(
                    "TECH-URL-UPPERCASE", "URL_HYGIENE", "URL_UPPERCASE_CHARS", "LOW",
                    p.url, 200,
                    f"URL path contains uppercase characters (duplicate-URL risk on case-sensitive hosts): {p.url}",
                    "Standardize URL slugs to lowercase and 301-redirect uppercase variants.",
                    p,
                )
            if "_" in path_no_pct and not path_no_pct.startswith("/_"):
                add_finding(
                    "TECH-URL-UNDERSCORE", "URL_HYGIENE", "URL_CONTAINS_UNDERSCORE", "LOW",
                    p.url, 200,
                    f"URL path uses underscores instead of hyphens: {p.url}",
                    "Use hyphens (-) rather than underscores (_) as word separators in new URL slugs.",
                    p,
                )

        if p.crawl_depth > 3 and p.indexability == "Indexable":
            add_finding(
                "TECH-DEEP-PAGE", "ARCHITECTURE", "DEEP_CRAWL_DEPTH", "LOW",
                p.url, 200,
                f"Page crawl depth is high (Depth={p.crawl_depth}): {p.url}",
                "Add internal links from pages closer to the homepage.",
                p,
            )

    @classmethod
    def _audit_redirect_chains_and_loops(
        cls,
        pages: List[UnifiedCrawlPage],
        redirects: List[RedirectHop],
        page_by_norm: Dict[str, UnifiedCrawlPage],
        add_finding: Callable[..., None],
    ) -> None:
        redir_emitted: Set[Tuple[str, str]] = set()

        def _emit_redirect_finding(
            issue_id: str,
            issue_type: str,
            severity: str,
            init_url: str,
            status_code: Optional[int],
            summary: str,
            remediation: str,
            page_obj: Optional[UnifiedCrawlPage],
            details: Optional[Dict[str, Any]] = None,
        ) -> None:
            dedup_key = (issue_type, _norm_url(init_url))
            if dedup_key in redir_emitted:
                return
            redir_emitted.add(dedup_key)
            add_finding(
                issue_id, "REDIRECTS", issue_type, severity,
                init_url, status_code, summary, remediation, page_obj, details=details,
            )

        hops_by_initial: Dict[str, List[RedirectHop]] = defaultdict(list)
        for hop in redirects:
            hops_by_initial[hop.initial_url].append(hop)

        for init_url, hop_list in hops_by_initial.items():
            hop_list.sort(key=lambda h: h.hop_index)
            has_loop = any(h.is_loop for h in hop_list)
            last_hop = hop_list[-1]
            final_page = page_by_norm.get(_norm_url(last_hop.to_url))
            init_page = page_by_norm.get(_norm_url(init_url))

            if has_loop:
                _emit_redirect_finding(
                    "TECH-REDIR-LOOP", "REDIRECT_LOOP", "CRITICAL",
                    init_url, hop_list[0].status_code,
                    f"Redirect loop detected for URL {init_url}.",
                    "Fix server or CMS redirect rules to break the loop.",
                    init_page, details={"hops": [h.to_dict() for h in hop_list]},
                )
            if len(hop_list) >= 2:
                _emit_redirect_finding(
                    "TECH-REDIR-CHAIN", "REDIRECT_CHAIN", "HIGH",
                    init_url, hop_list[0].status_code,
                    f"{len(hop_list)}-hop redirect chain detected: {init_url} -> {last_hop.to_url}",
                    "Point the source URL directly to the final destination with a single 301 redirect.",
                    init_page, details={"hops": [h.to_dict() for h in hop_list]},
                )
            if final_page and final_page.status_code >= 400:
                _emit_redirect_finding(
                    "TECH-REDIR-BROKEN", "REDIRECT_TO_BROKEN_URL", "CRITICAL",
                    init_url, final_page.status_code,
                    f"Redirect from {init_url} ends at error status {final_page.status_code} ({last_hop.to_url}).",
                    "Update the redirect target to a healthy HTTP 200 page.",
                    init_page,
                )

        # Graph-walk fallback across crawled 3xx pages (order-independent under async BFS)
        for p in pages:
            if not (300 <= p.status_code < 400 and p.redirect_url):
                continue
            visited_norms: Set[str] = {_norm_url(p.url)}
            walked_hops: List[Dict[str, Any]] = []
            cur_page: Optional[UnifiedCrawlPage] = p
            loop_detected = False
            last_target_url = p.redirect_url

            for step_idx in range(1, 11):
                if cur_page is None or not (300 <= cur_page.status_code < 400 and cur_page.redirect_url):
                    break
                raw_target = cur_page.redirect_url
                last_target_url = urllib.parse.urljoin(cur_page.url, raw_target)
                target_norm = _norm_url(last_target_url)
                step_loop = target_norm in visited_norms
                walked_hops.append({
                    "hop_index": step_idx,
                    "from_url": cur_page.url,
                    "to_url": last_target_url,
                    "status_code": cur_page.status_code,
                    "is_loop": step_loop,
                })
                if step_loop:
                    loop_detected = True
                    break
                visited_norms.add(target_norm)
                cur_page = page_by_norm.get(target_norm)

            if loop_detected:
                _emit_redirect_finding(
                    "TECH-REDIR-LOOP", "REDIRECT_LOOP", "CRITICAL",
                    p.url, p.status_code,
                    f"Redirect loop detected for URL {p.url}.",
                    "Fix server or CMS redirect rules to break the loop.",
                    p, details={"hops": walked_hops},
                )
            if len(walked_hops) >= 2:
                _emit_redirect_finding(
                    "TECH-REDIR-CHAIN", "REDIRECT_CHAIN", "HIGH",
                    p.url, p.status_code,
                    f"{len(walked_hops)}-hop redirect chain detected: {p.url} -> {last_target_url}",
                    "Point the source URL directly to the final destination with a single 301 redirect.",
                    p, details={"hops": walked_hops},
                )
            final_norm_page = page_by_norm.get(_norm_url(last_target_url))
            if final_norm_page and final_norm_page.status_code >= 400:
                _emit_redirect_finding(
                    "TECH-REDIR-BROKEN", "REDIRECT_TO_BROKEN_URL", "CRITICAL",
                    p.url, final_norm_page.status_code,
                    f"Redirect from {p.url} ends at error status {final_norm_page.status_code} ({last_target_url}).",
                    "Update the redirect target to a healthy HTTP 200 page.",
                    p,
                )

    @classmethod
    def _audit_duplicates_and_simhash(
        cls,
        titles_map: Dict[str, List[UnifiedCrawlPage]],
        descs_map: Dict[str, List[UnifiedCrawlPage]],
        h1_map: Dict[str, List[UnifiedCrawlPage]],
        hash_map: Dict[str, List[UnifiedCrawlPage]],
        simhash_pages: List[UnifiedCrawlPage],
        add_finding: Callable[..., None],
    ) -> None:
        for grp in titles_map.values():
            if len(grp) > 1:
                for p in grp:
                    add_finding(
                        "TECH-DUP-TITLE", "ON_PAGE", "DUPLICATE_TITLE", "MEDIUM",
                        p.url, 200,
                        f"Page title is duplicated across {len(grp)} URLs: '{p.title[:60]}'",
                        "Write a unique title for every indexable page.",
                        p,
                    )

        for grp in descs_map.values():
            if len(grp) > 1:
                for p in grp:
                    add_finding(
                        "TECH-DUP-META", "ON_PAGE", "DUPLICATE_META_DESCRIPTION", "LOW",
                        p.url, 200,
                        f"Meta description is duplicated across {len(grp)} URLs.",
                        "Write a distinct meta description for each page.",
                        p,
                    )

        for grp in h1_map.values():
            if len(grp) > 1:
                for p in grp:
                    add_finding(
                        "TECH-DUP-H1", "ON_PAGE", "DUPLICATE_H1", "LOW",
                        p.url, 200,
                        f"H1 heading is duplicated across {len(grp)} URLs: '{p.h1[0][:60]}'",
                        "Make each page's H1 heading distinct and aligned with its target intent.",
                        p,
                    )

        exact_dup_urls: Set[str] = set()
        for grp in hash_map.values():
            if len(grp) > 1:
                for p in grp:
                    exact_dup_urls.add(p.url)
                    add_finding(
                        "TECH-DUP-CONTENT", "CONTENT", "EXACT_DUPLICATE_CONTENT", "HIGH",
                        p.url, 200,
                        f"Exact duplicate text content shared with {len(grp) - 1} other page(s): {p.url}",
                        "Merge, 301-redirect, or consolidate duplicate pages via Canonical.",
                        p,
                    )

        near_dup_flagged: Set[str] = set()
        for i, pi in enumerate(simhash_pages):
            if pi.url in exact_dup_urls:
                continue
            for pj in simhash_pages[i + 1 :]:
                if pj.url in exact_dup_urls:
                    continue
                dist = hamming_distance_hex(pi.simhash_64, pj.simhash_64)
                if dist <= 6:
                    for px, peer in ((pi, pj), (pj, pi)):
                        if px.url not in near_dup_flagged:
                            near_dup_flagged.add(px.url)
                            add_finding(
                                "TECH-NEAR-DUP", "CONTENT", "NEAR_DUPLICATE_CONTENT", "MEDIUM",
                                px.url, 200,
                                f"High content similarity (SimHash distance={dist}) with page {peer.url}",
                                "Differentiate similar page content or consolidate using Canonical tags.",
                                px,
                            )

    @classmethod
    def _audit_links_depth_and_orphans(
        cls,
        pages: List[UnifiedCrawlPage],
        links: List[LinkEdge],
        page_by_norm: Dict[str, UnifiedCrawlPage],
        clean_root: str,
        add_finding: Callable[..., None],
    ) -> None:
        for p in pages:
            if (
                p.status_code == 200
                and "html" in (p.content_type or "").lower()
                and p.inlinks_count == 0
                and _norm_url(p.url) != clean_root
                and p.crawl_depth == 0
                and (len(pages) > 1 or p.in_sitemap)
            ):
                add_finding(
                    "TECH-ORPHAN-001", "INTERNAL_LINKING", "ORPHAN_PAGE", "MEDIUM",
                    p.url, 200,
                    f"Orphan page discovered with zero internal inlinks: {p.url}",
                    "Add internal links from relevant pages or navigation menus.",
                    p,
                )

        broken_link_seen: Set[Tuple[str, str]] = set()
        redir_link_seen: Set[Tuple[str, str]] = set()
        generic_anchor_seen: Set[Tuple[str, str]] = set()
        nofollow_internal_seen: Set[Tuple[str, str]] = set()
        for edge in links:
            if not edge.is_internal:
                continue
            tgt = page_by_norm.get(_norm_url(edge.target_url))
            src_page = page_by_norm.get(_norm_url(edge.source_url))
            key = (edge.source_url, edge.target_url)
            if tgt and not tgt.blocked_by_robots_txt:
                if tgt.status_code >= 400 and key not in broken_link_seen:
                    broken_link_seen.add(key)
                    add_finding(
                        "TECH-BROKEN-INLINK", "INTERNAL_LINKING", "BROKEN_INTERNAL_LINK", "HIGH",
                        edge.source_url, tgt.status_code,
                        f"Broken internal link ({tgt.status_code}) from {edge.source_url} to {edge.target_url}",
                        "Fix or remove the broken internal link.",
                        src_page,
                    )
                elif 300 <= tgt.status_code < 400 and key not in redir_link_seen:
                    redir_link_seen.add(key)
                    add_finding(
                        "TECH-INLINK-REDIR", "INTERNAL_LINKING", "INTERNAL_LINK_TO_REDIRECT", "LOW",
                        edge.source_url, tgt.status_code,
                        f"Internal link points to redirecting URL ({tgt.status_code}) from {edge.source_url} to {edge.target_url}",
                        "Update the link href directly to the final destination URL.",
                        src_page,
                    )
                elif edge.is_nofollow and tgt.status_code == 200 and tgt.indexability == "Indexable" and key not in nofollow_internal_seen:
                    nofollow_internal_seen.add(key)
                    add_finding(
                        "TECH-INLINK-NOFOLLOW", "INTERNAL_LINKING", "INTERNAL_NOFOLLOW_LINK", "MEDIUM",
                        edge.source_url, 200,
                        f"Internal link uses rel='nofollow' to indexable page ({edge.target_url}) from {edge.source_url}",
                        "Remove rel='nofollow' from internal links pointing to indexable pages to preserve internal PageRank flow.",
                        src_page,
                    )
            if (edge.anchor_text or "").strip().lower() in _GENERIC_ANCHORS and key not in generic_anchor_seen:
                generic_anchor_seen.add(key)
                add_finding(
                    "TECH-ANCHOR-GENERIC", "INTERNAL_LINKING", "GENERIC_ANCHOR_TEXT", "INFO",
                    edge.source_url, 200,
                    f"Generic anchor text ('{edge.anchor_text}') pointing to {edge.target_url}",
                    "Use descriptive anchor text relevant to the target page's topic.",
                    src_page,
                )
