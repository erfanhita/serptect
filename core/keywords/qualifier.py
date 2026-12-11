# -*- coding: utf-8 -*-
"""
SerpTect — Commercial Keyword Qualifier & Opportunity Scoring Engine
Provides:
1. Seed Expansion & Lineage Tracking.
2. 7-Class Keyword Role Categorization.
3. Explainable 0-100 Opportunity Score:
   - Business Relevance (30 pts)
   - Intent / Commercial Value (25 pts)
   - Geographic Relevance (15 pts)
   - Specificity (15 pts)
   - Search Demand (10 pts)
   - Competition Feasibility (5 pts)
4. Domain & City Filtering (target geo scope + Out_Of_Scope_Archive).
5. Strict distinction between GSC (First-Party Measured) and SEO Signal (Third-Party Estimate).
"""

import math
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple, Any

from core.keywords.intent_classifier import IntentClassifier


class KeywordRole:
    SEED_ONLY = "SEED_ONLY"
    BROAD_KEYWORD = "BROAD_KEYWORD"
    EXPANSION_CANDIDATE = "EXPANSION_CANDIDATE"
    QUALIFIED_KEYWORD = "QUALIFIED_KEYWORD"
    HIGH_OPPORTUNITY = "HIGH_OPPORTUNITY"
    IRRELEVANT_BUSINESS = "IRRELEVANT_BUSINESS"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"


@dataclass
class BusinessContext:
    tenant_slug: str
    target_locations: List[str]               # e.g., ["Austin", "Dallas"] or localized city tokens
    core_services: List[str]                  # e.g., ["repair", "service", "install"]
    allowed_categories: List[str]             # e.g., core product/service categories
    disallowed_categories: List[str]          # e.g., out-of-scope verticals
    allowed_installation_categories: List[str] = field(default_factory=list)
    other_cities_archive: List[str] = field(default_factory=lambda: [
        "\u062a\u0647\u0631\u0627\u0646", "\u0645\u0634\u0647\u062f", "\u0634\u06cc\u0631\u0627\u0632", "\u062a\u0628\u0631\u06cc\u0632", "\u06a9\u0631\u062c", "\u0627\u0647\u0648\u0627\u0632", "\u0642\u0645", "\u0631\u0634\u062a", "\u06a9\u0631\u0645\u0627\u0646\u0634\u0627\u0647", "\u0632\u0627\u0647\u062f\u0627\u0646",
        "\u0627\u0631\u0648\u0645\u06cc\u0647", "\u06cc\u0632\u062f", "\u0647\u0645\u062f\u0627\u0646", "\u0642\u0632\u0648\u06cc\u0646", "\u0633\u0646\u0646\u062f\u062c", "\u0628\u0646\u062f\u0631\u0639\u0628\u0627\u0633", "\u0632\u0646\u062c\u0627\u0646", "\u0633\u0627\u0631\u06cc", "\u0628\u0648\u0634\u0647\u0631", "\u06af\u0631\u06af\u0627\u0646", "\u06a9\u0631\u0645\u0627\u0646"
    ])


@dataclass
class QualificationResult:
    keyword: str
    parent_seed: Optional[str]
    keyword_role: str
    intent: str
    search_volume: Optional[int]
    competition: Optional[str]
    competition_index: Optional[float]
    opportunity_score: float
    business_relevance: float
    intent_value: float
    geographic_relevance: float
    specificity: float
    search_demand: float
    competition_feasibility: float
    decision_reason: str
    is_out_of_scope_city: bool
    detected_city: Optional[str]
    gsc_sample_status: str                    # SUFFICIENT, INSUFFICIENT_SAMPLE, NO_GSC_DATA


