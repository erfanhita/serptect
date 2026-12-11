# -*- coding: utf-8 -*-
"""
Tests for GSC Read-Only Provider, Removals Security Guard, and Google Drive Manager.
"""

import sys
import pytest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.providers.gsc_provider import (
    GoogleSearchConsoleProvider,
    GSCSecurityViolation,
    GSC_ALLOWED_METHODS,
)
from core.providers.gdrive_manager import (
    GoogleDriveManager,
    ROOT_FOLDER_NAME,
    PROJECT_SUBFOLDERS,
)
from core.application.gsc_use_cases import GSCUseCases
from core.application.drive_use_cases import DriveUseCases
from core.db import init_database
from core.db.repository import GSCRepository, DriveRepository


def test_gsc_absolute_removals_block():
    """Verify that any operation attempting Removals is strictly blocked."""
    provider = GoogleSearchConsoleProvider()

    with pytest.raises(GSCSecurityViolation) as exc_info:
        provider._validate_operation("removals.create", "https://acme-coffee.example.com/bad-page")
    assert "Operation matches forbidden pattern" in str(exc_info.value)
    assert "removals" in str(exc_info.value).lower()

    with pytest.raises(GSCSecurityViolation):
        provider._validate_operation("urlRemoval.submit", "sc-domain:acme-coffee.example.com")

    with pytest.raises(GSCSecurityViolation):
        provider._validate_operation("sites.delete", "sc-domain:acme-coffee.example.com")


def test_gsc_allowlist_enforcement():
    """Verify only allowlisted read-only methods can pass."""
    provider = GoogleSearchConsoleProvider()

    for method in GSC_ALLOWED_METHODS:
        # Should not raise exception
        provider._validate_operation(method, "sc-domain:acme-coffee.example.com")

    # Disallowed mutating methods must fail
    with pytest.raises(GSCSecurityViolation):
        provider._validate_operation("sitemaps.submit", "https://acme-coffee.example.com/sitemap.xml")

    with pytest.raises(GSCSecurityViolation):
        provider._validate_operation("sites.add", "sc-domain:acme-coffee.example.com")


def test_gsc_connection_check_and_status():
    """Verify connection check reports accurate diagnostics without mock fabrication."""
    provider = GoogleSearchConsoleProvider()
    res = provider.check_connection("sc-domain:acme-coffee.example.com")

    assert res["property_id"] == "sc-domain:acme-coffee.example.com"
    assert res["status"] in ("CONNECTED", "CONNECTED_READ_ONLY", "CONNECTOR_UNAVAILABLE", "AUTHENTICATION_REQUIRED", "PROPERTY_NOT_ACCESSIBLE")
    assert res["read_only_enforced"] is True
    assert res["removals_blocked"] is True
    assert len(res["allowed_methods"]) == len(GSC_ALLOWED_METHODS)


def test_gsc_analytics_zero_fabrication():
    """Verify query_search_analytics returns zero rows when connector is offline."""
    provider = GoogleSearchConsoleProvider(credentials_path=Path("nonexistent.json"))
    res = provider.query_search_analytics(
        property_id="sc-domain:acme-coffee.example.com",
        start_date="2026-07-01",
        end_date="2026-10-30",
        dimensions=["query", "page"]
    )
    assert res["row_count"] == 0
    assert res["rows"] == []
    assert res["is_dataset_complete"] is False


def test_gdrive_naming_convention():
    """Verify standard filename formatting."""
    filename = GoogleDriveManager.format_standard_filename(
        date_str="2026-10-30",
        project_slug="acme-coffee.example.com",
        category="GSC",
        description="Performance-Baseline",
        version=1,
        ext="md"
    )
    assert filename == "2026-10-30__acme-coffee-example-com__GSC__Performance-Baseline__V01.md"


def test_gdrive_scaffold_staging_and_files():
    """Verify the 52 project subfolders and management files are created in staging."""
    manager = GoogleDriveManager()
    res = manager.scaffold_local_staging_tree("acme-coffee.example.com")
    assert res["total_folders"] >= len(PROJECT_SUBFOLDERS)

    files_res = manager.generate_management_files("acme-coffee.example.com")
    assert files_res["status"] == "SUCCESS"
    assert files_res["files_created_count"] >= 5

    root_dir = manager.staging_dir / ROOT_FOLDER_NAME
    assert (root_dir / "00_CONTROL_CENTER" / "Project_Registry.csv").exists()
    assert (root_dir / "00_CONTROL_CENTER" / "Master_Activity_Log.csv").exists()
    assert (root_dir / "00_CONTROL_CENTER" / "Master_Report_Index.csv").exists()
    assert (root_dir / "01_PROJECTS" / "acme-coffee.example.com" / "00_PROJECT_ADMIN" / "Project_Overview.md").exists()
    assert (root_dir / "01_PROJECTS" / "acme-coffee.example.com" / "00_PROJECT_ADMIN" / "Data_Sources.md").exists()


def test_gdrive_and_gsc_use_cases_db_sync():
    """Verify full application use case flow registers items into SQLite database."""
    init_database()
    gsc_uc = GSCUseCases()
    drive_uc = DriveUseCases()

    # 1. Connect GSC property
    gsc_res = gsc_uc.connect_property("acme_coffee", "sc-domain:acme-coffee.example.com", "https://acme-coffee.example.com")
    assert gsc_res["removals_blocked"] is True

    gsc_repo = GSCRepository()
    prop = gsc_repo.get_property("acme_coffee", "sc-domain:acme-coffee.example.com")
    assert prop is not None
    assert prop["property_id"] == "sc-domain:acme-coffee.example.com"

    # 2. Scaffold Drive Structure & register in DB
    drive_res = drive_uc.create_project_drive_structure("acme_coffee", "acme-coffee.example.com")
    assert drive_res["status"] == "SUCCESS"
    assert drive_res["total_items_registered_in_db"] > 50

    drive_repo = DriveRepository()
    items = drive_repo.list_items("acme_coffee")
    assert len(items) > 50
    assert any(i["item_name"] == "00_PROJECT_ADMIN" for i in items)
    assert any(i["item_name"] == "Project_Registry.csv" for i in items)
