"""
SerpTect — Client Intake & Brief Validator
Parses, validates, and diagnoses client project briefs.
"""

import os
import re
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional
import yaml

from core.intake.models import (
    ProjectBrief,
    BusinessProfile,
    TechnicalContext,
    GovernanceLimits,
    PriorityProductOrService,
)


class IntakeValidationError(Exception):
    """Raised when critical brief validation fails."""
    pass


class BriefValidator:
    """Validates and analyzes ProjectBrief data."""

    REQUIRED_ROOT_FIELDS = ["project_id", "client_slug", "business_profile"]
    REQUIRED_PROFILE_FIELDS = ["brand_name_fa", "primary_domain", "business_models"]

    @staticmethod
    def load_from_yaml(file_path: Path) -> Dict[str, Any]:
        """Loads brief data from YAML file."""
        if not file_path.exists():
            raise FileNotFoundError(f"Brief file does not exist: {file_path}")
        with open(file_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
            if not isinstance(data, dict):
                raise IntakeValidationError("Brief YAML must define a top-level dictionary.")
            return data

    @classmethod
    def validate_and_parse(cls, raw_data: Dict[str, Any]) -> Tuple[ProjectBrief, List[str]]:
        """
        Validates raw dictionary data, produces a ProjectBrief instance,
        and returns a list of diagnostic warnings/missing optional fields.
        """
        missing_fields: List[str] = []
        warnings: List[str] = []

        # 1. Check Root Fields
        for req in cls.REQUIRED_ROOT_FIELDS:
            if req not in raw_data or not raw_data[req]:
                missing_fields.append(f"Root field '{req}' is required.")

        if missing_fields:
            raise IntakeValidationError("; ".join(missing_fields))

        client_slug = str(raw_data["client_slug"]).strip().lower()
        if not re.match(r"^[a-z0-9_\-]+$", client_slug):
            raise IntakeValidationError(
                f"client_slug '{client_slug}' is invalid. Must use only lowercase alphanumeric, dashes, or underscores."
            )

        # 2. Check Business Profile
        b_data = raw_data.get("business_profile", {})
        for req in cls.REQUIRED_PROFILE_FIELDS:
            if req not in b_data or not b_data[req]:
                missing_fields.append(f"business_profile.{req} is required.")

        if missing_fields:
            raise IntakeValidationError("; ".join(missing_fields))

        # Check domain format
        domain = str(b_data["primary_domain"]).strip()
        if not domain.startswith(("http://", "https://")):
            warnings.append(f"primary_domain '{domain}' should include protocol (https://).")
            domain = "https://" + domain

        # Parse priority products
        products = []
        for p in b_data.get("priority_products_or_services", []):
            if isinstance(p, dict) and "name" in p and "target_url" in p:
                products.append(PriorityProductOrService(
                    name=p["name"],
                    target_url=p["target_url"],
                    margin_tier=p.get("margin_tier", "MEDIUM")
                ))

        if not products:
            warnings.append("No priority products or services defined in business profile.")

        competitors = b_data.get("direct_competitors", [])
        if not competitors:
            warnings.append("No direct competitors listed.")

        profile = BusinessProfile(
            brand_name_fa=b_data["brand_name_fa"],
            brand_name_en=b_data.get("brand_name_en", ""),
            primary_domain=domain,
            business_models=b_data["business_models"],
            target_countries=b_data.get("target_countries", ["IR"]),
            target_languages=b_data.get("target_languages", ["fa"]),
            priority_products_or_services=products,
            direct_competitors=competitors,
        )

        # 3. Check Technical Context
        t_data = raw_data.get("technical_context", {})
        if not t_data.get("has_gsc_readonly_access"):
            warnings.append("GSC read-only access is false; reliance will be on external crawler and fixtures.")
        if not t_data.get("has_server_logs"):
            warnings.append("Server logs unavailable; crawl budget audit will be restricted to external estimates.")

        tech = TechnicalContext(
            cms_or_framework=t_data.get("cms_or_framework", "Unknown"),
            staging_url=t_data.get("staging_url"),
            sitemap_url=t_data.get("sitemap_url"),
            has_gsc_readonly_access=bool(t_data.get("has_gsc_readonly_access", False)),
            has_ga4_readonly_access=bool(t_data.get("has_ga4_readonly_access", False)),
            has_server_logs=bool(t_data.get("has_server_logs", False)),
        )

        # 4. Check Governance Limits
        g_data = raw_data.get("governance_limits") or raw_data.get("governance_and_limits") or {}
        gov = GovernanceLimits(
            max_crawl_urls=int(g_data.get("max_crawl_urls", 500)),
            max_serp_api_queries=int(g_data.get("max_serp_api_queries", 100)),
            max_run_cost_usd=float(g_data.get("max_run_cost_usd", 5.00)),
            require_human_approval_at=g_data.get("require_human_approval_at", [
                "WF-01_ONBOARDING_COMPLETE",
                "WF-18_FINAL_CLIENT_REPORT"
            ]),
        )

        brief = ProjectBrief(
            project_id=str(raw_data["project_id"]),
            client_slug=client_slug,
            created_at=str(raw_data.get("created_at", "")),
            business_profile=profile,
            technical_context=tech,
            governance_limits=gov,
            extra_metadata=raw_data.get("extra_metadata", {}),
        )

        return brief, warnings

    @staticmethod
    def initialize_client_workspace(workspace_root: Path, brief: ProjectBrief) -> Path:
        """
        Creates the standardized client workspace directories inside tenants/<client_slug>/
        under strict isolation.
        """
        client_dir = workspace_root / "tenants" / brief.client_slug
        dirs_to_create = [
            client_dir / "data",
            client_dir / "artifacts",
            client_dir / "reports",
            client_dir / "knowledge",
            client_dir / "checkpoints",
            client_dir / "imports",
        ]
        for d in dirs_to_create:
            d.mkdir(parents=True, exist_ok=True)

        # Save normalized brief.yaml
        brief_path = client_dir / "project_brief.yaml"
        # Only write if not already existing
        if not brief_path.exists():
            with open(brief_path, "w", encoding="utf-8") as f:
                yaml.dump({
                    "project_id": brief.project_id,
                    "client_slug": brief.client_slug,
                    "created_at": brief.created_at,
                    "business_profile": {
                        "brand_name_fa": brief.business_profile.brand_name_fa,
                        "brand_name_en": brief.business_profile.brand_name_en,
                        "primary_domain": brief.business_profile.primary_domain,
                        "business_models": brief.business_profile.business_models,
                        "target_countries": brief.business_profile.target_countries,
                        "target_languages": brief.business_profile.target_languages,
                        "direct_competitors": brief.business_profile.direct_competitors,
                    },
                    "technical_context": {
                        "cms_or_framework": brief.technical_context.cms_or_framework,
                        "sitemap_url": brief.technical_context.sitemap_url,
                        "has_gsc_readonly_access": brief.technical_context.has_gsc_readonly_access,
                    },
                    "governance_limits": {
                        "max_crawl_urls": brief.governance_limits.max_crawl_urls,
                        "max_run_cost_usd": brief.governance_limits.max_run_cost_usd,
                    }
                }, f, allow_unicode=True)

        return client_dir
