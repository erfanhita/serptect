"""
Real & Unit Tests for ScrapySeoEngine (extractor, spider, adapter, SSRF, Protego, Cancel, JOBDIR Resume).
"""

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, Tuple

import pytest

from core.crawler.engines.scrapy_seo.adapter import ScrapySeoAdapter
from core.crawler.engines.scrapy_seo.extractor import (
    compute_simhash64,
    estimate_pixel_width,
    extract_page_signals,
    hamming_distance_hex,
    parse_http_link_header,
)
from core.crawler.security import validate_jsonld_offline
from core.db.crawl_repository import CrawlRepository


def _start_test_server(
    handler_fn: Callable[[str, Dict[str, str]], Tuple[int, Dict[str, str], bytes]],
) -> Tuple[ThreadingHTTPServer, str]:
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            req_headers = {k.lower(): v for k, v in self.headers.items()}
            status, headers, body = handler_fn(self.path, req_headers)
            self.send_response(status)
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if body:
                self.wfile.write(body)

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server, f"http://127.0.0.1:{server.server_port}"


def _setup_isolated_tenant(tmp_path: Path, slug: str) -> Path:
    tenants_dir = tmp_path / "tenants"
    (tenants_dir / slug / "data").mkdir(parents=True, exist_ok=True)
    return tenants_dir


# ---------------------------------------------------------------------------
# 1. Unit Tests for Canonical SEO Signal Extractor
# ---------------------------------------------------------------------------

def test_pixel_width_and_simhash_determinism():
    en_w = estimate_pixel_width("i" * 20, is_title=True)
    wide_w = estimate_pixel_width("W" * 20, is_title=True)
    fa_w = estimate_pixel_width("تعمیر تخصصی یخچال سامسونگ در اصفهان", is_title=True)
    desc_w = estimate_pixel_width("تعمیر تخصصی یخچال سامسونگ در اصفهان", is_title=False)

    assert wide_w > en_w
    assert fa_w > 0
    assert desc_w < fa_w

    base_text = "تعمیر تخصصی یخچال سامسونگ در اصفهان با ضمانت کتبی و اعزام فوری تکنسین در محل انجام میشود " * 8
    slightly_changed = base_text.replace("اعزام فوری تکنسین", "اعزام سریع تعمیرکار", 1)
    totally_different = "آموزش خرید بهترین لپ تاپ برنامه نویسی و مقایسه پردازنده های نسل جدید در سال جاری میلادی " * 8

    h1 = compute_simhash64(base_text)
    h2 = compute_simhash64(slightly_changed)
    h3 = compute_simhash64(totally_different)

    assert len(h1) == 16
    assert hamming_distance_hex(h1, h2) <= 6
    assert hamming_distance_hex(h1, h3) > 8


def test_http_link_header_parsing():
    hdr = (
        '<https://example.com/canonical-target>; rel="canonical", '
        '</en/page>; rel="alternate"; hreflang="en-US", '
        '<https://example.com/fa/page>; rel="alternate"; hreflang="fa-IR"'
    )
    canon, hrefs = parse_http_link_header(hdr, "https://example.com/page")
    assert canon == "https://example.com/canonical-target"
    assert len(hrefs) == 2
    assert hrefs[0] == {"lang": "en-US", "url": "https://example.com/en/page", "source": "http_header"}
    assert hrefs[1]["lang"] == "fa-IR"


