"""End-to-end tests for the deterministic SerpTect MVP pipeline."""

from pathlib import Path

from core.pipeline import SEOPipeline


def test_end_to_end_mvp_pipeline(tmp_path):
    pipeline = SEOPipeline(
        workspace_root=Path.cwd(),
        client_slug="acme_coffee",
        mock_crawl=True,
        force_rerun=True,
    )
    summary = pipeline.execute()

    assert summary["failed"] == 0
    assert summary["executed"] >= 4
    assert summary["task_results"]["WF-18"]["status"] == "COMPLETED"

    reports_dir = Path.cwd() / "tenants" / "acme_coffee" / "reports"
    report_md_path = reports_dir / "seo_deliverable_report.md"
    assert report_md_path.exists()
    md_text = report_md_path.read_text(encoding="utf-8")
    assert "Acme Coffee Supply" in md_text
    assert "Technical SEO Audit Findings" in md_text
    assert "Keyword Clusters" in md_text

    assert (reports_dir / "technical_findings.csv").exists()
    assert (reports_dir / "keyword_clusters.csv").exists()
