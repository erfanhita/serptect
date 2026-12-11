"""
SerpTect — Tag Audit & Live Status Application Service
Loads tenant tag audit plans, merges live crawled /tag/ pages, optionally triggers
live status refresh, and computes KPI summaries.
"""

import json
import math
import os
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.application.audit_use_cases import AuditUseCases


def _clean_str(v: Any, default: str = "") -> str:
    if v is None:
        return default
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return default
    return str(v)


def _clean_float(v: Any, default: float = 0.0) -> float:
    if v is None:
        return default
    try:
        val = float(v)
        return default if (math.isnan(val) or math.isinf(val)) else val
    except (ValueError, TypeError):
        return default


def _clean_int(v: Any, default: int = 0) -> int:
    if v is None:
        return default
    try:
        val = float(v)
        return default if (math.isnan(val) or math.isinf(val)) else int(val)
    except (ValueError, TypeError):
        return default


def _build_audit_fields(audit: Dict[str, Any], page: Optional[Dict[str, Any]], last_verified_at: str) -> Dict[str, Any]:
    live_code = audit.get("live_status_code") or (page.get("status_code") if page else None)
    redir_loc = audit.get("redirect_location") or (page.get("redirect_url") if page else None)
    return {
        "recommended_action": _clean_str(audit.get("recommended_action"), "PENDING_AUDIT"),
        "redirect_condition_rule": _clean_str(audit.get("redirect_condition_rule"), ""),
        "condition_type": _clean_str(audit.get("condition_type"), ""),
        "is_indexed": bool(audit.get("is_indexed", False)),
        "coverage_state": _clean_str(audit.get("coverage_state"), "Pending Audit"),
        "indexing_state": _clean_str(audit.get("indexing_state"), "-"),
        "verdict": _clean_str(audit.get("verdict"), "-"),
        "last_crawl_time": _clean_str(audit.get("last_crawl_time"), ""),
        "gsc_clicks": _clean_int(audit.get("gsc_clicks"), 0),
        "gsc_impressions": _clean_int(audit.get("gsc_impressions"), 0),
        "gsc_ctr": _clean_float(audit.get("gsc_ctr"), 0.0),
        "gsc_avg_position": _clean_float(audit.get("gsc_avg_position"), 0.0),
        "gsc_query_count": _clean_int(audit.get("gsc_query_count"), 0),
        "top_queries": _clean_str(audit.get("top_queries"), ""),
        "target_url": _clean_str(audit.get("target_url"), ""),
        "target_title": _clean_str(audit.get("target_title"), ""),
        "match_score": _clean_float(audit.get("match_score"), 0.0),
        "match_rationale": _clean_str(audit.get("match_rationale"), ""),
        "gsc_clicks_3m": _clean_int(audit.get("gsc_clicks_3m"), 0),
        "gsc_impressions_3m": _clean_int(audit.get("gsc_impressions_3m"), 0),
        "gsc_query_count_3m": _clean_int(audit.get("gsc_query_count_3m"), 0),
        "top_queries_3m": _clean_str(audit.get("top_queries_3m"), "-"),
        "activity_tier_3m": _clean_str(audit.get("activity_tier_3m"), "INACTIVE_DEAD"),
        "live_status_code": _clean_int(live_code, 200),
        "live_removal_status": _clean_str(audit.get("live_removal_status"), "UNKNOWN"),
        "redirect_location": _clean_str(redir_loc, ""),
        "status_badge_fa": _clean_str(audit.get("status_badge_fa"), ""),
        "last_verified_at_utc": _clean_str(audit.get("last_verified_at_utc"), last_verified_at),
    }