def test_extractor_svg_exclusion_headings_links_schemas_and_custom():
    html = """<!doctype html>
<html lang="fa-IR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>صفحه آزمایشی سئو فکتوری</title>
  <meta name="description" content="توضیحات متای دقیق برای بررسی استخراج سیگنال‌های سئو.">
  <meta name="robots" content="index, follow">
  <link rel="canonical" href="https://example.com/test-page">
  <link rel="next" href="/test-page?page=2">
  <link rel="alternate" hreflang="fa-IR" href="https://example.com/test-page">
  <link rel="alternate" hreflang="en-US" href="https://example.com/en/test-page">
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "Article",
    "headline": "مقاله تست"
  }
  </script>
  <meta property="og:title" content="OG Title">
  <meta name="twitter:card" content="summary_large_image">
</head>
<body>
  <header><a href="/home">خانه</a></header>
  <nav><a href="/services" rel="nofollow">خدمات ما</a></nav>
  <main>
    <svg><title>Embedded SVG Title Must Be Ignored</title><link rel="canonical" href="/bad-svg-canon"></svg>
    <h1>عنوان اصلی صفحه</h1>
    <h2>زیرتیتر اول</h2>
    <h3>تیتر سطح سوم</h3>
    <h4>تیتر سطح چهارم</h4>
    <h5>تیتر سطح پنجم</h5>
    <h6>تیتر سطح ششم</h6>
    <p>این یک پاراگراف نمونه برای شمارش کلمات و محاسبه هش محتوا است.</p>
    <div itemprop="price" itemscope itemtype="https://schema.org/Product">
      <meta itemprop="name" content="محصول نمونه">
      <span class="sku">SKU-9941</span>
    </div>
    <img src="/a.jpg" alt="تصویر توضیح‌دار">
    <img src="/spacer.png" alt="">
    <img src="/missing-alt.jpg">
    <a href="/blog/post-1">مقاله اول</a>
    <a href="https://external-site.org/ref" rel="sponsored nofollow">منبع خارجی</a>
  </main>
  <footer><a href="/about">درباره ما</a></footer>
</body>
</html>"""
    headers = {
        "Content-Type": "text/html; charset=utf-8",
        "Strict-Transport-Security": "max-age=31536000",
        "X-Content-Type-Options": "nosniff",
    }
    page, edges = extract_page_signals(
        url="https://example.com/test-page",
        status_code=200,
        headers=headers,
        body_bytes=html.encode("utf-8"),
        depth=1,
        base_domain="https://example.com",
        response_time_ms=42.5,
        custom_extractors={
            "sku_text": "css:.sku::text",
            "h1_xpath": "xpath://h1/text()",
            "sku_regex": r"regex:SKU-(\d+)",
        },
    )

    assert page.title == "صفحه آزمایشی سئو فکتوری"
    assert page.title_count == 1
    assert "Embedded SVG Title Must Be Ignored" not in page.title
    assert page.canonical == "https://example.com/test-page"
    assert page.h1 == ["عنوان اصلی صفحه"]
    assert page.h2 == ["زیرتیتر اول"]
    assert page.h3 == ["تیتر سطح سوم"]
    assert page.h4 == ["تیتر سطح چهارم"]
    assert page.h5 == ["تیتر سطح پنجم"]
    assert page.h6 == ["تیتر سطح ششم"]
    assert page.pagination_next == "https://example.com/test-page?page=2"
    assert page.is_paginated is True
    assert len(page.hreflang) == 2
    assert page.images_total == 3
    assert page.images_missing_alt == 1  # decorative alt="" does NOT count as missing alt
    assert "Article" in page.schemas["schema_types"]
    assert "Product" in page.schemas["schema_types"]
    assert page.schemas["json_ld_valid"] is True
    assert page.schemas["opengraph"][0]["og:title"] == "OG Title"
    assert page.schemas["twitter"][0]["twitter:card"] == "summary_large_image"
    assert page.security_headers["strict_transport_security"] == "max-age=31536000"
    assert page.custom_extractions["sku_text"] == ["SKU-9941"]
    assert page.custom_extractions["h1_xpath"] == ["عنوان اصلی صفحه"]
    assert page.custom_extractions["sku_regex"] == ["9941"]

    zones_by_target = {e.target_url: (e.zone, e.is_nofollow, e.is_internal) for e in edges}
    assert zones_by_target["https://example.com/home"] == ("header", False, True)
    assert zones_by_target["https://example.com/services"] == ("nav", True, True)
    assert zones_by_target["https://example.com/blog/post-1"] == ("body", False, True)
    assert zones_by_target["https://example.com/about"] == ("footer", False, True)
    assert zones_by_target["https://external-site.org/ref"] == ("body", True, False)


def test_offline_jsonld_validation_no_network_calls():
    valid, err = validate_jsonld_offline([{"@context": "https://schema.org", "@type": "Organization", "name": "Test"}])
    assert valid is True and err is None

    valid_invalid_ctx, err2 = validate_jsonld_offline([{"foo": "bar"}])
    assert valid_invalid_ctx is False and err2


# ---------------------------------------------------------------------------
# 2. SSRF Guard & Real Subprocess Crawling Tests
# ---------------------------------------------------------------------------

def test_scrapy_adapter_ssrf_fail_closed():
    adapter = ScrapySeoAdapter()
    res_local = adapter.crawl("http://127.0.0.1:9999/", allow_localhost=False, persist_to_db=False)
    assert res_local.success is False
    assert "SecurityViolation" in (res_local.error_message or "") or "blocked" in (res_local.error_message or "").lower()

    res_meta = adapter.crawl("http://169.254.169.254/latest/meta-data/", allow_localhost=True, persist_to_db=False)
    assert res_meta.success is False


