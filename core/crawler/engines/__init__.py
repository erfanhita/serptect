"""
Pluggable Crawling Engines for SerpTect.
"""

from .playwright_renderer import PlaywrightRendererPool, find_playwright_chromium
from .screaming_frog import (
    ScreamingFrogAdapter,
    ScreamingFrogCrawlExecution,
    ScreamingFrogMcpClient,
    ScreamingFrogMcpError,
    ScreamingFrogNormalizer,
)
from .scrapy_seo import ScrapyCrawlExecution, ScrapySeoAdapter
from .siteone import SiteOneAdapter, SiteOneCrawlExecution, SiteOneNormalizer

__all__ = [
    "ScrapySeoAdapter",
    "ScrapyCrawlExecution",
    "PlaywrightRendererPool",
    "find_playwright_chromium",
    "SiteOneAdapter",
    "SiteOneCrawlExecution",
    "SiteOneNormalizer",
    "ScreamingFrogAdapter",
    "ScreamingFrogCrawlExecution",
    "ScreamingFrogMcpClient",
    "ScreamingFrogMcpError",
    "ScreamingFrogNormalizer",
]
