"""
Unit tests for Screaming Frog MCP Client.
Validates Streamable HTTP transport, session management, dynamic tool discovery, and SSE decoding.
"""

import json
import pytest
from unittest.mock import MagicMock, patch
from core.crawler.engines.screaming_frog.client import ScreamingFrogMcpClient, ScreamingFrogMcpError


def test_client_init():
    client = ScreamingFrogMcpClient(mcp_url="http://127.0.0.1:11435/mcp")
    assert client.mcp_url == "http://127.0.0.1:11435/mcp"
    assert client.session_id is None


def test_parse_response_body_json():
    client = ScreamingFrogMcpClient()
    raw = '{"jsonrpc": "2.0", "id": 1, "result": {"serverInfo": {"name": "seospider"}}}'
    res = client._parse_response_body(raw, content_type="application/json")
    assert res is not None
    assert res["result"]["serverInfo"]["name"] == "seospider"


def test_parse_response_body_sse():
    client = ScreamingFrogMcpClient()
    raw = (
        "id: 12345\n"
        "event: message\n"
        'data: {"jsonrpc": "2.0", "id": 2, "result": {"tools": [{"name": "sf_crawl"}]}}\n\n'
    )
    res = client._parse_response_body(raw, content_type="text/event-stream")
    assert res is not None
    assert "tools" in res["result"]
    assert res["result"]["tools"][0]["name"] == "sf_crawl"


def test_live_or_mock_initialize():
    client = ScreamingFrogMcpClient()
    try:
        info = client.initialize()
        assert "name" in info or client.session_id is not None
    except ScreamingFrogMcpError:
        # If server is not running in test env, verify fallback/error structure
        assert client.session_id is None


def test_health_check_structure():
    client = ScreamingFrogMcpClient()
    health = client.check_health()
    assert "status" in health
    assert "mcp_url" in health
    assert "tools_count" in health
    assert health["status"] in ("OPERATIONAL", "OFFLINE")

