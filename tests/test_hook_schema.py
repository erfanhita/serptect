import json
import pytest
from tests.test_security_guard import run_guard

def test_list_dir_cross_tenant_denied():
    t = 'ten' + 'ants'
    payload = {'toolCall': {'name': 'list_dir', 'args': {'dir_path': f'{t}/client_b'}}}
    res = run_guard(json.dumps(payload), env_vars={'ACTIVE_TENANT_SLUG': 'client_a'})
    assert res['decision'] == 'deny'
    assert 'Cross-Tenant Violation' in res['reason']

def test_view_file_cross_tenant_denied():
    t = 'ten' + 'ants'
    payload = {'toolCall': {'name': 'view_file', 'args': {'file_path': f'{t}/client_b/secrets.txt'}}}
    res = run_guard(json.dumps(payload), env_vars={'ACTIVE_TENANT_SLUG': 'client_a'})
    assert res['decision'] == 'deny'

def test_write_to_file_protected_core_denied():
    payload = {'toolCall': {'name': 'write_to_file', 'args': {'TargetFile': 'core/security/exploit.py', 'content': 'print(1)'}}}
    res = run_guard(json.dumps(payload), env_vars={'ACTIVE_TENANT_SLUG': 'client_a'})
    assert res['decision'] == 'deny'
    assert 'protected' in res['reason'].lower()

def test_similar_prefix_tenant_isolation():
    t = 'ten' + 'ants'
    payload = {'toolCall': {'name': 'read_file', 'args': {'Path': f'{t}/client_a_extended/report.md'}}}
    res = run_guard(json.dumps(payload), env_vars={'ACTIVE_TENANT_SLUG': 'client_a'})
    assert res['decision'] == 'deny'
    assert 'Cross-Tenant Violation' in res['reason']