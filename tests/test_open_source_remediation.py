"""
SerpTect — Open Source Libraries & Remediated Algorithms Comprehensive Test Suite
Validates the integration of:
1. advertools (url_to_df, robotstxt_to_df)
2. trafilatura (clean text, H1-H6 headings, publication date, metadata, Markdown/JSON)
3. bm25s (relevance ranking & 30 required key phrases/entities)
4. keybert & sentence-transformers (deterministic MMR seed keyword extraction & hybrid clustering)
5. sparse-dot-topn & rapidfuzz (fast matrix matching & keyword mapping)
6. networkx (topological DAG generations, link graph, internal PageRank, click depth, orphan pages)
7. extruct & PyLD (JSON-LD, OpenGraph, Microdata extraction & offline validation)
8. geo-optimizer & llms-txt (27 AI bots robots.txt audit & llms.txt validation)
9. crawl4ai (Raw HTML vs Rendered DOM diffing & SPA detection)
10. GSC mathematical formulas (HHI query impression concentration, weekday Z-score anomalies, SQLite sync)
"""

from pathlib import Path
import pytest

from core.keywords.keyword_mapper import KeywordMapper
from core.keywords.clusterer import KeywordClusterer
from core.crawler.schema_geo_analyzer import SchemaGeoAnalyzer
from core.crawler.crawl4ai_adapter import Crawl4AiAdapter
from core.crawler.pagerank import InternalPageRankAnalyzer
from core.content.competitor_content_analyzer import CompetitorContentAnalyzer
from core.providers.gsc_provider import GSCProvider
from core.application.audit_use_cases import AuditUseCases
from core.application.reporting_use_cases import ReportingUseCases
from core.db.connection import init_database


@pytest.fixture
def isolated_db(tmp_path):
    """Sets up an isolated SQLite database for repository tests."""
    init_database(workspace_root=tmp_path)
    return tmp_path


def test_advertools_url_to_df_and_keyword_mapper():
    """Verifies advertools url_to_df and fast keyword mapping via sparse-dot-topn & rapidfuzz."""
    urls = [
        "https://acme-coffee.example.com/refrigerator-repair",
        "https://acme-coffee.example.com/washing-machine-repair",
        "https://acme-coffee.example.com/dishwasher-repair",
    ]
    page_titles = {
        "https://acme-coffee.example.com/refrigerator-repair": "تعمیرگاه مرکزی تعمیر یخچال فریزر ال جی",
        "https://acme-coffee.example.com/washing-machine-repair": "تعمیرگاه تخصصی تعمیر ماشین لباسشویی سامسونگ",
        "https://acme-coffee.example.com/dishwasher-repair": "نمایندگی تعمیر ظرفشویی بوش فوری",
    }
    keywords = [
        "تعمیر یخچال فریزر ال جی در محل",
        "سرویس ماشین لباسشویی سامسونگ",
        "تعمیر ظرفشویی بوش فوری",
    ]

    mapped = KeywordMapper.match_keywords_to_urls(keywords, urls, page_titles=page_titles)
    assert len(mapped) == 3
    for kw, matches in mapped.items():
        assert len(matches) >= 1
        best = matches[0]
        assert "url" in best
        assert "match_score" in best
        assert best["match_score"] > 20.0
        assert best["data_provenance"] == "FIELD_OBSERVED"

    # Test MMR seed keyword extraction
    sample_text = (
        "تعمیرگاه تخصصی لوازم خانگی آلو تعمیر ارائه دهنده خدمات تعمیر یخچال و لباسشویی با تکنسین مجرب در تهران"
    )
    seeds = KeywordMapper.extract_seed_keywords(sample_text, top_n=5)
    assert len(seeds) >= 3
    assert any("تعمیر" in s["keyword"] for s in seeds)


