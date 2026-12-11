"""
SerpTect — Isolated Subprocess Runner for ScrapySeoEngine
Executes CrawlerProcess in its own process to avoid Twisted/FastAPI asyncio reactor conflicts.
"""

import argparse
import json
import os
import signal
import sys
from pathlib import Path
from typing import Any, Dict

from scrapy.crawler import CrawlerProcess

from core.crawler.engines.scrapy_seo.spider import SerpTectSpider


def run_from_config(config_path: Path) -> int:
    cfg: Dict[str, Any] = json.loads(config_path.read_text(encoding="utf-8"))

    concurrency = int(cfg.get("concurrency", 16))
    download_delay = float(cfg.get("download_delay", 0.0))
    respect_robots = bool(cfg.get("respect_robots_txt", True))
    max_urls = int(cfg.get("max_urls", 50))
    allow_localhost = bool(cfg.get("allow_localhost", False))
    job_dir = cfg.get("job_dir")
    cancel_file = cfg.get("cancel_file")

    # Cooperative SIGTERM -> create cancel_file so Scrapy flushes and exits cleanly
    def _handle_sigterm(signum, frame):
        if cancel_file:
            try:
                Path(cancel_file).write_text("sigterm", encoding="utf-8")
            except Exception:
                pass

    signal.signal(signal.SIGTERM, _handle_sigterm)

    settings: Dict[str, Any] = {
        "BOT_NAME": "serptect",
        "USER_AGENT": cfg.get("user_agent") or "SerpTect-Auditor/3.0 (+https://serptect.internal)",
        "ROBOTSTXT_OBEY": respect_robots,
        "ROBOTSTXT_PARSER": "scrapy.robotstxt.ProtegoRobotParser",
        "HTTPERROR_ALLOW_ALL": True,
        "REDIRECT_ENABLED": False,
        "CONCURRENT_REQUESTS": concurrency,
        "CONCURRENT_REQUESTS_PER_DOMAIN": concurrency,
        "DOWNLOAD_DELAY": download_delay,
        "DOWNLOAD_TIMEOUT": float(cfg.get("request_timeout", 15.0)),
        "DOWNLOAD_MAXSIZE": int(cfg.get("download_maxsize", 5 * 1024 * 1024)),
        "DOWNLOAD_WARNSIZE": int(cfg.get("download_warnsize", 2 * 1024 * 1024)),
        "RETRY_ENABLED": True,
        "RETRY_TIMES": int(cfg.get("retry_times", 2)),
        "RETRY_HTTP_CODES": [429, 500, 502, 503, 504, 522, 524],
        "AUTOTHROTTLE_ENABLED": bool(cfg.get("autothrottle", download_delay > 0)),
        "AUTOTHROTTLE_START_DELAY": max(0.05, download_delay) if download_delay > 0 else 0.05,
        "AUTOTHROTTLE_MAX_DELAY": 5.0,
        "AUTOTHROTTLE_TARGET_CONCURRENCY": float(max(1, concurrency)),
        "LOG_LEVEL": cfg.get("log_level", "ERROR"),
        "TELNETCONSOLE_ENABLED": False,
        "ALLOW_LOCALHOST": allow_localhost,
        "SEO_NDJSON_OUTPUT": cfg["output_ndjson"],
        "DOWNLOADER_MIDDLEWARES": {
            "core.crawler.engines.scrapy_seo.spider.SSRFDownloaderMiddleware": 50,
            "scrapy.downloadermiddlewares.robotstxt.RobotsTxtMiddleware": None,
            "core.crawler.engines.scrapy_seo.spider.RecordingRobotsTxtMiddleware": 100,
        },
        "ITEM_PIPELINES": {
            "core.crawler.engines.scrapy_seo.spider.NdjsonStreamingPipeline": 300,
        },
    }

    if max_urls > 0:
        # Leave small headroom so synthetic/sitemap records aren't abruptly cut mid-flight; spider itself enforces max_urls
        settings["CLOSESPIDER_PAGECOUNT"] = max_urls + 15

    if job_dir:
        Path(job_dir).mkdir(parents=True, exist_ok=True)
        settings["JOBDIR"] = str(job_dir)

    process = CrawlerProcess(settings=settings)
    process.crawl(
        SerpTectSpider,
        start_url=cfg["start_url"],
        seed_urls=cfg.get("seed_urls") or [],
        max_urls=max_urls,
        max_depth=int(cfg.get("max_depth", 0)),
        respect_robots_txt=respect_robots,
        custom_extractors=cfg.get("custom_extractors") or {},
        cancel_file=cancel_file,
        stats_output=cfg.get("stats_output"),
        js_render=cfg.get("js_render", "auto"),
        existing_output_ndjson=cfg.get("output_ndjson"),
        resume=bool(cfg.get("resume", False)),
    )
    process.start()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="SerpTect Scrapy Runner")
    parser.add_argument("--config", required=True, help="Path to JSON crawl config")
    args = parser.parse_args()
    return run_from_config(Path(args.config))


if __name__ == "__main__":
    sys.exit(main())
