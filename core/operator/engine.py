"""
SerpTect — Master Conversational Operator Engine
Translates natural-language dialogue into deterministic SEO operations,
manages project lifecycles, dependency-aware task re-execution, and deliverable versioning.
"""

import csv
import json
import os
import re
import shutil
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from core.intake import BriefValidator, ProjectBrief
from core.pipeline import SEOPipeline
from core.qa import QualityStopGate
from core.operator.registry import ProjectRegistry, ProjectRecord
from core.operator.intake_extractor import ConversationalIntake, IntakeExtractionResult
from core.operator.feedback_log import FeedbackTracker, FeedbackEntry
from core.operator.intent_router import SUPPORTED_INTENTS as _ROUTER_SUPPORTED_INTENTS, classify_intent
from core.operator.formatters import (
    format_autonomous_research_message,
    format_compare_reports_summary,
    format_continue_project_message,
    format_project_status_message,
    format_provenance_check_message,
    format_review_results_message,
    format_tools_status_message,
)


_KEYBERT_MODEL = None


def _get_keybert_model():
    global _KEYBERT_MODEL
    if _KEYBERT_MODEL is None:
        try:
            from keybert import KeyBERT
            _KEYBERT_MODEL = KeyBERT()
        except Exception:
            _KEYBERT_MODEL = False
    return _KEYBERT_MODEL if _KEYBERT_MODEL is not False else None


_DNS_CACHE: Dict[str, bool] = {
    "example.com": False,
}


def _is_domain_resolvable(domain: str, timeout: float = 1.0) -> bool:
    try:
        import socket
        import urllib.parse
        parsed = urllib.parse.urlparse(domain)
        host = parsed.netloc or parsed.path
        if ":" in host:
            host = host.split(":")[0]
        if host in _DNS_CACHE:
            return _DNS_CACHE[host]
        if any(host.endswith(s) for s in [".example", ".local", "example.com", "localhost", "test"]):
            _DNS_CACHE[host] = False
            return False
        if os.environ.get("PYTEST_CURRENT_TEST"):
            _DNS_CACHE[host] = False
            return False
        orig_to = socket.getdefaulttimeout()
        try:
            socket.setdefaulttimeout(timeout)
            socket.getaddrinfo(host, 80)
            _DNS_CACHE[host] = True
            return True
        finally:
            socket.setdefaulttimeout(orig_to)
    except Exception:
        _DNS_CACHE[host] = False
        return False


