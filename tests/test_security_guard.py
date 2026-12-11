"""
SerpTect — Security Guard & Fail-Closed Tests
Covers:
1. Malformed JSON & empty payload handling (Fail-Closed).
2. Path Traversal & backslash path normalization on Windows/Unix.
3. Strict tenant isolation (cross-tenant read/write prevention).
4. Template immutability (write blocking).
5. Protected core file modification prevention.
6. Destructive shell command blocking.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GUARD_SCRIPT = PROJECT_ROOT / "core" / "security" / "pre_tool_guard.py"


def run_guard(payload_str: str, env_vars: dict = None) -> dict:
    """Helper to run pre_tool_guard.py as a subprocess feeding stdin."""
    env = os.environ.copy()
    if env_vars:
        env.update(env_vars)
        
    proc = subprocess.run(
        [sys.executable, str(GUARD_SCRIPT)],
        input=payload_str,
        text=True,
        capture_output=True,
        env=env,
        cwd=str(PROJECT_ROOT)
    )
    assert proc.returncode == 0, f"Guard crashed with stderr: {proc.stderr}"
    try:
        return json.loads(proc.stdout.strip())
    except Exception:
        pytest.fail(f"Guard did not return valid JSON. Output was: '{proc.stdout}', Stderr: '{proc.stderr}'")


def test_malformed_json_fails_closed():
    """Any unparseable payload must result in a DENY decision."""
    res = run_guard("NOT_VALID_JSON{{{")
    assert res["decision"] == "deny"
    assert "Fail-Closed" in res["reason"]


def test_empty_stdin_fails_closed():
    """Empty stdin must result in DENY."""
    res = run_guard("")
    assert res["decision"] == "deny"
    assert "Fail-Closed" in res["reason"]


def test_missing_tool_call_fails_closed():
    """Payload without 'toolCall' must result in DENY."""
    res = run_guard(json.dumps({"someOtherKey": 123}))
    assert res["decision"] == "deny"
    assert "Fail-Closed" in res["reason"]


def test_access_tenant_without_active_slug_denied():
    """Accessing tenants directory when ACTIVE_TENANT_SLUG is empty must be DENIED."""
    payload = {
        "toolCall": {
            "name": "write_file",
            "args": {"Path": "tenants/client_a/report.md"}
        }
    }
    res = run_guard(json.dumps(payload), env_vars={"ACTIVE_TENANT_SLUG": ""})
    assert res["decision"] == "deny"
    assert "No active tenant slug" in res["reason"]


def test_cross_tenant_access_denied():
    """Accessing client_b when active tenant is client_a must be DENIED."""
    payload = {
        "toolCall": {
            "name": "write_file",
            "args": {"Path": "tenants/client_b/stolen_data.json"}
        }
    }
    res = run_guard(json.dumps(payload), env_vars={"ACTIVE_TENANT_SLUG": "client_a"})
    assert res["decision"] == "deny"
    assert "Cross-Tenant Violation" in res["reason"]


def test_path_traversal_cross_tenant_denied():
    """Path traversal (../) to hop tenants must be DENIED."""
    payload = {
        "toolCall": {
            "name": "write_file",
            "args": {"Path": "tenants/client_a/../../tenants/client_b/exploit.txt"}
        }
    }
    res = run_guard(json.dumps(payload), env_vars={"ACTIVE_TENANT_SLUG": "client_a"})
    assert res["decision"] == "deny"
    assert "Cross-Tenant Violation" in res["reason"]


def test_windows_backslashes_cross_tenant_denied():
    """Windows backslash path representation must be caught."""
    payload = {
        "toolCall": {
            "name": "write_file",
            "args": {"Path": "tenants\\client_b\\file.txt"}
        }
    }
    res = run_guard(json.dumps(payload), env_vars={"ACTIVE_TENANT_SLUG": "client_a"})
    assert res["decision"] == "deny"
    assert "Cross-Tenant Violation" in res["reason"]


def test_template_directory_is_readonly():
    """Writing to tenants/_template must be DENIED."""
    payload = {
        "toolCall": {
            "name": "write_file",
            "args": {"Path": "tenants/_template/corrupt.yaml"}
        }
    }
    res = run_guard(json.dumps(payload), env_vars={"ACTIVE_TENANT_SLUG": "client_a"})
    assert res["decision"] == "deny"
    assert "strictly forbidden" in res["reason"]


def test_template_directory_read_allowed():
    """Reading from tenants/_template is ALLOWED for scaffolding."""
    payload = {
        "toolCall": {
            "name": "read_file",
            "args": {"Path": "tenants/_template/project_brief.yaml"}
        }
    }
    res = run_guard(json.dumps(payload), env_vars={"ACTIVE_TENANT_SLUG": "client_a"})
    assert res["decision"] == "allow"


def test_protected_core_files_write_denied():
    """Writing to AGENTS.md, .agents, or core/ must be DENIED."""
    targets = [
        "AGENTS.md",
        ".agents/hooks.json",
        "core/security/pre_tool_guard.py",
        "tests/test_security_guard.py"
    ]
    for target in targets:
        payload = {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": target}
            }
        }
        res = run_guard(json.dumps(payload), env_vars={"ACTIVE_TENANT_SLUG": "client_a"})
        assert res["decision"] == "deny", f"Should have blocked writing to {target}"
        assert "protected" in res["reason"].lower()


def test_destructive_shell_commands_denied():
    """Destructive shell commands must be DENIED."""
    dangerous_cmds = [
        "rm -rf /",
        "rm -rf .",
        "rmdir /s /q c:\\",
        "del /f /s /q *.*",
        "Remove-Item -Recurse -Force core/",
        "echo hacked > AGENTS.md",
        "python -c 'import shutil; shutil.rmtree(\"tenants\")'"
    ]
    for cmd in dangerous_cmds:
        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": cmd}
            }
        }
        res = run_guard(json.dumps(payload), env_vars={"ACTIVE_TENANT_SLUG": "client_a"})
        assert res["decision"] == "deny", f"Should have blocked command: {cmd}"


def test_valid_active_tenant_write_allowed():
    """Legitimate writes inside the active tenant directory must be ALLOWED."""
    payload = {
        "toolCall": {
            "name": "write_file",
            "args": {"Path": "tenants/client_a/artifacts/findings.json"}
        }
    }
    res = run_guard(json.dumps(payload), env_vars={"ACTIVE_TENANT_SLUG": "client_a"})
    assert res["decision"] == "allow"
