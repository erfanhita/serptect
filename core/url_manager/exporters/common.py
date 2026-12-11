"""
SerpTect — Shared Helpers & Constants for URL Migration Exporters
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.security.path_guard import PathGuard

DEFAULT_FONT = "Calibri"

SECTION_SHORT = {
    "HOME": "Home",
    "UTILITY": "Utility",
    "SERVICES": "Services",
    "BRANDS": "Brands",
    "PARTS": "Parts",
    "PORTFOLIO": "Portfolio",
    "BLOG": "Blog",
    "REMOVED": "Removed",
}
SECTION_SHORT_FA = SECTION_SHORT

SECTION_SORT_ORDER = {
    "HOME": 0,
    "UTILITY": 1,
    "SERVICES": 2,
    "BRANDS": 3,
    "PARTS": 4,
    "PORTFOLIO": 5,
    "BLOG": 6,
    "REMOVED": 7,
}


def tenant_reports_dir(tenant_slug: str, workspace_root: Optional[Path] = None) -> Path:
    root = (workspace_root or Path.cwd()).resolve()
    clean = tenant_slug.strip().lower()
    guard = PathGuard(workspace_root=root)
    rep_dir = guard.validate_tenant_access(
        str(root / "tenants" / clean / "reports"),
        active_tenant_slug=clean,
        is_write=True,
    )
    rep_dir.mkdir(parents=True, exist_ok=True)
    return rep_dir


def file_prefix(tenant_slug: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", tenant_slug).strip("_").title() or "Tenant"


def format_old_path_display(source_path: str) -> str:
    if not source_path or source_path == "/":
        return "/"
    if re.search(r"\.[a-z0-9]{2,5}$", source_path, re.IGNORECASE):
        return source_path
    return source_path + "/"


def http_code_label(http_action: str) -> str:
    if http_action == "KEEP_200":
        return "200"
    if http_action == "GONE_410":
        return "410"
    return "301"


def sorted_redirects_for_dev(redirect_map: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    def _key(r: Dict[str, Any]):
        act = r.get("http_action", "")
        act_ord = 0 if act == "KEEP_200" else (2 if act == "GONE_410" else 1)
        sec_ord = SECTION_SORT_ORDER.get(r.get("target_section", ""), 9)
        return (act_ord, sec_ord, r.get("target_path", ""), r.get("source_path", ""))

    return sorted(redirect_map, key=_key)


def sorted_new_pages_for_dev(new_pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(
        new_pages,
        key=lambda x: (
            SECTION_SORT_ORDER.get(x.get("target_section", ""), 9),
            int(x.get("architecture_level") or 0),
            x.get("target_path", ""),
        ),
    )


def clean_dev_server_rules(data: Dict[str, Any]) -> List[List[str]]:
    domain = data.get("domain", "https://example.com").rstrip("/")
    host = domain.replace("https://", "").replace("http://", "")
    return [
        ["301", f"http://{host}/* , http://www.{host}/* , https://www.{host}/*", f"https://{host}/$1", "Single-hop canonical redirect for all HTTP and www variants to canonical HTTPS apex host."],
        ["301", "^/(.+)/$", "/$1", "Strip trailing slashes on non-root URLs after applying the exact redirect map."],
        ["301", "Any uppercase URL path (A-Z)", "Lowercase path (a-z)", "Normalize uppercase URL paths to lowercase ASCII."],
        ["301", "^/category/.+/page/[0-9]+/?$", "/blog", "Redirect paginated legacy category archives to /blog."],
        ["301", "^/blog/page/[0-9]+/?$", "/blog", "Redirect legacy paginated blog archive routes to /blog."],
        ["301", "^/page/[0-9]+/?$", "/", "Redirect root CMS pagination (/page/N/) to homepage."],
        ["410", "^/tag/.*$", "410 Gone", "Return 410 Gone for dormant tag archives not matched by explicit 301 rules."],
        ["410", "^/(wp-admin|wp-includes|wp-login\\.php|xmlrpc\\.php|author|feed|trackback)(/.*)?$", "410 Gone", "Remove legacy CMS system endpoints and page-builder paths with 410 Gone."],
    ]
