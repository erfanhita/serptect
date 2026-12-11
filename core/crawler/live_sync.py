"""
SerpTect — Smart Live Site & Migration Synchronization Service
Keeps crawled pages, /tag/ removal/redirect statuses, live XML sitemaps,
and URL migration traces synchronized automatically with zero manual JSON edits.
Strictly adheres to Multi-Tenant PathGuard and SSRFGuard invariants.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.crawler.engines.scrapy_seo.extractor import normalize_url_key
from core.crawler.security import SSRFGuard, SecurityCrawlerError
from core.crawler.sitemap_parser import SitemapParser
from core.db.crawl_repository import CrawlRepository
from core.db.connection import resolve_env_value, resolve_workspace_root
from core.providers.provenance import DataProvenance
from core.security.path_guard import PathGuard


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _tenant_data_dir(tenant_slug: str, workspace_root: Optional[Path] = None) -> Path:
    env_dir = resolve_env_value("SERPTECT_TENANTS_DIR")
    if env_dir:
        p = Path(env_dir) / tenant_slug
        p.mkdir(parents=True, exist_ok=True)
        return p
    root = (workspace_root or resolve_workspace_root()).resolve()
    return root / "tenants" / tenant_slug


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _quote_safe_url(raw_url: str) -> str:
    p = urllib.parse.urlsplit((raw_url or "").strip())
    path = urllib.parse.quote(urllib.parse.unquote(p.path or "/"), safe="/")
    query = urllib.parse.quote(urllib.parse.unquote(p.query or ""), safe="=&")
    return urllib.parse.urlunsplit((p.scheme, p.netloc, path, query, ""))


def probe_url_no_redirect(url: str, timeout_sec: float = 8.0, allow_localhost: bool = False) -> Tuple[int, Optional[str]]:
    """Checks a single URL without following redirects, enforcing SSRFGuard."""
    safe_url = _quote_safe_url(url)
    parsed = urllib.parse.urlparse(safe_url)
    host = parsed.hostname or ""
    SSRFGuard.validate_domain_safety(host, allow_localhost=allow_localhost)
    SSRFGuard.resolve_and_verify_ip(host, allow_localhost=allow_localhost)

    req = urllib.request.Request(
        safe_url,
        headers={"User-Agent": "SerpTect-Auditor/3.0 (+https://serptect.internal)"},
        method="GET",
    )
    opener = urllib.request.build_opener(_NoRedirectHandler)
    try:
        with opener.open(req, timeout=timeout_sec) as resp:
            return int(resp.status), resp.headers.get("Location")
    except urllib.error.HTTPError as he:
        loc = he.headers.get("Location") if he.headers else None
        return int(he.code), loc
    except Exception:
        return 0, None


def _classify_tag_live_state(
    recommended_action: str,
    status_code: int,
    redirect_location: str = "",
) -> Tuple[str, str]:
    """Maps (recommended_action, live HTTP status) to deterministic Web UI state + English badge."""
    rec = (recommended_action or "REMOVE_410").upper()
    if status_code in (404, 410):
        if rec == "301_REDIRECT":
            return "DELETED_NEEDS_301", f"Deleted — Needs 301 Redirect ({status_code})"
        return "DELETED_SUCCESS", f"Deleted ({status_code})"
    if 300 <= status_code < 400:
        if rec == "REMOVE_410":
            return "DELETED_SUCCESS", f"Cleaned — Server Redirect Active ({status_code})"
        return "REDIRECTED_301", f"Redirect Connected ({status_code})"
    if status_code == 200:
        if rec == "301_REDIRECT":
            return "WAITING_REDIRECT", "Live — Ready for 301 Redirect (200)"
        return "STILL_EXISTS_NEEDS_DELETE", "Still Live — Needs Removal (200)"
    return "UNKNOWN", f"Server Status ({status_code or '-'})"


def sync_tenant_live_sitemaps(
    tenant_slug: str,
    domain: str,
    workspace_root: Optional[Path] = None,
    allow_localhost: bool = False,
) -> Dict[str, Any]:
    """Fetches live XML sitemaps for the domain and saves data/live_sitemaps_current.json."""
    root = (workspace_root or Path.cwd()).resolve()
    t_dir = _tenant_data_dir(tenant_slug, root)
    if not resolve_env_value("SERPTECT_TENANTS_DIR"):
        PathGuard(workspace_root=root).validate_tenant_access(
            str(t_dir / "data" / "live_sitemaps_current.json"),
            active_tenant_slug=tenant_slug,
            is_write=True,
        )

    base = domain.strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        base = "https://" + base
    host = urllib.parse.urlparse(base).hostname or ""
    SSRFGuard.validate_domain_safety(host, allow_localhost=allow_localhost)
    SSRFGuard.resolve_and_verify_ip(host, allow_localhost=allow_localhost)

    sm_path = t_dir / "data" / "live_sitemaps_current.json"
    prev_urls: set[str] = set()
    if sm_path.is_file():
        try:
            old_data = json.loads(sm_path.read_text(encoding="utf-8"))
            for sm in old_data.get("sitemaps", []):
                for u in sm.get("urls", []):
                    prev_urls.add(normalize_url_key(u.get("decoded") or u.get("loc") or ""))
        except Exception:
            pass

    def _fetch_xml(url: str) -> str:
        parsed_u = urllib.parse.urlparse(url)
        u_host = parsed_u.hostname or ""
        SSRFGuard.validate_domain_safety(u_host, allow_localhost=allow_localhost)
        SSRFGuard.resolve_and_verify_ip(u_host, allow_localhost=allow_localhost)
        req = urllib.request.Request(url, headers={"User-Agent": "SerpTect-Auditor/3.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.read().decode("utf-8", errors="replace")

    # Try robots.txt Sitemap directives first, then sitemap_index.xml, then sitemap.xml
    index_candidates: List[str] = []
    try:
        robots_txt = _fetch_xml(f"{base}/robots.txt")
        for line in robots_txt.splitlines():
            if line.strip().lower().startswith("sitemap:"):
                cand = urllib.parse.urljoin(base + "/", line.split(":", 1)[1].strip())
                if cand not in index_candidates:
                    index_candidates.append(cand)
    except Exception:
        pass
    for fallback in (f"{base}/sitemap_index.xml", f"{base}/sitemap.xml"):
        if fallback not in index_candidates:
            index_candidates.append(fallback)

    child_sitemaps: List[Tuple[str, str]] = []
    chosen_index = ""
    for cand in index_candidates:
        try:
            xml = _fetch_xml(cand)
            entries = SitemapParser.parse_xml_content(xml)
            if not entries:
                continue
            chosen_index = cand
            if any(e.get("is_sitemap_index") for e in entries):
                for e in entries:
                    if e.get("loc"):
                        child_sitemaps.append((e["loc"].strip(), e.get("lastmod", "")))
            else:
                child_sitemaps.append((cand, ""))
            break
        except Exception:
            continue

    sitemaps_out: List[Dict[str, Any]] = []
    cur_urls: set[str] = set()
    total_count = 0

    for sm_url, sm_lastmod in child_sitemaps:
        try:
            xml = _fetch_xml(sm_url)
            entries = SitemapParser.parse_xml_content(xml)
        except Exception:
            continue
        url_rows = []
        for e in entries:
            loc = (e.get("loc") or "").strip()
            if not loc or e.get("is_sitemap_index"):
                continue
            decoded = urllib.parse.unquote(loc)
            cur_urls.add(normalize_url_key(decoded))
            url_rows.append({
                "loc": loc,
                "decoded": decoded,
                "lastmod": e.get("lastmod", ""),
                "sitemap": sm_url,
            })
        total_count += len(url_rows)
        sitemaps_out.append({
            "sitemap": sm_url,
            "lastmod": sm_lastmod,
            "count": len(url_rows),
            "urls": url_rows,
        })

    if not chosen_index:
        return {"status": "NO_SITEMAP_FOUND", "total_urls": 0, "added_urls": [], "removed_urls": []}

    payload = {
        "fetched_at_utc": _now_iso(),
        "sitemap_index": chosen_index,
        "total_urls": total_count,
        "sitemaps": sitemaps_out,
    }
    sm_path.parent.mkdir(parents=True, exist_ok=True)
    sm_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "status": "SUCCESS",
        "fetched_at_utc": payload["fetched_at_utc"],
        "sitemap_index": chosen_index,
        "total_urls": total_count,
        "added_urls": sorted(cur_urls - prev_urls) if prev_urls else [],
        "removed_urls": sorted(prev_urls - cur_urls) if prev_urls else [],
    }


def sync_tenant_tag_live_statuses(
    tenant_slug: str,
    crawl_pages: Optional[List[Any]] = None,
    force_recheck_all: bool = False,
    max_workers: int = 8,
    workspace_root: Optional[Path] = None,
    allow_localhost: bool = False,
    probe_fn=None,
) -> Dict[str, Any]:
    """
    Synchronizes tenants/<slug>/reports/tag_audit_and_redirect_plan.json against latest
    crawled results and live HTTP checks (for non-deleted or force-rechecked tags).
    """
    root = (workspace_root or Path.cwd()).resolve()
    t_dir = _tenant_data_dir(tenant_slug, root)
    plan_path = t_dir / "reports" / "tag_audit_and_redirect_plan.json"
    meta_path = t_dir / "data" / "tag_sync_meta.json"

    if not resolve_env_value("SERPTECT_TENANTS_DIR"):
        PathGuard(workspace_root=root).validate_tenant_access(
            str(plan_path), active_tenant_slug=tenant_slug, is_write=True
        )

    if not plan_path.is_file():
        return {"status": "NO_TAG_PLAN", "checked_count": 0, "changed_count": 0}

    items: List[Dict[str, Any]] = json.loads(plan_path.read_text(encoding="utf-8"))
    if not isinstance(items, list):
        return {"status": "INVALID_FORMAT", "checked_count": 0, "changed_count": 0}

    # Build lookup from freshly crawled pages if supplied
    crawl_by_key: Dict[str, Tuple[int, str]] = {}
    for cp in (crawl_pages or []):
        u = getattr(cp, "url", None) or (cp.get("url") if isinstance(cp, dict) else "")
        st = getattr(cp, "status_code", None) if not isinstance(cp, dict) else cp.get("status_code")
        loc = getattr(cp, "redirect_url", None) or (cp.get("redirect_url") if isinstance(cp, dict) else "")
        if u and st is not None:
            crawl_by_key[normalize_url_key(u)] = (int(st), str(loc or ""))

    checker = probe_fn or (lambda u: probe_url_no_redirect(u, timeout_sec=8.0, allow_localhost=allow_localhost))
    now_iso = _now_iso()
    to_probe_indices: List[int] = []
    changed_items: List[Dict[str, Any]] = []

    for idx, item in enumerate(items):
        u = (item.get("url") or "").strip()
        if not u:
            continue
        k = normalize_url_key(u)
        if k in crawl_by_key:
            st, loc = crawl_by_key[k]
            if st > 0:
                new_state, new_badge = _classify_tag_live_state(item.get("recommended_action", ""), st, loc)
                if item.get("live_removal_status") != new_state or item.get("live_status_code") != st:
                    changed_items.append({
                        "url": u,
                        "old_status": item.get("live_status_code"),
                        "new_status": st,
                        "old_state": item.get("live_removal_status"),
                        "new_state": new_state,
                    })
                item["live_status_code"] = st
                item["redirect_location"] = loc
                item["live_state"] = f"DELETED_{st}" if st in (404, 410) else ("REDIRECT" if 300 <= st < 400 else "LIVE_200")
                item["live_removal_status"] = new_state
                item["status_badge_fa"] = new_badge
                item["last_verified_at_utc"] = now_iso
                continue

        cur_state = item.get("live_removal_status", "")
        if force_recheck_all or cur_state != "DELETED_SUCCESS":
            to_probe_indices.append(idx)

    if to_probe_indices:
        with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(to_probe_indices)))) as pool:
            future_map = {pool.submit(checker, items[i]["url"]): i for i in to_probe_indices}
            for fut in as_completed(future_map):
                i = future_map[fut]
                item = items[i]
                try:
                    st, loc = fut.result()
                except SecurityCrawlerError:
                    continue
                except Exception:
                    continue
                if st <= 0:
                    continue
                loc_str = str(loc or "")
                new_state, new_badge = _classify_tag_live_state(item.get("recommended_action", ""), st, loc_str)
                if item.get("live_removal_status") != new_state or item.get("live_status_code") != st:
                    changed_items.append({
                        "url": item["url"],
                        "old_status": item.get("live_status_code"),
                        "new_status": st,
                        "old_state": item.get("live_removal_status"),
                        "new_state": new_state,
                    })
                item["live_status_code"] = st
                item["redirect_location"] = loc_str
                item["live_state"] = f"DELETED_{st}" if st in (404, 410) else ("REDIRECT" if 300 <= st < 400 else "LIVE_200")
                item["live_removal_status"] = new_state
                item["status_badge_fa"] = new_badge
                item["last_verified_at_utc"] = now_iso

    plan_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

    counts = {
        "total_items": len(items),
        "deleted_success_count": sum(1 for x in items if x.get("live_removal_status") == "DELETED_SUCCESS"),
        "deleted_needs_301_count": sum(1 for x in items if x.get("live_removal_status") == "DELETED_NEEDS_301"),
        "redirected_301_count": sum(1 for x in items if x.get("live_removal_status") == "REDIRECTED_301"),
        "still_exists_count": sum(1 for x in items if x.get("live_removal_status") == "STILL_EXISTS_NEEDS_DELETE"),
        "waiting_redirect_count": sum(1 for x in items if x.get("live_removal_status") == "WAITING_REDIRECT"),
    }
    meta_payload = {
        "status": "SUCCESS",
        "last_synced_at_utc": now_iso,
        "checked_count": len(to_probe_indices) + len(crawl_by_key),
        "changed_count": len(changed_items),
        "changed_items": changed_items[:30],
        **counts,
        "data_provenance": DataProvenance.FIELD_OBSERVED.value,
    }
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(json.dumps(meta_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta_payload


def export_live_crawl_trace_for_url_manager(
    tenant_slug: str,
    pages: List[Any],
    links: List[Any],
    redirects: List[Any],
    workspace_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Merges fresh ScrapySeoEngine pages, links & redirects into data/live_full_crawl_and_trace.json
    so URLMigrationEngine sees live 200/301/404 reality automatically.
    """
    root = (workspace_root or Path.cwd()).resolve()
    t_dir = _tenant_data_dir(tenant_slug, root)
    trace_path = t_dir / "data" / "live_full_crawl_and_trace.json"

    existing: Dict[str, Any] = {}
    if trace_path.is_file():
        try:
            existing = json.loads(trace_path.read_text(encoding="utf-8"))
        except Exception:
            existing = {}

    traced: Dict[str, Any] = dict(existing.get("traced") or {})
    inlink_sources_by_target: Dict[str, set[str]] = {}
    for l in (links or []):
        is_int = getattr(l, "is_internal", True) if not isinstance(l, dict) else l.get("is_internal", True)
        if not is_int:
            continue
        src = getattr(l, "source_url", "") if not isinstance(l, dict) else l.get("source_url", "")
        tgt = getattr(l, "target_url", "") if not isinstance(l, dict) else l.get("target_url", "")
        if src and tgt:
            src_p = urllib.parse.unquote(urllib.parse.urlparse(src).path or "/")
            if len(src_p) > 1:
                src_p = src_p.rstrip("/")
            tgt_p = urllib.parse.unquote(urllib.parse.urlparse(tgt).path or "/")
            if len(tgt_p) > 1:
                tgt_p = tgt_p.rstrip("/")
            inlink_sources_by_target.setdefault(tgt_p, set()).add(src_p)

    # Index pages by normalized URL key to trace final destinations of 3xx
    page_by_key: Dict[str, Any] = {}
    for p in pages:
        u = getattr(p, "url", "") if not isinstance(p, dict) else p.get("url", "")
        if u:
            page_by_key[normalize_url_key(u)] = p

    def _norm_path(u: str) -> str:
        p = urllib.parse.unquote(urllib.parse.urlparse(u or "/").path or "/")
        return "/" if p in ("", "/") else p.rstrip("/")

    updated_count = 0
    for p in pages:
        u = getattr(p, "url", "") if not isinstance(p, dict) else p.get("url", "")
        st = int(getattr(p, "status_code", 0) if not isinstance(p, dict) else (p.get("status_code") or 0))
        redir = getattr(p, "redirect_url", None) if not isinstance(p, dict) else p.get("redirect_url")
        if not u or st == 0:
            continue
        in_path = _norm_path(u)
        hops = [{"status": st, "url": u, "location": redir}]
        final_status = st
        final_url = u
        cur_redir = redir
        seen_hop = {normalize_url_key(u)}
        while 300 <= final_status < 400 and cur_redir and len(hops) < 8:
            nk = normalize_url_key(cur_redir)
            if nk in seen_hop:
                break
            seen_hop.add(nk)
            nxt = page_by_key.get(nk)
            if not nxt:
                final_url = cur_redir
                break
            nxt_st = int(getattr(nxt, "status_code", 200) if not isinstance(nxt, dict) else (nxt.get("status_code") or 200))
            nxt_loc = getattr(nxt, "redirect_url", None) if not isinstance(nxt, dict) else nxt.get("redirect_url")
            nxt_url = getattr(nxt, "url", cur_redir) if not isinstance(nxt, dict) else nxt.get("url", cur_redir)
            hops.append({"status": nxt_st, "url": nxt_url, "location": nxt_loc})
            final_status = nxt_st
            final_url = nxt_url
            cur_redir = nxt_loc

        src_set = sorted(inlink_sources_by_target.get(in_path, set()))
        old_entry = traced.get(in_path) or {}
        if not src_set and old_entry.get("internal_link_sources"):
            src_set = list(old_entry["internal_link_sources"])

        traced[in_path] = {
            "input_url": u,
            "input_path": in_path,
            "first_status": st,
            "final_status": final_status,
            "final_url": final_url,
            "final_path": _norm_path(final_url),
            "hop_count": max(0, len(hops) - 1),
            "hops": hops,
            "in_discovered_internal_links": bool(src_set) or bool(old_entry.get("in_discovered_internal_links")),
            "internal_link_sources": src_set[:20],
        }
        updated_count += 1

    payload = {
        "crawled_html_count": len(pages),
        "discovered_links_count": len(inlink_sources_by_target),
        "traced_count": len(traced),
        "updated_at_utc": _now_iso(),
        "master_status_summary": {
            "200": sum(1 for v in traced.values() if v.get("first_status") == 200),
            "301->200": sum(1 for v in traced.values() if 300 <= int(v.get("first_status") or 0) < 400 and v.get("final_status") == 200),
            "404": sum(1 for v in traced.values() if v.get("first_status") == 404),
            "301->404": sum(1 for v in traced.values() if 300 <= int(v.get("first_status") or 0) < 400 and int(v.get("final_status") or 0) >= 400),
        },
        "traced": traced,
    }
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    trace_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"updated_count": updated_count, "traced_count": len(traced), "trace_path": str(trace_path)}


