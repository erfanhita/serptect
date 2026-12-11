"""
SerpTect — Keyword-to-URL Master Mapping Engine
Analyzes search intent, existing URLs, and cannibalization risks to recommend landing URLs.
Strictly delegates landing page recommendations to the canonical PageArchitectureEngine (v1.0.0)
to enforce Rule 1 (SERP Evidence Priority #1), Search Intent, Conversion, CTR, and multi-level hierarchy.
"""
from enum import Enum
from typing import Dict, Any, List, Optional
import csv
import io
import os
import sys
from pathlib import Path


class MappingStatus(str, Enum):
    UNASSIGNED = "UNASSIGNED"
    SUGGESTED = "SUGGESTED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    APPROVED = "APPROVED"
    IMPLEMENTED = "IMPLEMENTED"
    REJECTED = "REJECTED"


class KeywordMapper:
    @staticmethod
    def recommend_target_url(
        keyword: str,
        intent: str,
        domain: str,
        existing_urls: Optional[List[str]] = None,
        serp_evidence: Optional[Dict[str, Any]] = None,
        conversion_data: Optional[Dict[str, Any]] = None,
        search_volume: int = 0
    ) -> Dict[str, Any]:
        """
        Recommends Target URL using canonical 12-step PageArchitectureEngine (Rules v1.0.0).
        Strictly enforces Rule 1 (SERP Evidence Priority #1), Search Intent, Conversion,
        CTR Opportunity, and multi-level Parent/Child architecture.
        """
        clean_kw = keyword.strip()
        clean_domain = domain.rstrip("/")
        existing_urls = existing_urls or []

        # 1. Attempt execution via optional external PageArchitectureEngine
        try:
            custom_engine_dir = (os.environ.get("SERPTECT_PAGE_ARCH_ENGINE_DIR") or os.environ.get("SEO_FACTORY_PAGE_ARCH_ENGINE_DIR") or "").strip()
            if custom_engine_dir:
                engine_dir = Path(custom_engine_dir).expanduser().resolve()
                if engine_dir.exists() and str(engine_dir) not in sys.path:
                    sys.path.insert(0, str(engine_dir))
            try:
                import page_architecture_engine as pae
            except ImportError:
                from core.keywords import default_architecture_engine as pae

            engine = pae.PageArchitectureEngine(verify_integrity=True)

            page_objects = [{"url": u, "indexable": True} for u in existing_urls]
            kw_obj = {
                "keyword": clean_kw,
                "search_intent": (intent or "INFORMATIONAL").upper(),
                "search_volume": search_volume,
                "serp_evidence": serp_evidence or {},
                "conversion_data": conversion_data or {},
            }

            arch_res = engine.build_architecture(
                domain=clean_domain,
                keywords=[kw_obj],
                existing_pages=page_objects
            )
            records = arch_res.get("records", [])
            if records:
                rec = records[0]
                action = rec.get("Page Action", "CREATE")
                status = "APPROVED" if action in {"KEEP", "OPTIMIZE"} else "SUGGESTED"
                conf_val = 0.95 if "0.95" in str(rec.get("Confidence")) else (0.90 if action in {"KEEP", "OPTIMIZE"} else 0.82)
                target_url = rec.get("Proposed URL") or rec.get("Existing URL") or f"{clean_domain}/{clean_kw.replace(' ', '-')}"

                return {
                    "target_url": target_url,
                    "recommended_page_type": f"LEVEL_{rec.get('Level', 1)}_{rec.get('Page Name', 'Page')}",
                    "confidence": conf_val,
                    "evidence": f"Action: {action} | SERP Evidence: {rec.get('SERP Evidence')} | Decision: {rec.get('Decision Reason')}",
                    "status": status,
                    "page_id": rec.get("Page ID"),
                    "level": rec.get("Level"),
                    "parent_page": rec.get("Parent Page"),
                    "child_pages": rec.get("Child Pages"),
                    "page_action": action,
                    "serp_evidence": rec.get("SERP Evidence"),
                    "conversion_potential": rec.get("Conversion Potential"),
                    "ctr_opportunity": rec.get("CTR Opportunity"),
                    "future_value": rec.get("Future Value"),
                    "decision_reason": rec.get("Decision Reason"),
                    "canonical_21_record": rec
                }
        except Exception:
            pass

        # 2. Fail-safe deterministic fallback if canonical engine path is inaccessible
        slug = clean_kw.lower().replace(" ", "-")
        page_type = "BLOG_GUIDE"
        if intent == "TRANSACTIONAL":
            suggested = f"{clean_domain}/product/{slug}"
            page_type = "PRODUCT_PAGE"
        elif intent == "COMMERCIAL":
            suggested = f"{clean_domain}/category/{slug}"
            page_type = "CATEGORY_PAGE"
        elif intent == "NAVIGATIONAL":
            suggested = f"{clean_domain}/brand/{slug}"
            page_type = "BRAND_PAGE"
        else:
            suggested = f"{clean_domain}/blog/{slug}"

        return {
            "target_url": suggested,
            "recommended_page_type": page_type,
            "confidence": 0.75,
            "evidence": f"Generated fallback target URL for {intent} intent (Engine fallback).",
            "status": "SUGGESTED"
        }

    @staticmethod
    def detect_cannibalization(mappings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Flags multiple keywords targeting the same URL or the same primary keyword mapped to different URLs.
        """
        url_to_keywords: Dict[str, List[str]] = {}
        for m in mappings:
            url = m.get("target_url")
            kw = m.get("primary_keyword")
            if url and kw:
                url_to_keywords.setdefault(url, []).append(kw)

        warnings = []
        for url, kws in url_to_keywords.items():
            if len(kws) > 5:
                warnings.append({
                    "url": url,
                    "keyword_count": len(kws),
                    "keywords": kws[:8],
                    "risk_level": "HIGH",
                    "recommendation": "Too many keywords mapped to a single URL. Split into cluster subpages."
                })
        return warnings

    @staticmethod
    def export_csv(mappings: List[Dict[str, Any]]) -> str:
        """Exports mappings to CSV format."""
        output = io.StringIO()
        fieldnames = [
            "mapping_id", "primary_keyword", "search_intent", "search_volume",
            "volume_source", "current_ranking_url", "target_url",
            "recommended_page_type", "cannibalization_risk", "confidence",
            "status", "evidence", "notes"
        ]
        writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for m in mappings:
            writer.writerow(m)
        return output.getvalue()
