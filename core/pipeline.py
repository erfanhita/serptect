"""
SerpTect — Master MVP Pipeline Orchestrator
Assembles and executes the 4 foundational MVP workflows:
- WF-01: Client Onboarding & Brief Validation
- WF-04: Technical SEO & Structural Audit
- WF-08: Keyword Research, Intent Classification & Clustering
- WF-18: Quality Assurance & Final Client Deliverable Reporting
"""

import os
from pathlib import Path
from typing import Dict, Any, Optional

from core.intake import BriefValidator, ProjectBrief
from core.crawler import (
    SitemapParser,
    ControlledCrawler,
    SafeLiveCrawler,
    SecurityCrawlerError,
    SiteOneAdapter,
    CrawlerManager,
    CrawlerEngineType,
    SchemaGeoAnalyzer,
    InternalPageRankAnalyzer
)
from core.keywords.advanced_analyzer import AdvancedKeywordAnalyzer
from core.providers.provenance import DataProvenance
from core.keywords import KeywordImporter, IntentClassifier, KeywordClusterer
from core.qa import QualityStopGate
from core.reporting import MarkdownReportGenerator, CSVExporter, HTMLDashboardGenerator
from core.engine import TaskGraph, WorkflowTask, CheckpointManager, WorkflowRunner


class SEOPipeline:
    def __init__(self, workspace_root: Path, client_slug: str, mock_crawl: bool = False, force_rerun: bool = False):
        self.workspace_root = workspace_root.resolve()
        self.client_slug = client_slug.strip().lower()
        self.mock_crawl = mock_crawl
        self.force_rerun = force_rerun

        self.client_dir = self.workspace_root / "tenants" / self.client_slug
        self.brief_file = self.client_dir / "project_brief.yaml"
        self.checkpoint_file = self.client_dir / "checkpoints" / "run_checkpoint.json"

    def build_graph(self) -> TaskGraph:
        graph = TaskGraph()

        # Task 1: WF-01 Client Onboarding & Brief Validation
        def handle_onboarding(inp: Dict[str, Any]) -> Dict[str, Any]:
            raw_data = BriefValidator.load_from_yaml(self.brief_file)
            brief, warnings = BriefValidator.validate_and_parse(raw_data)
            BriefValidator.initialize_client_workspace(self.workspace_root, brief)
            return {
                "project_id": brief.project_id,
                "client_slug": brief.client_slug,
                "brand_name_fa": brief.business_profile.brand_name_fa,
                "primary_domain": brief.business_profile.primary_domain,
                "warnings": warnings,
                "brief_data": raw_data
            }

        graph.add_task(WorkflowTask(
            task_id="WF-01",
            name="Client Onboarding & Brief Validation",
            handler=handle_onboarding,
            dependencies=[],
            max_retries=1
        ))

        # Task 2: WF-04 Technical SEO & Structural Audit
        def handle_technical_audit(inp: Dict[str, Any]) -> Dict[str, Any]:
            ctx = inp["context"]["WF-01"]
            domain = ctx["primary_domain"]
            
            # Check sitemap
            sitemap_sample = self.client_dir / "data" / "sitemap_sample.xml"
            real_sitemap = self.client_dir / "data" / "sitemap.xml"
            csv_sitemap = self.client_dir / "data" / "sitemap_urls.csv"
            seed_urls = [domain]
            if csv_sitemap.exists():
                try:
                    import csv
                    with open(csv_sitemap, "r", encoding="utf-8") as f:
                        reader = csv.reader(f)
                        next(reader, None)  # skip header
                        seed_urls.extend([row[0].strip() for row in reader if row and row[0].strip()])
                except Exception:
                    pass
            elif real_sitemap.exists():
                entries = SitemapParser.parse_file(str(real_sitemap))
                seed_urls.extend([e["loc"] for e in entries if "loc" in e])
            elif sitemap_sample.exists():
                entries = SitemapParser.parse_file(str(sitemap_sample))
                seed_urls.extend([e["loc"] for e in entries if "loc" in e])

            # Check if domain is demo/reserved or in automated test environment
            is_demo_domain = (
                any(domain.endswith(s) for s in [".example", ".local", "example.com", "localhost"]) or
                bool(os.environ.get("PYTEST_CURRENT_TEST"))
            )
            use_mock = self.mock_crawl or is_demo_domain
            brief_limits = ctx["brief_data"].get("governance_limits") or ctx["brief_data"].get("governance_and_limits") or {}
            max_crawl = brief_limits.get("max_crawl_urls", 50)

            crawl_results = []
            findings = []

            # Execute crawl via Unified CrawlerManager (defaults to Screaming Frog MCP)
            crawler_engine = brief_limits.get("crawler_engine", CrawlerEngineType.DEFAULT)
            crawler_mgr = CrawlerManager(workspace_root=self.workspace_root)

            crawl_exec = crawler_mgr.execute_crawl(
                domain_or_url=domain,
                engine=crawler_engine,
                max_urls=max_crawl,
                mock_mode=use_mock,
                seed_urls=seed_urls,
                tenant_slug=self.client_slug
            )

            if not crawl_exec.get("success"):
                err_msg = crawl_exec.get("error_message") or "Technical crawl failed."
                raise RuntimeError(f"WF-04 Crawl Error ({crawler_engine}): {err_msg}")

            crawl_results = crawl_exec.get("crawl_results", [])
            findings = crawl_exec.get("findings", [])

            # 3. Schema & Generative Engine Optimization (GEO) Audit
            llms_txt_status = SchemaGeoAnalyzer.check_llms_txt(domain)

            # Use real HTML if available from crawl results, or fall back to real crawled structured_data
            sample_html = ""
            crawled_sd: Dict[str, Any] = {}
            for r in crawl_results:
                if hasattr(r, "raw_html") and getattr(r, "raw_html"):
                    sample_html = getattr(r, "raw_html")
                    crawled_sd = getattr(r, "structured_data", {}) or {}
                    break
            if not sample_html and crawl_results:
                crawled_sd = getattr(crawl_results[0], "structured_data", {}) or {}
                home_title = crawl_results[0].title or domain
                h1_text = (crawl_results[0].h1[0] if crawl_results[0].h1 else home_title)
                sample_html = f"<!DOCTYPE html><html><head><title>{home_title}</title></head><body><h1>{h1_text}</h1></body></html>"

            if crawled_sd.get("schema_types") or crawled_sd.get("json-ld") or crawled_sd.get("opengraph"):
                structured_data = {
                    "json_ld": crawled_sd.get("json-ld", []),
                    "opengraph": crawled_sd.get("opengraph", []),
                    "microdata": crawled_sd.get("microdata", []),
                    "schema_types": crawled_sd.get("schema_types", []),
                    "detected_schemas": {
                        rec: any(rec.lower() in t.lower() for t in crawled_sd.get("schema_types", []))
                        for rec in SchemaGeoAnalyzer.RECOMMENDED_SCHEMAS
                    },
                    "missing_recommended": [
                        rec for rec in SchemaGeoAnalyzer.RECOMMENDED_SCHEMAS
                        if not any(rec.lower() in t.lower() for t in crawled_sd.get("schema_types", []))
                    ],
                    "total_schemas_found": len(crawled_sd.get("json-ld", [])) + len(crawled_sd.get("microdata", [])),
                }
            else:
                structured_data = SchemaGeoAnalyzer.extract_structured_data(sample_html, base_url=domain)

            geo_analysis = SchemaGeoAnalyzer.evaluate_geo_citability(
                sample_html, structured_data, llms_txt_exists=llms_txt_status.get("exists", False)
            )
            geo_findings = SchemaGeoAnalyzer.generate_audit_findings(
                domain, structured_data, geo_analysis, llms_txt_status
            )
            findings.extend(geo_findings)

            # 4. Internal Link Equity & PageRank Analysis via NetworkX
            pagerank_summary = InternalPageRankAnalyzer.calculate_pagerank(crawl_results, root_url=domain)

            return {
                "urls_crawled_count": len(crawl_results),
                "findings_count": len(findings),
                "findings": findings,
                "schema_audit": structured_data,
                "geo_analysis": geo_analysis,
                "llms_txt_status": llms_txt_status,
                "pagerank_summary": pagerank_summary,
                "crawl_results": [
                    {
                        "url": r.url,
                        "status_code": r.status_code,
                        "title": r.title,
                        "canonical": r.canonical,
                        "robots_directive": r.robots_directive,
                        "issues": r.issues
                    }
                    for r in crawl_results
                ]
            }

        graph.add_task(WorkflowTask(
            task_id="WF-04",
            name="Technical SEO & Structural Audit",
            handler=handle_technical_audit,
            dependencies=["WF-01"],
            max_retries=1
        ))

        # Task 3: WF-08 Keyword Research, Intent & Clustering
        def handle_keyword_strategy(inp: Dict[str, Any]) -> Dict[str, Any]:
            ctx = inp["context"]["WF-01"]
            brand_name = ctx["brand_name_fa"]
            
            csv_path = self.client_dir / "data" / "keywords_seed.csv"
            if not csv_path.exists():
                brief_data = ctx.get("brief_data", {})
                seed_kws = (
                    brief_data.get("target_market", {}).get("seed_keywords", []) or
                    brief_data.get("business_profile", {}).get("priority_products_or_services", [])
                )
                if seed_kws:
                    from core.research.autonomous_researcher import AutonomousResearcher
                    researcher = AutonomousResearcher(workspace_root=self.workspace_root)
                    researcher.run_autonomous_research(
                        client_slug=self.client_slug,
                        seed_topic=seed_kws[0],
                        brand_tokens=[brand_name],
                        use_live_network=not self.mock_crawl
                    )
            if not csv_path.exists():
                return {
                    "records_count": 0,
                    "clusters_count": 0,
                    "brand_keywords_count": 0,
                    "non_brand_keywords_count": 0,
                    "cannibalization_warnings": [],
                    "clusters": [],
                    "raw_records": []
                }

            records = KeywordImporter.load_from_csv(csv_path)
            # Classify intent
            records = IntentClassifier.classify_records(records, brand_tokens=[brand_name])
            # Cluster keywords
            clusters = KeywordClusterer.cluster_keywords(records)

            # Persist to central SQLite keywords_bank
            try:
                from core.db.repository import KeywordsBankRepository
                bank_records = [
                    {
                        "keyword": r.keyword,
                        "search_volume": r.search_volume,
                        "cpc_usd": r.cpc_usd,
                        "intent": r.intent,
                        "target_cluster": r.target_cluster,
                        "data_provenance": r.data_provenance,
                        "source_provider": "pipeline_wf08"
                    }
                    for r in records
                ]
                KeywordsBankRepository(self.workspace_root).upsert_keywords(self.client_slug, bank_records)
            except Exception:
                pass
            # Advanced brand vs non-brand and cannibalization audit
            adv_analysis = AdvancedKeywordAnalyzer.analyze_dataset(records, brand_tokens=[brand_name])

            # 5. Deterministic Page Architecture & 21-field Master Mapping
            arch_summary = {}
            arch_csv_path = None
            try:
                from core.keywords.page_architecture_adapter import PageArchitectureAdapter
                adapter = PageArchitectureAdapter(workspace_root=self.workspace_root)
                domain_val = ctx.get("primary_domain", "https://example.com")
                if domain_val and not domain_val.startswith("http"):
                    domain_val = f"https://{domain_val}"

                # Gather existing pages for Section 5 existing SEO equity preservation
                existing_pages = []
                if "WF-04" in inp.get("context", {}) and "crawl_results" in inp["context"]["WF-04"]:
                    for cr in inp["context"]["WF-04"]["crawl_results"]:
                        existing_pages.append({
                            "url": cr.get("url"),
                            "title": cr.get("title", ""),
                            "status_code": cr.get("status_code", 200),
                            "canonical": cr.get("canonical", cr.get("url"))
                        })

                if not existing_pages:
                    findings_csv = self.client_dir / "reports" / "technical_findings.csv"
                    if findings_csv.exists():
                        import csv
                        try:
                            with open(findings_csv, "r", encoding="utf-8") as f:
                                r_csv = csv.DictReader(f)
                                seen_urls = set()
                                for row in r_csv:
                                    u = row.get("url")
                                    if u and u not in seen_urls:
                                        seen_urls.add(u)
                                        existing_pages.append({"url": u, "title": "", "status_code": 200})
                        except Exception:
                            pass

                if not existing_pages:
                    existing_pages = [{"url": domain_val, "title": brand_name, "status_code": 200}]

                kw_payload = [
                    {
                        "keyword": r.keyword,
                        "search_volume": r.search_volume,
                        "search_intent": r.intent,
                        "target_cluster": r.target_cluster,
                        "data_provenance": r.data_provenance,
                        "cpc_usd": r.cpc_usd
                    }
                    for r in records
                ]

                arch_res = adapter.run_architecture_pipeline(
                    client_slug=self.client_slug,
                    domain=domain_val,
                    keywords=kw_payload,
                    existing_pages=existing_pages,
                    sync_to_db=True,
                    create_tasks=True
                )
                arch_summary = arch_res
                arch_csv_path = arch_res.get("csv_path")
            except Exception as e:
                import logging
                logging.getLogger("SEOPipeline").warning(f"PageArchitectureAdapter execution warning: {e}")

            return {
                "records_count": len(records),
                "clusters_count": len(clusters),
                "brand_keywords_count": adv_analysis["brand_keywords_count"],
                "non_brand_keywords_count": adv_analysis["non_brand_keywords_count"],
                "cannibalization_warnings": adv_analysis["cannibalization_warnings"],
                "page_architecture": arch_summary,
                "architecture_csv_path": arch_csv_path,
                "clusters": [
                    {
                        "cluster_id": c.cluster_id,
                        "cluster_name": c.cluster_name,
                        "primary_intent": c.primary_intent,
                        "total_volume": c.total_volume,
                        "avg_cpc": c.avg_cpc,
                        "keyword_count": c.keyword_count,
                        "cannibalization_warnings": c.cannibalization_warnings
                    }
                    for c in clusters
                ],
                "raw_records": [
                    {
                        "keyword": r.keyword,
                        "search_volume": r.search_volume,
                        "cpc_usd": r.cpc_usd,
                        "intent": r.intent,
                        "target_cluster": r.target_cluster,
                        "data_provenance": r.data_provenance
                    }
                    for r in records
                ]
            }

        graph.add_task(WorkflowTask(
            task_id="WF-08",
            name="Keyword Research, Intent & Clustering",
            handler=handle_keyword_strategy,
            dependencies=["WF-01"],
            max_retries=1
        ))

        # Task 4: WF-18 QA & Client Deliverable Reporting
        def handle_qa_and_reporting(inp: Dict[str, Any]) -> Dict[str, Any]:
            ctx_onboarding = inp["context"]["WF-01"]
            ctx_tech = inp["context"]["WF-04"]
            ctx_kw = inp["context"]["WF-08"]

            raw_data = ctx_onboarding["brief_data"]
            brief, _ = BriefValidator.validate_and_parse(raw_data)
            findings = ctx_tech["findings"]
            raw_keywords = ctx_kw.get("raw_records", [])
            crawl_results = ctx_tech["crawl_results"]

            # 1. Run Quality Stop Gate
            qa_summary = QualityStopGate.audit_and_enforce(
                findings=findings,
                keywords=raw_keywords,
                crawl_results=crawl_results
            )

            # Reconstruct cluster objects for report generator
            from core.keywords.clusterer import KeywordCluster
            clusters = [
                KeywordCluster(
                    cluster_id=c["cluster_id"],
                    cluster_name=c["cluster_name"],
                    primary_intent=c["primary_intent"],
                    total_volume=c["total_volume"],
                    avg_cpc=c["avg_cpc"],
                    keyword_count=c["keyword_count"],
                    cannibalization_warnings=c["cannibalization_warnings"]
                )
                for c in ctx_kw["clusters"]
            ]

            # 2. Generate Markdown Report
            report_md_path = self.client_dir / "reports" / "seo_deliverable_report.md"
            MarkdownReportGenerator.generate_report(
                brief=brief,
                findings=findings,
                clusters=clusters,
                qa_summary=qa_summary,
                output_path=report_md_path
            )

            # 3. Export CSV files
            csv_findings_path = self.client_dir / "reports" / "technical_findings.csv"
            csv_clusters_path = self.client_dir / "reports" / "keyword_clusters.csv"
            CSVExporter.export_findings(findings, csv_findings_path)
            CSVExporter.export_clusters(clusters, csv_clusters_path)

            # 4. Generate Interactive HTML Dashboard
            dashboard_html_path = self.client_dir / "reports" / "dashboard_report.html"
            geo_analysis = ctx_tech.get("geo_analysis")
            schema_audit = ctx_tech.get("schema_audit")
            llms_txt_status = ctx_tech.get("llms_txt_status")
            pagerank_summary = ctx_tech.get("pagerank_summary")

            cannibalization_hhi = {}
            if raw_keywords:
                url_map = {}
                for r in raw_keywords:
                    target_url = r.get("target_url") or r.get("target_cluster", "default")
                    url_map.setdefault(target_url, []).append(r)
                cannibalization_hhi = AdvancedKeywordAnalyzer.calculate_cannibalization_hhi(url_map)

            HTMLDashboardGenerator.generate_dashboard(
                brief=brief,
                findings=findings,
                clusters=clusters,
                qa_summary=qa_summary,
                output_path=dashboard_html_path,
                geo_analysis=geo_analysis,
                schema_audit=schema_audit,
                llms_txt_status=llms_txt_status,
                pagerank_summary=pagerank_summary,
                cannibalization_hhi=cannibalization_hhi
            )

            arch_csv = self.client_dir / "reports" / "page_architecture_mapping.csv"
            return {
                "qa_summary": qa_summary,
                "report_md_path": str(report_md_path),
                "findings_csv_path": str(csv_findings_path),
                "clusters_csv_path": str(csv_clusters_path),
                "dashboard_html_path": str(dashboard_html_path),
                "architecture_csv_path": str(arch_csv) if arch_csv.exists() else None,
            }

        graph.add_task(WorkflowTask(
            task_id="WF-18",
            name="Quality Assurance & Client Deliverable Reporting",
            handler=handle_qa_and_reporting,
            dependencies=["WF-04", "WF-08"],
            max_retries=1
        ))

        return graph

    def execute(self) -> Dict[str, Any]:
        graph = self.build_graph()
        checkpoint_mgr = CheckpointManager(self.checkpoint_file)
        runner = WorkflowRunner(graph, checkpoint_mgr, force_rerun=self.force_rerun)
        return runner.run()

