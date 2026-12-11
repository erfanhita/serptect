import json
from pathlib import Path
from fastapi.testclient import TestClient

from core.crawler.engines.scrapy_seo import runner as scrapy_runner
from core.crawler.live_sync import sync_tenant_tag_live_statuses
from core.web.app import app

client = TestClient(app)


def test_scrapy_runner_sets_autothrottle_target_concurrency(tmp_path, monkeypatch):
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(
        json.dumps(
            {
                "start_url": "https://example.com",
                "concurrency": 8,
                "download_delay": 0.1,
                "max_urls": 25,
                "output_ndjson": str(tmp_path / "out.ndjson"),
            }
        ),
        encoding="utf-8",
    )

    captured = {}

    class DummyProcess:
        def __init__(self, settings):
            captured["settings"] = settings

        def crawl(self, *args, **kwargs):
            captured["crawled"] = True

        def start(self):
            captured["started"] = True

    monkeypatch.setattr(scrapy_runner, "CrawlerProcess", DummyProcess)
    rc = scrapy_runner.run_from_config(cfg_path)
    assert rc == 0
    assert captured["crawled"] is True
    assert captured["started"] is True
    assert captured["settings"]["AUTOTHROTTLE_TARGET_CONCURRENCY"] == 8.0
    assert captured["settings"]["AUTOTHROTTLE_START_DELAY"] == 0.1
    assert captured["settings"]["AUTOTHROTTLE_MAX_DELAY"] == 5.0


def test_live_sync_tag_classification_all_five_states(tmp_path):
    t_dir = tmp_path / "tenants" / "demo_site"
    (t_dir / "reports").mkdir(parents=True, exist_ok=True)
    (t_dir / "data").mkdir(parents=True, exist_ok=True)

    tag_items = [
        {"url": "https://demo.ir/tag/noise-deleted/", "recommended_action": "REMOVE_410", "live_status_code": 200, "live_removal_status": "STILL_EXISTS_NEEDS_DELETE"},
        {"url": "https://demo.ir/tag/noise-still-live/", "recommended_action": "REMOVE_410", "live_status_code": 200, "live_removal_status": "STILL_EXISTS_NEEDS_DELETE"},
        {"url": "https://demo.ir/tag/valuable-deleted/", "recommended_action": "301_REDIRECT", "live_status_code": 200, "live_removal_status": "WAITING_REDIRECT"},
        {"url": "https://demo.ir/tag/valuable-redirected/", "recommended_action": "301_REDIRECT", "live_status_code": 200, "live_removal_status": "WAITING_REDIRECT"},
        {"url": "https://demo.ir/tag/valuable-waiting/", "recommended_action": "301_REDIRECT", "live_status_code": 200, "live_removal_status": "WAITING_REDIRECT"},
    ]
    plan_path = t_dir / "reports" / "tag_audit_and_redirect_plan.json"
    plan_path.write_text(json.dumps(tag_items, ensure_ascii=False), encoding="utf-8")

    probe_map = {
        "https://demo.ir/tag/noise-deleted/": (404, ""),
        "https://demo.ir/tag/noise-still-live/": (200, ""),
        "https://demo.ir/tag/valuable-deleted/": (404, ""),
        "https://demo.ir/tag/valuable-redirected/": (301, "https://demo.ir/services/target/"),
        "https://demo.ir/tag/valuable-waiting/": (200, ""),
    }

    summary = sync_tenant_tag_live_statuses(
        tenant_slug="demo_site",
        force_recheck_all=True,
        workspace_root=tmp_path,
        probe_fn=lambda u: probe_map[u],
    )
    assert summary["status"] == "SUCCESS"
    assert summary["deleted_success_count"] == 1
    assert summary["still_exists_count"] == 1
    assert summary["deleted_needs_301_count"] == 1
    assert summary["redirected_301_count"] == 1
    assert summary["waiting_redirect_count"] == 1
    assert summary["changed_count"] == 3

    updated = {x["url"]: x for x in json.loads(plan_path.read_text(encoding="utf-8"))}
    assert updated["https://demo.ir/tag/noise-deleted/"]["live_removal_status"] == "DELETED_SUCCESS"
    assert updated["https://demo.ir/tag/noise-still-live/"]["live_removal_status"] == "STILL_EXISTS_NEEDS_DELETE"
    assert updated["https://demo.ir/tag/valuable-deleted/"]["live_removal_status"] == "DELETED_NEEDS_301"
    assert updated["https://demo.ir/tag/valuable-redirected/"]["live_removal_status"] == "REDIRECTED_301"
    assert updated["https://demo.ir/tag/valuable-redirected/"]["redirect_location"] == "https://demo.ir/services/target/"
    assert updated["https://demo.ir/tag/valuable-waiting/"]["live_removal_status"] == "WAITING_REDIRECT"


