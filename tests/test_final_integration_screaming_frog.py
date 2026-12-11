"""
Final Integration & Hardening Audit Tests for Screaming Frog MCP.
Verifies:
1. Fail-closed behavior (no silent fallback when MCP is offline)
2. Default engine invariant across all interfaces (AuditUseCases, Pipeline, Web API, MCP Server)
3. Multi-worker process lock concurrency enforcement
4. Structured crawl data persistence and consumption by SerpTect analysis engines
5. Explicit engine selection for Native and SiteOne
"""

import os
import json
import pytest
from pathlib import Path

from core.application import AuditUseCases
from core.crawler import CrawlerManager, CrawlerEngineType, ScreamingFrogAdapter
from core.crawler.engines.screaming_frog.lock import ScreamingFrogProcessLock, ScreamingFrogLockError
from core.web.api.technical import RunCrawlRequest
from core.mcp_server import server


def test_screaming_frog_offline_fails_closed_without_fallback(tmp_path):
    """
    INVARIANT: When Screaming Frog is requested and MCP is offline/unreachable,
    the operation MUST halt with a clear error and NEVER silently fall back to Native Crawler!
    """
    uc = AuditUseCases()
    # Point adapter to an offline port
    uc.sf_adapter = ScreamingFrogAdapter(mcp_url="http://127.0.0.1:59999/mcp")
    
    res = uc.run_technical_audit("acme_coffee", mock_mode=False, engine="screaming_frog")
    
    assert res["status"] == "FAILED"
    assert "error_message" in res
    assert "59999" in res["error_message"] or "connection" in res["error_message"].lower() or "mcp" in res["error_message"].lower()
    # Ensure NO silent fallback to Native Crawler occurred!
    assert res["engine_executed"] == "NONE"
    assert res["urls_crawled_count"] == 0


def test_default_engine_across_all_entry_points():
    """Verifies scrapy_seo is the default engine across all invocation interfaces."""
    # 1. CrawlerManager
    mgr = CrawlerManager()
    assert mgr.get_available_engines()["default_engine"] == "scrapy_seo"

    # 2. AuditUseCases
    uc = AuditUseCases()
    import inspect
    sig = inspect.signature(uc.run_technical_audit)
    assert sig.parameters["engine"].default == "scrapy_seo"

    # 3. Web API Request Model
    req = RunCrawlRequest()
    assert req.engine == "scrapy_seo"

    # 4. Pipeline CrawlerEngineType
    assert CrawlerEngineType.DEFAULT == "scrapy_seo"


def test_explicit_selection_native_and_siteone():
    """Verifies user can explicitly select Native and SiteOne engines."""
    uc = AuditUseCases()
    
    # 1. Explicit Native
    res_native = uc.run_technical_audit("acme_coffee", mock_mode=True, engine="native")
    assert res_native["status"] == "SUCCESS"
    assert res_native["engine_requested"] == "native"
    assert res_native["engine_executed"] == "NATIVE_CRAWLER"

    # 2. Explicit SiteOne in mock mode
    res_siteone = uc.run_technical_audit("acme_coffee", mock_mode=True, engine="siteone")
    assert res_siteone["engine_requested"] == "siteone"
    assert res_siteone["status"] == "SUCCESS"


def test_cross_process_lock_concurrency_prevention(tmp_path):
    """Verifies that multi-worker process lock prevents overlapping crawl jobs."""
    lock1 = ScreamingFrogProcessLock(
        lock_dir=tmp_path,
        tenant_slug="tenant_1",
        url="https://site1.com",
        timeout_sec=60
    )
    assert lock1.acquire() is True

    # Attempt to acquire from another lock instance (representing worker 2)
    lock2 = ScreamingFrogProcessLock(
        lock_dir=tmp_path,
        tenant_slug="tenant_2",
        url="https://site2.com",
        timeout_sec=60
    )
    with pytest.raises(ScreamingFrogLockError) as exc_info:
        lock2.acquire()

    assert "Screaming Frog is already running another crawl" in str(exc_info.value)

    # Release lock1 and verify lock2 can now acquire
    lock1.release()
    assert lock2.acquire() is True
    lock2.release()


