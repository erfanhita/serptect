# -*- coding: utf-8 -*-
import asyncio
import sys
import pytest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import core.mcp_server as mcp

def test_mcp_tools_count():
    tools = asyncio.run(mcp.server.list_tools())
    assert len(tools) >= 40
    tool_names = [t.name for t in tools]
    # Check key tools from groups A to J
    assert 'health_check' in tool_names
    assert 'create_tenant' in tool_names
    assert 'create_project' in tool_names
    assert 'run_keyword_research' in tool_names
    assert 'run_technical_audit' in tool_names
    assert 'generate_topical_map' in tool_names
    assert 'run_selective_stage' in tool_names
    assert 'generate_report' in tool_names
    assert 'compare_report_versions' in tool_names
    assert 'get_provider_quota' in tool_names
    assert 'request_approval' in tool_names

def test_mcp_health_check_call():
    res = asyncio.run(mcp.server.call_tool('health_check', {}))
    assert res.is_error is False
    assert 'HEALTHY' in res.content[0].text

def test_mcp_tenant_tools_call():
    res = asyncio.run(mcp.server.call_tool('list_tenants', {}))
    assert res.is_error is False
    assert 'SUCCESS' in res.content[0].text

def test_mcp_quota_call():
    res = asyncio.run(mcp.server.call_tool('get_provider_quota', {'provider_name': 'semrush'}))
    assert res.is_error is False
    assert 'semrush' in res.content[0].text
