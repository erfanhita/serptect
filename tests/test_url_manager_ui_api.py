"""REST API and export verification tests for URL Management & Site Migration."""

import io
import json
import re
from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from core.web.app import app

client = TestClient(app)
TENANT = "acme_coffee"


def test_url_manager_overview_and_qa_gates():
    res = client.get(f"/api/v1/projects/{TENANT}/url-manager/overview")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "SUCCESS"
    assert data["tenant_slug"] == TENANT
    assert data["domain"] == "https://acme-coffee.example.com"

    checks = data["validation_checks"]
    assert checks["passed"] is True, f"QA gate failed: {checks}"
    assert checks["redirect_chains_count"] == 0
    assert checks["redirect_loops_count"] == 0
    assert checks["empty_301_targets_count"] == 0
    assert checks["unbacked_301_targets_count"] == 0
    assert checks["live_crawled_200_missing_count"] == 0
    assert checks["persian_in_new_urls_count"] == 0
    assert checks["dates_in_new_urls_count"] == 0
    assert checks["invalid_slug_format_count"] == 0
    assert checks["homepage_lazy_redirects_count"] == 0
    assert checks["duplicate_new_pages_count"] == 0
    assert checks["overlap_new_vs_migrated_count"] == 0
    assert checks["live_sitemap_coverage_pct"] == 100.0
    assert checks["wp_redirection_coverage_pct"] == 100.0

    summary = data["summary"]
    assert summary["live_sitemap_urls_audited"] >= 2
    assert summary["final_new_site_pages_count"] >= 1


def test_url_manager_redirects_filters_and_hygiene():
    res = client.get(f"/api/v1/projects/{TENANT}/url-manager/redirects?limit=1000")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "SUCCESS"
    items = data["items"]
    assert len(items) == data["total_filtered"]
    assert len(items) >= 2

    for it in items:
        assert it.get("live_http_label") in ("200", "301", "404", "301→404")
        if it["http_action"] in ("REDIRECT_301", "MERGE_301"):
            tp = it["target_path"]
            assert tp and tp != "/", f"Invalid target path on {it['rule_id']}: {tp}"
            assert not re.search(r"[\u0600-\u06FF]", tp), f"RTL char in new URL: {tp}"
            assert not re.search(r"/20\d\d/\d\d", tp), f"Date in new URL: {tp}"

    sm_res = client.get(f"/api/v1/projects/{TENANT}/url-manager/redirects?group=LIVE_SITEMAP_ALL&limit=500").json()
    assert sm_res["total_filtered"] >= 2


def test_url_manager_new_pages_and_blueprint():
    np_res = client.get(f"/api/v1/projects/{TENANT}/url-manager/new-pages?limit=500")
    assert np_res.status_code == 200
    np_data = np_res.json()
    assert np_data["status"] == "SUCCESS"

    seen_paths = set()
    for np_item in np_data["items"]:
        tp = np_item["target_path"]
        assert tp not in seen_paths, f"Duplicate new page URL: {tp}"
        seen_paths.add(tp)
        assert not re.search(r"[\u0600-\u06FF]", tp)
        assert not re.search(r"/20\d\d/\d\d", tp)

    bp_res = client.get(f"/api/v1/projects/{TENANT}/url-manager/blueprint?limit=500")
    assert bp_res.status_code == 200
    bp_data = bp_res.json()
    assert bp_data["status"] == "SUCCESS"
    assert bp_data["total_filtered"] >= 1


def test_url_manager_override_validation_and_persistence():
    # Reject non-ASCII / RTL slug
    bad1 = client.patch(
        f"/api/v1/projects/{TENANT}/url-manager/override",
        json={"item_type": "new_page", "item_key": "PG-NEW-01", "target_path": "/\u0635\u0641\u062d\u0647"},
    )
    assert bad1.status_code == 422

    # Reject dated slug
    bad2 = client.patch(
        f"/api/v1/projects/{TENANT}/url-manager/override",
        json={"item_type": "new_page", "item_key": "PG-NEW-01", "target_path": "/2026/12/air-fryer"},
    )
    assert bad2.status_code == 422

    # Valid status update on an existing redirect source path & cleanup
    ov_path = Path.cwd() / "tenants" / TENANT / "data" / "url_migration_overrides.json"
    prev_ov = ov_path.read_text(encoding="utf-8") if ov_path.exists() else None
    try:
        ok = client.patch(
            f"/api/v1/projects/{TENANT}/url-manager/override",
            json={"item_type": "redirect", "item_key": "/2025/01/05/old-espresso-deals", "implementation_status": "APPROVED"},
        )
        assert ok.status_code == 200
        assert ok.json()["validation_checks"]["passed"] is True
    finally:
        if prev_ov is None:
            if ov_path.exists():
                ov_path.unlink()
        else:
            ov_path.write_text(prev_ov, encoding="utf-8")
        client.post(f"/api/v1/projects/{TENANT}/url-manager/rebuild")


def test_url_manager_all_exports_and_web_ui():
    for fmt in ("xlsx", "docx", "csv", "nginx", "nextjs", "htaccess", "md", "json"):
        res = client.get(f"/api/v1/projects/{TENANT}/url-manager/export/{fmt}")
        assert res.status_code == 200, f"Export {fmt} failed"
        assert len(res.content) > 100, f"Export {fmt} unexpectedly empty"

    nj = client.get(f"/api/v1/projects/{TENANT}/url-manager/export/nextjs")
    parsed = json.loads(nj.content.decode("utf-8"))
    assert "redirects" in parsed and isinstance(parsed["redirects"], list)

    idx = client.get("/")
    assert idx.status_code == 200
    html = idx.text
    assert 'data-tab="url_manager"' in html
    assert 'id="view-url_manager"' in html
    assert "/static/js/url_manager.js" in html


def test_developer_execution_docx_and_xlsx_have_zero_seo_fluff():
    """Verifies DOCX and XLSX deliverables contain pure execution specs with zero GSC/SEO chatter."""
    docx_res = client.get(f"/api/v1/projects/{TENANT}/url-manager/export/docx")
    assert docx_res.status_code == 200
    doc = Document(io.BytesIO(docx_res.content))
    all_text = "\n".join(p.text for p in doc.paragraphs)
    for tbl in doc.tables:
        for row in tbl.rows:
            all_text += "\n" + " | ".join(c.text for c in row.cells)

    forbidden = ["GSC", "FIRST_PARTY_MEASURED", "FIELD_OBSERVED"]
    for word in forbidden:
        assert word not in all_text, f"SEO fluff leaked into developer DOCX: {word}"

    assert len(doc.tables) == 3

    xlsx_res = client.get(f"/api/v1/projects/{TENANT}/url-manager/export/xlsx")
    assert xlsx_res.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx_res.content))
    assert wb.sheetnames == ["01_Execution_Redirects", "02_New_Pages", "03_Final_Sitemap_200", "04_Server_Rules"]
