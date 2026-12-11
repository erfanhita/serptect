"""Unit tests for tenant project_brief.yaml schema validation and normalization."""

from pathlib import Path

import pytest

from core.intake.validator import BriefValidator, IntakeValidationError


def test_valid_brief_parsing():
    brief_file = Path.cwd() / "tenants" / "acme_coffee" / "project_brief.yaml"
    raw_data = BriefValidator.load_from_yaml(brief_file)
    brief, _warnings = BriefValidator.validate_and_parse(raw_data)

    assert brief.client_slug == "acme_coffee"
    assert brief.business_profile.brand_name_fa == "Acme Coffee Supply"
    assert brief.business_profile.brand_name_en == "Acme Coffee Supply"
    assert str(brief.business_profile.primary_domain).rstrip("/") == "https://acme-coffee.example.com"
    assert "ecommerce" in brief.business_profile.business_models


def test_invalid_brief_missing_required_fields():
    with pytest.raises(IntakeValidationError):
        BriefValidator.validate_and_parse({"client_slug": "broken"})
