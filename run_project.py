#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SerpTect — Master Project Runner & Scaffolding Tool
Provides automated setup, scaffolding, and workflow execution for client SEO projects.
"""

import argparse
import csv
import json
import os
import shutil
import sys
from pathlib import Path

# Force UTF-8 for console output on Windows
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

# Ensure engine root is in sys.path and resolve active client workspace cleanly
ENGINE_ROOT = Path(__file__).resolve().parent
if str(ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ENGINE_ROOT))
WORKSPACE_ROOT = Path(
    os.environ.get("SERPTECT_HOME")
    or os.environ.get("SEO_FACTORY_HOME")
    or ENGINE_ROOT
).resolve()

from core.pipeline import SEOPipeline
from core.crawler.fixtures import MOCK_HTML_PAGES


# Synthetic Mock HTML Pages for seo_demo_001
DEMO_001_MOCK_PAGES = {
    "https://demo-store.example.com/": {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "title": "DemoTech Store | Laptops, Monitors & Digital Accessories",
        "h1": ["DemoTech Online Electronics Store"],
        "h2": ["Pro Gaming Laptops", "Creator & Office Monitors", "Mechanical Keyboards & Gear"],
        "canonical": "https://demo-store.example.com/",
        "robots_directive": "index, follow",
        "internal_links": [
            "https://demo-store.example.com/products/gaming-laptops",
            "https://demo-store.example.com/products/pro-gaming-laptop-g16",
            "https://demo-store.example.com/blog/best-gaming-laptops-guide"
        ]
    },
    "https://demo-store.example.com/products/gaming-laptops": {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "title": "Buy Gaming Laptops | Best Prices & Warranty | DemoTech",
        "h1": ["Gaming Laptops Catalog"],
        "h2": ["Flagship RTX Gaming Laptops", "Budget Gaming Laptops"],
        "canonical": "https://demo-store.example.com/products/gaming-laptops",
        "robots_directive": "index, follow",
        "internal_links": [
            "https://demo-store.example.com/",
            "https://demo-store.example.com/products/pro-gaming-laptop-g16",
            "https://demo-store.example.com/products/gaming-laptops?filter=in_stock"
        ]
    },
    "https://demo-store.example.com/products/pro-gaming-laptop-g16": {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "title": "Pro Gaming Laptop G16 2026 | Specs & Pricing | DemoTech",
        "h1": ["Pro Gaming Laptop G16 (16-inch / RTX 4080)"],
        "h2": ["Technical Specs & Benchmarks", "Cooling Architecture", "Manufacturer Warranty"],
        "canonical": "https://demo-store.example.com/products/pro-gaming-laptop-g16",
        "robots_directive": "index, follow",
        "internal_links": [
            "https://demo-store.example.com/products/gaming-laptops"
        ]
    },
    "https://demo-store.example.com/products/studio-display-5k": {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "title": "Studio 5K Creator Monitor 27-inch | Price & Specs",
        "h1": ["27-inch 5K Studio Creator Monitor"],
        "h2": ["99% DCI-P3 Color Accuracy", "Hardware Calibration"],
        "canonical": "https://demo-store.example.com/products/studio-display-5k",
        "robots_directive": "index, follow",
        "internal_links": [
            "https://demo-store.example.com/"
        ]
    },
    "https://demo-store.example.com/blog/best-gaming-laptops-guide": {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "title": "Complete Guide to Buying the Best Gaming Laptop in 2026",
        "h1": ["How to Choose the Right Gaming Laptop"],
        "h2": ["GPU Tier Comparison", "Display Refresh Rates", "Budget & Performance Ratio"],
        "canonical": "https://demo-store.example.com/blog/best-gaming-laptops-guide",
        "robots_directive": "index, follow",
        "internal_links": [
            "https://demo-store.example.com/products/gaming-laptops"
        ]
    },
    "https://demo-store.example.com/products/gaming-laptops?filter=in_stock": {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "title": "Buy Gaming Laptops - In Stock Filter",
        "h1": ["Ready-to-Ship Gaming Laptops"],
        "h2": [],
        "canonical": "https://demo-store.example.com/products/gaming-laptops?filter=in_stock",
        "robots_directive": "index, follow",
        "internal_links": [
            "https://demo-store.example.com/products/gaming-laptops"
        ]
    },
    "https://demo-store.example.com/old-laptop-model-2022": {
        "status_code": 404,
        "content_type": "text/html; charset=utf-8",
        "title": "Page Not Found - 404 Error",
        "h1": ["404 - Page Not Found"],
        "h2": [],
        "canonical": "",
        "robots_directive": "noindex, nofollow",
        "internal_links": []
    },
    "https://demo-store.example.com/discontinued-accessories": {
        "status_code": 301,
        "redirect_url": "https://demo-store.example.com/products/gaming-laptops",
        "content_type": "text/html",
        "title": "301 Moved Permanently",
        "h1": [],
        "h2": [],
        "canonical": "",
        "robots_directive": "",
        "internal_links": []
    }
}

DEMO_SITEMAP_XML = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://demo-store.example.com/</loc>
    <lastmod>2026-10-28</lastmod>
    <changefreq>daily</changefreq>
    <priority>1.0</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/products/gaming-laptops</loc>
    <lastmod>2026-10-28</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.9</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/products/pro-gaming-laptop-g16</loc>
    <lastmod>2026-10-25</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/products/studio-display-5k</loc>
    <lastmod>2026-10-22</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/blog/best-gaming-laptops-guide</loc>
    <lastmod>2026-10-20</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/products/gaming-laptops?filter=in_stock</loc>
    <lastmod>2026-10-28</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.5</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/old-laptop-model-2022</loc>
    <lastmod>2022-04-10</lastmod>
    <changefreq>yearly</changefreq>
    <priority>0.1</priority>
  </url>
  <url>
    <loc>https://demo-store.example.com/discontinued-accessories</loc>
    <lastmod>2024-01-15</lastmod>
    <changefreq>yearly</changefreq>
    <priority>0.3</priority>
  </url>
</urlset>
"""