def test_scrapy_adapter_real_crawl_robots_sitemap_depth_and_extractors(tmp_path, monkeypatch):
    tenants_dir = _setup_isolated_tenant(tmp_path, "test_scrapy_real")
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tenants_dir))

    def handler(path: str, headers: Dict[str, str]):
        if path == "/robots.txt":
            body = (
                "User-agent: *\n"
                "Disallow: /private/\n"
                "Allow: /private/open\n"
                "Sitemap: /sitemap.xml\n"
            ).encode("utf-8")
            return 200, {"Content-Type": "text/plain"}, body
        if path == "/sitemap.xml":
            xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>/ </loc></url>
  <url><loc>/page-1</loc></url>
  <url><loc>/sitemap-orphan</loc></url>
</urlset>""".replace("<loc>/ </loc>", "<loc>/</loc>")
            return 200, {"Content-Type": "application/xml"}, xml.encode("utf-8")
        if path == "/":
            html = """<html><head><title>Home</title></head><body>
<h1>Home</h1><span data-tag="v1">HOME-TAG</span>
<a href="/page-1">Page 1</a>
<a href="/private/secret">Secret</a>
<a href="/private/open">Allowed Private</a>
</body></html>"""
            return 200, {"Content-Type": "text/html; charset=utf-8"}, html.encode("utf-8")
        if path == "/page-1":
            html = """<html><head><title>Page 1</title></head><body>
