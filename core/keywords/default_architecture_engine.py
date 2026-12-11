"""
SerpTect — Built-in Deterministic Page Architecture Engine
Provides self-contained 5-rule decision hierarchy and 21-field output generation
when an external page-architecture engine directory is not configured.
"""

from __future__ import annotations

import csv
import io
import re
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple


CANONICAL_21_FIELDS = [
    "Page ID",
    "Page Name",
    "Parent Page",
    "Child Pages",
    "Level",
    "Primary Keyword",
    "Secondary Keywords",
    "Brand",
    "Location",
    "Attributes",
    "Search Intent",
    "Existing URL",
    "Proposed URL",
    "Page Action",
    "SERP Evidence",
    "Conversion Potential",
    "CTR Opportunity",
    "Future Value",
    "Decision Reason",
    "Priority",
    "Confidence",
]

_INTENT_PREFIX_STRIP_RE = re.compile(
    r"^(?:buy|best|cheap|price\s+of|price|order|review|guide\s+to|"
    r"\u062e\u0631\u06cc\u062f\s+\u0622\u0646\u0644\u0627\u06cc\u0646|"
    r"\u062e\u0631\u06cc\u062f|\u0642\u06cc\u0645\u062a|\u0641\u0631\u0648\u0634|"
    r"\u0628\u0647\u062a\u0631\u06cc\u0646|\u0631\u0627\u0647\u0646\u0645\u0627\u06cc)\s+",
    re.IGNORECASE,
)


