"""
SerpTect — Web UI Article Audit, Non-Blog Separation & Cannibalization API
Exposes skill-compliant audit decisions strictly separated into three scopes:
1. TRUE_BLOG: Genuine blog articles (KEEP/OPTIMIZE, MERGE & 301, REMOVE/410, PROTECT/REVIEW)
2. NON_BLOG_COMMERCIAL: Commercial agency/service/spare-parts/portfolio pages mistakenly published under dated post URLs
3. NON_ARTICLE_TECHNICAL: Relative-link crawler loops (301/404), broken wp-content image 404s, and dead/redirected URLs
"""

import csv
import os
from pathlib import Path
from typing import Optional, Dict, Any
from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse

router = APIRouter(prefix="/api/v1/projects/{tenant_slug}/article-audit", tags=["Article Audit & Pruning"])


def _get_tenant_reports_dir(tenant_slug: str) -> Path:
    if ".." in tenant_slug or "/" in tenant_slug or "\\" in tenant_slug:
        raise HTTPException(status_code=400, detail="Invalid tenant slug")
    env_t = os.environ.get("SERPTECT_TENANTS_DIR") or os.environ.get("SEO_FACTORY_TENANTS_DIR")
    if env_t:
        return Path(env_t) / tenant_slug / "reports"
    return Path.cwd() / "tenants" / tenant_slug / "reports"


def _find_audit_csv(reports_dir: Path) -> Optional[Path]:
    p1 = reports_dir / "comprehensive_article_audit_decisions.csv"
    if p1.exists():
        return p1
    p2 = reports_dir / "articles_audit_and_cannibalization_decisions.csv"
    if p2.exists():
        return p2
    return None


def _find_report_md(reports_dir: Path) -> Optional[Path]:
    p1 = reports_dir / "article_pruning_and_cannibalization_report.md"
    if p1.exists():
        return p1
    matches = list(reports_dir.glob("*[Aa]rticle*[Pp]runing*.md"))
    if matches:
        return matches[0]
    matches2 = list(reports_dir.glob("*[Aa]udit*.md"))
    if matches2:
        return matches2[0]
    return None


def _infer_scope(row: Dict[str, Any]) -> str:
    """Supports both new schema (with page_scope) and legacy CSVs gracefully."""
    scope = (row.get("page_scope") or "").strip()
    if scope:
        return scope
    cat = (row.get("category_type") or "").strip()
    if cat == "CRAWLER_BUG_LOOP":
        return "NON_ARTICLE_TECHNICAL"
    if cat in ("CANNIBALIZATION_SPLIT", "CANNIBALIZATION_MERGE", "PARTS_MERGE"):
        return "NON_BLOG_COMMERCIAL"
    return "TRUE_BLOG"


def _normalize_action_key(row: Dict[str, Any]) -> str:
    action = (row.get("action") or "").upper()
    cat = (row.get("category_type") or "").upper()
    atype = (row.get("action_type") or "").upper()

    if "FIX SOURCE" in action or atype == "TECHNICAL_FIX" or cat == "CRAWLER_BUG_LOOP":
        return "TECHNICAL_FIX"
    if "REPOSITION" in action or cat == "CANNIBALIZATION_SPLIT" or atype == "CANNIBALIZATION_SPLIT":
        return "CANNIBALIZATION_SPLIT"
    if "KEEP" in action or atype == "KEEP_OPTIMIZE":
        return "KEEP_OPTIMIZE"
    if "PROTECT" in action or "REVIEW" in action or atype == "PROTECT_REVIEW":
        return "PROTECT_REVIEW"
    if "410" in action or "REMOVE" in action or atype == "REMOVE_410":
        return "REMOVE_410"
    if "MERGE" in action or "301" in action or "MERGE" in atype:
        return "MERGE_301"
    return "KEEP_OPTIMIZE"


def _parse_optional_int(val) -> Optional[int]:
    if val is None or str(val).strip() == "":
        return None
    try:
        return int(float(val))
    except Exception:
        return None