def reconcile_post_crawl(
    tenant_slug: str,
    domain: str,
    pages: List[Any],
    links: Optional[List[Any]] = None,
    redirects: Optional[List[Any]] = None,
    workspace_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Smart post-crawl reconciliation pipeline:
    1) Updates live XML sitemap snapshot
    2) Merges trace data into live_full_crawl_and_trace.json (when >= 50 URLs crawled)
    3) Synchronizes /tag/ removal/redirect statuses automatically
    4) Validates & rebuilds URL Migration Master if configured for this tenant
    """
    root = (workspace_root or Path.cwd()).resolve()
    t_dir = _tenant_data_dir(tenant_slug, root)
    report: Dict[str, Any] = {"synced_at_utc": _now_iso()}

    try:
        report["sitemap_sync"] = sync_tenant_live_sitemaps(tenant_slug, domain, workspace_root=root)
    except Exception as exc:
        report["sitemap_sync"] = {"status": "ERROR", "error": str(exc)}

    if len(pages) >= 50 and (t_dir / "data" / "live_full_crawl_and_trace.json").exists():
        try:
            report["trace_sync"] = export_live_crawl_trace_for_url_manager(
                tenant_slug, pages, links or [], redirects or [], workspace_root=root
            )
        except Exception as exc:
            report["trace_sync"] = {"status": "ERROR", "error": str(exc)}

    try:
        report["tags_sync"] = sync_tenant_tag_live_statuses(
            tenant_slug, crawl_pages=pages, force_recheck_all=False, workspace_root=root
        )
    except Exception as exc:
        report["tags_sync"] = {"status": "ERROR", "error": str(exc)}

    if (t_dir / "data" / "url_migration_master.json").is_file():
        try:
            from core.url_manager.migration_engine import build_tenant_url_migration

            mig = build_tenant_url_migration(tenant_slug, workspace_root=root)
            report["migration_sync"] = {
                "status": "REBUILT",
                "passed": bool((mig.get("validation_checks") or {}).get("passed", False)),
                "summary": mig.get("summary", {}),
            }
        except Exception as exc:
            report["migration_sync"] = {"status": "ERROR", "error": str(exc)}

    return report


def get_tenant_freshness(tenant_slug: str, workspace_root: Optional[Path] = None) -> Dict[str, Any]:
    """Returns freshness timestamps across SQLite crawl runs, /tag/ live sync, sitemaps, and URL migration."""
    root = (workspace_root or Path.cwd()).resolve()
    t_dir = _tenant_data_dir(tenant_slug, root)
    prod_dir = root / "tenants" / tenant_slug

    def _resolve_read(rel_path: str) -> Path:
        p = t_dir / rel_path
        if p.is_file():
            return p
        if resolve_env_value("SERPTECT_TENANTS_DIR") and (prod_dir / rel_path).is_file():
            return prod_dir / rel_path
        return p

    latest_run = None
    try:
        repo = CrawlRepository(workspace_root=root)
        latest_run = repo.get_latest_completed_run(tenant_slug)
        if not latest_run:
            runs = repo.list_runs(tenant_slug, limit=1)
            latest_run = runs[0] if runs else None
    except Exception:
        latest_run = None

    tag_meta = {}
    tag_meta_path = _resolve_read("data/tag_sync_meta.json")
    if tag_meta_path.is_file():
        try:
            tag_meta = json.loads(tag_meta_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    sm_meta = {}
    sm_path = _resolve_read("data/live_sitemaps_current.json")
    if sm_path.is_file():
        try:
            sm_raw = json.loads(sm_path.read_text(encoding="utf-8"))
            sm_meta = {
                "fetched_at_utc": sm_raw.get("fetched_at_utc"),
                "total_urls": sm_raw.get("total_urls"),
                "sitemap_index": sm_raw.get("sitemap_index"),
            }
        except Exception:
            pass

    mig_meta = {}
    mig_path = _resolve_read("data/url_migration_master.json")
    if mig_path.is_file():
        try:
            mig_raw = json.loads(mig_path.read_text(encoding="utf-8"))
            mig_meta = {
                "generated_at_utc": mig_raw.get("generated_at_utc"),
                "passed": (mig_raw.get("validation_checks") or {}).get("passed"),
                "live_crawled_200_missing_count": (mig_raw.get("validation_checks") or {}).get("live_crawled_200_missing_count"),
                "redirects_301_count": (mig_raw.get("summary") or {}).get("redirects_301_count"),
                "final_new_site_pages_count": (mig_raw.get("summary") or {}).get("final_new_site_pages_count"),
            }
        except Exception:
            pass

    return {
        "tenant_slug": tenant_slug,
        "latest_crawl_run": latest_run,
        "tag_live_sync": tag_meta,
        "live_sitemaps": sm_meta,
        "url_migration": mig_meta,
        "data_provenance": DataProvenance.FIELD_OBSERVED.value,
    }
