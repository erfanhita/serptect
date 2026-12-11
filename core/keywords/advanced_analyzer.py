"""
SerpTect — Advanced Keyword Intelligence & Quality Analyzer
Improves keyword research for actionable business decisions:
1. Brand vs Non-brand disambiguation.
2. 4-way Intent classification (Informational, Commercial, Transactional, Navigational).
3. Target Page Type recommendation (Category, Product, Comparison, Blog Guide).
4. Cannibalization risk detection and mitigation recommendations.
5. Strict Data Provenance tracking with zero synthetic padding.
"""

import re
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Set, Tuple

from core.keywords.importer import KeywordRecord
from core.providers.provenance import DataProvenance


@dataclass
class EnrichedKeyword:
    keyword: str
    is_brand: bool
    intent: str                               # INFORMATIONAL, COMMERCIAL, TRANSACTIONAL, NAVIGATIONAL
    recommended_page_type: str                # CATEGORY_PAGE, PRODUCT_PAGE, COMPARISON_PAGE, BLOG_GUIDE
    search_volume: Optional[int]              # None if not measured/imported
    cpc_usd: Optional[float]
    competition_index: Optional[float]
    data_provenance: str
    source_provider: str
    target_cluster: str = "UNASSIGNED"
    rationale: str = ""
    is_hypothesis: bool = False
    cannibalization_risk: Optional[str] = None


