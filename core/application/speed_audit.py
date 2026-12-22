"""
SerpTect — SSRF-Guarded Page Speed & Core Web Vitals Readiness Audit
Provides zero-API-key deterministic HTTP timing, payload weight, compression,
render-blocking script, and CLS image-dimension diagnostics, plus optional
Google PageSpeed Insights API enrichment when PAGESPEED_API_KEY is configured.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup

from core.crawler.security import SSRFGuard, SecurityCrawlerError
from core.providers.provenance import DataProvenance

USER_AGENT = "SerpTect-SpeedAudit/1.1 (+https://github.com/erfanhita/serptect)"


def run_speed_audit(
    url: str,
    timeout: float = 15.0,
    allow_localhost: bool = False,
    strategy: str = "mobile",
) -> Dict[str, Any]:
    """Measures HTTP TTFB, transfer size, compression, caching, and CWV DOM hazards."""
    target = (url or "").strip()
    if not target.startswith(("http://", "https://")):
        target = "https://" + target
    parsed = urllib.parse.urlparse(target)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise SecurityCrawlerError(f"Invalid URL: {url}")

    SSRFGuard.validate_domain_safety(parsed.hostname, allow_localhost=allow_localhost)
    SSRFGuard.resolve_and_verify_ip(parsed.hostname, allow_localhost=allow_localhost)

    req = urllib.request.Request(
        target,
        headers={
            "User-Agent": USER_AGENT,
            "Accept-Encoding": "gzip, deflate",
            "Accept": "text/html,*/*;q=0.8",
        },
    )

    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        ttfb_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        raw = resp.read(3_000_000)
        total_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        headers = {k.lower(): v for k, v in resp.headers.items()}
        final_url = resp.geturl()
        status_code = resp.status

    encoding = headers.get("content-encoding", "").lower()
    cache_control = headers.get("cache-control", "")
    html_bytes = len(raw)
    html_kb = round(html_bytes / 1024.0, 1)

    html_text = raw.decode("utf-8", errors="replace")
    soup = BeautifulSoup(html_text, "html.parser")
    head = soup.head

    render_blocking_scripts = 0
    if head:
        for sc in head.find_all("script", src=True):
            if not sc.has_attr("defer") and not sc.has_attr("async") and sc.get("type") != "module":
                render_blocking_scripts += 1

    stylesheets = len(soup.find_all("link", rel=lambda v: v and "stylesheet" in (v if isinstance(v, list) else [v])))
    imgs = soup.find_all("img")
    missing_dims = sum(1 for im in imgs if not im.get("width") or not im.get("height"))
    lazy_imgs = sum(1 for im in imgs if (im.get("loading") or "").lower() == "lazy")

    issues: List[Dict[str, str]] = []
    score = 100
    if ttfb_ms > 800:
        score -= 20
        issues.append({"severity": "HIGH", "code": "SLOW_TTFB", "message": f"TTFB is {ttfb_ms} ms (recommended <= 800 ms)."})
    elif ttfb_ms > 400:
        score -= 8
        issues.append({"severity": "MEDIUM", "code": "MODERATE_TTFB", "message": f"TTFB is {ttfb_ms} ms (ideal <= 400 ms)."})
    if html_kb > 250:
        score -= 12
        issues.append({"severity": "MEDIUM", "code": "HEAVY_HTML", "message": f"HTML document is {html_kb} KB (aim for <= 250 KB)."})
    if render_blocking_scripts > 0:
        score -= min(20, render_blocking_scripts * 5)
        issues.append({"severity": "HIGH", "code": "RENDER_BLOCKING_JS", "message": f"{render_blocking_scripts} render-blocking <script> tag(s) in <head>."})
    if missing_dims > 0:
        score -= min(15, missing_dims * 3)
        issues.append({"severity": "MEDIUM", "code": "CLS_IMAGE_DIMENSIONS", "message": f"{missing_dims}/{len(imgs)} image(s) missing width/height (CLS risk)."})
    if not encoding and html_kb > 5:
        score -= 10
        issues.append({"severity": "MEDIUM", "code": "NO_COMPRESSION_HEADER", "message": "Response lacks gzip/br Content-Encoding header."})
    if not cache_control:
        score -= 5
        issues.append({"severity": "LOW", "code": "MISSING_CACHE_CONTROL", "message": "No Cache-Control header detected."})

    psi_data: Optional[Dict[str, Any]] = None
    psi_key = os.environ.get("PAGESPEED_API_KEY", "").strip()
    if psi_key and not allow_localhost:
        try:
            q = urllib.parse.urlencode({"url": final_url, "strategy": strategy, "key": psi_key})
            psi_url = f"https://www.googleapis.com/pagespeedonline/v5/runPagespeed?{q}"
            with urllib.request.urlopen(psi_url, timeout=30.0) as pr:
                payload = json.loads(pr.read().decode("utf-8", errors="replace"))
            lhr = payload.get("lighthouseResult", {})
            audits = lhr.get("audits", {})
            psi_data = {
                "performance_score": int(round((lhr.get("categories", {}).get("performance", {}).get("score") or 0) * 100)),
                "lcp": audits.get("largest-contentful-paint", {}).get("displayValue"),
                "cls": audits.get("cumulative-layout-shift", {}).get("displayValue"),
                "inp": audits.get("interaction-to-next-paint", {}).get("displayValue")
                or audits.get("total-blocking-time", {}).get("displayValue"),
            }
        except Exception:
            psi_data = None

    return {
        "status": "SUCCESS",
        "url": final_url,
        "http_status": status_code,
        "readiness_score": max(0, score),
        "data_provenance": DataProvenance.FIELD_OBSERVED.value,
        "metrics": {
            "ttfb_ms": ttfb_ms,
            "total_download_ms": total_ms,
            "html_kb": html_kb,
            "content_encoding": encoding or "none",
            "cache_control": cache_control or "none",
            "render_blocking_scripts": render_blocking_scripts,
            "stylesheets_count": stylesheets,
            "images_total": len(imgs),
            "images_missing_dimensions": missing_dims,
            "images_lazy_loaded": lazy_imgs,
        },
        "pagespeed_insights": psi_data,
        "issues": issues,
    }