<h1>Page 1</h1><span data-tag="v1">P1-TAG</span>
<a href="/page-2">Page 2</a>
</body></html>"""
            return 200, {"Content-Type": "text/html; charset=utf-8"}, html.encode("utf-8")
        if path == "/page-2":
            html = """<html><head><title>Page 2</title></head><body><h1>Page 2</h1></body></html>"""
            return 200, {"Content-Type": "text/html; charset=utf-8"}, html.encode("utf-8")
        if path == "/private/open":
            html = """<html><head><title>Private Open</title></head><body><h1>Open</h1></body></html>"""
            return 200, {"Content-Type": "text/html; charset=utf-8"}, html.encode("utf-8")
        if path == "/private/secret":
            html = """<html><head><title>Secret</title></head><body><h1>Should be blocked by robots</h1></body></html>"""
            return 200, {"Content-Type": "text/html; charset=utf-8"}, html.encode("utf-8")
        if path == "/sitemap-orphan":
            html = """<html><head><title>Orphan</title></head><body><h1>Orphan From Sitemap</h1></body></html>"""
            return 200, {"Content-Type": "text/html; charset=utf-8"}, html.encode("utf-8")
        return 404, {"Content-Type": "text/html"}, b"<h1>404</h1>"

    server, base_url = _start_test_server(handler)
    try:
        adapter = ScrapySeoAdapter(workspace_root=tmp_path)
        health = adapter.check_health()
        assert health["status"] == "OPERATIONAL"
        assert health["installed"] is True

        exec_res = adapter.crawl(
            url=base_url,
            max_urls=20,
            max_depth=0,
            tenant_slug="test_scrapy_real",
            js_render="off",
            custom_extractors={"badge": "css:span[data-tag]::text"},
            allow_localhost=True,
        )
        assert exec_res.success is True
        assert exec_res.cancelled is False

        by_path = {p.url.replace(base_url, ""): p for p in exec_res.pages}
        assert by_path["/"].custom_extractions.get("badge") == ["HOME-TAG"]
        assert by_path["/"].crawl_depth == 0
        assert by_path["/page-1"].crawl_depth == 1
        assert by_path["/page-1"].inlinks_count >= 1
        assert by_path["/page-2"].crawl_depth == 2
        assert by_path["/private/open"].status_code == 200
        assert by_path["/private/secret"].blocked_by_robots_txt is True
        assert "/sitemap-orphan" in by_path
        assert any(f["issue_type"] == "ORPHAN_PAGE" and f["url"].endswith("/sitemap-orphan") for f in exec_res.findings)
    finally:
        server.shutdown()
        server.server_close()


def test_scrapy_adapter_controlled_cancel_and_jobdir_resume(tmp_path, monkeypatch):
    tenants_dir = _setup_isolated_tenant(tmp_path, "test_resume")
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tenants_dir))
    server_delay = {"sec": 0.14}

    def handler(path: str, headers: Dict[str, str]):
        if path == "/":
            links = "".join(f'<a href="/item-{i}">Item {i}</a>' for i in range(1, 20))
            return 200, {"Content-Type": "text/html"}, f"<html><head><title>Root</title></head><body><h1>Root</h1>{links}</body></html>".encode("utf-8")
        if path.startswith("/item-"):
            if server_delay["sec"] > 0:
                time.sleep(server_delay["sec"])
            idx = path.split("-")[-1]
            return 200, {"Content-Type": "text/html"}, f"<html><head><title>Item {idx}</title></head><body><h1>Item {idx}</h1><p>{'word ' * 30}</p></body></html>".encode("utf-8")
        if path == "/robots.txt":
            return 404, {"Content-Type": "text/plain"}, b""
        if path == "/sitemap.xml":
            return 404, {"Content-Type": "application/xml"}, b""
        return 404, {"Content-Type": "text/html"}, b"404"

    server, base_url = _start_test_server(handler)
    try:
        adapter = ScrapySeoAdapter(workspace_root=tmp_path)
        repo = CrawlRepository(workspace_root=tmp_path)
        run_id = "run_cancel_resume_001"
        holder: Dict[str, Any] = {}

        def _run_bg():
            holder["res1"] = adapter.crawl(
                url=base_url,
                max_urls=20,
                concurrency=2,
                tenant_slug="test_resume",
                run_id=run_id,
                js_render="off",
                allow_localhost=True,
                timeout_sec=60,
            )

        th = threading.Thread(target=_run_bg, daemon=True)
        th.start()

        ndjson_path = tenants_dir / "test_resume" / "data" / "crawl_jobs" / run_id / "stream.ndjson"
        deadline = time.time() + 15
        cancelled_sent = False
        while time.time() < deadline:
            run_row = repo.get_run("test_resume", run_id)
            if run_row and run_row.get("pid") and ndjson_path.exists():
                lines = [ln for ln in ndjson_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
                if len(lines) >= 2:
                    cancel_res = adapter.cancel_crawl("test_resume", run_id)
                    assert cancel_res["status"] == "CANCELLING"
                    cancelled_sent = True
                    break
            time.sleep(0.08)

        assert cancelled_sent is True
        th.join(timeout=20)
        assert "res1" in holder
        res1 = holder["res1"]
        assert res1.cancelled is True
        assert 1 <= len(res1.pages) < 20

        run_after_cancel = repo.get_run("test_resume", run_id)
        assert run_after_cancel["status"] == "CANCELLED"

        # Remove artificial delay and resume remaining URLs via JOBDIR
        server_delay["sec"] = 0.0
        res2 = adapter.crawl(
            url=base_url,
            max_urls=20,
            concurrency=4,
            tenant_slug="test_resume",
            resume_run_id=run_id,
            js_render="off",
            allow_localhost=True,
            timeout_sec=60,
        )
        assert res2.success is True
        assert res2.cancelled is False
        assert len(res2.pages) > len(res1.pages)
        assert len(res2.pages) == 20

        run_after_resume = repo.get_run("test_resume", run_id)
        assert run_after_resume["status"] == "COMPLETED"
        stored_total, stored_pages = repo.get_pages("test_resume", run_id, limit=100)
        assert stored_total == 20
        assert len(stored_pages) == 20
        assert len({p["url"] for p in stored_pages}) == 20
    finally:
        server.shutdown()
        server.server_close()


def test_persian_utf8_percent_encoded_canonical_links_and_sitemap(tmp_path, monkeypatch):
    import urllib.parse
    from core.crawler.pagerank import InternalPageRankAnalyzer

    tenants_dir = _setup_isolated_tenant(tmp_path, "test_persian_utf8")
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tenants_dir))

    # 1. Unit check: percent-encoded URL vs decoded UTF-8 canonical MUST be Indexable
    fa_slug = "/تعمیر-سشوار-در-اصفهان/"
    enc_upper = "https://example.ir" + urllib.parse.quote(fa_slug, safe="/")
    html_unit = f"""<html lang="fa-IR"><head><title>تعمیر سشوار</title>
