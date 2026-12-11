"""
SerpTect — Scrapy SEO Primary Crawling Engine
"""

from .adapter import ScrapyCrawlExecution, ScrapySeoAdapter
from .extractor import (
    compute_simhash64,
    estimate_pixel_width,
    extract_page_signals,
    hamming_distance_hex,
    parse_http_link_header,
)

__all__ = [
    "ScrapySeoAdapter",
    "ScrapyCrawlExecution",
    "extract_page_signals",
    "estimate_pixel_width",
    "compute_simhash64",
    "hamming_distance_hex",
    "parse_http_link_header",
]
