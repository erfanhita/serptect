"""
End-to-end integration tests for SerpTect FullSiteAuditPipeline (Canva-ready JSON, MD, XLSX, template sampling, scoring).
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core.crawler.full_site_audit_pipeline import (
    FullSiteAuditPipeline,
    compute_health_score,
    select_representative_templates,
)
from core.crawler.models import UnifiedCrawlPage


def _start_mini_site():
    home_html = """<!doctype html><html lang="en"><head>
      <title>Mini Client Site — Technical SEO Test Home</title>
      <meta name="description" content="Home page description for our end-to-end pipeline verification.">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <meta property="og:title" content="Mini Client Site">
      <link rel="canonical" href="/">
    </head><body>
      <h1>Welcome to Mini Client Site</h1>
      <p>{words}</p>
      <a href="/blog/post-1">Blog Post 1</a>
      <a href="/broken-internal">Broken Link</a>
    </body></html>""".replace("{words}", "technical seo crawl audit content " * 40).encode("utf-8")

    blog_html = """<!doctype html><html lang="en"><head>
      <title>Blog Post 1 — Deep Technical SEO Guide</title>
      <meta name="description" content="Detailed blog post for full-site audit testing.">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <meta property="og:title" content="Blog Post 1">
      <link rel="canonical" href="/blog/post-1">
    </head><body>
      <h1>Blog Post 1 Heading</h1>
      <p>{words}</p>
      <a href="/">Home</a>
    </body></html>""".replace("{words}", "structured data crawl depth internal pagerank " * 40).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/robots.txt":
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"User-agent: *\nAllow: /\n")
            elif self.path == "/":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(home_html)
            elif self.path == "/blog/post-1":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(blog_html)
            else:
                self.send_response(404)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<h1>404 Not Found</h1>")

        def log_message(self, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server, f"http://127.0.0.1:{server.server_port}"


def test_select_representative_templates_picks_diverse_buckets():
    pages = [
        UnifiedCrawlPage(url="https://site.test/", status_code=200, content_type="text/html", inlinks_count=20),
        UnifiedCrawlPage(url="https://site.test/blog/a", status_code=200, content_type="text/html", inlinks_count=3),
        UnifiedCrawlPage(url="https://site.test/blog/b", status_code=200, content_type="text/html", inlinks_count=12),
        UnifiedCrawlPage(url="https://site.test/products/p1", status_code=200, content_type="text/html", inlinks_count=8),
        UnifiedCrawlPage(url="https://site.test/about", status_code=200, content_type="text/html", inlinks_count=5),
    ]
    picked = select_representative_templates(pages, "https://site.test/", limit=3)
    assert picked[0] == "https://site.test/"
    assert "https://site.test/blog/b" in picked  # highest inlinks in /blog/* bucket
    assert len(picked) == 3


def test_compute_health_score_bounds_and_grades():
    score_clean, grade_clean, _ = compute_health_score(20, [], {}, 0, geo_access_rate=100.0)
    assert score_clean == 100 and grade_clean == "A"

    bad_findings = [{"severity": "CRITICAL", "category": "HTTP_STATUS"} for _ in range(10)]
    score_bad, grade_bad, _ = compute_health_score(10, bad_findings, {"broken_assets_count": 5}, 5, geo_access_rate=20.0)
    assert score_bad < 75 and grade_bad in ("C", "D", "F")


def test_full_site_audit_pipeline_exports_canva_json_md_and_xlsx(tmp_path):
    server, base = _start_mini_site()
    try:
        out_dir = tmp_path / "audit_out"
        pipeline = FullSiteAuditPipeline(workspace_root=tmp_path)
        res = pipeline.run(
            url=base,
            max_urls=10,
            js_render="sample",
            js_sample_limit=2,
            run_siteone_assets=False,
            check_outbound_links=False,
            run_geo_audit=True,
            run_cwv=False,
            allow_localhost=True,
            output_dir=out_dir,
        )
        assert res.success is True
        assert res.json_path and Path(res.json_path).exists()
        assert res.markdown_path and Path(res.markdown_path).exists()
        assert res.xlsx_path and Path(res.xlsx_path).exists()

        data = json.loads(Path(res.json_path).read_text(encoding="utf-8"))
        assert data["schema_version"] == "1.0"
        assert data["deck_ready"] is True
        assert len(data["slide_cards"]) == 5
        assert data["executive_kpis"]["pages_crawled_html"] >= 2
        assert data["executive_kpis"]["broken_internal_urls"] >= 1
        assert any(g["issue_type"] == "HTTP_404" for g in data["issues_grouped"])
        assert data["js_rendering"]["rendered_urls"]

        # Verify Excel workbook has all 7 Screaming Frog-style sheets
        from openpyxl import load_workbook
        wb = load_workbook(res.xlsx_path)
        assert set(wb.sheetnames) >= {
            "Executive Summary",
            "Issues Summary",
            "All Pages",
            "All Findings",
            "Outbound Links",
            "Assets & Images",
            "CWV & Templates",
        }
    finally:
        server.shutdown()
        server.server_close()
