"""
SerpTect — Search Console Analytics Web UI & REST API Tests
Verifies sidebar expandable nav assets, isolated SQLite cache analytics,
Zero-Fabrication on fixture/unconfigured tenants, HHI cannibalization,
Z-score anomalies, branded split, index health, and explorer endpoints.
"""

from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient

from core.db.repository import GSCAnalyticsRepository, GSCRepository
from core.web.app import app

client = TestClient(app)
ACTIVE_TENANT = "acme_coffee"
PROPERTY_ID = "sc-domain:acme-coffee.example.com"


def _seed_isolated_gsc_cache():
    """Populates realistic GSC metrics inside the pytest-isolated temporary DB."""
    gsc_repo = GSCRepository()
    gsc_repo.upsert_property(
        tenant_slug=ACTIVE_TENANT,
        property_id=PROPERTY_ID,
        site_url="https://acme-coffee.example.com",
        permission_level="siteRestrictedUser",
        connection_status="CONNECTED_READ_ONLY",
        notes="Pytest isolated seed",
    )

    repo = GSCAnalyticsRepository()
    snap_key = f"{ACTIVE_TENANT}::{PROPERTY_ID}::14::ALL::ALL"

    end_dt = datetime(2026, 11, 29, tzinfo=timezone.utc).date()
    start_dt = end_dt - timedelta(days=13)
    prior_end = start_dt - timedelta(days=1)
    prior_start = prior_end - timedelta(days=13)

    curr_daily = []
    prior_daily = []
    for i in range(14):
        cd = (start_dt + timedelta(days=i)).strftime("%Y-%m-%d")
        pd = (prior_start + timedelta(days=i)).strftime("%Y-%m-%d")
        curr_daily.append({"date": cd, "clicks": 50 + i * 2, "impressions": 450 + i * 20, "ctr": 0.11, "position": 9.5})
        prior_daily.append({"date": pd, "clicks": 35 + i, "impressions": 320 + i * 10, "ctr": 0.12, "position": 10.4})

    # Seed extra weekday history for Z-score engine
    hist_daily = []
    for i in range(35):
        hd = (end_dt - timedelta(days=34 - i)).strftime("%Y-%m-%d")
        clicks = 140 if i == 33 else 45
        hist_daily.append({"date": hd, "clicks": clicks, "impressions": 500, "ctr": 0.10, "position": 9.8})

    repo.upsert_daily_series(ACTIVE_TENANT, PROPERTY_ID, "ALL", "ALL", hist_daily)
    repo.upsert_daily_series(ACTIVE_TENANT, PROPERTY_ID, "ALL", "ALL", prior_daily)
    repo.upsert_daily_series(ACTIVE_TENANT, PROPERTY_ID, "ALL", "ALL", curr_daily)

    curr_queries = [
        {"keys": ["acme coffee supply"], "clicks": 25, "impressions": 52, "ctr": 0.48, "position": 1.0},
        {"keys": ["commercial espresso machine repair"], "clicks": 15, "impressions": 140, "ctr": 0.107, "position": 5.4},
        {"keys": ["buy commercial espresso machine"], "clicks": 4, "impressions": 180, "ctr": 0.022, "position": 13.1},
        {"keys": ["espresso boiler descaling service"], "clicks": 0, "impressions": 95, "ctr": 0.0, "position": 22.4},
    ]
    prior_queries = [
        {"keys": ["acme coffee supply"], "clicks": 23, "impressions": 52, "ctr": 0.44, "position": 1.1},
        {"keys": ["commercial espresso machine repair"], "clicks": 10, "impressions": 100, "ctr": 0.10, "position": 6.0},
        {"keys": ["buy commercial espresso machine"], "clicks": 8, "impressions": 170, "ctr": 0.047, "position": 9.2},
    ]
    curr_pages = [
        {"keys": ["https://acme-coffee.example.com/services/commercial-espresso-machines"], "clicks": 94, "impressions": 519, "ctr": 0.181, "position": 6.2},
        {"keys": ["https://acme-coffee.example.com/services/industrial-coffee-grinders"], "clicks": 16, "impressions": 180, "ctr": 0.088, "position": 14.5},
        {"keys": ["https://acme-coffee.example.com/blog/how-to-descale-espresso-boiler"], "clicks": 3, "impressions": 120, "ctr": 0.025, "position": 16.0},
    ]
    prior_pages = [
        {"keys": ["https://acme-coffee.example.com/services/commercial-espresso-machines"], "clicks": 52, "impressions": 311, "ctr": 0.167, "position": 6.0},
        {"keys": ["https://acme-coffee.example.com/services/industrial-coffee-grinders"], "clicks": 40, "impressions": 290, "ctr": 0.137, "position": 8.0},
    ]
    curr_qp = [
        {"keys": ["buy commercial espresso machine", "https://acme-coffee.example.com/services/commercial-espresso-machines"], "clicks": 3, "impressions": 100, "ctr": 0.03, "position": 12.0},
        {"keys": ["buy commercial espresso machine", "https://acme-coffee.example.com/blog/how-to-descale-espresso-boiler"], "clicks": 1, "impressions": 80, "ctr": 0.0125, "position": 15.0},
        {"keys": ["commercial espresso machine repair", "https://acme-coffee.example.com/services/industrial-coffee-grinders"], "clicks": 15, "impressions": 140, "ctr": 0.107, "position": 5.4},
    ]

    repo.replace_dimension_metrics(ACTIVE_TENANT, PROPERTY_ID, snap_key, "current", "query", curr_queries)
    repo.replace_dimension_metrics(ACTIVE_TENANT, PROPERTY_ID, snap_key, "prior", "query", prior_queries)
    repo.replace_dimension_metrics(ACTIVE_TENANT, PROPERTY_ID, snap_key, "current", "page", curr_pages)
    repo.replace_dimension_metrics(ACTIVE_TENANT, PROPERTY_ID, snap_key, "prior", "page", prior_pages)
    repo.replace_dimension_metrics(ACTIVE_TENANT, PROPERTY_ID, snap_key, "current", "query_page", curr_qp)
    repo.replace_dimension_metrics(ACTIVE_TENANT, PROPERTY_ID, snap_key, "current", "country", [{"keys": ["irn"], "clicks": 750, "impressions": 6500, "ctr": 0.115, "position": 9.4}])
    repo.replace_dimension_metrics(ACTIVE_TENANT, PROPERTY_ID, snap_key, "current", "device", [{"keys": ["MOBILE"], "clicks": 600, "impressions": 5200, "ctr": 0.115, "position": 9.2}])
    repo.replace_sitemaps(ACTIVE_TENANT, PROPERTY_ID, [{"path": "https://acme-coffee.example.com/sitemap_index.xml", "warnings": 0, "errors": 0}])

    repo.upsert_snapshot(
        tenant_slug=ACTIVE_TENANT,
        snapshot_key=snap_key,
        property_id=PROPERTY_ID,
        period_days=14,
        country_filter="ALL",
        device_filter="ALL",
        date_from=start_dt.strftime("%Y-%m-%d"),
        date_to=end_dt.strftime("%Y-%m-%d"),
        prior_from=prior_start.strftime("%Y-%m-%d"),
        prior_to=prior_end.strftime("%Y-%m-%d"),
        data_through_date=end_dt.strftime("%Y-%m-%d"),
        status="SUCCESS",
        summary={
            "current": {"clicks": 882, "impressions": 8120, "ctr": 0.1086, "ctr_pct": 10.86, "avg_position": 9.5},
            "prior": {"clicks": 581, "impressions": 5390, "ctr": 0.1078, "ctr_pct": 10.78, "avg_position": 10.4},
        },
    )