<link rel="canonical" href="https://example.ir{fa_slug}"></head>
<body><h1>تعمیر سشوار</h1></body></html>"""
    p_unit, _ = extract_page_signals(
        url=enc_upper,
        status_code=200,
        headers={"Content-Type": "text/html; charset=utf-8"},
        body_bytes=html_unit.encode("utf-8"),
        base_domain="https://example.ir",
    )
    assert p_unit.indexability == "Indexable"
    assert p_unit.indexability_status == "Indexable"

    # 2. Live HTTP check with mixed lowercase %d8%..., uppercase %D8%..., decoded sitemap <loc>, and binary asset skip
    lower_pct = urllib.parse.quote(fa_slug, safe="/").lower()

    def handler(path: str, headers: Dict[str, str]):
        dec_path = urllib.parse.unquote(path)
        if dec_path == "/robots.txt":
            return 200, {"Content-Type": "text/plain"}, b"User-agent: *\nSitemap: /sitemap.xml\n"
        if dec_path == "/sitemap.xml":
            xml = f"<urlset><url><loc>/</loc></url><url><loc>{fa_slug}</loc></url></urlset>".encode("utf-8")
            return 200, {"Content-Type": "application/xml; charset=utf-8"}, xml
        if dec_path == "/":
            html = (
                f'<html><head><title>خانه</title></head><body><h1>خانه</h1>'
                f'<a href="{lower_pct}">تعمیر سشوار</a>'
                f'<a href="/video.mp4">Video</a></body></html>'
            ).encode("utf-8")
            return 200, {"Content-Type": "text/html; charset=utf-8"}, html
        if dec_path == fa_slug:
            html = (
                f'<html lang="fa-IR"><head><title>تعمیر سشوار در اصفهان</title>'
                f'<link rel="canonical" href="{fa_slug}"></head>'
                f'<body><h1>تعمیر سشوار</h1><p>{"متن تستی فارسی برای سئو " * 30}</p>'
                f'<a href="/">بازگشت</a></body></html>'
            ).encode("utf-8")
            return 200, {"Content-Type": "text/html; charset=utf-8"}, html
        if dec_path == "/video.mp4":
            return 200, {"Content-Type": "video/mp4"}, b"FAKE_VIDEO_BYTES"
        return 404, {"Content-Type": "text/html"}, b"404"

    server, base_url = _start_test_server(handler)
    try:
        res = ScrapySeoAdapter(workspace_root=tmp_path).crawl(
            url=base_url,
            max_urls=20,
            tenant_slug="test_persian_utf8",
            js_render="off",
            allow_localhost=True,
        )
        assert res.success is True
        # video.mp4 MUST be skipped and Persian page crawled once
        assert len(res.pages) == 2
        fa_page = next(p for p in res.pages if urllib.parse.unquote(p.url).endswith(fa_slug))
        assert fa_page.indexability == "Indexable"
        assert fa_page.in_sitemap is True
        assert fa_page.inlinks_count >= 1
        assert fa_page.unique_inlinks_count >= 1
        assert all(not p.url.endswith(".mp4") for p in res.pages)

        pr = InternalPageRankAnalyzer.calculate_pagerank(res.crawl_results, root_url=base_url)
        assert pr["total_internal_links"] >= 2
        assert len(pr["orphan_pages"]) == 0
    finally:
        server.shutdown()
        server.server_close()


def test_large_ssr_page_over_250kb_no_false_positive_js_diff(tmp_path):
    """Regression: SSR HTML >250KB must compare against full raw UnifiedCrawlPage signals, not truncated raw_html[:250000]."""
    # Place >280KB of inline padding before the footer so raw_html[:250000] cuts off footer links & headings
    padding_block = "<!-- " + ("x" * 280000) + " -->"
    footer_links = "".join(f'<a href="/footer-page-{i}">Footer {i}</a>' for i in range(1, 10))
    large_ssr_html = (
        '<!doctype html><html lang="en"><head>'
        "<title>Large SSR Page Benchmark</title>"
        '<link rel="canonical" href="/large-ssr">'
        "</head><body>"
        "<h1>Large SSR Heading</h1>"
        f"<p>{'server rendered content words ' * 40}</p>"
        f"{padding_block}"
        f"<footer><h2>Site Footer</h2>{footer_links}</footer>"
        "</body></html>"
    ).encode("utf-8")
    assert len(large_ssr_html) > 280000

    def handler(path: str, headers: Dict[str, str]):
        if path == "/robots.txt":
            return 200, {"Content-Type": "text/plain"}, b"User-agent: *\nAllow: /\n"
        if path == "/large-ssr":
            return 200, {"Content-Type": "text/html; charset=utf-8"}, large_ssr_html
        return 404, {"Content-Type": "text/html"}, b"404"

    server, base_url = _start_test_server(handler)
    try:
        res = ScrapySeoAdapter(workspace_root=tmp_path).crawl(
            url=f"{base_url}/large-ssr",
            max_urls=1,
            max_depth=0,
            tenant_slug=None,
            persist_to_db=False,
            js_render="always",
            allow_localhost=True,
        )
        assert res.success is True
        assert len(res.pages) == 1
        p = res.pages[0]
        assert p.js_rendered is True
        assert p.js_dependent is False
        assert p.js_diff is not None
        assert p.js_diff["raw_links_count"] == 9
        assert p.js_diff["rendered_links_count"] == 9
        assert p.js_diff["injected_internal_links_count"] == 0
        assert p.js_diff["injected_headings"] == []
    finally:
        server.shutdown()
        server.server_close()
