"""
Unit and integration tests for Technical SEO Web API endpoints.
Validates crawler engines enumeration, crawl status polling, and crawl triggering.
"""

import pytest
from fastapi.testclient import TestClient
from core.web.app import app

client = TestClient(app)


def test_get_crawler_engines_api():
    res = client.get("/api/v1/projects/acme_coffee/technical/engines")
    assert res.status_code == 200
    data = res.json()
    assert data["default_engine"] == "scrapy_seo"
    assert "scrapy_seo" in data["engines"]
    assert "screaming_frog" in data["engines"]
    assert "native" in data["engines"]
    assert "siteone" in data["engines"]
    assert data["engines"]["scrapy_seo"]["is_default"] is True


def test_get_crawl_status_api():
    res = client.get("/api/v1/projects/acme_coffee/technical/crawl-status")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "SUCCESS"
    assert "screaming_frog" in data


def test_trigger_technical_crawl_mock_api():
    res = client.post(
        "/api/v1/projects/acme_coffee/technical/crawl",
        json={"engine": "scrapy_seo", "max_urls": 10, "mock_mode": True}
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "SUCCESS"
    assert data["engine_requested"] == "scrapy_seo"
    assert data["urls_crawled_count"] > 0
    assert "findings" in data


def test_trigger_technical_crawl_native_api():
    res = client.post(
        "/api/v1/projects/acme_coffee/technical/crawl",
        json={"engine": "native", "max_urls": 10, "mock_mode": True}
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "SUCCESS"
    assert data["engine_requested"] == "native"
    assert data["engine_executed"] == "NATIVE_CRAWLER"


def test_trigger_technical_crawl_invalid_tenant():
    res = client.post(
        "/api/v1/projects/non_existent_tenant_xyz/technical/crawl",
        json={"engine": "native", "max_urls": 10, "mock_mode": True}
    )
    assert res.status_code in (400, 404)


def test_get_crawled_pages_api():
    res = client.get("/api/v1/projects/acme_coffee/technical/pages?limit=10")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "SUCCESS"
    assert "pages" in data
    assert "total_pages" in data


def test_get_tag_urls_api():
    res = client.get("/api/v1/projects/acme_coffee/technical/tags")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "SUCCESS"
    assert data["data_provenance"] in ("FIELD_OBSERVED", "FIRST_PARTY_MEASURED")
    assert data["total_tags"] >= 2
    assert data["base_tags_count"] >= 2
    assert data["paginated_tags_count"] >= 0
    assert all("/tag/" in t["url"].lower() for t in data["tags"])
    if data.get("has_audit_data"):
        assert data["redirect_301_count"] + data["remove_410_count"] == data["total_tags"]
        assert data["redirect_301_count"] >= 0
        assert data["remove_410_count"] > 0

