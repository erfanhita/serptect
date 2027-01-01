"""
SerpTect — Web Management UI & REST API Tests
Verifies all 13 management & monitoring views, authentication/authorization boundaries,
path traversal guards, real data persistence, and data provenance annotations.
"""

import pytest
from fastapi.testclient import TestClient
from core.web.app import app

client = TestClient(app)
ACTIVE_TENANT = "acme_coffee"


def test_healthcheck():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data.get("status") == "HEALTHY"
    assert "SerpTect" in data.get("application", "")


def test_static_assets_and_index():
    # Index HTML
    res_index = client.get("/")
    assert res_index.status_code == 200
    assert "text/html" in res_index.headers.get("content-type", "")
    assert "SerpTect" in res_index.text

    # CSS
    res_css = client.get("/static/css/dashboard.css")
    assert res_css.status_code == 200
    assert "text/css" in res_css.headers.get("content-type", "")
    assert "--bg-primary" in res_css.text

    # JS
    res_js = client.get("/static/js/app.js")
    assert res_js.status_code == 200
    js_ct = res_js.headers.get("content-type", "")
    assert "javascript" in js_ct
    assert "initNavigation" in res_js.text


def test_sidebar_toggle_assets():
    """Verify right sidebar collapse toggle elements, CSS classes, and JS functions exist."""
    res_index = client.get("/")
    assert res_index.status_code == 200
    assert "sidebarToggleBtn" in res_index.text
    assert "headerSidebarToggleBtn" in res_index.text
    assert "sidebarBrandIcon" in res_index.text

    res_css = client.get("/static/css/dashboard.css")
    assert res_css.status_code == 200
    assert ".sidebar-collapsed" in res_css.text
    assert ".sidebar-toggle-btn" in res_css.text

    res_js = client.get("/static/js/app.js")
    assert res_js.status_code == 200
    assert "initSidebarToggle" in res_js.text
    assert "toggleSidebar" in res_js.text


def test_dashboard_overview():
    res = client.get(f"/api/v1/dashboard/overview?tenant_slug={ACTIVE_TENANT}")
    assert res.status_code == 200
    data = res.json()
    assert data.get("status") == "SUCCESS"
    assert data.get("data_provenance") == "FIRST_PARTY_MEASURED"

    stats = data.get("global_stats", {})
    assert "total_tenants" in stats
    assert "total_projects" in stats
    assert "system_status" in stats
    assert stats["system_status"] == "OPERATIONAL"

    active_p = data.get("active_project", {})
    assert active_p.get("tenant_slug") == ACTIVE_TENANT
    assert "brand_name" in active_p


def test_projects_endpoints():
    # List projects
    res = client.get("/api/v1/projects")
    assert res.status_code == 200
    data = res.json()
    assert data.get("status") == "SUCCESS"
    assert data.get("total") > 0
    slugs = [t.get("slug") for t in data.get("tenants", [])]
    assert ACTIVE_TENANT in slugs

    # Single project details
    res_det = client.get(f"/api/v1/projects/{ACTIVE_TENANT}")
    assert res_det.status_code == 200
    assert res_det.json().get("tenant", {}).get("slug") == ACTIVE_TENANT

    # 404 for non-existent
    res_404 = client.get("/api/v1/projects/non_existent_tenant_999")
    assert res_404.status_code == 404


def test_seo_overview():
    res = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/overview")
    assert res.status_code == 200
    data = res.json()
    assert data.get("status") == "SUCCESS"
    assert data.get("tenant_slug") == ACTIVE_TENANT

    metrics = data.get("metrics", {})
    for metric_name in ["total_keyword_mappings", "technical_findings_count", "cannibalization_warnings"]:
        assert metric_name in metrics
        assert "value" in metrics[metric_name]
        assert "provenance" in metrics[metric_name]


