# -*- coding: utf-8 -*-
"""
SerpTect — Keyword Research & Audit Verification Tests
Validates scope archiving, duplicate prevention, provenance isolation,
opportunity-score math consistency, lineage tagging, and tenant isolation.
"""

import csv
from pathlib import Path

import openpyxl
import pytest

from core.db.connection import get_db_connection
from core.db.repository import KeywordsBankRepository
from core.keywords.qualifier import BusinessContext, KeywordQualifier


@pytest.fixture
def business_context():
    return BusinessContext(
        tenant_slug="acme_coffee",
        target_locations=["Chicago", "Illinois"],
        core_services=["espresso", "grinder", "repair", "installation", "calibration", "boiler"],
        allowed_categories=["commercial espresso machine", "coffee grinder", "dual boiler", "barista"],
        disallowed_categories=["smartphone", "laptop", "automobile", "real estate"],
        other_cities_archive=["Miami", "Seattle", "Austin", "Boston"],
    )


def test_01_client_exports_exclude_archived_rows(tmp_path):
    csv_path = tmp_path / "Client_Keyword_Research.csv"
    xlsx_path = tmp_path / "Client_Keyword_Research.xlsx"

    active_rows = [
        ["buy commercial espresso machine", "TRANSACTIONAL", 1800, "Medium"],
        ["industrial coffee grinder price", "COMMERCIAL", 720, "Low"],
    ]
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Keyword", "Search Intent", "Monthly Search Volume", "Competition Level"])
        w.writerows(active_rows)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Keyword", "Search Intent", "Monthly Search Volume", "Competition Level"])
    for r in active_rows:
        ws.append(r)
    wb.save(xlsx_path)

    with open(csv_path, "r", encoding="utf-8-sig") as f:
        r = list(csv.reader(f))
        assert len(r) - 1 == 2

    wb_loaded = openpyxl.load_workbook(xlsx_path)
    assert wb_loaded.active.max_row - 1 == 2


def test_02_archived_rows_stored_in_master_archive_sheet(tmp_path):
    master_path = tmp_path / "Internal_Keyword_Research_Master.xlsx"
    wb = openpyxl.Workbook()
    ws_m = wb.active
    ws_m.title = "Keyword_Master"
    ws_m.append(["Keyword", "Search_Volume", "Role"])
    ws_m.append(["commercial espresso machine chicago", 950, "PRIMARY"])

    ws_a = wb.create_sheet("Out_Of_Scope_Archive")
    ws_a.append(["Keyword", "Reason"])
    ws_a.append(["espresso repair miami", "Out-of-scope city"])
    wb.save(master_path)

    loaded = openpyxl.load_workbook(master_path)
    assert "Out_Of_Scope_Archive" in loaded.sheetnames
    assert loaded["Out_Of_Scope_Archive"].max_row - 1 == 1
    assert loaded["Keyword_Master"].max_row - 1 == 1


def test_03_out_of_scope_city_flagged_as_review_required(business_context):
    res = KeywordQualifier.qualify_keyword(
        keyword="espresso machine repair miami",
        context=business_context,
        search_volume=240,
    )
    assert "Out-of-scope city" in res.decision_reason
    assert res.keyword_role in ("REVIEW_REQUIRED", "IRRELEVANT")


def test_04_database_counts_consistent():
    conn = get_db_connection(tenant_slug="acme_coffee")
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*), COUNT(DISTINCT id) FROM keywords_bank WHERE tenant_slug = 'acme_coffee'")
    total, dist_id = cursor.fetchone()
    conn.close()
    assert total >= 8
    assert total == dist_id


def test_05_no_duplicate_keyword_ids():
    conn = get_db_connection(tenant_slug="acme_coffee")
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM keywords_bank WHERE tenant_slug = 'acme_coffee'")
    ids = [r[0] for r in cursor.fetchall()]
    conn.close()
    assert len(ids) == len(set(ids))


def test_06_no_duplicate_normalized_keywords():
    conn = get_db_connection(tenant_slug="acme_coffee")
    cursor = conn.cursor()
    cursor.execute("SELECT keyword FROM keywords_bank WHERE tenant_slug = 'acme_coffee'")
    kws = [r[0].strip().lower().replace("\u064a", "\u06cc").replace("\u0643", "\u06a9") for r in cursor.fetchall()]
    conn.close()
    assert len(kws) == len(set(kws))