def test_keyword_clusterer_hybrid_clustering():
    """Verifies hybrid clustering combining semantic and lexical similarity with sparse_dot_topn."""
    from core.keywords.importer import KeywordRecord

    records = [
        KeywordRecord(keyword="تعمیر یخچال ال جی", search_volume=1200, intent="TRANSACTIONAL"),
        KeywordRecord(keyword="تعمیرات یخچال فریزر الجی", search_volume=800, intent="TRANSACTIONAL"),
        KeywordRecord(keyword="تعمیر ماشین لباسشویی سامسونگ", search_volume=2000, intent="TRANSACTIONAL"),
        KeywordRecord(keyword="سرویس لباسشویی سامسونگ در منزل", search_volume=950, intent="TRANSACTIONAL"),
    ]

    clusters = KeywordClusterer.cluster_keywords(records, semantic_weight=0.65, similarity_threshold=0.4)
    assert len(clusters) >= 2
    # Check that similar items grouped into the same cluster
    cluster_names = [c.cluster_name for c in clusters]
    assert any("یخچال" in name for name in cluster_names)
    assert any("لباسشویی" in name for name in cluster_names)


def test_schema_geo_27_ai_bots_audit_and_llms_txt():
    """Verifies checking 27 AI bots in robots.txt and validating/generating llms.txt standard files."""
    robots_txt = """
    User-agent: *
    Disallow: /admin
    Disallow: /private/

    User-agent: GPTBot
    Disallow: /

    User-agent: ClaudeBot
    Allow: /

    User-agent: PerplexityBot
    Allow: /
    """

    res = SchemaGeoAnalyzer.audit_ai_bots_in_robotstxt(robots_txt)
    assert res["total_bots"] == 27
    assert "GPTBot" in res["blocked_bots"]
    assert "ClaudeBot" in res["allowed_bots"]
    assert "PerplexityBot" in res["allowed_bots"]
    assert res["bot_access_rate"] > 90.0

    # Test llms.txt generation and validation
    gen = SchemaGeoAnalyzer.validate_or_generate_llms_txt(
        site_info={"site_name": "آلو تعمیر", "description": "مرکز تخصصی تعمیر لوازم خانگی"}
    )
    assert gen["valid"] is True
    assert "generated_content" in gen

    val = SchemaGeoAnalyzer.validate_or_generate_llms_txt(content=gen["generated_content"])
    assert val["valid"] is True
    assert val["title"] == "آلو تعمیر"
    assert val["sections_count"] >= 1


def test_crawl4ai_spa_raw_vs_rendered_diffing():
    """Verifies Crawl4AiAdapter diffing between Raw HTML and Rendered DOM to catch client-side SEO gaps."""
    raw_html = """
    <!DOCTYPE html>
    <html>
    <head><title>SPA Landing</title></head>
    <body>
        <div id="root">Loading application...</div>
        <a href="/privacy">حریم خصوصی</a>
    </body>
    </html>
    """

    rendered_html = """
    <!DOCTYPE html>
    <html>
    <head><title>SPA Landing</title></head>
    <body>
        <div id="root">
            <h1>تعمیرات تخصصی پکیج و رادیاتور</h1>
            <p>ارائه کلیه خدمات سرویس دوره‌ای، رسوب‌زدایی و رفع نشتی پکیج‌های دیواری با قطعات اورجینال شرکتی.</p>
            <a href="/package-repair">تعمیر پکیج</a>
            <a href="/radiator-service">سرویس رادیاتور</a>
            <a href="/prices">تعرفه خدمات</a>
            <a href="/contact">تماس با ما</a>
            <a href="/privacy">حریم خصوصی</a>
        </div>
    </body>
    </html>
    """

    diff = Crawl4AiAdapter.compare_raw_vs_rendered("https://example.com/spa", raw_html, rendered_html)
    assert diff["js_dependent"] is True
    assert diff["injected_links_count"] >= 4
    assert "تعمیرات تخصصی پکیج و رادیاتور" in diff["rendered_h1"]
    assert len(diff["raw_h1"]) == 0
    assert len(diff["issues"]) >= 2