def test_crawl_studio_freshness_redirects_and_filtered_pages_api():
    f_res = client.get("/api/v1/projects/acme_coffee/technical/freshness")
    assert f_res.status_code == 200
    f_data = f_res.json()
    assert f_data["status"] == "SUCCESS"
    assert f_data["tag_live_sync"]["total_items"] >= 2
    assert f_data["url_migration"]["passed"] is True

    r_res = client.get("/api/v1/projects/acme_coffee/technical/redirects")
    assert r_res.status_code == 200
    r_data = r_res.json()
    assert r_data["status"] == "SUCCESS"
    assert isinstance(r_data["chains"], list)
    assert isinstance(r_data["hops"], list)

    p_2xx = client.get("/api/v1/projects/acme_coffee/technical/pages?status_group=2xx&limit=10")
    assert p_2xx.status_code == 200
    p_data = p_2xx.json()
    assert "summary" in p_data
    assert all(200 <= p["status_code"] < 300 for p in p_data["pages"])

    t_res = client.get("/api/v1/projects/acme_coffee/technical/tags?auto_sync=false")
    assert t_res.status_code == 200
    t_data = t_res.json()
    assert "redirected_301_count" in t_data
    assert "deleted_needs_301_count" in t_data
    assert t_data["pending_delete_count"] == 0


def test_post_tags_sync_endpoint_with_mocked_probe(tmp_path, monkeypatch):
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tmp_path / "tenants"))
    t_dir = tmp_path / "tenants" / "mock_tenant"
    (t_dir / "reports").mkdir(parents=True, exist_ok=True)
    (t_dir / "data").mkdir(parents=True, exist_ok=True)
    plan_path = t_dir / "reports" / "tag_audit_and_redirect_plan.json"
    plan_path.write_text(
        json.dumps([{"url": "https://mock.ir/tag/old/", "recommended_action": "REMOVE_410", "live_status_code": 200}]),
        encoding="utf-8",
    )

    from core.crawler import live_sync

    def fake_sync(tenant_slug, crawl_pages=None, force_recheck_all=False, workspace_root=None, **kwargs):
        return sync_tenant_tag_live_statuses(
            tenant_slug=tenant_slug,
            force_recheck_all=force_recheck_all,
            workspace_root=tmp_path,
            probe_fn=lambda u: (404, ""),
        )

    monkeypatch.setattr(live_sync, "sync_tenant_tag_live_statuses", fake_sync)
    res = client.post("/api/v1/projects/mock_tenant/technical/tags/sync?force=true")
    assert res.status_code == 200
    body = res.json()
    assert body["sync_result"]["deleted_success_count"] == 1


def test_web_ui_contains_crawl_studio_and_smart_tags():
    res = client.get("/")
    assert res.status_code == 200
    html = res.text
    for marker in (
        "csFreshnessStrip",
        "selectCrawlRunId",
        "csPagesTableBody",
        "csPageInspector",
        "csRedirectsContent",
        "csLinkGraphContent",
        "csDiffResult",
        "btnSyncTagsLive",
        "tagsLastVerifiedText",
        "crawl_studio.js",
    ):
        assert marker in html, f"Missing Crawl Studio UI marker: {marker}"
