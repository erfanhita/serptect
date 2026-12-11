"""
10 Mandatory Real-World Comparative Validation Scenarios across ScrapySeoEngine, SiteOne, and SafeLiveCrawler.
All scenarios run against real local ThreadingHTTPServer instances (zero mocked HTTP calls).
"""

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Dict, Tuple

import pytest

from core.crawler.engines.scrapy_seo.adapter import ScrapySeoAdapter
from core.crawler.engines.siteone.adapter import SiteOneAdapter
from core.crawler.live_crawler import SafeLiveCrawler
from core.crawler.pagerank import InternalPageRankAnalyzer


def _start_server(
    handler_fn: Callable[[str, Dict[str, str]], Tuple[int, Dict[str, str], bytes]],
) -> Tuple[ThreadingHTTPServer, str]:
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            hdrs = {k.lower(): v for k, v in self.headers.items()}
            status, out_headers, body = handler_fn(self.path, hdrs)
            self.send_response(status)
            for k, v in (out_headers or {}).items():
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


@pytest.mark.skipif(
    not SiteOneAdapter().detect_installation(),
    reason="SiteOne CLI executable not installed in staging environment",
)
def test_scenario_01_simple_html_comparative(tmp_path, monkeypatch):
    tdir = tmp_path / "tenants"
    (tdir / "s01" / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tdir))

    def handler(path, hdrs):
        if path == "/":
            links = "".join(f'<a href="/p{i}">Page {i}</a>' for i in range(1, 10))
            return 200, {"Content-Type": "text/html; charset=utf-8"}, f"<html><head><title>Simple Home</title><meta name='description' content='Home meta'></head><body><h1>Home</h1>{links}</body></html>".encode()
        if path.startswith("/p"):
            idx = path[2:]
            return 200, {"Content-Type": "text/html; charset=utf-8"}, f"<html><head><title>Simple Page {idx}</title></head><body><h1>Page {idx}</h1><p>{'word ' * 40}</p></body></html>".encode()
        return 404, {"Content-Type": "text/html"}, b"404"

    server, base_url = _start_server(handler)
    try:
        scrapy_res = ScrapySeoAdapter(tmp_path).crawl(base_url, max_urls=15, tenant_slug="s01", js_render="off", allow_localhost=True)
        siteone_res = SiteOneAdapter().crawl(base_url, max_urls=15, respect_robots_txt=False, output_dir=tmp_path / "so")
        native_crawler = SafeLiveCrawler(base_url, max_urls=15, crawl_delay_sec=0.0, respect_robots_txt=False, allow_localhost=True)
        native_res = native_crawler.crawl()

        assert scrapy_res.success and len(scrapy_res.pages) == 10
        assert siteone_res.success and len(siteone_res.crawl_results) == 10
        assert len(native_res) == 10
    finally:
        server.shutdown()
        server.server_close()


