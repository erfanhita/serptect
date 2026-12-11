"""
SerpTect — URL Migration Taxonomy, Generic Slug Mappings & Pure Path Helpers
Declarative defaults, English labels, and deterministic URL normalization/validation helpers.
Tenant-specific override mappings belong strictly inside each tenant's `data/url_migration_overrides.json`.
"""

from __future__ import annotations

import re
from typing import Dict, List, Set, Tuple
from urllib.parse import quote, unquote, urlsplit

DOMAIN_BASE = "https://example.com"

# Generic default maps (empty by default; tenants supply domain-specific rules via tenant data files)
LIVE_PATH_TO_NEW: Dict[str, Tuple[str, str, str, str, str]] = {
    "/": ("/", "HOME", "KEEP_200", "", "Homepage — keep canonical root path"),
}

LEGACY_AUDIT_TO_NEW: Dict[str, Tuple[str, str, str, str, str]] = {}
GSC_LEGACY_EXPLICIT: Dict[str, Tuple[str, str, str, str, str]] = {}
WP_REDIRECTION_SEMANTIC_OVERRIDES: Dict[str, Tuple[str, str, str]] = {}
PRUNED_DEAD_LEGACY_URLS: Dict[str, str] = {}
PRUNED_DEAD_WP_REDIRECTION_SOURCES: Dict[str, str] = {}
CREATE_PAGE_ID_TO_NEW: Dict[str, Tuple[str, str, str]] = {}
DEDUPLICATED_CREATE_IDS: Dict[str, Tuple[str, str]] = {}

SECTION_LABELS = {
    "HOME": "Homepage",
    "SERVICES": "Services (/services/)",
    "BRANDS": "Brand Hubs (/brands/)",
    "PARTS": "Parts & Components (/parts/)",
    "PORTFOLIO": "Portfolio (/portfolio/)",
    "BLOG": "Blog & Guides (/blog/)",
    "UTILITY": "Core Utility Pages",
    "REMOVED": "Removed (410 Gone)",
}
SECTION_LABELS_FA = SECTION_LABELS

ISSUE_LABELS = {
    "NON_ASCII_CHARS": "Non-ASCII characters in URL",
    "PERSIAN_CHARS": "Non-ASCII / RTL characters in URL",
    "DATE_IN_URL": "Date segment in URL path",
    "TRUNCATED_SLUG": "Truncated URL slug",
    "SPECIAL_PUNCTUATION": "Disallowed punctuation in URL",
    "SPELLING_TYPO": "Spelling typo in URL slug",
    "MISPLACED_COMMERCIAL_IN_POST": "Commercial landing page under dated post URL",
    "MISLEADING_SLUG": "Misleading URL slug",
    "WP_TAXONOMY_OR_BUILDER_LEAK": "CMS taxonomy or page-builder leak",
    "EXISTING_REDIRECT_CHAIN": "Legacy redirect rule / 301 chain",
    "CURRENT_404_WITH_TRAFFIC": "Broken 404 URL with organic traffic",
    "OUT_OF_SCOPE_SERVICE": "Out-of-scope legacy service page",
    "OUT_OF_SCOPE_INSTALLATION": "Out-of-scope legacy page",
    "DUPLICATE_OR_CANNIBAL": "Duplicate / cannibalizing page",
}
ISSUE_LABELS_FA = ISSUE_LABELS

GROUP_LABELS = {
    "LIVE_SITEMAP_PAGE": "Live Sitemap Page",
    "LIVE_SITEMAP_POST": "Live Sitemap Post",
    "LIVE_SITEMAP_CATEGORY": "Live Sitemap Category",
    "LIVE_SITEMAP_TEMPLATE": "Page-Builder Template Leak",
    "WP_REDIRECTION_FLATTENED": "Flattened CMS Redirect Rule",
    "GSC_LEGACY_RECOVERY": "Historical GSC URL Recovery",
    "TRASHED_OR_AUDIT_LEGACY": "Pruned / Merged Audit Legacy URL",
    "TAG_HIGH_EQUITY": "High-Equity Tag Archive (301)",
    "CATEGORY_PAGINATION": "Paginated Category Archive in GSC",
}
GROUP_LABELS_FA = GROUP_LABELS


def _norm_path(url_or_path: str) -> str:
    if not url_or_path:
        return ""
    raw = str(url_or_path).strip()
    sp = urlsplit(raw)
    path = unquote(sp.path or "")
    if not path.startswith("/"):
        path = "/" + path
    if path != "/":
        path = path.rstrip("/")
    return path


def _encode_path_rfc3986(path: str) -> str:
    if not path:
        return ""
    return quote(path, safe="/:@!$&'()*+,;=-._~")


def _full_url(path: str, domain: str = DOMAIN_BASE) -> str:
    if not path:
        return ""
    base = domain.rstrip("/")
    if path == "/":
        return base + "/"
    return base + (path if path.startswith("/") else "/" + path)


def _detect_url_issues(
    source_path: str,
    target_path: str,
    target_section: str,
    record_group: str,
    http_action: str,
    is_currently_404: bool = False,
) -> List[str]:
    issues: List[str] = []
    if re.search(r"[^\x00-\x7F]", source_path):
        issues.append("PERSIAN_CHARS")
    if re.search(r"^/20\d\d/\d\d/\d\d/", source_path):
        issues.append("DATE_IN_URL")
        if target_section in ("SERVICES", "BRANDS", "PARTS", "PORTFOLIO"):
            issues.append("MISPLACED_COMMERCIAL_IN_POST")
    if any(ch in source_path for ch in (",", "?", "!", "\u060c", "\u061f")):
        issues.append("SPECIAL_PUNCTUATION")
    if target_section == "BLOG" and any(k in source_path.lower() for k in ("agency", "service-landing")):
        issues.append("MISLEADING_SLUG")
    if record_group in ("LIVE_SITEMAP_TEMPLATE", "LIVE_SITEMAP_CATEGORY", "TAG_HIGH_EQUITY", "CATEGORY_PAGINATION"):
        issues.append("WP_TAXONOMY_OR_BUILDER_LEAK")
    if record_group == "WP_REDIRECTION_FLATTENED":
        issues.append("EXISTING_REDIRECT_CHAIN")
    if is_currently_404:
        issues.append("CURRENT_404_WITH_TRAFFIC")
    if http_action == "MERGE_301" and record_group in ("LIVE_SITEMAP_PAGE", "LIVE_SITEMAP_POST", "TRASHED_OR_AUDIT_LEGACY"):
        issues.append("DUPLICATE_OR_CANNIBAL")
    return issues


def _is_clean_ascii_slug(path: str) -> bool:
    if path == "/":
        return True
    return bool(re.fullmatch(r"/[a-z0-9]+(?:[/-][a-z0-9]+)*", path))
