"""
SerpTect — Unified Crawl Result Schema v2
Standardizes page, link edge, and redirect hop models across all crawling engines
while maintaining 100% backward compatibility with LiveCrawlResult consumers.
"""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.crawler.live_crawler import LiveCrawlResult
from core.providers.provenance import DataProvenance


@dataclass
class LinkEdge:
    """Represents a single directed hyperlink extracted from a crawled page."""
    source_url: str
    target_url: str
    anchor_text: str = ""
    rel: str = ""
    is_internal: bool = True
    is_nofollow: bool = False
    is_sponsored: bool = False
    is_ugc: bool = False
    zone: str = "body"  # body | nav | header | footer

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RedirectHop:
    """Represents a single HTTP redirect hop traced during crawling."""
    initial_url: str
    hop_index: int
    from_url: str
    to_url: str
    status_code: int
    is_loop: bool = False
    response_time_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class UnifiedCrawlPage:
    """
    Canonical page record produced by SerpTect crawlers.
    Separates page metrics from structured data schemas and preserves backward
    compatibility with LiveCrawlResult & /tags consumers.
    """
    url: str
    status_code: int
    final_url: str = ""
    content_type: str = "text/html"
    response_time_ms: float = 0.0
    size_bytes: int = 0
    crawl_depth: int = 0
    fetch_timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    engine_source: str = "SCRAPY_SEO"
    data_provenance: str = DataProvenance.FIELD_OBSERVED.value

    # Metadata & Headings
    title: str = ""
    title_length: int = 0
    title_pixel_width: int = 0
    title_count: int = 0
    meta_description: str = ""
    meta_desc_length: int = 0
    meta_desc_pixel_width: int = 0
    meta_desc_count: int = 0
    h1: List[str] = field(default_factory=list)
    h2: List[str] = field(default_factory=list)
    h3: List[str] = field(default_factory=list)
    h4: List[str] = field(default_factory=list)
    h5: List[str] = field(default_factory=list)
    h6: List[str] = field(default_factory=list)
    lang: str = ""
    charset: str = ""
    viewport: str = ""

    # Directives & Canonical
    canonical: str = ""
    canonicals: List[str] = field(default_factory=list)
    canonical_header: str = ""
    meta_robots: str = ""
    x_robots_tag: str = ""
    blocked_by_robots_txt: bool = False
    indexability: str = "Indexable"
    indexability_status: str = ""

    # Redirects
    redirect_url: Optional[str] = None
    redirect_type: str = ""
    redirect_chain: List[str] = field(default_factory=list)
    redirect_hops_count: int = 0
    is_redirect_loop: bool = False

    # International & Pagination
    hreflang: List[Dict[str, str]] = field(default_factory=list)
    pagination_next: str = ""
    pagination_prev: str = ""
    is_paginated: bool = False

    # Content & Duplicates
    word_count: int = 0
    clean_text_hash: str = ""
    simhash_64: str = ""
    text_html_ratio: float = 0.0
    in_sitemap: bool = False

    # Links & Images
    internal_links: List[str] = field(default_factory=list)
    external_links: List[str] = field(default_factory=list)
    inlinks_count: int = 0
    unique_inlinks_count: int = 0
    outlinks_count: int = 0
    external_outlinks_count: int = 0
    images: List[Dict[str, Any]] = field(default_factory=list)
    images_total: int = 0
    images_missing_alt: int = 0

    # Structured Data & Social (separated from page metrics)
    schemas: Dict[str, Any] = field(
        default_factory=lambda: {
            "json-ld": [],
            "opengraph": [],
            "microdata": [],
            "twitter": [],
            "schema_types": [],
            "json_ld_valid": True,
            "json_ld_error": None,
        }
    )

    # Security & Headers
    security_headers: Dict[str, Any] = field(default_factory=dict)
    response_headers: Dict[str, str] = field(default_factory=dict)

    # JavaScript Rendering & Custom Extraction
    js_rendered: bool = False
    js_dependent: bool = False
    js_diff: Optional[Dict[str, Any]] = None
    custom_extractions: Dict[str, Any] = field(default_factory=dict)
    issues: List[str] = field(default_factory=list)
    raw_html: str = ""

    def __post_init__(self) -> None:
        if not self.final_url:
            self.final_url = self.url
        if self.title and not self.title_length:
            self.title_length = len(self.title)
        if self.meta_description and not self.meta_desc_length:
            self.meta_desc_length = len(self.meta_description)

    def build_robots_directive(self) -> str:
        parts = [p.strip() for p in (self.meta_robots, self.x_robots_tag) if p and p.strip()]
        if self.blocked_by_robots_txt and "disallowed-by-robots.txt" not in ", ".join(parts).lower():
            parts.append("disallowed-by-robots.txt")
        return ", ".join(parts) if parts else "index, follow"

    def build_structured_data_compat(self) -> Dict[str, Any]:
        """
        Builds a unified structured_data dictionary that preserves all Screaming Frog
        legacy keys (for /tags, orphan detection, etc.) alongside full schema/GEO keys.
        """
        return {
            # Legacy Screaming Frog / /tags compatibility keys
            "size_bytes": self.size_bytes,
            "word_count": self.word_count,
            "crawl_depth": self.crawl_depth,
            "inlinks_count": self.inlinks_count,
            "unique_inlinks": self.unique_inlinks_count,
            "outlinks_count": self.outlinks_count,
            "external_outlinks": self.external_outlinks_count,
            "indexability": self.indexability,
            "indexability_status": self.indexability_status,
            "hash": self.clean_text_hash,
            "simhash_64": self.simhash_64,
            "text_html_ratio": self.text_html_ratio,
            "language": self.lang,
            "redirect_type": self.redirect_type,
            "in_sitemap": self.in_sitemap,
            # Extended SEO v2 signals
            "title_length": self.title_length,
            "title_pixel_width": self.title_pixel_width,
            "meta_desc_length": self.meta_desc_length,
            "meta_desc_pixel_width": self.meta_desc_pixel_width,
            "h3": self.h3,
            "h4": self.h4,
            "h5": self.h5,
            "h6": self.h6,
            "meta_robots": self.meta_robots,
            "x_robots_tag": self.x_robots_tag,
            "canonical_header": self.canonical_header,
            "hreflang": self.hreflang,
            "pagination": {
                "next": self.pagination_next,
                "prev": self.pagination_prev,
                "is_paginated": self.is_paginated,
            },
            "images_total": self.images_total,
            "images_missing_alt": self.images_missing_alt,
            "security_headers": self.security_headers,
            "js_rendered": self.js_rendered,
            "js_dependent": self.js_dependent,
            "js_diff": self.js_diff,
            "custom_extractions": self.custom_extractions,
            # Schema / GEO keys (compatible with extruct / SafeLiveCrawler)
            "json-ld": self.schemas.get("json-ld", []),
            "opengraph": self.schemas.get("opengraph", []),
            "microdata": self.schemas.get("microdata", []),
            "twitter": self.schemas.get("twitter", []),
            "schema_types": self.schemas.get("schema_types", []),
            "json_ld_valid": self.schemas.get("json_ld_valid", True),
            "json_ld_error": self.schemas.get("json_ld_error"),
        }

    def to_live_crawl_result(self) -> LiveCrawlResult:
        """Converts to LiveCrawlResult without breaking existing downstream consumers."""
        res = LiveCrawlResult(
            url=self.url,
            status_code=self.status_code,
            content_type=self.content_type,
            title=self.title,
            meta_description=self.meta_description,
            h1=list(self.h1),
            h2=list(self.h2),
            canonical=self.canonical,
            robots_directive=self.build_robots_directive(),
            internal_links=list(self.internal_links),
            external_links=list(self.external_links),
            redirect_url=self.redirect_url,
            response_time_ms=self.response_time_ms,
            fetch_timestamp=self.fetch_timestamp,
            issues=list(self.issues),
            is_live=True,
            engine_source=self.engine_source,
            structured_data=self.build_structured_data_compat(),
        )
        # Attach optional attributes dynamically for callers that inspect them (e.g. raw_html in WF-04)
        if self.raw_html:
            setattr(res, "raw_html", self.raw_html)
        return res

    def to_dict(self, include_raw_html: bool = False) -> Dict[str, Any]:
        d = asdict(self)
        if not include_raw_html:
            d.pop("raw_html", None)
        return d
