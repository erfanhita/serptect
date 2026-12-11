"""
SerpTect — Schema & GEO Analyzer Acceptance Tests
Verifies JSON-LD, OpenGraph, and Microdata extraction with extruct,
llms.txt checking, and AI search engine citability scoring.
"""

import pytest
from core.crawler.schema_geo_analyzer import SchemaGeoAnalyzer
from core.providers.provenance import DataProvenance


SAMPLE_HTML_WITH_SCHEMAS = """<!DOCTYPE html>
<html lang="fa">
<head>
    <meta charset="utf-8">
    <title>فروشگاه لوازم کوهنوردی البرز کمپ | مرجع تخصصی چادر و کوله</title>
    <meta name="description" content="خرید انواع چادر کمپینگ و کوله پشتی کوهنوردی با گارانتی معتبر.">
    <!-- OpenGraph -->
    <meta property="og:title" content="فروشگاه لوازم کوهنوردی البرز کمپ">
    <meta property="og:description" content="مرجع تخصصی خرید کوله و چادر کوهنوردی اصل">
    <meta property="og:type" content="website">
    <meta property="og:url" content="https://alborzcamp.example.com">
    <!-- JSON-LD Organization -->
    <script type="application/ld+json">
    {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": "البرز کمپ",
        "url": "https://alborzcamp.example.com",
        "logo": "https://alborzcamp.example.com/logo.png"
    }
    </script>
    <!-- JSON-LD Breadcrumbs -->
    <script type="application/ld+json">
    {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [{
            "@type": "ListItem",
            "position": 1,
            "name": "خانه",
            "item": "https://alborzcamp.example.com"
        }, {
            "@type": "ListItem",
            "position": 2,
            "name": "کوله پشتی",
            "item": "https://alborzcamp.example.com/backpacks"
        }]
    }
    </script>
</head>
<body>
    <h1>تجهیزات و کوله پشتی‌های کوهنوردی تخصصی</h1>
    <h2>راهنمای انتخاب کوله پشتی</h2>
    <p>کوله پشتی‌های کوهنوردی بر اساس حجم و نوع پیمایش به دسته‌های مختلف تقسیم می‌شوند.</p>
    <ul>
        <li>کوله یک روزه: ۲۰ تا ۳۵ لیتر</li>
        <li>کوله چند روزه: ۴۵ تا ۶۵ لیتر</li>
    </ul>
    <p>نویسنده: تیم کارشناسی البرز کمپ</p>
</body>
</html>
"""

SAMPLE_HTML_BARE = """<!DOCTYPE html>
<html>
<head><title>Bare Page</title></head>
<body><p>No schemas or headings here.</p></body>
</html>
"""


def test_schema_extraction_jsonld_and_opengraph():
    """Verifies that extruct properly parses JSON-LD Organization, Breadcrumbs, and OpenGraph."""
    res = SchemaGeoAnalyzer.extract_structured_data(SAMPLE_HTML_WITH_SCHEMAS, base_url="https://alborzcamp.example.com")

    assert res["total_schemas_found"] >= 2
    assert "Organization" in res["schema_types"]
    assert "BreadcrumbList" in res["schema_types"]

    # Organization detected
    assert res["detected_schemas"]["Organization"] is True
    assert res["detected_schemas"]["BreadcrumbList"] is True

    # Missing schemas recognized
    assert "Product" in res["missing_recommended"]
    assert "FAQPage" in res["missing_recommended"]

    # OpenGraph extracted
    assert len(res["opengraph"]) >= 1


def test_geo_citability_scoring_high():
    """Verifies GEO citability scoring on rich authoritative content."""
    schemas = SchemaGeoAnalyzer.extract_structured_data(SAMPLE_HTML_WITH_SCHEMAS)
    geo = SchemaGeoAnalyzer.evaluate_geo_citability(
        SAMPLE_HTML_WITH_SCHEMAS,
        schemas,
        llms_txt_exists=True
    )

    assert geo["geo_score"] >= 80
    assert geo["tier"] == "OPTIMAL"
    assert geo["data_provenance"] == DataProvenance.FIELD_OBSERVED.value
    assert geo["checks"]["entity_schema"] is True
    assert geo["checks"]["content_schema"] is True
    assert geo["checks"]["opengraph_metadata"] is True
    assert geo["checks"]["llms_txt"] is True


def test_geo_citability_scoring_bare():
    """Verifies low score and actionable recommendations for bare pages."""
    schemas = SchemaGeoAnalyzer.extract_structured_data(SAMPLE_HTML_BARE)
    geo = SchemaGeoAnalyzer.evaluate_geo_citability(
        SAMPLE_HTML_BARE,
        schemas,
        llms_txt_exists=False
    )

    assert geo["geo_score"] < 50
    assert geo["tier"] == "NEEDS_IMPROVEMENT"
    assert len(geo["recommendations"]) >= 3


def test_llms_txt_bounded_check():
    """Verifies that check_llms_txt runs safely and returns structured output."""
    res = SchemaGeoAnalyzer.check_llms_txt("https://example.com")
    assert res["status"] in {"PRESENT", "MISSING"}
    assert "llms_txt_url" in res
    assert res["data_provenance"] == DataProvenance.FIELD_OBSERVED.value


def test_audit_findings_generation():
    """Verifies conversion of Schema and GEO deficiencies into standard findings."""
    schemas = SchemaGeoAnalyzer.extract_structured_data(SAMPLE_HTML_BARE)
    geo = SchemaGeoAnalyzer.evaluate_geo_citability(SAMPLE_HTML_BARE, schemas, False)
    llms = SchemaGeoAnalyzer.check_llms_txt("https://example.com")

    findings = SchemaGeoAnalyzer.generate_audit_findings(
        url="https://example.com",
        structured_data=schemas,
        geo_analysis=geo,
        llms_txt_status=llms
    )

    assert len(findings) >= 3
    issue_ids = [f["issue_id"] for f in findings]
    assert "GEO-SCHEMA-001" in issue_ids  # Missing Organization
    assert "GEO-LLMS-001" in issue_ids    # Missing llms.txt
    assert "GEO-CITABILITY-001" in issue_ids  # Low score

    for f in findings:
        assert f["data_provenance"] == DataProvenance.FIELD_OBSERVED.value
        assert f["source"] == "SCHEMA_GEO_AUDIT"
