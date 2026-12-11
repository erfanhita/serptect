"""
Tests for SQLite WAL Crawl Persistence, Idempotent & Reversible Migration,
Crawl Diff, Web UI Technical API endpoints, and System Health API.
"""

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from core.crawler.models import LinkEdge, RedirectHop, UnifiedCrawlPage
from core.db.crawl_repository import CrawlRepository, ensure_crawl_schema, rollback_crawl_schema
from core.web.app import app


def test_sqlite_wal_idempotent_migration_and_safe_rollback(tmp_path):
    tenants_dir = tmp_path / "tenants"
    db_dir = tenants_dir / "mig_tenant" / "data"
    db_dir.mkdir(parents=True, exist_ok=True)
    db_path = db_dir / "tenant_seo.db"

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("CREATE TABLE legacy_keywords (id INTEGER PRIMARY KEY, keyword TEXT);")
    conn.execute("INSERT INTO legacy_keywords (keyword) VALUES ('تعمیر یخچال');")
    conn.commit()

    # First migration applies tables
    applied_1 = ensure_crawl_schema(conn)
    assert applied_1 is True

    # Second migration is idempotent (no-op)
    applied_2 = ensure_crawl_schema(conn)
    assert applied_2 is False

    cur = conn.cursor()
    cur.execute("PRAGMA journal_mode;")
    assert cur.fetchone()[0].lower() == "wal"

    cur.execute("SELECT keyword FROM legacy_keywords;")
    assert cur.fetchone()[0] == "تعمیر یخچال"

    # Rollback drops ONLY v2 crawl tables while leaving legacy tables & data intact
    rollback_crawl_schema(conn)
    cur.execute("SELECT name FROM sqlite_master WHERE type='table';")
    remaining = {r[0] for r in cur.fetchall()}
    assert "legacy_keywords" in remaining
    for t in ("crawl_runs", "crawled_pages", "crawl_links", "crawl_redirects", "crawl_issues"):
        assert t not in remaining

    cur.execute("SELECT keyword FROM legacy_keywords;")
    assert cur.fetchone()[0] == "تعمیر یخچال"

    # Cleanly re-apply after rollback
    assert ensure_crawl_schema(conn) is True
    conn.close()


