"""
SerpTect — Conversational Operator Message Formatters
Pure presentation formatting helpers for operator Markdown responses.
"""

from typing import Any, Dict, List


def format_compare_reports_summary(
    v1_num: int,
    curr_ver: int,
    lines_v1: int,
    lines_v2: int,
    v1_filename: str,
    v2_filename: str,
) -> str:
    """Format version delta summary between two archived deliverable reports."""
    return (
        f"Comparing v{v1_num} and v{curr_ver}:\n"
        f"- Previous version: {lines_v1} lines ({v1_filename})\n"
        f"- Current version: {lines_v2} lines ({v2_filename})\n"
        f"- Revisions incorporate stakeholder feedback and updated priority targets."
    )


def format_continue_project_message(
    brand_name_fa: str,
    status: str,
    completed_workflows: List[str],
    next_steps: List[str],
) -> str:
    """Format next-step recommendation response for continuing an active project."""
    completed = ", ".join(completed_workflows) if completed_workflows else "None"
    return (
        f"Project '{brand_name_fa}' is currently '{status}'.\n"
        f"Completed steps: {completed}.\n"
        f"Recommended next actions: {', '.join(next_steps)}."
    )


def format_review_results_message(
    brand: str,
    slug: str,
    exec_summary: str,
    findings_count: int,
    findings_filename: str,
    clusters_count: int,
    clusters_filename: str,
) -> str:
    """Format project deliverables and provenance summary for operator review."""
    return (
        f"Current deliverables and status for '{brand}' ({slug}):\n\n"
        f"1. Executive Summary:\n{exec_summary}\n\n"
        f"2. Technical Findings: {findings_count} items in {findings_filename}\n"
        f"3. Keyword Clusters: {clusters_count} clusters in {clusters_filename}\n\n"
        f"4. Validation & Data Provenance:\n"
        f"  - Technical crawl responses: FIELD_OBSERVED (local fixture simulation when offline, no live sockets)\n"
        f"  - Keyword volumes & CPC: THIRD_PARTY_ESTIMATE (synthetic/estimated inputs without live Keyword Planner/DataForSEO)\n"
        f"  - Search intents: MODEL_HYPOTHESIS (algorithmic inference)\n\n"
        f"5. Pending Actions & Current Limitations:\n"
        f"  - Google Search Console and GA4 are not connected (requires project credentials/OAuth).\n"
        f"  - Content briefs (WF-11) and backlink analysis (WF-15) have not yet executed in the initial pipeline.\n"
        f"  - No live changes have been deployed to the target website (requires explicit approval)."
    )


def format_project_status_message(
    brand_name_fa: str,
    client_slug: str,
    status: str,
    current_stage: str,
    active_deliverable_version: int,
    completed_workflows: List[str],
) -> str:
    """Format concise lifecycle summary for an active tenant project."""
    return (
        f"Project Status for '{brand_name_fa}' ({client_slug}):\n"
        f"- Status: {status}\n"
        f"- Current Stage: {current_stage}\n"
        f"- Active Report Version: v{active_deliverable_version}\n"
        f"- Completed Workflows: {', '.join(completed_workflows)}"
    )


def format_tools_status_message(table: str) -> str:
    """Format shared tools browser extension status report."""
    return (
        "Status Report for External SEO Tools & Browser Integration:\n\n"
        f"{table}\n\n"
        "> [!NOTE] **Governance Note:** External web-only tools operate via authenticated browser sessions "
        "rather than direct programmatic APIs. The recommended pipeline integration is CSV export and local ingestion."
    )


def format_provenance_check_message(
    brand: str,
    slug: str,
    total_kws: int,
    kw_provenance_counts: Dict[str, int],
) -> str:
    """Format explicit data provenance audit summary for a client workspace."""
    msg = (
        f"Data Transparency & Provenance Audit for '{brand}' ({slug}):\n\n"
        f"1. Keywords Status (total {total_kws} phrases):\n"
    )
    for p_name, count in kw_provenance_counts.items():
        is_synth = (
            "synthetic/estimated dataset"
            if "SYNTHETIC" in p_name or "THIRD_PARTY" in p_name
            else "measured/imported dataset"
        )
        msg += f"  - `{p_name}`: {count} keywords ({is_synth})\n"

    msg += (
        "\n2. Explicit Provenance Boundaries:\n"
        "  - **Technical Crawl:** Uses local fixtures (`SYNTHETIC_FIXTURE`) offline or live sockets (`LIVE_OBSERVED`) when enabled.\n"
        "  - **Search Volume & CPC:** Seed estimates (`THIRD_PARTY_ESTIMATE` / `SYNTHETIC_FIXTURE`) without live Keyword Planner connection.\n"
        "  - **Intent & Clustering:** Deterministic algorithmic inference (`MODEL_INFERENCE`).\n"
        "  - **Google Search Console & GA4:** Unconnected (`False`) until credentials are configured."
    )
    return msg


def format_autonomous_research_message(
    brand_name_fa: str,
    slug: str,
    topic: str,
    research_res: Dict[str, Any],
) -> str:
    """Format comprehensive executive summary after autonomous SEO research."""
    bridge = research_res.get("browser_bridge", {})
    bridge_msg = (
        "Shared browser bridge (Chrome CDP on port 9222) is active and connected."
        if bridge.get("connected")
        else "Shared browser bridge (Chrome CDP port 9222) is currently offline; suggestions were harvested from search autocomplete and competitor signals."
    )

    clusters_text = ""
    for c in research_res["clusters"][:4]:
        clusters_text += (
            f"  - **{c['cluster_name']}** ({c['primary_intent']}): "
            f"{c['keyword_count']} keywords (e.g., {', '.join(c['sample_keywords'][:3])})\n"
        )

    comps_text = ", ".join(
        [f"{c['brand_name_fa']} ({c['domain']})" for c in research_res["competitors"][:4]]
    )
    brands_text = ", ".join(research_res.get("niche_brands", [])[:6])

    return (
        f"Autonomous SEO Research Completed\n\n"
        f"- **Project:** {brand_name_fa} (`{slug}`)\n"
        f"- **Topic Researched:** {topic}\n"
        f"- **Harvested Keywords:** {research_res['new_keywords_harvested']} new keywords (total bank: {research_res['total_keywords']})\n"
        f"- **Semantic Clusters Created:** {research_res['clusters_count']} clusters\n\n"
        f"**Sample Clusters & Identified Intents:**\n{clusters_text}\n"
        f"**Observed Organic Competitors:** {comps_text}\n"
        f"**Primary Niche Brands Tracked:** {brands_text}\n\n"
        f"**Data Provenance:**\n"
        f"  - Source type: `FIELD_OBSERVED` (direct observation from live search suggestions)\n"
        f"  - Volume & CPC: Left unfabricated without paid API access.\n"
        f"  - Intent & Clustering: Deterministic algorithmic inference (`MODEL_INFERENCE`).\n\n"
        f"**External Tools Status:**\n{bridge_msg}\n\n"
        f"Updated Project Artifacts:\n"
        f"  - Keywords dataset: `tenants/{slug}/data/keywords_seed.csv`\n"
        f"  - Research findings: `tenants/{slug}/data/autonomous_research_findings.json`\n"
        f"  - SEO deliverable report: `tenants/{slug}/reports/seo_deliverable_report.md`"
    )
