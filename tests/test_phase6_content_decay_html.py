"""
SerpTect — Phase 6 Unit Tests
Tests CompetitorContentAnalyzer (trafilatura + bm25s), HHI Cannibalization,
GSC Click Anomalies (Z-score) & Content Decay, Browser Bridge File Imports,
and HTML Dashboard Generator.
"""

import csv
from pathlib import Path
import pytest

from core.content.competitor_content_analyzer import CompetitorContentAnalyzer
from core.keywords.advanced_analyzer import AdvancedKeywordAnalyzer
from core.providers.gsc_provider import GSCProvider
from core.research.browser_bridge import SharedToolsBrowserBridge
from core.reporting.html_generator import HTMLDashboardGenerator
from core.intake.models import ProjectBrief, BusinessProfile, TechnicalContext, GovernanceLimits
from core.keywords.clusterer import KeywordCluster


def test_competitor_content_analyzer_bm25():
    """Tests CompetitorContentAnalyzer extraction, BM25 indexing and brief generation."""
    analyzer = CompetitorContentAnalyzer()

    sample_html = """
    <!DOCTYPE html>
    <html lang="fa">
    <head><title>راهنمای خرید کفش کوهنوردی</title></head>
    <body>
        <h1>بهترین مدل‌های کفش کوهنوردی در ایران</h1>
        <p>کفش کوهنوردی یکی از مهم‌ترین تجهیزات هر کوهنورد است. انتخاب صحیح سایز و زیره ویبرام اهمیت زیادی دارد.</p>
        <h2>نکات مهم در انتخاب کفش کوهنوردی سنگین</h2>
        <p>برای برنامه‌های زمستانه باید از کفش دوپوش یا تک‌پوش سنگین ضدآب با عایق گورتکس استفاده شود.</p>
        <h2>برندهای برتر کفش کوهنوردی در بازار ایران</h2>
        <p>لاوان، اسکارپا، بستارد و لوفا از معروف‌ترین گزینه‌ها هستند.</p>
        <h3>قیمت کفش کوهنوردی و شرایط گارانتی</h3>
        <p>قیمت‌ها با توجه به نرخ ارز متغیر است اما گارانتی تعمیر زیره ضروری است.</p>
    </body>
    </html>
    """

    # 1. Test extraction
    parsed = analyzer.extract_page_content(sample_html, url="https://example.com/hiking-shoes")
    assert len(parsed["headings"]["h2"]) == 2
    assert len(parsed["all_headings"]) >= 4
    assert any("نکات مهم" in h for h in parsed["all_headings"])
    assert any("برندهای برتر" in h for h in parsed["all_headings"])
    assert "کوهنوردی" in parsed["text"]
    assert parsed["word_count"] > 10

    # 2. Test BM25 ranking
    ranked = analyzer.rank_headings_bm25(parsed["all_headings"], "کفش کوهنوردی سنگین", top_k=3)
    assert len(ranked) >= 1
    assert any("سنگین" in r["heading"] for r in ranked)

    # 3. Test build_brief
    competitor_pages = [
        ("https://comp1.ir/shoes", sample_html),
        ("https://comp2.ir/gear", "<h2>راهنمای گورتکس و کرامپون خور</h2><p>توضیحات تکمیلی</p>")
    ]
    brief = analyzer.build_brief("کفش کوهنوردی", competitor_pages)
    assert brief["target_keyword"] == "کفش کوهنوردی"
    assert len(brief["recommended_h2_sections"]) >= 2
    assert "data_provenance" in brief
    assert brief["data_provenance"] == "FIELD_OBSERVED"


def test_cannibalization_hhi_calculation():
    """Tests Herfindahl-Hirschman Index calculation for keyword intent concentration."""
    # Case 1: High concentration + Intent conflict -> HIGH_CANNIBALIZATION_RISK
    # Case 2: Diverse keywords without conflict -> HEALTHY_DIVERSIFIED
    url_to_keywords = {
        "/shoes/hiking": [
            {"keyword": "خرید کفش کوهنوردی", "search_volume": 4000, "search_intent": "TRANSACTIONAL"},
            {"keyword": "کفش کوهنوردی چیست", "search_volume": 200, "search_intent": "INFORMATIONAL"},
        ],
        "/blog/guide": [
            {"keyword": f"مطلب {i}", "search_volume": 100, "search_intent": "INFORMATIONAL"}
            for i in range(10)
        ]
    }

    hhi_res = AdvancedKeywordAnalyzer.calculate_cannibalization_hhi(url_to_keywords)
    assert "/shoes/hiking" in hhi_res
    assert "/blog/guide" in hhi_res

    hiking_res = hhi_res["/shoes/hiking"]
    assert hiking_res["hhi_index"] > 2500
    assert hiking_res["risk_level"] == "HIGH_CANNIBALIZATION_RISK"
    assert "TRANSACTIONAL" in hiking_res["intents_targeted"]
    assert "INFORMATIONAL" in hiking_res["intents_targeted"]

    blog_res = hhi_res["/blog/guide"]
    assert blog_res["hhi_index"] <= 1500
    assert blog_res["risk_level"] == "HEALTHY_DIVERSIFIED"


