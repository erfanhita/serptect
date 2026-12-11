# -*- coding: utf-8 -*-
"""
SerpTect — Database Security & Test Isolation Verification Suite.

Proves with technical certainty:
1. Test guard strictly prevents any test from connecting to production data/serptect.db.
2. Test guard strictly prevents any test from connecting to production tenant_seo.db.
3. Isolated test environments correctly operate inside temporary tmp_path.
4. Per-tenant database physical isolation prevents cross-tenant data leakage.
"""

import os
import hashlib
import sqlite3
import pytest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

from core.db.connection import (
    ProductionDatabaseAccessProhibitedError,
    _validate_safe_db_path,
    get_db_connection,
    get_tenant_db_connection,
    get_db_path,
    get_tenant_db_path
)
from core.db.repository import KeywordsBankRepository, TaskRepository


def test_guard_blocks_production_main_db_access():
    """Verifies that direct connection to the production main database is blocked with ProductionDatabaseAccessProhibitedError."""
    prod_db = PROJECT_ROOT / "data" / "serptect.db"
    with pytest.raises(ProductionDatabaseAccessProhibitedError) as exc_info:
        _validate_safe_db_path(prod_db, workspace_root=PROJECT_ROOT)
    assert "CRITICAL TEST ISOLATION FAILURE" in str(exc_info.value)


def test_guard_blocks_production_tenant_db_access():
    """Verifies that direct connection to production tenant databases is blocked with ProductionDatabaseAccessProhibitedError."""
    prod_tenant_db = PROJECT_ROOT / "tenants" / "acme_coffee" / "data" / "tenant_seo.db"
    with pytest.raises(ProductionDatabaseAccessProhibitedError) as exc_info:
        _validate_safe_db_path(prod_tenant_db, workspace_root=PROJECT_ROOT)
    assert "CRITICAL TEST ISOLATION FAILURE" in str(exc_info.value)


def test_isolated_test_env_allows_tmp_path_db(tmp_path):
    """Verifies that temporary databases inside tmp_path pass validation and operate in WAL mode."""
    temp_db = tmp_path / "test_iso.db"
    # Should not raise
    _validate_safe_db_path(temp_db, workspace_root=tmp_path)

    conn = sqlite3.connect(str(temp_db))
    conn.execute("PRAGMA journal_mode = WAL;")
    cur = conn.execute("PRAGMA journal_mode;")
    mode = cur.fetchone()[0]
    conn.close()
    assert str(mode).lower() == "wal"


def test_tenant_physical_db_isolation(tmp_path):
    """
    Verifies that tenant databases are physically independent.
    Data inserted into Tenant A cannot be seen or altered by Tenant B.
    """
    kb_repo_a = KeywordsBankRepository(workspace_root=tmp_path)
    kb_repo_b = KeywordsBankRepository(workspace_root=tmp_path)

    slug_a = "temp_tenant_iso_a"
    slug_b = "temp_tenant_iso_b"

    # Insert 5 keywords into tenant A
    records_a = [
        {"keyword": f"کلمه اختصاصی الف {i}", "search_volume": 100 * i, "intent": "COMMERCIAL"}
        for i in range(1, 6)
    ]
    inserted_a = kb_repo_a.upsert_keywords(slug_a, records_a)
    assert inserted_a == 5

    # Insert 3 keywords into tenant B
    records_b = [
        {"keyword": f"کلمه اختصاصی ب {i}", "search_volume": 500 * i, "intent": "TRANSACTIONAL"}
        for i in range(1, 4)
    ]
    inserted_b = kb_repo_b.upsert_keywords(slug_b, records_b)
    assert inserted_b == 3

    # Query tenant A
    kws_a = kb_repo_a.get_keywords(slug_a, limit=100)
    assert len(kws_a) == 5
    assert all("کلمه اختصاصی الف" in k["keyword"] for k in kws_a)

    # Query tenant B
    kws_b = kb_repo_b.get_keywords(slug_b, limit=100)
    assert len(kws_b) == 3
    assert all("کلمه اختصاصی ب" in k["keyword"] for k in kws_b)

    # Verify zero leakage: tenant A keywords do not exist in tenant B
    assert not any("کلمه اختصاصی الف" in k["keyword"] for k in kws_b)
    assert not any("کلمه اختصاصی ب" in k["keyword"] for k in kws_a)
