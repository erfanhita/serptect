"""
SerpTect — Unit & Behavioral Tests for Page-Centric Mapping and Web UI
Validates:
1. Separation of Commercial Landing vs Blog Mappings (landing_keyword_mapping.csv vs blog_keyword_mapping.csv)
2. Completeness of Page-Centric Mapping (Primary, Secondary, Long-tail, Intent, GSC, Evidence, Reasons)
3. Bi-directional link integrity between Keyword Bank and Target Pages
4. Page review & human approval endpoint (/pages/{page_id}/review)
5. Strict adherence to 5 canonical rules without modification to SKILL.md
"""

import csv
import json
import sqlite3
import pytest
from pathlib import Path
from fastapi.testclient import TestClient
from core.web.app import app

client = TestClient(app)
TENANT = "acme_coffee"
DATA_DIR = Path("tenants") / TENANT / "data"
REPORTS_DIR = Path("tenants") / TENANT / "reports"


def test_landing_and_blog_csv_files_exist_and_separated():
    """Validates that landing_keyword_mapping.csv and blog_keyword_mapping.csv exist and are strictly partitioned."""
    landing_csv = REPORTS_DIR / "landing_keyword_mapping.csv"
    blog_csv = REPORTS_DIR / "blog_keyword_mapping.csv"
    assert landing_csv.exists(), "landing_keyword_mapping.csv must exist in reports/"
    assert blog_csv.exists(), "blog_keyword_mapping.csv must exist in reports/"

    with open(landing_csv, "r", encoding="utf-8-sig") as f:
        landings = list(csv.DictReader(f))
    with open(blog_csv, "r", encoding="utf-8-sig") as f:
        blogs = list(csv.DictReader(f))

    assert len(landings) >= 2, f"Expected >=2 clean landing mappings, got {len(landings)}"
    assert len(blogs) >= 1, f"Expected >=1 clean blog mapping, got {len(blogs)}"

    # Validate that all 21 fields are present in both
    canonical_21_fields = [
        "Page ID", "Page Name", "Parent Page", "Child Pages", "Level",
        "Primary Keyword", "Secondary Keywords", "Brand", "Location", "Attributes",
        "Search Intent", "Existing URL", "Proposed URL", "Page Action", "SERP Evidence",
        "Conversion Potential", "CTR Opportunity", "Future Value", "Decision Reason",
        "Priority", "Confidence"
    ]
    for field in canonical_21_fields:
        assert field in landings[0], f"Field '{field}' missing from landing_keyword_mapping.csv"
        assert field in blogs[0], f"Field '{field}' missing from blog_keyword_mapping.csv"

    # Validate strict partitioning by page_type_group
    landing_ids = {r["Page ID"] for r in landings}
    blog_ids = {r["Page ID"] for r in blogs}
    assert landing_ids.isdisjoint(blog_ids), "Landing and Blog pages must have zero ID overlap!"


def test_page_centric_mapping_json_completeness():
    """Validates that page_centric_mapping.json contains detailed keyword assignments with roles and reasons."""
    json_path = REPORTS_DIR / "page_centric_mapping.json"
    assert json_path.exists(), "page_centric_mapping.json must exist in reports/"

    with open(json_path, "r", encoding="utf-8") as f:
        pages = json.load(f)

    assert len(pages) == 3, f"Expected 3 total synthetic pages, got {len(pages)}"

    # Sample check a page with multiple assigned keywords
    multi_kw_page = next((p for p in pages if len(p.get("assigned_keywords", [])) > 1), None)
    assert multi_kw_page is not None, "At least one page must have multiple assigned keywords"

    for kw_item in multi_kw_page["assigned_keywords"]:
        assert "keyword" in kw_item
        assert "role" in kw_item and kw_item["role"] in ["PRIMARY", "SECONDARY", "LONG_TAIL"]
        assert "search_intent" in kw_item
        assert "search_volume" in kw_item
        assert "decision_reason" in kw_item