def test_gsc_zscore_click_anomalies():
    """Tests Z-score click anomaly detection in GSCProvider."""
    # 13 normal days around 100 clicks, 1 spike day of 600 clicks
    daily_clicks = [
        {"date": "2026-10-01", "clicks": 100},
        {"date": "2026-10-02", "clicks": 102},
        {"date": "2026-10-03", "clicks": 98},
        {"date": "2026-10-04", "clicks": 101},
        {"date": "2026-10-05", "clicks": 99},
        {"date": "2026-10-06", "clicks": 100},
        {"date": "2026-10-07", "clicks": 101},
        {"date": "2026-10-08", "clicks": 100},
        {"date": "2026-10-09", "clicks": 98},
        {"date": "2026-10-10", "clicks": 102},
        {"date": "2026-10-11", "clicks": 100},
        {"date": "2026-10-12", "clicks": 99},
        {"date": "2026-10-13", "clicks": 101},
        {"date": "2026-10-14", "clicks": 600},
    ]

    anomalies = GSCProvider.detect_click_anomalies_zscore(daily_clicks, z_threshold=2.5)
    assert len(anomalies) == 1
    anomaly = anomalies[0]
    assert anomaly["date"] == "2026-10-14"
    assert anomaly["anomaly_type"] == "SPIKE"
    assert anomaly["z_score"] >= 2.5
    assert anomaly["data_provenance"] == "FIRST_PARTY_MEASURED"


def test_gsc_content_decay_detection():
    """Tests Content Decay detection comparing recent period with previous period."""
    current_pages = [
        {"page": "https://example.com/decayed-guide", "clicks": 60, "impressions": 1000, "position": 8.5},
        {"page": "https://example.com/stable-page", "clicks": 200, "impressions": 3000, "position": 3.2},
    ]
    previous_pages = [
        {"page": "https://example.com/decayed-guide", "clicks": 120, "impressions": 2000, "position": 3.0},
        {"page": "https://example.com/stable-page", "clicks": 205, "impressions": 3100, "position": 3.1},
    ]

    decayed = GSCProvider.detect_content_decay(
        current_period_rows=current_pages,
        prior_period_rows=previous_pages,
        clicks_drop_ratio=0.20,
        position_drop_threshold=2.0
    )

    assert len(decayed) == 1
    d = decayed[0]
    assert d["url"] == "https://example.com/decayed-guide"
    assert d["drop_percentage"] >= 50.0
    assert d["position_worsened_by"] >= 5.0
    assert d["data_provenance"] == "FIRST_PARTY_MEASURED"


