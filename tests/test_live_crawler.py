"""
SerpTect — SSRF-Safe Live Crawler Security & Operational Tests
Verifies SSRF blocking, private IP prevention, robots.txt compliance, and signal extraction.
"""

import ipaddress
import pytest
from core.crawler.live_crawler import SafeLiveCrawler, SecurityCrawlerError, LiveCrawlResult


def test_reserved_demo_domains_are_blocked_from_live_crawling():
    for reserved in ["example.com", "sub.example.com", "site.example", "my-app.local", "test-domain.test"]:
        with pytest.raises(SecurityCrawlerError) as exc_info:
            SafeLiveCrawler._validate_domain_safety(reserved)
        assert "reserved/demo domain" in str(exc_info.value).lower()


def test_ssrf_protection_blocks_forbidden_ip_ranges():
    blocked_ips = [
        "127.0.0.1",
        "127.0.1.5",
        "10.0.0.1",
        "10.254.0.1",
        "172.16.0.1",
        "172.31.255.255",
        "192.168.1.1",
        "169.254.169.254",  # AWS/GCP/Azure Cloud Metadata endpoint
        "169.254.1.1",        # Link-local
        "0.0.0.0",
        "::1"                 # IPv6 Loopback
    ]
    for ip in blocked_ips:
        ip_obj = ipaddress.ip_address(ip)
        with pytest.raises(SecurityCrawlerError) as exc_info:
            SafeLiveCrawler._check_ip_safety(ip_obj)
        assert "ssrf protection" in str(exc_info.value).lower()


def test_html_signal_extraction():
    sample_html = """
    <!DOCTYPE html>
    <html lang="fa">
    <head>
        <title>فروشگاه لوازم کوهنوردی البرز کمپ | مرجع تخصصی چادر</title>
        <meta name="description" content="خرید انواع چادر کمپینگ و کوله پشتی کوهنوردی با گارانتی تعویض و ارسال سریع به سراسر ایران.">
        <link rel="canonical" href="https://alborzcamp.ir/categories/tents">
        <meta name="robots" content="index, follow">
    </head>
    <body>
        <h1>تجهیزات و چادرهای کوهنوردی تخصصی</h1>
        <h2>چادرهای دو نفره ضد آب</h2>
        <h2>کیسه خواب پر غاز</h2>
        <a href="/products/tent-1">چادر دو نفره</a>
        <a href="https://alborzcamp.ir/blog/guide">راهنمای خرید</a>
        <a href="https://instagram.com/alborzcamp" target="_blank">اینستاگرام ما</a>
    </body>
    </html>
    """
    signals = SafeLiveCrawler.extract_signals(sample_html, base_url="https://alborzcamp.ir/categories/tents")

    assert "فروشگاه لوازم کوهنوردی البرز کمپ" in signals["title"]
    assert "خرید انواع چادر کمپینگ" in signals["meta_description"]
    assert signals["canonical"] == "https://alborzcamp.ir/categories/tents"
    assert signals["robots_directive"] == "index, follow"
    assert len(signals["h1"]) == 1
    assert "تجهیزات و چادرهای کوهنوردی تخصصی" in signals["h1"][0]
    assert len(signals["h2"]) == 2
    assert "https://alborzcamp.ir/products/tent-1" in signals["internal_links"]
    assert "https://alborzcamp.ir/blog/guide" in signals["internal_links"]
    assert "https://instagram.com/alborzcamp" in signals["external_links"]


def test_diagnose_issues_identifies_canonical_and_heading_defects():
    res = LiveCrawlResult(
        url="https://mytestsite.ir/catalog?sort=price",
        status_code=200,
        title="فروشگاه",  # short title (< 15 chars)
        h1=["عنوان اول", "عنوان دوم"],  # multiple H1
        canonical="https://mytestsite.ir/catalog?sort=price",  # self-canonicalizing parameter URL
        meta_description="",  # missing description
        robots_directive="noindex, follow"
    )
    SafeLiveCrawler._diagnose_issues(res)

    issues_text = " ".join(res.issues)
    assert "Faceted Navigation Canonical Risk" in issues_text
    assert "Short Title Tag" in issues_text
    assert "Multiple H1 Headings" in issues_text
    assert "Missing Meta Description Tag" in issues_text
    assert "Noindex Directive" in issues_text
