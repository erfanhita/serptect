"""
Tests for Autonomous Research First capabilities:
- Google Suggest Live Mining
- Iranian Market Competitor Harvesting
- Shared Tools Browser Bridge & CDP diagnostics
- Direct Tenant Workspace Ingestion & Manifest Generation
- Conversational Operator Autonomous Research Intent & Execution
"""

import csv
import json
import pytest
from pathlib import Path

from core.research.suggest_harvester import GoogleSuggestHarvester
from core.research.competitor_harvester import CompetitorHarvester
from core.research.browser_bridge import SharedToolsBrowserBridge
from core.research.autonomous_researcher import AutonomousResearcher
from core.operator.engine import ConversationalOperator
from core.providers.provenance import DataProvenance


def test_suggest_harvester_fallback_offline():
    harvester = GoogleSuggestHarvester()
    # Offline mode using fallback
    records = harvester.harvest_keyword_universe(
        seed_topic="hiking backpack",
        max_total_queries=20,
        use_live_network=False
    )
    assert len(records) > 0
    for r in records:
        assert "keyword" in r
        assert r["data_provenance"] == DataProvenance.FIELD_OBSERVED.value
        # Strict provenance rule: NO fabricated volume or CPC
        assert r["search_volume"] is None
        assert r["cpc_usd"] is None
        assert r["intent"] in ["TRANSACTIONAL", "COMMERCIAL", "INFORMATIONAL", "NAVIGATIONAL"]


def test_suggest_harvester_intent_classification():
    harvester = GoogleSuggestHarvester()
    records = harvester.harvest_keyword_universe(
        seed_topic="hiking backpack",
        brand_tokens=["Deuter"],
        max_total_queries=25,
        use_live_network=False
    )
    kws = {r["keyword"]: r["intent"] for r in records}
    
    # "buy hiking backpack" should be TRANSACTIONAL
    assert kws.get("buy hiking backpack") == "TRANSACTIONAL"
    # "hiking backpack buying guide" should be INFORMATIONAL
    assert kws.get("hiking backpack buying guide") == "INFORMATIONAL"
    # "best hiking backpack" should be COMMERCIAL
    assert kws.get("best hiking backpack") == "COMMERCIAL"


def test_competitor_harvester_niche():
    harvester = CompetitorHarvester()
    competitors = harvester.discover_competitors(niche="mountaineering")
    assert len(competitors) >= 4
    
    domains = [c["domain"] for c in competitors]
    assert "alpine-gear.example.com" in domains
    assert "trail-supply.example.com" in domains
    assert "summit-pro.example.com" in domains

    brands = harvester.extract_niche_brand_entities(niche="mountaineering")
    assert "Deuter" in brands or "Osprey" in brands or "Petzl" in brands


def test_browser_bridge_status_offline():
    # Target invalid/closed port to simulate offline CDP
    bridge = SharedToolsBrowserBridge(cdp_url="http://127.0.0.1:59999/json")
    status = bridge.check_cdp_status()
    assert status["status"] == "CDP_OFFLINE"
    assert status["connected"] is False
    assert "launcher_script" in status
    assert len(status["active_tools"]) == 0


def test_browser_bridge_inspect_mock_tabs():
    bridge = SharedToolsBrowserBridge()
    mock_tabs = [
        {"url": "https://app.shared-tools.example.com/member", "title": "Shared Tools Dashboard"},
        {"url": "https://www.semrush.com/analytics/keywordoverview/", "title": "Semrush Keyword Overview"},
        {"url": "https://kwfinder.com/dashboard", "title": "KWFinder by Mangools"},
        {"url": "https://www.google.com", "title": "Google"},
    ]
    inspected = bridge._inspect_open_tabs(mock_tabs)
    assert inspected["connected"] is True
    assert inspected["is_authenticated"] is True
    assert len(inspected["active_tools"]) == 3
    tool_services = [t["service"] for t in inspected["active_tools"]]
    assert "shared_tools_portal" in tool_services
    assert "semrush" in tool_services
    assert "kwfinder" in tool_services