def test_scenario_02_large_site_scale(tmp_path, monkeypatch):
    tdir = tmp_path / "tenants"
    (tdir / "s02" / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tdir))
    total_pages = 250

    def handler(path, hdrs):
        if path == "/":
            links = "".join(f'<a href="/n/{i}">Node {i}</a>' for i in range(1, total_pages))
            return 200, {"Content-Type": "text/html; charset=utf-8"}, f"<html><head><title>Scale Hub</title></head><body><h1>Hub</h1>{links}</body></html>".encode()
        if path.startswith("/n/"):
            i = path.split("/")[-1]
            nxt = int(i) + 1
            extra = f'<a href="/n/{nxt}">Next</a>' if nxt < total_pages else ""
            return 200, {"Content-Type": "text/html; charset=utf-8"}, f"<html><head><title>Node {i}</title></head><body><h1>Node {i}</h1>{extra}<p>{'content ' * 35}</p></body></html>".encode()
        return 404, {"Content-Type": "text/plain"}, b""

    server, base_url = _start_server(handler)
    try:
        res = ScrapySeoAdapter(tmp_path).crawl(
            base_url, max_urls=300, concurrency=32, tenant_slug="s02", js_render="off", allow_localhost=True
        )
        assert res.success is True
        assert len(res.pages) == total_pages
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.skipif(
    not SiteOneAdapter().detect_installation(),
    reason="SiteOne CLI executable not installed in staging environment",
)
def test_scenario_03_javascript_spa_comparative(tmp_path, monkeypatch):
    tdir = tmp_path / "tenants"
    (tdir / "s03" / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tdir))

    words = " ".join(f"spa_word_{i}" for i in range(160))
    spa_root = f"""<!doctype html><html><head><title></title></head><body><div id="app"></div>
<script>
document.title = "SPA Dynamic Home Title";
var root = document.getElementById("app");
var h = document.createElement("h1");
h.textContent = "SPA Dynamic H1";
root.appendChild(h);
var p = document.createElement("p");
p.textContent = "{words}";
root.appendChild(p);
[["/js-route", "JS Target"], ["/a", "A"], ["/b", "B"]].forEach(function(item) {{
  var a = document.createElement("a");
  a.setAttribute("href", item[0]);
  a.textContent = item[1];
  root.appendChild(a);
}});
</script></body></html>"""

    def handler(path, hdrs):
        if path == "/":
            return 200, {"Content-Type": "text/html; charset=utf-8"}, spa_root.encode("utf-8")
        if path in ("/js-route", "/a", "/b"):
            return 200, {"Content-Type": "text/html; charset=utf-8"}, f"<html><head><title>Target {path}</title></head><body><h1>Target {path}</h1></body></html>".encode("utf-8")
        return 404, {"Content-Type": "text/html"}, b""

    server, base_url = _start_server(handler)
    try:
        scrapy_off = ScrapySeoAdapter(tmp_path).crawl(base_url, max_urls=10, tenant_slug="s03", js_render="off", persist_to_db=False, allow_localhost=True)
        scrapy_auto = ScrapySeoAdapter(tmp_path).crawl(base_url, max_urls=10, tenant_slug="s03", js_render="auto", allow_localhost=True)
        native_only = SafeLiveCrawler(base_url, max_urls=10, crawl_delay_sec=0.0, respect_robots_txt=False, allow_localhost=True).crawl()

        # Without JS, root has empty H1 and never discovers /js-route
        assert scrapy_off.pages[0].h1 == []
        assert len(native_only) == 1
        assert all("/js-route" not in p.url for p in scrapy_off.pages)

        # With selective Playwright auto mode, root extracts H1, title, words, AND follows /js-route
        root_auto = next(p for p in scrapy_auto.pages if p.url == base_url + "/")
        assert root_auto.js_rendered is True
        assert root_auto.js_dependent is True
        assert root_auto.title == "SPA Dynamic Home Title"
        assert root_auto.h1 == ["SPA Dynamic H1"]
        assert any(p.url.endswith("/js-route") for p in scrapy_auto.pages)
        assert any(f["issue_type"] == "JS_DEPENDENT_SEO_ELEMENT" for f in scrapy_auto.findings)

        so_browser = SiteOneAdapter().crawl(base_url, browser=True, max_urls=10, respect_robots_txt=False, output_dir=tmp_path / "sob")
        assert so_browser.success is True
    finally:
        server.shutdown()
        server.server_close()


def test_scenario_04_multilingual_hreflang(tmp_path, monkeypatch):
    tdir = tmp_path / "tenants"
    (tdir / "s04" / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tdir))

    def handler(path, hdrs):
        if path in ("/", "/fa"):
            html = """<html lang="fa-IR"><head><title>نسخه فارسی</title>
<link rel="alternate" hreflang="fa-IR" href="/fa">
<link rel="alternate" hreflang="en-US" href="/en">
<link rel="alternate" hreflang="x-default" href="/fa">
</head><body><h1>صفحه فارسی</h1><a href="/fa">FA</a><a href="/en">EN</a><a href="/broken-hl">Broken HL</a></body></html>"""
            return 200, {"Content-Type": "text/html; charset=utf-8"}, html.encode("utf-8")
        if path == "/en":
            # Valid bidirectional return tag
            html = """<html lang="en-US"><head><title>English Version</title>
<link rel="alternate" hreflang="fa-IR" href="/fa">
<link rel="alternate" hreflang="en-US" href="/en">
</head><body><h1>English Page</h1></body></html>"""
            return 200, {"Content-Type": "text/html; charset=utf-8"}, html.encode("utf-8")
        if path == "/broken-hl":
            # Invalid lang code & missing self-ref & points to /en which doesn't link back to /broken-hl
            html = """<html lang="de"><head><title>Broken Hreflang</title>
<link rel="alternate" hreflang="invalid_123" href="/en">
</head><body><h1>Broken</h1></body></html>"""
            return 200, {"Content-Type": "text/html; charset=utf-8"}, html.encode("utf-8")
        return 404, {"Content-Type": "text/html"}, b""

    server, base_url = _start_server(handler)
    try:
        res = ScrapySeoAdapter(tmp_path).crawl(base_url, max_urls=15, tenant_slug="s04", js_render="off", allow_localhost=True)
        types = {f["issue_type"] for f in res.findings}
        assert "INVALID_HREFLANG_CODE" in types
        assert "HREFLANG_MISSING_SELF_REF" in types
        assert "HREFLANG_MISSING_RETURN_TAG" in types
    finally:
        server.shutdown()
        server.server_close()


