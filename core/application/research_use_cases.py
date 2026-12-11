"""
Autonomous & Shared SEO Research Use Cases
"""

import csv
import json
from pathlib import Path
from typing import Dict, Any, List, Optional
from core.research.autonomous_researcher import AutonomousResearcher
from core.research.suggest_harvester import GoogleSuggestHarvester
from core.research.competitor_harvester import CompetitorHarvester
from core.research.browser_bridge import SharedToolsBrowserBridge
from core.keywords import IntentClassifier, KeywordClusterer
from core.keywords.importer import KeywordImporter, KeywordRecord
from core.db.repository import AuditRepository


class ResearchUseCases:
    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.researcher = AutonomousResearcher(workspace_root=self.workspace_root)
        self.suggest_harvester = GoogleSuggestHarvester()
        self.competitor_harvester = CompetitorHarvester()
        self.browser_bridge = SharedToolsBrowserBridge(workspace_root=self.workspace_root)
        self.audit_repo = AuditRepository(workspace_root=self.workspace_root)

    def run_keyword_research(
        self,
        client_slug: str,
        seed_topic: str,
        brand_tokens: Optional[List[str]] = None,
        max_keywords: int = 70,
        use_live_network: bool = True
    ) -> Dict[str, Any]:
        res = self.researcher.run_autonomous_research(
            client_slug=client_slug,
            seed_topic=seed_topic,
            brand_tokens=brand_tokens,
            max_keywords=max_keywords,
            use_live_network=use_live_network
        )
        self.audit_repo.log(client_slug, "APPLICATION", "RUN_KEYWORD_RESEARCH", "SUCCESS", {
            "seed_topic": seed_topic,
            "total_keywords": res.get("total_keywords"),
            "new_harvested": res.get("new_keywords_harvested"),
        })
        return res

    def expand_keyword_research(self, client_slug: str, additional_seeds: List[str]) -> Dict[str, Any]:
        results = []
        for s in additional_seeds:
            res = self.researcher.run_autonomous_research(
                client_slug=client_slug,
                seed_topic=s,
                max_keywords=30,
                use_live_network=True
            )
            results.append(res)

        # Sync updated keywords_seed.csv to SQLite keywords_bank
        try:
            from core.db.repository import KeywordsBankRepository
            csv_path = self.workspace_root / "tenants" / client_slug / "data" / "keywords_seed.csv"
            if csv_path.exists():
                records = KeywordImporter.load_from_csv(csv_path)
                bank_items = [
                    {
                        "keyword": r.keyword,
                        "search_volume": r.search_volume,
                        "cpc_usd": r.cpc_usd,
                        "intent": r.intent,
                        "target_cluster": r.target_cluster,
                        "data_provenance": r.data_provenance,
                        "source_provider": "expand_keyword_research"
                    }
                    for r in records
                ]
                KeywordsBankRepository(self.workspace_root).upsert_keywords(client_slug, bank_items)
        except Exception:
            pass

        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "seeds_expanded": additional_seeds,
            "expansion_summaries": results
        }

    def analyze_search_intent(self, keyword: str, brand_tokens: Optional[List[str]] = None) -> Dict[str, Any]:
        intent, is_uncertain, rationale = IntentClassifier.classify(keyword, brand_tokens=brand_tokens)
        return {
            "keyword": keyword,
            "intent": intent,
            "is_uncertain": is_uncertain,
            "rationale": rationale
        }

    def run_keyword_clustering(self, client_slug: str) -> Dict[str, Any]:
        csv_path = self.workspace_root / "tenants" / client_slug / "data" / "keywords_seed.csv"
        if not csv_path.exists():
            return {"status": "FAILED", "message": f"keywords_seed.csv not found for tenant '{client_slug}'"}

        records = KeywordImporter.load_from_csv(csv_path)
        records = IntentClassifier.classify_records(records)
        clusters = KeywordClusterer.cluster_keywords(records)

        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "records_count": len(records),
            "clusters_count": len(clusters),
            "clusters": [
                {
                    "cluster_id": c.cluster_id,
                    "cluster_name": c.cluster_name,
                    "primary_intent": c.primary_intent,
                    "total_volume": c.total_volume,
                    "avg_cpc": c.avg_cpc,
                    "keyword_count": c.keyword_count,
                    "sample_keywords": [k.keyword for k in c.keywords[:4]],
                    "cannibalization_warnings": c.cannibalization_warnings
                }
                for c in clusters
            ]
        }

    def run_competitor_research(self, client_slug: str, seed_query: Optional[str] = None, niche: str = "mountaineering") -> Dict[str, Any]:
        competitors = self.competitor_harvester.discover_competitors(seed_query=seed_query, niche=niche)
        brands = self.competitor_harvester.extract_niche_brand_entities(seed_query=seed_query, niche=niche)
        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "seed_query": seed_query,
            "niche": niche,
            "competitors_count": len(competitors),
            "competitors": competitors,
            "prominent_brands": brands
        }

    def run_serp_analysis(self, query: str) -> Dict[str, Any]:
        competitors = self.competitor_harvester.discover_competitors(seed_query=query)
        return {
            "query": query,
            "top_organic_results": competitors
        }

    def get_research_provenance(self, client_slug: str) -> Dict[str, Any]:
        csv_path = self.workspace_root / "tenants" / client_slug / "data" / "keywords_seed.csv"
        provenance_breakdown = {}
        total = 0
        if csv_path.exists():
            with open(csv_path, mode="r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for r in reader:
                    total += 1
                    p = r.get("data_provenance", "UNKNOWN")
                    provenance_breakdown[p] = provenance_breakdown.get(p, 0) + 1

        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "total_keywords": total,
            "provenance_breakdown": provenance_breakdown
        }

    def inspect_browser_session(self) -> Dict[str, Any]:
        """Inspects status of Chrome Remote Debugging port 9222 and active shared tool sessions."""
        return self.browser_bridge.check_cdp_status()

    def extract_page_via_cdp(self, url: str) -> Dict[str, Any]:
        """Safely extracts live web page metadata using existing authenticated Chrome CDP session."""
        return self.browser_bridge.navigate_and_extract(url)
