"""
SerpTect — Crawl4AI Adapter & SPA DOM Diffing Engine
Provides headless browser rendering via crawl4ai to compare Raw HTML vs Rendered DOM,
detect client-side JavaScript rendering issues, SPA links, and hydrated headings.
"""

import asyncio
import logging
import re
from typing import Dict, Any, List, Optional, Set
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from core.providers.provenance import DataProvenance

logger = logging.getLogger(__name__)


class Crawl4AiAdapter:
    """
    Adapter for crawl4ai / Playwright headless crawling.
    Analyzes differences between initial raw HTTP response and client-rendered DOM.
    """

    def __init__(self, headless: bool = True, timeout: int = 15):
        self.headless = headless
        self.timeout = timeout

    @staticmethod
    def extract_page_elements(html: str, base_url: str = "") -> Dict[str, Any]:
        """Extracts links, headings, and clean text word count from HTML string."""
        if not html:
            return {"links": set(), "h1": [], "h2": [], "h3": [], "word_count": 0, "text": ""}

        soup = BeautifulSoup(html, "html.parser")

        # Links
        links: Set[str] = set()
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if href and not href.startswith(("javascript:", "mailto:", "tel:", "#")):
                if base_url:
                    href = urljoin(base_url, href)
                links.add(href)

        # Headings
        h1 = [h.get_text(strip=True) for h in soup.find_all("h1") if h.get_text(strip=True)]
        h2 = [h.get_text(strip=True) for h in soup.find_all("h2") if h.get_text(strip=True)]
        h3 = [h.get_text(strip=True) for h in soup.find_all("h3") if h.get_text(strip=True)]

        # Text and word count
        # Strip script and style tags
        for script_or_style in soup(["script", "style", "noscript"]):
            script_or_style.decompose()

        text = soup.get_text(separator=" ", strip=True)
        words = [w for w in re.split(r"\s+", text) if w]

        return {
            "links": links,
            "h1": h1,
            "h2": h2,
            "h3": h3,
            "word_count": len(words),
            "text": text[:1000],
        }

    @classmethod
    def compare_raw_vs_rendered(
        cls,
        url: str,
        raw_html: str,
        rendered_html: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Compares static raw HTML with client-rendered DOM.
        Detects JavaScript-dependent links, client-hydrated headings, and content expansion.
        """
        raw_elements = cls.extract_page_elements(raw_html, base_url=url)

        if not rendered_html:
            # If no rendered HTML provided, assume raw is identical or unrendered
            rendered_elements = raw_elements
        else:
            rendered_elements = cls.extract_page_elements(rendered_html, base_url=url)

        injected_links = sorted(list(rendered_elements["links"] - raw_elements["links"]))
        missing_links_in_rendered = sorted(list(raw_elements["links"] - rendered_elements["links"]))

        raw_headings_all = set(raw_elements["h1"] + raw_elements["h2"] + raw_elements["h3"])
        rendered_headings_all = set(
            rendered_elements["h1"] + rendered_elements["h2"] + rendered_elements["h3"]
        )
        injected_headings = sorted(list(rendered_headings_all - raw_headings_all))

        raw_words = raw_elements["word_count"]
        rendered_words = rendered_elements["word_count"]
        words_difference = rendered_words - raw_words

        # JavaScript dependency indicators:
        # 1. More than 3 new links injected only via JS
        # 2. Main H1 missing in raw HTML but present in rendered DOM
        # 3. Word count expands by > 50% through JavaScript
        js_dependent = False
        issues = []

        if len(injected_links) >= 3:
            js_dependent = True
            issues.append(
                f"{len(injected_links)} internal links are injected into the DOM only after JavaScript execution (risk of missed discovery by non-JS crawlers)."
            )

        if not raw_elements["h1"] and rendered_elements["h1"]:
            js_dependent = True
            issues.append("The H1 tag is missing from raw HTML and is rendered solely via Client-Side Rendering (CSR).")

        if raw_words < 50 and rendered_words >= 150:
            js_dependent = True
            issues.append("Primary page text content depends on JavaScript (SPA / Client-Side Hydration).")

        return {
            "url": url,
            "raw_word_count": raw_words,
            "rendered_word_count": rendered_words,
            "words_difference": words_difference,
            "raw_links_count": len(raw_elements["links"]),
            "rendered_links_count": len(rendered_elements["links"]),
            "injected_links_count": len(injected_links),
            "injected_links": injected_links[:20],  # capped for reporting
            "missing_links_in_rendered": missing_links_in_rendered[:10],
            "injected_headings": injected_headings,
            "raw_h1": raw_elements["h1"],
            "rendered_h1": rendered_elements["h1"],
            "js_dependent": js_dependent,
            "issues": issues,
            "data_provenance": DataProvenance.FIELD_OBSERVED.value,
        }

    async def async_crawl_page(self, url: str) -> Dict[str, Any]:
        """
        Executes a live browser render of the page using crawl4ai.
        Falls back safely if Playwright/browser is unavailable.
        """
        try:
            from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

            b_config = BrowserConfig(headless=self.headless, verbose=False)
            r_config = CrawlerRunConfig(page_timeout=self.timeout * 1000)

            async with AsyncWebCrawler(config=b_config) as crawler:
                result = await crawler.arun(url=url, config=r_config)
                if result and result.success:
                    return {
                        "success": True,
                        "url": url,
                        "status_code": result.status_code or 200,
                        "rendered_html": result.html or "",
                        "markdown": result.markdown.raw_markdown if result.markdown else "",
                        "error": None,
                        "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                    }
                else:
                    return {
                        "success": False,
                        "url": url,
                        "status_code": getattr(result, "status_code", 0) or 500,
                        "rendered_html": "",
                        "markdown": "",
                        "error": getattr(result, "error_message", "Unknown crawl4ai error"),
                        "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                    }
        except Exception as e:
            logger.warning("Crawl4ai headless execution skipped or failed for %s: %s", url, e)
            return {
                "success": False,
                "url": url,
                "status_code": 0,
                "rendered_html": "",
                "markdown": "",
                "error": str(e),
                "data_provenance": DataProvenance.FIELD_OBSERVED.value,
            }

    def crawl_page(self, url: str) -> Dict[str, Any]:
        """Synchronous wrapper for async_crawl_page."""
        try:
            return asyncio.run(self.async_crawl_page(url))
        except Exception as e:
            return {
                "success": False,
                "url": url,
                "status_code": 0,
                "rendered_html": "",
                "markdown": "",
                "error": str(e),
                "data_provenance": DataProvenance.FIELD_OBSERVED.value,
            }

