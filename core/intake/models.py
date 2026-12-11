"""
SerpTect — Intake Data Models & Schemas
Defines structured schemas for client project onboarding and briefs.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional, Dict, Any


@dataclass
class PriorityProductOrService:
    name: str
    target_url: str
    margin_tier: str = "MEDIUM"  # HIGH | MEDIUM | LOW


@dataclass
class BusinessProfile:
    brand_name_fa: str
    brand_name_en: str
    primary_domain: str
    business_models: List[str]  # ecommerce, b2b_saas, service, publisher, local_business
    target_countries: List[str] = field(default_factory=lambda: ["IR"])
    target_languages: List[str] = field(default_factory=lambda: ["fa"])
    priority_products_or_services: List[PriorityProductOrService] = field(default_factory=list)
    direct_competitors: List[str] = field(default_factory=list)


@dataclass
class TechnicalContext:
    cms_or_framework: str = "Unknown"
    staging_url: Optional[str] = None
    sitemap_url: Optional[str] = None
    has_gsc_readonly_access: bool = False
    has_ga4_readonly_access: bool = False
    has_server_logs: bool = False


@dataclass
class GovernanceLimits:
    max_crawl_urls: int = 500
    max_serp_api_queries: int = 100
    max_run_cost_usd: float = 5.00
    require_human_approval_at: List[str] = field(default_factory=lambda: [
        "WF-01_ONBOARDING_COMPLETE",
        "WF-18_FINAL_CLIENT_REPORT"
    ])


@dataclass
class ProjectBrief:
    project_id: str
    client_slug: str
    created_at: str
    business_profile: BusinessProfile
    technical_context: TechnicalContext
    governance_limits: GovernanceLimits
    extra_metadata: Dict[str, Any] = field(default_factory=dict)