DEMO_KEYWORDS_CSV = """keyword,search_volume,cpc_usd,competition_index,data_provenance
buy gaming laptop,4500,0.85,0.72,THIRD_PARTY_ESTIMATE
pro gaming laptop g16 price,3200,0.75,0.68,THIRD_PARTY_ESTIMATE
best gaming laptops 2026,5400,0.40,0.55,THIRD_PARTY_ESTIMATE
5k creator monitor buying guide,1800,0.30,0.45,THIRD_PARTY_ESTIMATE
studio display 5k price,2100,0.65,0.60,THIRD_PARTY_ESTIMATE
buy mechanical gaming keyboard,3800,0.50,0.58,THIRD_PARTY_ESTIMATE
budget mechanical keyboards,1900,0.35,0.42,THIRD_PARTY_ESTIMATE
demotech store login,850,0.10,0.15,THIRD_PARTY_ESTIMATE
demotech official website,600,0.05,0.10,THIRD_PARTY_ESTIMATE
"""

DEMO_BRIEF_YAML = """# SerpTect — Project Brief
# Isolated Demonstration Client (tenants/seo_demo_001/project_brief.yaml)

project_id: "prj_demo_001"
client_slug: "seo_demo_001"
created_at: "2026-10-29"

business_profile:
  brand_name_fa: "DemoTech Store"
  brand_name_en: "DemoTech"
  primary_domain: "https://demo-store.example.com"
  business_models:
    - "ecommerce"
  target_countries:
    - "US"
  target_languages:
    - "en"
  priority_products_or_services:
    - name: "Pro Gaming Laptop G16"
      target_url: "https://demo-store.example.com/products/pro-gaming-laptop-g16"
      margin_tier: "HIGH"
    - name: "Studio 5K Creator Monitor"
      target_url: "https://demo-store.example.com/products/studio-display-5k"
      margin_tier: "MEDIUM"
    - name: "Mechanical Gaming Keyboards"
      target_url: "https://demo-store.example.com/products/mechanical-keyboards"
      margin_tier: "MEDIUM"
  direct_competitors:
    - "https://competitor-a.example.com"
    - "https://competitor-b.example.com"

technical_context:
  cms_or_framework: "WooCommerce / WordPress"
  staging_url: "https://staging.demo-store.example.com"
  sitemap_url: "https://demo-store.example.com/sitemap.xml"
  has_gsc_readonly_access: false
  has_ga4_readonly_access: false
  has_server_logs: false

governance_and_limits:
  max_crawl_urls: 50
  max_serp_api_queries: 50
  max_run_cost_usd: 5.00
  require_human_approval_at:
    - "WF-01_ONBOARDING_COMPLETE"
    - "WF-18_FINAL_CLIENT_REPORT"
"""


