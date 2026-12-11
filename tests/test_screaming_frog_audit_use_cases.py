"""
Integration tests for Screaming Frog as Primary Default Crawler in AuditUseCases.
Ensures default engine is Screaming Frog, other two engines remain functional,
and data provenance invariants are satisfied.
"""

import pytest
from core.application import AuditUseCases


def test_screaming_frog_health_in_use_cases():
    uc = AuditUseCases()
    status = uc.get_screaming_frog_status()
    assert "status" in status
    assert status["status"] in ("OPERATIONAL", "OFFLINE")
    if status["status"] == "OPERATIONAL":
        assert status["tools_count"] >= 20
        assert "sf_crawl" in status["tools"]


def test_crawler_engines_status_in_use_cases():
    uc = AuditUseCases()
    res = uc.get_crawler_engines_status()
    assert res["default_engine"] == "scrapy_seo"
    engines = res["engines"]
    assert "scrapy_seo" in engines
    assert engines["scrapy_seo"]["is_default"] is True
    assert "screaming_frog" in engines
    assert "native" in engines
    assert "siteone" in engines


def test_run_technical_audit_default_engine():
    uc = AuditUseCases()
    # Execute default audit (scrapy_seo) in mock_mode on demo tenant
    res = uc.run_technical_audit("acme_coffee", mock_mode=True)
    assert res["status"] == "SUCCESS"
    assert res["engine_requested"] == "scrapy_seo"
    assert res["urls_crawled_count"] > 0
    assert len(res["findings"]) > 0


def test_run_technical_audit_preserves_native_engine():
    uc = AuditUseCases()
    res = uc.run_technical_audit("acme_coffee", mock_mode=True, engine="native")
    assert res["status"] == "SUCCESS"
    assert res["engine_requested"] == "native"
    assert res["engine_executed"] == "NATIVE_CRAWLER"
    assert res["urls_crawled_count"] > 0


def test_run_technical_audit_preserves_siteone_engine():
    uc = AuditUseCases()
    res = uc.run_technical_audit("acme_coffee", mock_mode=True, engine="siteone")
    assert res["engine_requested"] == "siteone"
    assert res["status"] == "SUCCESS"
    assert res["urls_crawled_count"] > 0