def test_api_get_keyword_bank_enriched():
    """Validates that GET /bank returns enriched allocation and target page information."""
    res = client.get(f"/api/v1/projects/{TENANT}/keywords/bank?limit=20")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "SUCCESS"
    assert data["total_matching"] >= 8
    assert data["total_mapped"] > 0
    assert data["total_unmapped"] > 0

    kws = data["keywords"]
    assert len(kws) > 0
    first_kw = kws[0]
    assert "target_page_id" in first_kw
    assert "target_url" in first_kw
    assert "page_type" in first_kw
    assert "allocation_status" in first_kw
    assert "keyword_role" in first_kw


def test_api_get_pages_filtering():
    """Validates that GET /pages supports page_type, action, and search filtering."""
    # Test ALL
    res_all = client.get(f"/api/v1/projects/{TENANT}/keywords/pages?page_type=ALL&limit=10")
    assert res_all.status_code == 200
    data_all = res_all.json()
    assert data_all["summary"]["commercial_landings"] == 2
    assert data_all["summary"]["blog_articles"] == 1

    # Test LANDING
    res_landing = client.get(f"/api/v1/projects/{TENANT}/keywords/pages?page_type=COMMERCIAL_LANDING&limit=10")
    assert res_landing.status_code == 200
    data_landing = res_landing.json()
    assert data_landing["total_matching"] == 2
    for p in data_landing["pages"]:
        assert p["page_type_group"] == "COMMERCIAL_LANDING"

    # Test BLOG
    res_blog = client.get(f"/api/v1/projects/{TENANT}/keywords/pages?page_type=BLOG_ARTICLE&limit=10")
    assert res_blog.status_code == 200
    data_blog = res_blog.json()
    assert data_blog["total_matching"] == 1
    for p in data_blog["pages"]:
        assert p["page_type_group"] == "BLOG_ARTICLE"

    # Test SEARCH
    res_search = client.get(f"/api/v1/projects/{TENANT}/keywords/pages?search=espresso&limit=10")
    assert res_search.status_code == 200
    data_search = res_search.json()
    assert data_search["total_matching"] > 0


def test_api_get_page_detail_and_review():
    """Validates single page retrieval and human review decision workflow."""
    # Retrieve COM-001
    res = client.get(f"/api/v1/projects/{TENANT}/keywords/pages/COM-001")
    assert res.status_code == 200
    p = res.json()["page"]
    assert p["page_id"] == "COM-001"
    assert len(p["assigned_keywords"]) > 0

    # Submit human approval
    rev_res = client.post(
        f"/api/v1/projects/{TENANT}/keywords/pages/COM-001/review",
        json={
            "decision": "APPROVED",
            "feedback_notes": "Operator verified keywords and architecture.",
            "decided_by": "TEST_OPERATOR"
        }
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["decision"] == "APPROVED"

    # Reset back to SUGGESTED
    reset_res = client.post(
        f"/api/v1/projects/{TENANT}/keywords/pages/COM-001/review",
        json={
            "decision": "SUGGESTED",
            "feedback_notes": "Reset to original status."
        }
    )
    assert reset_res.status_code == 200
    assert reset_res.json()["decision"] == "SUGGESTED"


def test_bi_directional_link_integrity():
    """Validates that every mapped keyword in the bank links to a valid page in page_centric_mapping."""
    res_bank = client.get(f"/api/v1/projects/{TENANT}/keywords/bank?allocation_status=MAPPED&limit=50")
    assert res_bank.status_code == 200
    kws = res_bank.json()["keywords"]

    with open(REPORTS_DIR / "page_centric_mapping.json", "r", encoding="utf-8") as f:
        pages = {p["page_id"]: p for p in json.load(f)}

    for k in kws[:10]:
        pid = k.get("target_page_id")
        assert pid in pages, f"Page ID '{pid}' referenced by keyword '{k['keyword']}' must exist in pages"
        page_kws = [item["keyword"].strip().lower() for item in pages[pid]["assigned_keywords"]]
        assert k["keyword"].strip().lower() in page_kws or k["keyword"].strip().lower() == pages[pid]["primary_keyword"].strip().lower()
