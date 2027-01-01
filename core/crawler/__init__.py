"""Crawler module initialization."""
from .sitemap_parser import SitemapParser
from .crawler_engine import ControlledCrawler, CrawlResult
from .live_crawler import SafeLiveCrawler, LiveCrawlResult, SecurityCrawlerError
from .security import SSRFGuard, validate_jsonld_offline
from .models import UnifiedCrawlPage, LinkEdge, RedirectHop
from .issue_auditor import TechnicalIssueAuditor
from .fixtures import MOCK_SITEMAP_XML, MOCK_HTML_PAGES
from .engines.siteone import SiteOneAdapter, SiteOneCrawlExecution, SiteOneNormalizer
from .engines.scrapy_seo import ScrapySeoAdapter, ScrapyCrawlExecution
from .engines.playwright_renderer import PlaywrightRendererPool
from .engines.screaming_frog import (
    ScreamingFrogMcpClient,
    ScreamingFrogMcpError,
    ScreamingFrogNormalizer,
    ScreamingFrogAdapter,
    ScreamingFrogCrawlExecution,
)
from .crawler_manager import CrawlerManager, CrawlerEngineType
from .schema_geo_analyzer import SchemaGeoAnalyzer
from .pagerank import InternalPageRankAnalyzer
from .crawl4ai_adapter import Crawl4AiAdapter
from .outbound_link_checker import OutboundLinkChecker, OutboundCheckReport, OutboundLinkIssue
from .cwv_auditor import LocalCwvAuditor, CwvAuditReport, CwvPageResult
from .full_site_audit_pipeline import FullSiteAuditPipeline, FullSiteAuditResult

__all__ = [
    "SitemapParser",
    "ControlledCrawler",
    "CrawlResult",
    "SafeLiveCrawler",
    "LiveCrawlResult",
    "SecurityCrawlerError",
    "SSRFGuard",
    "validate_jsonld_offline",
    "UnifiedCrawlPage",
    "LinkEdge",
    "RedirectHop",
    "TechnicalIssueAuditor",
    "MOCK_SITEMAP_XML",
    "MOCK_HTML_PAGES",
    "ScrapySeoAdapter",
    "ScrapyCrawlExecution",
    "PlaywrightRendererPool",
    "SiteOneAdapter",
    "SiteOneCrawlExecution",
    "SiteOneNormalizer",
    "ScreamingFrogMcpClient",
    "ScreamingFrogMcpError",
    "ScreamingFrogNormalizer",
    "ScreamingFrogAdapter",
    "ScreamingFrogCrawlExecution",
    "CrawlerManager",
    "CrawlerEngineType",
    "SchemaGeoAnalyzer",
    "InternalPageRankAnalyzer",
    "Crawl4AiAdapter",
    "OutboundLinkChecker",
    "OutboundCheckReport",
    "OutboundLinkIssue",
    "LocalCwvAuditor",
    "CwvAuditReport",
    "CwvPageResult",
    "FullSiteAuditPipeline",
    "FullSiteAuditResult",
]
