"""
Tests for SerpTect LocalCwvAuditor (local Google Lighthouse CLI over Playwright Chromium + SSRF protection).
"""

import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import pytest

from core.crawler.cwv_auditor import LocalCwvAuditor


def _start_simple_page_server():
    html = (
        '<!doctype html><html lang="en"><head>'
        '<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>CWV Test Page</title><meta name="description" content="Simple fast page for Lighthouse CWV test.">'
        '</head><body><main><h1>Fast Page Heading</h1><p>Hello Core Web Vitals test content.</p></main></body></html>'
    ).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html)

        def log_message(self, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server, f"http://127.0.0.1:{server.server_port}"


def test_cwv_auditor_ssrf_blocks_localhost_when_disallowed():
    ws_env = os.environ.get("SERPTECT_HOME")
    auditor = LocalCwvAuditor(workspace_root=Path(ws_env) if ws_env else Path.cwd())
    if not auditor.is_available():
        pytest.skip("Local Lighthouse CLI not installed")
    rep = auditor.audit_urls(["http://127.0.0.1:9999/"], allow_localhost=False)
    assert rep.executed is True
    assert rep.success is False
    assert len(rep.results) == 1
    assert rep.results[0].success is False


def test_cwv_auditor_runs_real_local_lighthouse_on_fast_page():
    ws_env = os.environ.get("SERPTECT_HOME")
    auditor = LocalCwvAuditor(workspace_root=Path(ws_env) if ws_env else Path.cwd())
    if not auditor.is_available():
        pytest.skip("Local Lighthouse CLI not installed")
    server, base = _start_simple_page_server()
    try:
        rep = auditor.audit_urls([f"{base}/"], form_factor="mobile", allow_localhost=True)
        assert rep.executed is True
        assert rep.success is True
        assert len(rep.results) == 1
        r = rep.results[0]
        assert r.success is True
        assert r.performance_score is not None and r.performance_score >= 70
        assert r.seo_score is not None and r.seo_score >= 80
        assert r.lcp_ms is not None and r.lcp_ms > 0
        assert r.cls is not None and r.cls >= 0
    finally:
        server.shutdown()
        server.server_close()