def setup_demo_tenant(slug: str = "seo_demo_001") -> Path:
    """Sets up the demonstration tenant workspace with synthetic fixtures."""
    tenant_dir = WORKSPACE_ROOT / "tenants" / slug
    data_dir = tenant_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    # 1. Write Project Brief
    brief_file = tenant_dir / "project_brief.yaml"
    brief_file.write_text(DEMO_BRIEF_YAML, encoding="utf-8")

    # 2. Write Sitemap XML
    sitemap_file = data_dir / "sitemap_sample.xml"
    sitemap_file.write_text(DEMO_SITEMAP_XML, encoding="utf-8")

    # 3. Write Keywords CSV
    keywords_file = data_dir / "keywords_seed.csv"
    keywords_file.write_text(DEMO_KEYWORDS_CSV, encoding="utf-8")

    # 4. Inject synthetic mock pages into crawler fixtures in memory
    MOCK_HTML_PAGES.update(DEMO_001_MOCK_PAGES)

    # 5. Register demo tenant in local SQLite DB so it appears immediately in the Web UI
    try:
        from core.db import init_database
        from core.db.connection import _is_test_environment
        from core.db.repository import TenantRepository, ProjectRepository
        if not _is_test_environment():
            init_database(WORKSPACE_ROOT)
            TenantRepository(workspace_root=WORKSPACE_ROOT).create(
                slug=slug,
                brand_name_fa="DemoTech Store",
                primary_domain="https://demo-store.example.com",
                status="ACTIVE",
                profile={"business_category": "ecommerce", "is_demo": True, "is_test_fixture": False},
            )
            ProjectRepository(workspace_root=WORKSPACE_ROOT).create_or_update(
                project_id="prj_demo_001",
                tenant_slug=slug,
                name="DemoTech Store (Demo)",
                status="ACTIVE",
                current_stage="DEMO_READY",
                metadata={"primary_domain": "https://demo-store.example.com", "is_demo": True},
            )
    except Exception as exc:
        print(f"     [Notice] Skipped Web UI DB registration: {exc}")

    print(f"[OK] Demonstration tenant '{slug}' initialized successfully:")
    print(f"     Brief:    {brief_file}")
    print(f"     Sitemap:  {sitemap_file}")
    print(f"     Keywords: {keywords_file}")
    return tenant_dir


