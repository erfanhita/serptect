"""
Pytest configuration and isolated synthetic test fixture seeding for SerpTect.
Creates a clean `acme_coffee` tenant (`https://acme-coffee.example.com`) once per session
and copies it into each test's isolated `tmp_path` with `PROD_DB_GUARD=1`.
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, mode="w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _build_seed_template(seed_root: Path) -> None:
    """Builds a self-contained synthetic workspace template (`acme_coffee`, `fixture_demo`, `_template`, `skills`)."""
    (seed_root / "data").mkdir(parents=True, exist_ok=True)
    tenants_dir = seed_root / "tenants"
    tenants_dir.mkdir(parents=True, exist_ok=True)

    # Copy clean _template and skills from repository root so CWD-relative lookups work inside tmp_path
    src_template = REPO_ROOT / "tenants" / "_template"
    if src_template.exists():
        shutil.copytree(src_template, tenants_dir / "_template", dirs_exist_ok=True)

    src_skills = REPO_ROOT / "skills"
    if src_skills.exists():
        shutil.copytree(src_skills, seed_root / "skills", dirs_exist_ok=True)

    acme_dir = tenants_dir / "acme_coffee"
    for sub in ("data", "reports", "content_briefs", "logs"):
        (acme_dir / sub).mkdir(parents=True, exist_ok=True)

    # 1. project_brief.yaml
    (acme_dir / "project_brief.yaml").write_text(
        """project_id: "prj_acme_001"
client_slug: "acme_coffee"
created_at: "2026-01-15"

business_profile:
  brand_name_fa: "Acme Coffee Supply"
  brand_name_en: "Acme Coffee Supply"
  primary_domain: "https://acme-coffee.example.com"
  business_models:
    - "ecommerce"
  target_countries:
    - "US"
  target_languages:
    - "en"
  priority_products_or_services:
    - name: "Commercial Espresso Machines"
      target_url: "https://acme-coffee.example.com/services/commercial-espresso-machines"
      margin_tier: "HIGH"
    - name: "Industrial Coffee Grinders"
      target_url: "https://acme-coffee.example.com/services/industrial-coffee-grinders"
      margin_tier: "HIGH"
  direct_competitors:
    - "https://roast-supply.example.com"
    - "https://barista-gear.example.com"

technical_context:
  cms_or_framework: "WordPress / Custom"
  staging_url: "https://staging.acme-coffee.example.com"
  sitemap_url: "https://acme-coffee.example.com/sitemap_index.xml"
  has_gsc_readonly_access: false
  has_ga4_readonly_access: false
  has_server_logs: false

governance_and_limits:
  max_crawl_urls: 500
  max_serp_api_queries: 100
  max_run_cost_usd: 5.00
  require_human_approval_at:
    - "WF-01_ONBOARDING_COMPLETE"
