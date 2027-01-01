"""
Tests for SerpTect OutboundLinkChecker (lychee Rust CLI + async httpx fallback + SSRF protection + Inlinks mapping).
"""

import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core.crawler.outbound_link_checker import OutboundLinkChecker


def _start_test_server():
    class Handler(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self._handle()

        def do_GET(self):
            self._handle()

        def _handle(self):
            if self.path == "/ok":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"OK")
            elif self.path == "/missing":
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b"Not Found")
            elif self.path == "/bot-gated":
                self.send_response(403)
                self.end_headers()
                self.wfile.write(b"Forbidden")
            else:
                self.send_response(500)
                self.end_headers()

        def log_message(self, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server, f"http://127.0.0.1:{server.server_port}"


def test_outbound_checker_lychee_and_httpx_classify_404_and_403_with_inlinks():
    server, base = _start_test_server()
    try:
        inlinks = {
            f"{base}/ok": ["https://client.test/"],
            f"{base}/missing": ["https://client.test/blog/", "https://client.test/about/"],
            f"{base}/bot-gated": ["https://client.test/contact/"],
        }
        ws_env = os.environ.get("SERPTECT_HOME")
        checker = OutboundLinkChecker(workspace_root=Path(ws_env) if ws_env else Path.cwd())

        # 1. Test lychee (if installed)
        if checker.get_executable_path() is not None:
            rep = checker.check_external_links(inlinks, allow_localhost=True)
            assert rep.success is True
            assert rep.engine == "LYCHEE_RUST"
            assert rep.successful_count == 1
            assert len(rep.broken_links) == 1
            assert rep.broken_links[0].url == f"{base}/missing"
            assert rep.broken_links[0].status_code == 404
            assert rep.broken_links[0].inlinks_count == 2
            assert len(rep.bot_gated_links) == 1
            assert rep.bot_gated_links[0].status_code == 403
            assert any(f["issue_type"] == "BROKEN_EXTERNAL_LINK" and f["severity"] == "HIGH" for f in rep.findings)
            assert any(f["issue_type"] == "EXTERNAL_LINK_BOT_GATED" and f["severity"] == "LOW" for f in rep.findings)

        # 2. Test httpx fallback explicitly
        rep_fb = checker.check_external_links(inlinks, allow_localhost=True, force_fallback=True)
        assert rep_fb.success is True
        assert rep_fb.engine == "HTTPX_FALLBACK"
        assert rep_fb.successful_count == 1
        assert len(rep_fb.broken_links) == 1
        assert rep_fb.broken_links[0].inlinks_count == 2
        assert len(rep_fb.bot_gated_links) == 1
    finally:
        server.shutdown()
        server.server_close()


def test_outbound_checker_ssrf_blocks_loopback_when_disallowed():
    checker = OutboundLinkChecker()
    rep = checker.check_external_links(
        {"http://127.0.0.1:9999/secret": ["https://client.test/"]},
        allow_localhost=False,
    )
    assert rep.success is True
    assert rep.total_external_checked == 0
    assert rep.skipped_ssrf_count == 1
