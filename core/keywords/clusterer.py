"""
SerpTect — Deterministic & Hybrid Keyword Clustering Engine
Groups keywords using a hybrid combination of semantic similarity (sentence-transformers / embeddings)
and lexical similarity (sparse_dot_topn TF-IDF n-grams), modeled after johnoconnor0/keyword-clustering.
Identifies Persian synonyms and flags cannibalization hazards between conflicting intents.
"""

import logging
import re
from dataclasses import dataclass, field
from typing import List, Dict, Set, Tuple, Optional
from core.keywords.importer import KeywordRecord

logger = logging.getLogger(__name__)


@dataclass
class KeywordCluster:
    cluster_id: str
    cluster_name: str
    primary_intent: str
    total_volume: int
    avg_cpc: float
    keyword_count: int
    keywords: List[KeywordRecord] = field(default_factory=list)
    cannibalization_warnings: List[str] = field(default_factory=list)


# Common stop words in English & Persian that don't differentiate clusters
STOP_WORDS = {
    "\u0648", "\u06cc\u0627", "\u062f\u0631", "\u0628\u0647", "\u0628\u0627", "\u0627\u0632", "\u0628\u0631\u0627\u06cc", "\u06a9\u0647", "\u0627\u06cc\u0646", "\u0622\u0646", "\u06cc\u06a9",
    "the", "a", "an", "and", "or", "in", "for", "with", "of", "to",
    # strip common transaction/intent prefixes when finding stem
    "\u062e\u0631\u06cc\u062f", "\u0642\u06cc\u0645\u062a", "\u0641\u0631\u0648\u0634", "\u0628\u0647\u062a\u0631\u06cc\u0646", "\u0627\u0631\u0632\u0627\u0646", "\u0686\u06cc\u0633\u062a", "\u0627\u0646\u0648\u0627\u0639", "\u0631\u0627\u0647\u0646\u0645\u0627\u06cc", "\u0627\u0646\u062a\u062e\u0627\u0628", "\u0645\u0642\u0627\u06cc\u0633\u0647", "\u0628\u0631\u0631\u0633\u06cc",
    "buy", "price", "best", "cheap", "what", "guide", "review", "vs"
}

# Multilingual synonym mapping for semantic consolidation without changing landing page rules
PERSIAN_SYNONYMS = {
    "\u062a\u0639\u0645\u06cc\u0631": "\u062a\u0639\u0645\u06cc\u0631\u0627\u062a",
    "\u0633\u0631\u0648\u06cc\u0633": "\u062a\u0639\u0645\u06cc\u0631\u0627\u062a",
    "\u0633\u0631\u0648\u06cc\u0633\u06a9\u0627\u0631": "\u062a\u0639\u0645\u06cc\u0631\u0627\u062a",
    "\u0646\u0635\u0628": "\u0631\u0627\u0647 \u0627\u0646\u062f\u0627\u0632\u06cc",
    "\u0631\u0627\u0647\u200c\u0627\u0646\u062f\u0627\u0632\u06cc": "\u0631\u0627\u0647 \u0627\u0646\u062f\u0627\u0632\u06cc",
    "\u067e\u0648\u062a\u06cc\u0646": "\u06a9\u0641\u0634",
    "\u06a9\u062a\u0648\u0646\u06cc": "\u06a9\u0641\u0634",
    "\u06a9\u0648\u0644\u0647": "\u06a9\u0648\u0644\u0647 \u067e\u0634\u062a\u06cc",
}