""",
        encoding="utf-8",
    )

    # 2. Seed keywords, clusters, and competitors
    seed_keywords = [
        {"keyword": "buy commercial espresso machine", "intent": "TRANSACTIONAL", "volume": 1800, "cpc": 2.40},
        {"keyword": "commercial espresso machine repair", "intent": "TRANSACTIONAL", "volume": 950, "cpc": 1.90},
        {"keyword": "industrial coffee grinder price", "intent": "COMMERCIAL", "volume": 720, "cpc": 1.50},
        {"keyword": "best espresso machine for cafe", "intent": "COMMERCIAL", "volume": 1400, "cpc": 1.85},
        {"keyword": "how to descale espresso boiler", "intent": "INFORMATIONAL", "volume": 640, "cpc": 0.45},
        {"keyword": "espresso machine pump replacement", "intent": "TRANSACTIONAL", "volume": 480, "cpc": 1.35},
        {"keyword": "acme coffee supply reviews", "intent": "NAVIGATIONAL", "volume": 320, "cpc": 0.30},
        {"keyword": "cafe barista equipment checklist", "intent": "INFORMATIONAL", "volume": 510, "cpc": 0.60},
    ]
    _write_csv(
        acme_dir / "data" / "keywords_seed.csv",
        ["keyword", "intent", "volume", "cpc"],
        seed_keywords,
    )

    _write_csv(
        acme_dir / "data" / "Keyword_Clusters.csv",
        ["cluster_id", "cluster_name", "primary_intent", "keyword_count", "total_volume"],
        [
            {
                "cluster_id": "CL-001",
                "cluster_name": "Commercial Espresso Machines",
                "primary_intent": "TRANSACTIONAL",
                "keyword_count": 4,
                "total_volume": 4630,
            },
            {
                "cluster_id": "CL-002",
                "cluster_name": "Espresso Maintenance Guides",
                "primary_intent": "INFORMATIONAL",
                "keyword_count": 2,
                "total_volume": 1150,
            },
        ],
    )

    _write_csv(
        acme_dir / "data" / "Competitor_Analysis.csv",
        ["domain", "brand_name", "category", "authority_tier", "notes"],
        [
            {
                "domain": "roast-supply.example.com",
                "brand_name": "Roast Supply",
                "category": "Commercial Coffee Equipment",
                "authority_tier": "HIGH",
                "notes": "Direct category competitor",
            },
            {
                "domain": "barista-gear.example.com",
                "brand_name": "Barista Gear",
                "category": "Cafe Supplies & Grinders",
                "authority_tier": "MEDIUM",
                "notes": "Competing blog and commercial guides",
            },
        ],
    )

    _write_csv(
        acme_dir / "reports" / "technical_findings.csv",
        ["finding_id", "category", "severity", "url", "status_code", "issue_summary", "data_provenance", "remediation_recommendation"],
        [
            {
                "finding_id": "TECH-001",
                "category": "TECHNICAL_SEO",
                "severity": "MEDIUM",
                "url": "https://acme-coffee.example.com/services/",
                "status_code": 200,
                "issue_summary": "Sample synthetic finding for reporting verification",
                "data_provenance": "FIELD_OBSERVED",
                "remediation_recommendation": "Review canonical and H1 alignment.",
            }
        ],
    )
    _write_csv(
        acme_dir / "reports" / "keyword_clusters.csv",
        ["cluster_id", "cluster_name", "primary_intent", "keyword_count", "total_volume"],
        [
            {
                "cluster_id": "CL-001",
                "cluster_name": "Commercial Espresso Machines",
                "primary_intent": "TRANSACTIONAL",
                "keyword_count": 4,
                "total_volume": 4630,
            }
        ],
    )
    (acme_dir / "reports" / "seo_deliverable_report.md").write_text(
        "# Comprehensive SEO Audit & Growth Strategy: Acme Coffee Supply\n\n"
        "## 1. Executive Summary\nSynthetic baseline report for automated tests.\n",
        encoding="utf-8",
    )

    # 3. URL Migration & Technical Crawl inputs
    (acme_dir / "data" / "sitemap_sample.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        "  <url><loc>https://acme-coffee.example.com/</loc></url>\n"
        "  <url><loc>https://acme-coffee.example.com/services/</loc></url>\n"
        "  <url><loc>https://acme-coffee.example.com/blog/how-to-descale/</loc></url>\n"
        "</urlset>\n",
        encoding="utf-8",
    )

    (acme_dir / "data" / "live_sitemaps_current.json").write_text(
        json.dumps(
            {
                "fetched_at_utc": "2026-10-01T10:00:00Z",
                "total_urls": 2,
                "sitemap_index": "https://acme-coffee.example.com/sitemap_index.xml",
                "sitemaps": [
                    {
                        "sitemap": "https://acme-coffee.example.com/page-sitemap.xml",
                        "lastmod": "2026-10-01",
                        "urls": [
                            {"loc": "https://acme-coffee.example.com/", "lastmod": "2026-10-01"},
                            {"loc": "https://acme-coffee.example.com/2025/01/05/old-espresso-deals/", "lastmod": "2026-10-01"},
                        ],
                    }
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (acme_dir / "data" / "wp_live_inventory_readonly.json").write_text(
        json.dumps({"posts": [], "pages": []}),
        encoding="utf-8",
    )
    (acme_dir / "data" / "wp_redirection_rules_readonly.json").write_text(
        json.dumps(
            {
                "items": [
                    {
                        "id": 101,
                        "url": "/old-coffee-shop",
                        "action_data": {"url": "/services"},
                        "hits": 15,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    (acme_dir / "data" / "live_legacy_url_traces.json").write_text("{}", encoding="utf-8")
    (acme_dir / "data" / "live_full_crawl_and_trace.json").write_text(
        json.dumps({"traced": {}}),
        encoding="utf-8",
    )
    (acme_dir / "data" / "live_gsc_pages_16m.json").write_text(
        json.dumps(
            {
                "rows": [
                    {
                        "keys": ["https://acme-coffee.example.com/"],
                        "clicks": 120,
                        "impressions": 2400,
                        "position": 3.2,
                    },
                    {
                        "keys": ["https://acme-coffee.example.com/services/"],
                        "clicks": 85,
                        "impressions": 1900,
                        "position": 4.8,
                    },
                ]
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (acme_dir / "data" / "url_migration_overrides.json").write_text(
        json.dumps({"redirects": {}, "new_pages": {}}),
        encoding="utf-8",
    )

    # 4. Page Architecture & Keyword Mapping reports
    arch_rows = [
        {
            "Page ID": "COM-001",
            "Page Name": "Acme Coffee Supply Home",
            "Parent Page": "NONE",
            "Child Pages": "COM-002",
            "Level": 0,
            "Primary Keyword": "acme coffee supply",
            "Secondary Keywords": "commercial coffee equipment",
            "Brand": "AcmeCoffee",
            "Location": "Global",
            "Attributes": "HOME",
            "Search Intent": "NAVIGATIONAL",
            "Existing URL": "/",
            "Proposed URL": "/",
            "Page Action": "KEEP",
            "SERP Evidence": "Brand root domain ranks #1",
            "Conversion Potential": "HIGH (Hypothesis)",
            "CTR Opportunity": "NORMAL",
            "Future Value": "CORE_HUB",
            "Decision Reason": "Canonical brand homepage",
            "Priority": "CRITICAL",
            "Confidence": "0.95",
        },
        {
            "Page ID": "COM-002",
            "Page Name": "Commercial Espresso Machines",
            "Parent Page": "/",
            "Child Pages": "NONE",
            "Level": 1,
            "Primary Keyword": "buy commercial espresso machine",
            "Secondary Keywords": "best espresso machine for cafe",
            "Brand": "BrevillePro",
            "Location": "Global",
            "Attributes": "CATEGORY_LANDING",
            "Search Intent": "TRANSACTIONAL",
            "Existing URL": "/services/",
            "Proposed URL": "/services/commercial-espresso-machines",
            "Page Action": "OPTIMIZE",
            "SERP Evidence": "Top-3 SERP competitors use dedicated category URLs",
            "Conversion Potential": "HIGH (Hypothesis)",
            "CTR Opportunity": "HIGH",
            "Future Value": "MULTI_LEVEL_SCALABLE",
            "Decision Reason": "Primary commercial revenue hub",
            "Priority": "CRITICAL",
            "Confidence": "0.92",
        },
        {
            "Page ID": "BLG-001",
            "Page Name": "How to Descale Espresso Boiler",
            "Parent Page": "/blog",
            "Child Pages": "NONE",
            "Level": 2,
            "Primary Keyword": "how to descale espresso boiler",
            "Secondary Keywords": "espresso boiler descaling guide",
            "Brand": "NONE",
            "Location": "Global",
            "Attributes": "BLOG_GUIDE",
            "Search Intent": "INFORMATIONAL",
            "Existing URL": "NONE",
            "Proposed URL": "/blog/how-to-descale-espresso-boiler",
            "Page Action": "CREATE",
            "SERP Evidence": "Dedicated informational guides hold top SERP slots",
            "Conversion Potential": "MEDIUM (Hypothesis)",
            "CTR Opportunity": "NORMAL",
            "Future Value": "TOPICAL_SUPPORT",
            "Decision Reason": "Captures top-of-funnel maintenance queries",
            "Priority": "HIGH",
            "Confidence": "0.88",
        },
    ]
    _write_csv(
        acme_dir / "reports" / "page_architecture_mapping.csv",
        list(arch_rows[0].keys()),
        arch_rows,
    )

    page_centric = [
        {
            "page_id": "COM-001",
            "page_name": "Acme Coffee Supply Home",
            "page_type_group": "COMMERCIAL_LANDING",
            "page_subtype": "HOME",
            "parent_page": "NONE",
            "child_pages": "COM-002",
            "level": 0,
            "primary_keyword": "acme coffee supply",
            "secondary_keywords": ["commercial coffee equipment"],
            "proposed_url": "/",
            "existing_url": "/",
            "target_url": "/",
            "seo_title": "Acme Coffee Supply | Commercial Espresso Equipment & Service",
            "h1": "Commercial Espresso Machines & Barista Equipment",
            "page_action": "KEEP",
            "status": "APPROVED",
            "search_intent": "NAVIGATIONAL",
            "brand": "AcmeCoffee",
            "location": "Global",
            "attributes": "HOME",
            "serp_evidence": "Brand root domain ranks #1",
            "conversion_potential": "HIGH (Hypothesis)",
            "ctr_opportunity": "NORMAL",
            "future_value": "CORE_HUB",
            "decision_reason": "Canonical brand homepage",
            "priority": "CRITICAL",
            "confidence": 0.95,
            "total_keywords_count": 2,
            "total_search_volume": 320,
            "total_gsc_clicks": 120,
            "total_gsc_impressions": 2400,
            "pillar": "Core Commercial",
            "assigned_keywords": [
                {
                    "keyword": "acme coffee supply",
                    "volume": 320,
                    "intent": "NAVIGATIONAL",
                    "search_intent": "NAVIGATIONAL",
                    "search_volume": 320,
                    "role": "PRIMARY",
                    "decision_reason": "Primary branded root query",
                }
            ],
        },
        {
            "page_id": "COM-002",
            "page_name": "Commercial Espresso Machines",
            "page_type_group": "COMMERCIAL_LANDING",
            "page_subtype": "SERVICE_LANDING",
            "parent_page": "/",
            "child_pages": "NONE",
            "level": 1,
            "primary_keyword": "buy commercial espresso machine",
            "secondary_keywords": ["best espresso machine for cafe"],
            "proposed_url": "/services/commercial-espresso-machines",
            "existing_url": "/services/",
            "target_url": "/services/commercial-espresso-machines",
            "seo_title": "Commercial Espresso Machines | Cafe Equipment & Warranty",
            "h1": "Commercial Espresso Machines",
            "page_action": "OPTIMIZE",
            "status": "SUGGESTED",
            "search_intent": "TRANSACTIONAL",
            "brand": "BrevillePro",
            "location": "Global",
            "attributes": "CATEGORY_LANDING",
            "serp_evidence": "Dedicated SERP competitor pages verified",
            "conversion_potential": "HIGH (Hypothesis)",
            "ctr_opportunity": "HIGH",
            "future_value": "MULTI_LEVEL_SCALABLE",
            "decision_reason": "Primary commercial revenue hub",
            "priority": "CRITICAL",
            "confidence": 0.92,
            "total_keywords_count": 2,
            "total_search_volume": 3200,
            "total_gsc_clicks": 85,
            "total_gsc_impressions": 1900,
            "pillar": "Core Commercial",
            "assigned_keywords": [
                {
                    "keyword": "buy commercial espresso machine",
                    "volume": 1800,
                    "intent": "TRANSACTIONAL",
                    "search_intent": "TRANSACTIONAL",
                    "search_volume": 1800,
                    "role": "PRIMARY",
                    "decision_reason": "Highest commercial intent term",
                },
                {
                    "keyword": "best espresso machine for cafe",
                    "volume": 1400,
                    "intent": "COMMERCIAL",
                    "search_intent": "COMMERCIAL",
                    "search_volume": 1400,
                    "role": "SECONDARY",
                    "decision_reason": "Core commercial modifier",
                },
            ],
        },
        {
            "page_id": "BLG-001",
            "page_name": "How to Descale Espresso Boiler",
            "page_type_group": "BLOG_ARTICLE",
            "page_subtype": "BLOG_GUIDE",
            "parent_page": "/blog",
            "child_pages": "NONE",
            "level": 2,
            "primary_keyword": "how to descale espresso boiler",
            "secondary_keywords": ["espresso boiler descaling guide"],
            "proposed_url": "/blog/how-to-descale-espresso-boiler",
            "existing_url": "NONE",
            "target_url": "/blog/how-to-descale-espresso-boiler",
            "seo_title": "How to Descale a Commercial Espresso Boiler Safely",
            "h1": "How to Descale a Commercial Espresso Boiler",
            "page_action": "CREATE",
            "status": "SUGGESTED",
            "search_intent": "INFORMATIONAL",
            "brand": "NONE",
            "location": "Global",
            "attributes": "BLOG_GUIDE",
            "serp_evidence": "Dedicated informational SERP guides exist",
            "conversion_potential": "MEDIUM (Hypothesis)",
            "ctr_opportunity": "NORMAL",
            "future_value": "TOPICAL_SUPPORT",
            "decision_reason": "Captures top-of-funnel maintenance queries",
            "priority": "HIGH",
            "confidence": 0.88,
            "total_keywords_count": 1,
            "total_search_volume": 640,
            "total_gsc_clicks": 0,
            "total_gsc_impressions": 0,
            "pillar": "Maintenance Guides",
            "assigned_keywords": [
                {
                    "keyword": "how to descale espresso boiler",
                    "volume": 640,
                    "intent": "INFORMATIONAL",
                    "search_intent": "INFORMATIONAL",
                    "search_volume": 640,
                    "role": "PRIMARY",
                    "decision_reason": "Primary maintenance guide topic",
                }
            ],
        },
    ]
    (acme_dir / "reports" / "page_centric_mapping.json").write_text(
        json.dumps(page_centric, indent=2),
        encoding="utf-8",
    )

    _write_csv(
        acme_dir / "reports" / "New_Page_Opportunities.csv",
        ["Opportunity ID", "Proposed Keyword", "Search Volume", "Intent", "Proposed URL"],
        [
            {
                "Opportunity ID": "BLG-001",
                "Proposed Keyword": "how to descale espresso boiler",
                "Search Volume": 640,
                "Intent": "INFORMATIONAL",
                "Proposed URL": "/blog/how-to-descale-espresso-boiler",
            }
        ],
    )

    # 5. Tag Audit & Article Audit fixtures (10 rows across all 3 scopes)
    tag_plan = [
        {
            "url": "https://acme-coffee.example.com/tag/espresso/",
            "recommended_action": "301_REDIRECT",
            "target_url": "https://acme-coffee.example.com/services",
            "target_title": "Commercial Espresso Machines",
            "live_status_code": 301,
            "live_removal_status": "REDIRECTED_301",
            "redirect_location": "https://acme-coffee.example.com/services",
            "gsc_clicks": 4,
            "gsc_impressions": 150,
            "is_indexed": False,
        },
        {
            "url": "https://acme-coffee.example.com/tag/old-promo/",
            "recommended_action": "REMOVE_410",
            "target_url": "",
            "target_title": "",
            "live_status_code": 410,
            "live_removal_status": "DELETED_SUCCESS",
            "redirect_location": "",
            "gsc_clicks": 0,
            "gsc_impressions": 0,
            "is_indexed": False,
        },
    ]
    (acme_dir / "reports" / "tag_audit_and_redirect_plan.json").write_text(
        json.dumps(tag_plan, indent=2),
        encoding="utf-8",
    )
    (acme_dir / "data" / "tag_sync_meta.json").write_text(
        json.dumps(
            {
                "last_synced_at_utc": "2026-10-01T10:00:00Z",
                "total_items": len(tag_plan),
                "redirected_301_count": 1,
                "deleted_success_count": 1,
                "pending_delete_count": 0,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    _write_csv(
        acme_dir / "reports" / "tag_audit_and_redirect_plan.csv",
        ["url", "recommended_action", "target_url", "gsc_clicks", "gsc_impressions"],
        [
            {
                "url": "https://acme-coffee.example.com/tag/espresso/",
                "recommended_action": "301_REDIRECT",
                "target_url": "https://acme-coffee.example.com/services",
                "gsc_clicks": 4,
                "gsc_impressions": 150,
            }
        ],
    )

    article_rows = [
        {
            "url": "https://acme-coffee.example.com/blog/espresso-maintenance-guide/",
            "title": "Espresso Maintenance Guide",
            "page_scope": "TRUE_BLOG",
            "action": "KEEP & OPTIMIZE",
            "action_type": "KEEP_OPTIMIZE",
            "category_type": "TRUE_BLOG_ARTICLE",
            "content_segment": "HIGH_VALUE",
            "status_code": "200",
            "impressions": "1200",
            "clicks": "45",
            "search_volume": "640",
            "serp_evidence": "Dedicated informational SERP ranking verified",
            "proposed_target": "",
            "target_url": "",
            "rationale": "Strong organic visibility and informational intent match",
        },
        {
            "url": "https://acme-coffee.example.com/blog/barista-calibration-checklist/",
            "title": "Barista Grinder Calibration Checklist",
            "page_scope": "TRUE_BLOG",
            "action": "KEEP & OPTIMIZE",
            "action_type": "KEEP_OPTIMIZE",
            "category_type": "TRUE_BLOG_ARTICLE",
            "content_segment": "HIGH_VALUE",
            "status_code": "200",
            "impressions": "820",
            "clicks": "28",
            "search_volume": "",
            "serp_evidence": "Featured snippet potential verified",
            "proposed_target": "",
            "target_url": "",
            "rationale": "Informational query with recurring cafe clicks",
        },
        {
            "url": "https://acme-coffee.example.com/blog/water-filtration-for-cafes/",
            "title": "Water Filtration for Espresso Boilers",
            "page_scope": "TRUE_BLOG",
            "action": "KEEP & OPTIMIZE",
            "action_type": "KEEP_OPTIMIZE",
            "category_type": "TRUE_BLOG_ARTICLE",
            "content_segment": "HIGH_VALUE",
            "status_code": "200",
            "impressions": "610",
            "clicks": "19",
            "search_volume": "",
            "serp_evidence": "Informational SERP results verified",
            "proposed_target": "",
            "target_url": "",
            "rationale": "Complements boiler maintenance cluster",
        },
        {
            "url": "https://acme-coffee.example.com/blog/legacy-holiday-announcement/",
            "title": "Holiday Shipping Notice 2021",
            "page_scope": "TRUE_BLOG",
            "action": "REMOVE (410)",
            "action_type": "REMOVE_410",
            "category_type": "TRUE_BLOG_ARTICLE",
            "content_segment": "LOW_VALUE",
            "status_code": "200",
            "impressions": "0",
            "clicks": "0",
            "search_volume": "0",
            "serp_evidence": "",
            "proposed_target": "",
            "target_url": "",
            "rationale": "Obsolete seasonal announcement with zero impressions",
        },
        {
            "url": "https://acme-coffee.example.com/blog/steam-wand-cleaning/",
            "title": "Daily Steam Wand Purge Routine",
            "page_scope": "TRUE_BLOG",
            "action": "KEEP & OPTIMIZE",
            "action_type": "KEEP_OPTIMIZE",
            "category_type": "TRUE_BLOG_ARTICLE",
            "content_segment": "HIGH_VALUE",
            "status_code": "200",
            "impressions": "490",
            "clicks": "15",
            "search_volume": "300",
            "serp_evidence": "How-to SERP articles rank",
            "proposed_target": "",
            "target_url": "",
            "rationale": "High topical relevance",
        },
        {
            "url": "https://acme-coffee.example.com/blog/espresso-extraction-pressure/",
            "title": "Ideal 9-Bar Espresso Extraction Pressure",
            "page_scope": "TRUE_BLOG",
            "action": "PROTECT & REVIEW",
            "action_type": "PROTECT_REVIEW",
            "category_type": "TRUE_BLOG_ARTICLE",
            "content_segment": "NEEDS_ENRICHMENT",
            "status_code": "200",
            "impressions": "210",
            "clicks": "6",
            "search_volume": "400",
            "serp_evidence": "Valid topic shell with editorial potential",
            "proposed_target": "",
            "target_url": "",
            "rationale": "Expand thin article shell",
        },
        {
            "url": "https://acme-coffee.example.com/2025/02/10/espresso-grinder-service/",
            "title": "Commercial Grinder Calibration Service",
            "page_scope": "NON_BLOG_COMMERCIAL",
            "action": "REPOSITION TO SERVICE",
            "action_type": "CANNIBALIZATION_SPLIT",
            "category_type": "CANNIBALIZATION_SPLIT",
            "content_segment": "COMMERCIAL_MISPLACED",
            "status_code": "200",
            "impressions": "980",
            "clicks": "30",
            "search_volume": "720",
            "serp_evidence": "Commercial landing intent",
            "proposed_target": "/services/industrial-coffee-grinders",
            "target_url": "/services/industrial-coffee-grinders",
            "rationale": "Commercial offer accidentally published under blog permalink",
        },
        {
            "url": "https://acme-coffee.example.com/2024/08/14/la-marzocco-overhaul/",
            "title": "Dual Boiler Espresso Overhaul",
            "page_scope": "NON_BLOG_COMMERCIAL",
            "action": "MERGE (301)",
            "action_type": "MERGE_301",
            "category_type": "CANNIBALIZATION_MERGE",
            "content_segment": "COMMERCIAL_DUPLICATE",
            "status_code": "200",
            "impressions": "440",
            "clicks": "12",
            "search_volume": "350",
            "serp_evidence": "Duplicate commercial scope",
            "proposed_target": "/services/commercial-espresso-machines",
            "target_url": "/services/commercial-espresso-machines",
            "rationale": "Consolidate overlapping commercial landing page",
        },
        {
            "url": "https://acme-coffee.example.com/blog/feed/wp-content/uploads/missing.png",
            "title": "Broken Asset Loop",
            "page_scope": "NON_ARTICLE_TECHNICAL",
            "action": "FIX SOURCE LINK",
            "action_type": "TECHNICAL_FIX",
            "category_type": "CRAWLER_BUG_LOOP",
            "content_segment": "TECH_TRAP_404",
            "status_code": "404",
            "impressions": "0",
            "clicks": "0",
            "search_volume": "0",
            "serp_evidence": "",
            "proposed_target": "",
            "target_url": "",
            "rationale": "Relative asset path crawler trap returning 404",
        },
        {
            "url": "https://acme-coffee.example.com/blog/old-redirected-post/",
            "title": "Already 301 Redirected Post",
            "page_scope": "NON_ARTICLE_TECHNICAL",
            "action": "FIX SOURCE LINK",
            "action_type": "TECHNICAL_FIX",
            "category_type": "LEGACY_REDIRECT_IN_SITEMAP",
            "content_segment": "TECHNICAL_ALREADY_301_IN_SITEMAP",
            "status_code": "301",
            "impressions": "0",
            "clicks": "0",
            "search_volume": "0",
            "serp_evidence": "",
            "proposed_target": "/services/commercial-espresso-machines",
            "target_url": "/services/commercial-espresso-machines",
            "rationale": "Redirected URL still present in legacy XML sitemap",
        },
    ]
    _write_csv(
        acme_dir / "reports" / "comprehensive_article_audit_decisions.csv",
        list(article_rows[0].keys()),
        article_rows,
    )
    (acme_dir / "reports" / "article_pruning_and_cannibalization_report.md").write_text(
        "# Article Pruning & Cannibalization Report — Acme Coffee Supply\n\n"
        "- Source sitemap: `post-sitemap.xml`\n"
        "- `TRUE_BLOG` inspected: 6\n- `NON_BLOG_COMMERCIAL` inspected: 2\n- `NON_ARTICLE_TECHNICAL` inspected: 2\n",
        encoding="utf-8",
    )

    # 6. Content Briefs fixtures (article v3.0 + commercial landing-2.1)
    article_brief = {
        "brief_id": "articles_acme_espresso_guide",
        "category": "articles",
        "category_label_fa": "Articles & Blog",
        "brief_type": "NEW",
        "brief_type_label_fa": "New Article",
        "priority": "HIGH",
        "status": "READY_FOR_WRITER",
        "status_label_fa": "Ready for Writer",
        "title": "How to Descale a Commercial Espresso Boiler",
        "target_url": "https://acme-coffee.example.com/blog/how-to-descale-espresso-boiler",
        "updated_at": "2026-10-01T10:00:00Z",
        "metrics_snapshot": {
            "gsc_impressions_16m": 420,
            "gsc_clicks_16m": 18,
            "gsc_avg_position": 6.4,
            "gsc_ctr_pct": 4.28,
        },
        "seo_analysis": {
            "search_intent": "Informational",
            "serp_summary": "Top ranking results provide step-by-step boiler safety instructions.",
        },
        "writer_brief": {
            "writer_standard_version": "3.0",
            "primary_keyword": "how to descale espresso boiler",
            "secondary_keywords": ["espresso boiler descaling guide", "commercial boiler maintenance"],
            "word_count": {"target_range": "1200-1500 words"},
            "page_facts": {
                "page_type": "Blog Article",
                "primary_keyword": "how to descale espresso boiler",
                "secondary_keywords": ["espresso boiler descaling guide", "commercial boiler maintenance"],
                "seo_title": "How to Descale a Commercial Espresso Boiler Safely",
                "meta_description": "Step-by-step guide to descaling dual-boiler commercial espresso machines without damaging brass valves.",
                "h1": "How to Descale a Commercial Espresso Boiler",
                "url_slug": "/blog/how-to-descale-espresso-boiler",
                "search_intent": "Informational",
                "readers": "Cafe technicians and head baristas",
            },
            "search_intent_closing": "Informational",
            "seo_metadata": {
                "seo_title": "How to Descale a Commercial Espresso Boiler Safely",
                "meta_description": "Step-by-step guide to descaling dual-boiler commercial espresso machines.",
                "h1": "How to Descale a Commercial Espresso Boiler",
            },
            "heading_outline": [
                {"tag": "H2", "text": "Why Scale Forms Inside Dual-Boiler Espresso Machines"},
                {"tag": "H2", "text": "Step-by-Step Boiler Descaling Procedure"},
            ],
            "outline_sections": [
                {
                    "heading": "Introduction",
                    "action": "WRITE",
                    "bullets": [
                        "Explain mineral scale risks for cafe uptime.",
                        "Outline safety depressurization prerequisites.",
                    ],
                },
                {
                    "heading": "H2 — Why Scale Forms Inside Dual-Boiler Espresso Machines",
                    "action": "WRITE",
                    "bullets": [
                        "Explain water hardness in grains per gallon.",
                        "Reference brass solenoid clogging.",
                    ],
                },
            ],
            "faqs": [
                {"question": "How often should a cafe descale its espresso boiler"}
            ],
            "internal_links_to_add": [
                {
                    "anchor_text": "Commercial Espresso Machines",
                    "destination": "https://acme-coffee.example.com/services/commercial-espresso-machines",
                }
            ],
            "inbound_links_from": [
                "/blog/water-filtration-for-cafes/",
                "/services/commercial-espresso-machines",
            ],
            "do_not_overlap_with": ["Commercial Espresso Machines"],
        },
    }
    (acme_dir / "content_briefs" / "articles_acme_espresso_guide.json").write_text(
        json.dumps(article_brief, indent=2),
        encoding="utf-8",
    )

    device_brief = {
        "brief_id": "devices_acme_commercial_machines",
        "category": "devices",
        "category_label_fa": "Core Products & Services",
        "brief_type": "UPDATE",
        "brief_type_label_fa": "Landing Update",
        "priority": "CRITICAL",
        "status": "READY_FOR_LANDING",
        "status_label_fa": "Ready for Landing",
        "title": "Commercial Espresso Machines for Specialty Cafes",
        "target_url": "https://acme-coffee.example.com/services/commercial-espresso-machines",
        "updated_at": "2026-10-01T10:00:00Z",
        "metrics_snapshot": {
            "gsc_impressions_16m": 1900,
            "gsc_clicks_16m": 85,
            "gsc_avg_position": 4.8,
            "gsc_ctr_pct": 4.47,
        },
        "landing_brief": {
            "brief_standard_version": "landing-2.1",
            "page_identity": {
                "page_type": "Category Landing Page",
                "primary_keyword": "buy commercial espresso machine",
                "secondary_keywords": ["best espresso machine for cafe", "2-group espresso machine"],
                "seo_title": "Commercial Espresso Machines | Cafe Equipment & Warranty",
                "meta_description": "Compare 2-group and 3-group commercial espresso machines with on-site installation and service warranty.",
                "h1": "Commercial Espresso Machines",
                "url_slug": "/services/commercial-espresso-machines",
                "total_word_count": "1100-1400 words",
            },
            "writing_rules": {
                "must_say": ["Include volumetric dosing, PID stability, and installation SLA."],
                "must_not_say": ["Do not copy manufacturer datasheet boilerplate verbatim."],
            },
            "sections": [
                {
                    "topic": "Hero & Value Proposition",
                    "word_count": "120 words",
                    "heading": "Commercial Espresso Machines Built for Peak Service",
                    "goal": "Qualify B2B cafe buyers and trigger quote requests.",
                    "what_to_write": ["Highlight NSF certification and 24-hour technician dispatch."],
                    "cta": {"has_cta": True, "placement": "Hero Right", "copy": "Request Cafe Consultation"},
                    "embedded_table": {
                        "title": "Model Comparison Matrix",
                        "columns": ["Class", "Groups", "Recommended Daily Shots"],
                        "rows": [["Compact Bar", "2-Group", "150-250"], ["High Volume", "3-Group", "400+"]],
                    },
                }
            ],
            "faqs": [
                {"question": "Is barista training included with machine delivery", "answer_hint": "Yes, on-site calibration and staff training are included."}
            ],
            "internal_links": {
                "conversion_and_sibling": [
                    {
                        "anchor_text": "Industrial Coffee Grinders",
                        "destination": "/services/industrial-coffee-grinders",
                        "status_label": "Sibling Category",
                    }
                ]
            },
            "do_not_overlap_with": ["How to Descale a Commercial Espresso Boiler (Blog Article)"],
        },
    }
    (acme_dir / "content_briefs" / "devices_acme_commercial_machines.json").write_text(
        json.dumps(device_brief, indent=2),
        encoding="utf-8",
    )

    # 7. Initialize & Seed SQLite Databases + Real Engine Artifacts inside seed_root
    prev_db = os.environ.get("SERPTECT_DB_PATH")
    prev_tenants = os.environ.get("SERPTECT_TENANTS_DIR")
    prev_guard = os.environ.get("PROD_DB_GUARD")
    prev_env = os.environ.get("SERPTECT_ENV")
    try:
        os.environ["SERPTECT_DB_PATH"] = str(seed_root / "data" / "serptect.db")
        os.environ["SERPTECT_TENANTS_DIR"] = str(tenants_dir)
        os.environ["PROD_DB_GUARD"] = "1"
        os.environ["SERPTECT_ENV"] = "test"

        from core.db.connection import init_database
        from core.db.repository import (
            ApprovalRepository,
            KeywordMappingRepository,
            KeywordsBankRepository,
            ProjectRepository,
            TaskRepository,
            TenantRepository,
        )
        from core.keywords.targeting_matrix_engine import TargetingMatrixEngine
        from core.url_manager.migration_engine import build_tenant_url_migration

        init_database(seed_root)

        t_repo = TenantRepository(workspace_root=seed_root)
        t_repo.create(
            slug="acme_coffee",
            brand_name_fa="Acme Coffee Supply",
            primary_domain="https://acme-coffee.example.com",
            profile={"industry": "commercial_coffee_equipment", "language": "en"},
            status="ACTIVE",
        )
        t_repo.create(
            slug="fixture_demo",
            brand_name_fa="Fixture Demo",
            primary_domain="https://fixture-demo.example.com",
            profile={"industry": "demo_fixture", "is_test_fixture": True},
            status="FIXTURE",
        )

        p_repo = ProjectRepository(workspace_root=seed_root)
        p_repo.create_or_update(
            project_id="prj_acme_001",
            tenant_slug="acme_coffee",
            name="Acme Coffee Supply SEO Roadmap",
            status="IN_PROGRESS",
            current_stage="KEYWORD_ARCHITECTURE",
        )

        kb_repo = KeywordsBankRepository(workspace_root=seed_root, tenant_slug="acme_coffee")
        kb_repo.upsert_keywords(
            "acme_coffee",
            [
                {
                    "keyword": row["keyword"],
                    "search_intent": row["intent"],
                    "search_volume": row["volume"],
                    "cpc_usd": row["cpc"],
                    "volume_source": "THIRD_PARTY_ESTIMATE",
                    "cluster_id": "CL-001" if row["intent"] != "INFORMATIONAL" else "CL-002",
                }
                for row in seed_keywords
            ],
        )

        km_repo = KeywordMappingRepository(workspace_root=seed_root, tenant_slug="acme_coffee")
        km_repo.upsert_mapping(
            tenant_slug="acme_coffee",
            project_id="prj_acme_001",
            primary_keyword="buy commercial espresso machine",
            target_url="/services/commercial-espresso-machines",
            recommended_page_type="SERVICE_LANDING",
            search_intent="TRANSACTIONAL",
            search_volume=1800,
            secondary_keywords=["best espresso machine for cafe"],
            status="SUGGESTED",
        )

        task_repo = TaskRepository(workspace_root=seed_root, tenant_slug="acme_coffee")
        task_repo.create_task(
            tenant_slug="acme_coffee",
            project_id="prj_acme_001",
            title="Publish Commercial Espresso Machines Pillar Update",
            category="CONTENT",
            description="Apply updated H1/H2 comparison table on commercial machines category page.",
            priority="HIGH",
            related_keywords=["buy commercial espresso machine"],
            related_urls=["/services/commercial-espresso-machines"],
        )

        app_repo = ApprovalRepository(workspace_root=seed_root)
        app_repo.create_request(
            token="apr_acme_001",
            tenant_slug="acme_coffee",
            action_type="PUBLISH_URL_MIGRATION",
            payload={"summary": "Approve synthetic migration batch for acme_coffee"},
        )

        TargetingMatrixEngine(tenant_slug="acme_coffee", workspace_root=seed_root).build_and_export_deliverables()
        build_tenant_url_migration("acme_coffee", workspace_root=seed_root)
    finally:
        for key, old_val in (
            ("SERPTECT_DB_PATH", prev_db),
            ("SERPTECT_TENANTS_DIR", prev_tenants),
            ("PROD_DB_GUARD", prev_guard),
            ("SERPTECT_ENV", prev_env),
        ):
            if old_val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old_val


@pytest.fixture(scope="session")
def synthetic_seed_root(tmp_path_factory):
    """Builds clean synthetic seed files & SQLite DB once per pytest session."""
    seed_dir = tmp_path_factory.mktemp("serptect_seed")
    _build_seed_template(seed_dir)
    return seed_dir


@pytest.fixture(autouse=True)
def isolate_test_environment(tmp_path, monkeypatch, synthetic_seed_root):
    """
    Strictly isolates every single test from real production databases and tenants/.
    Copies the clean synthetic `acme_coffee` workspace into `tmp_path` and chdirs into it.
    """
    shutil.copytree(synthetic_seed_root / "data", tmp_path / "data", dirs_exist_ok=True)
    shutil.copytree(synthetic_seed_root / "tenants", tmp_path / "tenants", dirs_exist_ok=True)
    if (synthetic_seed_root / "skills").exists():
        shutil.copytree(synthetic_seed_root / "skills", tmp_path / "skills", dirs_exist_ok=True)

    test_db_path = tmp_path / "data" / "serptect.db"
    test_tenants_dir = tmp_path / "tenants"

    monkeypatch.setenv("SERPTECT_DB_PATH", str(test_db_path))
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(test_tenants_dir))
    monkeypatch.setenv("PROD_DB_GUARD", "1")
    monkeypatch.setenv("SERPTECT_ENV", "test")
    monkeypatch.chdir(tmp_path)

    yield
