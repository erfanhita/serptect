"""
SerpTect — Provider Layer & Shared Tools Tests
Verifies tools catalog, absence of fake APIs, and multi-source CSV ingestion.
"""

import pytest
from pathlib import Path
from core.providers.shared_tools import SharedToolsAdvisor, SHARED_TOOLS_CATALOG
from core.providers.csv_importer_provider import UserCSVProvider
from core.providers.provenance import DataProvenance


def test_shared_tools_catalog_completeness():
    tools = SharedToolsAdvisor.list_all()
    assert len(tools) == 12

    seo_tools = SharedToolsAdvisor.get_seo_tools()
    assert len(seo_tools) == 5  # Semrush, KWFinder, Ubersuggest, AnswerThePublic, SEOptimer

    semrush = SharedToolsAdvisor.get_tool("semrush")
    assert semrush is not None
    assert semrush.priority == "A"
    assert "No programmatic REST API" in semrush.limitations[0]
    assert semrush.automation_level == "SEMI_AUTOMATED_EXPORT"


def test_format_status_table_renders_valid_markdown():
    table = SharedToolsAdvisor.format_status_table()
    assert "| **Semrush** |" in table
    assert "| **KWFinder (Mangools)** |" in table
    assert "| **Canva** |" in table
    assert "| **Skillshare** |" in table


def test_user_csv_provider_parses_semrush_export(tmp_path):
    csv_file = tmp_path / "semrush_keywords.csv"
    csv_file.write_text("""Keyword,Search Volume,CPC (USD),Competitive Density,Intent
خرید کوله پشتی کوهنوردی,2400,0.45,0.70,Commercial
قیمت چادر کمپینگ دو نفره,1800,0.55,0.85,Transactional
بهترین مارک های چادر کوهنوردی,3200,0.30,0.50,Informational
کوله کوهنوردی ارزان,950,0.20,0.40,Commercial
""", encoding="utf-8")

    records = UserCSVProvider.load_keywords(csv_file)
    assert len(records) == 4
    assert records[0].keyword == "خرید کوله پشتی کوهنوردی"
    assert records[0].search_volume == 2400
    assert records[0].cpc_usd == 0.45
    assert records[0].competition_index == 0.70
    assert records[0].data_provenance == DataProvenance.USER_IMPORTED.value
    assert records[0].source_provider == "SEMRUSH_EXPORT"


def test_user_csv_provider_handles_missing_values_without_fabrication(tmp_path):
    csv_file = tmp_path / "custom_queries.csv"
    csv_file.write_text("""Query,Volume,CPC
چادر مسافرتی سبک,N/A,-
کیسه خواب الیاف,1200,null
راهنمای بستن کوله پشتی,,
""", encoding="utf-8")

    records = UserCSVProvider.load_keywords(csv_file)
    assert len(records) == 3

    # Missing volume remains 0 without inventing random numbers
    assert records[0].search_volume == 0
    assert records[0].cpc_usd == 0.0

    # Provided volume is preserved
    assert records[1].search_volume == 1200
    assert records[1].cpc_usd == 0.0

    assert records[2].search_volume == 0
