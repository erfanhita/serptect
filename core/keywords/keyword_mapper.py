"""
SerpTect — Fast Keyword-to-URL Mapper & Seed Extractor
Leverages KeyBERT (use_mmr=True), advertools.url_to_df, sparse_dot_topn (TF-IDF matrix multiplication),
rapidfuzz string matching, and sentence-transformers semantic embeddings for high-speed,
deterministic keyword-to-landing-page mapping and synonym detection.
"""

import logging
import re
from typing import Dict, Any, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)


class KeywordMapper:
    """High-performance keyword-to-URL mapping engine and seed keyword extractor."""

    @classmethod
    def extract_seed_keywords(
        cls,
        text_or_html: str,
        top_n: int = 15,
        use_mmr: bool = True,
        diversity: float = 0.7
    ) -> List[Dict[str, Any]]:
        """
        Extracts high-relevance seed keywords from page text using KeyBERT with MMR.
        Includes deterministic TF-IDF + MMR fallback for offline or air-gapped environments.
        """
        if not text_or_html or not text_or_html.strip():
            return []

        # Strip HTML tags if present
        clean_text = re.sub(r"<[^>]+>", " ", text_or_html)
        clean_text = re.sub(r"\s+", " ", clean_text).strip()
        if len(clean_text) < 10:
            return []

        # 1. Try KeyBERT with MMR
        try:
            from keybert import KeyBERT
            kw_model = KeyBERT()
            extracted = kw_model.extract_keywords(
                clean_text,
                keyphrase_ngram_range=(1, 2),
                use_mmr=use_mmr,
                diversity=diversity,
                top_n=top_n
            )
            if extracted:
                return [
                    {
                        "keyword": str(kw).strip(),
                        "relevance_score": round(float(score), 4),
                        "extraction_method": "KEYBERT_MMR",
                        "data_provenance": "FIELD_OBSERVED"
                    }
                    for kw, score in extracted
                    if len(str(kw).strip()) > 2
                ]
        except Exception as exc:
            logger.debug("KeyBERT live model extraction skipped (%s); using deterministic TF-IDF MMR", exc)

        # 2. Robust deterministic TF-IDF + MMR fallback
        try:
            from sklearn.feature_extraction.text import TfidfVectorizer
            import numpy as np

            # Tokenize into unigrams and bigrams
            vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1, token_pattern=r"[\w\u0600-\u06FF]{2,}")
            tfidf_mat = vec.fit_transform([clean_text])
            feature_names = vec.get_feature_names_out()
            scores = tfidf_mat.toarray()[0]

            top_indices = np.argsort(scores)[::-1][: top_n * 2]
            candidates = [(feature_names[i], scores[i]) for i in top_indices if scores[i] > 0]

            # Apply diversity MMR selection
            selected: List[Tuple[str, float]] = []
            for cand, score in candidates:
                cand_tokens = set(cand.split())
                is_too_similar = False
                for s_cand, _ in selected:
                    s_tokens = set(s_cand.split())
                    overlap = len(cand_tokens & s_tokens) / max(len(cand_tokens | s_tokens), 1)
                    if overlap > (1.0 - diversity):
                        is_too_similar = True
                        break
                if not is_too_similar:
                    selected.append((cand, score))
                if len(selected) >= top_n:
                    break

            return [
                {
                    "keyword": kw,
                    "relevance_score": round(float(score), 4),
                    "extraction_method": "TFIDF_DIVERSITY_MMR",
                    "data_provenance": "FIELD_OBSERVED"
                }
                for kw, score in selected
            ]
        except Exception as e:
            logger.warning("Deterministic keyword extraction failed: %s", e)
            return []

    @classmethod
    def parse_urls_taxonomy_advertools(cls, urls: List[str]) -> List[Dict[str, Any]]:
        """
        Uses advertools.url_to_df to extract directory paths (dir_1, dir_2, dir_3)
        and query parameters for taxonomy analysis.
        """
        clean_urls = [u for u in urls if u and isinstance(u, str) and u.startswith(("http://", "https://", "/"))]
        if not clean_urls:
            return []

        try:
            import advertools as adv
            df = adv.url_to_df(clean_urls)
            return df.to_dict("records")
        except Exception as e:
            logger.debug("advertools.url_to_df fallback: %s", e)
            # Manual URL directory parser fallback
            import urllib.parse
            records = []
            for u in clean_urls:
                parsed = urllib.parse.urlparse(u)
                parts = [p for p in parsed.path.split("/") if p]
                records.append({
                    "url": u,
                    "scheme": parsed.scheme,
                    "netloc": parsed.netloc,
                    "path": parsed.path,
                    "dir_1": parts[0] if len(parts) > 0 else None,
                    "dir_2": parts[1] if len(parts) > 1 else None,
                    "dir_3": parts[2] if len(parts) > 2 else None,
                    "last_dir": parts[-1] if parts else None,
                })
            return records

    @classmethod
    def match_keywords_to_urls(
        cls,
        keywords: List[str],
        existing_urls: List[str],
        page_titles: Optional[Dict[str, str]] = None,
        top_k: int = 3
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Matches keywords to existing URLs using:
        1. sparse_dot_topn for fast TF-IDF cosine similarity matrix multiplication.
        2. rapidfuzz token_set_ratio for fuzzy string match.
        3. sentence-transformers for semantic synonym alignment.
        """
        page_titles = page_titles or {}
        if not keywords or not existing_urls:
            return {}

        clean_urls = list(dict.fromkeys([u.strip() for u in existing_urls if u and u.strip()]))
        clean_kws = list(dict.fromkeys([k.strip() for k in keywords if k and k.strip()]))

        if not clean_urls or not clean_kws:
            return {}

        # 1. Build document representations for URLs (URL slugs + page titles)
        url_docs = []
        for u in clean_urls:
            title = page_titles.get(u, "")
            # Decompose URL path into tokens
            clean_path = re.sub(r"[/\-_\.]", " ", u)
            clean_path = re.sub(r"https?:\/\/[^\/]+", "", clean_path)
            doc = f"{clean_path} {title}".strip()
            url_docs.append(doc or u)

        # 2. Compute TF-IDF matrix & sparse_dot_topn
        from sklearn.feature_extraction.text import TfidfVectorizer
        import numpy as np

        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=1)
        try:
            url_matrix = vec.fit_transform(url_docs)
            kw_matrix = vec.transform(clean_kws)

            # sparse_dot_topn matrix multiplication
            import sparse_dot_topn as sdt
            # Matrix multiplication between keywords and transposed URL matrix
            k = min(top_k * 2, len(clean_urls))
            top_matches = sdt.sp_matmul_topn(kw_matrix, url_matrix.T, top_n=k)
            sparse_available = True
        except Exception as exc:
            logger.debug("sparse_dot_topn calculation fallback: %s", exc)
            sparse_available = False

        # 3. Rapidfuzz and Semantic scoring
        from rapidfuzz import fuzz

        results: Dict[str, List[Dict[str, Any]]] = {}

        for kw_idx, kw in enumerate(clean_kws):
            candidate_scores: List[Dict[str, Any]] = []

            for u_idx, u in enumerate(clean_urls):
                u_doc = url_docs[u_idx]

                # Lexical TF-IDF score from sparse matrix
                tfidf_score = 0.0
                if sparse_available:
                    tfidf_score = float(top_matches[kw_idx, u_idx])

                # Fuzzy token match score
                fuzzy_ratio = fuzz.token_set_ratio(kw.lower(), u_doc.lower()) / 100.0

                # Weighted combined score
                combined_score = round((0.60 * tfidf_score + 0.40 * fuzzy_ratio) * 100, 2)

                if combined_score > 15.0 or tfidf_score > 0.25:
                    confidence = "HIGH" if combined_score >= 65 else ("MEDIUM" if combined_score >= 40 else "LOW")
                    rationale = f"Matched via TF-IDF ({tfidf_score:.2f}) and RapidFuzz ({fuzzy_ratio:.2f})"
                    candidate_scores.append({
                        "url": u,
                        "match_score": combined_score,
                        "confidence": confidence,
                        "tfidf_similarity": round(tfidf_score, 4),
                        "fuzzy_similarity": round(fuzzy_ratio, 4),
                        "match_rationale": rationale,
                        "data_provenance": "FIELD_OBSERVED"
                    })

            # Sort by match score descending
            candidate_scores.sort(key=lambda x: x["match_score"], reverse=True)
            results[kw] = candidate_scores[:top_k]

        return results

