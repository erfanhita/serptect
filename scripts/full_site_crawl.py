#!/usr/bin/env python3
"""
SerpTect — Unified Full-Site SEO Audit CLI
Runs the full 5-layer crawl pipeline (Scrapy + Playwright + SiteOne HTTP + lychee Outbound + Local Lighthouse CWV + GSC)
and writes structured deck-ready JSON, Executive Markdown, and multi-tab XLSX outputs.
"""

import argparse
import json
import os
import sys
from pathlib import Path

SERPTECT_ROOT = Path(__file__).resolve().parents[1]
if str(SERPTECT_ROOT) not in sys.path:
    sys.path.insert(0, str(SERPTECT_ROOT))

from core.crawler.full_site_audit_pipeline import FullSiteAuditPipeline


def main() -> int:
    parser = argparse.ArgumentParser(description="SerpTect Unified Full-Site Technical SEO Audit Runner")
    parser.add_argument("--url", required=True, help="Target website URL (e.g. https://example.com/)")
    parser.add_argument("--out", required=True, help="Output directory for JSON, Markdown, and XLSX reports")
    parser.add_argument("--workspace", default="", help="SEO Factory workspace root (for TOOLS/ and GSC credentials)")
    parser.add_argument("--max-urls", type=int, default=500, help="Maximum HTML URLs for Scrapy backbone (0=unlimited)")
    parser.add_argument("--max-depth", type=int, default=0, help="Maximum crawl depth (0=unlimited)")
    parser.add_argument("--js-render", choices=["sample", "auto", "always", "off"], default="sample")
    parser.add_argument("--js-sample-limit", type=int, default=6, help="Representative template URLs for Playwright")
    parser.add_argument("--desktop", action="store_true", help="Emulate desktop instead of mobile-first in Playwright")
    parser.add_argument("--no-siteone", action="store_true", help="Skip SiteOne HTTP asset & infrastructure pass")
    parser.add_argument("--siteone-max-urls", type=int, default=0, help="Override SiteOne max resource cap")
    parser.add_argument("--no-outbound", action="store_true", help="Skip lychee/httpx outbound external link check")
    parser.add_argument("--outbound-max-urls", type=int, default=250, help="Max unique external URLs to verify")
    parser.add_argument("--no-geo", action="store_true", help="Skip GEO (AI bots & llms.txt) audit")
    parser.add_argument("--no-cwv", action="store_true", help="Skip local Lighthouse Core Web Vitals pass")
    parser.add_argument("--cwv-max-urls", type=int, default=5, help="Max template URLs for local Lighthouse CWV")
    parser.add_argument("--gsc-property", default="", help="Optional GSC property (e.g. sc-domain:example.com)")
    parser.add_argument("--gsc-credentials", default="", help="Optional path to GSC service account JSON")
    parser.add_argument("--gsc-days", type=int, default=28, help="Lookback window for GSC traffic overlay")
    parser.add_argument("--ignore-robots", action="store_true", help="Ignore robots.txt during crawl")
    parser.add_argument("--allow-localhost", action="store_true", help="Allow localhost/127.0.0.1 targets")

    args = parser.parse_args()

    env_home = os.environ.get("SERPTECT_HOME")
    ws_root = Path(args.workspace).resolve() if args.workspace else (Path(env_home).resolve() if env_home else SERPTECT_ROOT)
    gsc_creds = Path(args.gsc_credentials).resolve() if args.gsc_credentials else None
    if not gsc_creds and args.gsc_property:
        cand = ws_root / "data" / "gsc_credentials.json"
        if cand.exists():
            gsc_creds = cand

    pipeline = FullSiteAuditPipeline(workspace_root=ws_root)
    res = pipeline.run(
        url=args.url,
        max_urls=args.max_urls,
        max_depth=args.max_depth,
        js_render=args.js_render,
        js_sample_limit=args.js_sample_limit,
        js_mobile=not args.desktop,
        run_siteone_assets=not args.no_siteone,
        siteone_max_urls=args.siteone_max_urls or None,
        check_outbound_links=not args.no_outbound,
        outbound_max_urls=args.outbound_max_urls,
        run_geo_audit=not args.no_geo,
        run_cwv=not args.no_cwv,
        cwv_max_urls=args.cwv_max_urls,
        gsc_property=args.gsc_property or None,
        gsc_credentials_path=gsc_creds,
        gsc_days=args.gsc_days,
        respect_robots_txt=not args.ignore_robots,
        allow_localhost=args.allow_localhost,
        output_dir=Path(args.out).resolve(),
    )

    if not res.success:
        print(json.dumps({"success": False, "error": res.error_message}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    summary_out = {
        "success": True,
        "target_url": res.target_url,
        "execution_time_sec": res.execution_time_sec,
        "engines_used": res.report["meta"]["engines_used"],
        "timings": res.report["meta"]["timings"],
        "executive_kpis": res.report["executive_kpis"],
        "outputs": {
            "json": res.json_path,
            "markdown": res.markdown_path,
            "xlsx": res.xlsx_path,
        },
    }
    print(json.dumps(summary_out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