def test_scenario_05_multihop_redirects_and_loop(tmp_path, monkeypatch):
    tdir = tmp_path / "tenants"
    (tdir / "s05" / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tdir))

    def handler(path, hdrs):
        if path == "/":
            return 200, {"Content-Type": "text/html"}, b'<html><head><title>Home</title></head><body><h1>H</h1><a href="/hop1">Chain</a><a href="/to404">Broken</a><a href="/loop-a">Loop</a></body></html>'
        if path == "/hop1":
            return 301, {"Location": "/hop2"}, b""
        if path == "/hop2":
            return 302, {"Location": "/final"}, b""
        if path == "/final":
            return 200, {"Content-Type": "text/html"}, b"<html><head><title>Final</title></head><body><h1>Final Destination</h1></body></html>"
        if path == "/to404":
            return 301, {"Location": "/missing-404"}, b""
        if path == "/loop-a":
            return 301, {"Location": "/loop-b"}, b""
        if path == "/loop-b":
            return 301, {"Location": "/loop-a"}, b""
        return 404, {"Content-Type": "text/html"}, b"404"

    server, base_url = _start_server(handler)
    try:
        scrapy_res = ScrapySeoAdapter(tmp_path).crawl(base_url, max_urls=20, tenant_slug="s05", js_render="off", allow_localhost=True)
        types = {f["issue_type"] for f in scrapy_res.findings}
        assert "REDIRECT_CHAIN" in types
        assert "TEMPORARY_REDIRECT" in types
        assert "REDIRECT_LOOP" in types
        assert "REDIRECT_TO_BROKEN_URL" in types
        assert len(scrapy_res.redirects) >= 3
    finally:
        server.shutdown()
        server.server_close()


def test_scenario_06_exact_and_near_duplicates(tmp_path, monkeypatch):
    tdir = tmp_path / "tenants"
    (tdir / "s06" / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tdir))

    base_para = "تعمیر تخصصی یخچال سامسونگ در اصفهان با ضمانت کتبی و اعزام فوری تکنسین در محل انجام میشود " * 8
    near_para = base_para.replace("اعزام فوری تکنسین", "اعزام سریع تعمیرکار", 1)

    def handler(path, hdrs):
        if path == "/":
            return 200, {"Content-Type": "text/html; charset=utf-8"}, b'<html><head><title>Home</title></head><body><h1>Home</h1><a href="/dup1">D1</a><a href="/dup2">D2</a><a href="/near1">N1</a><a href="/near2">N2</a></body></html>'
        if path in ("/dup1", "/dup2"):
            return 200, {"Content-Type": "text/html; charset=utf-8"}, f"<html><head><title>Exact Title</title></head><body><h1>Exact H1</h1><p>{base_para}</p></body></html>".encode("utf-8")
        if path == "/near1":
            return 200, {"Content-Type": "text/html; charset=utf-8"}, f"<html><head><title>Near 1</title></head><body><h1>Near H1 One</h1><p>متفاوت_اولی {base_para}</p></body></html>".encode("utf-8")
        if path == "/near2":
            return 200, {"Content-Type": "text/html; charset=utf-8"}, f"<html><head><title>Near 2</title></head><body><h1>Near H1 Two</h1><p>متفاوت_دومی {near_para}</p></body></html>".encode("utf-8")
        return 404, {"Content-Type": "text/html"}, b""

    server, base_url = _start_server(handler)
    try:
        res = ScrapySeoAdapter(tmp_path).crawl(base_url, max_urls=15, tenant_slug="s06", js_render="off", allow_localhost=True)
        types = {f["issue_type"] for f in res.findings}
        assert "EXACT_DUPLICATE_CONTENT" in types
        assert "NEAR_DUPLICATE_CONTENT" in types
        assert "DUPLICATE_TITLE" in types
        assert "DUPLICATE_H1" in types
    finally:
        server.shutdown()
        server.server_close()


