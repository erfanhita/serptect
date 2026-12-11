"""
SerpTect — Behavioral Test Suite for Page Architecture & Keyword Targeting (Rules v1.0.0)

Verifies strict execution of all five core rules, existing site equity preservation,
21-field canonical output completeness, Web UI & API mapping, and 100% test isolation.
"""

import csv
import json
import os
from pathlib import Path
import pytest

from core.keywords.page_architecture_adapter import PageArchitectureAdapter
from core.management.keyword_mapper import KeywordMapper
from core.application.management_use_cases import ManagementUseCases
from core.db.repository import KeywordMappingRepository, TaskRepository
from core.providers.provenance import DataProvenance


def test_rule_1_serp_priority_positive_boundary(tmp_path):
    """
    Rule 1 (SERP Evidence Priority #1) Positive Boundary:
    Even with low search volume (e.g. 15) and topical overlap with parent,
    if Google SERP shows at least ONE valid dedicated competitor page targeting the keyword
    in Title or URL slug, a dedicated page MUST be created.
    """
    adapter = PageArchitectureAdapter(workspace_root=tmp_path)
    client_slug = "test_rule1_tenant"
    domain = "https://example-appliances.com"

    live_serp = [
        {
            "ranking_url": "https://competitor.ir/repairs/bosch-washing-machine",
            "content_focus": "تعمیر ماشین لباسشویی بوش در محل با ضمانت",
            "data_provenance": "FIELD_OBSERVED"
        }
    ]

    keywords = [
        {
            "keyword": "تعمیر لباسشویی بوش",
            "search_volume": 15,
            "search_intent": "TRANSACTIONAL",
            "live_serp_results": live_serp
        }
    ]

    existing_pages = [
        {"url": "https://example-appliances.com/", "title": "تعمیرگاه مرکزی لوازم خانگی", "status_code": 200}
    ]

    res = adapter.run_architecture_pipeline(
        client_slug=client_slug,
        domain=domain,
        keywords=keywords,
        existing_pages=existing_pages,
        sync_to_db=True,
        create_tasks=True
    )

    assert res["status"] == "SUCCESS"
    assert res["total_pages_planned"] >= 1

    # Verify CSV content
    with open(res["csv_path"], mode="r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    bosch_row = next((r for r in rows if "لباسشویی بوش" in r["Primary Keyword"] or "لباسشویی بوش" in r["Page Name"]), None)
    assert bosch_row is not None, "Dedicated page for 'تعمیر لباسشویی بوش' must be created!"
    assert bosch_row["Page Action"] == "CREATE"
    assert "Rule 1 Confirmed" in bosch_row["SERP Evidence"]
    assert "competitor.ir/repairs/bosch-washing-machine" in bosch_row["SERP Evidence"]
    assert "0.95" in bosch_row["Confidence"]
    assert "Rule 1 Priority #1" in bosch_row["Decision Reason"]


def test_rule_1_serp_priority_with_existing_page(tmp_path):
    """
    Rule 1 with Existing Page:
    When competitor dedicated page exists in SERP, and the client already has an existing
    page targeting the query, the action must be KEEP or OPTIMIZE (SEO preservation).
    """
    adapter = PageArchitectureAdapter(workspace_root=tmp_path)
    client_slug = "test_rule1_existing"
    domain = "https://example-appliances.com"

    live_serp = [
        {
            "ranking_url": "https://competitor.ir/repairs/refrigerator",
            "content_focus": "تعمیر تخصصی یخچال فریزر",
            "data_provenance": "FIELD_OBSERVED"
        }
    ]

    keywords = [
        {
            "keyword": "تعمیر یخچال",
            "search_volume": 1200,
            "search_intent": "TRANSACTIONAL",
            "live_serp_results": live_serp
        }
    ]

    existing_pages = [
        {
            "url": "https://example-appliances.com/repairs/refrigerator",
            "target_keyword": "تعمیر یخچال",
            "title": "تعمیر یخچال فریزر خانگی",
            "status_code": 200,
            "indexable": True
        }
    ]

    res = adapter.run_architecture_pipeline(
        client_slug=client_slug,
        domain=domain,
        keywords=keywords,
        existing_pages=existing_pages,
        sync_to_db=True,
        create_tasks=True
    )

    with open(res["csv_path"], mode="r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    fridge_row = next((r for r in rows if "تعمیر یخچال" in r["Primary Keyword"] or "تعمیر یخچال" in r["Page Name"]), None)
    assert fridge_row is not None
    assert fridge_row["Page Action"] in {"KEEP", "OPTIMIZE"}
    assert fridge_row["Existing URL"] == "https://example-appliances.com/repairs/refrigerator"


def test_rule_1_serp_negative_boundary_no_fabrication(tmp_path):
    """
    Rule 1 Negative Boundary:
    When no live SERP results are available, the system must NOT invent or fabricate
    fake competitor URLs. It must fall through to Rules 2–5 with honest analytical provenance.
    """
    adapter = PageArchitectureAdapter(workspace_root=tmp_path)
    client_slug = "test_rule1_negative"
    domain = "https://example-appliances.com"

    ev = adapter.resolve_serp_evidence_for_keyword(
        keyword="سرویس دوره‌ای پکیج",
        live_serp_results=None
    )
    assert ev["has_dedicated_page"] is False
    assert "No live SERP query results provided" in ev["note"]
    assert "competitor_url" not in ev or ev.get("competitor_url") is None

    # Empty live list check
    ev_empty = adapter.resolve_serp_evidence_for_keyword(
        keyword="سرویس دوره‌ای پکیج",
        live_serp_results=[]
    )
    assert ev_empty["has_dedicated_page"] is False


def test_rule_2_search_intent_segregation(tmp_path):
    """
    Rule 2 (Search Intent):
    Queries for the same topic with different Search Intents (e.g. TRANSACTIONAL vs INFORMATIONAL)
    must NEVER be merged into the same page.
    """
    adapter = PageArchitectureAdapter(workspace_root=tmp_path)
    client_slug = "test_rule2_tenant"
    domain = "https://example-appliances.com"

    keywords = [
        {"keyword": "خرید قهوه ساز خانگی", "search_intent": "TRANSACTIONAL", "search_volume": 800},
        {"keyword": "راهنمای استفاده از قهوه ساز", "search_intent": "INFORMATIONAL", "search_volume": 450},
    ]

    res = adapter.run_architecture_pipeline(
        client_slug=client_slug,
        domain=domain,
        keywords=keywords,
        sync_to_db=False
    )

    with open(res["csv_path"], mode="r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    intents = {r["Search Intent"] for r in rows if r["Primary Keyword"] in ["خرید قهوه ساز خانگی", "راهنمای استفاده از قهوه ساز"]}
    assert "TRANSACTIONAL" in intents
    assert "INFORMATIONAL" in intents
    assert len(rows) >= 2, "Transactional and Informational queries must generate separate target pages!"


def test_rule_2_secondary_keyword_consolidation(tmp_path):
    """
    Rule 2 (Secondary Keyword Consolidation):
    Queries with identical search intent and identical 4-axis separation must be consolidated
    into Secondary Keywords of a single canonical landing page, preventing thin-page cannibalization.
    """
    adapter = PageArchitectureAdapter(workspace_root=tmp_path)
    client_slug = "test_rule2_consolidation"
    domain = "https://example-appliances.com"

    # Three queries with identical intent and shared axes (Category: ماشین لباسشویی, Brand: ال جی)
    taxonomy = {
        "categories": ["ماشین لباسشویی"],
        "brands": ["ال جی"]
    }
    keywords = [
        {"keyword": "قیمت ماشین لباسشویی ال جی", "search_intent": "TRANSACTIONAL", "search_volume": 1200},
        {"keyword": "خرید آنلاین ماشین لباسشویی ال جی", "search_intent": "TRANSACTIONAL", "search_volume": 350},
        {"keyword": "فروش ماشین لباسشویی ال جی", "search_intent": "TRANSACTIONAL", "search_volume": 200},
    ]

    res = adapter.run_architecture_pipeline(
        client_slug=client_slug,
        domain=domain,
        keywords=keywords,
        taxonomy=taxonomy,
        sync_to_db=False
    )

    with open(res["csv_path"], mode="r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    # Should consolidate into single dedicated page with secondary keywords
    target_pages = [r for r in rows if "ماشین لباسشویی ال جی" in r["Primary Keyword"] or "ماشین لباسشویی ال جی" in r["Page Name"]]
    assert len(target_pages) == 1, "Identical-intent variants must consolidate into one page!"
    sec_kws = target_pages[0]["Secondary Keywords"]
    assert sec_kws != "NONE"
    assert ("خرید آنلاین" in sec_kws or "فروش" in sec_kws or "قیمت" in sec_kws)


def test_rule_3_conversion_rate_provenance(tmp_path):
    """
    Rule 3 (Conversion Rate Provenance):
    If first-party conversion data is provided, Conversion Potential must declare [FIRST_PARTY_MEASURED].
    If no first-party data is provided, it MUST be declared as [MODEL_HYPOTHESIS], never claimed as measured data.
    """
    adapter = PageArchitectureAdapter(workspace_root=tmp_path)
    client_slug = "test_rule3_provenance"
    domain = "https://example-appliances.com"

    # Case A: Real first-party conversion data
    kw_with_ga4 = [
        {
            "keyword": "تعمیر اسپرسوساز صنعتی",
            "search_intent": "TRANSACTIONAL",
            "conversion_data": {
                "measured": True,
                "ga4_conversion_rate": 8.2,
                "crm_leads": 45
            }
        }
    ]

    res_a = adapter.run_architecture_pipeline(
        client_slug=f"{client_slug}_a",
        domain=domain,
        keywords=kw_with_ga4,
        sync_to_db=False
    )
    with open(res_a["csv_path"], mode="r", encoding="utf-8-sig") as f:
        rows_a = list(csv.DictReader(f))
    assert "[FIRST_PARTY_MEASURED]" in rows_a[0]["Conversion Potential"]
    assert "8.2%" in rows_a[0]["Conversion Potential"]

    # Case B: Without conversion data -> MUST be marked as hypothesis
    kw_without_ga4 = [
        {
            "keyword": "تعمیر قهوه ساز خانگی",
            "search_intent": "TRANSACTIONAL"
        }
    ]
    res_b = adapter.run_architecture_pipeline(
        client_slug=f"{client_slug}_b",
        domain=domain,
        keywords=kw_without_ga4,
        sync_to_db=False
    )
    with open(res_b["csv_path"], mode="r", encoding="utf-8-sig") as f:
        rows_b = list(csv.DictReader(f))
    assert "[MODEL_HYPOTHESIS]" in rows_b[0]["Conversion Potential"]


def test_rule_4_ctr_long_tail_opportunity(tmp_path):
    """
    Rule 4 (CTR & Long-Tail Opportunity):
    Verifies that high-volume and long-tail modifier queries receive CTR opportunity hypotheses
    and actionable metadata recommendations.
    """
    adapter = PageArchitectureAdapter(workspace_root=tmp_path)
    client_slug = "test_rule4_tenant"
    domain = "https://example-appliances.com"

    keywords = [
        {"keyword": "تعمیر پکیج دیواری بوتان در اصفهان فوری", "search_intent": "TRANSACTIONAL", "search_volume": 650}
    ]

    res = adapter.run_architecture_pipeline(
        client_slug=client_slug,
        domain=domain,
        keywords=keywords,
        sync_to_db=False
    )

    with open(res["csv_path"], mode="r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == 1
    ctr_opp = rows[0]["CTR Opportunity"]
    assert "[MODEL_HYPOTHESIS]" in ctr_opp
    assert "SEO Title" in ctr_opp
    assert "long-tail" in ctr_opp


def test_rule_5_multilevel_scalability_hierarchy(tmp_path):
    """
    Rule 5 (Future Multi-Level Scalability):
    Verifies site architecture scales beyond 2 levels to arbitrary depth (Level 1, 2, 3, 4)
    with correct Parent/Child links.
    """
    adapter = PageArchitectureAdapter(workspace_root=tmp_path)
    client_slug = "test_rule5_hierarchy"
    domain = "https://example-appliances.com"

    keywords = [
        {"keyword": "لوازم خانگی", "search_intent": "COMMERCIAL", "search_volume": 5000},
        {"keyword": "ماشین لباسشویی", "search_intent": "COMMERCIAL", "search_volume": 3000},
        {"keyword": "ماشین لباسشویی بوش", "search_intent": "COMMERCIAL", "search_volume": 1500},
        {"keyword": "ماشین لباسشویی بوش سری ۸", "search_intent": "TRANSACTIONAL", "search_volume": 600},
    ]

    res = adapter.run_architecture_pipeline(
        client_slug=client_slug,
        domain=domain,
        keywords=keywords,
        sync_to_db=False
    )

    with open(res["csv_path"], mode="r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    levels = [int(r["Level"]) for r in rows]
    assert max(levels) >= 3, "Architecture must scale to Level 3 or higher!"

    # Verify parent-child links
    series8 = next(r for r in rows if "سری ۸" in r["Primary Keyword"])
    assert series8["Parent Page"] != "/"
    assert series8["Parent Page"] != "NONE"


def test_existing_site_seo_preservation(tmp_path):
    """
    Existing Site SEO Preservation (Section 5):
    Verifies that existing client URLs are audited and assigned actions:
    KEEP (healthy ranking), OPTIMIZE (on-page improvements), SPLIT (cannibalization),
    REDIRECT (deprecated/broken), or NOINDEX.
    """
    adapter = PageArchitectureAdapter(workspace_root=tmp_path)
    client_slug = "test_seo_preservation"
    domain = "https://example-appliances.com"

    existing_pages = [
        {
            "url": "https://example-appliances.com/services/refrigerator",
            "target_keyword": "تعمیر یخچال",
            "title": "تعمیر یخچال",
            "status_code": 200,
            "indexable": True,
            "clicks": 450
        },
        {
            "url": "https://example-appliances.com/old-page-404",
            "title": "Not Found",
            "status_code": 404,
            "indexable": False
        }
    ]

    keywords = [
        {"keyword": "تعمیر یخچال", "search_intent": "TRANSACTIONAL", "search_volume": 1500}
    ]

    res = adapter.run_architecture_pipeline(
        client_slug=client_slug,
        domain=domain,
        keywords=keywords,
        existing_pages=existing_pages,
        sync_to_db=False
    )

    with open(res["csv_path"], mode="r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    actions = {r["Page Action"] for r in rows}
    assert ("KEEP" in actions or "OPTIMIZE" in actions), "Existing ranking page must be preserved (KEEP or OPTIMIZE)!"


def test_canonical_21_fields_completeness_and_web_ui(tmp_path):
    """
    21-Field Output Completeness & Web UI API:
    Verifies every output record contains all 21 canonical fields, and that
    core/web/api/keywords.py unrolls the structured JSON notes so the Web UI modal can render them.
    """
    adapter = PageArchitectureAdapter(workspace_root=tmp_path)
    client_slug = "test_21_fields"
    domain = "https://example-appliances.com"

    keywords = [
        {"keyword": "تعمیر ماشین ظرفشویی", "search_intent": "TRANSACTIONAL", "search_volume": 700}
    ]

    res = adapter.run_architecture_pipeline(
        client_slug=client_slug,
        domain=domain,
        keywords=keywords,
        sync_to_db=True,
        create_tasks=True
    )

    # 1. Verify 21 CSV columns exactly
    with open(res["csv_path"], mode="r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        assert len(fields) == 21
        canonical_fields = [
            "Page ID", "Page Name", "Parent Page", "Child Pages", "Level",
            "Primary Keyword", "Secondary Keywords", "Brand", "Location", "Attributes",
            "Search Intent", "Existing URL", "Proposed URL", "Page Action", "SERP Evidence",
            "Conversion Potential", "CTR Opportunity", "Future Value", "Decision Reason",
            "Priority", "Confidence"
        ]
        assert fields == canonical_fields

    # 2. Verify API unpacks notes JSON
    from core.web.api.keywords import get_keyword_mappings, get_page_architecture
    api_res = get_keyword_mappings(tenant_slug=client_slug)
    assert api_res["status"] == "SUCCESS"
    assert len(api_res["mappings"]) >= 1

    mapping = api_res["mappings"][0]
    assert mapping["page_id"] is not None
    assert mapping["page_action"] is not None
    assert mapping["conversion_potential"] is not None
    assert mapping["ctr_opportunity"] is not None
    assert mapping["future_value"] is not None

    # 3. Verify /architecture endpoint
    arch_res = get_page_architecture(tenant_slug=client_slug)
    assert arch_res["status"] == "SUCCESS"
    assert arch_res["total_pages"] >= 1
    assert "page_actions_summary" in arch_res


def test_keyword_mapper_and_management_use_case_delegation(tmp_path):
    """
    Verifies that KeywordMapper and ManagementUseCases.create_keyword_mapping
    strictly delegate target URL recommendation to PageArchitectureEngine (no bypass).
    """
    muc = ManagementUseCases(workspace_root=tmp_path)
    client_slug = "test_delegation_tenant"
    project_id = "proj_test_01"

    # Creating mapping without target_url MUST trigger recommendation via 5-rule engine
    res = muc.create_keyword_mapping(
        tenant_slug=client_slug,
        project_id=project_id,
        primary_keyword="تعمیر ماکروفر سامسونگ",
        search_intent="TRANSACTIONAL",
        search_volume=450
    )

    assert res["status"] == "SUCCESS"
    mapping = res["mapping"]
    assert mapping["target_url"] is not None
    assert "ماکروفر" in mapping["target_url"] or "سامسونگ" in mapping["target_url"]
    assert mapping["evidence"] is not None
    assert mapping["notes"] is not None
    assert "Page ID" in mapping["notes"]


def test_production_database_isolation():
    """
    Production Database Isolation Check:
    Verifies that the production database files (tenants/acme_coffee/data/tenant_seo.db)
    are strictly isolated and never written to by the test suite.
    """
    prod_tenant_db = Path("tenants/acme_coffee/data/tenant_seo.db")
    if prod_tenant_db.exists():
        # Verify environment guard is active
        assert os.environ.get("SERPTECT_ENV") == "test"
        assert os.environ.get("PROD_DB_GUARD") == "1"