def test_crawled_pages_persistence_and_retrieval(tmp_path):
    """Verifies structured crawl pages are saved in tenant storage and accessible to SerpTect engines."""
    uc = AuditUseCases()
    res = uc.run_technical_audit("acme_coffee", mock_mode=True, engine="native")
    assert res["status"] == "SUCCESS"

    # Verify structured pages retrieval
    pages_res = uc.get_crawled_pages("acme_coffee", limit=5)
    assert pages_res["status"] == "SUCCESS"
    assert pages_res["total_pages"] > 0
    first_page = pages_res["pages"][0]
    assert "url" in first_page
    assert "status_code" in first_page
    assert "title" in first_page
    assert "structured_data" in first_page


def test_live_screaming_frog_crawl_lifecycle_if_online():
    """If Screaming Frog MCP is operational, execute a real bound crawl and verify complete data."""
    adapter = ScreamingFrogAdapter()
    if not adapter.is_available():
        pytest.skip("Screaming Frog MCP server is not currently running on port 11435")

    exec_res = adapter.crawl(
        url="https://example.com",
        max_urls=2,
        timeout_sec=30,
        project_name="acme_coffee"
    )
    assert exec_res.success is True
    assert exec_res.engine_source == "SCREAMING_FROG"
    assert len(exec_res.crawl_results) > 0
    assert exec_res.raw_records_count > 0

    first = exec_res.crawl_results[0]
    assert first.status_code == 200
    assert "example.com" in first.url
    assert first.engine_source == "SCREAMING_FROG"
    assert "word_count" in first.structured_data


def test_screaming_frog_orphan_detection_uses_inlinks_count(tmp_path, monkeypatch):
    """Screaming Frog pages with inlinks_count > 0 must NOT be flagged as orphan pages."""
    from core.crawler.engines.screaming_frog.adapter import ScreamingFrogCrawlExecution
    from core.crawler.live_crawler import LiveCrawlResult

    tenant_dir = tmp_path / "tenants" / "test_sf_tenant"
    tenant_dir.mkdir(parents=True)
    (tenant_dir / "project_brief.yaml").write_text(
        "project_id: test_sf\nclient_slug: test_sf_tenant\nbusiness_profile:\n  brand_name_fa: TestBrand\n  primary_domain: https://acme-coffee.example.com\n  business_models:\n    - service\n",
        encoding="utf-8",
    )

    uc = AuditUseCases(workspace_root=tmp_path)
    fake_results = [
        LiveCrawlResult(
            url="https://acme-coffee.example.com/",
            status_code=200,
            content_type="text/html",
            title="Home",
            h1=["Home"],
            meta_description="Desc",
            engine_source="SCREAMING_FROG",
            structured_data={"inlinks_count": 10},
        ),
        LiveCrawlResult(
            url="https://acme-coffee.example.com/linked-service/",
            status_code=200,
            content_type="text/html",
            title="Linked Service",
            h1=["Linked"],
            meta_description="Desc",
            engine_source="SCREAMING_FROG",
            structured_data={"inlinks_count": 3},
        ),
        LiveCrawlResult(
            url="https://acme-coffee.example.com/orphan-page/",
            status_code=200,
            content_type="text/html",
            title="Orphan Page",
            h1=["Orphan"],
            meta_description="Desc",
            engine_source="SCREAMING_FROG",
            structured_data={"inlinks_count": 0},
        ),
    ]

    monkeypatch.setattr(
        uc.sf_adapter,
        "crawl",
        lambda **kwargs: ScreamingFrogCrawlExecution(
            success=True,
            engine_source="SCREAMING_FROG",
            crawl_results=fake_results,
            findings=[],
            summary={"total_urls": 3},
            raw_records_count=3,
        ),
    )

    res = uc.run_technical_audit("test_sf_tenant", mock_mode=False, max_urls=0, engine="screaming_frog")
    assert res["status"] == "SUCCESS"
    orphan_urls = [f["url"] for f in res["findings"] if f.get("issue_id") == "TECH-ORPHAN-001"]
    assert orphan_urls == ["https://acme-coffee.example.com/orphan-page/"]