def test_keywords_endpoints():
    # Keyword bank
    res_bank = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/keywords/bank?limit=10")
    assert res_bank.status_code == 200
    data_bank = res_bank.json()
    assert data_bank.get("status") == "SUCCESS"
    assert "keywords" in data_bank

    # Clusters
    res_cl = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/keywords/clusters")
    assert res_cl.status_code == 200
    assert res_cl.json().get("status") == "SUCCESS"

    # Mappings
    res_map = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/keywords/mappings?limit=10")
    assert res_map.status_code == 200
    data_map = res_map.json()
    assert data_map.get("status") == "SUCCESS"
    assert len(data_map.get("mappings", [])) > 0

    # Opportunities
    res_opp = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/keywords/opportunities")
    assert res_opp.status_code == 200
    assert res_opp.json().get("status") == "SUCCESS"

    # Cannibalization
    res_can = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/keywords/cannibalization")
    assert res_can.status_code == 200
    assert res_can.json().get("status") == "SUCCESS"
    assert "warnings" in res_can.json()
    assert res_can.json().get("total_warnings", 0) >= 0


def test_technical_seo_endpoints():
    # Crawl findings
    res_f = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/technical/findings")
    assert res_f.status_code == 200
    assert res_f.json().get("data_provenance") == "FIELD_OBSERVED"

    # Indexability
    res_idx = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/technical/indexability")
    assert res_idx.status_code == 200

    # Link graph
    res_lg = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/technical/link-graph")
    assert res_lg.status_code == 200

    # Checks & detectors
    res_chk = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/technical/checks")
    assert res_chk.status_code == 200
    checks = res_chk.json()
    assert "engines" in checks
    assert "detectors" in checks


def test_competitors_endpoints():
    res_comp = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/competitors")
    assert res_comp.status_code == 200
    data = res_comp.json()
    assert data.get("status") == "SUCCESS"
    assert data.get("total_competitors") > 0

    # Brief generation with BM25
    res_brief = client.post(
        f"/api/v1/projects/{ACTIVE_TENANT}/competitors/analyze-keyword",
        json={"keyword": "تعمیر پکیج دیواری"}
    )
    assert res_brief.status_code == 200
    assert "brief" in res_brief.json()


def test_workflows_endpoints():
    res_wf = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/workflows")
    assert res_wf.status_code == 200
    data = res_wf.json()
    assert data.get("status") == "SUCCESS"
    assert len(data.get("dag_stages", [])) >= 5

    # Retry stage
    res_retry = client.post(
        f"/api/v1/projects/{ACTIVE_TENANT}/workflows/retry-stage",
        json={"stage_id": "WF-04"}
    )
    assert res_retry.status_code == 200
    assert res_retry.json().get("stage_id") == "WF-04"


def test_reports_endpoints():
    # List reports
    res_reps = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/reports")
    assert res_reps.status_code == 200
    reports = res_reps.json().get("reports", [])
    assert len(reports) > 0

    first_file = reports[0]["filename"]

    # View report
    res_view = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/reports/view?filename={first_file}")
    assert res_view.status_code == 200
    assert res_view.json().get("size_bytes") > 0

    # Path traversal protection test
    res_hack = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/reports/view?filename=../../../../AGENTS.md")
    assert res_hack.status_code in [403, 404]

    # Download report test
    res_down = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/reports/download?filename={first_file}")
    assert res_down.status_code == 200
    assert len(res_down.content) > 0

    # Path traversal protection on download
    res_hack_down = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/reports/download?filename=../../../../AGENTS.md")
    assert res_hack_down.status_code in [403, 404]


def test_approvals_endpoints():
    res_appr = client.get("/api/v1/approvals?limit=5")
    assert res_appr.status_code == 200
    approvals = res_appr.json().get("approvals", [])
    assert len(approvals) > 0

    token = approvals[0]["approval_token"]
    res_dec = client.post(
        f"/api/v1/approvals/{token}/decide",
        json={"decision": "APPROVED", "decided_by": "PYTEST_RUNNER"}
    )
    assert res_dec.status_code == 200
    assert res_dec.json().get("decision") == "APPROVED"


