"""Unit tests for sitemap parsing and mock crawler finding generation."""

from core.crawler.crawler_engine import ControlledCrawler
from core.crawler.fixtures import MOCK_SITEMAP_XML
from core.crawler.sitemap_parser import SitemapParser


def test_sitemap_parser_xml():
    urls = SitemapParser.parse_xml_content(MOCK_SITEMAP_XML)
    locs = [u["loc"] for u in urls]
    assert len(locs) >= 3
    assert "https://demo-store.example.com/" in locs
    assert any("espresso-machines" in loc for loc in locs)


def test_crawler_mock_execution_and_findings():
    urls = SitemapParser.parse_xml_content(MOCK_SITEMAP_XML)
    seed_urls = [u["loc"] for u in urls]

    crawler = ControlledCrawler(
        primary_domain="https://demo-store.example.com",
        max_urls=10,
        mock_mode=True,
    )
    results = crawler.crawl_urls(seed_urls)
    assert len(results) >= 3

    findings = crawler.to_findings_list()
    assert len(findings) >= 1

    faceted_finding = next(
        (
            f
            for f in findings
            if "demo-store.example.com" in f.get("url", "")
            and "Faceted" in f.get("issue_summary", "")
        ),
        None,
    )
    assert faceted_finding is not None