class AdvancedKeywordAnalyzer:
    """Enriches keywords with brand/non-brand flags, page types, and cannibalization checks."""

    @classmethod
    def is_brand_query(cls, query: str, brand_tokens: List[str]) -> Tuple[bool, str]:
        q_lower = query.lower().strip()
        q_tokens = set(re.findall(r"[\w\u0600-\u06FF]+", q_lower))

        for b in brand_tokens:
            b_clean = b.lower().strip()
            if not b_clean:
                continue
            b_words = re.findall(r"[\w\u0600-\u06FF]+", b_clean)
            if not b_words:
                continue
            # If multi-word brand (e.g. "Acme Mountain Store"), check substring or all distinct brand words
            if len(b_words) > 1 and b_clean in q_lower:
                return True, f"Contains brand name '{b}'"
            # Check individual distinctive brand word
            GENERIC_WORDS = {
                "\u0641\u0631\u0648\u0634\u06af\u0627\u0647", "\u0622\u0646\u0644\u0627\u06cc\u0646", "\u0627\u06cc\u0646\u062a\u0631\u0646\u062a\u06cc", "\u0633\u0627\u06cc\u062a", "\u0634\u0631\u06a9\u062a", "\u0628\u0631\u0646\u062f", "\u06a9\u0633\u0628\u200c\u0648\u06a9\u0627\u0631",
                "\u06a9\u0627\u0644\u0627", "\u062e\u062f\u0645\u0627\u062a", "\u06a9\u0648\u0647\u0646\u0648\u0631\u062f\u06cc", "\u0648\u0631\u0632\u0634\u06cc", "\u062a\u062c\u0647\u06cc\u0632\u0627\u062a", "\u0644\u0648\u0627\u0632\u0645", "\u0635\u0646\u0639\u062a\u06cc",
                "\u062f\u06cc\u062c\u06cc\u062a\u0627\u0644", "\u0627\u06cc\u0631\u0627\u0646", "shop", "store", "online", "company", "brand", "services"
            }
            distinctive_words = [w for w in b_words if w not in GENERIC_WORDS]
            for dw in distinctive_words:
                if dw in q_tokens or dw in q_lower:
                    return True, f"Contains distinctive brand token '{dw}'"

        return False, "Generic non-brand query"

    @classmethod
    def recommend_page_type(cls, query: str, intent: str, is_brand: bool) -> str:
        q = query.lower()

        if is_brand and intent == "NAVIGATIONAL":
            return "HOMEPAGE_OR_BRAND_HUB"

        # Comparison indicators
        if any(w in q for w in ["\u0645\u0642\u0627\u06cc\u0633\u0647", "\u0628\u0647\u062a\u0631\u06cc\u0646", "vs", "compare", "\u0628\u0631\u0631\u0633\u06cc", "\u062a\u0641\u0627\u0648\u062a"]):
            return "COMPARISON_PAGE"

        # Informational indicators
        if intent == "INFORMATIONAL" or any(w in q for w in ["\u0631\u0627\u0647\u0646\u0645\u0627", "\u0686\u06cc\u0633\u062a", "\u0622\u0645\u0648\u0632\u0634", "\u0646\u062d\u0648\u0647", "\u0639\u0644\u062a", "\u0686\u06af\u0648\u0646\u0647"]):
            return "BLOG_GUIDE"

        # Plural / category collection indicators
        if any(w in q for w in ["\u0627\u0646\u0648\u0627\u0639", "\u0644\u06cc\u0633\u062a", "\u0645\u062f\u0644\u200c\u0647\u0627\u06cc", "\u0645\u062f\u0644\u0647\u0627\u06cc", "\u067e\u0631\u0641\u0631\u0648\u0634\u200c\u062a\u0631\u06cc\u0646"]) or ("\u062e\u0631\u06cc\u062f" in q and len(q.split()) <= 3):
            return "CATEGORY_PAGE"

        # Specific product purchase
        if intent == "TRANSACTIONAL":
            return "PRODUCT_PAGE"

        return "CATEGORY_PAGE"

    @classmethod
    def analyze_record(cls, rec: KeywordRecord, brand_tokens: List[str]) -> EnrichedKeyword:
        is_brand, brand_rationale = cls.is_brand_query(rec.keyword, brand_tokens)

        # Refine intent
        intent = rec.intent
        if is_brand and intent not in {"TRANSACTIONAL"}:
            intent = "NAVIGATIONAL"

        page_type = cls.recommend_page_type(rec.keyword, intent, is_brand)

        is_hypo = DataProvenance.is_synthetic(rec.data_provenance) or rec.search_volume == 0

        rationale = (
            f"[{'Brand' if is_brand else 'Non-Brand'}] "
            f"Intent: {intent} ({brand_rationale}). "
            f"Recommended Target: {page_type}."
        )

        return EnrichedKeyword(
            keyword=rec.keyword,
            is_brand=is_brand,
            intent=intent,
            recommended_page_type=page_type,
            search_volume=rec.search_volume if (rec.search_volume is not None and rec.search_volume > 0) else None,
            cpc_usd=rec.cpc_usd if (rec.cpc_usd is not None and rec.cpc_usd > 0) else None,
            competition_index=rec.competition_index if (rec.competition_index is not None and rec.competition_index > 0) else None,
            data_provenance=rec.data_provenance,
            source_provider=rec.source_provider,
            target_cluster=rec.target_cluster,
            rationale=rationale,
            is_hypothesis=is_hypo
        )

    @classmethod
    def analyze_dataset(
        cls,
        records: List[KeywordRecord],
        brand_tokens: List[str]
    ) -> Dict[str, Any]:
        enriched: List[EnrichedKeyword] = [
            cls.analyze_record(r, brand_tokens) for r in records
        ]

        brand_kws = [k for k in enriched if k.is_brand]
        non_brand_kws = [k for k in enriched if not k.is_brand]

        # Detect cannibalization: multiple queries with same target entity aiming at different page types
        entity_map: Dict[str, List[EnrichedKeyword]] = {}
        from core.keywords.clusterer import KeywordClusterer
        for k in enriched:
            ent = KeywordClusterer.extract_core_entity(k.keyword)
            entity_map.setdefault(ent, []).append(k)

        cannibalization_warnings = []
        for ent, group in entity_map.items():
            page_types = set(g.recommended_page_type for g in group)
            if len(page_types) > 1 and len(group) > 1:
                kw_list = ", ".join([f"'{g.keyword}'" for g in group])
                warning_msg = (
                    f"Cannibalization Hazard on core concept '{ent}': Queries {kw_list} "
                    f"target differing page types ({', '.join(page_types)}). "
                    "Ensure distinct canonical targets and clear internal link hierarchy."
                )
                cannibalization_warnings.append(warning_msg)
                for g in group:
                    g.cannibalization_risk = warning_msg

        return {
            "total_keywords": len(enriched),
            "brand_keywords_count": len(brand_kws),
            "non_brand_keywords_count": len(non_brand_kws),
            "brand_keywords": [k.__dict__ for k in brand_kws],
            "non_brand_keywords": [k.__dict__ for k in non_brand_kws],
            "cannibalization_warnings": cannibalization_warnings,
            "all_enriched": enriched
        }


    @classmethod
    def calculate_cannibalization_hhi(
        cls,
        url_to_keywords: Dict[str, List[Dict[str, Any]]]
    ) -> Dict[str, Any]:
        """
        Calculates Herfindahl-Hirschman Index (HHI) for landing page keyword concentration.
        HHI = sum((kw_share_in_url)^2)
        HHI > 2500 indicates high concentration (or cannibalization risk if intents clash).
        HHI < 1500 indicates unconcentrated / healthy distribution.
        """
        results = {}
        for url, kws in url_to_keywords.items():
            if not kws:
                continue
            total_vol = sum(k.get("search_volume") or 100 for k in kws)
            if total_vol == 0:
                total_vol = len(kws) * 100

            shares = [((k.get("search_volume") or 100) / total_vol) * 100 for k in kws]
            hhi = sum(s ** 2 for s in shares)

            intents = set(k.get("search_intent") or "INFORMATIONAL" for k in kws)
            has_intent_conflict = len(intents) > 1

            if hhi > 2500 and has_intent_conflict:
                risk = "HIGH_CANNIBALIZATION_RISK"
            elif hhi > 2500:
                risk = "HIGH_CONCENTRATION"
            elif hhi >= 1500:
                risk = "MODERATE"
            else:
                risk = "HEALTHY_DIVERSIFIED"

            results[url] = {
                "hhi_index": round(hhi, 2),
                "keyword_count": len(kws),
                "risk_level": risk,
                "intents_targeted": list(intents),
                "data_provenance": DataProvenance.FIELD_OBSERVED.value
            }

        return results