def test_crawl_repository_dedup_pagination_diff_and_web_api(tmp_path, monkeypatch):
    tenants_dir = tmp_path / "tenants"
    slug = "diff_tenant"
    (tenants_dir / slug / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tenants_dir))

    repo = CrawlRepository(workspace_root=tmp_path)

    # Run 1
    repo.create_run("run_1", slug, "SCRAPY_SEO", "https://example.com/")
    p1_home = UnifiedCrawlPage(
        url="https://example.com/",
        status_code=200,
        title="Old Home Title",
        canonical="https://example.com/",
        indexability="Indexable",
        h1=["Old H1"],
        word_count=200,
        crawl_depth=0,
        internal_links=["https://example.com/about"],
    )
    p1_about = UnifiedCrawlPage(
        url="https://example.com/about",
        status_code=200,
        title="About Page",
        canonical="https://example.com/about",
        indexability="Indexable",
        h1=["About Us"],
        word_count=180,
        crawl_depth=1,
    )
    p1_removed = UnifiedCrawlPage(
        url="https://example.com/legacy-promo",
        status_code=200,
        title="Old Promo",
        canonical="https://example.com/legacy-promo",
        indexability="Indexable",
        h1=["Promo"],
        word_count=150,
        crawl_depth=1,
    )
    # Save twice for p1_home to verify UNIQUE(run_id, url) deduplication
    repo.save_pages_batch(slug, "run_1", [p1_home, p1_about, p1_removed])
    repo.save_pages_batch(slug, "run_1", [p1_home])
    repo.save_links_batch(
        slug,
        "run_1",
        [LinkEdge(source_url="https://example.com/", target_url="https://example.com/about", anchor_text="About", zone="nav")],
    )
    repo.save_issues_batch(
        slug,
        "run_1",
        [
            {"issue_id": "I1", "category": "ON_PAGE", "issue_type": "MISSING_TITLE", "severity": "HIGH", "url": "https://example.com/x"},
        ],
    )
    repo.update_run(slug, "run_1", status="COMPLETED", urls_discovered=3, urls_crawled=3, issues_count=1, mark_completed=True)

    # Verify paginated get_pages and deduplication
    pg1_total, pg1_rows = repo.get_pages(slug, run_id="run_1", limit=2, offset=0)
    assert pg1_total == 3
    assert len(pg1_rows) == 2
    _, pg2_rows = repo.get_pages(slug, run_id="run_1", limit=2, offset=2)
    assert len(pg2_rows) == 1

    # Run 2 (modified home, about -> 301 + noindex, added /services, removed /legacy-promo)
    repo.create_run("run_2", slug, "SCRAPY_SEO", "https://example.com/")
    p2_home = UnifiedCrawlPage(
        url="https://example.com/",
        status_code=200,
        title="New Home Title",
        canonical="https://example.com/",
        indexability="Indexable",
        h1=["New H1"],
        word_count=340,
        crawl_depth=0,
        internal_links=["https://example.com/about", "https://example.com/services"],
    )
    p2_about = UnifiedCrawlPage(
        url="https://example.com/about",
        status_code=301,
        redirect_url="https://example.com/services",
        title="About Page",
        canonical="https://example.com/services",
        indexability="Non-Indexable",
        h1=["About Us"],
        word_count=180,
        crawl_depth=1,
    )
    p2_services = UnifiedCrawlPage(
        url="https://example.com/services",
        status_code=200,
        title="Services Page",
        canonical="https://example.com/services",
        indexability="Indexable",
        h1=["Our Services"],
        word_count=260,
        crawl_depth=1,
    )
    repo.save_pages_batch(slug, "run_2", [p2_home, p2_about, p2_services])
    repo.save_links_batch(
        slug,
        "run_2",
        [
            LinkEdge(source_url="https://example.com/", target_url="https://example.com/about", anchor_text="About", zone="nav"),
            LinkEdge(source_url="https://example.com/", target_url="https://example.com/services", anchor_text="Services", zone="body"),
        ],
    )
    repo.save_redirects_batch(
        slug,
        "run_2",
        [RedirectHop(initial_url="https://example.com/about", hop_index=1, from_url="https://example.com/about", to_url="https://example.com/services", status_code=301)],
    )
    repo.save_issues_batch(
        slug,
        "run_2",
        [
            {"issue_id": "I2", "category": "REDIRECTS", "issue_type": "REDIRECT_DETECTED", "severity": "INFO", "url": "https://example.com/about"},
            {"issue_id": "I3", "category": "REDIRECTS", "issue_type": "REDIRECT_DETECTED", "severity": "INFO", "url": "https://example.com/old2"},
        ],
    )
    repo.update_run(slug, "run_2", status="COMPLETED", urls_discovered=3, urls_crawled=3, issues_count=2, mark_completed=True)

    diff = repo.diff_runs(slug, "run_1", "run_2")
    assert diff["added_urls"] == ["https://example.com/services"]
    assert diff["removed_urls"] == ["https://example.com/legacy-promo"]
    assert len(diff["status_changes"]) == 1
    assert len(diff["title_changes"]) == 1
    assert len(diff["canonical_changes"]) == 1
    assert len(diff["indexability_changes"]) == 1
    assert len(diff["h1_changes"]) == 1
    assert len(diff["word_count_changes"]) == 1
    assert diff["issues_delta"]["MISSING_TITLE"]["delta"] == -1
    assert diff["issues_delta"]["REDIRECT_DETECTED"]["delta"] == 2

    # Web API integration checks via FastAPI TestClient
    client = TestClient(app)
    r_engines = client.get(f"/api/v1/projects/{slug}/technical/engines")
    assert r_engines.status_code == 200
    assert r_engines.json()["default_engine"] == "scrapy_seo"

    r_runs = client.get(f"/api/v1/projects/{slug}/technical/crawl-runs")
    assert r_runs.status_code == 200
    assert r_runs.json()["total_runs"] == 2

    r_diff = client.get(f"/api/v1/projects/{slug}/technical/crawl-diff", params={"old_run_id": "run_1", "new_run_id": "run_2"})
    assert r_diff.status_code == 200
    assert r_diff.json()["added_urls"] == ["https://example.com/services"]

    r_pages = client.get(f"/api/v1/projects/{slug}/technical/pages", params={"limit": 10, "offset": 0})
    assert r_pages.status_code == 200
    assert r_pages.json()["total_pages"] == 3

    r_graph = client.get(f"/api/v1/projects/{slug}/technical/link-graph")
    assert r_graph.status_code == 200
    assert r_graph.json()["total_pages"] == 3

    r_checks = client.get(f"/api/v1/projects/{slug}/technical/checks")
    assert r_checks.status_code == 200
    assert "scrapy_seo" in r_checks.json()["engines"]

    r_health = client.get("/api/v1/system-health", params={"tenant_slug": slug})
    assert r_health.status_code == 200
    h_data = r_health.json()
    assert h_data["crawler_engines"]["default_engine"] == "scrapy_seo"
    assert h_data["crawler_engines"]["crawl4ai"]["status"] in ("INSTALLED", "NOT_INSTALLED")
