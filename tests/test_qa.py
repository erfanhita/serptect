"""
SerpTect — Quality Assurance & Stop Gate Unit Tests
"""

import pytest
from core.qa import (
    ProvenanceEnforcer,
    QAValidator,
    QualityStopGate,
    QualityGateBlockedException,
)


def test_provenance_enforcer():
    valid_rec = {"data_provenance": "FIRST_PARTY_MEASURED"}
    assert len(ProvenanceEnforcer.validate_record_provenance(valid_rec)) == 0

    missing_prov = {}
    errs = ProvenanceEnforcer.validate_record_provenance(missing_prov)
    assert len(errs) > 0
    assert "missing mandatory 'data_provenance'" in errs[0]

    invalid_prov = {"data_provenance": "UNVERIFIED_BLOG_POST"}
    errs2 = ProvenanceEnforcer.validate_record_provenance(invalid_prov)
    assert len(errs2) > 0
    assert "invalid data_provenance" in errs2[0]


def test_qa_validator_detects_contradictions():
    findings = [
        {
            "finding_id": "F-01",
            "url": "https://example.com/page-1",
            "category": "TECHNICAL_SEO",
            "severity": "HIGH",
            "issue_summary": "HTTP 404: Page is broken.",
            "data_provenance": "FIELD_OBSERVED",
            "source": "Crawler"
        }
    ]
    # Crawl result claims 200 OK
    crawl_results = [
        {"url": "https://example.com/page-1", "status_code": 200}
    ]

    contradictions = QAValidator.detect_contradictions(findings, crawl_results)
    assert len(contradictions) == 1
    assert "Contradiction detected" in contradictions[0]


def test_quality_stop_gate_blocks_invalid_findings():
    invalid_findings = [
        {
            "finding_id": "F-01",
            # missing category, severity, data_provenance
            "url": "https://example.com/test",
            "issue_summary": "Broken"
        }
    ]
    valid_keywords = [
        {
            "keyword": "test kw",
            "search_volume": 100,
            "intent": "COMMERCIAL",
            "data_provenance": "THIRD_PARTY_ESTIMATE"
        }
    ]

    with pytest.raises(QualityGateBlockedException) as exc:
        QualityStopGate.audit_and_enforce(invalid_findings, valid_keywords)

    assert "Quality Stop Gate Blocked" in str(exc.value)

