# -*- coding: utf-8 -*-
import os
import sys
import pytest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.db.connection import get_db_connection
from core.db.repository import (
    TenantRepository,
    ProjectRepository,
    WorkflowRepository,
    AuditRepository,
    QuotaRepository,
    CacheRepository,
    ApprovalRepository
)

def test_sqlite_connection_wal_mode():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('PRAGMA journal_mode;')
    mode = cursor.fetchone()[0]
    assert str(mode).lower() == 'wal'
    cursor.execute('PRAGMA foreign_keys;')
    fk = cursor.fetchone()[0]
    assert fk == 1

def test_tenant_repository_crud():
    slug = 'test_sample_tenant_db'
    repo = TenantRepository()
    repo.create(
        slug=slug,
        brand_name_fa='تست مخزن دیتابیس',
        primary_domain='https://db-test.example.com',
        profile={'category': 'test'},
        status='FIXTURE'
    )
    t = repo.get(slug)
    assert t is not None
    assert t['slug'] == slug
    assert t['brand_name_fa'] == 'تست مخزن دیتابیس'

    all_tenants = repo.list_all()
    assert any(x['slug'] == slug for x in all_tenants)

def test_project_repository():
    slug = 'test_sample_tenant_db'
    TenantRepository().create(
        slug=slug,
        brand_name_fa='تست مخزن دیتابیس',
        primary_domain='https://db-test.example.com',
        status='FIXTURE'
    )
    repo = ProjectRepository()
    proj = repo.create_or_update(
        project_id='test_proj_001',
        tenant_slug=slug,
        name='پروژه تست دیتابیس',
        status='IN_PROGRESS'
    )
    assert proj is not None
    by_tenant = repo.get_by_tenant(slug)
    assert len(by_tenant) >= 1

def test_audit_and_cache_repository():
    slug = 'test_sample_tenant_db'
    AuditRepository().log(tenant_slug=slug, actor='test_runner', action='UNIT_TEST_ACTION', status='SUCCESS', details={'test': True})
    history = AuditRepository().get_history(slug, limit=5)
    assert len(history) > 0
    assert history[0]['action'] == 'UNIT_TEST_ACTION'

    CacheRepository().set('key_123', 'test_prov', 'query_term', 'ir', {'val': 42}, ttl_seconds=300)
    cached = CacheRepository().get('key_123')
    assert cached == {'val': 42}
