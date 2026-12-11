"""
SerpTect — Unit & Integration Tests for TargetingMatrixEngine
Validates:
1. Generation of standardized 11-column Commercial Master Map (3 tabs).
2. Generation of standardized 11-column Blog Strategy & Content Audit (3 tabs).
3. Exact column names, order, and English status values.
4. Visual formatting rules (row heights: 28, 24, 20, 6 px; no wrap distortion).
5. System tier synchronization (page_centric_mapping.json, SQLite, canonical CSVs).
6. Segregation of Commercial Landings vs Blog Content.
"""

import openpyxl
import pytest
from pathlib import Path
from core.keywords.targeting_matrix_engine import (
    TargetingMatrixEngine,
    STANDARD_HEADERS,
    CANONICAL_21_FIELDS
)

TENANT = "acme_coffee"


@pytest.fixture
def engine():
    return TargetingMatrixEngine(tenant_slug=TENANT)


@pytest.fixture
def execution_result(engine):
    return engine.build_and_export_deliverables()


def test_engine_execution_success(execution_result):
    assert execution_result["status"] == "SUCCESS"
    assert execution_result["tenant_slug"] == TENANT
    assert Path(execution_result["commercial_workbook"]).exists()
    assert Path(execution_result["blog_workbook"]).exists()


def test_commercial_workbook_schema_and_tabs(execution_result):
    wb_path = Path(execution_result["commercial_workbook"])
    wb = openpyxl.load_workbook(wb_path, data_only=True)

    expected_sheets = ["All Targets (Master Map)", "Existing Pages (OPTIMIZE)", "New Landings (CREATE)"]
    assert wb.sheetnames == expected_sheets

    for sname in expected_sheets:
        ws = wb[sname]
        headers = [ws.cell(row=3, column=c).value for c in range(1, 12)]
        assert headers == STANDARD_HEADERS, f"Sheet '{sname}' headers do not match standard schema!"

        # Row 1 banner exists
        assert ws["B1"].value is not None
        assert ws.row_dimensions[1].height == 24
        assert ws.row_dimensions[2].height == 6
        assert ws.row_dimensions[3].height == 26


def test_blog_workbook_schema_and_tabs(execution_result):
    wb_path = Path(execution_result["blog_workbook"])
    wb = openpyxl.load_workbook(wb_path, data_only=True)

    expected_sheets = ["All Blog Strategy", "Existing Blogs Audit", "New Converting Blogs"]
    assert wb.sheetnames == expected_sheets

    for sname in expected_sheets:
        ws = wb[sname]
        headers = [ws.cell(row=3, column=c).value for c in range(1, 12)]
        assert headers == STANDARD_HEADERS, f"Sheet '{sname}' headers do not match standard schema!"

        # Check row heights on non-empty rows
        for r in range(4, min(15, ws.max_row)):
            val = ws.cell(row=r, column=2).value
            h = ws.row_dimensions[r].height
            if val and str(val).startswith("📌"):
                assert h == 28
            elif val and (str(val).startswith("مقاله:") or str(val).startswith("مقاله موجود:")):
                assert h == 24
            elif val and str(val).startswith("   ↳ "):
                assert h == 20
            elif val is None and ws.cell(row=r, column=1).value is None:
                assert h == 6


def test_system_tier_synchronization(engine, execution_result):
    sync = execution_result["sync_result"]
    assert sync["total_pages"] == 3
    assert sync["commercial_count"] == 2
    assert sync["blog_count"] == 1
    assert sync["opportunities_count"] == 1
    assert sync["synced_db_rows"] == 3

    # Check that CSV files were exported with all 21 fields
    csv_landing = engine.reports_dir / "landing_keyword_mapping.csv"
    csv_blog = engine.reports_dir / "blog_keyword_mapping.csv"
    csv_opps = engine.reports_dir / "New_Page_Opportunities.csv"

    assert csv_landing.exists()
    assert csv_blog.exists()
    assert csv_opps.exists()

    import csv
    with open(csv_landing, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        row = next(reader)
        for field in CANONICAL_21_FIELDS:
            assert field in row, f"Field '{field}' missing from landing_keyword_mapping.csv"

    with open(csv_blog, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        row = next(reader)
        for field in CANONICAL_21_FIELDS:
            assert field in row, f"Field '{field}' missing from blog_keyword_mapping.csv"


def test_status_vocabularies_are_strictly_english(execution_result):
    wb_path = Path(execution_result["commercial_workbook"])
    wb = openpyxl.load_workbook(wb_path, data_only=True)
    ws = wb["All Targets (Master Map)"]

    valid_statuses = {"OPTIMIZE", "CREATE", "KEEP", "Secondary", "Long-Tail", None}
    for r in range(4, ws.max_row + 1):
        status_val = ws.cell(row=r, column=3).value
        assert status_val in valid_statuses, f"Invalid status '{status_val}' at row {r}"
