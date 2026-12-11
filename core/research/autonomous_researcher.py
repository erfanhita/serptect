"""
SerpTect — Autonomous Researcher Engine
Connects live Google Suggest mining, competitor discovery, and browser-bridged
shared tool session diagnostics into an integrated research workflow.
"""

import csv
import json
from pathlib import Path
from typing import Dict, Any, List, Optional

from core.keywords.advanced_analyzer import AdvancedKeywordAnalyzer
from core.keywords.clusterer import KeywordClusterer
from core.keywords.importer import KeywordRecord
from core.research.browser_bridge import SharedToolsBrowserBridge
from core.research.competitor_harvester import CompetitorHarvester
from core.research.suggest_harvester import GoogleSuggestHarvester


class AutonomousResearcher:
    """End-to-end autonomous research engine for SerpTect."""

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.suggest_harvester = GoogleSuggestHarvester()
        self.competitor_harvester = CompetitorHarvester()
        self.browser_bridge = SharedToolsBrowserBridge(workspace_root=self.workspace_root)

    def run_autonomous_research(
        self,
        client_slug: str,
        seed_topic: str,
        brand_tokens: Optional[List[str]] = None,
        max_keywords: int = 70,
        use_live_network: bool = True
    ) -> Dict[str, Any]:
        """
        Executes end-to-end research:
        1. Harvests live Google Suggest variations (transactional, commercial, informational).
        2. Discovers market competitors and brand landscape.
        3. Checks shared tools browser bridge status and loads any fallback import files.
        4. Ingests all keywords directly into tenants/<client_slug>/data/keywords_seed.csv.
        5. Saves structured findings manifest into tenants/<client_slug>/data/autonomous_research_findings.json.
        6. Runs clustering and cannibalization intelligence.
        """
        tenant_dir = self.workspace_root / "tenants" / client_slug
        data_dir = tenant_dir / "data"
        data_dir.mkdir(parents=True, exist_ok=True)

        brand_tokens = brand_tokens or []

        # 1. Google Suggest Live Mining
        suggested_records = self.suggest_harvester.harvest_keyword_universe(
            seed_topic=seed_topic,
            brand_tokens=brand_tokens,
            max_total_queries=max_keywords,
            include_modifiers=True,
            use_live_network=use_live_network
        )

        # 2. Competitor Landscape (Query-Specific Verified Organic SERP)
        competitors = self.competitor_harvester.discover_competitors(seed_query=seed_topic, niche="mountaineering")
        niche_brands = self.competitor_harvester.extract_niche_brand_entities(seed_query=seed_topic, niche="mountaineering")

        # 3. Browser Bridge Status & Fallback File Imports
        bridge_status = self.browser_bridge.check_cdp_status()
        import_records = []
        try:
            import_result = self.browser_bridge.load_fallback_import_files(client_slug)
            if import_result.get("status") == "LOADED":
                import_records = import_result.get("keywords", [])
        except Exception:
            pass

        # 4. Ingest Discovered Keywords into keywords_seed.csv
        csv_path = data_dir / "keywords_seed.csv"
        existing_keywords = set()

        if csv_path.exists():
            try:
                with open(csv_path, mode="r", encoding="utf-8-sig") as f:
                    reader = csv.DictReader(f)
                    for r in reader:
                        kw = r.get("keyword", "").strip()
                        if kw:
                            existing_keywords.add(kw)
            except Exception:
                pass

        # Write merged dataset
        all_rows = []
        if csv_path.exists():
            try:
                with open(csv_path, mode="r", encoding="utf-8-sig") as f:
                    reader = csv.DictReader(f)
                    for r in reader:
                        # Ensure provenance is never blank
                        prov = r.get("data_provenance", "").strip()
                        if not prov or prov in ["General", "None"]:
                            prov = "SYNTHETIC_FIXTURE"
                        r["data_provenance"] = prov
                        all_rows.append(r)
            except Exception:
                all_rows = []

        new_count = 0
        for rec in suggested_records:
            kw = rec["keyword"]
            if kw not in existing_keywords:
                all_rows.append({
                    "keyword": kw,
                    "search_volume": "" if rec["search_volume"] is None else str(rec["search_volume"]),
                    "cpc_usd": "" if rec["cpc_usd"] is None else str(rec["cpc_usd"]),
                    "intent": rec["intent"],
                    "target_cluster": rec.get("target_cluster", "General"),
                    "data_provenance": rec["data_provenance"],
                })
                existing_keywords.add(kw)
                new_count += 1

        for rec in import_records:
            kw = rec.get("keyword", "").strip()
            if kw and kw not in existing_keywords:
                all_rows.append({
                    "keyword": kw,
                    "search_volume": "" if rec.get("search_volume") is None else str(rec["search_volume"]),
                    "cpc_usd": "" if rec.get("cpc_usd") is None else str(rec["cpc_usd"]),
                    "intent": rec.get("intent", "INFORMATIONAL"),
                    "target_cluster": rec.get("target_cluster", "Imported"),
                    "data_provenance": rec.get("data_provenance", "THIRD_PARTY_ESTIMATE"),
                })
                existing_keywords.add(kw)
                new_count += 1

        with open(csv_path, mode="w", encoding="utf-8-sig", newline="") as f:
            fieldnames = ["keyword", "search_volume", "cpc_usd", "intent", "target_cluster", "data_provenance"]
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in all_rows:
                writer.writerow({k: r.get(k, "") for k in fieldnames})

        # 5. Build KeywordRecord list for clustering and analysis
        keyword_objs = []
        for r in all_rows:
            vol = None
            if r.get("search_volume") and r["search_volume"].strip():
                try:
                    vol = int(r["search_volume"].strip())
                except ValueError:
                    vol = None
            
            cpc = None
            if r.get("cpc_usd") and r["cpc_usd"].strip():
                try:
                    cpc = float(r["cpc_usd"].strip())
                except ValueError:
                    cpc = None

            keyword_objs.append(KeywordRecord(
                keyword=r["keyword"],
                search_volume=vol,
                cpc_usd=cpc,
                intent=r.get("intent", "INFORMATIONAL"),
                target_cluster=r.get("target_cluster", "General"),
                data_provenance=r.get("data_provenance", "FIELD_OBSERVED")
            ))

        clusters = KeywordClusterer.cluster_keywords(keyword_objs)
        adv_analysis = AdvancedKeywordAnalyzer.analyze_dataset(keyword_objs, brand_tokens=brand_tokens)

        # 6. Save Autonomous Research Findings Manifest
        findings_manifest = {
            "client_slug": client_slug,
            "seed_topic": seed_topic,
            "total_keywords_in_pool": len(all_rows),
            "newly_harvested_count": new_count,
            "imported_keywords_count": len(import_records),
            "clusters_count": len(clusters),
            "brand_keywords_count": adv_analysis["brand_keywords_count"],
            "non_brand_keywords_count": adv_analysis["non_brand_keywords_count"],
            "cannibalization_warnings_count": len(adv_analysis["cannibalization_warnings"]),
            "cannibalization_warnings": adv_analysis["cannibalization_warnings"],
            "competitors_identified": [
                {
                    "domain": c["domain"],
                    "brand_name_fa": c["brand_name_fa"],
                    "ranking_url": c.get("ranking_url", ""),
                    "detection_method": c.get("detection_method", ""),
                    "organic_rank_tier": c.get("organic_rank_tier", ""),
                    "verification_note": c.get("verification_note", "")
                }
                for c in competitors
            ],
            "niche_brands_identified": niche_brands,
            "browser_bridge_status": bridge_status["status"],
            "data_provenance_summary": {
                "FIELD_OBSERVED": len([r for r in all_rows if r.get("data_provenance") == "FIELD_OBSERVED"]),
                "SYNTHETIC_FIXTURE": len([r for r in all_rows if r.get("data_provenance") == "SYNTHETIC_FIXTURE"]),
                "THIRD_PARTY_ESTIMATE": len([r for r in all_rows if r.get("data_provenance") == "THIRD_PARTY_ESTIMATE"]),
            }
        }

        manifest_path = data_dir / "autonomous_research_findings.json"
        with open(manifest_path, mode="w", encoding="utf-8") as f:
            json.dump(findings_manifest, f, ensure_ascii=False, indent=2)

        return {
            "status": "SUCCESS",
            "seed_topic": seed_topic,
            "total_keywords": len(all_rows),
            "new_keywords_harvested": new_count,
            "clusters_count": len(clusters),
            "clusters": [
                {
                    "cluster_id": c.cluster_id,
                    "cluster_name": c.cluster_name,
                    "primary_intent": c.primary_intent,
                    "keyword_count": c.keyword_count,
                    "sample_keywords": [k.keyword for k in c.keywords[:5]],
                }
                for c in clusters
            ],
            "competitors": competitors,
            "niche_brands": niche_brands,
            "browser_bridge": bridge_status,
            "cannibalization_warnings": adv_analysis["cannibalization_warnings"],
            "csv_path": str(csv_path),
            "manifest_path": str(manifest_path),
        }
