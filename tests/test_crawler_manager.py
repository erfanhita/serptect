"""
Unit tests for Unified Crawler Manager.
Validates multi-engine registration, default crawler engine invariant (Screaming Frog),
and normalization across all 3 engines.
"""

from pathlib import Path
import pytest
from core.crawler.crawler_manager import CrawlerManager, CrawlerEngineType
from core.crawler.live_crawler import LiveCrawlResult


def test_crawler_manager_default_engine():
    manager = CrawlerManager()
    engines_data = manager.get_available_engines()
    assert engines_data["default_engine"] == CrawlerEngineType.SCRAPY_SEO
    assert CrawlerEngineType.SCRAPY_SEO in engines_data["engines"]
    assert engines_data["engines"][CrawlerEngineType.SCRAPY_SEO]["is_default"] is True

    # Check other engines exist and are preserved
    assert CrawlerEngineType.SCREAMING_FROG in engines_data["engines"]
    assert CrawlerEngineType.NATIVE in engines_data["engines"]
    assert CrawlerEngineType.SITEONE in engines_data["engines"]
    assert engines_data["engines"][CrawlerEngineType.NATIVE]["is_default"] is False
    assert engines_data["engines"][CrawlerEngineType.SCREAMING_FROG]["is_default"] is False


def test_crawl_native_mock():
    manager = CrawlerManager()
    res = manager.execute_crawl(
        domain_or_url="https://example.com",
        engine=CrawlerEngineType.NATIVE,
        mock_mode=True,
        max_urls=5,
        seed_urls=["https://example.com", "https://example.com/404-broken-page"]
    )
    assert res["success"] is True
    assert res["engine_executed"] == "NATIVE_CRAWLER"
    assert len(res["crawl_results"]) > 0
    assert isinstance(res["findings"], list)


def test_crawl_screaming_frog_demo_domain_uses_mock_fallback():
    manager = CrawlerManager()
    res = manager.execute_crawl(
        domain_or_url="https://example.com",
        engine=CrawlerEngineType.SCREAMING_FROG,
        mock_mode=True,
        max_urls=5,
        seed_urls=["https://example.com", "https://example.com/404-broken-page"]
    )
    assert res["success"] is True
    assert len(res["crawl_results"]) > 0
    assert isinstance(res["findings"], list)


def test_crawler_manager_respects_custom_sf_mcp_url():
    manager = CrawlerManager(sf_mcp_url="http://127.0.0.1:19999/mcp")
    assert manager.sf_adapter.client.mcp_url == "http://127.0.0.1:19999/mcp"


def test_crawl_siteone_missing_binary_fallback_to_native():
    manager = CrawlerManager(siteone_binary_path=Path("non_existent_siteone.exe"))
    res = manager.execute_crawl(
        domain_or_url="https://example.com",
        engine=CrawlerEngineType.SITEONE,
        mock_mode=True,
        max_urls=5,
        seed_urls=["https://example.com", "https://example.com/404-broken-page"]
    )
    assert res["success"] is True
    assert res["engine_executed"] == "NATIVE_CRAWLER"
    assert any("SiteOne" in f.get("issue_summary", "") for f in res["findings"])