@router.get("/summary")
def get_article_audit_summary(tenant_slug: str):
    """
    Returns consolidated KPI metrics cleanly separated into TRUE_BLOG,
    NON_BLOG_COMMERCIAL, and NON_ARTICLE_TECHNICAL scopes.
    """
    reports_dir = _get_tenant_reports_dir(tenant_slug)
    csv_path = _find_audit_csv(reports_dir)

    if not csv_path or not csv_path.exists():
        return {
            "status": "NOT_FOUND",
            "message": f"Article audit decisions not found for tenant: {tenant_slug}",
            "tenant_slug": tenant_slug,
            "total_urls": 0,
            "total_articles": 0,
            "true_blog_count": 0,
            "non_blog_commercial_count": 0,
            "non_article_technical_count": 0,
            "blog_keep_count": 0,
            "blog_merge_count": 0,
            "blog_remove_count": 0,
            "blog_protect_count": 0,
            "blog_keep_search_volume": 0,
            "non_blog_reposition_count": 0,
            "non_blog_merge_count": 0,
            "non_blog_protect_count": 0,
            "non_blog_portfolio_count": 0,
            "tech_trap_301_count": 0,
            "tech_trap_404_count": 0,
            "tech_asset_404_count": 0,
            "tech_dead_count": 0,
            "keep_optimize_count": 0,
            "protect_review_count": 0,
            "remove_410_count": 0,
            "merge_301_count": 0,
            "cannibalization_split_count": 0,
            "technical_fix_count": 0,
            "loop_bug_count": 0,
            "total_cannibalized_impressions": 0,
            "total_cannibalized_clicks": 0,
            "total_reposition_search_volume": 0,
            "data_provenance": "FIRST_PARTY_MEASURED",
        }

    counts = {
        "total_urls": 0,
        "true_blog_count": 0,
        "non_blog_commercial_count": 0,
        "non_article_technical_count": 0,
        "blog_keep_count": 0,
        "blog_merge_count": 0,
        "blog_remove_count": 0,
        "blog_protect_count": 0,
        "blog_keep_search_volume": 0,
        "non_blog_reposition_count": 0,
        "non_blog_merge_count": 0,
        "non_blog_protect_count": 0,
        "non_blog_portfolio_count": 0,
        "tech_trap_301_count": 0,
        "tech_trap_404_count": 0,
        "tech_asset_404_count": 0,
        "tech_dead_count": 0,
        "keep_optimize_count": 0,
        "protect_review_count": 0,
        "remove_410_count": 0,
        "merge_301_count": 0,
        "cannibalization_split_count": 0,
        "technical_fix_count": 0,
        "loop_bug_count": 0,
        "total_cannibalized_impressions": 0,
        "total_cannibalized_clicks": 0,
        "total_reposition_search_volume": 0,
    }

    with open(csv_path, mode="r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            counts["total_urls"] += 1
            scope = _infer_scope(row)
            act_key = _normalize_action_key(row)
            seg = (row.get("content_segment") or "").strip()
            impressions = _parse_optional_int(row.get("impressions")) or 0
            clicks = _parse_optional_int(row.get("clicks")) or 0
            sv = _parse_optional_int(row.get("search_volume")) or 0

            # Global action counts
            if act_key == "KEEP_OPTIMIZE":
                counts["keep_optimize_count"] += 1
            elif act_key == "CANNIBALIZATION_SPLIT":
                counts["cannibalization_split_count"] += 1
                counts["total_cannibalized_impressions"] += impressions
                counts["total_cannibalized_clicks"] += clicks
                counts["total_reposition_search_volume"] += sv
            elif act_key == "MERGE_301":
                counts["merge_301_count"] += 1
            elif act_key == "PROTECT_REVIEW":
                counts["protect_review_count"] += 1
            elif act_key == "REMOVE_410":
                counts["remove_410_count"] += 1
            elif act_key == "TECHNICAL_FIX":
                counts["technical_fix_count"] += 1

            # Per-scope breakdowns
            if scope == "TRUE_BLOG":
                counts["true_blog_count"] += 1
                if act_key == "KEEP_OPTIMIZE":
                    counts["blog_keep_count"] += 1
                    counts["blog_keep_search_volume"] += sv
                elif act_key == "MERGE_301":
                    counts["blog_merge_count"] += 1
                elif act_key == "REMOVE_410":
                    counts["blog_remove_count"] += 1
                elif act_key == "PROTECT_REVIEW":
                    counts["blog_protect_count"] += 1
            elif scope == "NON_BLOG_COMMERCIAL":
                counts["non_blog_commercial_count"] += 1
                if seg == "NON_BLOG_PORTFOLIO":
                    counts["non_blog_portfolio_count"] += 1
                if act_key == "CANNIBALIZATION_SPLIT":
                    counts["non_blog_reposition_count"] += 1
                elif act_key == "MERGE_301":
                    counts["non_blog_merge_count"] += 1
                elif act_key == "PROTECT_REVIEW":
                    counts["non_blog_protect_count"] += 1
            else:
                counts["non_article_technical_count"] += 1
                if seg == "TECHNICAL_CRAWL_TRAP_301":
                    counts["tech_trap_301_count"] += 1
                    counts["loop_bug_count"] += 1
                elif seg == "TECHNICAL_CRAWL_TRAP_404":
                    counts["tech_trap_404_count"] += 1
                    counts["loop_bug_count"] += 1
                elif seg == "TECHNICAL_ASSET_404":
                    counts["tech_asset_404_count"] += 1
                    counts["loop_bug_count"] += 1
                else:
                    counts["tech_dead_count"] += 1

    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "total_articles": counts["true_blog_count"],
        **counts,
        "data_provenance": "FIRST_PARTY_MEASURED",
        "volume_data_provenance": "THIRD_PARTY_ESTIMATE",
    }


