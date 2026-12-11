"""Unit tests for simplified PreToolUse hook guard rules."""

import json
import os
import subprocess
import sys
from pathlib import Path


GUARD_SCRIPT = Path(__file__).resolve().parent.parent / "core" / "security" / "pre_tool_guard.py"


def _run_guard(payload: dict, active_tenant: str = "") -> dict:
    env = os.environ.copy()
    if active_tenant:
        env["ACTIVE_TENANT_SLUG"] = active_tenant
    else:
        env.pop("ACTIVE_TENANT_SLUG", None)
    proc = subprocess.run(
        [sys.executable, str(GUARD_SCRIPT)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        env=env,
        check=True,
    )
    return json.loads(proc.stdout.strip())


def test_free_read_skills_and_workspace():
    ws = str(Path.cwd())
    res = _run_guard(
        {
            "workspacePaths": [ws],
            "toolCall": {
                "name": "read_file",
                "args": {"Path": str(Path.cwd() / "skills" / "sample-seo-check" / "SKILL.md")},
            },
        },
        active_tenant="acme_coffee",
    )
    assert res["decision"] == "allow"


def test_cross_tenant_write_denied():
    ws = str(Path.cwd())
    res = _run_guard(
        {
            "workspacePaths": [ws],
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(Path.cwd() / "tenants" / "other_client" / "secrets.txt")},
            },
        },
        active_tenant="acme_coffee",
    )
    assert res["decision"] == "deny"


def test_write_to_skills_requires_approval():
    ws = str(Path.cwd())
    res = _run_guard(
        {
            "conversationId": "conv-123",
            "workspacePaths": [ws],
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(Path.cwd() / "skills" / "sample-seo-check" / "SKILL.md")},
            },
        },
        active_tenant="acme_coffee",
    )
    assert res["decision"] == "force_ask"


def test_destructive_shell_command_denied():
    ws = str(Path.cwd())
    res = _run_guard(
        {
            "workspacePaths": [ws],
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "rm -rf /"},
            },
        },
        active_tenant="acme_coffee",
    )
    assert res["decision"] == "deny"
