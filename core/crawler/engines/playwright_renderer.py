"""
SerpTect — Selective Playwright JavaScript Rendering Pool
Provides high-speed pooled Chromium rendering for SPA / JS-dependent pages,
SSRF route guarding, selective resource blocking, and Raw HTML vs Rendered DOM diffing.
"""

import asyncio
import glob
import logging
import os
import shutil
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from core.crawler.security import SSRFGuard, SecurityCrawlerError
from core.providers.provenance import DataProvenance

logger = logging.getLogger(__name__)


def find_playwright_chromium() -> Optional[str]:
    """Finds installed Playwright Chromium binary or system Chrome/Chromium executable."""
    cache_dir = Path.home() / ".cache" / "ms-playwright"
    patterns = [
        str(cache_dir / "chromium-*" / "chrome-linux*" / "chrome"),
        str(cache_dir / "chromium_headless_shell-*" / "chrome-headless-shell-linux*" / "chrome-headless-shell"),
    ]
    for pat in patterns:
        matches = sorted(glob.glob(pat), reverse=True)
        for m in matches:
            if os.path.isfile(m) and os.access(m, os.X_OK):
                return m

    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        w = shutil.which(name)
        if w:
            return w
    return None


class PlaywrightRendererPool:
    """
    Pooled Playwright Chromium renderer with:
    - Single browser instance reused across concurrent contexts (Semaphore bounded)
    - Selective asset blocking (images, media, fonts, stylesheets)
    - SSRF request validation via page.route
    - Periodic browser recycling to keep memory flat on large SPA batches
    - Exact Raw HTML vs Rendered DOM SEO diffing using the canonical lxml/parsel extractor
    """

    @classmethod
    def check_health(cls) -> Dict[str, Any]:
        pw_installed = False
        pw_version = None
        try:
            import importlib.metadata as meta

            pw_version = meta.version("playwright")
            pw_installed = True
        except Exception:
            pass

        chromium_path = find_playwright_chromium()
        available = pw_installed and chromium_path is not None
        return {
            "status": "HEALTHY" if available else ("NO_BROWSER" if pw_installed else "NOT_INSTALLED"),
            "installed": pw_installed,
            "version": pw_version,
            "browser_available": chromium_path is not None,
            "browser_path": chromium_path,
            "data_provenance": DataProvenance.FIELD_OBSERVED.value,
        }

    @staticmethod
    def compare_raw_vs_rendered(
        url: str,
        raw_html: str = "",
        rendered_html: str = "",
        base_domain: str = "",
        raw_page: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        Compares static Raw HTML against Playwright Rendered DOM using the exact same
        canonical SEO extractor (excludes SVG titles, resolves <base>, extracts canonical/robots/H1-H6/links/schemas).
        When a pre-extracted `raw_page` (parsed from the full untruncated HTTP response) is provided,
        it is used directly to avoid both re-parsing overhead and false-positive JS diffs on large (>250 KB) pages.
        """
        from core.crawler.engines.scrapy_seo.extractor import extract_page_signals

        if raw_page is None:
            raw_bytes = (raw_html or "").encode("utf-8", errors="replace")
            raw_page, _ = extract_page_signals(url, 200, {"content-type": "text/html"}, raw_bytes, base_domain=base_domain)

        ren_bytes = (rendered_html or "").encode("utf-8", errors="replace")
        ren_page, _ = extract_page_signals(url, 200, {"content-type": "text/html"}, ren_bytes, base_domain=base_domain)

        raw_links = set(raw_page.internal_links + raw_page.external_links)
        ren_links = set(ren_page.internal_links + ren_page.external_links)
        injected_links = sorted(ren_links - raw_links)
        missing_links = sorted(raw_links - ren_links)

        raw_internal = set(raw_page.internal_links)
        ren_internal = set(ren_page.internal_links)
        injected_internal_links = sorted(ren_internal - raw_internal)

        raw_headings = set(raw_page.h1 + raw_page.h2 + raw_page.h3)
        ren_headings = set(ren_page.h1 + ren_page.h2 + ren_page.h3)
        injected_headings = sorted(ren_headings - raw_headings)

        raw_schemas = set(raw_page.schemas.get("schema_types", []))
        ren_schemas = set(ren_page.schemas.get("schema_types", []))
        injected_schemas = sorted(ren_schemas - raw_schemas)

        words_diff = ren_page.word_count - raw_page.word_count
        title_changed = (raw_page.title or "") != (ren_page.title or "")
        canonical_changed = bool(ren_page.canonical) and (raw_page.canonical or "") != (ren_page.canonical or "")
        robots_changed = (raw_page.meta_robots or "") != (ren_page.meta_robots or "")

        js_dependent = False
        issues: List[str] = []

        if len(injected_internal_links) >= 3:
            js_dependent = True
            issues.append(
                f"{len(injected_internal_links)} internal links are injected into the DOM only after JavaScript execution."
            )
        if not raw_page.h1 and ren_page.h1:
            js_dependent = True
            issues.append("H1 tag is missing from initial HTML and is only rendered client-side (CSR).")
        if raw_page.word_count < 50 and ren_page.word_count >= 120:
            js_dependent = True
            issues.append(
                f"Page text content depends on JavaScript (raw words: {raw_page.word_count} -> rendered: {ren_page.word_count})."
            )
        if title_changed and not raw_page.title and ren_page.title:
            js_dependent = True
            issues.append("Page title (<title>) is set solely by JavaScript.")
        if canonical_changed:
            js_dependent = True
            issues.append(
                f"Canonical tag changed after JavaScript rendering: '{raw_page.canonical}' -> '{ren_page.canonical}'"
            )
        if robots_changed and "noindex" in (ren_page.meta_robots or "").lower():
            js_dependent = True
            issues.append("A noindex directive is injected into the DOM after JavaScript execution.")

        return {
            "url": url,
            "raw_title": raw_page.title,
            "rendered_title": ren_page.title,
            "title_changed": title_changed,
            "raw_h1": raw_page.h1,
            "rendered_h1": ren_page.h1,
            "raw_canonical": raw_page.canonical,
            "rendered_canonical": ren_page.canonical,
            "canonical_changed": canonical_changed,
            "raw_robots": raw_page.meta_robots,
            "rendered_robots": ren_page.meta_robots,
            "raw_word_count": raw_page.word_count,
            "rendered_word_count": ren_page.word_count,
            "words_difference": words_diff,
            "raw_links_count": len(raw_links),
            "rendered_links_count": len(ren_links),
            "injected_links_count": len(injected_links),
            "injected_internal_links_count": len(injected_internal_links),
            "injected_internal_links": injected_internal_links[:50],
            "injected_links": injected_links[:50],
            "missing_links_in_rendered": missing_links[:20],
            "injected_headings": injected_headings,
            "injected_schemas": injected_schemas,
            "js_dependent": js_dependent,
            "issues": issues,
            "rendered_page": ren_page,
            "data_provenance": DataProvenance.FIELD_OBSERVED.value,
        }

    @staticmethod
    def _load_origin_robots(origin: str, allow_localhost: bool = False) -> Any:
        """Fetches same-origin robots.txt once and parses it with Protego for Googlebot subresource checks."""
        if not origin:
            return None
        try:
            parsed = urllib.parse.urlparse(origin)
            host = parsed.hostname or ""
            SSRFGuard.validate_domain_safety(host, allow_localhost=allow_localhost)
            SSRFGuard.resolve_and_verify_ip(host, allow_localhost=allow_localhost)
            from protego import Protego

            req = urllib.request.Request(
                f"{parsed.scheme}://{parsed.netloc}/robots.txt",
                headers={"User-Agent": "Googlebot/2.1 (+http://www.google.com/bot.html)"},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    return Protego.parse(resp.read().decode("utf-8", errors="replace"))
        except Exception:
            return None
        return None

    async def render_urls(
        self,
        urls: List[str],
        raw_html_map: Optional[Dict[str, str]] = None,
        base_domain: str = "",
        max_contexts: int = 4,
        page_timeout_ms: int = 15000,
        wait_until: str = "networkidle",
        block_assets: bool = True,
        recycle_every: int = 150,
        allow_localhost: bool = False,
        raw_pages_map: Optional[Dict[str, Any]] = None,
        mobile: bool = False,
        check_robots_resources: bool = True,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Renders a list of URLs using pooled Playwright Chromium contexts.
        Captures JS console errors, uncaught page errors, failed requests, and CSS/JS resources
        blocked by robots.txt for Googlebot. Supports desktop or mobile emulation.
        Returns a mapping `url -> render_result_dict` (including DOM diff if raw_pages_map or raw_html_map provided).
        """
        if not urls:
            return {}

        from playwright.async_api import async_playwright

        raw_html_map = raw_html_map or {}
        raw_pages_map = raw_pages_map or {}
        results: Dict[str, Dict[str, Any]] = {}
        launch_args = ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]

        # Cache parsed robots.txt per origin for subresource blocking diagnostics
        robots_cache: Dict[str, Any] = {}
        if check_robots_resources:
            for u in urls:
                pu = urllib.parse.urlparse(u)
                if pu.scheme in ("http", "https") and pu.netloc:
                    origin = f"{pu.scheme}://{pu.netloc}"
                    if origin not in robots_cache:
                        robots_cache[origin] = self._load_origin_robots(origin, allow_localhost=allow_localhost)

        async with async_playwright() as p:
            # Process in chunks of `recycle_every` to bound Chromium memory growth
            for start_idx in range(0, len(urls), max(1, recycle_every)):
                batch = urls[start_idx : start_idx + max(1, recycle_every)]
                browser = await p.chromium.launch(headless=True, args=launch_args)
                sem = asyncio.Semaphore(max(1, max_contexts))

                async def _render_one(target_url: str) -> None:
                    async with sem:
                        t0 = time.perf_counter()
                        ctx_kwargs: Dict[str, Any] = {"ignore_https_errors": False}
                        if mobile:
                            ctx_kwargs.update({
                                "viewport": {"width": 390, "height": 844},
                                "is_mobile": True,
                                "has_touch": True,
                                "user_agent": (
                                    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
                                    "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
                                ),
                            })
                        ctx = await browser.new_context(**ctx_kwargs)
                        page = await ctx.new_page()

                        console_errors: List[str] = []
                        page_errors: List[str] = []
                        failed_requests: List[Dict[str, str]] = []
                        blocked_by_robots: List[Dict[str, str]] = []
                        blocked_seen: Set[str] = set()
                        aborted_assets: Set[str] = set()

                        parsed_target = urllib.parse.urlparse(target_url)
                        target_origin = (
                            f"{parsed_target.scheme}://{parsed_target.netloc}"
                            if parsed_target.scheme in ("http", "https") and parsed_target.netloc
                            else ""
                        )
                        origin_rp = robots_cache.get(target_origin)

                        def _on_console(msg) -> None:
                            if msg.type != "error" or len(console_errors) >= 25:
                                return
                            txt = (msg.text or "")[:300]
                            loc_url = (msg.location or {}).get("url") if isinstance(msg.location, dict) else ""
                            if loc_url and loc_url in aborted_assets:
                                return
                            if block_assets and "net::ERR_FAILED" in txt and aborted_assets:
                                return
                            console_errors.append(txt)

                        page.on("console", _on_console)
                        page.on(
                            "pageerror",
                            lambda err: page_errors.append(str(err)[:300]) if len(page_errors) < 25 else None,
                        )
                        page.on(
                            "requestfailed",
                            lambda req: failed_requests.append({
                                "url": req.url,
                                "resource_type": req.resource_type,
                                "failure": str(req.failure or ""),
                            })
                            if (req.url not in aborted_assets and len(failed_requests) < 30)
                            else None,
                        )

                        async def _route_handler(route):
                            req = route.request
                            req_url = req.url
                            res_type = req.resource_type
                            if (
                                origin_rp is not None
                                and res_type in ("script", "stylesheet", "xhr", "fetch", "image")
                                and req_url.startswith(target_origin)
                                and req_url not in blocked_seen
                            ):
                                try:
                                    if not origin_rp.can_fetch(req_url, "Googlebot"):
                                        blocked_seen.add(req_url)
                                        blocked_by_robots.append({"url": req_url, "resource_type": res_type})
                                except Exception:
                                    pass

                            if block_assets and res_type in ("image", "media", "font", "stylesheet"):
                                aborted_assets.add(req_url)
                                await route.abort()
                                return
                            parsed_r = urllib.parse.urlparse(req_url)
                            if parsed_r.scheme in ("http", "https"):
                                host = parsed_r.hostname or ""
                                try:
                                    SSRFGuard.validate_domain_safety(host, allow_localhost=allow_localhost)
                                    SSRFGuard.resolve_and_verify_ip(host, allow_localhost=allow_localhost)
                                except SecurityCrawlerError:
                                    aborted_assets.add(req_url)
                                    await route.abort()
                                    return
                            await route.continue_()

                        await page.route("**/*", _route_handler)

                        try:
                            # Upfront SSRF check for the target URL itself
                            if parsed_target.scheme in ("http", "https"):
                                t_host = parsed_target.hostname or ""
                                SSRFGuard.validate_domain_safety(t_host, allow_localhost=allow_localhost)
                                SSRFGuard.resolve_and_verify_ip(t_host, allow_localhost=allow_localhost)

                            resp = None
                            try:
                                resp = await page.goto(target_url, wait_until=wait_until, timeout=page_timeout_ms)
                            except Exception:
                                # Fallback to `load` if `networkidle` timed out (e.g. long-polling analytics)
                                if wait_until == "networkidle":
                                    resp = await page.goto(target_url, wait_until="load", timeout=page_timeout_ms)
                                else:
                                    raise

                            # Allow brief hydration settle
                            try:
                                await page.wait_for_timeout(150)
                            except Exception:
                                pass

                            rendered_html = await page.content()
                            status_code = resp.status if resp else 200
                            elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

                            diff_data = None
                            raw_page = raw_pages_map.get(target_url)
                            raw_html = raw_html_map.get(target_url)
                            if raw_page is not None or raw_html is not None:
                                diff_data = self.compare_raw_vs_rendered(
                                    target_url,
                                    raw_html=raw_html or "",
                                    rendered_html=rendered_html,
                                    base_domain=base_domain,
                                    raw_page=raw_page,
                                )
                            else:
                                from core.crawler.engines.scrapy_seo.extractor import extract_page_signals

                                ren_page, _ = extract_page_signals(
                                    target_url,
                                    status_code,
                                    {"content-type": "text/html"},
                                    rendered_html.encode("utf-8", errors="replace"),
                                    base_domain=base_domain,
                                )
                                diff_data = {"rendered_page": ren_page, "js_dependent": False, "issues": []}

                            # Attach runtime diagnostics (console errors, blocked resources, device)
                            diff_data["console_errors"] = console_errors
                            diff_data["page_errors"] = page_errors
                            diff_data["failed_requests"] = failed_requests
                            diff_data["blocked_by_robots_resources"] = blocked_by_robots
                            diff_data["emulated_device"] = "mobile" if mobile else "desktop"

                            results[target_url] = {
                                "success": True,
                                "url": target_url,
                                "status_code": status_code,
                                "rendered_html": rendered_html,
                                "elapsed_ms": elapsed_ms,
                                "emulated_device": "mobile" if mobile else "desktop",
                                "console_errors": console_errors,
                                "page_errors": page_errors,
                                "failed_requests": failed_requests,
                                "blocked_by_robots_resources": blocked_by_robots,
                                "diff": diff_data,
                                "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                            }
                        except Exception as exc:
                            results[target_url] = {
                                "success": False,
                                "url": target_url,
                                "status_code": 0,
                                "rendered_html": "",
                                "error": str(exc),
                                "diff": None,
                                "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                            }
                        finally:
                            try:
                                await ctx.close()
                            except Exception:
                                pass

                await asyncio.gather(*(_render_one(u) for u in batch))
                try:
                    await browser.close()
                except Exception:
                    pass

        return results

    def render_urls_sync(
        self,
        urls: List[str],
        raw_html_map: Optional[Dict[str, str]] = None,
        base_domain: str = "",
        max_contexts: int = 4,
        page_timeout_ms: int = 15000,
        wait_until: str = "networkidle",
        block_assets: bool = True,
        recycle_every: int = 150,
        allow_localhost: bool = False,
        raw_pages_map: Optional[Dict[str, Any]] = None,
        mobile: bool = False,
        check_robots_resources: bool = True,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Thread-safe synchronous wrapper. Works even when invoked inside an active
        FastAPI or pytest-asyncio event loop.
        """
        coro_kwargs = dict(
            urls=urls,
            raw_html_map=raw_html_map,
            base_domain=base_domain,
            max_contexts=max_contexts,
            page_timeout_ms=page_timeout_ms,
            wait_until=wait_until,
            block_assets=block_assets,
            recycle_every=recycle_every,
            allow_localhost=allow_localhost,
            raw_pages_map=raw_pages_map,
            mobile=mobile,
            check_robots_resources=check_robots_resources,
        )
        try:
            asyncio.get_running_loop()
            in_loop = True
        except RuntimeError:
            in_loop = False

        if not in_loop:
            return asyncio.run(self.render_urls(**coro_kwargs))

        holder: Dict[str, Any] = {}

        def _worker():
            try:
                holder["res"] = asyncio.run(self.render_urls(**coro_kwargs))
            except Exception as exc:
                holder["err"] = exc

        t = threading.Thread(target=_worker, daemon=True)
        t.start()
        t.join()
        if "err" in holder:
            raise holder["err"]
        return holder.get("res", {})