def test_ai_operations_endpoints():
    res_ops = client.get(f"/api/v1/ai-operations?tenant_slug={ACTIVE_TENANT}&limit=10")
    assert res_ops.status_code == 200
    data = res_ops.json()
    assert data.get("status") == "SUCCESS"
    assert "summary" in data
    assert "operations" in data


def test_logs_and_communications_endpoints():
    # Audit trail
    res_aud = client.get(f"/api/v1/logs/audit?tenant_slug={ACTIVE_TENANT}&limit=10")
    assert res_aud.status_code == 200

    # Changes
    res_ch = client.get(f"/api/v1/logs/changes?tenant_slug={ACTIVE_TENANT}&limit=10")
    assert res_ch.status_code == 200

    # Communications list
    res_comms = client.get(f"/api/v1/logs/communications?tenant_slug={ACTIVE_TENANT}")
    assert res_comms.status_code == 200

    # Log new communication
    res_log = client.post(
        "/api/v1/logs/communications",
        json={
            "tenant_slug": ACTIVE_TENANT,
            "communication_type": "MEETING",
            "subject": "بررسی بریف‌های تولید محتوا",
            "summary": "جلسه هم‌راستایی استراتژی کلمات کلیدی",
            "decision": "تایید انتشار مقالات کلاستر یخچال"
        }
    )
    assert res_log.status_code == 200


def test_integrations_and_system_health():
    # Integrations
    res_int = client.get(f"/api/v1/integrations?tenant_slug={ACTIVE_TENANT}")
    assert res_int.status_code == 200
    ints = res_int.json().get("integrations", {})
    assert "google_search_console" in ints
    assert "google_drive" in ints
    assert "siteone_crawler" in ints
    assert "quotas" in ints

    # System health
    res_hlth = client.get(f"/api/v1/system-health?tenant_slug={ACTIVE_TENANT}")
    assert res_hlth.status_code == 200
    hlth = res_hlth.json()
    assert hlth.get("system_status") == "ALL_SYSTEMS_OPERATIONAL"
    assert "global_database" in hlth
    assert hlth.get("global_database", {}).get("journal_mode") == "wal"
    assert "mcp_inventory" in hlth
    assert hlth.get("mcp_inventory", {}).get("groups_count") == 10


def test_workboard_endpoint():
    res = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/workflows/workboard")
    assert res.status_code == 200
    data = res.json()
    assert data.get("status") == "SUCCESS"
    assert "kanban" in data
    kanban = data["kanban"]
    for col in ["backlog", "in_progress", "review_required", "blocked", "completed"]:
        assert col in kanban
    assert "completion_percentage" in data


def test_review_center_and_item_review():
    # 1. Fetch Review Center
    res = client.get(f"/api/v1/approvals/review-center?tenant_slug={ACTIVE_TENANT}")
    assert res.status_code == 200
    data = res.json()
    assert data.get("status") == "SUCCESS"
    assert "review_items" in data
    assert "feedback_history" in data

    # 2. Submit Item Review (Approve)
    res_rev = client.post(
        "/api/v1/approvals/item-review",
        json={
            "item_id": "test_kw_landing_001",
            "tenant_slug": ACTIVE_TENANT,
            "decision": "APPROVED",
            "item_type": "MAPPING",
            "item_title": "نگاشت کلمه تعمیر پکیج به لندینگ اصلی",
            "feedback_notes": "تأیید شد، عنوان و H1 بسیار دقیق است."
        }
    )
    assert res_rev.status_code == 200
    data_rev = res_rev.json()
    assert data_rev.get("status") == "SUCCESS"
    assert data_rev.get("decision") == "APPROVED"

    # 3. Submit Revision Request (Revise)
    res_req = client.post(
        "/api/v1/approvals/item-review",
        json={
            "item_id": "test_kw_landing_002",
            "tenant_slug": ACTIVE_TENANT,
            "decision": "REVISE_REQUESTED",
            "item_type": "MAPPING",
            "item_title": "لندینگ ماشین لباسشویی",
            "feedback_notes": "لطفاً کلمات کلیدی ثانویه مربوط به برند بوش هم به این صفحه اضافه شوند."
        }
    )
    assert res_req.status_code == 200
    assert res_req.json().get("decision") == "REVISE_REQUESTED"


