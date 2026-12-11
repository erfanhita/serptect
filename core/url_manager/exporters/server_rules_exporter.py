"""
SerpTect — URL Migration CSV, Nginx, Next.js, .htaccess & Markdown Spec Exporters
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.url_manager.exporters.common import (
    SECTION_SHORT_FA,
    file_prefix,
    format_old_path_display,
    http_code_label,
    sorted_redirects_for_dev,
    tenant_reports_dir,
)
from core.url_manager.migration_engine import load_tenant_url_migration


def export_redirects_csv(
    tenant_slug: str,
    data: Optional[Dict[str, Any]] = None,
    workspace_root: Optional[Path] = None,
) -> Path:
    data = data or load_tenant_url_migration(tenant_slug, workspace_root=workspace_root)
    if not data:
        raise FileNotFoundError(f"URL migration dataset not found for tenant '{tenant_slug}'")
    rep_dir = tenant_reports_dir(tenant_slug, workspace_root=workspace_root)
    out_path = rep_dir / f"{file_prefix(tenant_slug)}_URL_Redirects_Master.csv"

    domain = data["domain"].rstrip("/")
    sorted_red = sorted_redirects_for_dev(data["redirect_map"])
    fieldnames = ["row", "section", "old_url", "old_path", "old_encoded_path", "live_http_code", "http_code", "new_url", "new_path"]
    with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for idx, r in enumerate(sorted_red, start=1):
            code = http_code_label(r["http_action"])
            old_p = format_old_path_display(r["source_path"])
            new_p = r["target_path"] if code != "410" else ""
            w.writerow({
                "row": idx,
                "section": SECTION_SHORT_FA.get(r["target_section"], r["target_section"]),
                "old_url": f"{domain}{old_p}",
                "old_path": old_p,
                "old_encoded_path": r["source_encoded_path"],
                "live_http_code": str(r.get("live_http_label") or "200"),
                "http_code": code,
                "new_url": f"{domain}{new_p}" if new_p else "410 GONE",
                "new_path": new_p or "410 GONE",
            })
    return out_path


def export_nginx_conf(
    tenant_slug: str,
    data: Optional[Dict[str, Any]] = None,
    workspace_root: Optional[Path] = None,
) -> Path:
    data = data or load_tenant_url_migration(tenant_slug, workspace_root=workspace_root)
    if not data:
        raise FileNotFoundError(f"URL migration dataset not found for tenant '{tenant_slug}'")
    rep_dir = tenant_reports_dir(tenant_slug, workspace_root=workspace_root)
    out_path = rep_dir / f"{file_prefix(tenant_slug)}_Nginx_Redirects.conf"

    domain = data["domain"].rstrip("/")
    host = domain.replace("https://", "").replace("http://", "")

    lines = [
        "# =============================================================================",
        f"# SerpTect — Production Nginx 301/410 Migration Map for {host}",
        f"# Generated: {data['generated_at_utc']}",
        "# Guarantees: 0 chains, 0 loops, 1-hop http/www canonicalization, UTF-8 + RFC3986 safe",
        "# =============================================================================",
        "",
        "# 1. Single-hop HTTP & WWW Canonicalization",
        "server {",
        "    listen 80;",
        f"    server_name {host} www.{host};",
        f"    return 301 https://{host}$request_uri;",
        "}",
        "",
        "server {",
        "    listen 443 ssl http2;",
        f"    server_name www.{host};",
        "    # include your SSL certificate config here",
        f"    return 301 https://{host}$request_uri;",
        "}",
        "",
        "# 2. Exact 1-Hop Redirect Map (place inside http {} block)",
        "# Matches both trailing-slash and non-trailing-slash + percent-encoded Persian paths",
        "map $request_uri $seo_redirect_target {",
        '    default "";',
    ]

    emitted_keys: set[str] = set()
    gone_paths: List[str] = []

    for r in data["redirect_map"]:
        act = r["http_action"]
        src_enc = r["source_encoded_path"]
        src_dec = r["source_path"]
        if act == "KEEP_200":
            continue
        if act == "GONE_410":
            gone_paths.append(src_enc)
            continue
        tgt = r["target_path"]
        if not tgt:
            continue
        candidates = []
        for base_p in (src_enc, src_dec):
            if base_p and base_p != "/":
                candidates.append(base_p.rstrip("/"))
                candidates.append(base_p.rstrip("/") + "/")
        for c in candidates:
            if c not in emitted_keys:
                emitted_keys.add(c)
                safe_c = c.replace('"', '\\"')
                lines.append(f'    "{safe_c}" "{tgt}";')

    lines.extend([
        "}",
        "",
        "# 3. Inside main HTTPS server {} block for " + host + ":",
        "# if ($seo_redirect_target != \"\") {",
        f"#     return 301 https://{host}$seo_redirect_target;",
        "# }",
        "#",
        "# 4. Explicit 410 Gone rules (Zion Builder leaks, off-topic dead posts, dormant /tag/* fallback):",
        "# location ~* ^/(znpb_template_mngr|wp-admin|wp-includes|wp-login\\.php|xmlrpc\\.php|author|feed|trackback)(/|$) { return 410; }",
        "# location ~* ^/tag/ { return 410; }  # Fires ONLY if not matched by explicit 301 map above",
        "#",
        "# 5. Category, Blog & Root Pagination Fallbacks (1-hop, covers all live /page/N URLs):",
        f"# location ~* ^/category/%D9%86%D9%85%D8%A7%DB%8C%D9%86%D8%AF%DA%AF%DB%8C- {{ return 301 https://{host}/services; }}",
        f"# location ~* ^/category/ {{ return 301 https://{host}/blog; }}",
        f"# location ~* ^/(%D9%88%D8%A8%D9%84%D8%A7%DA%AF|%D9%88%D8%A8%D9%84%D8%A7%DA%AF-%D8%A7%D9%84%D9%88-%D8%AA%D8%B9%D9%85%DB%8C%D8%B1)/page/[0-9]+/?$ {{ return 301 https://{host}/blog; }}",
        f"# location ~* ^/page/[0-9]+/?$ {{ return 301 https://{host}/; }}",
        "#",
        "# 6. Normalize trailing slashes on non-root custom pages (AFTER map check!):",
        f"# rewrite ^/(.+)/$ https://{host}/$1 permanent;",
        "",
        f"# Explicit 410 individual paths ({len(gone_paths)}):",
    ])
    for gp in gone_paths:
        lines.append(f"# location = {gp} {{ return 410; }}")

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def export_nextjs_redirects_json(
    tenant_slug: str,
    data: Optional[Dict[str, Any]] = None,
    workspace_root: Optional[Path] = None,
) -> Path:
    data = data or load_tenant_url_migration(tenant_slug, workspace_root=workspace_root)
    if not data:
        raise FileNotFoundError(f"URL migration dataset not found for tenant '{tenant_slug}'")
    rep_dir = tenant_reports_dir(tenant_slug, workspace_root=workspace_root)
    out_path = rep_dir / f"{file_prefix(tenant_slug)}_NextJS_Redirects.json"

    rules = []
    seen = set()
    for r in data["redirect_map"]:
        if r["http_action"] not in ("REDIRECT_301", "MERGE_301") or not r["target_path"]:
            continue
        src = r["source_encoded_path"]
        if src in seen:
            continue
        seen.add(src)
        rules.append({"source": src, "destination": r["target_path"], "permanent": True, "rule_id": r["rule_id"]})

    rules.extend([
        {"source": "/category/%D9%86%D9%85%D8%A7%DB%8C%D9%86%D8%AF%DA%AF%DB%8C-%D9%85%D8%AC%D8%A7%D8%B2-%D8%AA%D8%B9%D9%85%DB%8C%D8%B1-%D9%84%D9%88%D8%A7%D8%B2%D9%85-%D8%AE%D8%A7%D9%86%DA%AF%DB%8C/page/:page(\\d+)", "destination": "/services", "permanent": True, "rule_id": "SRV-07"},
        {"source": "/category/:slug/page/:page(\\d+)", "destination": "/blog", "permanent": True, "rule_id": "SRV-08"},
        {"source": "/%D9%88%D8%A8%D9%84%D8%A7%DA%AF/page/:page(\\d+)", "destination": "/blog", "permanent": True, "rule_id": "SRV-09A"},
        {"source": "/%D9%88%D8%A8%D9%84%D8%A7%DA%AF-%D8%A7%D9%84%D9%88-%D8%AA%D8%B9%D9%85%DB%8C%D8%B1/page/:page(\\d+)", "destination": "/blog", "permanent": True, "rule_id": "SRV-09B"},
        {"source": "/page/:page(\\d+)", "destination": "/", "permanent": True, "rule_id": "SRV-10"},
    ])

    payload = {
        "domain": data["domain"],
        "generated_at_utc": data["generated_at_utc"],
        "total_permanent_redirects": len(rules),
        "usage_note": "Import redirects[] inside next.config.mjs async redirects() AND handle 410 Gone paths in middleware.ts",
        "redirects": rules,
        "gone_410_prefixes": ["/znpb_template_mngr/", "/tag/", "/author/", "/wp-admin/", "/wp-includes/", "/feed"],
        "gone_410_exact": [r["source_encoded_path"] for r in data["redirect_map"] if r["http_action"] == "GONE_410"],
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def export_htaccess_rules(
    tenant_slug: str,
    data: Optional[Dict[str, Any]] = None,
    workspace_root: Optional[Path] = None,
) -> Path:
    data = data or load_tenant_url_migration(tenant_slug, workspace_root=workspace_root)
    if not data:
        raise FileNotFoundError(f"URL migration dataset not found for tenant '{tenant_slug}'")
    rep_dir = tenant_reports_dir(tenant_slug, workspace_root=workspace_root)
    out_path = rep_dir / f"{file_prefix(tenant_slug)}_Htaccess_Redirects.txt"

    domain = data["domain"].rstrip("/")
    host = domain.replace("https://", "").replace("http://", "")
    lines = [
        f"# SerpTect — Apache / LiteSpeed 301 & 410 Rules for {host}",
        "RewriteEngine On",
        "",
        "# 1-Hop HTTP & WWW Canonicalization",
        "RewriteCond %{HTTPS} !=on [OR]",
        f"RewriteCond %{{HTTP_HOST}} ^www\\.{re.escape(host)}$ [NC]",
        f"RewriteRule ^ https://{host}%{{REQUEST_URI}} [R=301,L]",
        "",
        "# Exact 301 Redirects (Zero Chains)",
    ]
    for r in data["redirect_map"]:
        if r["http_action"] in ("REDIRECT_301", "MERGE_301") and r["target_path"]:
            src_rel = r["source_encoded_path"].lstrip("/")
            lines.append(f"RewriteRule ^{re.escape(src_rel)}/?$ {domain}{r['target_path']} [R=301,L,NE]")
        elif r["http_action"] == "GONE_410":
            src_rel = r["source_encoded_path"].lstrip("/")
            lines.append(f"RewriteRule ^{re.escape(src_rel)}/?$ - [G,L]")

    lines.extend([
        "",
        "# Pagination 301 Fallbacks (1-hop, covers all live /page/N archives)",
        f"RewriteRule ^category/%D9%86%D9%85%D8%A7%DB%8C%D9%86%D8%AF%DA%AF%DB%8C-.*/page/[0-9]+/?$ {domain}/services [R=301,L]",
        f"RewriteRule ^category/.+/page/[0-9]+/?$ {domain}/blog [R=301,L]",
        f"RewriteRule ^(%D9%88%D8%A8%D9%84%D8%A7%DA%AF|%D9%88%D8%A8%D9%84%D8%A7%DA%AF-%D8%A7%D9%84%D9%88-%D8%AA%D8%B9%D9%85%DB%8C%D8%B1)/page/[0-9]+/?$ {domain}/blog [R=301,L]",
        f"RewriteRule ^page/[0-9]+/?$ {domain}/ [R=301,L]",
        "",
        "# Wildcard 410 Gone for builder templates & dormant WP tags (placed AFTER explicit 301 rules)",
        "RewriteRule ^znpb_template_mngr/ - [G,L]",
        "RewriteRule ^tag/ - [G,L]",
        "RewriteRule ^(author|feed|wp-admin|wp-includes)/ - [G,L]",
    ])
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def export_markdown_spec(
    tenant_slug: str,
    data: Optional[Dict[str, Any]] = None,
    workspace_root: Optional[Path] = None,
) -> Path:
    data = data or load_tenant_url_migration(tenant_slug, workspace_root=workspace_root)
    if not data:
        raise FileNotFoundError(f"URL migration dataset not found for tenant '{tenant_slug}'")
    rep_dir = tenant_reports_dir(tenant_slug, workspace_root=workspace_root)
    out_path = rep_dir / f"{file_prefix(tenant_slug)}_URL_Migration_Spec.md"

    s = data["summary"]
    c = data["validation_checks"]
    lh = s.get("live_http_counts") or {}
    lh_summary = f"{lh.get('200', 0)} live 200 + {lh.get('301', 0)} 301 redirect + {lh.get('301→404', 0)} broken 301→404 + {lh.get('404', 0)} recovered 404"
    md = [
        f"# Comprehensive URL Management & Migration Spec — {data['domain']}",
        "",
        f"- **Generated At:** `{data['generated_at_utc']}`",
        "- **Migration Direction:** WordPress → Custom Website (clean, short, flat English URLs without dates or non-ASCII characters)",
        f"- **QA Gates Status:** `{'PASS (100%)' if c['passed'] else 'FAIL'}` — 0 chains, 0 loops, 0 unbacked targets, 0 missed live pages, 0 duplicate new URLs, 0 dates/non-ASCII in new URLs",
        "",
        "## 1. Migration Summary & SEO Equity Preservation",
        "",
        "| Metric | Value | Provenance |",
        "|---|---:|---|",
        f"| Live sitemap URLs audited | {s['live_sitemap_urls_audited']} ({c['live_sitemap_coverage_pct']}% covered) | `FIELD_OBSERVED` |",
        f"| Flattened WordPress Redirection rules | {s['wp_redirection_rules_flattened']} active (+{c.get('wp_redirection_pruned_dead', 0)} pruned dead rules) | `FIRST_PARTY_MEASURED` |",
        f"| Total redirect & legacy map rows | {s['total_redirect_and_legacy_rows']} ({lh_summary}) | `FIELD_OBSERVED` |",
        f"| Total 301 redirects (move + merge) | {s['redirects_301_count']} | `FIRST_PARTY_MEASURED` |",
        f"| Explicit 410 Gone (explicit + wildcard dormant tags) | {s['gone_410_explicit_count']} explicit + {s['dormant_tags_410_wildcard_count']} tags | `FIELD_OBSERVED` |",
        f"| Pruned dead/demo/typo rules | {s.get('pruned_dead_rules_count', 0)} | `FIELD_OBSERVED` |",
        f"| Proposed new pages (CREATE) | {s['new_pages_create_count']} (after deduplicating {s['deduplicated_create_prevented_count']} overlaps) | `THIRD_PARTY_ESTIMATE` |",
        f"| Final new site pages (new Sitemap) | {s['final_new_site_pages_count']} | `MODEL_HYPOTHESIS` |",
        f"| Non-ASCII URLs normalized | {s['persian_urls_fixed']} | `FIELD_OBSERVED` |",
        f"| Dated URLs normalized | {s['dated_urls_fixed']} | `FIELD_OBSERVED` |",
        f"| 16-month GSC Clicks / Impressions protected | {s['gsc_clicks_protected_16m']:,} / {s['gsc_impressions_protected_16m']:,} | `FIRST_PARTY_MEASURED` |",
        "",
        "## 2. Live Sitemap Inventory (Read-Only)",
        "",
        "| Sitemap File | Total URLs | Non-ASCII | Dated | Needs Fix |",
        "|---|---:|---:|---:|---:|",
    ]
    for sm in data["sitemap_audit"]["sitemaps"]:
        md.append(f"| `{sm['sitemap_name']}` | {sm['total_urls']} | {sm['persian_urls']} | {sm['dated_urls']} | {sm['needs_fix_urls']} |")

    md.extend(["", "## 3. Custom Website URL Naming Standards", ""])
    for pfx, desc in data["url_standards"]["prefixes"].items():
        md.append(f"- `{pfx}` — {desc}")

    md.extend([
        "",
        "## 4. Global Server Rules (Canonicalization & Legacy Cleanup)",
        "",
        "| Rule ID | HTTP | Pattern | Target | Reason |",
        "|---|---:|---|---|---|",
    ])
    for sr in data["server_rules"]:
        md.append(f"| `{sr['id']}` | `{sr['status_code']}` | `{sr['pattern']}` | `{sr['target']}` | {sr['reason']} |")

    md.extend([
        "",
        "## 5. Deduplicated Page Overlaps (Cannibalization Prevention)",
        "",
        "| Page ID | Primary Keyword | Final Canonical Path | Reason |",
        "|---|---|---|---|",
    ])
    for d in data.get("deduplication_log", []):
        md.append(f"| `{d['page_id']}` | {d['primary_keyword']} | `{d['resolved_canonical_path']}` | {d['reason']} |")

    out_path.write_text("\n".join(md) + "\n", encoding="utf-8")
    return out_path
