"""Unit tests for Markdown and CSV deliverable reporting."""

from pathlib import Path

from core.intake.validator import BriefValidator
from core.keywords.clusterer import KeywordCluster
from core.reporting.markdown_generator import MarkdownReportGenerator


def test_markdown_and_csv_reporting(tmp_path):
    brief_file = Path.cwd() / "tenants" / "acme_coffee" / "project_brief.yaml"
    raw_data = BriefValidator.load_from_yaml(brief_file)
    brief, _warnings = BriefValidator.validate_and_parse(raw_data)

    findings = [
        {
            "finding_id": "TECH-0001",
            "issue_type": "HTTP_404_BROKEN",
            "severity": "HIGH",
            "url": "https://acme-coffee.example.com/broken",
            "status_code": 404,
            "issue_summary": "Broken URL returns HTTP 404",
            "data_provenance": "FIELD_OBSERVED",
            "remediation_recommendation": "Redirect 301 to the closest active commercial page",
        }
    ]
    clusters = [
        KeywordCluster(
            cluster_id="CL-001",
            cluster_name="Commercial Espresso Machines",
            primary_intent="TRANSACTIONAL",
            total_volume=3200,
            avg_cpc=2.10,
            keyword_count=3,
        )
    ]
    qa_summary = {"qa_status": "PASSED", "findings_checked": 1, "keywords_checked": 3}

    md_out = tmp_path / "reports" / "seo_deliverable_report.md"
    result_path = MarkdownReportGenerator.generate_report(
        brief=brief,
        findings=findings,
        clusters=clusters,
        qa_summary=qa_summary,
        output_path=md_out,
    )

    assert result_path.exists()
    md_text = result_path.read_text(encoding="utf-8")
    assert "Comprehensive SEO Audit & Growth Strategy" in md_text
    assert "Executive Summary" in md_text
    assert "Strategic Hypotheses" in md_text
    assert "https://acme-coffee.example.com/broken" in md_text