def test_drive_tree_and_sync():
    # 1. Drive 9-folder tree
    res_tree = client.get(f"/api/v1/integrations/drive/tree?tenant_slug={ACTIVE_TENANT}")
    assert res_tree.status_code == 200
    data = res_tree.json()
    assert data.get("status") == "SUCCESS"
    assert "folders" in data
    folder_codes = [f["code"] for f in data["folders"]]
    assert "00_PROJECT_ADMIN" in folder_codes
    assert "02_KEYWORD_INTELLIGENCE" in folder_codes
    assert "07_CLIENT_DELIVERABLES" in folder_codes

    # 2. Fail if not confirmed
    res_fail = client.post(
        "/api/v1/integrations/drive/sync",
        json={
            "tenant_slug": ACTIVE_TENANT,
            "relative_path": "07_CLIENT_DELIVERABLES/Keyword_Master.xlsx",
            "confirmed": False
        }
    )
    assert res_fail.status_code == 400

    # 3. Succeed with confirmed: True
    res_sync = client.post(
        "/api/v1/integrations/drive/sync",
        json={
            "tenant_slug": ACTIVE_TENANT,
            "relative_path": "07_CLIENT_DELIVERABLES/Keyword_Master.xlsx",
            "confirmed": True
        }
    )
    assert res_sync.status_code == 200
    assert res_sync.json().get("sync_status") == "SYNCED"


def test_article_audit_endpoints():
    """Verify Article Audit & Pruning summary, items, export, and markdown report."""
    # 1. Summary
    res_summary = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/article-audit/summary")
    assert res_summary.status_code == 200
    summary_data = res_summary.json()
    assert summary_data.get("status") == "SUCCESS"
    assert summary_data.get("tenant_slug") == ACTIVE_TENANT
    assert summary_data.get("total_articles", 0) > 0
    assert "remove_410_count" in summary_data
    assert "merge_301_count" in summary_data
    assert "cannibalization_split_count" in summary_data
    assert summary_data.get("data_provenance") == "FIRST_PARTY_MEASURED"

    # 2. Items list with limit and filtering
    res_items = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/article-audit/items?limit=10")
    assert res_items.status_code == 200
    items_data = res_items.json()
    assert items_data.get("status") == "SUCCESS"
    assert len(items_data.get("items", [])) == 10
    first_item = items_data["items"][0]
    assert "url" in first_item
    assert "action" in first_item
    assert "title" in first_item

    # 3. Filtered items
    res_410 = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/article-audit/items?action_filter=REMOVE_410&limit=5")
    assert res_410.status_code == 200
    for it in res_410.json().get("items", []):
        assert "410" in it["action"]

    # 4. Search query
    res_search = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/article-audit/items?search=لباسشویی&limit=5")
    assert res_search.status_code == 200
    assert res_search.json().get("status") == "SUCCESS"

    # 5. Export CSV
    res_csv = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/article-audit/export-csv")
    assert res_csv.status_code == 200
    assert "text/csv" in res_csv.headers.get("content-type", "")

    # 6. Report Markdown
    res_md = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/article-audit/report-md")
    assert res_md.status_code == 200
    assert "text/markdown" in res_md.headers.get("content-type", "")
    assert len(res_md.text) > 100

    # 7. Non-existent tenant fallback
    res_non_summary = client.get("/api/v1/projects/non_existent_tenant_xyz/article-audit/summary")
    assert res_non_summary.status_code == 200
    assert res_non_summary.json().get("status") == "NOT_FOUND"

    res_non_items = client.get("/api/v1/projects/non_existent_tenant_xyz/article-audit/items")
    assert res_non_items.status_code == 200
    assert res_non_items.json().get("status") == "NOT_FOUND"


