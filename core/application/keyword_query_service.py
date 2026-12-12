"""
SerpTect — Keyword Query, Mapping & Selected Services Application Service
Encapsulates Master Keyword Bank enrichment, 3-section site architecture filtering,
page-centric mapping retrieval, page review persistence, and 21-field architecture assembly.
"""

import csv
import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.db.repository import (
    AuditRepository,
    KeywordMappingRepository,
    KeywordsBankRepository,
)
from core.management import KeywordMapper
from core.operator.feedback_log import FeedbackEntry, FeedbackTracker


def classify_page_section(page: Dict[str, Any]) -> str:
    """Classifies a target page into the 3 high-level site architecture sections: REPAIRS, BRANDS, or BLOG."""
    if page.get("page_type_group") == "BLOG_ARTICLE" or (page.get("axis_type") or "").upper() == "BLOG":
        return "BLOG"
    axis = (page.get("axis_type") or "").upper()
    subtype = (page.get("page_subtype") or "").upper()
    pid = (page.get("page_id") or "").upper()
    if axis == "BRAND_HUB" or subtype == "CLIENT_PRIORITY_BRAND_HUB" or pid.startswith("BRD-"):
        return "BRANDS"
    return "REPAIRS"


def classify_architecture_bucket(page: Dict[str, Any]) -> str:
    """Classifies a page into a project-agnostic architectural role (SERVICE, PRODUCT, CORE, BRANDS, or BLOG)."""
    sec = classify_page_section(page)
    if sec in ("BLOG", "BRANDS"):
        return sec
    axis = (page.get("axis_type") or "").upper()
    subtype = (page.get("page_subtype") or "").upper()
    if axis in ("PRODUCT", "PARTS", "PORTFOLIO") or subtype == "PRODUCT_SHOWCASE":
        return "PRODUCTS"
    if axis in ("SERVICE", "APPLIANCE", "CATEGORY_BRAND", "CATEGORY"):
        return "SERVICES"
    return "CORE"