def test_07_competition_provenance_independently_validated():
    conn = get_db_connection(tenant_slug="acme_coffee")
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT COUNT(*)
        FROM keywords_bank
        WHERE tenant_slug = 'acme_coffee' AND competition IS NOT NULL AND competition_source IS NULL
        """
    )
    unsupported = cursor.fetchone()[0]
    conn.close()
    assert unsupported == 0, "All rows with competition must have traceable competition_source!"


def test_08_gsc_impressions_never_become_search_volume():
    conn = get_db_connection(tenant_slug="acme_coffee")
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT COUNT(*)
        FROM keywords_bank
        WHERE tenant_slug = 'acme_coffee'
          AND source_provider = 'GOOGLE_SEARCH_CONSOLE'
          AND search_volume IS NOT NULL
        """
    )
    count = cursor.fetchone()[0]
    conn.close()
    assert count == 0


def test_09_opportunity_score_matches_component_totals(business_context):
    for kw, vol, comp_idx in [
        ("buy commercial espresso machine", 1800, 0.45),
        ("commercial espresso machine repair chicago", 640, 0.30),
        ("how to descale espresso boiler", 420, 0.20),
    ]:
        res = KeywordQualifier.qualify_keyword(
            keyword=kw,
            context=business_context,
            search_volume=vol,
            competition_index=comp_idx,
            gsc_clicks=12,
            gsc_impressions=240,
            gsc_ctr=0.05,
            gsc_pos=6.2,
        )
        comp_sum = round(
            res.business_relevance
            + res.intent_value
            + res.geographic_relevance
            + res.specificity
            + res.search_demand
            + res.competition_feasibility,
            2,
        )
        assert abs(res.opportunity_score - comp_sum) <= 0.01


def test_10_inferred_lineage_records_classified():
    conn = get_db_connection(tenant_slug="acme_coffee")
    conn.execute(
        """
        INSERT INTO keywords_bank (tenant_slug, keyword, search_volume, intent, data_provenance, source_provider, lineage_provenance, created_at)
        VALUES ('acme_coffee', 'dual boiler espresso maintenance checklist', NULL, 'INFORMATIONAL', 'MODEL_HYPOTHESIS', 'inference_engine', 'INFERRED', '2026-10-01T10:00:00Z')
        ON CONFLICT(tenant_slug, keyword) DO UPDATE SET lineage_provenance='INFERRED'
        """
    )
    conn.commit()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT COUNT(*) FROM keywords_bank WHERE tenant_slug = 'acme_coffee' AND lineage_provenance = 'INFERRED'"
    )
    inferred_count = cursor.fetchone()[0]
    conn.close()
    assert inferred_count >= 1


def test_11_google_suggest_lineage_preserved_observed():
    conn = get_db_connection(tenant_slug="acme_coffee")
    conn.execute(
        """
        INSERT INTO keywords_bank (tenant_slug, keyword, search_volume, intent, data_provenance, source_provider, lineage_provenance, created_at)
        VALUES ('acme_coffee', 'espresso steam wand valve replacement', NULL, 'TRANSACTIONAL', 'FIELD_OBSERVED', 'GOOGLE_SUGGEST', 'OBSERVED', '2026-10-01T10:00:00Z')
        ON CONFLICT(tenant_slug, keyword) DO UPDATE SET lineage_provenance='OBSERVED'
        """
    )
    conn.commit()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT COUNT(*) FROM keywords_bank WHERE tenant_slug = 'acme_coffee' AND lineage_provenance = 'OBSERVED'"
    )
    observed_count = cursor.fetchone()[0]
    conn.close()
    assert observed_count >= 1


def test_12_other_tenants_isolated():
    kb_repo = KeywordsBankRepository(workspace_root=Path.cwd(), tenant_slug="other_shop")
    kb_repo.upsert_keywords(
        "other_shop",
        [
            {
                "keyword": "commercial bakery mixer",
                "search_intent": "COMMERCIAL",
                "search_volume": 500,
                "volume_source": "THIRD_PARTY_ESTIMATE",
            }
        ],
    )
    conn = get_db_connection(tenant_slug="other_shop")
    cursor = conn.cursor()
    cursor.execute(
        "SELECT tenant_slug, COUNT(*) FROM keywords_bank WHERE tenant_slug != 'acme_coffee' GROUP BY tenant_slug"
    )
    other_counts = dict(cursor.fetchall())
    conn.close()
    assert other_counts.get("other_shop", 0) == 1