class KeywordQualifier:
    """Evaluates business qualification, intent, and computes explainable Opportunity Score."""

    @classmethod
    def extract_tokens(cls, text: str) -> List[str]:
        return re.findall(r"[\w\u0600-\u06FF]+", text.strip().lower())

    @classmethod
    def match_phrase_token(cls, phrase: str, keyword: str) -> bool:
        """Exact token-sequence or boundary match (prevents partial city/word collisions)."""
        kw_clean = f" {keyword.strip().lower()} "
        target = f" {phrase.strip().lower()} "
        return target in kw_clean

    @classmethod
    def qualify_keyword(
        cls,
        keyword: str,
        context: BusinessContext,
        parent_seed: Optional[str] = None,
        search_volume: Optional[int] = None,
        competition: Optional[str] = None,
        competition_index: Optional[float] = None,
        gsc_clicks: int = 0,
        gsc_impressions: int = 0,
        gsc_ctr: float = 0.0,
        gsc_pos: float = 0.0,
    ) -> QualificationResult:
        kw_clean = keyword.strip()
        tokens = cls.extract_tokens(kw_clean)
        intent, is_uncertain, intent_rationale = IntentClassifier.classify(kw_clean)

        # 1. Out of Scope City Check
        is_target_city = any(cls.match_phrase_token(loc, kw_clean) for loc in context.target_locations)
        detected_other_city = None
        for other_city in context.other_cities_archive:
            if cls.match_phrase_token(other_city, kw_clean):
                detected_other_city = other_city
                break

        is_out_of_scope_city = bool(detected_other_city and not is_target_city)

        # 2. Disallowed Category Check (IRRELEVANT_BUSINESS)
        is_irrelevant = any(cls.match_phrase_token(dis, kw_clean) for dis in context.disallowed_categories)
        if is_irrelevant:
            return QualificationResult(
                keyword=kw_clean,
                parent_seed=parent_seed,
                keyword_role=KeywordRole.IRRELEVANT_BUSINESS,
                intent=intent,
                search_volume=search_volume,
                competition=competition,
                competition_index=competition_index,
                opportunity_score=0.0,
                business_relevance=0.0,
                intent_value=0.0,
                geographic_relevance=0.0,
                specificity=0.0,
                search_demand=0.0,
                competition_feasibility=0.0,
                decision_reason=f"Matches irrelevant/disallowed category outside business scope.",
                is_out_of_scope_city=is_out_of_scope_city,
                detected_city=detected_other_city,
                gsc_sample_status="INSUFFICIENT_SAMPLE" if 0 < gsc_impressions < 10 else ("SUFFICIENT" if gsc_impressions >= 10 else "NO_GSC_DATA")
            )

        # 3. Factor 1: Business Relevance (Max 30)
        has_allowed_cat = any(cls.match_phrase_token(cat, kw_clean) for cat in context.allowed_categories)
        has_service = any(cls.match_phrase_token(srv, kw_clean) for srv in context.core_services)
        
        # Installation rule: if install token is present, must match allowed_installation_categories if specified
        if ("install" in tokens or "\u0646\u0635\u0628" in tokens) and context.allowed_installation_categories:
            has_valid_install_target = any(cls.match_phrase_token(cat, kw_clean) for cat in context.allowed_installation_categories)
            if not has_valid_install_target:
                has_service = False # downweight install for small items

        if has_allowed_cat and has_service:
            business_relevance = 30.0
        elif has_allowed_cat or has_service:
            business_relevance = 20.0
        elif len(tokens) <= 2:
            business_relevance = 10.0
        else:
            business_relevance = 5.0

        # 4. Factor 2: Intent / Commercial Value (Max 25)
        if intent == "TRANSACTIONAL":
            intent_value = 25.0
        elif intent == "COMMERCIAL":
            intent_value = 18.0
        elif intent == "INFORMATIONAL":
            # high value for troubleshooting/error keywords that convert to service calls
            if any(t in kw_clean for t in ["error code", "not working", "why", "\u0639\u0644\u062a", "\u0686\u0631\u0627", "\u0627\u0631\u0648\u0631", "\u06a9\u062f \u062e\u0637\u0627", "\u062e\u0631\u0627\u0628\u06cc", "\u0631\u0648\u0634\u0646 \u0646\u0634\u062f\u0646"]):
                intent_value = 14.0
            else:
                intent_value = 8.0
        elif intent == "NAVIGATIONAL":
            intent_value = 12.0
        else:
            intent_value = 5.0

        # 5. Factor 3: Geographic Relevance (Max 15)
        if is_target_city:
            geographic_relevance = 15.0
        elif is_out_of_scope_city:
            geographic_relevance = 0.0
        else:
            # Location-agnostic service terms (can still convert locally via localized landing page)
            geographic_relevance = 10.0

        # 6. Factor 4: Specificity (Max 15)
        token_count = len(tokens)
        if token_count >= 4:
            specificity = 15.0
        elif token_count == 3:
            specificity = 12.0
        elif token_count == 2:
            specificity = 7.0
        else:
            specificity = 2.0  # single broad word

        # 7. Factor 5: Search Demand (Max 10) - Logarithmic scaling
        vol = search_volume or 0
        if vol >= 5000:
            search_demand = 10.0
        elif vol >= 1000:
            search_demand = 8.5
        elif vol >= 300:
            search_demand = 7.0
        elif vol >= 50:
            search_demand = 5.0
        elif vol > 0:
            search_demand = 3.0
        else:
            search_demand = 1.0

        # 8. Factor 6: Competition Feasibility (Max 5)
        comp_norm = (competition or "").upper()
        if comp_norm == "LOW" or (competition_index is not None and competition_index < 0.3):
            competition_feasibility = 5.0
        elif comp_norm == "MEDIUM" or (competition_index is not None and competition_index < 0.7):
            competition_feasibility = 3.5
        elif comp_norm == "HIGH":
            competition_feasibility = 2.0
        else:
            competition_feasibility = 3.0

        # GSC Sample status
        if gsc_impressions >= 10:
            gsc_sample_status = "SUFFICIENT"
        elif 0 < gsc_impressions < 10:
            gsc_sample_status = "INSUFFICIENT_SAMPLE"
        else:
            gsc_sample_status = "NO_GSC_DATA"

        total_score = round(
            business_relevance + intent_value + geographic_relevance + specificity + search_demand + competition_feasibility,
            2
        )

        # Role Determination
        if token_count == 1 and not has_allowed_cat and vol > 1000:
            role = KeywordRole.BROAD_KEYWORD
            reason = f"High-volume generic head term lacking service focus (Score: {total_score})."
        elif is_out_of_scope_city:
            role = KeywordRole.REVIEW_REQUIRED
            reason = f"Out-of-scope city '{detected_other_city}' archived for national expansion."
        elif total_score >= 70.0 and (has_allowed_cat and has_service):
            role = KeywordRole.HIGH_OPPORTUNITY
            reason = f"High commercial/local relevance with strong conversion potential (Score: {total_score})."
        elif total_score >= 50.0:
            role = KeywordRole.QUALIFIED_KEYWORD
            reason = f"Qualified target keyword with verified intent (Score: {total_score})."
        elif search_volume is None and gsc_impressions == 0:
            role = KeywordRole.EXPANSION_CANDIDATE
            reason = f"Discovered phrase awaiting search volume verification (Score: {total_score})."
        else:
            role = KeywordRole.QUALIFIED_KEYWORD
            reason = f"Evaluated keyword (Score: {total_score})."

        return QualificationResult(
            keyword=kw_clean,
            parent_seed=parent_seed,
            keyword_role=role,
            intent=intent,
            search_volume=search_volume,
            competition=competition,
            competition_index=competition_index,
            opportunity_score=total_score,
            business_relevance=business_relevance,
            intent_value=intent_value,
            geographic_relevance=geographic_relevance,
            specificity=specificity,
            search_demand=search_demand,
            competition_feasibility=competition_feasibility,
            decision_reason=reason,
            is_out_of_scope_city=is_out_of_scope_city,
            detected_city=detected_other_city,
            gsc_sample_status=gsc_sample_status
        )