class KeywordQueryService:
    """Application service backing the Keyword Research, Page-Centric Mapping, and Architecture endpoints."""

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = workspace_root

    def _tenant_dir(self, tenant_slug: str) -> Path:
        root = self.workspace_root or Path.cwd()
        return root / "tenants" / tenant_slug

    def _resolve_tenant_file(self, tenant_slug: str, filename: str) -> Path:
        base_dir = self._tenant_dir(tenant_slug)
        candidate = base_dir / "reports" / filename
        if not candidate.exists():
            candidate = base_dir / "data" / filename
        return candidate

    def _load_pages_index(self, tenant_slug: str) -> Dict[str, Dict[str, Any]]:
        json_path = self._resolve_tenant_file(tenant_slug, "page_centric_mapping.json")
        if not json_path.exists():
            return {}
        try:
            with open(json_path, mode="r", encoding="utf-8") as f:
                return {p.get("page_id"): p for p in json.load(f) if p.get("page_id")}
        except Exception:
            return {}

    def get_keyword_bank(
        self,
        tenant_slug: str,
        min_volume: int = 0,
        intent: Optional[str] = None,
        allocation_status: Optional[str] = None,
        page_type: Optional[str] = None,
        section: Optional[str] = "ALL",
        client_priority: Optional[str] = "ALL",
        cluster: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 500,
    ) -> Dict[str, Any]:
        kb_repo = KeywordsBankRepository(workspace_root=self.workspace_root, tenant_slug=tenant_slug)
        db_keywords = kb_repo.get_keywords(tenant_slug=tenant_slug, min_volume=min_volume, intent=intent, limit=3000)
        pages_idx = self._load_pages_index(tenant_slug)

        enriched_all: List[Dict[str, Any]] = []
        for r in db_keywords:
            kw = r.get("keyword", "")
            if search and search.lower() not in kw.lower():
                continue

            notes_str = r.get("notes") or ""
            target_info: Dict[str, Any] = {}
            if notes_str.startswith("{") and notes_str.endswith("}"):
                try:
                    target_info = json.loads(notes_str)
                except Exception:
                    pass

            pid = target_info.get("target_page_id") or target_info.get("page_id") or None
            page_rec = pages_idx.get(pid) if pid else None

            r["target_page_id"] = pid
            r["target_url"] = target_info.get("target_url") or r.get("gsc_page")
            r["page_type"] = target_info.get("page_type") or "UNMAPPED"
            r["allocation_status"] = target_info.get("allocation_status") or (
                "MAPPED" if r.get("research_status") == "QUALIFIED" else "UNMAPPED"
            )
            r["keyword_role"] = target_info.get("keyword_role") or r.get("keyword_role") or "PRIMARY"

            if page_rec:
                r["site_section"] = classify_page_section(page_rec)
                r["architecture_bucket"] = classify_architecture_bucket(page_rec)
                r["axis_type"] = page_rec.get("axis_type") or (
                    "BLOG" if r["site_section"] == "BLOG" else "OTHER_EXISTING"
                )
                r["client_priority"] = page_rec.get("client_priority") or "OTHER"
                r["client_priority_fa"] = page_rec.get("client_priority_fa") or (
                    "Articles" if r["site_section"] == "BLOG" else "Other Existing"
                )
                r["brand"] = page_rec.get("brand") or target_info.get("brand") or ""
                r["target_page_name"] = page_rec.get("page_name") or ""
            else:
                if r["page_type"] == "BLOG_ARTICLE":
                    r["site_section"] = "BLOG"
                    r["architecture_bucket"] = "BLOG"
                elif r["page_type"] == "COMMERCIAL_LANDING":
                    r["site_section"] = "BRANDS" if (pid and str(pid).upper().startswith("BRD-")) else "REPAIRS"
                    r["architecture_bucket"] = "BRANDS" if r["site_section"] == "BRANDS" else "CORE"
                else:
                    r["site_section"] = "UNMAPPED"
                    r["architecture_bucket"] = "UNMAPPED"
                r["axis_type"] = "UNMAPPED"
                r["client_priority"] = target_info.get("client_priority") or "OTHER"
                r["client_priority_fa"] = {
                    "P1": "Priority 1",
                    "P2": "Priority 2",
                    "P3": "Priority 3",
                }.get(r["client_priority"], "Other")
                r["brand"] = target_info.get("brand") or ""
                r["target_page_name"] = ""

            if allocation_status and allocation_status.upper() != "ALL":
                if allocation_status.upper() != r["allocation_status"].upper():
                    continue
            if page_type and page_type.upper() != "ALL":
                if page_type.upper() not in r["page_type"].upper():
                    continue
            if cluster and cluster.upper() != "ALL":
                if cluster.lower() not in (r.get("target_cluster") or "").lower():
                    continue

            enriched_all.append(r)

        section_counts = {
            "ALL": len(enriched_all),
            "REPAIRS": sum(1 for x in enriched_all if x["site_section"] == "REPAIRS"),
            "SERVICES_CORE": sum(
                1 for x in enriched_all if x["site_section"] == "REPAIRS" and x.get("architecture_bucket") != "PRODUCTS"
            ),
            "PRODUCTS": sum(1 for x in enriched_all if x.get("architecture_bucket") == "PRODUCTS"),
            "BRANDS": sum(1 for x in enriched_all if x["site_section"] == "BRANDS"),
            "BLOG": sum(1 for x in enriched_all if x["site_section"] == "BLOG"),
            "UNMAPPED": sum(1 for x in enriched_all if x["site_section"] == "UNMAPPED"),
        }

        results = enriched_all
        sec_clean = (section or "ALL").upper().strip()
        if sec_clean == "PRODUCTS":
            results = [x for x in results if x.get("architecture_bucket") == "PRODUCTS"]
        elif sec_clean == "SERVICES_CORE":
            results = [x for x in results if x["site_section"] == "REPAIRS" and x.get("architecture_bucket") != "PRODUCTS"]
        elif sec_clean not in ("ALL", ""):
            results = [x for x in results if x["site_section"] == sec_clean]

        prio_clean = (client_priority or "ALL").upper().strip()
        if prio_clean not in ("ALL", ""):
            results = [x for x in results if (x.get("client_priority") or "OTHER").upper() == prio_clean]

        prio_rank = {"P1": 1, "P2": 2, "P3": 3, "BLOG": 4, "OTHER": 5}
        results.sort(
            key=lambda x: (
                -prio_rank.get((x.get("client_priority") or "OTHER").upper(), 9),
                int(x.get("search_volume") or 0),
                int(x.get("gsc_clicks") or 0),
            ),
            reverse=True,
        )
        sliced = results[:limit]

        return {
            "status": "SUCCESS",
            "tenant_slug": tenant_slug,
            "total_matching": len(results),
            "total_mapped": sum(1 for x in results if x.get("allocation_status") == "MAPPED"),
            "total_unmapped": sum(1 for x in results if x.get("allocation_status") == "UNMAPPED"),
            "section_counts": section_counts,
            "limit": limit,
            "keywords": sliced,
        }

    def get_keyword_clusters(self, tenant_slug: str) -> Dict[str, Any]:
        clusters_csv = self._tenant_dir(tenant_slug) / "data" / "Keyword_Clusters.csv"
        clusters = []
        if clusters_csv.exists():
            with open(clusters_csv, mode="r", encoding="utf-8-sig") as f:
                clusters = list(csv.DictReader(f))
        return {
            "status": "SUCCESS",
            "tenant_slug": tenant_slug,
            "data_provenance": "FIRST_PARTY_MEASURED",
            "total_clusters": len(clusters),
            "clusters": clusters,
        }

    def _load_or_build_pages(self, tenant_slug: str) -> List[Dict[str, Any]]:
        json_path = self._resolve_tenant_file(tenant_slug, "page_centric_mapping.json")
        pages: List[Dict[str, Any]] = []
        if json_path.exists():
            try:
                with open(json_path, mode="r", encoding="utf-8") as f:
                    pages = json.load(f)
            except Exception:
                pages = []

        if not pages:
            km_repo = KeywordMappingRepository(workspace_root=self.workspace_root, tenant_slug=tenant_slug)
            for m in km_repo.list_mappings(tenant_slug=tenant_slug):
                notes_str = m.get("notes") or ""
                rec: Dict[str, Any] = {}
                if notes_str.startswith("{") and notes_str.endswith("}"):
                    try:
                        rec = json.loads(notes_str)
                    except Exception:
                        pass
                pages.append({
                    "page_id": rec.get("page_id") or m.get("mapping_id"),
                    "page_name": rec.get("page_name") or m.get("primary_keyword"),
                    "page_type_group": rec.get("page_type_group") or "COMMERCIAL_LANDING",
                    "page_subtype": rec.get("page_subtype") or "SERVICE_LANDING",
                    "page_type_description": "Target architecture page",
                    "parent_page": rec.get("parent_page", "/"),
                    "child_pages": rec.get("child_pages", "NONE"),
                    "level": rec.get("level", 1),
                    "primary_keyword": m.get("primary_keyword"),
                    "secondary_keywords": m.get("secondary_keywords") or [],
                    "proposed_url": m.get("target_url"),
                    "existing_url": m.get("current_ranking_url"),
                    "target_url_badge": rec.get("target_url_badge") or m.get("target_url"),
                    "target_url": m.get("target_url"),
                    "page_action": rec.get("page_action") or m.get("status", "CREATE"),
                    "status": m.get("status", "SUGGESTED"),
                    "search_intent": m.get("search_intent", "TRANSACTIONAL"),
                    "brand": rec.get("brand", tenant_slug),
                    "location": rec.get("location", "Global"),
                    "attributes": rec.get("attributes", "SERVICE_LANDING"),
                    "serp_evidence": rec.get("serp_evidence", "SERP ranking data"),
                    "conversion_potential": rec.get("conversion_potential", "HIGH (Hypothesis)"),
                    "ctr_opportunity": rec.get("ctr_opportunity", "NORMAL"),
                    "future_value": rec.get("future_value", "MULTI_LEVEL_SCALABLE"),
                    "decision_reason": rec.get("decision_reason") or m.get("notes", ""),
                    "priority": rec.get("priority", "MEDIUM"),
                    "confidence": rec.get("confidence", 0.85),
                    "total_keywords_count": rec.get("total_assigned_keywords_count", 1),
                    "total_search_volume": m.get("search_volume", 0),
                    "total_gsc_clicks": m.get("gsc_clicks", 0),
                    "total_gsc_impressions": m.get("gsc_impressions", 0),
                    "pillar": rec.get("pillar") or "Core Services",
                    "assigned_keywords": rec.get("assigned_keywords", [{
                        "keyword": m.get("primary_keyword"),
                        "role": "PRIMARY",
                        "search_intent": m.get("search_intent"),
                        "search_volume": m.get("search_volume", 0),
                        "gsc_clicks": m.get("gsc_clicks", 0),
                        "gsc_impressions": m.get("gsc_impressions", 0),
                        "gsc_ctr": m.get("gsc_ctr", 0.0),
                        "gsc_position": m.get("gsc_position", 0.0),
                        "serp_evidence": m.get("evidence", ""),
                        "decision_reason": "Dedicated target page",
                    }]),
                })

        for p in pages:
            p["site_section"] = classify_page_section(p)
            p["architecture_bucket"] = classify_architecture_bucket(p)
            ch = p.get("child_pages")
            if isinstance(ch, str) and ch and ch.upper() != "NONE":
                p["child_pages_count"] = len([c for c in ch.split(",") if c.strip()])
            elif isinstance(ch, list):
                p["child_pages_count"] = len(ch)
            else:
                p["child_pages_count"] = 0
        return pages

    @staticmethod
    def _build_pages_summary(pages: List[Dict[str, Any]]) -> Dict[str, Any]:
        repairs_pages = [p for p in pages if p.get("site_section") == "REPAIRS"]
        brands_pages = [p for p in pages if p.get("site_section") == "BRANDS"]
        blog_pages = [p for p in pages if p.get("site_section") == "BLOG"]
        products_pages = [p for p in repairs_pages if classify_architecture_bucket(p) == "PRODUCTS"]
        non_product_repairs = [p for p in repairs_pages if classify_architecture_bucket(p) != "PRODUCTS"]
        services_only_pages = [p for p in non_product_repairs if classify_architecture_bucket(p) == "SERVICES"]
        core_only_pages = [p for p in non_product_repairs if classify_architecture_bucket(p) == "CORE"]
        repairs_appliances = sum(1 for p in repairs_pages if p.get("axis_type") == "APPLIANCE")
        repairs_cat_brand = sum(1 for p in repairs_pages if p.get("axis_type") == "CATEGORY_BRAND")
        has_brand_hubs = len(brands_pages) > 0
        has_appliance_taxonomy = (repairs_appliances > 0) or (repairs_cat_brand > 0)
        has_products = len(products_pages) > 0
        taxonomy_mode = (
            "APPLIANCE_BRAND"
            if (has_brand_hubs or has_appliance_taxonomy)
            else ("SERVICE_PRODUCT_CORE" if has_products else "COMMERCIAL_BLOG")
        )

        return {
            "total_pages": len(pages),
            "taxonomy_mode": taxonomy_mode,
            "has_brand_hubs": has_brand_hubs,
            "has_appliance_taxonomy": has_appliance_taxonomy,
            "has_products": has_products,
            "commercial_landings": sum(1 for p in pages if p.get("page_type_group") == "COMMERCIAL_LANDING"),
            "commercial_create": sum(1 for p in pages if p.get("page_type_group") == "COMMERCIAL_LANDING" and p.get("page_action") == "CREATE"),
            "commercial_optimize": sum(1 for p in pages if p.get("page_type_group") == "COMMERCIAL_LANDING" and p.get("page_action") == "OPTIMIZE"),
            "repairs_total": len(repairs_pages),
            "repairs_appliances": repairs_appliances,
            "repairs_cat_brand": repairs_cat_brand,
            "repairs_other": sum(1 for p in repairs_pages if p.get("axis_type") not in ("APPLIANCE", "CATEGORY_BRAND")),
            "repairs_create": sum(1 for p in repairs_pages if p.get("page_action") == "CREATE"),
            "repairs_optimize": sum(1 for p in repairs_pages if p.get("page_action") == "OPTIMIZE"),
            "primary_non_products_total": len(non_product_repairs),
            "primary_non_products_create": sum(1 for p in non_product_repairs if p.get("page_action") == "CREATE"),
            "primary_non_products_optimize": sum(1 for p in non_product_repairs if p.get("page_action") == "OPTIMIZE"),
            "services_only_total": len(services_only_pages),
            "core_only_total": len(core_only_pages),
            "products_total": len(products_pages),
            "products_create": sum(1 for p in products_pages if p.get("page_action") == "CREATE"),
            "products_optimize": sum(1 for p in products_pages if p.get("page_action") == "OPTIMIZE"),
            "brands_total": len(brands_pages),
            "brands_p1": sum(1 for p in brands_pages if p.get("client_priority") == "P1"),
            "brands_p2": sum(1 for p in brands_pages if p.get("client_priority") == "P2"),
            "brands_p3": sum(1 for p in brands_pages if p.get("client_priority") == "P3"),
            "brands_create": sum(1 for p in brands_pages if p.get("page_action") == "CREATE"),
            "brands_optimize": sum(1 for p in brands_pages if p.get("page_action") == "OPTIMIZE"),
            "blog_articles": sum(1 for p in pages if p.get("page_type_group") == "BLOG_ARTICLE"),
            "blog_keep": sum(1 for p in blog_pages if p.get("page_subtype") == "BLOG_KEEP" or p.get("page_action") == "OPTIMIZE"),
            "blog_new_converting": sum(1 for p in blog_pages if p.get("page_subtype") == "BLOG_NEW_CONVERTING" or p.get("page_action") == "CREATE"),
            "blog_redirects": sum(1 for p in blog_pages if p.get("page_subtype") == "BLOG_REDIRECT" or p.get("page_action") == "301 REDIRECT"),
            "blog_rewrites": sum(1 for p in blog_pages if p.get("page_subtype") == "BLOG_REWRITE" or "REWRITE" in (p.get("page_action") or "")),
            "blog_removes": sum(1 for p in blog_pages if p.get("page_subtype") == "BLOG_REMOVE" or "REMOVE" in (p.get("page_action") or "")),
            "utility_tags": sum(1 for p in pages if p.get("page_type_group") == "UTILITY_TAG"),
            "total_alternatives": sum(len(p.get("assigned_keywords", [])) - 1 for p in pages if len(p.get("assigned_keywords", [])) > 1),
            "pillars": sorted(list(set(p.get("pillar") for p in pages if p.get("pillar")))),
            "actions": {
                "CREATE": sum(1 for p in pages if p.get("page_action") == "CREATE"),
                "OPTIMIZE": sum(1 for p in pages if p.get("page_action") == "OPTIMIZE"),
                "301 REDIRECT": sum(1 for p in pages if p.get("page_action") == "301 REDIRECT"),
                "REWRITE / OPTIMIZE": sum(1 for p in pages if p.get("page_action") == "REWRITE / OPTIMIZE"),
                "REMOVE / 410": sum(1 for p in pages if p.get("page_action") == "REMOVE / 410"),
                "NOINDEX": sum(1 for p in pages if p.get("page_action") == "NOINDEX"),
            },
            "statuses": {
                "SUGGESTED": sum(1 for p in pages if p.get("status") == "SUGGESTED"),
                "APPROVED": sum(1 for p in pages if p.get("status") == "APPROVED"),
                "REJECTED": sum(1 for p in pages if p.get("status") == "REJECTED"),
            },
        }

    @staticmethod
    def _filter_by_page_type(pages: List[Dict[str, Any]], ptype_clean: str) -> List[Dict[str, Any]]:
        predicates = {
            "LANDING": lambda p: p.get("page_type_group") == "COMMERCIAL_LANDING",
            "COMMERCIAL": lambda p: p.get("page_type_group") == "COMMERCIAL_LANDING",
            "COMMERCIAL_LANDING": lambda p: p.get("page_type_group") == "COMMERCIAL_LANDING",
            "COMMERCIAL_CREATE": lambda p: p.get("page_type_group") == "COMMERCIAL_LANDING" and p.get("page_action") == "CREATE",
            "COMMERCIAL_OPTIMIZE": lambda p: p.get("page_type_group") == "COMMERCIAL_LANDING" and p.get("page_action") == "OPTIMIZE",
            "REPAIRS": lambda p: p.get("site_section") == "REPAIRS",
            "REPAIRS_NON_PRODUCTS": lambda p: p.get("site_section") == "REPAIRS" and classify_architecture_bucket(p) != "PRODUCTS",
            "REPAIRS_SERVICES": lambda p: p.get("site_section") == "REPAIRS" and classify_architecture_bucket(p) == "SERVICES",
            "REPAIRS_CORE": lambda p: p.get("site_section") == "REPAIRS" and classify_architecture_bucket(p) == "CORE",
            "REPAIRS_APPLIANCES": lambda p: p.get("site_section") == "REPAIRS" and p.get("axis_type") == "APPLIANCE",
            "REPAIRS_CAT_BRAND": lambda p: p.get("site_section") == "REPAIRS" and p.get("axis_type") == "CATEGORY_BRAND",
            "REPAIRS_OTHER": lambda p: p.get("site_section") == "REPAIRS" and p.get("axis_type") not in ("APPLIANCE", "CATEGORY_BRAND"),
            "REPAIRS_CREATE": lambda p: p.get("site_section") == "REPAIRS" and p.get("page_action") == "CREATE",
            "REPAIRS_OPTIMIZE": lambda p: p.get("site_section") == "REPAIRS" and p.get("page_action") == "OPTIMIZE",
            "PRODUCTS": lambda p: classify_architecture_bucket(p) == "PRODUCTS",
            "PRODUCTS_CREATE": lambda p: classify_architecture_bucket(p) == "PRODUCTS" and p.get("page_action") == "CREATE",
            "PRODUCTS_OPTIMIZE": lambda p: classify_architecture_bucket(p) == "PRODUCTS" and p.get("page_action") == "OPTIMIZE",
            "SERVICES_CORE_CREATE": lambda p: p.get("site_section") == "REPAIRS" and classify_architecture_bucket(p) != "PRODUCTS" and p.get("page_action") == "CREATE",
            "SERVICES_CORE_OPTIMIZE": lambda p: p.get("site_section") == "REPAIRS" and classify_architecture_bucket(p) != "PRODUCTS" and p.get("page_action") == "OPTIMIZE",
            "BRANDS": lambda p: p.get("site_section") == "BRANDS",
            "BRANDS_P1": lambda p: p.get("site_section") == "BRANDS" and p.get("client_priority") == "P1",
            "BRANDS_P2": lambda p: p.get("site_section") == "BRANDS" and p.get("client_priority") == "P2",
            "BRANDS_P3": lambda p: p.get("site_section") == "BRANDS" and p.get("client_priority") == "P3",
            "BRANDS_CREATE": lambda p: p.get("site_section") == "BRANDS" and p.get("page_action") == "CREATE",
            "BRANDS_OPTIMIZE": lambda p: p.get("site_section") == "BRANDS" and p.get("page_action") == "OPTIMIZE",
            "BLOG": lambda p: p.get("page_type_group") == "BLOG_ARTICLE",
            "BLOG_ARTICLE": lambda p: p.get("page_type_group") == "BLOG_ARTICLE",
            "ARTICLE": lambda p: p.get("page_type_group") == "BLOG_ARTICLE",
            "BLOG_KEEP": lambda p: p.get("page_type_group") == "BLOG_ARTICLE" and (p.get("page_subtype") == "BLOG_KEEP" or p.get("page_action") == "OPTIMIZE"),
            "BLOG_NEW": lambda p: p.get("page_subtype") == "BLOG_NEW_CONVERTING" or (p.get("page_type_group") == "BLOG_ARTICLE" and p.get("page_action") == "CREATE"),
            "BLOG_NEW_CONVERTING": lambda p: p.get("page_subtype") == "BLOG_NEW_CONVERTING" or (p.get("page_type_group") == "BLOG_ARTICLE" and p.get("page_action") == "CREATE"),
            "BLOG_REDIRECT": lambda p: p.get("page_subtype") == "BLOG_REDIRECT" or p.get("page_action") == "301 REDIRECT",
            "301 REDIRECT": lambda p: p.get("page_subtype") == "BLOG_REDIRECT" or p.get("page_action") == "301 REDIRECT",
            "BLOG_REWRITE": lambda p: p.get("page_subtype") == "BLOG_REWRITE" or "REWRITE" in p.get("page_action", ""),
            "REWRITE": lambda p: p.get("page_subtype") == "BLOG_REWRITE" or "REWRITE" in p.get("page_action", ""),
            "BLOG_REMOVE": lambda p: p.get("page_subtype") == "BLOG_REMOVE" or "REMOVE" in p.get("page_action", ""),
            "REMOVE": lambda p: p.get("page_subtype") == "BLOG_REMOVE" or "REMOVE" in p.get("page_action", ""),
            "410": lambda p: p.get("page_subtype") == "BLOG_REMOVE" or "REMOVE" in p.get("page_action", ""),
            "UTILITY": lambda p: p.get("page_type_group") == "UTILITY_TAG" or p.get("page_action") == "NOINDEX",
            "TAG": lambda p: p.get("page_type_group") == "UTILITY_TAG" or p.get("page_action") == "NOINDEX",
            "NOINDEX": lambda p: p.get("page_type_group") == "UTILITY_TAG" or p.get("page_action") == "NOINDEX",
        }
        fn = predicates.get(ptype_clean)
        return [p for p in pages if fn(p)] if fn else pages

    def get_page_centric_mapping(
        self,
        tenant_slug: str,
        page_type: str = "ALL",
        section: str = "ALL",
        client_priority: str = "ALL",
        action: str = "ALL",
        status: str = "ALL",
        pillar: str = "ALL",
        search: Optional[str] = None,
        page_id: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Dict[str, Any]:
        pages = self._load_or_build_pages(tenant_slug)
        summary = self._build_pages_summary(pages)

        filtered = pages
        if page_id and page_id.strip():
            pid_clean = page_id.strip().upper()
            filtered = [p for p in filtered if p.get("page_id", "").upper() == pid_clean]

        sec_clean = (section or "ALL").upper().strip()
        if sec_clean not in ("ALL", ""):
            filtered = [p for p in filtered if p.get("site_section") == sec_clean]

        prio_clean = (client_priority or "ALL").upper().strip()
        if prio_clean not in ("ALL", ""):
            filtered = [p for p in filtered if (p.get("client_priority") or "OTHER").upper() == prio_clean]

        ptype_clean = (page_type or "ALL").upper().strip()
        if ptype_clean not in ("ALL", ""):
            filtered = self._filter_by_page_type(filtered, ptype_clean)

        action_clean = (action or "ALL").upper().strip()
        if action_clean not in ("ALL", ""):
            filtered = [p for p in filtered if p.get("page_action", "").upper() == action_clean]

        status_clean = (status or "ALL").upper().strip()
        if status_clean not in ("ALL", ""):
            filtered = [p for p in filtered if p.get("status", "").upper() == status_clean]

        pillar_clean = (pillar or "ALL").strip()
        if pillar_clean not in ("ALL", ""):
            filtered = [p for p in filtered if p.get("pillar") == pillar_clean]

        if search and search.strip():
            q = search.strip().lower()
            filtered = [
                p for p in filtered
                if q in p.get("page_name", "").lower()
                or q in p.get("primary_keyword", "").lower()
                or q in p.get("proposed_url", "").lower()
                or q in p.get("target_url", "").lower()
                or q in p.get("target_url_badge", "").lower()
                or q in p.get("page_id", "").lower()
                or q in p.get("pillar", "").lower()
                or any(q in kw_item.get("keyword", "").lower() for kw_item in p.get("assigned_keywords", []))
            ]

        total_matching = len(filtered)
        sliced = filtered[offset : offset + limit]

        return {
            "status": "SUCCESS",
            "tenant_slug": tenant_slug,
            "data_provenance": "FIRST_PARTY_MEASURED",
            "total_matching": total_matching,
            "limit": limit,
            "offset": offset,
            "summary": summary,
            "pages": sliced,
        }

    def get_page_detail(self, tenant_slug: str, page_id: str) -> Optional[Dict[str, Any]]:
        json_path = self._resolve_tenant_file(tenant_slug, "page_centric_mapping.json")
        if json_path.exists():
            try:
                with open(json_path, mode="r", encoding="utf-8") as f:
                    for p in json.load(f):
                        if p.get("page_id", "").upper() == page_id.upper().strip():
                            return {"status": "SUCCESS", "tenant_slug": tenant_slug, "page": p}
            except Exception:
                pass
        return None

    def review_target_page(
        self,
        tenant_slug: str,
        page_id: str,
        decision: str,
        feedback_notes: Optional[str] = None,
        decided_by: str = "HUMAN_OPERATOR_WEB_UI",
    ) -> Dict[str, Any]:
        clean_decision = decision.upper().strip()
        if clean_decision not in ("APPROVED", "REJECTED", "REVISE_REQUESTED", "SUGGESTED"):
            raise ValueError("Decision must be APPROVED, REJECTED, or REVISE_REQUESTED.")

        slug = tenant_slug.lower().strip()
        pid = page_id.strip()

        KeywordMappingRepository(workspace_root=self.workspace_root, tenant_slug=slug).update_status_by_page_id(
            slug, pid, clean_decision
        )

        json_path = self._tenant_dir(slug) / "reports" / "page_centric_mapping.json"
        if json_path.exists():
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    pages = json.load(f)
                for p in pages:
                    if p.get("page_id", "").upper() == pid.upper():
                        p["status"] = clean_decision
                        if feedback_notes:
                            p["operator_feedback"] = feedback_notes
                with open(json_path, "w", encoding="utf-8") as f:
                    json.dump(pages, f, ensure_ascii=False, indent=2)
                shutil.copy2(json_path, self._tenant_dir(slug) / "data" / "page_centric_mapping.json")
            except Exception:
                pass

        tracker = FeedbackTracker(client_slug=slug)
        tracker.log(
            FeedbackEntry(
                user_feedback=feedback_notes or f"Page {pid} review decision: {clean_decision}",
                action_taken=f"Operator set page {pid} to {clean_decision}",
                affected_artifacts=[pid],
                decision=clean_decision,
                rationale=feedback_notes or "",
            )
        )

        AuditRepository(workspace_root=self.workspace_root).log(
            slug,
            decided_by or "HUMAN_OPERATOR_WEB_UI",
            "PAGE_REVIEW",
            clean_decision,
            {"page_id": pid, "decision": clean_decision, "feedback_notes": feedback_notes},
        )

        return {
            "status": "SUCCESS",
            "page_id": pid,
            "decision": clean_decision,
            "message": f"Page '{pid}' status successfully updated to '{clean_decision}'.",
        }

    def get_keyword_mappings(
        self,
        tenant_slug: str,
        status: Optional[str] = None,
        cannibalization_risk: Optional[str] = None,
        page_type: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 200,
    ) -> Dict[str, Any]:
        km_repo = KeywordMappingRepository(workspace_root=self.workspace_root, tenant_slug=tenant_slug)
        mappings = km_repo.list_mappings(
            tenant_slug=tenant_slug,
            status=status,
            cannibalization_risk=cannibalization_risk,
        )

        results = []
        for m in mappings:
            url = m.get("target_url") or ""
            url_clean = url.replace("https://", "").replace("http://", "").strip("/")
            parts = url_clean.split("/") if url_clean else []
            m["level"] = max(1, len(parts) - 1) if parts else 1
            m["parent_page"] = "https://" + "/".join(parts[:-1]) if len(parts) > 1 else "/"
            m["page_action"] = (
                m.get("status")
                if m.get("status") in ["KEEP", "OPTIMIZE", "CREATE", "SPLIT", "MERGE", "REDIRECT"]
                else ("CREATE" if not m.get("current_ranking_url") else "OPTIMIZE")
            )
            m["conversion_potential"] = (
                "HIGH (Hypothesis)" if m.get("search_intent") in ["TRANSACTIONAL", "COMMERCIAL"] else "MEDIUM"
            )
            m["ctr_opportunity"] = "HIGH" if (m.get("gsc_impressions") or 0) > 100 else "NORMAL"
            m["future_value"] = "MULTI_LEVEL_SCALABLE"
            m["decision_reason"] = (
                m.get("notes")
                or f"Dedicated page targeted for '{m.get('primary_keyword')}' based on SERP Intent Analysis."
            )

            self._unpack_21_fields_notes(m)

            if page_type and page_type.upper() != "ALL":
                curr_ptype = m.get("page_type_group", "COMMERCIAL_LANDING")
                if page_type.upper() not in curr_ptype.upper():
                    continue
            if search:
                q = search.lower()
                if q not in (m.get("primary_keyword") or "").lower() and q not in (m.get("target_url") or "").lower():
                    continue
            results.append(m)

        return {
            "status": "SUCCESS",
            "tenant_slug": tenant_slug,
            "data_provenance": "FIRST_PARTY_MEASURED",
            "total_matching": len(results),
            "limit": limit,
            "mappings": results[:limit],
        }

    @staticmethod
    def _unpack_21_fields_notes(m: Dict[str, Any]) -> None:
        notes_str = m.get("notes") or ""
        if not (notes_str.startswith("{") and notes_str.endswith("}")):
            return
        try:
            rec21 = json.loads(notes_str)
        except Exception:
            return

        simple_map = [
            ("page_id", ("page_id", "Page ID")),
            ("parent_page", ("parent_page", "Parent Page")),
            ("child_pages", ("child_pages", "Child Pages")),
            ("brand", ("brand", "Brand")),
            ("location", ("location", "Location")),
            ("recommended_page_type", ("attributes", "Attributes")),
            ("page_action", ("page_action", "Page Action")),
            ("evidence", ("serp_evidence", "SERP Evidence")),
            ("conversion_potential", ("conversion_potential", "Conversion Potential")),
            ("ctr_opportunity", ("ctr_opportunity", "CTR Opportunity")),
            ("future_value", ("future_value", "Future Value")),
            ("decision_reason", ("decision_reason", "Decision Reason")),
        ]
        for dst, (k1, k2) in simple_map:
            val = rec21.get(k1) or rec21.get(k2)
            if val:
                m[dst] = val

        lvl = rec21.get("level") or rec21.get("Level")
        if lvl:
            try:
                m["level"] = int(lvl)
            except Exception:
                pass

        conf = rec21.get("confidence") or rec21.get("Confidence")
        if conf is not None:
            try:
                m["confidence"] = float(str(conf).split()[0])
            except Exception:
                pass

        sec = rec21.get("secondary_keywords") or rec21.get("Secondary Keywords")
        if sec:
            if isinstance(sec, str) and sec != "NONE":
                m["secondary_keywords"] = [s.strip() for s in sec.split(";") if s.strip()]
            elif isinstance(sec, list):
                m["secondary_keywords"] = sec

        for direct_key in ("page_type_group", "assigned_keywords"):
            if rec21.get(direct_key):
                m[direct_key] = rec21[direct_key]

    def get_page_opportunities(self, tenant_slug: str) -> Dict[str, Any]:
        opp_csv = self._tenant_dir(tenant_slug) / "data" / "New_Page_Opportunities.csv"
        opportunities = []
        if opp_csv.exists():
            with open(opp_csv, mode="r", encoding="utf-8-sig") as f:
                opportunities = list(csv.DictReader(f))
        return {
            "status": "SUCCESS",
            "tenant_slug": tenant_slug,
            "data_provenance": "FIRST_PARTY_MEASURED",
            "total_opportunities": len(opportunities),
            "opportunities": opportunities,
        }

    def get_selected_services(
        self,
        tenant_slug: str,
        category: Optional[str] = "ALL",
        search: Optional[str] = None,
    ) -> Dict[str, Any]:
        json_path = self._resolve_tenant_file(tenant_slug, "selected_services_page_mapping.json")
        records = []
        if json_path.exists():
            with open(json_path, "r", encoding="utf-8") as f:
                records = json.load(f)

        cat_val = category.strip() if category else "ALL"
        if cat_val not in ("ALL", ""):
            records = [r for r in records if cat_val.lower() in (r.get("Category") or "").lower()]

        if search and search.strip():
            q = search.strip().lower()
            records = [
                r for r in records
                if q in (r.get("Service_Name") or "").lower()
                or q in (r.get("primary_keyword") or "").lower()
                or q in (r.get("Category") or "").lower()
                or q in (r.get("proposed_url") or "").lower()
                or q in (r.get("page_id") or "").lower()
                or any(q in kw.get("keyword", "").lower() for kw in r.get("assigned_keywords", []))
            ]

        return {
            "status": "SUCCESS",
            "tenant_slug": tenant_slug,
            "data_provenance": "FIRST_PARTY_MEASURED",
            "total_services": len(records),
            "total_search_volume": sum(int(r.get("Direct_Search_Volume") or r.get("total_search_volume") or 0) for r in records),
            "total_keywords": sum(int(r.get("Direct_Keywords_Count") or len(r.get("assigned_keywords") or [])) for r in records),
            "categories": sorted(list(set(r.get("Category") for r in records if r.get("Category")))),
            "services": records,
        }

    def save_selected_services_titles(self, tenant_slug: str, items: List[Any]) -> Dict[str, Any]:
        base_dir = self._tenant_dir(tenant_slug)
        json_path = self._resolve_tenant_file(tenant_slug, "selected_services_page_mapping.json")
        if not json_path.exists():
            raise FileNotFoundError("Selected services mapping file not found.")

        with open(json_path, "r", encoding="utf-8") as f:
            services = json.load(f)

        updates_map = {item.service_id: item for item in items}
        updated_count = 0
        for s in services:
            sid = s.get("Service_ID") or s.get("page_id")
            if sid in updates_map:
                upd = updates_map[sid]
                if upd.seo_title is not None:
                    s["seo_title"] = upd.seo_title.strip()
                    s["seo_title_chars"] = len(s["seo_title"])
                if upd.h1 is not None:
                    s["h1"] = upd.h1.strip()
                    s["h1_chars"] = len(s["h1"])
                if upd.meta_description is not None:
                    s["meta_description"] = upd.meta_description.strip()
                    s["meta_desc_chars"] = len(s["meta_description"])
                updated_count += 1

        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(services, f, ensure_ascii=False, indent=2)
        shutil.copy2(json_path, base_dir / "data" / "selected_services_page_mapping.json")

        self._sync_selected_services_csv(base_dir, services)
        return {
            "status": "SUCCESS",
            "message": f"Successfully saved SEO titles and H1 tags for {updated_count} items.",
            "updated_count": updated_count,
        }

    @staticmethod
    def _sync_selected_services_csv(base_dir: Path, services: List[Dict[str, Any]]) -> None:
        try:
            csv_rows = []
            for s in services:
                top_str = " | ".join(f"{k['keyword']} ({k['volume']})" for k in s.get("top_keywords", [])[:5])
                csv_rows.append({
                    "Service ID": s.get("Service_ID"),
                    "Category": s.get("Category"),
                    "Service Name": s.get("Service_Name"),
                    "Page ID": s.get("page_id"),
                    "Primary Keyword": s.get("primary_keyword"),
                    "Search Volume": s.get("Direct_Search_Volume", 0),
                    "SEO Title": s.get("seo_title"),
                    "Title Length": len(s.get("seo_title", "")),
                    "H1 Tag": s.get("h1"),
                    "H1 Length": len(s.get("h1", "")),
                    "Meta Description": s.get("meta_description"),
                    "Meta Desc Length": len(s.get("meta_description", "")),
                    "Live Title": s.get("live_title"),
                    "Live H1": s.get("live_h1"),
                    "Top Keywords Chips": top_str,
                    "Original Menu URL": s.get("Original_Menu_URL"),
                    "Proposed URL": s.get("proposed_url") or s.get("target_url"),
                    "Page Action": s.get("page_action", "OPTIMIZE"),
                })
            if csv_rows:
                csv_path = base_dir / "reports" / "Selected_Services_Keyword_Mapping_30.csv"
                with open(csv_path, "w", encoding="utf-8-sig", newline="") as cf:
                    writer = csv.DictWriter(cf, fieldnames=list(csv_rows[0].keys()))
                    writer.writeheader()
                    writer.writerows(csv_rows)
        except Exception:
            pass

    def get_cannibalization_warnings(self, tenant_slug: str) -> Dict[str, Any]:
        km_repo = KeywordMappingRepository(workspace_root=self.workspace_root, tenant_slug=tenant_slug)
        mappings = km_repo.list_mappings(tenant_slug=tenant_slug)
        warnings = KeywordMapper.detect_cannibalization(mappings)
        return {
            "status": "SUCCESS",
            "tenant_slug": tenant_slug,
            "data_provenance": "FIRST_PARTY_MEASURED",
            "total_warnings": len(warnings),
            "warnings": warnings,
        }

    def get_page_architecture(self, tenant_slug: str) -> Dict[str, Any]:
        csv_path = self._tenant_dir(tenant_slug) / "reports" / "page_architecture_mapping.csv"
        records = []
        if csv_path.exists():
            with open(csv_path, mode="r", encoding="utf-8-sig") as f:
                records = list(csv.DictReader(f))

        if not records:
            km_repo = KeywordMappingRepository(workspace_root=self.workspace_root, tenant_slug=tenant_slug)
            for m in km_repo.list_mappings(tenant_slug=tenant_slug):
                notes_str = m.get("notes") or ""
                rec: Dict[str, Any] = {}
                if notes_str.startswith("{") and notes_str.endswith("}"):
                    try:
                        rec = json.loads(notes_str)
                    except Exception:
                        pass
                if not rec:
                    rec = {
                        "Page ID": m.get("mapping_id"),
                        "Page Name": m.get("primary_keyword"),
                        "Parent Page": "/",
                        "Child Pages": "NONE",
                        "Level": 1,
                        "Primary Keyword": m.get("primary_keyword"),
                        "Secondary Keywords": "NONE",
                        "Brand": tenant_slug,
                        "Location": "Iran",
                        "Attributes": m.get("recommended_page_type", "PAGE"),
                        "Search Intent": m.get("search_intent", "INFORMATIONAL"),
                        "Existing URL": m.get("current_ranking_url") or "NONE",
                        "Proposed URL": m.get("target_url") or "NONE",
                        "Page Action": m.get("status") if m.get("status") in ["KEEP", "OPTIMIZE", "CREATE", "SPLIT", "MERGE", "REDIRECT"] else "CREATE",
                        "SERP Evidence": m.get("evidence") or "NONE",
                        "Conversion Potential": "MEDIUM (Hypothesis)",
                        "CTR Opportunity": "NORMAL",
                        "Future Value": "MULTI_LEVEL_SCALABLE",
                        "Decision Reason": m.get("notes") or "Targeted landing page",
                        "Priority": "MEDIUM",
                        "Confidence": m.get("confidence", 0.85),
                    }
                records.append(rec)

        max_level = max((int(r.get("Level", 1)) for r in records), default=1)
        actions: Dict[str, int] = {}
        for r in records:
            act = r.get("Page Action", "CREATE")
            actions[act] = actions.get(act, 0) + 1

        return {
            "status": "SUCCESS",
            "tenant_slug": tenant_slug,
            "data_provenance": "FIRST_PARTY_MEASURED",
            "total_pages": len(records),
            "max_depth_level": max_level,
            "page_actions_summary": actions,
            "records": records,
        }