class TagAuditService:
    """Application service for /tag/ archive audits and live HTTP/GSC enrichment."""

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = workspace_root

    def get_tag_urls(self, tenant_slug: str, auto_sync: bool = True) -> Dict[str, Any]:
        repo_root = Path(self.workspace_root) if self.workspace_root else Path(os.environ.get("SERPTECT_HOME") or os.environ.get("SEO_FACTORY_HOME") or Path(__file__).resolve().parents[2]).resolve()
        env_tenants = os.environ.get("SERPTECT_TENANTS_DIR") or os.environ.get("SEO_FACTORY_TENANTS_DIR")
        tenant_base = Path(env_tenants) / tenant_slug if env_tenants else repo_root / "tenants" / tenant_slug
        prod_base = repo_root / "tenants" / tenant_slug

        plan_candidate = tenant_base / "reports" / "tag_audit_and_redirect_plan.json"
        if not plan_candidate.exists() and env_tenants and (prod_base / "reports" / "tag_audit_and_redirect_plan.json").exists():
            plan_candidate = prod_base / "reports" / "tag_audit_and_redirect_plan.json"
        plan_path = str(plan_candidate)

        sync_meta_path = tenant_base / "data" / "tag_sync_meta.json"
        if not sync_meta_path.exists() and env_tenants and (prod_base / "data" / "tag_sync_meta.json").exists():
            sync_meta_path = prod_base / "data" / "tag_sync_meta.json"

        auto_synced = False
        if auto_sync and (os.environ.get("SERPTECT_ENV") or os.environ.get("SEO_FACTORY_ENV")) != "test" and os.path.exists(plan_path):
            should_sync = not sync_meta_path.is_file()
            if not should_sync:
                try:
                    should_sync = (time.time() - sync_meta_path.stat().st_mtime) > 600
                except Exception:
                    should_sync = True
            if should_sync:
                try:
                    from core.crawler.live_sync import sync_tenant_tag_live_statuses

                    sync_tenant_tag_live_statuses(tenant_slug, force_recheck_all=False, workspace_root=repo_root)
                    auto_synced = True
                except Exception:
                    pass

        last_verified_at = ""
        if sync_meta_path.is_file():
            try:
                sm = json.loads(sync_meta_path.read_text(encoding="utf-8"))
                last_verified_at = _clean_str(sm.get("last_synced_at_utc"), "")
            except Exception:
                pass

        a_uc = AuditUseCases(workspace_root=self.workspace_root)
        pages = a_uc.get_crawled_pages(tenant_slug, limit=100000, offset=0).get("pages", [])

        audit_lookup: Dict[str, Dict[str, Any]] = {}
        plan_items: List[Dict[str, Any]] = []
        has_audit = os.path.exists(plan_path)
        if has_audit:
            try:
                with open(plan_path, "r", encoding="utf-8") as f:
                    plan_items = json.load(f)
                for item in plan_items:
                    u = item.get("url", "").strip()
                    norm_u = urllib.parse.unquote(u).rstrip("/") + "/"
                    audit_lookup[u] = item
                    audit_lookup[norm_u] = item
            except Exception:
                pass

        tag_items: List[Dict[str, Any]] = []
        seen_urls = set()

        for p in pages:
            url = p.get("url") or ""
            if "/tag/" not in url.lower():
                continue
            norm_url = urllib.parse.unquote(url).rstrip("/") + "/"
            seen_urls.add(url)
            seen_urls.add(norm_url)
            sd = p.get("structured_data") or {}
            slug = url.rstrip("/").split("/tag/")[-1] if "/tag/" in url else ""
            audit = audit_lookup.get(url) or audit_lookup.get(norm_url) or {}

            item = {
                "url": url,
                "slug": slug,
                "clean_slug": urllib.parse.unquote(slug),
                "is_paginated": "/page/" in url.lower(),
                "status_code": p.get("status_code"),
                "indexability": sd.get("indexability", ""),
                "title": (p.get("title") or "").strip(),
                "canonical": (p.get("canonical") or "").strip(),
                "word_count": int(sd.get("word_count") or 0),
                "inlinks": int(sd.get("inlinks_count") or 0),
                "unique_inlinks": int(sd.get("unique_inlinks") or 0),
                "crawl_depth": sd.get("crawl_depth"),
            }
            item.update(_build_audit_fields(audit, p, last_verified_at))
            tag_items.append(item)

        for audit in plan_items:
            u = audit.get("url", "").strip()
            norm_u = urllib.parse.unquote(u).rstrip("/") + "/"
            if u in seen_urls or norm_u in seen_urls:
                continue
            slug = u.rstrip("/").split("/tag/")[-1] if "/tag/" in u else audit.get("tag_slug", "")
            seen_urls.add(u)
            seen_urls.add(norm_u)
            item = {
                "url": u,
                "slug": slug,
                "clean_slug": urllib.parse.unquote(slug),
                "is_paginated": "/page/" in u.lower(),
                "status_code": _clean_int(audit.get("live_status_code"), 200),
                "indexability": "Indexable" if audit.get("is_indexed") else "Non-Indexable",
                "title": _clean_str(audit.get("tag_slug"), ""),
                "canonical": u,
                "word_count": 0,
                "inlinks": _clean_int(audit.get("inlinks_count"), 0),
                "unique_inlinks": 0,
                "crawl_depth": None,
            }
            item.update(_build_audit_fields(audit, None, last_verified_at))
            tag_items.append(item)

        tag_items.sort(
            key=lambda item: (
                0 if item["live_removal_status"] in ("STILL_EXISTS_NEEDS_DELETE", "DELETED_NEEDS_301") else (
                    1 if item["recommended_action"] == "301_REDIRECT" else 2
                ),
                -item["gsc_impressions"],
                -item["inlinks"],
                item["url"],
            )
        )

        paginated_count = sum(1 for t in tag_items if t["is_paginated"])
        return {
            "status": "SUCCESS",
            "tenant_slug": tenant_slug,
            "data_provenance": "FIRST_PARTY_MEASURED" if has_audit else "FIELD_OBSERVED",
            "has_audit_data": has_audit,
            "auto_synced": auto_synced,
            "last_verified_at_utc": last_verified_at,
            "total_tags": len(tag_items),
            "base_tags_count": len(tag_items) - paginated_count,
            "paginated_tags_count": paginated_count,
            "redirect_301_count": sum(1 for t in tag_items if t["recommended_action"] == "301_REDIRECT"),
            "remove_410_count": sum(1 for t in tag_items if t["recommended_action"] == "REMOVE_410"),
            "deleted_tags_count": sum(1 for t in tag_items if t.get("live_removal_status") == "DELETED_SUCCESS"),
            "pending_delete_count": sum(1 for t in tag_items if t.get("live_removal_status") == "STILL_EXISTS_NEEDS_DELETE"),
            "deleted_needs_301_count": sum(1 for t in tag_items if t.get("live_removal_status") == "DELETED_NEEDS_301"),
            "redirected_301_count": sum(1 for t in tag_items if t.get("live_removal_status") == "REDIRECTED_301"),
            "waiting_redirect_count": sum(1 for t in tag_items if t.get("live_removal_status") == "WAITING_REDIRECT"),
            "indexed_tags_count": sum(1 for t in tag_items if t["is_indexed"]),
            "total_saved_clicks": sum(t["gsc_clicks"] for t in tag_items),
            "total_saved_impressions": sum(t["gsc_impressions"] for t in tag_items),
            "total_queries_ranked": sum(t["gsc_query_count"] for t in tag_items),
            "tags": tag_items,
        }
