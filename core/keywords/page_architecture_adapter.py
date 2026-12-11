"""
SerpTect — Page Architecture & Canonical Keyword Targeting Adapter
Integrates the canonical deterministic engine `page_architecture_engine.py` (v1.0.0)
with tenant workspaces, database repositories (KeywordMappingRepository, TaskRepository),
and deliverable reporting pipelines.
Strictly preserves the 5 core conditions, 4 separation axes, and 21 mandatory output fields.
"""

import csv
import json
import logging
import sys
import urllib.parse
from pathlib import Path
from typing import Dict, Any, List, Optional, Callable

from core.db.connection import resolve_env_value
from core.providers.provenance import DataProvenance
from core.db.repository import KeywordMappingRepository, TaskRepository

logger = logging.getLogger(__name__)

# Register optional external canonical engine script directory via env var if configured
_ENV_ENGINE_DIR = resolve_env_value("SERPTECT_PAGE_ARCH_ENGINE_DIR").strip()
CANONICAL_ENGINE_DIR = Path(_ENV_ENGINE_DIR) if _ENV_ENGINE_DIR else None
if CANONICAL_ENGINE_DIR and CANONICAL_ENGINE_DIR.exists() and str(CANONICAL_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(CANONICAL_ENGINE_DIR))


class PageArchitectureAdapter:
    """Bridges SerpTect tenant workflows with the global Page Architecture engine."""

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.mapping_repo = KeywordMappingRepository(workspace_root=self.workspace_root)
        self.task_repo = TaskRepository(workspace_root=self.workspace_root)

    @staticmethod
    def resolve_serp_evidence_for_keyword(
        keyword: str,
        live_serp_results: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Analyzes verified organic ranking results for Rule 1 (SERP Evidence Priority #1).
        Detects if at least one competitor has a dedicated landing page where the query
        is targeted in SEO Title or URL slug.
        Zero hallucination: Never creates fake competitor URLs or synthetic rankings.
        """
        if not live_serp_results:
            return {
                "has_dedicated_page": False,
                "note": "No live SERP query results provided; evaluated analytically via Rules 2–5."
            }

        import re
        clean_kw = keyword.strip().lower()
        kw_tokens = set(re.findall(r"[\w\u0600-\u06FF]+", clean_kw))
        substantive_tokens = {t for t in kw_tokens if len(t) > 2}

        for item in live_serp_results:
            url = item.get("ranking_url") or item.get("url") or ""
            title = item.get("content_focus") or item.get("title") or ""
            if not url:
                continue

            parsed = urllib.parse.urlparse(url)
            path = parsed.path.strip("/")
            # Root homepage is not a dedicated page for a sub-topic query
            if not path or path == "":
                continue

            clean_url = url.lower()
            clean_title = title.lower()
            title_tokens = set(re.findall(r"[\w\u0600-\u06FF]+", clean_title))
            url_tokens = set(re.findall(r"[\w\u0600-\u06FF]+", urllib.parse.unquote(path).replace("-", " ").replace("_", " ")))

            overlap_title = substantive_tokens.intersection(title_tokens)
            overlap_url = substantive_tokens.intersection(url_tokens)

            # Rule 1 criteria: Keyword is the main topic in Title or dedicated URL slug
            if len(substantive_tokens) > 0 and (
                len(overlap_title) >= min(2, len(substantive_tokens)) or
                len(overlap_url) >= min(2, len(substantive_tokens)) or
                clean_kw in clean_title or
                clean_kw in urllib.parse.unquote(clean_url)
            ):
                return {
                    "has_dedicated_page": True,
                    "competitor_url": url,
                    "competitor_title": title or "Dedicated Landing Page",
                    "target_keyword": keyword,
                    "data_provenance": item.get("data_provenance", DataProvenance.FIELD_OBSERVED.value),
                    "note": f"Dedicated competitor page observed in SERP: {url} | Title: {title}"
                }

        return {
            "has_dedicated_page": False,
            "note": f"Live SERP checked ({len(live_serp_results)} results); no dedicated competitor page found for '{keyword}'."
        }

    def run_architecture_pipeline(
        self,
        client_slug: str,
        domain: str,
        keywords: List[Dict[str, Any]],
        existing_pages: Optional[List[Dict[str, Any]]] = None,
        taxonomy: Optional[Dict[str, List[str]]] = None,
        sync_to_db: bool = True,
        create_tasks: bool = True,
        default_mapping_status: str = "SUGGESTED"
    ) -> Dict[str, Any]:
        """
        Executes canonical 12-step decision order, generates 21-field architecture output,
        writes reports/page_architecture_mapping.csv, and syncs to tenant database.
        """
        try:
            import page_architecture_engine as pae
        except ImportError:
            from core.keywords import default_architecture_engine as pae

        engine = pae.PageArchitectureEngine(verify_integrity=True)

        # Ensure honest SERP evidence for every keyword (Rule 1 enforcement with zero fabrication)
        resolved_keywords = []
        for kw in keywords:
            kw_copy = dict(kw)
            if not kw_copy.get("serp_evidence"):
                live_res = kw_copy.get("live_serp_results")
                kw_copy["serp_evidence"] = self.resolve_serp_evidence_for_keyword(
                    keyword=kw_copy.get("keyword", ""),
                    live_serp_results=live_res
                )
            resolved_keywords.append(kw_copy)

        arch_result = engine.build_architecture(
            domain=domain,
            keywords=resolved_keywords,
            existing_pages=existing_pages or [],
            taxonomy=taxonomy or {}
        )

        records = arch_result.get("records", [])
        summary = arch_result.get("summary", {})

        tenant_dir = self.workspace_root / "tenants" / client_slug
        reports_dir = tenant_dir / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)

        # 1. Export canonical 21-field CSV
        csv_path = reports_dir / "page_architecture_mapping.csv"
        csv_content = engine.to_csv(records)
        csv_path.write_text(csv_content, encoding="utf-8-sig")

        # 2. Sync to tenant SQLite database (KeywordMappingRepository)
        synced_count = 0
        if sync_to_db and records:
            for rec in records:
                try:
                    primary_kw = rec.get("Primary Keyword") or rec.get("Page Name", "")
                    target_url = rec.get("Proposed URL") or rec.get("Existing URL")
                    existing_url = rec.get("Existing URL")
                    page_action = rec.get("Page Action", "CREATE")
                    intent = rec.get("Search Intent", "INFORMATIONAL")
                    level = rec.get("Level", 1)
                    prio = rec.get("Priority", "MEDIUM")

                    mapping_status = default_mapping_status

                    # Parse search volume from raw input if available
                    vol = 0
                    for k in keywords:
                        if k.get("keyword") == primary_kw:
                            vol = int(k.get("search_volume") or 0)
                            break

                    sec_raw = rec.get("Secondary Keywords", "")
                    sec_list = [s.strip() for s in sec_raw.split(";") if s.strip() and s.strip() != "NONE"]

                    # Pack all 21 canonical fields into structured notes JSON for Web UI and API consumption
                    notes_payload = {
                        "page_id": rec.get("Page ID"),
                        "page_name": rec.get("Page Name"),
                        "parent_page": rec.get("Parent Page"),
                        "child_pages": rec.get("Child Pages"),
                        "level": level,
                        "brand": rec.get("Brand"),
                        "location": rec.get("Location"),
                        "attributes": rec.get("Attributes"),
                        "page_action": page_action,
                        "serp_evidence": rec.get("SERP Evidence"),
                        "conversion_potential": rec.get("Conversion Potential"),
                        "ctr_opportunity": rec.get("CTR Opportunity"),
                        "future_value": rec.get("Future Value"),
                        "decision_reason": rec.get("Decision Reason"),
                        "priority": prio,
                        "confidence": rec.get("Confidence"),
                    }

                    self.mapping_repo.upsert_mapping(
                        tenant_slug=client_slug,
                        project_id=f"prj_{client_slug}",
                        primary_keyword=primary_kw,
                        target_url=target_url,
                        current_ranking_url=existing_url if existing_url != "NONE" else None,
                        recommended_page_type=f"LEVEL_{level}_{rec.get('Page Name')}",
                        search_intent=intent,
                        search_volume=vol,
                        secondary_keywords=sec_list,
                        volume_source=DataProvenance.FIELD_OBSERVED.value,
                        cannibalization_risk="LOW",
                        evidence=f"Action: {page_action} | SERP Evidence: {rec.get('SERP Evidence')} | Decision: {rec.get('Decision Reason')}",
                        status=mapping_status,
                        notes=json.dumps(notes_payload, ensure_ascii=False)
                    )
                    synced_count += 1
                except Exception as e:
                    logger.warning("Failed to sync architecture record to DB: %s", e)

        # 3. Create actionable SEO implementation tasks (TaskRepository)
        created_tasks_count = 0
        if create_tasks and records:
            for rec in records:
                action = rec.get("Page Action")
                page_name = rec.get("Page Name")
                target_url = rec.get("Proposed URL") or rec.get("Existing URL")

                if action in {"CREATE", "SPLIT", "OPTIMIZE", "REDIRECT"}:
                    task_title = f"[{action}] Implement architecture page: {page_name}"
                    task_desc = (
                        f"Primary Keyword: {rec.get('Primary Keyword')}\n"
                        f"Target URL: {target_url}\n"
                        f"Hierarchy Level: Level {rec.get('Level')}\n"
                        f"Decision Reason: {rec.get('Decision Reason')}\n"
                        f"SERP Evidence: {rec.get('SERP Evidence')}"
                    )
                    prio = rec.get("Priority", "P2")
                    impact = 9 if prio in ("P1", "HIGH") else (7 if prio in ("P2", "MEDIUM") else 5)
                    confidence = 8
                    ease = 6

                    try:
                        self.task_repo.create_task(
                            tenant_slug=client_slug,
                            project_id=f"prj_{client_slug}",
                            title=task_title,
                            category="ARCHITECTURE",
                            description=task_desc,
                            priority="HIGH" if prio in ("P1", "HIGH") else "MEDIUM",
                            impact=impact,
                            effort=3,
                            confidence=confidence
                        )
                        created_tasks_count += 1
                    except Exception as e:
                        logger.warning("Failed to create task for architecture record: %s", e)

        # 4. Build Standardized Deliverable Workbooks (Commercial Master Map & Blog Strategy)
        deliverables_info = {}
        try:
            from core.keywords.targeting_matrix_engine import TargetingMatrixEngine
            matrix_engine = TargetingMatrixEngine(tenant_slug=client_slug, workspace_root=self.workspace_root)
            deliverables_info = matrix_engine.build_and_export_deliverables()
        except Exception as e:
            logger.warning("TargetingMatrixEngine deliverable generation notice: %s", e)

        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "domain": domain,
            "total_pages_planned": len(records),
            "csv_path": str(csv_path),
            "synced_db_mappings": synced_count,
            "created_tasks_count": created_tasks_count,
            "deliverables": deliverables_info,
            "summary": summary,
            "records": records,
            "skill_integrity": arch_result.get("skill_integrity", {}),
            "data_provenance": DataProvenance.FIELD_OBSERVED.value
        }
