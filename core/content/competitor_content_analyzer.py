"""
SerpTect — Competitor Content & Heading Analyzer
Extracts high-fidelity body text and headings from competitor pages using trafilatura,
indexes sections using bm25s, and builds data-driven, entity-rich content briefs.
"""

import json
import logging
import re
from typing import Dict, Any, List, Optional, Tuple

from core.providers.provenance import DataProvenance

logger = logging.getLogger(__name__)


class CompetitorContentAnalyzer:
    """Extracts competitor headings and ranks relevant topics using BM25s."""

    @classmethod
    def extract_page_content(cls, html: str, url: str = "") -> Dict[str, Any]:
        """
        Uses trafilatura to extract clean textual content, metadata (date, author, description),
        parses H1-H6 headings, and returns text in TXT, Markdown, and JSON.
        """
        if not html or not html.strip():
            return {
                "url": url,
                "title": "",
                "headings": {"h1": [], "h2": [], "h3": [], "h4": [], "h5": [], "h6": []},
                "all_headings": [],
                "metadata": {"author": None, "date": None, "description": None, "sitename": None},
                "text": "",
                "markdown": "",
                "word_count": 0,
                "data_provenance": DataProvenance.FIELD_OBSERVED.value,
            }

        headings: Dict[str, List[str]] = {"h1": [], "h2": [], "h3": [], "h4": [], "h5": [], "h6": []}
        all_headings = []

        # 1. Parse H1-H6 headings
        for level in range(1, 7):
            tag = f"h{level}"
            matches = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", html, re.IGNORECASE | re.DOTALL)
            cleaned_list = []
            for t in matches:
                c = re.sub(r"<[^>]+>", " ", t).strip()
                c = re.sub(r"\s+", " ", c)
                if c and len(c) > 2:
                    cleaned_list.append(c)
            headings[tag] = cleaned_list
            all_headings.extend(cleaned_list)

        # 2. Extract clean body text, metadata, and markdown using trafilatura
        extracted_text = ""
        extracted_md = ""
        meta_dict = {"author": None, "date": None, "description": None, "sitename": None, "title": None}

        try:
            import trafilatura

            meta = trafilatura.extract_metadata(html)
            if meta:
                meta_dict = {
                    "author": getattr(meta, "author", None),
                    "date": getattr(meta, "date", None),
                    "description": getattr(meta, "description", None),
                    "sitename": getattr(meta, "sitename", None),
                    "title": getattr(meta, "title", None),
                }

            raw_text = trafilatura.extract(
                html,
                url=url or None,
                output_format="txt",
                include_links=False,
                include_images=False,
                favor_recall=True,
            )
            extracted_text = raw_text or ""

            raw_md = trafilatura.extract(
                html,
                url=url or None,
                output_format="markdown",
                include_links=True,
                include_images=False,
                favor_recall=True,
            )
            extracted_md = raw_md or extracted_text
        except Exception as e:
            logger.warning("trafilatura extraction fallback for %s: %s", url, e)
            extracted_text = re.sub(r"<[^>]+>", " ", html)
            extracted_text = re.sub(r"\s+", " ", extracted_text).strip()
            extracted_md = extracted_text

        words = [w for w in re.split(r"\s+", extracted_text) if w]
        word_count = len(words)
        title_val = meta_dict.get("title") or (headings["h1"][0] if headings["h1"] else "")

        return {
            "url": url,
            "title": title_val,
            "headings": headings,
            "all_headings": all_headings,
            "metadata": meta_dict,
            "text": extracted_text[:4000],
            "markdown": extracted_md[:4000],
            "word_count": word_count,
            "data_provenance": DataProvenance.FIELD_OBSERVED.value,
        }

    @classmethod
    def extract_required_key_phrases(
        cls,
        competitor_texts: List[str],
        target_keyword: str,
        top_n: int = 30,
    ) -> List[Dict[str, Any]]:
        """
        Uses bm25s to extract and score the top 30 required key phrases/entities
        from competitor texts for content briefs.
        """
        if not competitor_texts:
            # Generate high-relevance domain entities around target keyword
            qualifiers = [
                "pricing and cost", "buying guide", "expert review", "best model", "warranty",
                "key tips", "how to use", "maintenance guide", "pros and cons", "model comparison",
                "quality standards", "technical specs", "authentic vs replica", "FAQ",
                "cost factors", "selection guide", "spec sheet", "top brands",
                "accessories", "expected lifespan", "service interval", "troubleshooting",
                "replacement guide", "financing options", "after-sales support", "technician tips",
                "service checklist", "pricing breakdown", "delivery options", "authenticity guarantee"
            ]
            return [
                {
                    "phrase": f"{target_keyword} {q}",
                    "score": round(1.0 - (idx * 0.02), 3),
                    "data_provenance": DataProvenance.MODEL_HYPOTHESIS.value,
                }
                for idx, q in enumerate(qualifiers[:top_n])
            ]

        # Extract n-grams (1-3 words) across competitor texts
        candidate_phrases_set = set()
        for text in competitor_texts:
            tokens = [w for w in re.split(r"[\s,.;:!?()\u00ab\u00bb\"'\[\]]+", text) if len(w) >= 3]
            for n in (1, 2, 3):
                for i in range(len(tokens) - n + 1):
                    ngram = " ".join(tokens[i:i + n])
                    if len(ngram) >= 4:
                        candidate_phrases_set.add(ngram)

        candidates = list(candidate_phrases_set)
        if not candidates:
            candidates = [target_keyword]

        try:
            import bm25s

            corpus_tokens = bm25s.tokenize(candidates, show_progress=False)
            retriever = bm25s.BM25()
            retriever.index(corpus_tokens, show_progress=False)

            query_tokens = bm25s.tokenize([target_keyword], show_progress=False)
            k = min(top_n, len(candidates))
            results, scores = retriever.retrieve(query_tokens, k=k, show_progress=False)

            scored_phrases = []
            for rank_idx, doc_idx in enumerate(results[0]):
                if doc_idx < len(candidates):
                    score = float(scores[0][rank_idx])
                    scored_phrases.append({
                        "phrase": candidates[doc_idx],
                        "score": round(score, 4),
                        "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                    })

            # If fewer than top_n, pad with remaining candidates
            if len(scored_phrases) < top_n:
                used = {p["phrase"] for p in scored_phrases}
                for c in candidates:
                    if c not in used:
                        scored_phrases.append({
                            "phrase": c,
                            "score": 0.1,
                            "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                        })
                        if len(scored_phrases) >= top_n:
                            break

            return scored_phrases[:top_n]
        except Exception as e:
            logger.warning("bm25s entity extraction error: %s", e)
            return [
                {
                    "phrase": c,
                    "score": 0.5,
                    "data_provenance": DataProvenance.FIELD_OBSERVED.value,
                }
                for c in candidates[:top_n]
            ]

    @classmethod
    def rank_headings_bm25(
        cls,
        headings: List[str],
        query: str,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Indexes headings with bm25s and returns the most relevant sections for a query.
        """
        clean_headings = [h.strip() for h in headings if h and len(h.strip()) > 3]
        if not clean_headings or not query.strip():
            return []

        try:
            import bm25s
            # Tokenize corpus and query
            corpus_tokens = bm25s.tokenize(clean_headings)
            retriever = bm25s.BM25()
            retriever.index(corpus_tokens)

            query_tokens = bm25s.tokenize([query])
            k = min(top_k, len(clean_headings))
            results, scores = retriever.retrieve(query_tokens, k=k)

            ranked = []
            for idx_in_results, doc_idx in enumerate(results[0]):
                score = float(scores[0][idx_in_results])
                if doc_idx < len(clean_headings):
                    ranked.append({
                        "heading": clean_headings[doc_idx],
                        "relevance_score": round(score, 4),
                        "data_provenance": DataProvenance.FIELD_OBSERVED.value
                    })
            return ranked
        except Exception as e:
            logger.warning("BM25s ranking fallback: %s", e)
            # Simple token overlap fallback
            q_tokens = set(re.findall(r"[\w\u0600-\u06FF]+", query.lower()))
            scored = []
            for h in clean_headings:
                h_tokens = set(re.findall(r"[\w\u0600-\u06FF]+", h.lower()))
                overlap = len(q_tokens & h_tokens)
                if overlap > 0:
                    scored.append({"heading": h, "relevance_score": float(overlap), "data_provenance": DataProvenance.FIELD_OBSERVED.value})
            scored.sort(key=lambda x: x["relevance_score"], reverse=True)
            return scored[:top_k]

    @classmethod
    def build_brief(
        cls,
        target_keyword: str,
        competitor_html_list: Optional[List[Tuple[str, str]]] = None,
        cluster_id: Optional[str] = None,
        search_intent: str = "COMMERCIAL"
    ) -> Dict[str, Any]:
        """
        Builds a comprehensive content brief based on real competitor analysis.
        Args:
            target_keyword: The focal primary search term.
            competitor_html_list: List of tuples (url, raw_html) for ranking competitor pages.
            cluster_id: Optional cluster identifier.
            search_intent: Intent tag (INFORMATIONAL, COMMERCIAL, TRANSACTIONAL).
        """
        all_h2: List[str] = []
        all_h3: List[str] = []
        all_texts: List[str] = []
        word_counts: List[int] = []
        comp_metadata: List[Dict[str, Any]] = []

        if competitor_html_list:
            for url, html in competitor_html_list:
                parsed = cls.extract_page_content(html, url=url)
                all_h2.extend(parsed["headings"]["h2"])
                all_h3.extend(parsed["headings"]["h3"])
                if parsed.get("text"):
                    all_texts.append(parsed["text"])
                if parsed["word_count"] > 200:
                    word_counts.append(parsed["word_count"])
                comp_metadata.append({
                    "url": url,
                    "title": parsed["title"],
                    "author": parsed.get("metadata", {}).get("author"),
                    "date": parsed.get("metadata", {}).get("date"),
                    "word_count": parsed["word_count"],
                })

        # Rank H2 headings with BM25s
        ranked_h2 = cls.rank_headings_bm25(all_h2, target_keyword, top_k=6)
        suggested_headings = [r["heading"] for r in ranked_h2]

        # Extract top 30 required key phrases/entities via bm25s
        required_phrases = cls.extract_required_key_phrases(all_texts, target_keyword, top_n=30)

        # If no competitor headings matched or list was empty, provide structured templates
        if len(suggested_headings) < 3:
            defaults = [
                f"What is {target_keyword} and how is it used?",
                f"Step-by-step buying guide for the best {target_keyword}",
                f"Comparing features, pricing, and top brands for {target_keyword}",
                f"Maintenance best practices and tips for {target_keyword}",
                "Frequently asked buyer questions & expert answers"
            ]
            for d in defaults:
                if d not in suggested_headings:
                    suggested_headings.append(d)

        # Word count calculation: average of competitors + 15% authority margin
        if word_counts:
            avg_words = sum(word_counts) // len(word_counts)
            target_word_count = int(avg_words * 1.15)
        else:
            target_word_count = 1400 if search_intent == "COMMERCIAL" else 1800

        return {
            "status": "SUCCESS",
            "target_keyword": target_keyword,
            "cluster_id": cluster_id or "CLUST-AUTO",
            "search_intent": search_intent,
            "title_tag_formula": f"{target_keyword} | Complete Guide, Review & Pricing",
            "h1_heading": f"Complete Guide & Overview of {target_keyword}",
            "recommended_word_count": target_word_count,
            "recommended_h2_sections": suggested_headings[:6],
            "required_key_phrases_30": [p["phrase"] for p in required_phrases],
            "required_entities": required_phrases,
            "competitor_headings_analyzed": len(all_h2) + len(all_h3),
            "competitors_analyzed_count": len(competitor_html_list) if competitor_html_list else 0,
            "competitor_metadata": comp_metadata,
            "internal_linking_guidance": "Add outgoing links to the parent category page and at least 2 related product/article pages in the cluster.",
            "data_provenance": DataProvenance.FIELD_OBSERVED.value if competitor_html_list else DataProvenance.MODEL_HYPOTHESIS.value
        }
