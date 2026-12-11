# -*- coding: utf-8 -*-
import ast
import sys
import pytest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

def test_core_imports_without_antigravity():
    import core.db.connection
    import core.db.schema
    import core.db.repository
    import core.application.tenant_use_cases
    import core.application.project_use_cases
    import core.application.research_use_cases
    import core.application.audit_use_cases
    import core.application.content_use_cases
    import core.application.workflow_use_cases
    import core.application.reporting_use_cases
    import core.application.quota_use_cases
    import core.application.approval_use_cases
    import core.engine.dag_engine
    import core.providers.quota_manager
    import core.security.approval_gate
    import core.mcp_server
    assert core.mcp_server.server.name == 'serptect-mcp'

def test_no_antigravity_imports_in_core():
    core_dir = PROJECT_ROOT / 'core'
    violations = []
    for py_file in core_dir.rglob('*.py'):
        tree = ast.parse(py_file.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith(('antigravity', 'agy')):
                        violations.append((py_file.name, alias.name))
            elif isinstance(node, ast.ImportFrom):
                if node.module and node.module.startswith(('antigravity', 'agy')):
                    violations.append((py_file.name, node.module))
    assert len(violations) == 0, f'Found proprietary imports: {violations}'

def test_independent_application_use_case_execution():
    from core.application.tenant_use_cases import TenantUseCases
    from core.application.quota_use_cases import QuotaUseCases
    res = TenantUseCases().list_tenants()
    assert isinstance(res, list) and len(res) > 0
    quota = QuotaUseCases().get_provider_quota()
    assert quota['status'] == 'SUCCESS'