def test_scenario_07_restrictive_robots_and_sitemap(tmp_path, monkeypatch):
    tdir = tmp_path / "tenants"
    (tdir / "s07" / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tdir))

    def handler(path, hdrs):
        if path == "/robots.txt":
            return 200, {"Content-Type": "text/plain"}, b"User-agent: *\nDisallow: /admin/\nAllow: /admin/public\nSitemap: /custom-sitemap.xml\n"
        if path == "/custom-sitemap.xml":
            return 200, {"Content-Type": "application/xml"}, b"<urlset><url><loc>/</loc></url><url><loc>/orphan-url</loc></url><url><loc>/admin/panel</loc></url></urlset>"
        if path == "/":
            return 200, {"Content-Type": "text/html"}, b'<html><head><title>Home</title></head><body><h1>H</h1><a href="/admin/panel">Admin</a><a href="/admin/public">Public Admin</a></body></html>'
        return 200, {"Content-Type": "text/html"}, f"<html><head><title>{path}</title></head><body><h1>{path}</h1></body></html>".encode("utf-8")

    server, base_url = _start_server(handler)
    try:
        res = ScrapySeoAdapter(tmp_path).crawl(base_url, max_urls=15, tenant_slug="s07", js_render="off", allow_localhost=True)
        by_path = {p.url.replace(base_url, ""): p for p in res.pages}
        assert by_path["/admin/panel"].blocked_by_robots_txt is True
        assert by_path["/admin/public"].status_code == 200 and not by_path["/admin/public"].blocked_by_robots_txt
        assert "/orphan-url" in by_path
        types = {f["issue_type"] for f in res.findings}
        assert "BLOCKED_BY_ROBOTS_TXT" in types
        assert "ORPHAN_PAGE" in types
        assert "NON_INDEXABLE_IN_SITEMAP" in types
    finally:
        server.shutdown()
        server.server_close()


def test_scenario_08_complex_link_graph_and_pagerank(tmp_path, monkeypatch):
    tdir = tmp_path / "tenants"
    (tdir / "s08" / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tdir))

    def handler(path, hdrs):
        if path == "/":
            return 200, {"Content-Type": "text/html"}, b'<html><head><title>Root</title></head><body><header><a href="/hub">Main Hub</a></header><nav><a href="/d1" rel="nofollow">click here</a></nav><footer><a href="/broken-404">Broken</a></footer></body></html>'
        if path == "/d1":
            return 200, {"Content-Type": "text/html"}, b'<html><head><title>D1</title></head><body><a href="/hub">Back to Hub</a><a href="/d2">D2</a></body></html>'
        if path == "/d2":
            return 200, {"Content-Type": "text/html"}, b'<html><head><title>D2</title></head><body><a href="/hub">Hub</a><a href="/d3">D3</a></body></html>'
        if path == "/d3":
            return 200, {"Content-Type": "text/html"}, b'<html><head><title>D3</title></head><body><a href="/hub">Hub</a><a href="/d4">D4</a></body></html>'
        if path == "/d4":
            return 200, {"Content-Type": "text/html"}, b'<html><head><title>D4</title></head><body><a href="/hub">Hub</a></body></html>'
        if path == "/hub":
            return 200, {"Content-Type": "text/html"}, b'<html><head><title>Authority Hub</title></head><body><h1>Hub</h1><p>Hub content</p></body></html>'
        return 404, {"Content-Type": "text/html"}, b"404"

    server, base_url = _start_server(handler)
    try:
        res = ScrapySeoAdapter(tmp_path).crawl(base_url, max_urls=20, tenant_slug="s08", js_render="off", allow_localhost=True)
        pr = InternalPageRankAnalyzer.calculate_pagerank(res.crawl_results, root_url=base_url)
        top_url = pr["top_hubs"][0]["url"]
        assert top_url.endswith("/hub")
        assert any(p.crawl_depth >= 4 for p in res.pages)
        types = {f["issue_type"] for f in res.findings}
        assert "DEEP_CRAWL_DEPTH" in types
        assert "BROKEN_INTERNAL_LINK" in types
        assert "GENERIC_ANCHOR_TEXT" in types
        assert any(e.is_nofollow and e.zone == "nav" for e in res.links)
    finally:
        server.shutdown()
        server.server_close()