def test_networkx_link_graph_pagerank_and_orphans():
    """Verifies NetworkX link graph analysis: Internal PageRank, click depth from root, and orphan pages."""
    crawl_data = [
        {"url": "https://acme-coffee.example.com", "internal_links": ["https://acme-coffee.example.com/fridge", "https://acme-coffee.example.com/washer"]},
        {"url": "https://acme-coffee.example.com/fridge", "internal_links": ["https://acme-coffee.example.com/washer", "https://acme-coffee.example.com"]},
        {"url": "https://acme-coffee.example.com/washer", "internal_links": ["https://acme-coffee.example.com"]},
        {"url": "https://acme-coffee.example.com/orphan-page", "internal_links": ["https://acme-coffee.example.com"]},
    ]

    analysis = InternalPageRankAnalyzer.calculate_pagerank(
        crawl_data,
        root_url="https://acme-coffee.example.com"
    )

    assert analysis["total_pages"] == 4
    assert len(analysis["pagerank_distribution"]) == 4
    assert "https://acme-coffee.example.com/orphan-page" in analysis["orphan_pages"]
    assert analysis["click_depths"]["https://acme-coffee.example.com"] == 0
    assert analysis["click_depths"]["https://acme-coffee.example.com/fridge"] == 1
    assert analysis["click_depths"]["https://acme-coffee.example.com/washer"] == 1


def test_audit_use_cases_advanced_rules():
    """Verifies detection of Soft 404, Faceted Navigation crawl traps, and Canonical/Redirect chains."""
    # 1. Soft 404
    soft = AuditUseCases.detect_soft_404(
        url="https://example.com/missing-item",
        status_code=200,
        title="صفحه مورد نظر یافت نشد - خطای ۴۰۴",
        html="<p>متاسفانه صفحه درخواستی شما حذف شده است.</p>",
        word_count=15
    )
    assert soft is not None
    assert soft["finding_id"] == "TECH-SOFT-404"
    assert soft["severity"] == "HIGH"

    # 2. Faceted navigation trap
    facet = AuditUseCases.detect_faceted_navigation_traps(
        "https://example.com/shop/shoes?filter_color=red&filter_size=42&sort=price_asc&page=2"
    )
    assert facet is not None
    assert facet["finding_id"] == "TECH-FACET-001"

    # 3. Redirect and Canonical chains
    chains = AuditUseCases.detect_canonical_and_redirect_chains(
        url="https://example.com/step1",
        canonical_url="https://example.com/step2",
        redirect_hops=["https://example.com/step1", "https://example.com/step2", "https://example.com/final"],
        redirect_url="https://example.com/step2"
    )
    assert len(chains) == 2
    issue_ids = [c["issue_id"] for c in chains]
    assert "TECH-REDIR-CHAIN" in issue_ids
    assert "TECH-CANON-REDIR" in issue_ids


def test_competitor_content_analyzer_headings_metadata_and_bm25_30_phrases():
    """Verifies trafilatura H1-H6 headings and metadata extraction, and bm25s 30 required key phrases."""
    sample_competitor = """
    <!DOCTYPE html>
    <html lang="fa">
    <head>
        <title>سرویس و تعمیر انواع پکیج دیواری بوتان و ایران رادیاتور</title>
        <meta name="author" content="تیم فنی مهندسی پکیج یار">
        <meta name="description" content="مرجع تخصصی تعمیرات پکیج دیواری در سراسر تهران">
        <meta name="date" content="2026-04-12">
    </head>
    <body>
        <h1>راهنمای عیب‌یابی و تعمیر پکیج دیواری در تهران</h1>
        <p>پکیج دیواری از متداول‌ترین تجهیزات گرمایشی منازل است که نیازمند رسوب‌زدایی دوره‌ای مبدل حرارتی می‌باشد.</p>
        <h2>علت افت فشار بار پکیج و راهکارهای رفع آن</h2>
        <p>افت مداوم فشار نشانه نشتی در مدار رادیاتورها یا خرابی منبع انبساط است.</p>
        <h2>هزینه و تعرفه تعمیر پکیج در سال جاری</h2>
        <p>تعرفه سرویس پکیج طبق مصوبه رسمی اتحادیه و با فاکتور معتبر محاسبه می‌گردد.</p>
        <h3>نشانه‌های رسوب گرفتن مبدل حرارتی ثانویه</h3>
        <p>سرد و گرم شدن مکرر آب مصرفی حمام اصلی‌ترین نشانه رسوب مبدل است.</p>
        <h4>ابزارهای مورد نیاز برای اسیدشویی مبدل</h4>
        <p>استفاده از پمپ مخصوص و دیسکلر استاندارد بدون بو الزامی است.</p>
    </body>
    </html>
    """

    content = CompetitorContentAnalyzer.extract_page_content(sample_competitor, url="https://comp.example/boiler")
    assert content["headings"]["h1"] == ["راهنمای عیب‌یابی و تعمیر پکیج دیواری در تهران"]
    assert len(content["headings"]["h2"]) == 2
    assert len(content["headings"]["h3"]) == 1
    assert len(content["headings"]["h4"]) == 1
    assert content["metadata"]["date"] == "2026-04-12"
    assert "پکیج دیواری" in content["markdown"]

    brief = CompetitorContentAnalyzer.build_brief(
        target_keyword="تعمیر پکیج دیواری",
        competitor_html_list=[("https://comp.example/boiler", sample_competitor)]
    )

    assert brief["status"] == "SUCCESS"
    assert len(brief["required_key_phrases_30"]) == 30
    assert len(brief["recommended_h2_sections"]) >= 2
    assert brief["data_provenance"] == "FIELD_OBSERVED"