def run_pipeline(slug: str, mock: bool = True, force: bool = False):
    """Executes the SerpTect pipeline for the given tenant."""
    # Ensure crawler in-memory fixtures are available
    if slug == "seo_demo_001":
        MOCK_HTML_PAGES.update(DEMO_001_MOCK_PAGES)

    print("\n" + "=" * 68)
    print(f"  SERPTECT — PIPELINE EXECUTION FOR: [{slug}]")
    print("=" * 68)

    pipeline = SEOPipeline(
        workspace_root=WORKSPACE_ROOT,
        client_slug=slug,
        mock_crawl=mock,
        force_rerun=force
    )

    summary = pipeline.execute()

    print("\n" + "-" * 68)
    print("  WORKFLOW EXECUTION SUMMARY")
    print("-" * 68)
    print(f"  Total Tasks:               {summary['total_tasks']}")
    print(f"  Executed in this run:      {summary['executed']}")
    print(f"  Resumed from checkpoint:   {summary['resumed_from_checkpoint']}")
    print(f"  Failed Tasks:              {summary['failed']}")
    print("-" * 68)

    for task_id, res in summary["task_results"].items():
        status = res["status"]
        retries = res.get("retry_count", 0)
        marker = "[PASS]" if "COMPLETED" in status else "[FAIL]"
        print(f"  {marker} {task_id:<8} : Status={status:<12} (Retries: {retries})")

    tenant_dir = WORKSPACE_ROOT / "tenants" / slug
    report_md = tenant_dir / "reports" / "seo_deliverable_report.md"
    findings_csv = tenant_dir / "reports" / "technical_findings.csv"
    clusters_csv = tenant_dir / "reports" / "keyword_clusters.csv"
    checkpoint_file = tenant_dir / "checkpoints" / "run_checkpoint.json"

    print("\n" + "-" * 68)
    print("  GENERATED ARTIFACTS & DELIVERABLES")
    print("-" * 68)
    print(f"  Executive Report (Markdown): {report_md}")
    print(f"  Technical Findings (CSV):    {findings_csv}")
    print(f"  Keyword Clusters (CSV):      {clusters_csv}")
    print(f"  Execution Checkpoint (JSON): {checkpoint_file}")

    # Inspect QA findings and provenance from checkpoint
    if checkpoint_file.exists():
        try:
            cp_data = json.loads(checkpoint_file.read_text(encoding="utf-8"))
            wf18_res = cp_data.get("tasks", {}).get("WF-18", {})
            qa_summary = wf18_res.get("output", {}).get("qa_summary", {})
            print("\n" + "-" * 68)
            print("  DATA PROVENANCE & QUALITY STOP GATE AUDIT")
            print("-" * 68)
            print(f"  Quality Stop Gate Status:    {qa_summary.get('qa_status', 'PASSED')}")
            print(f"  Technical Findings Checked:  {qa_summary.get('findings_checked', 0)}")
            print(f"  Keyword Records Checked:     {qa_summary.get('keywords_checked', 0)}")
            print(f"  Contradictions Flagged:      {qa_summary.get('contradictions_found', 0)}")
            print(f"  QA Warnings Count:           {qa_summary.get('warnings_count', 0)}")
        except Exception as e:
            print(f"  [Notice] Could not parse checkpoint QA summary: {e}")

    print("\n" + "=" * 68)
    print(f"  COMPLETED SUCCESSFULLY FOR [{slug}]")
    print("=" * 68 + "\n")
    return summary