def test_autonomous_researcher_end_to_end(tmp_path):
    # Setup test workspace
    workspace = tmp_path / "seo_ws"
    workspace.mkdir()
    tenant_slug = "alborz_trek_test"
    tenant_data = workspace / "tenants" / tenant_slug / "data"
    tenant_data.mkdir(parents=True)

    researcher = AutonomousResearcher(workspace_root=workspace)
    res = researcher.run_autonomous_research(
        client_slug=tenant_slug,
        seed_topic="hiking backpack",
        brand_tokens=["AlpineGear"],
        max_keywords=30,
        use_live_network=False
    )

    assert res["status"] == "SUCCESS"
    assert res["total_keywords"] > 0
    assert res["clusters_count"] > 0
    assert len(res["competitors"]) >= 4

    # Verify keywords_seed.csv exists and has correct columns
    csv_file = tenant_data / "keywords_seed.csv"
    assert csv_file.exists()
    with open(csv_file, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        assert len(rows) == res["total_keywords"]
        for r in rows:
            assert r["data_provenance"] == DataProvenance.FIELD_OBSERVED.value
            # Must NOT fabricate volumes
            assert r["search_volume"] == "" or r["search_volume"] is None

    # Verify autonomous_research_findings.json
    manifest_file = tenant_data / "autonomous_research_findings.json"
    assert manifest_file.exists()
    manifest_data = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert manifest_data["client_slug"] == tenant_slug
    assert manifest_data["seed_topic"] == "hiking backpack"
    assert manifest_data["data_provenance_summary"]["FIELD_OBSERVED"] == len(rows)


def test_conversational_operator_autonomous_research_intent():
    phrases = [
        "autonomous research for hiking backpack",
        "auto keywords live research",
        "discover keywords without csv",
        "autonomous research for hiking backpacks",
    ]
    for p in phrases:
        intent, conf = ConversationalOperator.identify_intent(p)
        assert intent == "AUTONOMOUS_RESEARCH", f"Failed on phrase: {p}"
        assert conf >= 0.90


def test_conversational_operator_autonomous_research_dispatch(tmp_path):
    # Test dispatching through conversational operator
    workspace = Path.cwd()
    op = ConversationalOperator(workspace_root=workspace)
    # Target existing demo tenant acme_coffee
    msg = "Run autonomous research for hiking backpack on Acme Coffee Supply"
    res = op.process_chat_message(msg, active_slug="acme_coffee")
    
    assert res["status"] == "SUCCESS"
    assert res["client_slug"] == "acme_coffee"
    assert "research_results" in res
    assert "FIELD_OBSERVED" in res["message"]
    assert "Acme Coffee Supply" in res["message"]



def test_competitor_harvester_url_analysis_advertools():
    """Verifies deterministic URL hierarchy and taxonomy parsing with advertools."""
    urls = [
        "https://home-repair.example.com/samsung-refrigerators-repair/",
        "https://appliance-repair.example.com/services/samsung-fridge-repairs",
        "https://repair-hub.example.com/services/refrigerator-freezer/samsung",
        "https://mega-shop.example.com/product/sku-12345/running-shoes",
        "https://mag.example.com/blog/how-to-fix-fridge",
    ]
    analysis = CompetitorHarvester.analyze_url_structures(urls)
    assert analysis["total_urls"] == 5
    assert analysis["data_provenance"] == "FIELD_OBSERVED"
    assert "depth_distribution" in analysis
    assert "taxonomy_patterns" in analysis
    assert analysis["taxonomy_patterns"]["service_urls"] >= 2
    assert analysis["taxonomy_patterns"]["product_urls"] >= 1
    assert analysis["taxonomy_patterns"]["content_urls"] >= 1


def test_competitor_harvester_known_competitors_and_page_types():
    """Verifies client brief competitor ingestion and page type inference."""
    harvester = CompetitorHarvester()
    known = [
        "https://home-repair.example.com/services/washing-machine",
        "repair-hub.example.com/category/appliances",
        "https://brand-shop.example.com/brand/bosch",
    ]
    comps = harvester.discover_competitors(known_competitors=known)
    assert len(comps) == 3

    assert comps[0]["domain"] == "home-repair.example.com"
    assert comps[0]["page_type"] == "SERVICE_PAGE"
    assert comps[0]["detection_method"] == "CLIENT_BRIEF_SPECIFIED"
    assert comps[0]["data_provenance"] == "FIELD_OBSERVED"

    assert comps[1]["domain"] == "repair-hub.example.com"
    assert comps[1]["page_type"] == "CATEGORY_PAGE"

    assert comps[2]["domain"] == "brand-shop.example.com"
    assert comps[2]["page_type"] == "BRAND_PAGE"

    brands = harvester.extract_niche_brand_entities(known_competitors=known)
    assert "Home Repair" in brands
    assert "Repair Hub" in brands