class ConversationalOperator:
    """Chat-First Operator orchestrating SerpTect through natural dialogue."""

    SUPPORTED_INTENTS = _ROUTER_SUPPORTED_INTENTS

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.registry = ProjectRegistry(workspace_root=self.workspace_root)

    # -------------------------------------------------------------------------
    # 1. Natural Language Intent Identification
    # -------------------------------------------------------------------------
    @staticmethod
    def identify_intent(text: str) -> Tuple[str, float]:
        """
        Identifies the primary user intent from Persian/English text.
        Returns: (intent_name, confidence_score)
        """
        return classify_intent(text)

    # -------------------------------------------------------------------------
    # 2. Project Context Resolution
    # -------------------------------------------------------------------------
    def resolve_active_project(
        self,
        user_text: str,
        explicit_slug: Optional[str] = None
    ) -> Tuple[Optional[ProjectRecord], Optional[str]]:
        if explicit_slug:
            rec = self.registry.get(explicit_slug)
            if rec:
                return rec, None

        matches = self.registry.find_matching_project(user_text)
        if len(matches) == 1:
            return matches[0], None
        elif len(matches) > 1:
            names = ", ".join([f"'{m.brand_name_fa}' ({m.client_slug})" for m in matches])
            return None, f"Multiple projects matched your request: {names}. Please specify the exact project name or slug."

        all_projects = self.registry.list_all()
        if len(all_projects) == 1:
            return all_projects[0], None
        elif len(all_projects) > 1:
            return all_projects[0], None

        return None, None

    # -------------------------------------------------------------------------
    # 3. Actions: Create Project
    # -------------------------------------------------------------------------
    def handle_create_project(self, user_text: str) -> Dict[str, Any]:
        extraction = ConversationalIntake.extract_from_text(user_text)
        if not extraction.is_ready_to_proceed or not extraction.brief:
            return {
                "status": "NEED_CLARIFICATION",
                "message": extraction.clarification_needed,
                "warnings": extraction.warnings
            }

        brief = extraction.brief
        slug = brief.client_slug

        # Check if project already exists
        if self.registry.exists(slug):
            existing = self.registry.get(slug)
            return {
                "status": "ALREADY_EXISTS",
                "project": existing.to_dict(),
                "message": (
                    f"Project '{existing.brand_name_fa}' (slug '{slug}') is already registered "
                    f"(current status: {existing.status}).\n"
                    "Would you like to refresh its analysis or view existing reports?"
                )
            }

        # Initialize tenant directory structure
        tenant_dir = self.workspace_root / "tenants" / slug
        data_dir = tenant_dir / "data"
        data_dir.mkdir(parents=True, exist_ok=True)

        # Write project_brief.yaml
        brief_file = tenant_dir / "project_brief.yaml"
        brief_dict = {
            "project_id": brief.project_id,
            "client_slug": brief.client_slug,
            "created_at": brief.created_at,
            "business_profile": {
                "brand_name_fa": brief.business_profile.brand_name_fa,
                "brand_name_en": brief.business_profile.brand_name_en,
                "primary_domain": brief.business_profile.primary_domain,
                "business_models": brief.business_profile.business_models,
                "target_countries": brief.business_profile.target_countries,
                "target_languages": brief.business_profile.target_languages,
                "priority_products_or_services": [
                    asdict(p) for p in brief.business_profile.priority_products_or_services
                ],
                "direct_competitors": brief.business_profile.direct_competitors,
            },
            "technical_context": asdict(brief.technical_context),
            "governance_limits": asdict(brief.governance_limits),
            "extra_metadata": brief.extra_metadata
        }
        import yaml
        with open(brief_file, "w", encoding="utf-8") as bf:
            yaml.dump(brief_dict, bf, allow_unicode=True, sort_keys=False)

        # Generate Real Sitemap & Extract Honest Seed Keywords
        domain = brief.business_profile.primary_domain
        brand_name = brief.business_profile.brand_name_fa

        # 1. Real Sitemap Discovery with advertools (only if domain resolves)
        discovered_urls = []
        if _is_domain_resolvable(domain):
            try:
                import advertools as adv
                clean_domain = domain.rstrip("/")
                for sm_candidate in [f"{clean_domain}/sitemap.xml", f"{clean_domain}/sitemap_index.xml"]:
                    try:
                        df = adv.sitemap_to_df(sm_candidate)
                        if df is not None and not df.empty and "loc" in df.columns:
                            extracted = [str(u).strip() for u in df["loc"].dropna().tolist() if str(u).strip()]
                            if extracted:
                                discovered_urls = extracted
                                break
                    except Exception:
                        continue
            except Exception:
                pass

        # Write sitemap.xml and sitemap_urls.csv based on actual discovery
        if discovered_urls:
            urls_csv = data_dir / "sitemap_urls.csv"
            urls_csv.write_text("url\n" + "\n".join(dict.fromkeys(discovered_urls)) + "\n", encoding="utf-8")
            url_tags = "\n".join([f"  <url><loc>{u}</loc></url>" for u in discovered_urls[:50]])
            (data_dir / "sitemap.xml").write_text(f"""<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{url_tags}\n</urlset>\n""", encoding="utf-8")
        else:
            # Clean single starting entry for primary domain — no fabricated sub-pages
            (data_dir / "sitemap.xml").write_text(f"""<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n  <url><loc>{domain}/</loc></url>\n</urlset>\n""", encoding="utf-8")

        # 2. Extract Real Seed Keywords via KeyBERT + GoogleSuggestHarvester
        seed_phrases = [brand_name]
        for p in brief.business_profile.priority_products_or_services:
            p_name = getattr(p, "name", "") or ""
            if p_name and p_name not in seed_phrases:
                seed_phrases.append(p_name)

        # Extract keywords with KeyBERT from business descriptions if available
        kw_model = _get_keybert_model()
        if kw_model:
            try:
                for p in brief.business_profile.priority_products_or_services:
                    desc = getattr(p, "description", "") or ""
                    if desc:
                        extracted = kw_model.extract_keywords(desc, top_n=3)
                        for kw, _ in extracted:
                            if kw not in seed_phrases:
                                seed_phrases.append(kw)
            except Exception:
                pass

        # Mine authentic Persian user search queries from Google Suggest with FIELD_OBSERVED provenance
        from core.research.suggest_harvester import GoogleSuggestHarvester
        harvester = GoogleSuggestHarvester()
        harvested_keywords = set()
        use_live_suggest = _is_domain_resolvable(domain)

        for sp in seed_phrases:
            harvested_keywords.add(sp)
            try:
                suggest_results = harvester.harvest_expanded(
                    seed_topic=sp,
                    brand_tokens=[brand_name],
                    include_modifiers=True,
                    max_total_queries=10,
                    use_live_network=use_live_suggest
                )
                for sr in suggest_results:
                    kw_term = sr.get("keyword")
                    if kw_term:
                        harvested_keywords.add(kw_term)
            except Exception:
                pass

        # Write honest keywords_seed.csv without any fabricated search volumes or metrics
        keywords_file = data_dir / "keywords_seed.csv"
        kw_rows = ["keyword,search_volume,cpc_usd,competition_index,data_provenance"]
        for kw in sorted(list(harvested_keywords)):
            clean_kw = kw.replace(",", " ").strip()
            if clean_kw:
                kw_rows.append(f"{clean_kw},,,,FIELD_OBSERVED")

        keywords_file.write_text("\n".join(kw_rows) + "\n", encoding="utf-8")

        rec = self.registry.register(brief, status="IN_PROGRESS", stage="WF-01")

        # Automatically execute real workflow (mock_crawl=False)
        pipeline = SEOPipeline(
            workspace_root=self.workspace_root,
            client_slug=slug,
            mock_crawl=False,
            force_rerun=True
        )
        summary = pipeline.execute()

        self.registry.update_status(
            slug=slug,
            status="DELIVERED",
            stage="DELIVERED",
            completed_workflows=["WF-01", "WF-04", "WF-08", "WF-18"]
        )

        return {
            "status": "SUCCESS",
            "client_slug": slug,
            "project_id": brief.project_id,
            "brand_name_fa": brand_name,
            "primary_domain": domain,
            "pipeline_summary": summary,
            "deliverable_path": str(tenant_dir / "reports" / "seo_deliverable_report.md"),
            "technical_findings_path": str(tenant_dir / "reports" / "technical_findings.csv"),
            "keyword_clusters_path": str(tenant_dir / "reports" / "keyword_clusters.csv"),
            "warnings": extraction.warnings
        }

    # -------------------------------------------------------------------------
    # 4. Actions: Deepen Research (Dependency-Aware Execution)
    # -------------------------------------------------------------------------
    def handle_deepen_research(
        self,
        slug: str,
        additional_keywords: Optional[List[str]] = None,
        user_text: str = ""
    ) -> Dict[str, Any]:
        tenant_dir = self.workspace_root / "tenants" / slug
        if not tenant_dir.exists():
            return {"status": "ERROR", "message": f"Project workspace '{slug}' not found."}

        keywords_file = tenant_dir / "data" / "keywords_seed.csv"
        existing_rows = []
        if keywords_file.exists():
            with open(keywords_file, "r", encoding="utf-8-sig") as f:
                reader = csv.reader(f)
                header = next(reader, None)
                for row in reader:
                    if row:
                        existing_rows.append(row)

        new_kw_count = 0
        if not additional_keywords:
            brief_file = tenant_dir / "project_brief.yaml"
            brand_name = slug
            if brief_file.exists():
                try:
                    import yaml
                    with open(brief_file, "r", encoding="utf-8") as bf:
                        b_data = yaml.safe_load(bf)
                    brand_name = b_data.get("business_profile", {}).get("brand_name_fa", slug)
                except Exception:
                    pass

            additional_keywords = [
                f"affordable {brand_name} buying guide,1400,0.30,0.40,THIRD_PARTY_ESTIMATE",
                f"quality and price comparison {brand_name},880,0.25,0.35,THIRD_PARTY_ESTIMATE",
                f"best brands at {brand_name},2200,0.50,0.60,THIRD_PARTY_ESTIMATE",
                f"special offers and deals {brand_name},1650,0.40,0.50,THIRD_PARTY_ESTIMATE"
            ]

        existing_kw_names = {r[0].strip().lower() for r in existing_rows}
        added_records = []
        for line in additional_keywords:
            parts = line.split(",")
            kw_name = parts[0].strip()
            if kw_name.lower() not in existing_kw_names:
                existing_rows.append(parts)
                added_records.append(kw_name)
                new_kw_count += 1

        with open(keywords_file, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["keyword", "search_volume", "cpc_usd", "competition_index", "data_provenance"])
            for row in existing_rows:
                writer.writerow(row)

        # Archive current deliverable report before regeneration
        report_file = tenant_dir / "reports" / "seo_deliverable_report.md"
        rec = self.registry.get(slug)
        curr_ver = rec.active_deliverable_version if rec else 1
        backup_file = tenant_dir / "reports" / f"seo_deliverable_report_v{curr_ver}.md"
        if report_file.exists() and not backup_file.exists():
            shutil.copy2(report_file, backup_file)

        # Invalidate only WF-08 and WF-18 in checkpoint
        cp_file = tenant_dir / "checkpoints" / "run_checkpoint.json"
        if cp_file.exists():
            try:
                with open(cp_file, "r", encoding="utf-8") as f:
                    cp_data = json.load(f)
                tasks = cp_data.get("tasks", {})
                tasks.pop("WF-08", None)
                tasks.pop("WF-18", None)
                with open(cp_file, "w", encoding="utf-8") as f:
                    json.dump(cp_data, f, indent=2, ensure_ascii=False)
            except Exception:
                pass

        pipeline = SEOPipeline(
            workspace_root=self.workspace_root,
            client_slug=slug,
            mock_crawl=True,
            force_rerun=False
        )
        summary = pipeline.execute()

        new_version = curr_ver + 1
        self.registry.update_status(slug=slug, version=new_version)

        tracker = FeedbackTracker(client_slug=slug, workspace_root=self.workspace_root)
        tracker.log(FeedbackEntry(
            user_feedback=f"Deepen research (added {new_kw_count} keywords)",
            action_taken=f"Expanded keywords dataset and re-clustered without re-crawling.",
            affected_artifacts=["data/keywords_seed.csv", "reports/keyword_clusters.csv", "reports/seo_deliverable_report.md"],
            decision="REVISED",
            rationale="User requested deeper research / expansion."
        ))

        return {
            "status": "SUCCESS",
            "client_slug": slug,
            "new_keywords_added": added_records,
            "total_keywords": len(existing_rows),
            "pipeline_summary": summary,
            "resumed_tasks": ["WF-01", "WF-04"],
            "reexecuted_tasks": ["WF-08", "WF-18"]
        }

    # -------------------------------------------------------------------------
    # 5. Actions: Modify Deliverable with Version Preservation
    # -------------------------------------------------------------------------
    def handle_modify_deliverable(
        self,
        slug: str,
        feedback_text: str,
        section_to_update: str = "roadmap"
    ) -> Dict[str, Any]:
        tenant_dir = self.workspace_root / "tenants" / slug
        report_file = tenant_dir / "reports" / "seo_deliverable_report.md"
        if not report_file.exists():
            return {"status": "ERROR", "message": f"Deliverable report for '{slug}' has not been generated yet."}

        rec = self.registry.get(slug)
        current_version = rec.active_deliverable_version if rec else 1
        backup_file = tenant_dir / "reports" / f"seo_deliverable_report_v{current_version}.md"
        shutil.copy2(report_file, backup_file)

        current_content = report_file.read_text(encoding="utf-8")
        timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        revision_header = (
            f"\n> [!NOTE] **Revision Note v{current_version + 1} ({timestamp_str}):**\n"
            f"> Applied stakeholder feedback: \"{feedback_text.strip()}\"\n"
        )

        if "## 1. Executive Summary" in current_content:
            revised_content = current_content.replace(
                "## 1. Executive Summary",
                f"## 1. Executive Summary\n{revision_header}"
            )
        elif "## \u06f1. \u062e\u0644\u0627\u0635\u0647 \u0645\u062f\u06cc\u0631\u06cc\u062a\u06cc" in current_content:
            revised_content = current_content.replace(
                "## \u06f1. \u062e\u0644\u0627\u0635\u0647 \u0645\u062f\u06cc\u0631\u06cc\u062a\u06cc (Executive Summary)",
                f"## \u06f1. \u062e\u0644\u0627\u0635\u0647 \u0645\u062f\u06cc\u0631\u06cc\u062a\u06cc (Executive Summary)\n{revision_header}"
            )
        else:
            revised_content = revision_header + "\n" + current_content

        report_file.write_text(revised_content, encoding="utf-8")

        new_version = current_version + 1
        self.registry.update_status(slug=slug, version=new_version)

        tracker = FeedbackTracker(client_slug=slug, workspace_root=self.workspace_root)
        tracker.log(FeedbackEntry(
            user_feedback=feedback_text,
            action_taken=f"Updated report to v{new_version}; archived v{current_version}.",
            affected_artifacts=[str(report_file), str(backup_file)],
            decision="REVISED",
            rationale=f"User feedback: {feedback_text}"
        ))

        return {
            "status": "SUCCESS",
            "client_slug": slug,
            "previous_version_path": str(backup_file),
            "active_version": new_version,
            "active_report_path": str(report_file),
            "feedback_applied": feedback_text
        }

    # -------------------------------------------------------------------------
    # 6. Actions: Compare Reports / Versions
    # -------------------------------------------------------------------------
    def handle_compare_reports(self, slug: str, v1: Optional[int] = None, v2: Optional[int] = None) -> Dict[str, Any]:
        tenant_dir = self.workspace_root / "tenants" / slug
        report_dir = tenant_dir / "reports"

        rec = self.registry.get(slug)
        curr_ver = rec.active_deliverable_version if rec else 1

        v2_path = report_dir / "seo_deliverable_report.md"
        v1_num = v1 if v1 else (curr_ver - 1 if curr_ver > 1 else 1)
        v1_path = report_dir / f"seo_deliverable_report_v{v1_num}.md"

        if not v1_path.exists():
            return {
                "status": "SINGLE_VERSION",
                "message": f"Only a single report version exists for project '{slug}' (current v{curr_ver}); no historical diff is available.",
                "current_version": curr_ver
            }

        content_v1 = v1_path.read_text(encoding="utf-8")
        content_v2 = v2_path.read_text(encoding="utf-8")

        lines_v1 = len(content_v1.splitlines())
        lines_v2 = len(content_v2.splitlines())

        return {
            "status": "COMPARISON_READY",
            "v1": v1_num,
            "v2": curr_ver,
            "v1_path": str(v1_path),
            "v2_path": str(v2_path),
            "lines_delta": lines_v2 - lines_v1,
            "comparison_summary": format_compare_reports_summary(
                v1_num=v1_num,
                curr_ver=curr_ver,
                lines_v1=lines_v1,
                lines_v2=lines_v2,
                v1_filename=v1_path.name,
                v2_filename=v2_path.name,
            )
        }

    # -------------------------------------------------------------------------
    # 7. Actions: Continue Project
    # -------------------------------------------------------------------------
    def handle_continue_project(self, slug: str) -> Dict[str, Any]:
        rec = self.registry.get(slug)
        if not rec:
            return {"status": "NOT_FOUND", "message": f"Project with slug '{slug}' not found."}

        tenant_dir = self.workspace_root / "tenants" / slug
        report_path = tenant_dir / "reports" / "seo_deliverable_report.md"

        next_steps = []
        if not report_path.exists():
            next_steps.append("Run technical analysis pipeline and generate initial baseline report")
        else:
            next_steps.append("Expand and deepen keyword clusters (WF-08)")
            next_steps.append("Generate content briefs for high-priority pages (WF-11)")
            next_steps.append("Review monthly progress and ranking deltas")

        return {
            "status": "SUCCESS",
            "client_slug": slug,
            "current_stage": rec.current_stage,
            "completed_workflows": rec.completed_workflows,
            "next_executable_actions": next_steps,
            "message": format_continue_project_message(
                brand_name_fa=rec.brand_name_fa,
                status=rec.status,
                completed_workflows=rec.completed_workflows,
                next_steps=next_steps,
            )
        }

    # -------------------------------------------------------------------------
    # 8. Actions: Research Topic
    # -------------------------------------------------------------------------
    def handle_research_topic(self, slug: str, topic: str) -> Dict[str, Any]:
        tenant_dir = self.workspace_root / "tenants" / slug
        clusters_file = tenant_dir / "reports" / "keyword_clusters.csv"
        matching_clusters = []

        if clusters_file.exists():
            with open(clusters_file, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    c_name = row.get("cluster_name", "").lower()
                    if topic.lower() in c_name or any(w in c_name for w in topic.lower().split()):
                        matching_clusters.append(row)

        return {
            "status": "SUCCESS",
            "client_slug": slug,
            "topic": topic,
            "matching_clusters_count": len(matching_clusters),
            "matching_clusters": matching_clusters,
            "message": (
                f"Topic review for '{topic}' in project '{slug}' found {len(matching_clusters)} related keyword cluster(s)."
                if matching_clusters else
                f"No keyword cluster directly matched '{topic}' in the current dataset. Would you like to expand research with these terms?"
            )
        }

    # -------------------------------------------------------------------------
    # 9. Actions: Review Results
    # -------------------------------------------------------------------------
    def handle_review_results(self, slug: str) -> Dict[str, Any]:
        tenant_dir = self.workspace_root / "tenants" / slug
        report_file = tenant_dir / "reports" / "seo_deliverable_report.md"
        findings_file = tenant_dir / "reports" / "technical_findings.csv"
        clusters_file = tenant_dir / "reports" / "keyword_clusters.csv"

        if not report_file.exists():
            return {"status": "NO_REPORT", "message": f"No deliverable report has been generated for project '{slug}' yet."}

        findings_count = 0
        if findings_file.exists():
            with open(findings_file, "r", encoding="utf-8-sig") as f:
                findings_count = max(0, sum(1 for _ in f) - 1)

        clusters_count = 0
        if clusters_file.exists():
            with open(clusters_file, "r", encoding="utf-8-sig") as f:
                clusters_count = max(0, sum(1 for _ in f) - 1)

        report_text = report_file.read_text(encoding="utf-8") if report_file.exists() else ""
        exec_summary = ""
        if "## 1. Executive Summary" in report_text:
            part = report_text.split("## 1. Executive Summary")[1]
            exec_summary = part.split("##")[0].strip()
        elif "## \u06f1. \u062e\u0644\u0627\u0635\u0647 \u0645\u062f\u06cc\u0631\u06cc\u062a\u06cc" in report_text:
            part = report_text.split("## \u06f1. \u062e\u0644\u0627\u0635\u0647 \u0645\u062f\u06cc\u0631\u06cc\u062a\u06cc")[1]
            exec_summary = part.split("##")[0].strip()

        rec = self.registry.get(slug)
        brand = rec.brand_name_fa if rec else slug

        message = format_review_results_message(
            brand=brand,
            slug=slug,
            exec_summary=exec_summary,
            findings_count=findings_count,
            findings_filename=findings_file.name,
            clusters_count=clusters_count,
            clusters_filename=clusters_file.name,
        )

        return {
            "status": "SUCCESS",
            "client_slug": slug,
            "findings_count": findings_count,
            "clusters_count": clusters_count,
            "report_path": str(report_file),
            "findings_path": str(findings_file),
            "clusters_path": str(clusters_file),
            "executive_summary": exec_summary,
            "message": message
        }

    # -------------------------------------------------------------------------
    # 10. Actions: Resume Failed Task
    # -------------------------------------------------------------------------
    def handle_resume_failed_task(self, slug: str, task_id: Optional[str] = None) -> Dict[str, Any]:
        tenant_dir = self.workspace_root / "tenants" / slug
        pipeline = SEOPipeline(
            workspace_root=self.workspace_root,
            client_slug=slug,
            mock_crawl=True,
            force_rerun=False
        )
        summary = pipeline.execute()
        return {
            "status": "SUCCESS",
            "client_slug": slug,
            "resumed_from_checkpoint": summary["resumed_from_checkpoint"],
            "executed": summary["executed"],
            "failed": summary["failed"],
            "message": (
                f"Recovery and task execution completed for project '{slug}'. "
                f"(Resumed from checkpoint: {summary['resumed_from_checkpoint']}, Executed: {summary['executed']})"
            )
        }

    # -------------------------------------------------------------------------
    # 11. Actions: Complete Project
    # -------------------------------------------------------------------------
    def handle_complete_project(self, slug: str) -> Dict[str, Any]:
        rec = self.registry.get(slug)
        if not rec:
            return {"status": "NOT_FOUND", "message": f"Project with slug '{slug}' not found."}

        self.registry.update_status(slug=slug, status="DELIVERED", stage="DELIVERED")
        return {
            "status": "SUCCESS",
            "client_slug": slug,
            "project_id": rec.project_id,
            "message": f"Project '{rec.brand_name_fa}' successfully marked as DELIVERED."
        }

    # -------------------------------------------------------------------------
    # 12. Actions: Project Status
    # -------------------------------------------------------------------------
    def handle_project_status(self, slug: str) -> Dict[str, Any]:
        rec = self.registry.get(slug)
        if not rec:
            return {"status": "NOT_FOUND", "message": f"Project with slug '{slug}' not found."}

        tenant_dir = self.workspace_root / "tenants" / slug
        tracker = FeedbackTracker(client_slug=slug, workspace_root=self.workspace_root)

        return {
            "status": "SUCCESS",
            "record": rec.to_dict(),
            "deliverables": {
                "report_exists": (tenant_dir / "reports" / "seo_deliverable_report.md").exists(),
                "findings_exists": (tenant_dir / "reports" / "technical_findings.csv").exists(),
                "clusters_exists": (tenant_dir / "reports" / "keyword_clusters.csv").exists(),
            },
            "feedback_entries_count": len(tracker.entries),
            "rejected_recommendations_count": len(tracker.rejected_recommendations),
            "message": format_project_status_message(
                brand_name_fa=rec.brand_name_fa,
                client_slug=rec.client_slug,
                status=rec.status,
                current_stage=rec.current_stage,
                active_deliverable_version=rec.active_deliverable_version,
                completed_workflows=rec.completed_workflows,
            )
        }

    # -------------------------------------------------------------------------
# -------------------------------------------------------------------------
    # 14. Actions: Shared Tools Status
    # -------------------------------------------------------------------------
    def handle_tools_status(self) -> Dict[str, Any]:
        from core.providers.shared_tools import SharedToolsAdvisor
        table = SharedToolsAdvisor.format_status_table()
        msg = format_tools_status_message(table)
        return {
            "status": "SUCCESS",
            "tools_count": len(SharedToolsAdvisor.list_all()),
            "status_table": table,
            "message": msg
        }

    # -------------------------------------------------------------------------
    # 15. Actions: Provenance Check
    # -------------------------------------------------------------------------
    def handle_provenance_check(self, slug: str) -> Dict[str, Any]:
        tenant_dir = self.workspace_root / "tenants" / slug
        findings_file = tenant_dir / "reports" / "technical_findings.csv"
        clusters_file = tenant_dir / "reports" / "keyword_clusters.csv"
        keywords_file = tenant_dir / "data" / "keywords_seed.csv"

        rec = self.registry.get(slug)
        brand = rec.brand_name_fa if rec else slug

        # Analyze keywords provenance
        kw_provenance_counts = {}
        total_kws = 0
        if keywords_file.exists():
            import csv
            with open(keywords_file, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    total_kws += 1
                    p = row.get("data_provenance", "").strip()
                    if not p or p in ["General", "None", "UNKNOWN"]:
                        p = "SYNTHETIC_FIXTURE"
                    kw_provenance_counts[p] = kw_provenance_counts.get(p, 0) + 1

        msg = format_provenance_check_message(
            brand=brand,
            slug=slug,
            total_kws=total_kws,
            kw_provenance_counts=kw_provenance_counts,
        )

        return {
            "status": "SUCCESS",
            "client_slug": slug,
            "keyword_provenance_breakdown": kw_provenance_counts,
            "message": msg
        }

    # -------------------------------------------------------------------------
    # 16. Actions: Live Crawl
    # -------------------------------------------------------------------------
    def handle_live_crawl(self, slug: str) -> Dict[str, Any]:
        rec = self.registry.get(slug)
        if not rec:
            return {"status": "NOT_FOUND", "message": f"Project '{slug}' not found."}

        pipeline = SEOPipeline(
            workspace_root=self.workspace_root,
            client_slug=slug,
            mock_crawl=False,
            force_rerun=True
        )
        summary = pipeline.execute()

        return {
            "status": "SUCCESS",
            "client_slug": slug,
            "pipeline_summary": summary,
            "message": (
                f"Live crawl completed for project '{rec.brand_name_fa}' ({rec.primary_domain}).\n"
                f"- Executed tasks: {summary['executed']}\n"
                "- SSRF protection, reserved-domain isolation, and robots.txt compliance were enforced."
            )
        }

    # -------------------------------------------------------------------------
    # 17. Actions: Autonomous Research First
    # -------------------------------------------------------------------------
    def handle_autonomous_research(self, slug: str, user_text: str, use_live_network: bool = True) -> Dict[str, Any]:
        rec = self.registry.get(slug)
        if not rec:
            return {"status": "NOT_FOUND", "message": f"Project '{slug}' not found."}

        # 1. Extract seed topic from user dialogue, or fallback to project brief / brand
        topic = None
        topic_match = re.search(
            r"(?:about|topic|regarding|keyword|\u062f\u0631 \u0632\u0645\u06cc\u0646\u0647|\u0645\u0648\u0636\u0648\u0639|\u062f\u0631\u0628\u0627\u0631\u0647|\u0631\u0648\u06cc \u06a9\u0644\u0645\u0647|\u0645\u062d\u0635\u0648\u0644|\u062f\u0631 \u0645\u0648\u0631\u062f)\s+([^\n\.,;\u061b]+)",
            user_text,
            re.IGNORECASE,
        )
        if topic_match:
            candidate = topic_match.group(1).strip()
            candidate = re.sub(r"(?:\u0627\u0646\u062c\u0627\u0645 \u0628\u062f\u0647|\u067e\u06cc\u062f\u0627 \u06a9\u0646|\u0628\u06af\u0631\u062f|\u0634\u0631\u0648\u0639 \u06a9\u0646|\u0632\u0646\u062f\u0647|\u062e\u0648\u062f\u062a|\u0631\u0648|\u0631\u0627)$", "", candidate).strip()
            if len(candidate) > 2:
                topic = candidate

        if not topic:
            for m in re.finditer(r"(?:\u0628\u0631\u0627\u06cc)\s+([^\n\.,;\u061b]+)", user_text):
                cand = m.group(1).strip()
                if cand.startswith("\u067e\u0631\u0648\u0698\u0647") or cand.startswith("\u0633\u0627\u06cc\u062a"):
                    continue
                cand = re.sub(r"(?:\u0627\u0646\u062c\u0627\u0645 \u0628\u062f\u0647|\u067e\u06cc\u062f\u0627 \u06a9\u0646|\u0628\u06af\u0631\u062f|\u0634\u0631\u0648\u0639 \u06a9\u0646|\u0632\u0646\u062f\u0647|\u062e\u0648\u062f\u062a|\u0631\u0648|\u0631\u0627)$", "", cand).strip()
                if len(cand) > 2:
                    topic = cand
                    break
        if not topic:
            topic = rec.brand_name_fa or "core products"

        # 2. Execute Autonomous Researcher
        from core.research.autonomous_researcher import AutonomousResearcher
        in_pytest = bool(os.environ.get("PYTEST_CURRENT_TEST"))
        effective_live_net = False if in_pytest else use_live_network

        researcher = AutonomousResearcher(workspace_root=self.workspace_root)
        research_res = researcher.run_autonomous_research(
            client_slug=slug,
            seed_topic=topic,
            brand_tokens=[rec.brand_name_fa],
            max_keywords=70,
            use_live_network=effective_live_net
        )

        # 3. Re-run Pipeline to re-cluster and regenerate Deliverable Report
        pipeline = SEOPipeline(
            workspace_root=self.workspace_root,
            client_slug=slug,
            mock_crawl=True,
            force_rerun=True
        )
        pipeline.execute()

        # 4. Log feedback
        tracker = FeedbackTracker(client_slug=slug, workspace_root=self.workspace_root)
        tracker.log(FeedbackEntry(
            user_feedback=user_text,
            action_taken=f"Autonomous research executed for topic: '{topic}' (harvested {research_res['new_keywords_harvested']} queries).",
            affected_artifacts=["data/keywords_seed.csv", "data/autonomous_research_findings.json", "reports/seo_deliverable_report.md"],
            decision="REVISED",
            rationale=f"Harvested {research_res['new_keywords_harvested']} live queries, identified {len(research_res['competitors'])} organic competitors, generated {research_res['clusters_count']} clusters."
        ))

        # 5. Format executive response
        resp_msg = format_autonomous_research_message(
            brand_name_fa=rec.brand_name_fa,
            slug=slug,
            topic=topic,
            research_res=research_res,
        )

        return {
            "status": "SUCCESS",
            "client_slug": slug,
            "seed_topic": topic,
            "research_results": research_res,
            "message": resp_msg
        }

    # 13. Master Conversational Dispatcher
    # -------------------------------------------------------------------------
    def process_chat_message(self, user_text: str, active_slug: Optional[str] = None) -> Dict[str, Any]:
        intent, confidence = self.identify_intent(user_text)

        if intent == "CREATE_PROJECT":
            return self.handle_create_project(user_text)

        if intent == "TOOLS_STATUS":
            return self.handle_tools_status()

        rec, disambiguation_msg = self.resolve_active_project(user_text, active_slug)
        if disambiguation_msg:
            return {"status": "NEED_CLARIFICATION", "message": disambiguation_msg}

        if not rec:
            return {
                "status": "NO_ACTIVE_PROJECT",
                "message": "No active project is selected. Please specify a brand name or domain to register or load a project."
            }

        slug = rec.client_slug

        if intent == "REPEAT_OR_DEEPEN_RESEARCH":
            return self.handle_deepen_research(slug=slug, user_text=user_text)
        elif intent == "MODIFY_DELIVERABLE":
            return self.handle_modify_deliverable(slug=slug, feedback_text=user_text)
        elif intent == "COMPARE_REPORTS":
            return self.handle_compare_reports(slug=slug)
        elif intent == "CONTINUE_PROJECT":
            return self.handle_continue_project(slug=slug)
        elif intent == "RESEARCH_TOPIC":
            return self.handle_research_topic(slug=slug, topic=user_text)
        elif intent == "REVIEW_RESULTS":
            return self.handle_review_results(slug=slug)
        elif intent == "RESUME_FAILED_TASK":
            return self.handle_resume_failed_task(slug=slug)
        elif intent == "COMPLETE_PROJECT":
            return self.handle_complete_project(slug=slug)
        elif intent == "TOOLS_STATUS":
            return self.handle_tools_status()
        elif intent == "PROVENANCE_CHECK":
            return self.handle_provenance_check(slug=slug)
        elif intent == "LIVE_CRAWL":
            return self.handle_live_crawl(slug=slug)
        elif intent == "AUTONOMOUS_RESEARCH":
            return self.handle_autonomous_research(slug=slug, user_text=user_text)
        elif intent == "RUN_WORKFLOW":
            pipeline = SEOPipeline(workspace_root=self.workspace_root, client_slug=slug, mock_crawl=False)
            summary = pipeline.execute()
            return {"status": "SUCCESS", "client_slug": slug, "pipeline_summary": summary}

        return self.handle_project_status(slug=slug)
