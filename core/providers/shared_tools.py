"""
SerpTect — Shared Browser Tools Registry & Advisor
Documents operational status, access mechanisms, export protocols,
and governance limits for the 12 shared tools available via shared-tools.example.com.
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
        platform_url="https://shared-tools.example.com/page/Semrush",
        priority="A",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="SHARED_ACCOUNT_VIA_EXTENSION",
        usable_capabilities=[
            "Keyword Magic Tool (Web UI)",
            "Domain Overview & Competitor Organic Research",
            "Keyword Gap Analysis",
            "Export Keyword/Domain Data to CSV / Excel"
        ],
        connection_method="MANUAL_CSV_EXPORT_OR_BROWSER_UI",
        automation_level="SEMI_AUTOMATED_EXPORT",
        limitations=[
            "No programmatic REST API access (requires direct enterprise API subscription)",
            "Shared account query limits and hourly request caps",
            "Anti-debugging scripts in extension block DevTools inspection",
            "Cloudflare bot protection prevents direct python/curl requests"
        ],
        evidence="TOOLS/ab.js explicitly targets /semrush.com/; TOOLS/iran.js injects session cookies; HTTP request to page redirects to /login (aMember Pro)",
        recommended_integration="User exports CSV from Keyword Magic Tool -> imported via UserCSVProvider into tenant/data/keywords_seed.csv"
    ),
    "kwfinder": SharedToolInfo(
        service_id="kwfinder",
        display_name="KWFinder (Mangools)",
        platform_url="https://shared-tools.example.com/page/Kwfinder",
        priority="A",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="SHARED_ACCOUNT_VIA_EXTENSION",
        usable_capabilities=[
            "Keyword Difficulty Calculation",
            "Search Volume & Historical Trend (Web UI)",
            "SERP Analysis & Competitor Keywords",
            "Export to CSV"
        ],
        connection_method="MANUAL_CSV_EXPORT_OR_BROWSER_UI",
        automation_level="SEMI_AUTOMATED_EXPORT",
        limitations=[
            "No direct API credentials provided in group-buy package",
            "Mangools daily search quota shared across all users on platform",
            "Limited Persian/Iran volume accuracy in Mangools native database"
        ],
        evidence="TOOLS/cc.js contains specific regex checking /mangools.com/ and hides logout/account buttons",
        recommended_integration="Import Mangools CSV exports via UserCSVProvider"
    ),
    "ubersuggest": SharedToolInfo(
        service_id="ubersuggest",
        display_name="Ubersuggest",
        platform_url="https://shared-tools.example.com/page/Ubersuggest",
        priority="A",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="SHARED_ACCOUNT_VIA_EXTENSION",
        usable_capabilities=[
            "Keyword Ideas & Suggestions",
            "Content Ideas & Top Pages",
            "Competitive Domain Overview",
            "Export CSV"
        ],
        connection_method="MANUAL_CSV_EXPORT_OR_BROWSER_UI",
        automation_level="SEMI_AUTOMATED_EXPORT",
        limitations=[
            "No backend API key available",
            "Daily search limits on shared NeilPatel account",
            "Web UI updates frequently, making DOM scraping fragile"
        ],
        evidence="TOOLS/ab.js targets /ubersuggest.com/ and /app.neilpatel.com/",
        recommended_integration="Import exported Ubersuggest CSV files into pipeline"
    ),
    "answerthepublic": SharedToolInfo(
        service_id="answerthepublic",
        display_name="AnswerThePublic",
        platform_url="https://shared-tools.example.com/page/answerthepublic",
        priority="A",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="SHARED_ACCOUNT_VIA_EXTENSION",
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
            "Shared search quota per day",
            "Primarily useful for informational intent mining, not volume metrics"
        ],
        evidence="Extension injects watermark on AnswerThePublic tabs; redirects to login when accessed directly",
        recommended_integration="Import question lists as informational keyword seeds for WF-08 clustering"
    ),
    "seoptimer": SharedToolInfo(
        service_id="seoptimer",
        display_name="SEOptimer",
        platform_url="https://shared-tools.example.com/page/seoptimer",
        priority="A",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="SHARED_ACCOUNT_VIA_EXTENSION",
        usable_capabilities=[
            "On-page Technical Audit Summary (Web UI)",
            "Usability & Mobile Performance Check",
            "PDF / Summary Report Generation"
        ],
        connection_method="WEB_UI_REPORT_DOWNLOAD",
        automation_level="MANUAL_WEB_ASSISTED",
        limitations=[
            "No API access",
            "Audit results are external third-party crawls, not server-side measurements",
            "Subject to daily audit report limits"
        ],
        evidence="Included in shared-tools product catalog; requires browser session",
        recommended_integration="Use as secondary benchmark alongside internal ControlledCrawler"
    ),
    "grammarly": SharedToolInfo(
        service_id="grammarly",
        display_name="Grammarly",
        platform_url="https://shared-tools.example.com/page/Grammarly",
        priority="B",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="SHARED_ACCOUNT_VIA_EXTENSION",
        usable_capabilities=[
            "English Grammar & Tone Correction",
            "Clarity & Plagiarism Check (English Content)"
        ],
        connection_method="BROWSER_EXTENSION_OR_WEB_EDITOR",
        automation_level="MANUAL_WEB_ASSISTED",
        limitations=[
            "Irrelevant for Persian SEO content",
            "No developer API key provided",
            "Text must be pasted into Grammarly web editor"
        ],
        evidence="TOOLS/ab.js targets /grammarly.com/",
        recommended_integration="Used only in English multi-language expansion modules (optional)"
    ),
    "canva": SharedToolInfo(
        service_id="canva",
        display_name="Canva",
        platform_url="https://shared-tools.example.com/page/Canva",
        priority="B",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="SHARED_ACCOUNT_VIA_EXTENSION",
        usable_capabilities=[
            "Blog Banner & Infographic Design",
            "Social Media Thumbnail Creation",
            "Export PNG / JPG / SVG"
        ],
        connection_method="WEB_UI_DESIGN_TOOL",
        automation_level="MANUAL_WEB_ASSISTED",
        limitations=[
            "No design generation API without Canva Enterprise Partner API",
            "Shared workspace carries copyright / brand asset leakage risks if unpartitioned"
        ],
        evidence="TOOLS/ab.js and cc.js target /canva.com/; hide billing/logout buttons",
        recommended_integration="Manual asset production for blog content briefs"
    ),
    "vecteezy": SharedToolInfo(
        service_id="vecteezy",
        display_name="Vecteezy",
        platform_url="https://shared-tools.example.com/page/Vecteezy",
        priority="B",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="SHARED_ACCOUNT_VIA_EXTENSION",
        usable_capabilities=[
            "Stock Vector & Illustration Search",
            "Commercial Asset License Download"
        ],
        connection_method="WEB_UI_DOWNLOAD",
        automation_level="MANUAL_WEB_ASSISTED",
        limitations=[
            "Daily download limits on shared account",
            "Attribution / license compliance must be verified per asset"
        ],
        evidence="Accessible through platform catalog; no programmatic API",
        recommended_integration="Manual asset acquisition for content production"
    ),
    "linkedin": SharedToolInfo(
        service_id="linkedin",
        display_name="LinkedIn",
        platform_url="https://shared-tools.example.com/page/Linkedin",
        priority="B",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="SHARED_ACCOUNT_VIA_EXTENSION",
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
        evidence="Platform provides shared browser session; no enterprise scraping API",
        recommended_integration="Manual qualitative B2B audience research"
    ),
    "scribd": SharedToolInfo(
        service_id="scribd",
        display_name="Scribd",
        platform_url="https://shared-tools.example.com/page/scribd",
        priority="C",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="SHARED_ACCOUNT_VIA_EXTENSION",
        usable_capabilities=[
            "Access to SEO and Digital Marketing Books / Documents"
        ],
        connection_method="WEB_UI_READER",
        automation_level="MANUAL_WEB_ASSISTED",
        limitations=[
            "Educational reference only; no API; copyright restrictions prevent mass downloading"
        ],
        evidence="Platform session access via extension; document reader interface",
        recommended_integration="Internal team training and methodology research"
    ),
    "masterclass": SharedToolInfo(
        service_id="masterclass",
        display_name="MasterClass",
        platform_url="https://shared-tools.example.com/page/masterclass",
        priority="C",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="SHARED_ACCOUNT_VIA_EXTENSION",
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
        platform_url="https://shared-tools.example.com/page/Skillshare",
        priority="C",
        access_status="BROWSER_SESSION_SUPPORTED",
        authorized_session="SHARED_ACCOUNT_VIA_EXTENSION",
        usable_capabilities=[
            "Tutorials on Graphic Design, Copywriting & SEO"
        ],
        connection_method="WEB_UI_VIDEO_STREAM",
        automation_level="MANUAL_WEB_ASSISTED",
        limitations=[
            "Educational content only; no pipeline automation role"
        ],
        evidence="TOOLS/ab.js targets /skillshare.com/",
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
