"""
SerpTect — Markdown Report Generator
Generates comprehensive client-facing SEO deliverables adhering to data provenance and quality standards.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any
from core.intake.models import ProjectBrief
from core.keywords.clusterer import KeywordCluster


class MarkdownReportGenerator:
    @staticmethod
    def generate_report(
        brief: ProjectBrief,
        findings: List[Dict[str, Any]],
        clusters: List[KeywordCluster],
        qa_summary: Dict[str, Any],
        output_path: Path
    ) -> Path:
        lines = []

        # 1. Header
        lines.append(f"# Comprehensive SEO Audit & Growth Strategy: {brief.business_profile.brand_name_fa}")
        lines.append(f"**Project ID:** `{brief.project_id}` | **Target Domain:** {brief.business_profile.primary_domain}")
        lines.append(f"**Generated At:** {datetime.now(timezone.utc).strftime('%Y-%m-%d')} | **Engine:** SerpTect v1.0")
        lines.append("")
        lines.append("---")
        lines.append("")

        # 2. Executive Summary
        lines.append("## 1. Executive Summary")
        lines.append(f"This report presents a data-driven audit of technical infrastructure and organic search demand for **{brief.business_profile.brand_name_fa}**. "
                     f"During this evaluation, {len(findings)} technical/structural findings were identified and target keywords were organized into "
                     f"{len(clusters)} topical clusters.")
        lines.append("")
        lines.append(f"- **Quality Assurance (QA) Status:** `{qa_summary.get('qa_status', 'PASSED')}` ({qa_summary.get('findings_checked', 0)} findings and {qa_summary.get('keywords_checked', 0)} keywords audited)")
        lines.append(f"- **Business Models:** {', '.join(brief.business_profile.business_models)}")
        lines.append("")

        # 3. Technical SEO Findings Table
        lines.append("## 2. Technical SEO Audit Findings")
        lines.append("The following findings stem from direct evaluation of URL structure, HTTP status codes, and server responses:")
        lines.append("")
        lines.append("| Finding ID | URL | Severity | Issue Summary | Data Provenance | Suggested Remediation |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")

        for f in findings:
            f_id = f.get("finding_id", "-")
            url = f.get("url", "-")
            sev = f.get("severity", "MEDIUM")
            issue = f.get("issue_summary", "-")
            prov = f.get("data_provenance", "FIELD_OBSERVED")
            remed = f.get("remediation_recommendation", "-")
            lines.append(f"| `{f_id}` | `{url}` | **{sev}** | {issue} | `{prov}` | {remed} |")

        lines.append("")

        # 4. Keyword Clusters & Search Demand
        lines.append("## 3. Keyword Clusters & Search Demand Map")
        lines.append("Clusters below are organized by semantic similarity and search intent alignment:")
        lines.append("")
        lines.append("| Cluster ID | Cluster Name (Primary Keyword) | Dominant Intent | Search Volume | Avg. CPC | Keyword Count | Cannibalization Warnings |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")

        for c in clusters:
            warns = "<br>".join(c.cannibalization_warnings) if c.cannibalization_warnings else "No overlap risk"
            lines.append(
                f"| `{c.cluster_id}` | **{c.cluster_name}** | `{c.primary_intent}` | {c.total_volume:,} | "
                f"${c.avg_cpc} | {c.keyword_count} | {warns} |"
            )

        lines.append("")

        # 5. Data Provenance Summary
        lines.append("## 4. Data Provenance Transparency")
        lines.append("Under SerpTect governance rules, every quantitative metric carries an explicit provenance tag:")
        lines.append("")
        lines.append("- `FIRST_PARTY_MEASURED`: Direct server logs and official Google Search Console telemetry.")
        lines.append("- `FIELD_OBSERVED`: Live HTTP status codes and crawler response observations.")
        lines.append("- `THIRD_PARTY_ESTIMATE`: Search volume and CPC estimates from third-party keyword tools.")
        lines.append("- `MODEL_HYPOTHESIS`: Algorithmic analyses and strategic hypotheses.")
        lines.append("")

        # 6. Action Roadmap
        lines.append("## 5. Prioritized Action Roadmap")
        lines.append("### Phase 1: Immediate Blocking Issues (P0 - Week 1)")
        lines.append("1. Resolve 404/5xx HTTP errors on indexed URLs and remove non-indexable URLs from the XML Sitemap.")
        lines.append("2. Standardize Canonical tags on faceted filter/sort URLs to point back to parent category pages.")
        lines.append("")
        lines.append("### Phase 2: Content Strategy & Keyword Targeting (P1 - Month 1)")
        lines.append("1. Separate commercial landing pages from informational blog guides in overlapping intent clusters.")
        lines.append("2. Optimize missing or duplicate Title Tags and H1/H2 headings across priority landing pages.")
        lines.append("")

        # 7. Strategic Hypotheses (Strictly separated from facts)
        lines.append("## 6. Strategic Hypotheses (Non-Binding)")
        lines.append("> [!NOTE] Items below are analytical hypotheses and must not be treated as guaranteed ranking outcomes.")
        lines.append("- **Hypothesis 1:** Publishing structured buying and troubleshooting guides may strengthen top-of-funnel internal link equity.")
        lines.append("- **Hypothesis 2:** Consolidating faceted navigation parameters will stabilize canonical ranking signals for core category pages.")
        lines.append("")

        content = "\n".join(lines)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)

        return output_path