def test_scenario_09_structured_data_offline_validation(tmp_path, monkeypatch):
    tdir = tmp_path / "tenants"
    (tdir / "s09" / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tdir))

    def handler(path, hdrs):
        if path == "/":
            html = """<html><head><title>Schema Home</title>
<meta property="og:title" content="Schema Site">
<meta name="twitter:card" content="summary">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Organization","name":"SerpTect"}</script>
</head><body><h1>Home</h1><a href="/bad-schema">Bad Schema</a><div itemscope itemtype="https://schema.org/Product"><span itemprop="name">Widget</span></div></body></html>"""
            return 200, {"Content-Type": "text/html; charset=utf-8"}, html.encode("utf-8")
        if path == "/bad-schema":
            html = """<html><head><title>Bad Schema</title>
<script type="application/ld+json">{broken json here</script>
</head><body><h1>Bad</h1></body></html>"""
            return 200, {"Content-Type": "text/html; charset=utf-8"}, html.encode("utf-8")
        return 404, {"Content-Type": "text/html"}, b""

    server, base_url = _start_server(handler)
    try:
        res = ScrapySeoAdapter(tmp_path).crawl(base_url, max_urls=10, tenant_slug="s09", js_render="off", allow_localhost=True)
        root_p = next(p for p in res.pages if p.url == base_url + "/")
        bad_p = next(p for p in res.pages if p.url.endswith("/bad-schema"))
        assert "Organization" in root_p.schemas["schema_types"]
        assert "Product" in root_p.schemas["schema_types"]
        assert root_p.schemas["json_ld_valid"] is True
        assert bad_p.schemas["json_ld_valid"] is False
        assert any(f["issue_type"] == "INVALID_JSON_LD" for f in res.findings)
    finally:
        server.shutdown()
        server.server_close()


def test_scenario_10_antibot_429_retry_403_503_timeout_ssrf(tmp_path, monkeypatch):
    tdir = tmp_path / "tenants"
    (tdir / "s10" / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tdir))
    attempts_429 = {"count": 0}

    def handler(path, hdrs):
        if path == "/":
            return 200, {"Content-Type": "text/html"}, b'<html><head><title>Gate</title></head><body><a href="/rate-limit">429</a><a href="/waf-403">403</a><a href="/down-503">503</a><a href="/hang">Hang</a></body></html>'
        if path == "/rate-limit":
            attempts_429["count"] += 1
            if attempts_429["count"] <= 2:
                return 429, {"Retry-After": "0", "Content-Type": "text/plain"}, b"Rate Limited"
            return 200, {"Content-Type": "text/html"}, b"<html><head><title>Recovered 200</title></head><body><h1>Recovered</h1></body></html>"
        if path == "/waf-403":
            return 403, {"Content-Type": "text/html"}, b"Forbidden by WAF"
        if path == "/down-503":
            return 503, {"Content-Type": "text/html"}, b"Service Unavailable"
        if path == "/hang":
            time.sleep(2.2)
            return 200, {"Content-Type": "text/html"}, b"<html><body>Too Late</body></html>"
        return 404, {"Content-Type": "text/html"}, b""

    server, base_url = _start_server(handler)
    try:
        adapter = ScrapySeoAdapter(tmp_path)
        res = adapter.crawl(
            base_url,
            max_urls=15,
            tenant_slug="s10",
            js_render="off",
            allow_localhost=True,
            request_timeout=1.2,
            retry_times=2,
        )
        by_path = {p.url.replace(base_url, ""): p for p in res.pages}
        assert by_path["/rate-limit"].status_code == 200
        assert attempts_429["count"] == 3
        assert by_path["/waf-403"].status_code == 403
        assert by_path["/down-503"].status_code == 503
        assert by_path["/hang"].status_code == 0

        # SSRF private network block check
        blocked = adapter.crawl("http://192.168.1.1/", allow_localhost=False, persist_to_db=False)
        assert blocked.success is False
    finally:
        server.shutdown()
        server.server_close()