def inspect_tenant(slug: str):
    """Inspects and prints detailed deliverables for a client tenant."""
    tenant_dir = WORKSPACE_ROOT / "tenants" / slug
    if not tenant_dir.exists():
        print(f"[ERROR] Tenant directory does not exist: {tenant_dir}")
        sys.exit(1)

    print("\n" + "=" * 70)
    print(f"  DETAILED ARTIFACT INSPECTION: [{slug}]")
    print("=" * 70)

    # 1. Technical Findings CSV
    findings_csv = tenant_dir / "reports" / "technical_findings.csv"
    if findings_csv.exists():
        print("\n--- 1. TECHNICAL FINDINGS (From technical_findings.csv) ---")
        with open(findings_csv, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for idx, row in enumerate(reader, 1):
                print(f"  [{idx}] URL: {row.get('url')}")
                print(f"      Issue:       {row.get('issue_summary')}")
                print(f"      Severity:    {row.get('severity')} | Status: {row.get('status_code')}")
                print(f"      Provenance:  {row.get('data_provenance')}")
                print(f"      Action:      {row.get('recommended_action')}")
                print()

    # 2. Keyword Clusters CSV
    clusters_csv = tenant_dir / "reports" / "keyword_clusters.csv"
    if clusters_csv.exists():
        print("--- 2. KEYWORD CLUSTERS (From keyword_clusters.csv) ---")
        with open(clusters_csv, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for idx, row in enumerate(reader, 1):
                print(f"  [{idx}] Cluster:    {row.get('cluster_name')}")
                print(f"      Intent:     {row.get('primary_intent')}")
                print(f"      Keywords:   {row.get('keyword_count')} | Volume: {row.get('total_volume')} | Avg CPC: ${row.get('avg_cpc')}")
                warn = row.get('cannibalization_warnings')
                if warn:
                    print(f"      Risk:       {warn}")
                print()

    # 3. Report Excerpt
    report_md = tenant_dir / "reports" / "seo_deliverable_report.md"
    if report_md.exists():
        print("--- 3. EXECUTIVE DELIVERABLE REPORT (Excerpt) ---")
        content = report_md.read_text(encoding="utf-8")
        lines = content.splitlines()
        print("\n".join(lines[:45]))
        print(f"\n... [Total Report Length: {len(lines)} lines. Full file at: {report_md}] ...")

    print("\n" + "=" * 70 + "\n")


def scaffold_client(slug: str):
    """Scaffolds a new empty tenant from the read-only template."""
    clean_slug = slug.strip().lower()
    target_dir = WORKSPACE_ROOT / "tenants" / clean_slug
    if target_dir.exists():
        print(f"[ERROR] Tenant directory already exists: {target_dir}")
        sys.exit(1)

    template_brief = WORKSPACE_ROOT / "tenants" / "_template" / "project_brief.yaml"
    if not template_brief.exists():
        print(f"[ERROR] Template brief not found: {template_brief}")
        sys.exit(1)

    # Create directory structure
    (target_dir / "data").mkdir(parents=True, exist_ok=True)
    (target_dir / "reports").mkdir(parents=True, exist_ok=True)
    (target_dir / "checkpoints").mkdir(parents=True, exist_ok=True)

    # Read template and update slug
    content = template_brief.read_text(encoding="utf-8")
    content = content.replace('client_slug: "_template"', f'client_slug: "{clean_slug}"')
    content = content.replace('project_id: "prj_template_001"', f'project_id: "prj_{clean_slug}_001"')

    dest_brief = target_dir / "project_brief.yaml"
    dest_brief.write_text(content, encoding="utf-8")

    print(f"[OK] New client project '{clean_slug}' scaffolded at: {target_dir}")
    print(f"     Please edit: {dest_brief}")
    print(f"     Add sitemap: {target_dir / 'data' / 'sitemap_sample.xml'}")
    print(f"     Add keywords: {target_dir / 'data' / 'keywords_seed.csv'}")
    print(f"     Then run: python run_project.py --client {clean_slug}")


def main():
    parser = argparse.ArgumentParser(description="SerpTect Master Project Runner")
    parser.add_argument("--demo", action="store_true", help="Set up and run the isolated demonstration project (seo_demo_001)")
    parser.add_argument("--client", type=str, help="Client slug to execute pipeline for")
    parser.add_argument("--scaffold", type=str, help="Scaffold a new client directory from template")
    parser.add_argument("--inspect", type=str, help="Inspect generated artifacts and reports for client")
    parser.add_argument("--chat", type=str, help="Process natural language command via Conversational Operator")
    parser.add_argument("--list-projects", action="store_true", help="List all registered client projects")
    parser.add_argument("--force", action="store_true", help="Force rerun ignoring checkpoints")
    parser.add_argument("--live", action="store_true", help="Disable mock mode and attempt live HTTP crawl")
    parser.add_argument("--research", type=str, help="Run autonomous research for a seed topic on target client")

    args = parser.parse_args()

    if args.research:
        if not args.client:
            print("[ERROR] Please specify --client <slug> when running autonomous research.")
            sys.exit(1)
        from core.research import AutonomousResearcher
        researcher = AutonomousResearcher(workspace_root=WORKSPACE_ROOT)
        res = researcher.run_autonomous_research(client_slug=args.client, seed_topic=args.research, use_live_network=not args.demo)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        # Re-run pipeline to incorporate results
        run_pipeline(args.client, mock=True, force=True)
    elif args.chat:
        from core.operator import ConversationalOperator
        op = ConversationalOperator(workspace_root=WORKSPACE_ROOT)
        res = op.process_chat_message(args.chat, active_slug=args.client)
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif args.list_projects:
        from core.operator import ProjectRegistry
        reg = ProjectRegistry(workspace_root=WORKSPACE_ROOT)
        projs = reg.list_all()
        print(f"\nTotal Registered Projects: {len(projs)}")
        for p in projs:
            print(f"  - [{p.client_slug:<24}] {p.brand_name_fa:<30} | Status: {p.status:<10} | Stage: {p.current_stage}")
        print()
    elif args.demo:
        setup_demo_tenant("seo_demo_001")
        run_pipeline("seo_demo_001", mock=True, force=args.force)
    elif args.inspect:
        inspect_tenant(args.inspect)
    elif args.scaffold:
        scaffold_client(args.scaffold)
    elif args.client:
        run_pipeline(args.client, mock=not args.live, force=args.force)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