@router.get("/items")
def get_article_audit_items(
    tenant_slug: str,
    scope_filter: Optional[str] = Query("ALL", description="TRUE_BLOG, NON_BLOG_COMMERCIAL, NON_ARTICLE_TECHNICAL, ALL"),
    action_filter: Optional[str] = Query("ALL", description="ALL, KEEP_OPTIMIZE, CANNIBALIZATION_SPLIT, MERGE_301, PROTECT_REVIEW, REMOVE_410, TECHNICAL_FIX, BUG_LOOP"),
    search: Optional[str] = Query(None, description="Search keyword in title, URL, topic query, or target"),
    limit: int = Query(500, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """
    Returns audited decisions filtered by page scope (TRUE_BLOG vs NON_BLOG_COMMERCIAL vs NON_ARTICLE_TECHNICAL),
    strategic action, and free-text search, along with dynamic per-scope action counts.
    """
    reports_dir = _get_tenant_reports_dir(tenant_slug)
    csv_path = _find_audit_csv(reports_dir)

    if not csv_path or not csv_path.exists():
        return {
            "status": "NOT_FOUND",
            "items": [],
            "total_filtered": 0,
            "scope_action_counts": {},
            "tenant_slug": tenant_slug,
        }

    scope_action_counts = {
        "ALL": 0,
        "KEEP_OPTIMIZE": 0,
        "CANNIBALIZATION_SPLIT": 0,
        "MERGE_301": 0,
        "PROTECT_REVIEW": 0,
        "REMOVE_410": 0,
        "TECHNICAL_FIX": 0,
    }

    items = []
    with open(csv_path, mode="r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, 1):
            row_scope = _infer_scope(row)
            act_key = _normalize_action_key(row)

            # Scope filter first
            if scope_filter and scope_filter != "ALL" and row_scope != scope_filter:
                continue

            # Count actions within the active scope (before action_filter)
            scope_action_counts["ALL"] += 1
            if act_key in scope_action_counts:
                scope_action_counts[act_key] += 1

            # Apply action filter
            if action_filter and action_filter != "ALL":
                if action_filter == "BUG_LOOP":
                    if act_key != "TECHNICAL_FIX":
                        continue
                elif act_key != action_filter:
                    continue

            row_title = row.get("title", "")
            row_url = row.get("url", "")
            row_target = row.get("proposed_target", "")
            row_reason = row.get("reason", "")
            row_topic = row.get("topic_query", "")
            row_queries = row.get("top_queries", "")
            row_seg = row.get("content_segment", "")
            row_serp = row.get("serp_evidence", "")

            if search:
                s_lower = search.strip().lower()
                haystack = f"{row_title} {row_url} {row_target} {row_reason} {row_topic} {row_queries} {row_seg} {row_serp}".lower()
                if s_lower not in haystack:
                    continue

            items.append(
                {
                    "index": idx,
                    "url": row_url,
                    "title": row_title,
                    "status_code": _parse_optional_int(row.get("status_code")),
                    "word_count": _parse_optional_int(row.get("word_count")),
                    "page_scope": row_scope,
                    "content_segment": row_seg,
                    "action": row.get("action", ""),
                    "action_key": act_key,
                    "category_type": row.get("category_type", ""),
                    "topic_query": row_topic,
                    "search_volume": _parse_optional_int(row.get("search_volume")),
                    "volume_provenance": row.get("volume_provenance", ""),
                    "serp_evidence": row_serp,
                    "proposed_target": row_target,
                    "impressions": _parse_optional_int(row.get("impressions")) or 0,
                    "clicks": _parse_optional_int(row.get("clicks")) or 0,
                    "avg_pos": float(row["avg_pos"]) if row.get("avg_pos") not in (None, "") else None,
                    "top_queries": row_queries,
                    "cannibalization_status": row.get("cannibalization_status", ""),
                    "protection_checks": row.get("protection_checks", ""),
                    "not_checked": row.get("not_checked", ""),
                    "reason": row_reason,
                }
            )

    total_filtered = len(items)
    paginated_items = items[offset : offset + limit]

    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "scope_filter": scope_filter,
        "action_filter": action_filter,
        "total_filtered": total_filtered,
        "scope_action_counts": scope_action_counts,
        "offset": offset,
        "limit": limit,
        "items": paginated_items,
        "data_provenance": "FIRST_PARTY_MEASURED",
        "volume_data_provenance": "THIRD_PARTY_ESTIMATE",
    }


@router.get("/export-csv")
def export_article_audit_csv(tenant_slug: str):
    """Downloads the master decisions CSV file for the tenant."""
    reports_dir = _get_tenant_reports_dir(tenant_slug)
    csv_path = _find_audit_csv(reports_dir)

    if not csv_path or not csv_path.exists():
        raise HTTPException(status_code=404, detail="Audit CSV not found for tenant")

    return FileResponse(
        path=str(csv_path),
        filename=f"{tenant_slug}_article_audit_decisions.csv",
        media_type="text/csv",
    )


@router.get("/report-md")
def get_article_audit_report_markdown(tenant_slug: str):
    """Returns the markdown content of the strategic audit report."""
    reports_dir = _get_tenant_reports_dir(tenant_slug)
    md_path = _find_report_md(reports_dir)

    if not md_path or not md_path.exists():
        raise HTTPException(status_code=404, detail="Audit Markdown report not found for tenant")

    with open(md_path, mode="r", encoding="utf-8") as f:
        content = f.read()

    return PlainTextResponse(content=content, media_type="text/markdown; charset=utf-8")