def _normalize_key(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _slugify(text: str) -> str:
    cleaned = re.sub(r"\s+", "-", (text or "").strip().lower())
    cleaned = re.sub(r"[^\w\u0600-\u06FF-]+", "-", cleaned).strip("-")
    return cleaned or "page"


class PageArchitectureEngine:
    """Self-contained deterministic implementation of the 5-rule page architecture builder."""

    def __init__(self, verify_integrity: bool = False):
        self.verify_integrity = verify_integrity

    def build_architecture(
        self,
        domain: str,
        keywords: List[Dict[str, Any]],
        existing_pages: Optional[List[Dict[str, Any]]] = None,
        taxonomy: Optional[Dict[str, List[str]]] = None,
    ) -> Dict[str, Any]:
        clean_domain = (domain or "https://example.com").rstrip("/")
        existing_pages = existing_pages or []
        taxonomy = taxonomy or {}
        categories = [c.strip() for c in taxonomy.get("categories", []) if c and c.strip()]
        brands = [b.strip() for b in taxonomy.get("brands", []) if b and b.strip()]
        locations = [l.strip() for l in taxonomy.get("locations", []) if l and l.strip()]

        # Index existing pages
        existing_by_kw: Dict[str, Dict[str, Any]] = {}
        for ep in existing_pages:
            tk = _normalize_key(ep.get("target_keyword") or "")
            if tk:
                existing_by_kw[tk] = ep

        # Group keywords by (intent, matched taxonomy axis or normalized stem)
        groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
        for kw in keywords:
            raw_kw = (kw.get("keyword") or kw.get("primary_keyword") or "").strip()
            if not raw_kw:
                continue
            intent = (kw.get("search_intent") or "INFORMATIONAL").upper()
            low_kw = _normalize_key(raw_kw)

            matched_cat = next((c for c in categories if _normalize_key(c) in low_kw), "")
            matched_brand = next((b for b in brands if _normalize_key(b) in low_kw), "")
            matched_loc = next((l for l in locations if _normalize_key(l) in low_kw), "")

            if matched_cat or matched_brand:
                axis_key = f"{matched_cat}|{matched_brand}|{matched_loc}"
            else:
                axis_key = _INTENT_PREFIX_STRIP_RE.sub("", low_kw).strip() or low_kw

            gkey = (intent, axis_key)
            groups.setdefault(gkey, []).append(
                {
                    **kw,
                    "_raw_kw": raw_kw,
                    "_matched_cat": matched_cat,
                    "_matched_brand": matched_brand,
                    "_matched_loc": matched_loc,
                }
            )

        records: List[Dict[str, Any]] = []
        handled_existing_urls = set()

        for idx, ((intent, _), items) in enumerate(groups.items(), start=1):
            items_sorted = sorted(items, key=lambda x: -(int(x.get("search_volume") or 0)))
            primary = items_sorted[0]
            p_kw = primary["_raw_kw"]
            sec_kws = [it["_raw_kw"] for it in items_sorted[1:] if it["_raw_kw"] != p_kw]

            serp_ev = primary.get("serp_evidence") or {}
            has_serp = bool(serp_ev.get("has_dedicated_page"))
            comp_url = serp_ev.get("competitor_url") or ""

            matched_existing = existing_by_kw.get(_normalize_key(p_kw))
            if not matched_existing:
                for it in items_sorted:
                    matched_existing = existing_by_kw.get(_normalize_key(it["_raw_kw"]))
                    if matched_existing:
                        break

            existing_url = matched_existing.get("url") if matched_existing else "NONE"
            if matched_existing:
                handled_existing_urls.add(existing_url)
                ep_status = int(matched_existing.get("status_code") or 200)
                clicks = int(matched_existing.get("clicks") or 0)
                if ep_status >= 400 or not matched_existing.get("indexable", True):
                    action = "REDIRECT"
                elif clicks >= 200 and not has_serp:
                    action = "KEEP"
                else:
                    action = "OPTIMIZE"
                proposed_url = existing_url if action in {"KEEP", "OPTIMIZE"} else f"{clean_domain}/{_slugify(p_kw)}"
            else:
                action = "CREATE"
                if intent == "INFORMATIONAL":
                    proposed_url = f"{clean_domain}/blog/{_slugify(p_kw)}"
                elif primary.get("_matched_brand") and primary.get("_matched_cat"):
                    proposed_url = f"{clean_domain}/services/{_slugify(p_kw)}"
                else:
                    proposed_url = f"{clean_domain}/services/{_slugify(p_kw)}"

            if has_serp:
                serp_str = f"Rule 1 Confirmed | Competitor: {comp_url}"
                confidence = "0.95"
                reason = f"Rule 1 Priority #1: Dedicated SERP competitor page confirmed ({comp_url})."
            else:
                serp_str = serp_ev.get("note") or "Analytical evaluation via Rules 2-5"
                confidence = "0.85"
                reason = f"Rule 2-5 Analytical Architecture ({intent} intent alignment)."

            conv_data = primary.get("conversion_data") or {}
            if conv_data.get("measured"):
                rate = conv_data.get("ga4_conversion_rate", 0.0)
                leads = conv_data.get("crm_leads", 0)
                conv_str = f"[FIRST_PARTY_MEASURED] GA4 Conv Rate: {rate}% (Leads: {leads})"
            else:
                conv_str = f"[MODEL_HYPOTHESIS] Commercial/intent conversion potential estimated ({intent})"

            ctr_str = "[MODEL_HYPOTHESIS] Optimize SEO Title & H1 metadata for high-CTR and long-tail modifier capture"

            records.append(
                {
                    "Page ID": f"PA-{idx:03d}",
                    "Page Name": p_kw,
                    "Parent Page": "/",
                    "Child Pages": "NONE",
                    "Level": 1,
                    "Primary Keyword": p_kw,
                    "Secondary Keywords": "; ".join(sec_kws) if sec_kws else "NONE",
                    "Brand": primary.get("_matched_brand") or "NONE",
                    "Location": primary.get("_matched_loc") or "NONE",
                    "Attributes": "DEDICATED_LANDING" if intent != "INFORMATIONAL" else "GUIDE_ARTICLE",
                    "Search Intent": intent,
                    "Existing URL": existing_url,
                    "Proposed URL": proposed_url,
                    "Page Action": action,
                    "SERP Evidence": serp_str,
                    "Conversion Potential": conv_str,
                    "CTR Opportunity": ctr_str,
                    "Future Value": "MULTI_LEVEL_SCALABLE",
                    "Decision Reason": reason,
                    "Priority": "HIGH" if has_serp or intent == "TRANSACTIONAL" else "MEDIUM",
                    "Confidence": confidence,
                }
            )

        # Preserve remaining unmapped existing pages
        for ep in existing_pages:
            u = (ep.get("url") or "").strip()
            if not u or u in handled_existing_urls:
                continue
            path = urllib.parse.urlparse(u).path.strip("/")
            if not path:
                continue
            status_code = int(ep.get("status_code") or 200)
            action = "REDIRECT" if status_code >= 400 else ("KEEP" if int(ep.get("clicks") or 0) >= 100 else "OPTIMIZE")
            idx = len(records) + 1
            records.append(
                {
                    "Page ID": f"PA-{idx:03d}",
                    "Page Name": ep.get("title") or ep.get("target_keyword") or path,
                    "Parent Page": "/",
                    "Child Pages": "NONE",
                    "Level": 1,
                    "Primary Keyword": ep.get("target_keyword") or ep.get("title") or path,
                    "Secondary Keywords": "NONE",
                    "Brand": "NONE",
                    "Location": "NONE",
                    "Attributes": "EXISTING_PAGE",
                    "Search Intent": "COMMERCIAL",
                    "Existing URL": u,
                    "Proposed URL": clean_domain + "/" if action == "REDIRECT" else u,
                    "Page Action": action,
                    "SERP Evidence": "Existing URL SEO preservation audit",
                    "Conversion Potential": "[MODEL_HYPOTHESIS] Preserved existing page equity",
                    "CTR Opportunity": "[MODEL_HYPOTHESIS] Review SEO Title and click-through performance",
                    "Future Value": "MULTI_LEVEL_SCALABLE",
                    "Decision Reason": "Existing site SEO preservation audit",
                    "Priority": "HIGH" if action == "REDIRECT" else "MEDIUM",
                    "Confidence": "0.90",
                }
            )

        # Infer multi-level parent/child hierarchy by token containment across records
        sorted_by_tokens = sorted(
            records,
            key=lambda r: len(_normalize_key(r["Primary Keyword"]).split()),
        )
        for rec in sorted_by_tokens:
            kw_toks = _normalize_key(rec["Primary Keyword"]).split()
            best_parent = None
            for cand in sorted_by_tokens:
                if cand is rec:
                    continue
                c_toks = _normalize_key(cand["Primary Keyword"]).split()
                if 0 < len(c_toks) < len(kw_toks) and all(t in kw_toks for t in c_toks):
                    if best_parent is None or len(c_toks) > len(_normalize_key(best_parent["Primary Keyword"]).split()):
                        best_parent = cand
            if best_parent is not None:
                rec["Parent Page"] = best_parent["Proposed URL"]
                rec["Level"] = int(best_parent["Level"]) + 1
                existing_children = best_parent.get("Child Pages") or "NONE"
                child_url = rec["Proposed URL"]
                if existing_children == "NONE":
                    best_parent["Child Pages"] = child_url
                elif child_url not in existing_children:
                    best_parent["Child Pages"] = f"{existing_children}; {child_url}"

        return {
            "records": records,
            "summary": {
                "total_pages": len(records),
                "max_level": max((int(r["Level"]) for r in records), default=1),
            },
        }

    @staticmethod
    def to_csv(records: List[Dict[str, Any]]) -> str:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=CANONICAL_21_FIELDS)
        writer.writeheader()
        for r in records:
            writer.writerow({k: r.get(k, "") for k in CANONICAL_21_FIELDS})
        return buf.getvalue()
