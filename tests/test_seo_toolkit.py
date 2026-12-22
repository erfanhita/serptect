"""
Tests for SerpTect SEO Toolkit:
- Multi-source Keywords CSV import (EN/FA headers, dedup, intent classification)
- Backlink Spam Audit & safe GSC disavow.txt builder (protected domains + rule preservation)
- SSRF-guarded Speed & CWV readiness audit
- Watchlist / Regression monitor alerts
- Self-documenting MCP instructions & quickstart tool
- Honest Google Drive status when unconfigured
"""

import pytest
from fastapi.testclient import TestClient

from core.application.backlink_disavow import audit_backlinks_csv
from core.application.keywords_csv_importer import KeywordsCSVImporter, parse_keywords_csv_text
from core.application.monitor_service import AuditMonitorService
from core.application.speed_audit import run_speed_audit
from core.crawler.security import SecurityCrawlerError
from core.mcp_server import get_ai_quickstart_guide, server
from core.web.app import app


def test_parse_keywords_csv_semrush_and_persian(tmp_path):
    csv_en = """Keyword,Search Volume,Keyword Difficulty,CPC (USD),Competitive Density,Intent
buy gaming laptop,4500,62,$1.20,0.75,Transactional
best laptop guide,1.2K,25,0.40,0.35,Informational
BUY GAMING LAPTOP,3000,60,1.00,0.70,Transactional
"""
    parsed = parse_keywords_csv_text(csv_en, filename="semrush_export.csv")
    assert parsed["source_provider"] == "SEMRUSH_EXPORT"
    assert parsed["row_count"] == 2  # deduplicated case-insensitively keeping higher volume
    assert parsed["rows"][0]["search_volume"] == 4500
    assert parsed["rows"][0]["cpc_usd"] == 1.2
    assert parsed["rows"][1]["search_volume"] == 1200

    imp = KeywordsCSVImporter(workspace_root=tmp_path)
    imp.import_text("kw_iso_test", csv_en, filename="semrush_export.csv")
    listed = imp.list_keywords("kw_iso_test")
    assert listed["status"] == "SUCCESS"
    assert listed["total_count"] == 2
    assert imp.list_keywords("other_tenant")["status"] == "EMPTY"


def test_backlink_disavow_protects_trusted_and_preserves_rules():
    csv_text = """Source URL,Anchor
https://github.com/user/repo,great tool
https://www.mit.edu/research,study
http://casino-slots-123456.xyz/page,buy-backlink
http://spam-free-backlink-9999.top/links,free-backlink
http://normalblog.org/review,awesome
"""
    res = audit_backlinks_csv(csv_text, threshold=50, previous_disavow="domain:old-spam.example\n")
    assert res["protected_count"] >= 2
    assert "github.com" in res["protected_domains"]
    assert "mit.edu" in res["protected_domains"]
    assert res["flagged_count"] == 2
    assert "domain:old-spam.example" in res["disavow_txt"]
    assert "domain:casino-slots-123456.xyz" in res["disavow_txt"]
    assert "domain:github.com" not in res["disavow_txt"]
    assert "domain:mit.edu" not in res["disavow_txt"]


def test_speed_audit_blocks_ssrf_targets():
    with pytest.raises(SecurityCrawlerError):
        run_speed_audit("http://127.0.0.1:8000/", allow_localhost=False)
    with pytest.raises(SecurityCrawlerError):
        run_speed_audit("http://169.254.169.254/latest/meta-data/", allow_localhost=False)


def test_monitor_detects_regressions(tmp_path):
    svc = AuditMonitorService(workspace_root=tmp_path)
    svc.add_target("mon_test", "https://example.org/page", cadence="weekly")
    base = {
        "status_code": 200,
        "onpage": {"title": "Good Page", "canonical": "https://example.org/page", "h1": ["Main Heading"], "robots_meta": "index, follow"},
        "geo": {"score": 90},
    }
    assert svc.compare_and_record("mon_test", "https://example.org/page", base) == []

    regressed = {
        "status_code": 404,
        "onpage": {"title": "Not Found", "canonical": "", "h1": [], "robots_meta": "noindex, follow"},
        "geo": {"score": 40},
    }
    alerts = svc.compare_and_record("mon_test", "https://example.org/page", regressed)
    types = {a["alert_type"] for a in alerts}
    assert "STATUS_REGRESSION" in types
    assert "CANONICAL_REMOVED" in types
    assert "NOINDEX_ADDED" in types
    assert "H1_REMOVED" in types
    assert "GEO_DROP" in types


def test_mcp_self_documenting_instructions_and_honest_drive():
    assert server.instructions
    assert "audit_single_url_geo" in server.instructions
    guide = get_ai_quickstart_guide()
    assert guide["recommended_first_calls"]
    assert "backlink_disavow" in guide["recipes"]

    client = TestClient(app)
    r = client.get("/api/v1/integrations")
    assert r.status_code == 200
    gd = r.json().get("google_drive") or r.json().get("drive")
    if gd is not None and not gd.get("credentials_present"):
        assert gd["connected"] is False
        assert gd["mode"] == "NOT_CONFIGURED"