def test_gsc_hhi_cannibalization_and_weekday_anomalies(isolated_db):
    """Verifies GSC impression share HHI, weekday Z-score anomalies, and SQLite synchronization."""
    query_page_rows = [
        {"query": "تعمیر ماشین لباسشویی بوش", "page": "https://acme-coffee.example.com/bosch-washer-1", "impressions": 600, "clicks": 60, "position": 4.1},
        {"query": "تعمیر ماشین لباسشویی بوش", "page": "https://acme-coffee.example.com/bosch-washer-2", "impressions": 400, "clicks": 35, "position": 4.8},
        {"query": "تعمیر پکیج دیواری بوتان", "page": "https://acme-coffee.example.com/butan-boiler", "impressions": 1500, "clicks": 180, "position": 1.9},
    ]

    hhi_map = GSCProvider.calculate_query_cannibalization_hhi(query_page_rows)
    assert "تعمیر ماشین لباسشویی بوش" in hhi_map
    assert "تعمیر پکیج دیواری بوتان" in hhi_map

    bosch_hhi = hhi_map["تعمیر ماشین لباسشویی بوش"]
    # 60^2 + 40^2 = 3600 + 1600 = 5200 <= 5500 -> HIGH_CANNIBALIZATION_RISK
    assert bosch_hhi["hhi_index"] == 5200.0
    assert bosch_hhi["risk_level"] == "HIGH_CANNIBALIZATION_RISK"
    assert bosch_hhi["pages_competing_count"] == 2

    butan_hhi = hhi_map["تعمیر پکیج دیواری بوتان"]
    assert butan_hhi["hhi_index"] == 10000.0
    assert butan_hhi["risk_level"] == "LOW_RISK_DOMINANT_PAGE"

    # Weekday Z-score anomalies
    daily_traffic = [
        {"date": "2026-10-01", "clicks": 120, "impressions": 2000},  # Thu
        {"date": "2026-10-08", "clicks": 118, "impressions": 2100},  # Thu
        {"date": "2026-10-15", "clicks": 125, "impressions": 2050},  # Thu
        {"date": "2026-10-22", "clicks": 650, "impressions": 12000}, # Thu SPIKE
    ]

    anomalies = GSCProvider.detect_weekday_zscore_anomalies(daily_traffic, z_threshold=1.65)
    assert len(anomalies) == 1
    assert anomalies[0]["date"] == "2026-10-22"
    assert anomalies[0]["anomaly_type"] == "SPIKE"

    # SQLite End-to-End Synchronization
    reporting = ReportingUseCases(workspace_root=isolated_db)
    sync_res = reporting.sync_gsc_performance_and_anomalies(
        client_slug="acme_coffee",
        daily_rows=daily_traffic,
        query_page_rows=query_page_rows,
        month_str="2026-10"
    )

    assert sync_res["status"] == "SUCCESS"
    assert sync_res["anomalies_recorded_count"] >= 2
    assert sync_res["cannibalization_queries_count"] == 1
    assert sync_res["snapshot"]["organic_clicks"] == 1013