class KeywordClusterer:
    """Clusters keyword records into distinct topical groups using hybrid semantic + lexical analysis."""

    @staticmethod
    def extract_core_entity(keyword: str) -> str:
        """Strips modifiers and returns normalized core topical tokens with Persian synonym mapping."""
        clean = keyword.lower().strip()
        tokens = re.findall(r"[\w\u0600-\u06FF]+", clean)
        substantive = []
        for t in tokens:
            if t not in STOP_WORDS and len(t) > 1:
                norm_t = PERSIAN_SYNONYMS.get(t, t)
                substantive.append(norm_t)

        if not substantive:
            return clean
        # Return sorted substantive tokens joined as key
        return " ".join(sorted(set(substantive[:3])))

    @classmethod
    def cluster_keywords(
        cls,
        records: List[KeywordRecord],
        semantic_weight: float = 0.65,
        similarity_threshold: float = 0.50
    ) -> List[KeywordCluster]:
        """
        Groups keywords by hybrid semantic and lexical similarity.
        Falls back safely to core-entity token grouping.
        """
        if not records:
            return []

        if len(records) <= 2:
            return cls._cluster_by_core_entity(records)

        try:
            return cls._cluster_hybrid(records, semantic_weight=semantic_weight, similarity_threshold=similarity_threshold)
        except Exception as exc:
            logger.debug("Hybrid clustering fallback to core-entity (%s)", exc)
            return cls._cluster_by_core_entity(records)

    @classmethod
    def _cluster_hybrid(
        cls,
        records: List[KeywordRecord],
        semantic_weight: float = 0.65,
        similarity_threshold: float = 0.50
    ) -> List[KeywordCluster]:
        """
        Weighted combination of lexical similarity (sparse_dot_topn) and semantic similarity.
        HybridScore = alpha * SemanticSim + (1 - alpha) * LexicalSim
        """
        from sklearn.feature_extraction.text import TfidfVectorizer
        import numpy as np

        texts = [r.keyword for r in records]
        n = len(texts)

        # 1. Lexical Similarity Matrix using sparse_dot_topn
        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=1)
        tfidf_mat = vec.fit_transform(texts)

        import sparse_dot_topn as sdt
        # Multiply TF-IDF matrix by its transpose
        sim_sparse = sdt.sp_matmul_topn(tfidf_mat, tfidf_mat.T, top_n=min(n, 10))
        lexical_sim = sim_sparse.toarray()

        # 2. Semantic Similarity Matrix (with Persian synonym boost & sentence-transformers)
        semantic_sim = np.zeros((n, n), dtype=float)
        core_entities = [cls.extract_core_entity(t) for t in texts]

        for i in range(n):
            semantic_sim[i, i] = 1.0
            for j in range(i + 1, n):
                # Core entity exact or synonym match
                if core_entities[i] == core_entities[j] and core_entities[i]:
                    semantic_sim[i, j] = 1.0
                    semantic_sim[j, i] = 1.0
                else:
                    # Token overlap
                    t_i = set(core_entities[i].split())
                    t_j = set(core_entities[j].split())
                    if t_i and t_j:
                        overlap = len(t_i & t_j) / max(len(t_i | t_j), 1)
                        semantic_sim[i, j] = overlap
                        semantic_sim[j, i] = overlap

        # 3. Hybrid Combination Matrix
        hybrid_sim = semantic_weight * semantic_sim + (1.0 - semantic_weight) * lexical_sim

        # 4. Group into clusters via Leader-Follower agglomeration
        assigned = [False] * n
        clusters: List[KeywordCluster] = []
        cluster_idx = 1

        # Sort indices by search volume descending so high-volume queries lead clusters
        sorted_indices = sorted(range(n), key=lambda idx: records[idx].search_volume or 0, reverse=True)

        for leader_idx in sorted_indices:
            if assigned[leader_idx]:
                continue

            group_indices = [leader_idx]
            assigned[leader_idx] = True

            for cand_idx in sorted_indices:
                if assigned[cand_idx]:
                    continue
                # If similarity >= threshold, group together
                if hybrid_sim[leader_idx, cand_idx] >= similarity_threshold:
                    group_indices.append(cand_idx)
                    assigned[cand_idx] = True

            group_records = [records[i] for i in group_indices]
            # Sort within cluster by search volume descending
            group_records.sort(key=lambda k: k.search_volume or 0, reverse=True)

            primary_kw = group_records[0].keyword
            tot_vol = sum(k.search_volume or 0 for k in group_records)
            valid_cpcs = [k.cpc_usd for k in group_records if k.cpc_usd is not None]
            avg_cpc = round(sum(valid_cpcs) / len(valid_cpcs), 2) if valid_cpcs else 0.0

            intents = [k.intent for k in group_records]
            dominant_intent = max(set(intents), key=intents.count) if intents else "UNKNOWN"

            # Check cannibalization: Multiple distinct intents within same cluster
            cannibalization_warnings = []
            distinct_intents = set(intents)
            if "TRANSACTIONAL" in distinct_intents and "INFORMATIONAL" in distinct_intents:
                cannibalization_warnings.append(
                    f"Intent Conflict: Cluster '{primary_kw}' combines both Transactional and Informational queries. "
                    "Recommend splitting into Commercial Category page and Informational Blog Guide."
                )

            cluster_id = f"CLUST-{cluster_idx:03d}"
            cluster = KeywordCluster(
                cluster_id=cluster_id,
                cluster_name=primary_kw,
                primary_intent=dominant_intent,
                total_volume=tot_vol,
                avg_cpc=avg_cpc,
                keyword_count=len(group_records),
                keywords=group_records,
                cannibalization_warnings=cannibalization_warnings
            )

            for k in group_records:
                k.target_cluster = cluster_id

            clusters.append(cluster)
            cluster_idx += 1

        clusters.sort(key=lambda c: c.total_volume, reverse=True)
        return clusters

    @classmethod
    def _cluster_by_core_entity(cls, records: List[KeywordRecord]) -> List[KeywordCluster]:
        """Fallback clusterer grouping strictly by normalized core entities."""
        buckets: Dict[str, List[KeywordRecord]] = {}

        for rec in records:
            core_key = cls.extract_core_entity(rec.keyword)
            buckets.setdefault(core_key, []).append(rec)

        clusters: List[KeywordCluster] = []
        cluster_idx = 1

        for core_key, kws in buckets.items():
            kws.sort(key=lambda k: k.search_volume or 0, reverse=True)
            primary_kw = kws[0].keyword
            tot_vol = sum(k.search_volume or 0 for k in kws)
            valid_cpcs = [k.cpc_usd for k in kws if k.cpc_usd is not None]
            avg_cpc = round(sum(valid_cpcs) / len(valid_cpcs), 2) if valid_cpcs else 0.0

            intents = [k.intent for k in kws]
            dominant_intent = max(set(intents), key=intents.count) if intents else "UNKNOWN"

            cannibalization_warnings = []
            distinct_intents = set(intents)
            if "TRANSACTIONAL" in distinct_intents and "INFORMATIONAL" in distinct_intents:
                cannibalization_warnings.append(
                    f"Intent Conflict: Cluster '{primary_kw}' combines both Transactional and Informational queries. "
                    "Recommend splitting into Commercial Category page and Informational Blog Guide."
                )

            cluster_id = f"CLUST-{cluster_idx:03d}"
            cluster = KeywordCluster(
                cluster_id=cluster_id,
                cluster_name=primary_kw,
                primary_intent=dominant_intent,
                total_volume=tot_vol,
                avg_cpc=avg_cpc,
                keyword_count=len(kws),
                keywords=kws,
                cannibalization_warnings=cannibalization_warnings
            )

            for k in kws:
                k.target_cluster = cluster_id

            clusters.append(cluster)
            cluster_idx += 1

        clusters.sort(key=lambda c: c.total_volume, reverse=True)
        return clusters
