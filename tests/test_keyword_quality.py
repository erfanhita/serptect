"""
SerpTect — Keyword Quality & Intelligence Engine Tests
Verifies brand/non-brand separation, intent classification, page type mapping, and cannibalization hazards.
"""

import pytest
from core.keywords.importer import KeywordRecord
from core.keywords.advanced_analyzer import AdvancedKeywordAnalyzer


def test_brand_vs_non_brand_disambiguation():
    brand_tokens = ["فروشگاه کوهنوردی البرز", "البرز کمپ", "AlborzCamp"]

    is_b1, r1 = AdvancedKeywordAnalyzer.is_brand_query("خرید چادر از البرز کمپ", brand_tokens)
    assert is_b1 is True

    is_b2, r2 = AdvancedKeywordAnalyzer.is_brand_query("تخفیف های فروشگاه کوهنوردی البرز", brand_tokens)
    assert is_b2 is True

    is_b3, r3 = AdvancedKeywordAnalyzer.is_brand_query("خرید کوله پشتی کوهنوردی 40 لیتری دیوتر", brand_tokens)
    assert is_b3 is False


def test_recommended_page_type_selection():
    # Comparison
    p1 = AdvancedKeywordAnalyzer.recommend_page_type("مقایسه کوله دیوتر با آسپری", "COMMERCIAL", is_brand=False)
    assert p1 == "COMPARISON_PAGE"

    # Blog guide
    p2 = AdvancedKeywordAnalyzer.recommend_page_type("راهنمای انتخاب چادر کوهنوردی در زمستان", "INFORMATIONAL", is_brand=False)
    assert p2 == "BLOG_GUIDE"

    # Category page
    p3 = AdvancedKeywordAnalyzer.recommend_page_type("انواع کوله پشتی کوهنوردی", "COMMERCIAL", is_brand=False)
    assert p3 == "CATEGORY_PAGE"

    # Product page
    p4 = AdvancedKeywordAnalyzer.recommend_page_type("خرید چادر کوهنوردی 2 نفره فرینو مدل لایت", "TRANSACTIONAL", is_brand=False)
    assert p4 == "PRODUCT_PAGE"


def test_cannibalization_hazard_detection():
    records = [
        KeywordRecord(keyword="خرید چادر کوهنوردی", search_volume=2500, intent="TRANSACTIONAL"),
        KeywordRecord(keyword="راهنمای انتخاب چادر کوهنوردی", search_volume=1800, intent="INFORMATIONAL"),
        KeywordRecord(keyword="قیمت انواع چادر کوهنوردی", search_volume=3100, intent="COMMERCIAL"),
    ]

    analysis = AdvancedKeywordAnalyzer.analyze_dataset(records, brand_tokens=["البرز کمپ"])
    assert analysis["total_keywords"] == 3
    assert analysis["non_brand_keywords_count"] == 3
    assert analysis["brand_keywords_count"] == 0

    # Cannibalization hazard should be flagged because the core entity "چادر کوهنوردی" has conflicting page types
    assert len(analysis["cannibalization_warnings"]) >= 1
    assert "Cannibalization Hazard" in analysis["cannibalization_warnings"][0]
