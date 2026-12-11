"""
SerpTect — Conversational Intake Extractor
Extracts structured business profiles and project briefs from natural language requests.
"""

import re
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple

from core.intake.models import (
    ProjectBrief,
    BusinessProfile,
    TechnicalContext,
    GovernanceLimits,
    PriorityProductOrService,
)


@dataclass
class IntakeExtractionResult:
    is_ready_to_proceed: bool
    brief: Optional[ProjectBrief] = None
    clarification_needed: Optional[str] = None
    extracted_metadata: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)


class ConversationalIntake:
    """Parses natural-language user briefs into strictly validated ProjectBrief objects."""

    DOMAIN_REGEX = re.compile(
        r"(?:https?://)?(?:www\.)?([a-zA-Z0-9][-a-zA-Z0-9]*\.[a-zA-Z]{2,}(?:/[^\s]*)?)",
        re.IGNORECASE
    )

    @classmethod
    def extract_from_text(cls, text: str) -> IntakeExtractionResult:
        clean_text = text.strip()
        warnings = []
        extracted = {}

        # 1. Extract Domain / URL
        domain_match = cls.DOMAIN_REGEX.search(clean_text)
        primary_domain = ""
        extracted_slug_base = ""
        if domain_match:
            raw_url = domain_match.group(1).rstrip("/,;.!?\u061f")
            if not raw_url.startswith(("http://", "https://")):
                primary_domain = "https://" + raw_url
            else:
                primary_domain = raw_url
            parsed = urllib.parse.urlparse(primary_domain)
            extracted_slug_base = parsed.netloc.split(":")[0].replace(".", "_")
            extracted["primary_domain"] = primary_domain

        # 2. Extract Brand Name (English & Persian)
        brand_fa = ""
        brand_en = ""

        # Quotes first
        if "\u00ab" in clean_text and "\u00bb" in clean_text:
            m = re.search(r"\u00ab([^\u00bb]+)\u00bb", clean_text)
            if m:
                brand_fa = m.group(1).strip()
        elif '"' in clean_text:
            m = re.search(r'"([^"]+)"', clean_text)
            if m:
                brand_fa = m.group(1).strip()

        if not brand_fa:
            pat = r"(?:\u0628\u0631\u0646\u062f|\u0633\u0627\u06cc\u062a|\u0641\u0631\u0648\u0634\u06af\u0627\u0647|\u0634\u0631\u06a9\u062a|\u06a9\u0633\u0628\u200c\u0648\u06a9\u0627\u0631|\u0645\u062c\u0645\u0648\u0639\u0647)\s+([^\n.,;:!\u061f]+?)(?:\s+(?:\u0628\u0647|\u062f\u0631|\u0628\u0627|\u0647\u0633\u062a|\u0627\u0633\u062a|\u0628\u0631\u0627\u06cc|\u062f\u0627\u0631\u0645|\u062f\u0627\u0631\u06cc\u0645|\.|\u060c|\u0648)|$)"
            m = re.search(pat, clean_text)
            if m:
                cand = m.group(1).strip()
                cand = re.sub(r"\s+(?:\u0628\u0633\u0627\u0632|\u0627\u06cc\u062c\u0627\u062f \u06a9\u0646|\u0634\u0631\u0648\u0639 \u06a9\u0646|\u0631\u0627\u0647[\u200c\s]?\u0627\u0646\u062f\u0627\u0632\u06cc \u06a9\u0646|\u0628\u0631\u0631\u0633\u06cc \u06a9\u0646|\u0627\u0636\u0627\u0641\u0647 \u06a9\u0646)$", "", cand).strip()
                if cand in {"\u0641\u0631\u0636\u06cc", "\u0622\u0632\u0645\u0627\u06cc\u0634\u06cc", "\u0646\u0645\u0648\u0646\u0647", "\u062a\u0633\u062a"}:
                    brand_fa = "Demo Brand"
                elif cand and cand not in {"\u0633\u0626\u0648", "\u0622\u0646\u0644\u0627\u06cc\u0646", "\u0627\u06cc\u0646\u062a\u0631\u0646\u062a\u06cc", "\u067e\u0631\u0648\u0698\u0647", "\u062c\u062f\u06cc\u062f"}:
                    brand_fa = cand

        # Check English brand words
        en_matches = re.findall(r"\b[A-Z][a-zA-Z0-9]+\b", clean_text)
        if en_matches:
            brand_en = en_matches[0]
            if not brand_fa:
                brand_fa = brand_en

        # Fallbacks if domain was found but brand wasn't
        if not brand_fa and primary_domain:
            parsed_host = urllib.parse.urlparse(primary_domain).netloc.split(".")[0]
            brand_fa = parsed_host.capitalize()
            brand_en = parsed_host.capitalize()
            warnings.append(f"Brand name was automatically inferred from domain '{parsed_host}'.")
        elif not brand_en and brand_fa:
            brand_en = "ClientBrand"

        # 3. Detect Business Models
        business_models = ["ecommerce"]
        lower_text = clean_text.lower()
        if any(w in lower_text for w in ["b2b", "saas", "enterprise", "\u0633\u0627\u0632\u0645\u0627\u0646\u06cc", "\u0646\u0631\u0645\u200c\u0627\u0641\u0632\u0627\u0631"]):
            business_models = ["b2b_saas"]
        elif any(w in lower_text for w in ["service", "consulting", "agency", "repair", "\u062e\u062f\u0645\u0627\u062a", "\u0645\u0634\u0627\u0648\u0631\u0647", "\u067e\u0632\u0634\u06a9\u06cc", "\u062a\u0639\u0645\u06cc\u0631\u0627\u062a"]):
            business_models = ["service"]
        elif any(w in lower_text for w in ["blog", "magazine", "media", "news", "\u0645\u062c\u0644\u0647", "\u0628\u0644\u0627\u06af", "\u062e\u0628\u0631\u06cc", "\u0631\u0633\u0627\u0646\u0647"]):
            business_models = ["publisher"]
        elif any(w in lower_text for w in ["local", "clinic", "restaurant", "\u0645\u062d\u0644\u06cc", "\u06a9\u0644\u06cc\u0646\u06cc\u06a9", "\u0631\u0633\u062a\u0648\u0631\u0627\u0646"]):
            business_models = ["local_business"]

        # 4. Extract Priority Products / Services
        products = []
        prod_matches = re.findall(r"(?:product|products|service|services|category|\u0645\u062d\u0635\u0648\u0644|\u0645\u062d\u0635\u0648\u0644\u0627\u062a|\u0644\u0648\u0627\u0632\u0645|\u062a\u062c\u0647\u06cc\u0632\u0627\u062a|\u062f\u0633\u062a\u0647|\u0641\u0631\u0648\u0634)\s+([^\n.\u060c,;]+)", clean_text, re.IGNORECASE)
        if prod_matches:
            for p_str in prod_matches[:3]:
                clean_p = p_str.strip()
                if len(clean_p) > 2:
                    products.append(PriorityProductOrService(
                        name=clean_p,
                        target_url=f"{primary_domain}/category/{len(products)+1}" if primary_domain else "https://example.com/products",
                        margin_tier="HIGH" if len(products) == 0 else "MEDIUM"
                    ))

        # 5. Extract Competitors
        competitors = []
        comp_matches = re.findall(r"(?:competitor|competitors|versus|vs|\u0631\u0642\u06cc\u0628|\u0631\u0642\u0628\u0627|\u0645\u062b\u0644|\u0645\u0627\u0646\u0646\u062f|\u0645\u0634\u0627\u0628\u0647)\s+([^\n.\u060c,;]+)", clean_text, re.IGNORECASE)
        if comp_matches:
            for c_str in comp_matches:
                for word in c_str.split():
                    if "." in word:
                        competitors.append(word.strip("\u060c.,"))

        # 6. Essential Validation & Slug Generation
        if not primary_domain and not brand_fa:
            return IntakeExtractionResult(
                is_ready_to_proceed=False,
                clarification_needed="Please specify the brand name or website domain so the project can be registered and audited.",
                warnings=warnings
            )

        # Generate Safe Slug (clean alphanumeric and underscores)
        if extracted_slug_base:
            slug = re.sub(r"[^a-z0-9]+", "_", extracted_slug_base.lower()).strip("_")
        else:
            slug_cand = re.sub(r"[^\w]+", "_", brand_fa.lower()).strip("_")
            ascii_chars = re.sub(r"[^a-z0-9]", "_", slug_cand).strip("_")
            if len(ascii_chars) >= 3:
                slug = ascii_chars
            else:
                if "\u0641\u0631\u0636\u06cc" in brand_fa or "\u0622\u0632\u0645\u0627\u06cc\u0634\u06cc" in brand_fa:
                    slug = "hypothetical_shop"
                else:
                    timestamp_suffix = datetime.now().strftime("%m%d_%H%M")
                    slug = f"project_{timestamp_suffix}"

        if not primary_domain:
            primary_domain = f"https://{slug}.local"
            warnings.append(f"No domain provided; assigned synthetic local placeholder domain '{primary_domain}'.")

        project_id = f"prj_{slug}_001"

        b_profile = BusinessProfile(
            brand_name_fa=brand_fa if brand_fa else slug,
            brand_name_en=brand_en if brand_en else slug.capitalize(),
            primary_domain=primary_domain,
            business_models=business_models,
            target_countries=["IR"],
            target_languages=["fa"],
            priority_products_or_services=products,
            direct_competitors=competitors
        )

        tech = TechnicalContext(
            cms_or_framework="Detected via Intake",
            has_gsc_readonly_access=False,
            has_ga4_readonly_access=False,
            has_server_logs=False
        )

        gov = GovernanceLimits(
            max_crawl_urls=50,
            max_serp_api_queries=50,
            max_run_cost_usd=5.00,
            require_human_approval_at=[
                "WF-01_ONBOARDING_COMPLETE",
                "WF-18_FINAL_CLIENT_REPORT"
            ]
        )

        brief = ProjectBrief(
            project_id=project_id,
            client_slug=slug,
            created_at=datetime.now().strftime("%Y-%m-%d"),
            business_profile=b_profile,
            technical_context=tech,
            governance_limits=gov,
            extra_metadata={"raw_intake_prompt": clean_text}
        )

        return IntakeExtractionResult(
            is_ready_to_proceed=True,
            brief=brief,
            extracted_metadata={
                "slug": slug,
                "project_id": project_id,
                "domain": primary_domain,
                "brand_fa": brand_fa,
                "business_models": business_models
            },
            warnings=warnings
        )
