#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SerpTect — Page Architecture Engine Integration Bridge

Connects a configured external Page Architecture rule engine (`page_architecture_engine.py`,
via `SERPTECT_PAGE_ARCH_ENGINE_DIR`) to SerpTect repositories
(`KeywordsBankRepository`, `KeywordMappingRepository`, `TenantRepository`,
`ProjectRepository`, `ArtifactRepository`, `AuditRepository`,
`ChangeHistoryRepository`, and `QAEngine`).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

_ENGINE_DIR = (os.environ.get("SERPTECT_PAGE_ARCH_ENGINE_DIR") or os.environ.get("SEO_FACTORY_PAGE_ARCH_ENGINE_DIR") or "").strip()
GLOBAL_SKILL_ENGINE_PATH = (Path(_ENGINE_DIR) / "page_architecture_engine.py") if _ENGINE_DIR else None

from core.db.repository import (
    ArtifactRepository,
    AuditRepository,
    ChangeHistoryRepository,
    KeywordMappingRepository,
    KeywordsBankRepository,
    ProjectRepository,
    TenantRepository,
)
from core.management.qa_engine import QAEngine


def _load_global_skill_engine():
    if GLOBAL_SKILL_ENGINE_PATH is None or not GLOBAL_SKILL_ENGINE_PATH.exists():
        raise FileNotFoundError(
            "External page architecture engine not configured. Set SERPTECT_PAGE_ARCH_ENGINE_DIR."
        )
    spec = importlib.util.spec_from_file_location(
        "page_architecture_engine", str(GLOBAL_SKILL_ENGINE_PATH)
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load module spec from {GLOBAL_SKILL_ENGINE_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _parse_confidence_float(conf_str: str) -> float:
    m = re.search(r"([0-9]+\.[0-9]+)", str(conf_str))
    return float(m.group(1)) if m else 0.80


def _infer_page_type(record: Dict[str, Any]) -> str:
    level = int(record.get("Level") or 1)
    intent = str(record.get("Search Intent") or "INFORMATIONAL").upper()
    brand = str(record.get("Brand") or "NONE")
    location = str(record.get("Location") or "NONE")
    if brand != "NONE" and level >= 2:
        return "BRAND_CATEGORY_PAGE"
    if location != "NONE" and level >= 2:
        return "LOCAL_LANDING_PAGE"
    if intent == "TRANSACTIONAL":
        return "CATEGORY_HUB_PAGE" if level == 1 else "PRODUCT_OR_SERVICE_PAGE"
    if intent == "COMMERCIAL":
        return "COMMERCIAL_COMPARISON_PAGE"
    if intent == "NAVIGATIONAL":
        return "BRAND_NAVIGATION_PAGE"
    return "PILLAR_GUIDE_PAGE" if level == 1 else "CLUSTER_ARTICLE_PAGE"


def run_tenant_page_architecture(
    tenant_slug: str,
    workspace_root: Path = WORKSPACE_ROOT,
    enrichment_payload: Optional[Dict[str, Any]] = None,
    output_dir: Optional[Path] = None,
    sync_db: bool = True,
) -> Dict[str, Any]:
    """
    Executes `page-architecture-keyword-targeting` (v1.0.0) for a single isolated tenant.
    """
    clean_slug = tenant_slug.lower().strip()
    enrichment_payload = enrichment_payload or {}

    # 1. Verify Read-Only Integrity of Canonical Global Skill (v1.0.0)
    engine_mod = _load_global_skill_engine()
    integrity_info = engine_mod.verify_skill_integrity()

    tenant_repo = TenantRepository(workspace_root=workspace_root)
    project_repo = ProjectRepository(workspace_root=workspace_root)
    kw_repo = KeywordsBankRepository(workspace_root=workspace_root)
    mapping_repo = KeywordMappingRepository(workspace_root=workspace_root)
    artifact_repo = ArtifactRepository(workspace_root=workspace_root)
    change_repo = ChangeHistoryRepository(workspace_root=workspace_root)
    audit_repo = AuditRepository(workspace_root=workspace_root)

    tenant = tenant_repo.get(clean_slug)
    if not tenant:
        raise ValueError(
            f"Tenant '{clean_slug}' is not registered in SerpTect."
        )

    projects = project_repo.get_by_tenant(clean_slug) or []
    project_id = (
        projects[0]["project_id"] if projects else f"prj_{clean_slug}_001"
    )
    domain = (
        enrichment_payload.get("domain")
        or tenant.get("primary_domain")
        or f"https://{clean_slug}.example.com"
    )

    # 2. Reuse Existing Keyword Research from `keywords_bank` (Section 5 rule)
    db_keywords = kw_repo.get_keywords(clean_slug, min_volume=0, limit=1000)
    db_mappings = mapping_repo.list_mappings(clean_slug, project_id=project_id)
    if not db_mappings:
        db_mappings = mapping_repo.list_mappings(clean_slug)

    existing_map_by_kw: Dict[str, Dict[str, Any]] = {}
    existing_pages_map: Dict[str, Dict[str, Any]] = {}

    for m in db_mappings:
        pk = (m.get("primary_keyword") or "").strip()
        if pk:
            existing_map_by_kw[pk.lower()] = m
        cur_url = m.get("current_ranking_url") or (
            m.get("target_url")
            if m.get("status") in ("APPROVED", "IMPLEMENTED")
            else None
        )
        if cur_url:
            existing_pages_map[cur_url] = {
                "url": cur_url,
                "target_keyword": pk,
                "clicks": int(m.get("gsc_clicks") or 0),
                "impressions": int(m.get("gsc_impressions") or 0),
                "ctr": float(m.get("gsc_ctr") or 0.0),
                "average_position": float(m.get("gsc_position") or 0.0),
                "indexable": True,
                "has_seo_value": m.get("status") in ("APPROVED", "IMPLEMENTED"),
            }

    # Merge explicit existing_pages from enrichment payload (e.g., crawl/GSC snapshot)
    for ep in enrichment_payload.get("existing_pages", []):
        u = (ep.get("url") or "").strip()
        if u:
            merged_ep = dict(existing_pages_map.get(u, {}))
            merged_ep.update(ep)
            existing_pages_map[u] = merged_ep

    # Build combined keyword input preserving DB research + enrichment annotations
    enrichment_kw_by_key: Dict[str, Dict[str, Any]] = {}
    for ekw in enrichment_payload.get("keywords", []):
        k_txt = (ekw.get("keyword") or ekw.get("primary_keyword") or "").strip()
        if k_txt:
            enrichment_kw_by_key[engine_mod._normalize_key(k_txt)] = ekw

    combined_keywords: List[Dict[str, Any]] = []
    seen_keys = set()

    for k in db_keywords:
        kw_text = (k.get("keyword") or "").strip()
        if not kw_text:
            continue
        k_norm = engine_mod._normalize_key(kw_text)
        seen_keys.add(k_norm)

        intent_raw = (k.get("intent") or "INFORMATIONAL").upper()
        if intent_raw == "UNKNOWN":
            intent_raw = "COMMERCIAL" if ("buy" in kw_text.lower() or "price" in kw_text.lower() or "\u0642\u06cc\u0645\u062a" in kw_text or "\u062e\u0631\u06cc\u062f" in kw_text) else "INFORMATIONAL"

        cluster_val = k.get("target_cluster") or ""
        if cluster_val.startswith("CLUST-") or cluster_val == "UNASSIGNED":
            cluster_val = ""

        prev_m = existing_map_by_kw.get(kw_text.lower(), {})
        existing_u = prev_m.get("current_ranking_url") or (
            prev_m.get("target_url")
            if prev_m.get("status") in ("APPROVED", "IMPLEMENTED")
            else ""
        )

        merged_kw: Dict[str, Any] = {
            "keyword": kw_text,
            "search_volume": int(k.get("search_volume") or 0),
            "data_provenance": k.get("data_provenance") or "THIRD_PARTY_ESTIMATE",
            "search_intent": intent_raw,
            "category": cluster_val,
            "existing_url": existing_u or "",
        }
        if k_norm in enrichment_kw_by_key:
            merged_kw.update(enrichment_kw_by_key[k_norm])
        combined_keywords.append(merged_kw)

    for k_norm, ekw in enrichment_kw_by_key.items():
        if k_norm not in seen_keys:
            combined_keywords.append(ekw)

    # Extract taxonomy from tenant business profile + enrichment payload
    profile = tenant.get("profile") or {}
    bp = profile.get("business_profile") or profile
    default_categories = bp.get("priority_products_or_services") or []
    taxonomy = dict(enrichment_payload.get("taxonomy") or {})
    if default_categories and "categories" not in taxonomy:
        taxonomy["categories"] = list(default_categories)

    # 3. Execute 12-Step PageArchitectureEngine
    engine = engine_mod.PageArchitectureEngine(verify_integrity=True)
    arch_result = engine.build_architecture(
        domain=domain,
        keywords=combined_keywords,
        existing_pages=list(existing_pages_map.values()),
        taxonomy=taxonomy,
    )

    resolved_out_dir = output_dir or (
        workspace_root / "outputs" / "page_architecture" / clean_slug
    )
    artifact_paths = engine.export_bundle(arch_result, resolved_out_dir)

    # 4. Sync with SerpTect SQLite (`keyword_mappings`, `artifacts`, `change_history`, `audit_logs`)
    synced_mappings_count = 0
    if sync_db:
        for rec in arch_result["records"]:
            if rec["Page Action"] in ("REMOVE", "NOINDEX") or rec["Proposed URL"] == "NONE":
                continue

            pk = rec["Primary Keyword"]
            prev = existing_map_by_kw.get(pk.lower())
            status_val = "SUGGESTED"
            if prev and prev.get("status") in ("APPROVED", "IMPLEMENTED"):
                if prev.get("target_url") == rec["Proposed URL"]:
                    status_val = prev["status"]
                else:
                    status_val = "REVIEW_REQUIRED"

            sec_list = (
                [s.strip() for s in rec["Secondary Keywords"].split(";") if s.strip() and s.strip() != "NONE"]
            )
            vol_match = re.search(r"Volume=(\d+)", rec["Decision Reason"])
            vol_val = int(vol_match.group(1)) if vol_match else 0

            evidence_summary = (
                f"[skill=page-architecture-keyword-targeting@{integrity_info['version']}] "
                f"PageID={rec['Page ID']} | Level={rec['Level']} | Parent={rec['Parent Page']} | "
                f"Action={rec['Page Action']} | SERP={rec['SERP Evidence']} | Reason={rec['Decision Reason']}"
            )

            mapping_repo.upsert_mapping(
                tenant_slug=clean_slug,
                project_id=project_id,
                primary_keyword=pk,
                target_url=rec["Proposed URL"],
                recommended_page_type=_infer_page_type(rec),
                search_intent=rec["Search Intent"],
                search_volume=vol_val,
                volume_source="THIRD_PARTY_ESTIMATE",
                cluster_id=rec["Parent Page"] if rec["Parent Page"] != "ROOT" else rec["Page ID"],
                secondary_keywords=sec_list,
                current_ranking_url=rec["Existing URL"] if rec["Existing URL"] != "NONE" else None,
                cannibalization_risk="LOW",
                confidence=_parse_confidence_float(rec["Confidence"]),
                evidence=evidence_summary,
                status=status_val,
                notes=f"Brand={rec['Brand']} | Location={rec['Location']} | Attributes={rec['Attributes']}",
            )
            synced_mappings_count += 1

        # Record versioned artifact in `artifacts` table
        csv_bytes = Path(artifact_paths["csv"]).read_bytes()
        csv_hash = hashlib.sha256(csv_bytes).hexdigest()
        latest_art = artifact_repo.get_latest_version(clean_slug, "PAGE_ARCHITECTURE_21_FIELDS")
        next_ver = (int(latest_art["version"]) + 1) if latest_art else 1
        parent_ver = int(latest_art["version"]) if latest_art else None

        artifact_repo.record_artifact(
            tenant_slug=clean_slug,
            project_id=project_id,
            artifact_type="PAGE_ARCHITECTURE_21_FIELDS",
            file_path=artifact_paths["csv"],
            content_hash=csv_hash,
            version=next_ver,
            change_summary=(
                f"Generated 21-field Page Architecture via global skill "
                f"page-architecture-keyword-targeting@{integrity_info['version']} "
                f"({arch_result['summary']['total_pages']} pages, max Level {arch_result['summary']['max_hierarchy_depth']})."
            ),
            parent_version=parent_ver,
        )

        change_repo.record_event(
            tenant_slug=clean_slug,
            project_id=project_id,
            event_type="PAGE_ARCHITECTURE_GENERATED",
            object_type="PAGE_ARCHITECTURE",
            object_id=f"arch_v{next_ver}",
            actor="SERPTECT_ENGINE",
            previous_value={"previous_version": parent_ver},
            new_value={
                "skill_version": integrity_info["version"],
                "total_pages": arch_result["summary"]["total_pages"],
                "max_hierarchy_depth": arch_result["summary"]["max_hierarchy_depth"],
                "synced_mappings": synced_mappings_count,
            },
            source="GLOBAL_SKILL_PAGE_ARCHITECTURE_V1",
        )

    # 5. Run SerpTect QA Gate on Keyword Targeting
    final_mappings = (
        mapping_repo.list_mappings(clean_slug, project_id=project_id)
        if sync_db
        else [
            {
                "primary_keyword": r["Primary Keyword"],
                "target_url": r["Proposed URL"] if r["Proposed URL"] != "NONE" else None,
                "status": "SUGGESTED",
            }
            for r in arch_result["records"]
            if r["Page Action"] not in ("REMOVE", "NOINDEX")
        ]
    )
    qa_report = QAEngine.audit_keyword_targeting(final_mappings)

    audit_repo.log(
        tenant_slug=clean_slug,
        actor="PAGE_ARCHITECTURE_BRIDGE",
        action="PAGE_ARCHITECTURE_SKILL_EXECUTED",
        status="SUCCESS",
        details={
            "skill_name": integrity_info["skill_name"],
            "skill_version": integrity_info["version"],
            "access_mode": integrity_info["access_mode"],
            "skill_sha256": integrity_info["sha256"],
            "reused_db_keywords": len(db_keywords),
            "summary": arch_result["summary"],
            "synced_mappings_count": synced_mappings_count,
            "qa_passed": qa_report["passed"],
            "artifacts": artifact_paths,
        },
    )

    return {
        "status": "SUCCESS",
        "tenant_slug": clean_slug,
        "project_id": project_id,
        "domain": domain,
        "skill_integrity": integrity_info,
        "reused_db_keywords_count": len(db_keywords),
        "summary": arch_result["summary"],
        "synced_mappings_count": synced_mappings_count,
        "qa_targeting_audit": qa_report,
        "artifacts": artifact_paths,
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Run global page-architecture-keyword-targeting (v1.0.0) for an SerpTect tenant."
    )
    parser.add_argument(
        "--tenant",
        required=True,
        help="Target tenant_slug registered in SerpTect.",
    )
    parser.add_argument(
        "--enrichment-json",
        type=str,
        default=None,
        help="Optional JSON file containing SERP observations, existing page crawl/GSC metrics, or taxonomy.",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Optional output directory (defaults to outputs/page_architecture/<tenant_slug>/).",
    )
    parser.add_argument(
        "--no-sync-db",
        action="store_true",
        help="Preview architecture outputs without writing to SQLite keyword_mappings.",
    )
    args = parser.parse_args()

    enrichment = None
    if args.enrichment_json:
        enrichment = json.loads(
            Path(args.enrichment_json).read_text(encoding="utf-8")
        )

    out_dir = Path(args.output_dir) if args.output_dir else None
    res = run_tenant_page_architecture(
        tenant_slug=args.tenant,
        enrichment_payload=enrichment,
        output_dir=out_dir,
        sync_db=not args.no_sync_db,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

