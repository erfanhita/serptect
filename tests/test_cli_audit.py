"""
Tests for SerpTect unified CLI (`core.cli`), standalone HTML report export,
demo tenant visibility in the Web API, and safer default settings.
"""

import pytest

from core.cli import CLI_VERSION, analyze_html_audit, main, render_html_report, run_live_audit
from core.crawler.security import SecurityCrawlerError
from core.web.api.dashboard import NON_PRODUCTION_SLUGS as DASHBOARD_EXCLUDED
from core.web.api.projects import CreateProjectRequest, NON_PRODUCTION_SLUGS as PROJECTS_EXCLUDED
from core.web.api.tasks import NON_PRODUCTION_SLUGS as TASKS_EXCLUDED
from core.web.app import app


def test_cli_version_output(capsys):
    rc = main(["version"])
    assert rc == 0
    captured = capsys.readouterr()
    assert CLI_VERSION in captured.out
    assert app.version == CLI_VERSION


def test_analyze_html_audit_and_geo_report():
    sample_html = """<!doctype html>
    <html lang="en" dir="ltr">
      <head>
        <title>Example Product Page — Fast Guide</title>
        <meta name="description" content="A concise description for testing SerpTect CLI audit output." />
        <link rel="canonical" href="https://example.org/product/" />
        <meta property="og:title" content="Example Product Page" />
        <script type="application/ld+json">
          {"@context":"https://schema.org","@type":"Organization","name":"Example"}
        </script>
      </head>
      <body>
        <h1>Example Product Page</h1>
        <h2>Features</h2>
        <ul><li>Fast</li><li>Local</li></ul>
        <p>By Editorial Team · About us</p>
        <a href="/docs/">Docs</a>
        <a href="https://other.org/ref">External</a>
        <img src="hero.png" />
      </body>
    </html>"""
    report = analyze_html_audit(
        url="https://example.org/product/",
        html_text=sample_html,
        status_code=200,
        include_geo=True,
        robots_txt="User-agent: GPTBot\nDisallow: /\n",
        llms_txt_exists=True,
    )
    assert report["status_code"] == 200
    assert report["onpage"]["canonical"] == "https://example.org/product/"
    assert report["onpage"]["internal_links_count"] == 1
    assert report["onpage"]["external_links_count"] == 1
    assert report["onpage"]["images_missing_alt"] == 1
    assert report["geo"] is not None
    assert "Organization" in report["geo"]["schema_types"]
    assert "GPTBot" in report["geo"]["ai_bots"]["blocked_bots"]

    rendered = render_html_report(report)
    assert "SerpTect Technical SEO &amp; GEO Report" in rendered
    assert "GPTBot" in rendered
    assert "cdn." not in rendered.lower()


def test_cli_live_audit_blocks_ssrf_targets():
    with pytest.raises(SecurityCrawlerError):
        run_live_audit("http://127.0.0.1:8000/", include_geo=False, allow_localhost=False)
    with pytest.raises(SecurityCrawlerError):
        run_live_audit("http://169.254.169.254/latest/meta-data/", include_geo=False, allow_localhost=False)


def test_demo_tenant_is_visible_in_web_api_filters():
    assert "seo_demo_001" not in PROJECTS_EXCLUDED
    assert "seo_demo_001" not in DASHBOARD_EXCLUDED
    assert "seo_demo_001" not in TASKS_EXCLUDED
    assert "temp_tenant_iso_a" in PROJECTS_EXCLUDED


def test_create_project_request_accepts_brand_name_local():
    req = CreateProjectRequest(
        slug="acme_local",
        brand_name_local="Acme Corp",
        primary_domain="https://acme.example.com",
    )
    assert req.brand_name_local == "Acme Corp"
    assert req.brand_name_fa is None


def test_delete_tenant_safety_and_cleanup(tmp_path):
    import json
    from core.application.tenant_use_cases import TenantUseCases
    from core.db.connection import init_database

    init_database(tmp_path)
    t_uc = TenantUseCases(workspace_root=tmp_path)
    t_uc.create_tenant(slug="seo_demo_001", brand_name_fa="DemoTech", primary_domain="https://demo.example.org")
    reg_file = tmp_path / "data" / "projects_registry.json"
    reg_file.write_text(json.dumps({"seo_demo_001": {"brand_name_fa": "DemoTech"}}), encoding="utf-8")

    # Refuse protected template and traversal attempts
    with pytest.raises(ValueError):
        t_uc.delete_tenant("_template")
    with pytest.raises(ValueError):
        t_uc.delete_tenant("../escape")

    res = t_uc.delete_tenant("seo_demo_001", delete_files=True)
    assert res["status"] == "DELETED"
    assert res["files_deleted"] is True
    assert t_uc.get_tenant("seo_demo_001") is None
    assert not (tmp_path / "tenants" / "seo_demo_001").exists()
    assert "seo_demo_001" not in json.loads(reg_file.read_text(encoding="utf-8"))

