"""
Real Headless Chromium Tests for PlaywrightRendererPool (SSR vs CSR SPA diff, Nested Async Loop, Timeout, SSRF).
"""

import asyncio
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, Tuple

from core.crawler.engines.playwright_renderer import PlaywrightRendererPool


def _start_spa_server() -> Tuple[ThreadingHTTPServer, str]:
    spa_body_words = " ".join(f"سئو_محتوا_{i}" for i in range(180))
    spa_html = f"""<!doctype html>
<html>
<head><meta charset="utf-8"><title></title></head>
<body>
  <div id="root"></div>
  <noscript>Please enable JavaScript</noscript>
  <script>
    document.title = "Rendered SPA SEO Title";
    var canon = document.createElement("link");
    canon.rel = "canonical";
    canon.href = window.location.origin + "/spa-canonical";
    document.head.appendChild(canon);

    var root = document.getElementById("root");
    root.innerHTML = '<h1>Client Rendered H1 Heading</h1>' +
      '<p>{spa_body_words}</p>' +
      '<a href="/js-link-1">Link 1</a>' +
      '<a href="/js-link-2">Link 2</a>' +
      '<a href="/js-link-3">Link 3</a>' +
      '<a href="/js-link-4">Link 4</a>';
  </script>
</body>
</html>"""

    ssr_html = f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Static SSR Page Title</title>
  <link rel="canonical" href="/ssr">
</head>
<body>
  <h1>Static SSR H1 Heading</h1>
  <p>{spa_body_words}</p>
  <a href="/about">About</a>
</body>
</html>"""

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/spa":
                data = spa_html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(data)
            elif self.path == "/ssr":
                data = ssr_html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(data)
            elif self.path == "/slow":
                time.sleep(3.5)
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"<h1>Slow</h1>")
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server, f"http://127.0.0.1:{server.server_port}"


def test_playwright_health_and_real_spa_rendering():
    health = PlaywrightRendererPool.check_health()
    assert health["installed"] is True
    assert health["browser_available"] is True
    assert health["status"] == "HEALTHY"
    assert health["browser_path"]

    server, base_url = _start_spa_server()
    try:
        import urllib.request

        raw_spa = urllib.request.urlopen(f"{base_url}/spa", timeout=5).read().decode("utf-8")
        raw_ssr = urllib.request.urlopen(f"{base_url}/ssr", timeout=5).read().decode("utf-8")

        pool = PlaywrightRendererPool()
        results: Dict[str, Dict] = pool.render_urls_sync(
            urls=[f"{base_url}/spa", f"{base_url}/ssr", f"{base_url}/slow"],
            raw_html_map={
                f"{base_url}/spa": raw_spa,
                f"{base_url}/ssr": raw_ssr,
                f"{base_url}/slow": "",
            },
            base_domain=base_url,
            max_contexts=3,
            wait_until="load",
            page_timeout_ms=1200,
            allow_localhost=True,
        )

        spa_res = results[f"{base_url}/spa"]
        assert spa_res["success"] is True
        spa_diff = spa_res["diff"]
        assert spa_diff["js_dependent"] is True
        assert spa_diff["title_changed"] is True
        assert spa_diff["rendered_title"] == "Rendered SPA SEO Title"
        assert spa_diff["rendered_h1"] == ["Client Rendered H1 Heading"]
        assert spa_diff["raw_word_count"] < 15
        assert spa_diff["rendered_word_count"] >= 150
        assert len(spa_diff["injected_internal_links"]) == 4
        assert spa_diff["canonical_changed"] is True

        ssr_res = results[f"{base_url}/ssr"]
        assert ssr_res["success"] is True
        assert ssr_res["diff"]["js_dependent"] is False

        slow_res = results[f"{base_url}/slow"]
        assert slow_res["success"] is False
        assert slow_res.get("error")
    finally:
        server.shutdown()
        server.server_close()


def test_playwright_nested_asyncio_and_ssrf_guard():
    server, base_url = _start_spa_server()
    try:
        pool = PlaywrightRendererPool()

        async def _inside_loop():
            return pool.render_urls_sync(
                urls=[f"{base_url}/ssr", "http://127.0.0.1:9/blocked-ssrf"],
                base_domain=base_url,
                max_contexts=1,
                wait_until="load",
                allow_localhost=False,
            )

        out = asyncio.run(_inside_loop())
        assert out[f"{base_url}/ssr"]["success"] is False
        assert "SecurityViolation" in str(out[f"{base_url}/ssr"].get("error", "")) or "blocked" in str(out[f"{base_url}/ssr"].get("error", "")).lower()
    finally:
        server.shutdown()
        server.server_close()


def test_playwright_captures_console_errors_blocked_robots_resources_and_mobile():
    class _DiagHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/robots.txt":
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"User-agent: *\nDisallow: /private-assets/\n")
            elif self.path == "/private-assets/app.js":
                self.send_response(200)
                self.send_header("Content-Type", "application/javascript")
                self.end_headers()
                self.wfile.write(b"console.error('Simulated runtime error for audit');")
            elif self.path == "/page":
                html = (
                    '<!doctype html><html><head><title>Diag Page</title>'
                    '<link rel="stylesheet" href="/private-assets/style.css">'
                    '</head><body><h1>Diag</h1>'
                    '<script src="/private-assets/app.js"></script>'
                    '</body></html>'
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(html)
            else:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"body{}")

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), _DiagHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    try:
        pool = PlaywrightRendererPool()
        out = pool.render_urls_sync(
            urls=[f"{base_url}/page"],
            base_domain=base_url,
            max_contexts=1,
            wait_until="load",
            allow_localhost=True,
            mobile=True,
            check_robots_resources=True,
        )
        res = out[f"{base_url}/page"]
        assert res["success"] is True
        assert res["emulated_device"] == "mobile"
        assert any("Simulated runtime error" in e for e in res["console_errors"])
        blocked_urls = {b["url"] for b in res["blocked_by_robots_resources"]}
        assert f"{base_url}/private-assets/app.js" in blocked_urls
        assert f"{base_url}/private-assets/style.css" in blocked_urls
    finally:
        server.shutdown()
        server.server_close()