def test_bilingual_ui_defaults_and_switching(monkeypatch):
    """Verify open-source Web UI defaults to English (LTR), supports FA (RTL), and has no client leaks."""
    monkeypatch.delenv("SERPTECT_DEFAULT_LANG", raising=False)

    # 1. Health & UI config default to EN / LTR
    res_cfg = client.get("/api/v1/ui-config")
    assert res_cfg.status_code == 200
    cfg = res_cfg.json()
    assert cfg.get("status") == "SUCCESS"
    assert cfg.get("default_lang") == "en"
    assert cfg.get("default_dir") == "ltr"
    assert cfg.get("supported_langs") == ["en", "fa"]

    res_health = client.get("/health")
    assert res_health.status_code == 200
    assert res_health.json().get("default_lang") == "en"

    # 2. Index HTML renders EN/LTR by default and includes i18n assets + switcher
    res_en = client.get("/")
    assert res_en.status_code == 200
    assert '<html lang="en" dir="ltr" data-theme="light" data-default-lang="en">' in res_en.text
    assert 'id="langSwitcher"' in res_en.text
    assert '/static/js/i18n.js' in res_en.text
    assert '/static/js/locales/dom_translations.js' in res_en.text
    # Zero client-specific or demo_tenant leakage
    assert "demo_tenant" not in res_en.text
    assert "erfanhita.com" not in res_en.text.lower()
    assert "erfanhita_com" not in res_en.text.lower()
    assert 'href="https://github.com/erfanhita/serptect"' in res_en.text

    # 3. Query param ?lang=fa switches HTML shell to FA / RTL
    res_fa_q = client.get("/?lang=fa")
    assert res_fa_q.status_code == 200
    assert '<html lang="fa" dir="rtl" data-theme="light" data-default-lang="en">' in res_fa_q.text

    # 4. Env var SERPTECT_DEFAULT_LANG=fa overrides default to FA / RTL
    monkeypatch.setenv("SERPTECT_DEFAULT_LANG", "fa")
    res_cfg_fa = client.get("/api/v1/ui-config")
    assert res_cfg_fa.status_code == 200
    assert res_cfg_fa.json().get("default_lang") == "fa"
    assert res_cfg_fa.json().get("default_dir") == "rtl"

    res_fa_env = client.get("/")
    assert res_fa_env.status_code == 200
    assert '<html lang="fa" dir="rtl" data-theme="light" data-default-lang="fa">' in res_fa_env.text

    # 5. Query param ?lang=en overrides FA env default
    res_en_q = client.get("/?lang=en")
    assert res_en_q.status_code == 200
    assert '<html lang="en" dir="ltr" data-theme="light" data-default-lang="fa">' in res_en_q.text

    # 6. i18n JS bundles are served cleanly
    res_i18n = client.get("/static/js/i18n.js")
    assert res_i18n.status_code == 200
    assert "SerpTectI18n" in res_i18n.text

    res_dom = client.get("/static/js/locales/dom_translations.js")
    assert res_dom.status_code == 200
    assert "registerDictionaries" in res_dom.text
    assert '"ui.k001"' in res_dom.text


def test_full_site_audit_web_endpoints():
    """Verify Crawl Studio exposes v1.3.0 outbound/CWV engine cards and safe full-audit routes."""
    res_chk = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/technical/checks")
    assert res_chk.status_code == 200
    chk = res_chk.json()
    assert "outbound_checker" in chk
    assert "cwv_auditor" in chk
    assert "outbound_link_checker" in chk.get("detectors", {})
    assert "local_cwv_auditor" in chk.get("detectors", {})

    res_latest = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/technical/full-audit/latest")
    assert res_latest.status_code == 200
    assert res_latest.json().get("status") in ("EMPTY", "SUCCESS")

    res_dl_missing = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/technical/full-audit/download?format=xlsx")
    assert res_dl_missing.status_code in (200, 404)

    res_dl_bad_fmt = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/technical/full-audit/download?format=env")
    assert res_dl_bad_fmt.status_code == 422

    res_trav = client.get("/api/v1/projects/../../etc/technical/full-audit/latest")
    assert res_trav.status_code in (403, 404)




