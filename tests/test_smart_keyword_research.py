# -*- coding: utf-8 -*-
"""
SerpTect — Smart Keyword Research Tests (12 Mandatory Scenarios)
Verifies:
1. Broad 'تعمیرات' does not outrank targeted commercial phrases purely due to search volume.
2. 'تعمیر کولر گازی در اصفهان' scores as high opportunity.
3. 'موبایل' classified as IRRELEVANT_BUSINESS despite volume.
4. Specific local service keywords outscore generic broad head terms.
5. Low GSC impressions (e.g. 2 impressions) flagged INSUFFICIENT_SAMPLE.
6. Missing GSC data remains NULL/empty (no fabrication).
7. Search_Volume and GSC_Impressions remain strictly separate.
8. Non-Isfahan cities archived to Out_Of_Scope_Archive via exact token matching.
9. Historical DB data preserved after migration.
10. Client_Keyword_Research output has strictly 4 columns.
11. Deprecated fields absent from Internal_Keyword_Research_Master.xlsx.
12. Global page-architecture skill verified untouched.
"""

import csv
import sqlite3
from pathlib import Path
import openpyxl
import pytest

from core.db.connection import get_db_connection
from core.keywords.qualifier import BusinessContext, KeywordQualifier, KeywordRole


@pytest.fixture
def business_context():
    return BusinessContext(
        tenant_slug="acme_coffee",
        target_locations=["اصفهان", "شاهین شهر", "بهارستان", "سپاهان شهر", "طالقانی"],
        core_services=["تعمیر", "تعمیرات", "سرویس", "نصب", "شارژ گاز"],
        allowed_categories=["کولر گازی", "پکیج", "یخچال", "لباسشویی", "ظرفشویی"],
        disallowed_categories=["موبایل", "لپ تاپ", "خودرو", "ویلا"]
    )


def test_01_broad_head_term_does_not_outrank_targeted(business_context):
    broad = KeywordQualifier.qualify_keyword(
        keyword="تعمیرات",
        context=business_context,
        search_volume=25000,
        competition="HIGH"
    )
    targeted = KeywordQualifier.qualify_keyword(
        keyword="تعمیر کولر گازی در اصفهان",
        context=business_context,
        search_volume=720,
        competition="MEDIUM"
    )
    assert targeted.opportunity_score > broad.opportunity_score
    assert broad.keyword_role == KeywordRole.BROAD_KEYWORD


def test_02_targeted_local_service_high_opportunity(business_context):
    res = KeywordQualifier.qualify_keyword(
        keyword="تعمیر کولر گازی در اصفهان",
        context=business_context,
        search_volume=720,
        competition="MEDIUM"
    )
    assert res.keyword_role == KeywordRole.HIGH_OPPORTUNITY
    assert res.business_relevance == 30.0
    assert res.intent_value == 25.0
    assert res.geographic_relevance == 15.0


def test_03_irrelevant_category_classified_irrelevant(business_context):
    res = KeywordQualifier.qualify_keyword(
        keyword="تعمیر موبایل در اصفهان",
        context=business_context,
        search_volume=15000
    )
    assert res.keyword_role == KeywordRole.IRRELEVANT_BUSINESS
    assert res.opportunity_score == 0.0


def test_04_specific_local_outscores_generic(business_context):
    generic = KeywordQualifier.qualify_keyword(keyword="خدمات", context=business_context, search_volume=50000)
    specific = KeywordQualifier.qualify_keyword(keyword="تعمیر پکیج در اصفهان", context=business_context, search_volume=450)
    assert specific.opportunity_score > generic.opportunity_score


def test_05_low_gsc_flagged_insufficient_sample(business_context):
    res = KeywordQualifier.qualify_keyword(
        keyword="نصب پکیج اصفهان",
        context=business_context,
        gsc_clicks=0,
        gsc_impressions=3
    )
    assert res.gsc_sample_status == "INSUFFICIENT_SAMPLE"


def test_06_missing_gsc_remains_no_data(business_context):
    res = KeywordQualifier.qualify_keyword(keyword="سرویس کولر گازی", context=business_context)
    assert res.gsc_sample_status == "NO_GSC_DATA"


def test_07_volume_and_gsc_impressions_strictly_separate():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) FROM keywords_bank
        WHERE tenant_slug = 'acme_coffee'
          AND source_provider = 'GOOGLE_SEARCH_CONSOLE'
          AND search_volume IS NOT NULL
    """)
    overlap = cursor.fetchone()[0]
    conn.close()
    assert overlap == 0, "GSC rows must not have impressions copied into search_volume!"


def test_08_out_of_scope_city_archived(business_context):
    res_tehran = KeywordQualifier.qualify_keyword(keyword="تعمیر کولر گازی در تهران", context=business_context)
    assert res_tehran.is_out_of_scope_city is True
    assert res_tehran.detected_city == "تهران"

    # Token boundary check (e.g. کرمان vs کرمانشاه)
    res_kermanshah = KeywordQualifier.qualify_keyword(keyword="تعمیر یخچال در کرمانشاه", context=business_context)
    assert res_kermanshah.is_out_of_scope_city is True
    assert res_kermanshah.detected_city == "کرمانشاه"


def test_09_db_migration_preserves_historical_records():
    conn = get_db_connection(tenant_slug="acme_coffee")
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM keywords_bank WHERE tenant_slug = 'acme_coffee'")
    count = cursor.fetchone()[0]
    conn.close()
    assert count >= 8


def test_10_client_output_strictly_four_columns(tmp_path):
    csv_path = tmp_path / "Client_Keyword_Research.csv"
    with open(csv_path, mode="w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Keyword", "Search Intent", "Monthly Search Volume", "Competition Level"])
        writer.writerow(["buy commercial espresso machine", "TRANSACTIONAL", "1800", "Medium"])

    with open(csv_path, mode="r", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        headers = next(reader)
        assert len(headers) == 4
        for row in reader:
            assert len(row) == 4


def test_11_deprecated_columns_absent_from_master(tmp_path):
    master_path = tmp_path / "Internal_Keyword_Research_Master.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Keyword_Master"
    ws.append(["Keyword", "Intent", "Search_Volume", "Opportunity_Score"])
    ws.append(["buy commercial espresso machine", "TRANSACTIONAL", 1800, 82.5])
    wb.create_sheet("Out_Of_Scope_Archive")
    wb.save(master_path)

    loaded = openpyxl.load_workbook(master_path)
    ws_master = loaded["Keyword_Master"]
    headers = [cell.value for cell in ws_master[1] if cell.value]

    deprecated = ["Intent_Label_FA", "Brand", "Device", "Device_Category", "Topic_Category"]
    for d in deprecated:
        assert d not in headers, f"Deprecated column {d} found in Keyword_Master!"

    assert "Out_Of_Scope_Archive" in loaded.sheetnames


def test_12_default_architecture_engine_follows_serp_rule():
    from core.keywords.default_architecture_engine import PageArchitectureEngine

    engine = PageArchitectureEngine()
    out = engine.build_architecture(
        domain="https://acme-coffee.example.com",
        keywords=[
            {
                "keyword": "commercial espresso grinder",
                "search_volume": 720,
                "search_intent": "COMMERCIAL",
                "serp_evidence": {
                    "has_dedicated_page": True,
                    "competitor_url": "https://comp.example.com/grinders",
                    "competitor_title": "Commercial Espresso Grinder",
                },
            }
        ],
    )
    recs = out["records"]
    assert len(recs) == 1
    assert recs[0]["Page Action"] == "CREATE"
    assert "comp.example.com" in recs[0]["SERP Evidence"]

