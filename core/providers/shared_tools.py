"""
SerpTect — Third-Party SEO & Content Tools Registry
Documents CSV export workflows, API availability, and recommended integration
patterns for common SEO, design, and research tools.
"""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field


@dataclass
class SharedToolInfo:
    service_id: str
    display_name: str
    platform_url: str
    priority: str                       # "A" (Core SEO), "B" (Content/Design), "C" (Learning)
    access_status: str                  # "CONFIRMED_VIA_BROWSER_EXTENSION", "REQUIRES_MANUAL_LOGIN", "NO_API"
    authorized_session: str             # "SHARED_BROWSER_SESSION", "WEB_ONLY"
    usable_capabilities: List[str]      # Features that actually work in web UI
    connection_method: str              # "CHROME_EXTENSION_COOKIE_INJECTION", "MANUAL_CSV_EXPORT"
    automation_level: str               # "SEMI_AUTOMATED_EXPORT", "MANUAL_WEB_ASSISTED", "NO_API_AUTOMATION"
    limitations: List[str]              # Rate limits, anti-bot, shared account restrictions
    evidence: str                       # Technical findings from extension code & HTTP inspection
    recommended_integration: str        # How SerpTect utilizes this tool


SHARED_TOOLS_CATALOG: Dict[str, SharedToolInfo] = {
    "semrush": SharedToolInfo(
        service_id="semrush",
        display_name="Semrush",
        platform_url="https://www.semrush.com/",
        priority="A",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="USER_OWNED_BROWSER_SESSION",
        usable_capabilities=[
            "Keyword Magic Tool (Web UI)",
            "Domain Overview & Competitor Organic Research",
            "Keyword Gap Analysis",
            "Export Keyword/Domain Data to CSV / Excel"
        ],
        connection_method="MANUAL_CSV_EXPORT_OR_BROWSER_UI",
        automation_level="SEMI_AUTOMATED_EXPORT",
        limitations=[
            "No programmatic REST API access without an API subscription",
            "Subject to plan query limits and hourly request caps",
            "Bot protection prevents direct unauthenticated scraping"
        ],
        evidence="Standard web CSV export workflow supported by UserCSVProvider",
        recommended_integration="User exports CSV from Keyword Magic Tool -> imported via UserCSVProvider into tenant/data/keywords_seed.csv"
    ),
    "kwfinder": SharedToolInfo(
        service_id="kwfinder",
        display_name="KWFinder (Mangools)",
        platform_url="https://app.mangools.com/kwfinder/",
        priority="A",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="USER_OWNED_BROWSER_SESSION",
        usable_capabilities=[
            "Keyword Difficulty Calculation",
            "Search Volume & Historical Trend (Web UI)",
            "SERP Analysis & Competitor Keywords",
            "Export to CSV"
        ],
        connection_method="MANUAL_CSV_EXPORT_OR_BROWSER_UI",
        automation_level="SEMI_AUTOMATED_EXPORT",
        limitations=[
            "No direct API credentials required when using CSV exports",
            "Subject to Mangools plan daily lookup quotas",
            "Verify regional volume accuracy against first-party GSC data"
        ],
        evidence="Standard CSV export workflow supported by UserCSVProvider",
        recommended_integration="Import Mangools CSV exports via UserCSVProvider"
    ),
    "ubersuggest": SharedToolInfo(
        service_id="ubersuggest",
        display_name="Ubersuggest",
        platform_url="https://neilpatel.com/ubersuggest/",
        priority="A",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="USER_OWNED_BROWSER_SESSION",
        usable_capabilities=[
            "Keyword Ideas & Suggestions",
            "Content Ideas & Top Pages",
            "Competitive Domain Overview",
            "Export CSV"
        ],
        connection_method="MANUAL_CSV_EXPORT_OR_BROWSER_UI",
        automation_level="SEMI_AUTOMATED_EXPORT",
        limitations=[
            "No public backend API key",
            "Subject to daily search limits per account plan",
            "Web UI changes frequently, so CSV import is preferred over scraping"
        ],
        evidence="Standard web CSV export workflow",
        recommended_integration="Import exported Ubersuggest CSV files into pipeline"
    ),
    "answerthepublic": SharedToolInfo(
        service_id="answerthepublic",
        display_name="AnswerThePublic",
        platform_url="https://answerthepublic.com/",
        priority="A",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="USER_OWNED_BROWSER_SESSION",
        usable_capabilities=[
            "Question Extraction (who, where, how, why)",
            "Preposition & Comparison Query Mining",
            "Alphabetical Keyword Expansions",
            "CSV / Image Export"
        ],
        connection_method="MANUAL_CSV_EXPORT_OR_BROWSER_UI",
        automation_level="SEMI_AUTOMATED_EXPORT",
        limitations=[
            "No public REST API without paid Pro API plan",
            "Subject to daily lookup quotas per plan",
            "Primarily useful for informational intent mining, not volume metrics"
        ],
        evidence="Standard CSV export workflow for informational query mining",
        recommended_integration="Import question lists as informational keyword seeds for WF-08 clustering"
    ),
    "seoptimer": SharedToolInfo(
        service_id="seoptimer",
        display_name="SEOptimer",
        platform_url="https://www.seoptimer.com/",
        priority="A",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="USER_OWNED_BROWSER_SESSION",
        usable_capabilities=[
            "On-page Technical Audit Summary (Web UI)",
            "Usability & Mobile Performance Check",
            "PDF / Summary Report Generation"
        ],
        connection_method="WEB_UI_REPORT_DOWNLOAD",
        automation_level="MANUAL_WEB_ASSISTED",
        limitations=[
            "No public free API access",
            "Audit results are external third-party crawls, not server-side measurements",
            "Subject to daily audit report limits"
        ],
        evidence="Secondary external benchmark; SerpTect provides direct local crawling",
        recommended_integration="Use as secondary benchmark alongside internal ControlledCrawler"
    ),
    "grammarly": SharedToolInfo(
        service_id="grammarly",
        display_name="Grammarly",
        platform_url="https://www.grammarly.com/",
        priority="B",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="USER_OWNED_BROWSER_SESSION",
        usable_capabilities=[
            "English Grammar & Tone Correction",
            "Clarity & Plagiarism Check (English Content)"
        ],
        connection_method="BROWSER_EXTENSION_OR_WEB_EDITOR",
        automation_level="MANUAL_WEB_ASSISTED",
        limitations=[
            "Focused primarily on English content",
            "No direct API integration configured",
            "Manual copy-edit workflow via web editor"
        ],
        evidence="Optional third-party editorial tool",
        recommended_integration="Used only in English multi-language expansion modules (optional)"
    ),
    "canva": SharedToolInfo(
        service_id="canva",
        display_name="Canva",
        platform_url="https://www.canva.com/",
        priority="B",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="USER_OWNED_BROWSER_SESSION",
        usable_capabilities=[
            "Blog Banner & Infographic Design",
            "Social Media Thumbnail Creation",
            "Export PNG / JPG / SVG"
        ],
        connection_method="WEB_UI_DESIGN_TOOL",
        automation_level="MANUAL_WEB_ASSISTED",
        limitations=[
            "No design generation API without Canva Enterprise Partner API",
            "Manual asset export workflow"
        ],
        evidence="Optional external visual design tool",
        recommended_integration="Manual asset production for blog content briefs"
    ),
    "vecteezy": SharedToolInfo(
        service_id="vecteezy",
        display_name="Vecteezy",
        platform_url="https://www.vecteezy.com/",
        priority="B",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="USER_OWNED_BROWSER_SESSION",
        usable_capabilities=[
            "Stock Vector & Illustration Search",
            "Commercial Asset License Download"
        ],
        connection_method="WEB_UI_DOWNLOAD",
        automation_level="MANUAL_WEB_ASSISTED",
        limitations=[
            "Subject to plan download limits",
            "Attribution / license compliance must be verified per asset"
        ],
        evidence="Optional stock media catalog; no programmatic API configured",
        recommended_integration="Manual asset acquisition for content production"
    ),
    "linkedin": SharedToolInfo(
        service_id="linkedin",
        display_name="LinkedIn",
        platform_url="https://www.linkedin.com/",
        priority="B",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="USER_OWNED_BROWSER_SESSION",
        usable_capabilities=[
            "B2B Market & Competitor Research",
            "Industry Influencer / Topic Exploration"
        ],
        connection_method="WEB_UI_RESEARCH",
        automation_level="MANUAL_WEB_ASSISTED",
        limitations=[
            "Strict anti-scraping policies by LinkedIn",
            "Automated scraping violates LinkedIn ToS and risks account ban",
            "Private profile extraction is strictly prohibited"
        ],
        evidence="Manual qualitative B2B research only; no automated scraping",
        recommended_integration="Manual qualitative B2B audience research"
    ),
    "scribd": SharedToolInfo(
        service_id="scribd",
        display_name="Scribd",
        platform_url="https://www.scribd.com/",
        priority="C",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="USER_OWNED_BROWSER_SESSION",
        usable_capabilities=[
            "Access to SEO and Digital Marketing Books / Documents"
        ],
        connection_method="WEB_UI_READER",
        automation_level="MANUAL_WEB_ASSISTED",
        limitations=[
            "Educational reference only; no API; copyright restrictions prevent mass downloading"
        ],
        evidence="Optional reading and reference platform",
        recommended_integration="Internal team training and methodology research"
    ),
    "masterclass": SharedToolInfo(
        service_id="masterclass",
        display_name="MasterClass",
        platform_url="https://www.masterclass.com/",
        priority="C",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="USER_OWNED_BROWSER_SESSION",
        usable_capabilities=[
            "Brand Strategy & Business Communication Video Courses"
        ],
        connection_method="WEB_UI_VIDEO_STREAM",
        automation_level="MANUAL_WEB_ASSISTED",
        limitations=[
            "Video streaming only; zero relevance to automated SEO data pipelines"
        ],
        evidence="Video platform; DRM protected content",
        recommended_integration="Internal learning only (not part of SEO pipeline)"
    ),
    "skillshare": SharedToolInfo(
        service_id="skillshare",
        display_name="Skillshare",
        platform_url="https://www.skillshare.com/",
        priority="C",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="USER_OWNED_BROWSER_SESSION",
        usable_capabilities=[
            "Tutorials on Graphic Design, Copywriting & SEO"
        ],
        connection_method="WEB_UI_VIDEO_STREAM",
        automation_level="MANUAL_WEB_ASSISTED",
        limitations=[
            "Educational content only; no pipeline automation role"
        ],
        evidence="Optional educational reference platform",
        recommended_integration="Internal learning only"
    )
}


class SharedToolsAdvisor:
    """Provides operational guidance on using shared browser tools safely."""

    @classmethod
    def get_tool(cls, service_id: str) -> Optional[SharedToolInfo]:
        return SHARED_TOOLS_CATALOG.get(service_id.lower().strip())

    @classmethod
    def list_all(cls) -> List[SharedToolInfo]:
        return list(SHARED_TOOLS_CATALOG.values())

    @classmethod
    def get_seo_tools(cls) -> List[SharedToolInfo]:
        return [t for t in SHARED_TOOLS_CATALOG.values() if t.priority == "A"]

    @classmethod
    def format_status_table(cls) -> str:
        """Generates markdown status report for all 12 tools."""
        lines = [
            "| Service | Priority | Access Status | Authorized Session | Connection Method | Automation Level | Key Limitation |",
            "| :--- | :---: | :--- | :--- | :--- | :--- | :--- |"
        ]
        for t in SHARED_TOOLS_CATALOG.values():
            lines.append(
                f"| **{t.display_name}** | `{t.priority}` | {t.access_status} | {t.authorized_session} | "
                f"{t.connection_method} | {t.automation_level} | {t.limitations[0]} |"
            )
        return "\n".join(lines)
