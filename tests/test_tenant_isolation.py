# -*- coding: utf-8 -*-
import sys
import pytest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.db.repository import (
    TenantRepository,
    ProjectRepository,
    KeywordsBankRepository,
    AuditRepository
)
from core.application.tenant_use_cases import TenantUseCases
from core.application.project_use_cases import ProjectUseCases

def test_tenant_isolation_boundary():
    """Verify Tenant A and Tenant B data are completely segregated."""
    slug_a = "temp_tenant_iso_a"
    slug_b = "temp_tenant_iso_b"

    t_repo = TenantRepository()
    kw_repo = KeywordsBankRepository()

    try:
        # Create tenants
        t_repo.create(slug_a, "برند الف", "https://tenant-a.example.com", {"secret": "secret_a", "is_test_fixture": True}, status="FIXTURE")
        t_repo.create(slug_b, "برند ب", "https://tenant-b.example.com", {"secret": "secret_b", "is_test_fixture": True}, status="FIXTURE")

        # Check profiles
        p_a = t_repo.get(slug_a)
        p_b = t_repo.get(slug_b)
        assert p_a["profile"]["secret"] == "secret_a"
        assert p_b["profile"]["secret"] == "secret_b"

        # Add keywords
        kw_repo.upsert_keywords(slug_a, [{"keyword": "کلمه الف", "search_volume": 1000}])
        kw_repo.upsert_keywords(slug_b, [{"keyword": "کلمه ب", "search_volume": 2000}])

        kws_a = [k["keyword"] for k in kw_repo.get_keywords(slug_a)]
        kws_b = [k["keyword"] for k in kw_repo.get_keywords(slug_b)]

        assert "کلمه الف" in kws_a
        assert "کلمه ب" not in kws_a
        assert "کلمه ب" in kws_b
        assert "کلمه الف" not in kws_b
    finally:
        # Teardown temporary test rows
        with t_repo._conn() as conn:
            conn.execute("DELETE FROM tenants WHERE slug IN (?, ?)", (slug_a, slug_b))
            conn.execute("DELETE FROM projects WHERE tenant_slug IN (?, ?)", (slug_a, slug_b))
            conn.execute("DELETE FROM keywords_bank WHERE tenant_slug IN (?, ?)", (slug_a, slug_b))


def test_nonexistent_tenant_rejection():
    """Verify invalid or nonexistent tenant slugs return NOT_FOUND."""
    proj_uc = ProjectUseCases()
    res = proj_uc.get_project_context("nonexistent_tenant_xyz")
    assert res["status"] == "NOT_FOUND"

def test_audit_logs_tenant_filtering():
    """Verify audit logs are isolated per tenant."""
    audit_repo = AuditRepository()
    audit_repo.log("tenant_alpha", "ACTOR", "ACTION_ALPHA", "SUCCESS")
    audit_repo.log("tenant_beta", "ACTOR", "ACTION_BETA", "SUCCESS")

    logs_alpha = [l["action"] for l in audit_repo.get_history("tenant_alpha")]
    logs_beta = [l["action"] for l in audit_repo.get_history("tenant_beta")]

    assert "ACTION_ALPHA" in logs_alpha
    assert "ACTION_BETA" not in logs_alpha
    assert "ACTION_BETA" in logs_beta
    assert "ACTION_ALPHA" not in logs_beta