def test_browser_bridge_fallback_import(tmp_path):
    """Tests SharedToolsBrowserBridge loading and parsing fallback import files."""
    bridge = SharedToolsBrowserBridge(workspace_root=tmp_path)
    client_slug = "test_client_import"
    imports_dir = tmp_path / "tenants" / client_slug / "imports"
    imports_dir.mkdir(parents=True, exist_ok=True)

    # 1. Empty imports folder
    res_empty = bridge.load_fallback_import_files(client_slug)
    assert res_empty["status"] == "NO_IMPORTS_FOUND"
    assert res_empty["total_records"] == 0

    # 2. Add Semrush keywords CSV
    kw_csv = imports_dir / "semrush_keywords.csv"
    with open(kw_csv, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Keyword", "Search Volume", "CPC", "Keyword Difficulty", "Intent"])
        writer.writerow(["کفش کوهنوردی سالامون", "3200", "0.85", "42.0", "Transactional"])
        writer.writerow(["کاپشن پر غاز کوهنوردی", "1500", "1.20", "55.5", "Commercial"])

    # 3. Add Ahrefs backlinks CSV
    bl_csv = imports_dir / "ahrefs_backlinks.csv"
    with open(bl_csv, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Source URL", "Target URL", "Anchor Text", "Domain Rating"])
        writer.writerow(["https://mag.ir/hiking-gear", "https://mysite.ir/shoes", "کفش کوهنوردی", "65"])

    # 4. Ingest via bridge
    res_loaded = bridge.load_fallback_import_files(client_slug)
    assert res_loaded["status"] == "LOADED"
    assert len(res_loaded["keywords"]) == 2
    assert len(res_loaded["backlinks"]) == 1
    assert res_loaded["keywords"][0]["keyword"] == "کفش کوهنوردی سالامون"
    assert res_loaded["keywords"][0]["search_volume"] == 3200
    assert res_loaded["keywords"][0]["data_provenance"] == "THIRD_PARTY_ESTIMATE"
    assert res_loaded["backlinks"][0]["source_url"] == "https://mag.ir/hiking-gear"
    assert res_loaded["backlinks"][0]["data_provenance"] == "THIRD_PARTY_ESTIMATE"


def test_html_dashboard_generator(tmp_path):
    """Tests HTMLDashboardGenerator produces a valid, rich standalone dashboard."""
    brief = ProjectBrief(
        project_id="PRJ-ALBORZ-TEST",
        client_slug="alpine_camp",
        created_at="2026-11-04",
        business_profile=BusinessProfile(
            brand_name_fa="البرز کمپ",
            brand_name_en="Alborz Camp",
            primary_domain="alborzcamp.com",
            business_models=["E-COMMERCE"],
            target_countries=["IR"]
        ),
        technical_context=TechnicalContext(),
        governance_limits=GovernanceLimits()
    )

    findings = [
        {
            "finding_id": "FIND-01",
            "url": "https://alborzcamp.com/broken",
            "severity": "CRITICAL",
            "category": "HTTP_STATUS",
            "issue_summary": "404 Not Found error on indexed landing page",
            "data_provenance": "FIELD_OBSERVED",
            "remediation_recommendation": "Restore page or 301 redirect to parent category."
        },
        {
            "finding_id": "FIND-02",
            "url": "https://alborzcamp.com",
            "severity": "LOW",
            "category": "GEO_CITABILITY",
            "issue_summary": "llms.txt file is missing",
            "data_provenance": "FIELD_OBSERVED",
            "remediation_recommendation": "Create llms.txt defining core entities."
        }
    ]

    clusters = [
        KeywordCluster(
            cluster_id="CLUST-01",
            cluster_name="کفش کوهنوردی",
            primary_intent="TRANSACTIONAL",
            total_volume=5200,
            avg_cpc=0.75,
            keyword_count=12,
            cannibalization_warnings=[]
        )
    ]

    qa_summary = {
        "qa_status": "PASSED",
        "findings_checked": len(findings),
        "keywords_checked": 12
    }

    geo_analysis = {
        "citability_score": 75,
        "citability_grade": "GOOD",
        "recommendations": ["Add Organization JSON-LD to root", "Deploy llms.txt at root"]
    }

    schema_audit = {
        "json_ld_types": ["WebSite", "Product"],
        "total_schemas_found": 2
    }

    llms_txt_status = {
        "exists": False
    }

    pagerank_summary = {
        "total_pages_analyzed": 10,
        "top_pages": [{"url": "https://alborzcamp.com/shoes", "pagerank_score": 0.25, "inbound_links": 8}],
        "orphan_pages": ["https://alborzcamp.com/isolated"]
    }

    output_file = tmp_path / "dashboard_report.html"
    res_path = HTMLDashboardGenerator.generate_dashboard(
        brief=brief,
        findings=findings,
        clusters=clusters,
        qa_summary=qa_summary,
        output_path=output_file,
        geo_analysis=geo_analysis,
        schema_audit=schema_audit,
        llms_txt_status=llms_txt_status,
        pagerank_summary=pagerank_summary
    )

    assert res_path.exists()
    content = res_path.read_text(encoding="utf-8")
    assert "البرز کمپ" in content
    assert "alborzcamp.com" in content
    assert "FIND-01" in content
    assert "CRITICAL" in content
    assert "CLUST-01" in content
    assert "75" in content
    assert "FIRST_PARTY_MEASURED" in content
    assert "FIELD_OBSERVED" in content