def test_gsc_sidebar_and_frontend_assets():
    res_index = client.get("/")
    assert res_index.status_code == 200
    assert "navGscToggle" in res_index.text
    assert "navGscSubmenu" in res_index.text
    assert "view-search_console" in res_index.text
    assert "gsc_analytics.js" in res_index.text

    res_js = client.get("/static/js/gsc_analytics.js")
    assert res_js.status_code == 200
    assert "initGscSidebarNavigation" in res_js.text
    assert "mountDualTrendChart" in res_js.text

    res_css = client.get("/static/css/dashboard.css")
    assert res_css.status_code == 200
    assert ".nav-submenu" in res_css.text
    assert ".gsc-chart-stage" in res_css.text


def test_gsc_overview_performance_changes_insights_explorer():
    _seed_isolated_gsc_cache()

    # 1. Overview
    ov = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/gsc/overview?days=14")
    assert ov.status_code == 200
    ov_data = ov.json()
    assert ov_data["status"] == "SUCCESS"
    assert ov_data["connected"] is True
    assert ov_data["data_provenance"] == "FIRST_PARTY_MEASURED"
    assert ov_data["kpis"]["clicks"]["value"] == 882
    assert len(ov_data["trend"]["series"]) == 14
    assert ov_data["position_distribution"]["total_queries"] == 4

    # 2. Performance with Brand vs Non-Brand split
    perf = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/gsc/performance?days=14&brand_filter=NON_BRANDED")
    assert perf.status_code == 200
    perf_data = perf.json()
    assert perf_data["status"] == "SUCCESS"
    assert perf_data["brand_split"]["branded_clicks"] == 25
    assert all(not q["is_branded"] for q in perf_data["queries"])

    # 3. Changes (Period diff + Z-Score + Content Decay)
    chg = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/gsc/changes?days=14")
    assert chg.status_code == 200
    chg_data = chg.json()
    assert chg_data["changes"]["pages"]["growth_count"] >= 1
    assert chg_data["changes"]["pages"]["drop_count"] >= 1
    assert len(chg_data["changes"]["content_decay"]) >= 1

    # 4. Insights (Striking Distance + Low CTR + HHI Cannibalization)
    ins = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/gsc/insights?days=14")
    assert ins.status_code == 200
    ins_data = ins.json()
    assert ins_data["insights"]["counts"]["striking_distance"] >= 1
    assert ins_data["insights"]["counts"]["cannibalization"] >= 1
    assert ins_data["insights"]["groups"]["cannibalization"][0]["hhi_index"] < 6000

    # 5. Index Health
    ih = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/gsc/index-health")
    assert ih.status_code == 200
    assert ih.json()["summary"]["sitemaps_count"] == 1

    # 6. Explorer
    exp = client.get(f"/api/v1/projects/{ACTIVE_TENANT}/gsc/explorer?target_type=query&q=buy commercial espresso machine")
    assert exp.status_code == 200
    exp_data = exp.json()
    assert exp_data["hhi"]["pages_competing_count"] == 2


def test_gsc_zero_fabrication_on_fixture_and_invalid_slug():
    res_fix = client.get("/api/v1/projects/fixture_demo/gsc/overview?days=14")
    assert res_fix.status_code == 200
    assert res_fix.json()["connected"] is False
    assert res_fix.json()["status"] == "FIXTURE_TENANT"

    res_bad = client.get("/api/v1/projects/bad$slug/gsc/overview")
    assert res_bad.status_code == 400
