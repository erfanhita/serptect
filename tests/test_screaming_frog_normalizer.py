"""
Unit tests for ScreamingFrogNormalizer.
Validates mapping of Screaming Frog NDJSON export records and Issues Overview reports
to LiveCrawlResult objects and canonical SerpTect findings.
"""

import pytest
from core.crawler.engines.screaming_frog.normalizer import ScreamingFrogNormalizer
from core.crawler.live_crawler import LiveCrawlResult


def test_normalizer_empty():
    normalizer = ScreamingFrogNormalizer(primary_domain="https://example.com")
    c_res, findings, summary = normalizer.normalize_records([])
    assert len(c_res) == 0
    assert len(findings) == 0
    assert summary["total_urls"] == 0


def test_normalizer_html_page_success():
    normalizer = ScreamingFrogNormalizer(primary_domain="https://example.com")
    raw_records = [
        {
            "Address": "https://example.com/",
            "Content Type": "text/html; charset=utf-8",
            "Status Code": 200,
            "Status": "OK",
            "Indexability": "Indexable",
            "Title 1": "Example Domain Home Page",
            "Meta Description 1": "This is a great website offering top quality services and products.",
            "H1-1": "Welcome to Example Domain",
            "H2-1": "Features and Overview",
            "Canonical Link Element 1": "https://example.com/",
            "Meta Robots 1": "index, follow",
            "Response Time": 0.45,
            "Size (Bytes)": 1500,
            "Word Count": 320
        }
    ]

    c_res, findings, summary = normalizer.normalize_records(raw_records)
    assert len(c_res) == 1
    r = c_res[0]
    assert isinstance(r, LiveCrawlResult)
    assert r.url == "https://example.com/"
    assert r.status_code == 200
    assert r.title == "Example Domain Home Page"
    assert r.meta_description == "This is a great website offering top quality services and products."
    assert r.h1 == ["Welcome to Example Domain"]
    assert r.h2 == ["Features and Overview"]
    assert r.canonical == "https://example.com/"
    assert r.engine_source == "SCREAMING_FROG"
    assert r.response_time_ms == 450.0
    assert r.structured_data["word_count"] == 320

    # Clean page should have 0 critical/high findings
    assert summary["html_urls"] == 1
    assert summary["indexable_urls"] == 1


def test_normalizer_issues_detection():
    normalizer = ScreamingFrogNormalizer(primary_domain="https://example.com")
    raw_records = [
        {
            "Address": "https://example.com/broken-page",
            "Content Type": "text/html",
            "Status Code": 404,
            "Status": "Not Found",
            "Indexability": "Non-Indexable",
            "Title 1": "",
            "Response Time": 0.2
        },
        {
            "Address": "https://example.com/redirect-page",
            "Content Type": "text/html",
            "Status Code": 301,
            "Redirect URL": "https://example.com/destination",
            "Response Time": 0.1
        },
        {
            "Address": "https://example.com/no-title-no-h1",
            "Content Type": "text/html",
            "Status Code": 200,
            "Title 1": "",
            "H1-1": "",
            "Meta Description 1": "",
            "Meta Robots 1": "noindex, follow",
            "Response Time": 0.3
        }
    ]

    c_res, findings, summary = normalizer.normalize_records(raw_records)
    assert len(c_res) == 3
    assert len(findings) >= 4

    issue_types = [f.get("issue_type") for f in findings]
    assert "HTTP_404" in issue_types
    assert "REDIRECT_DETECTED" in issue_types
    assert "MISSING_TITLE" in issue_types
    assert "MISSING_H1" in issue_types
    assert "NON_INDEXABLE_PAGE" in issue_types

    # Provenance invariant check
    for f in findings:
        assert f["data_provenance"] == "FIELD_OBSERVED"
        assert f["source"] == "SCREAMING_FROG"


def test_normalizer_with_issues_overview_csv():
    normalizer = ScreamingFrogNormalizer(primary_domain="https://example.com")
    raw_records = [
        {"Address": "https://example.com/", "Status Code": 200, "Content Type": "text/html", "Title 1": "Test"}
    ]
    csv_text = (
        '"Issue Name","Issue Type","Issue Priority","URLs","% of Total","Description","How To Fix","Help URL"\n'
        '"Page Titles: Below 30 Characters","Opportunity","Medium","1","100.0","Short title","Add more keywords",""\n'
    )

    c_res, findings, summary = normalizer.normalize_records(raw_records, issues_csv_text=csv_text)
    assert any("Page Titles: Below 30 Characters" in f["issue_summary"] for f in findings)


def test_normalizer_findings_pass_qa_validator():
    from core.qa.validator import QAValidator

    normalizer = ScreamingFrogNormalizer(primary_domain="https://example.com")
    raw_records = [
        {
            "Address": "https://example.com/no-title",
            "Content Type": "text/html",
            "Status Code": 200,
            "Title 1": "",
            "H1-1": "",
            "Meta Description 1": "",
            "Meta Robots 1": "noindex",
            "Indexability": "Non-Indexable",
        },
        {
            "Address": "https://example.com/broken",
            "Content Type": "text/html",
            "Status Code": 404,
        },
    ]
    _, findings, _ = normalizer.normalize_records(raw_records)
    qa_res = QAValidator.validate_findings(findings)
    assert qa_res.is_valid, f"QA errors: {qa_res.errors}"


def test_normalizer_handles_connection_timeout_zero_status_without_inventing_200():
    normalizer = ScreamingFrogNormalizer(primary_domain="https://example.com")
    raw_records = [
        {
            "Address": "https://example.com/timeout-image.jpg",
            "Content Type": None,
            "Status Code": 0,
            "Status": "Connection Timeout",
            "Indexability": "Non-Indexable",
            "Indexability Status": "No Response",
        }
    ]
    c_res, findings, summary = normalizer.normalize_records(raw_records)
    assert len(c_res) == 1
    assert c_res[0].status_code == 0
    assert c_res[0].content_type == ""
    assert summary["status_codes"].get(0) == 1
    assert len(findings) == 1
    assert findings[0]["issue_type"] == "NO_RESPONSE"
    assert findings[0]["status_code"] == 0
    assert findings[0]["severity"] == "CRITICAL"

