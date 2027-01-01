"""
SerpTect — SiteOne Crawler Integration & Normalization Test Suite
Tests official SiteOne v2.5.1 installation, command construction, process safety,
HTTP/Browser crawl modes, normalizer fidelity, and source provenance.
"""

import http.server
import json
import os
import socket
import threading
import time
from pathlib import Path
import pytest

from core.crawler.engines.siteone import SiteOneAdapter, SiteOneCrawlExecution, SiteOneNormalizer
from core.crawler.live_crawler import LiveCrawlResult
from core.application.audit_use_cases import AuditUseCases


# -----------------------------------------------------------------------------
# Controlled Local Test Server Helpers
# -----------------------------------------------------------------------------
def get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class LocalTestServer:
    def __init__(self, pages: dict):
        self.pages = pages
        self.port = get_free_port()
        self.server = None
        self.thread = None

    def __enter__(self):
        pages = self.pages

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path in pages:
                    content, code, ctype = pages[self.path]
                    b_content = content.encode("utf-8") if isinstance(content, str) else content
                    self.send_response(code)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(b_content)))
                    self.end_headers()
                    self.wfile.write(b_content)
                elif self.path == "/robots.txt":
                    body = b"User-agent: *\nAllow: /\n"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif self.path == "/sleep":
                    time.sleep(3)
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"Slept")
                else:
                    self.send_response(404)
                    self.send_header("Content-Type", "text/html")
                    self.end_headers()
                    self.wfile.write(b"404 Not Found")

            def log_message(self, *args):
                pass  # suppress stdout logging

        self.server = http.server.HTTPServer(("127.0.0.1", self.port), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        time.sleep(0.1)
        return f"http://127.0.0.1:{self.port}"

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.server:
            self.server.shutdown()
            self.server.server_close()


# -----------------------------------------------------------------------------
# 1. Installation & Environment Verification
# -----------------------------------------------------------------------------
@pytest.mark.skipif(
    not SiteOneAdapter().detect_installation(),
    reason="SiteOne CLI executable not installed in staging environment",
)
def test_siteone_installation_detected():
    adapter = SiteOneAdapter()
    assert adapter.detect_installation() is True, "SiteOne executable should be detected in tools/"
    exe_path = adapter.get_executable_path()
    assert exe_path is not None
    assert exe_path.exists()
    assert "siteone-crawler" in exe_path.name.lower()


@pytest.mark.skipif(
    not SiteOneAdapter().detect_installation(),
    reason="SiteOne CLI executable not installed in staging environment",
)
def test_siteone_version_is_v251():
    adapter = SiteOneAdapter()
    version = adapter.get_installed_version()
    assert version is not None, "Version check must return a non-null string"
    assert version.startswith("2.5.1"), f"Expected target version v2.5.1.x, got '{version}'"


@pytest.mark.skipif(
    not SiteOneAdapter().detect_installation(),
    reason="SiteOne CLI executable not installed in staging environment",
)
def test_siteone_health_check():
    adapter = SiteOneAdapter()
    health = adapter.check_health()
    assert health["status"] == "HEALTHY"
    assert health["installed"] is True
    assert health["is_target_version"] is True
    assert health["browser_rendering_supported"] is True
    assert health["detected_browser"] is not None


# -----------------------------------------------------------------------------
# 2. Process Safety & Error Handling
# -----------------------------------------------------------------------------
def test_siteone_missing_executable_handling():
    adapter = SiteOneAdapter(custom_binary_path=Path("nonexistent/siteone-fake.exe"))
    res = adapter.crawl(url="http://127.0.0.1:8888/", timeout_sec=5)
    assert res.success is False
    assert res.exit_code == -1
    assert "not found" in res.error_message.lower()
    assert len(res.crawl_results) == 0


@pytest.mark.skipif(
    not SiteOneAdapter().detect_installation(),
    reason="SiteOne CLI executable not installed in staging environment",
)
def test_siteone_timeout_handling():
    pages = {"/": ("<html><body><h1>Test</h1></body></html>", 200, "text/html")}
    with LocalTestServer(pages) as base_url:
        adapter = SiteOneAdapter()
        # Test with /sleep route and 1s timeout
        res = adapter.crawl(url=f"{base_url}/sleep", timeout_sec=1)
        assert res.success is False
        assert res.exit_code == -2
        assert "timed out" in res.error_message.lower()


# -----------------------------------------------------------------------------
# 3. Normalizer Unit Tests
# -----------------------------------------------------------------------------
def test_siteone_normalizer_synthetic_fidelity():
    synthetic_json = {
        "results": [
            {
                "url": "https://example.com/",
                "status": "200",
                "elapsedTime": 0.045,
                "size": 1024,
                "type": 1,
                "extras": {"Canonical": "https://example.com/"}
            },
            {
                "url": "https://example.com/broken-page",
                "status": "404",
                "elapsedTime": 0.012,
                "size": 150,
                "type": 1
            }
        ],
        "tables": {
            "seo": {
                "rows": [
                    {
                        "urlPathAndQuery": "/",
                        "title": "Example Domain Home Page",
                        "description": "Meta description for example domain.",
                        "h1": "Main Example Heading",
                        "robotsIndex": "1",
                        "deniedByRobotsTxt": "false"
                    }
                ]
            },
            "seo-headings": {
                "rows": [
                    {
                        "urlPathAndQuery": "/",
                        "headings": "<h1> Main Example Heading <h2> Features Overview",
                        "headingsCount": "2"
                    }
                ]
            },
            "redirects": {
                "rows": []
            },
            "external-urls": {
                "rows": [
                    {
                        "url": "https://external-partner.org/",
                        "foundOn": "https://example.com/",
                        "count": "1"
                    }
                ]
            },
            "404": {
                "rows": [
                    {
                        "url": "https://example.com/broken-page",
                        "statusCode": "404",
                        "sourceUqId": "https://example.com/"
                    }
                ]
            }
        },
        "summary": {
            "items": [
                {
                    "aplCode": "pages-without-lang",
                    "status": "CRITICAL",
                    "text": "1 page(s) without lang attribute"
                }
            ]
        },
        "qualityScores": {
            "overall": 92,
            "categories": {"seo": 95, "performance": 90}
        }
    }

    normalizer = SiteOneNormalizer(primary_domain="https://example.com", engine_source="SITEONE_HTTP")
    results, findings, meta = normalizer.normalize(synthetic_json)

    assert len(results) == 2
    home_res = next(r for r in results if r.url == "https://example.com/")
    assert home_res.status_code == 200
    assert home_res.title == "Example Domain Home Page"
    assert home_res.meta_description == "Meta description for example domain."
    assert "Main Example Heading" in home_res.h1
    assert "Features Overview" in home_res.h2
    assert home_res.canonical == "https://example.com/"
    assert "index" in home_res.robots_directive
    assert home_res.engine_source == "SITEONE_HTTP"
    assert "https://external-partner.org/" in home_res.external_links

    broken_res = next(r for r in results if "broken-page" in r.url)
    assert broken_res.status_code == 404
    assert broken_res.engine_source == "SITEONE_HTTP"

    # Verify findings provenance
    assert len(findings) >= 2
    for f in findings:
        assert f["data_provenance"] == "LIVE_OBSERVED"
        assert f["source"] == "SITEONE_HTTP"
        assert f["remediation_recommendation"] != ""

    assert meta["quality_scores"]["overall"] == 92


def test_siteone_normalizer_skips_html_checks_on_non_html_assets():
    """Non-HTML assets (images, fonts, JS, CSS, XML) must NOT trigger Missing Title/H1/Meta false positives."""
    synthetic_json = {
        "results": [
            {"url": "https://example.com/", "status": "200", "elapsedTime": 0.05, "size": 4096, "type": 1},
            {"url": "https://example.com/img/small.webp", "status": "200", "elapsedTime": 0.02, "size": 25000, "type": 4},
            {"url": "https://example.com/img/heavy.webp", "status": "200", "elapsedTime": 0.08, "size": 185000, "type": 4},
            {"url": "https://example.com/img/missing.png", "status": "404", "elapsedTime": 0.01, "size": 0, "type": 4},
            {"url": "https://example.com/fonts/vazir.woff2", "status": "200", "elapsedTime": 0.02, "size": 28000, "type": 6},
            {"url": "https://example.com/app.js", "status": "200", "elapsedTime": 0.03, "size": 310000, "type": 2},
            {"url": "https://example.com/sitemap.xml", "status": "200", "elapsedTime": 0.02, "size": 2048, "type": 12},
        ],
        "tables": {
            "seo": {
                "rows": [
                    {
                        "urlPathAndQuery": "/",
                        "title": "Clean Home Page Title For Testing",
                        "description": "Proper meta description for the home page.",
                        "h1": "Home Heading",
                        "robotsIndex": "1",
                    }
                ]
            },
            "seo-headings": {"rows": [{"urlPathAndQuery": "/", "headings": "<h1> Home Heading"}]},
        },
        "summary": {"items": []},
        "qualityScores": {},
    }

    normalizer = SiteOneNormalizer(primary_domain="https://example.com", engine_source="SITEONE_HTTP")
    results, findings, meta = normalizer.normalize(synthetic_json)

    assert meta["html_pages_count"] == 1
    assert meta["assets_count"] == 6
    assert meta["asset_health"]["broken_assets_count"] == 1
    assert meta["asset_health"]["oversized_images_count"] == 1
    assert meta["asset_health"]["oversized_scripts_styles_count"] == 1

    # Zero Missing Title / H1 / Meta Description false positives on assets!
    false_pos = [
        f for f in findings
        if any(k in f["issue_summary"] for k in ("Missing Title", "Missing H1", "Missing Meta Description"))
    ]
    assert false_pos == []

    # Real asset findings MUST be captured
    assert any("Broken Asset" in f["issue_summary"] and "missing.png" in f["url"] for f in findings)
    assert any("Oversized Image" in f["issue_summary"] and "heavy.webp" in f["url"] for f in findings)
    assert any("Oversized JS Bundle" in f["issue_summary"] and "app.js" in f["url"] for f in findings)


# -----------------------------------------------------------------------------
# 4. Controlled Real HTTP Crawl Execution
# -----------------------------------------------------------------------------
@pytest.mark.skipif(
    not SiteOneAdapter().detect_installation(),
    reason="SiteOne CLI executable not installed in staging environment",
)
def test_siteone_http_crawl_real_controlled_site():
    pages = {
        "/": (
            """<!DOCTYPE html>
            <html lang="en">
            <head>
                <title>Controlled Local Site - Home Page Title</title>
                <meta name="description" content="This is an extensive description for controlled local test." />
                <link rel="canonical" href="http://127.0.0.1/" />
            </head>
            <body>
                <h1>Controlled Primary Heading</h1>
                <h2>Sub Section Title</h2>
                <a href="/products">Products Link</a>
                <a href="https://external-site.org">External</a>
            </body>
            </html>""",
            200,
            "text/html"
        ),
        "/products": (
            """<!DOCTYPE html>
            <html lang="en">
            <head><title>Our Product Catalog</title></head>
            <body><h1>Products</h1><a href="/">Home</a></body>
            </html>""",
            200,
            "text/html"
        )
    }

    with LocalTestServer(pages) as base_url:
        adapter = SiteOneAdapter()
        exec_res = adapter.crawl(url=base_url, browser=False, max_urls=5, timeout_sec=30)

        assert exec_res.success is True
        assert exec_res.exit_code == 0
        assert exec_res.engine_source == "SITEONE_HTTP"
        assert len(exec_res.crawl_results) >= 2

        urls = [r.url.rstrip("/") for r in exec_res.crawl_results]
        assert base_url.rstrip("/") in urls
        assert f"{base_url}/products" in urls

        # Verify page signals extracted
        home = next(r for r in exec_res.crawl_results if r.url.rstrip("/") == base_url.rstrip("/"))
        assert home.status_code == 200
        assert "Controlled Local Site" in home.title
        assert "Controlled Primary Heading" in home.h1


# -----------------------------------------------------------------------------
# 5. Controlled Real Browser-Rendered Crawl Execution
# -----------------------------------------------------------------------------
@pytest.mark.skipif(
    not SiteOneAdapter().detect_installation(),
    reason="SiteOne CLI executable not installed in staging environment",
)
def test_siteone_browser_crawl_real_controlled_site():
    pages = {
        "/": (
            """<!DOCTYPE html>
            <html>
            <head><title>JS Dynamic Rendering Test Page</title></head>
            <body>
                <h1 id="dyn-h1">Static H1</h1>
                <div id="content">Loading...</div>
                <script>
                    document.getElementById('dyn-h1').innerText = 'JavaScript Rendered H1';
                    var link = document.createElement('a');
                    link.href = '/js-page';
                    link.innerText = 'Dynamic Link';
                    document.getElementById('content').appendChild(link);
                </script>
            </body>
            </html>""",
            200,
            "text/html"
        ),
        "/js-page": (
            """<!DOCTYPE html>
            <html><head><title>Page Discovered By JS</title></head><body><h1>Discovered</h1></body></html>""",
            200,
            "text/html"
        )
    }

    with LocalTestServer(pages) as base_url:
        adapter = SiteOneAdapter()
        exec_res = adapter.crawl(url=base_url, browser=True, max_urls=5, timeout_sec=45)

        assert exec_res.success is True
        assert exec_res.engine_source == "SITEONE_BROWSER"
        assert len(exec_res.crawl_results) >= 1

        for r in exec_res.crawl_results:
            assert r.engine_source == "SITEONE_BROWSER"

        # Discovered page or dynamic heading
        home = next(r for r in exec_res.crawl_results if r.url.rstrip("/") == base_url.rstrip("/"))
        assert "JS Dynamic Rendering" in home.title


# -----------------------------------------------------------------------------
# 6. Audit Use Cases Engine Integration & Fail-Safe Fallback
# -----------------------------------------------------------------------------
@pytest.mark.skipif(
    not SiteOneAdapter().detect_installation(),
    reason="SiteOne CLI executable not installed in staging environment",
)
def test_audit_use_cases_siteone_status():
    uc = AuditUseCases()
    status = uc.get_siteone_status()
    assert status["status"] == "HEALTHY"
    assert status["installed"] is True
    assert status["version"].startswith("2.5.1")


def test_audit_use_cases_native_crawler_remains_default():
    uc = AuditUseCases()
    # Runs against mock demo tenant
    res = uc.run_technical_audit("acme_coffee", mock_mode=True, engine="native")
    assert res["status"] == "SUCCESS"
    assert res["engine_executed"] == "NATIVE_CRAWLER"
    assert res["urls_crawled_count"] > 0

