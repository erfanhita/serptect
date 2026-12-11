#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SerpTect — Simplified Antigravity PreToolUse Security Guard
"""

import json
import os
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(
    os.environ.get("SERPTECT_HOME")
    or os.environ.get("SEO_FACTORY_HOME")
    or Path(__file__).resolve().parent.parent.parent
).resolve()
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from core.security.path_guard import (
        ChatApprovalRequiredError,
        PathGuard,
        SecurityError,
    )
except Exception as import_err:
    print(json.dumps({
        "decision": "deny",
        "reason": f"Security Guard Initialization Failure: {import_err}"
    }))
    sys.exit(0)

# Destructive system commands
DESTRUCTIVE_COMMAND_PATTERNS = [
    r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?\s+[/\\.]",
    r"\brmdir\s+/[sS]\s+/[qQ]",
    r"\bdel\s+/[fF]\s+/[sS]\s+/[qQ]",
    r"\bRemove-Item\b.*-Recurse\b.*-Force\b",
    r"\bformat\s+[a-zA-Z]:",
    r"\bshutil\.rmtree\b",
]

# Shell mutation verbs (PowerShell, CMD, Bash, redirection)
SHELL_MUTATION_RE = re.compile(
    r"(?:>\s*|\b(?:rm|del|rmdir|mv|move|Remove-Item|Set-Content|Out-File|Add-Content|Copy-Item|Move-Item)\b)",
    re.IGNORECASE,
)

# Shell inline python file modifications
SHELL_PYTHON_WRITE_RE = re.compile(
    r"\bpython(?:\.exe)?\b.*(?:\bopen\s*\(|\bPath\s*\(.*\.write_|\bshutil\b|\bos\.remove\b|\bos\.unlink\b)",
    re.IGNORECASE,
)

# Protected targets for shell checks (skills, security, main config, db, credentials)
SHELL_PROTECTED_TARGETS_RE = re.compile(
    r"(?:AGENTS\.md|GEMINI\.md|\.agents[/\\]hooks\.json|\.agents[/\\]rules|core[/\\]security|docs[/\\]final|tests[/\\]test_security_guard\.py|(?:serptect|seo_factory)\.db|gsc_credentials\.json|\.env\b|(?:^|[/\\])skills[/\\]|\.agents[/\\]skills|\.agent[/\\]skills|_agents[/\\]skills)",
    re.IGNORECASE,
)

WRITE_TOOL_NAMES = {
    "write_file",
    "edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
    "create_file",
}


def respond(decision: str, reason: str = "") -> None:
    out = {"decision": decision}
    if reason:
        out["reason"] = reason
    print(json.dumps(out))


def check_shell_command(cmd: str, active_tenant: str) -> None:
    # 1. Destructive system wipe patterns
    for pattern in DESTRUCTIVE_COMMAND_PATTERNS:
        if re.search(pattern, cmd, re.IGNORECASE):
            raise SecurityError(
                f"Destructive or unsafe shell command pattern detected: {pattern}"
            )

    # 2. Prevent mutating protected skills, security files, main db or credentials via shell
    is_mutation = bool(SHELL_MUTATION_RE.search(cmd) or SHELL_PYTHON_WRITE_RE.search(cmd))
    if is_mutation and SHELL_PROTECTED_TARGETS_RE.search(cmd):
        raise ChatApprovalRequiredError(
            f"Modifying protected skills, security files, main DB, or credentials via shell requires Owner approval."
        )

    # 3. Multi-Tenant isolation & template immutability in shell
    tenant_refs = re.findall(r"tenants[/\\]([a-zA-Z0-9_\-]+)", cmd)
    for ref_slug in tenant_refs:
        if ref_slug == "_template":
            if SHELL_MUTATION_RE.search(cmd) or SHELL_PYTHON_WRITE_RE.search(cmd):
                raise SecurityError("Modifying template directory via shell is prohibited.")
        elif active_tenant and ref_slug != active_tenant:
            raise SecurityError(
                f"Cross-Tenant Violation: Shell command references '{ref_slug}' "
                f"while active tenant is '{active_tenant}'."
            )
        elif not active_tenant and ref_slug != "_template":
            raise SecurityError(
                "Access Denied: Shell command targets tenants directory without an ACTIVE_TENANT_SLUG."
            )


def main() -> None:
    try:
        raw_input = sys.stdin.read()
        if not raw_input or not raw_input.strip():
            respond("deny", "Empty payload received by pre_tool_guard (Fail-Closed).")
            return
        payload = json.loads(raw_input)
    except Exception as exc:
        respond("deny", f"Malformed JSON payload in pre_tool_guard: {str(exc)} (Fail-Closed).")
        return

    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        respond("deny", "Missing or invalid 'toolCall' in hook payload (Fail-Closed).")
        return

    tool_name = str(tool_call.get("name", "")).strip()
    args = tool_call.get("args")
    if not isinstance(args, dict):
        args = {}

    is_interactive_ide = bool(payload.get("conversationId"))
    workspace_paths = payload.get("workspacePaths", [])
    workspace_root = Path(workspace_paths[0]) if workspace_paths else PROJECT_ROOT
    guard = PathGuard(workspace_root=workspace_root)
    active_tenant = os.environ.get("ACTIVE_TENANT_SLUG", "").strip()

    try:
        is_write = tool_name in WRITE_TOOL_NAMES

        target_path_str = None
        for key in (
            "Path", "path", "TargetFile", "FilePath",
            "target_file", "file_path", "dir_path",
            "DirectoryPath", "dir", "directory",
        ):
            if key in args and args[key]:
                target_path_str = str(args[key])
                break

        if target_path_str:
            guard.validate_tenant_access(
                target_path_str=target_path_str,
                active_tenant_slug=active_tenant,
                is_write=is_write,
            )

        if tool_name == "run_command":
            cmd = str(args.get("CommandLine", ""))
            check_shell_command(cmd, active_tenant)

    except ChatApprovalRequiredError as approval_err:
        if is_interactive_ide:
            respond("force_ask", str(approval_err))
        else:
            respond("deny", str(approval_err))
        return
    except SecurityError as sec_err:
        respond("deny", str(sec_err))
        return
    except Exception as general_err:
        respond("deny", f"Unexpected security guard exception: {str(general_err)} (Fail-Closed).")
        return

    respond("allow")


if __name__ == "__main__":
    main()