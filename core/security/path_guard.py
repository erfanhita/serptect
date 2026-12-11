"""
SerpTect — Simplified Path & Tenant Security Guard
Enforces:
1. Free Read access for project files and local/global Skills.
2. Frictionless Write access for normal development (Python Core, DB, MCP, tests, docs, active tenant).
3. Native Antigravity Owner approval prompt (`force_ask`) for all Skills (local & global), Security/Config files, Credentials, and raw Main DB file.
4. Strict prevention of Path Traversal, Symlinks, Windows Junctions, NTFS ADS, outside-workspace escapes, and Cross-Tenant leakage.
"""

import os
from pathlib import Path
from typing import Optional, Set

# Security & Main Config files requiring native Owner approval prompt (`force_ask`)
PROTECTED_CORE_PATTERNS: Set[str] = {
    "agents.md",
    "gemini.md",
    ".agents/hooks.json",
    ".agents/rules",
    "core/security",
    "docs/final",
    "tests/test_security_guard.py",
    "data/serptect.db",
    "data/serptect.db-wal",
    "data/serptect.db-shm",
    "data/serptect.db-journal",
    "data/seo_factory.db",
    "data/seo_factory.db-wal",
    "data/seo_factory.db-shm",
    "data/seo_factory.db-journal",
    "data/gsc_credentials.json",
    ".env",
}

SKILL_ROOT_PREFIXES: Set[str] = {
    "skills",
    ".agents/skills",
    ".agent/skills",
    "_agents/skills",
}

TEMPLATE_SLUG = "_template"


class SecurityError(Exception):
    """Raised when a hard security boundary or containment check fails."""
    pass


class ChatApprovalRequiredError(SecurityError):
    """Raised when modifying a protected file or skill that requires native Antigravity Owner approval."""
    pass


class PathGuard:
    def __init__(self, workspace_root: Optional[Path] = None):
        if workspace_root is None:
            self.workspace_root = Path.cwd().resolve()
        else:
            self.workspace_root = Path(workspace_root).resolve()

        self.tenants_root = (self.workspace_root / "tenants").resolve()
        home = Path.home().resolve()
        skills_env = (os.environ.get("SERPTECT_GLOBAL_SKILLS_DIR") or os.environ.get("SEO_FACTORY_GLOBAL_SKILLS_DIR") or "").strip()
        self.global_skills_root = Path(skills_env).expanduser().resolve() if skills_env else None
        self.allowed_external_read_roots = (
            (self.global_skills_root,) if self.global_skills_root else ()
        )

    @staticmethod
    def _check_raw_syntax(raw_path: str) -> str:
        if not raw_path or not isinstance(raw_path, str):
            raise SecurityError("Invalid or empty path string.")
        clean = raw_path.strip().strip("'\"")
        if not clean:
            raise SecurityError("Invalid or empty path string.")

        idx = clean.find(":")
        while idx != -1:
            if idx != 1:
                raise SecurityError(f"Access Denied: NTFS Alternate Data Stream prohibited in '{raw_path}'.")
            idx = clean.find(":", idx + 1)

        norm_slashes = clean.replace("\\", "/")
        for part in norm_slashes.split("/"):
            if part in ("", ".", ".."):
                continue
            if part.endswith(".") or part.endswith(" "):
                raise SecurityError(f"Access Denied: Trailing dot or space prohibited in path component '{part}'.")

        return clean

    @staticmethod
    def _is_link_or_junction(p: Path) -> bool:
        try:
            if p.is_symlink():
                return True
        except OSError:
            return True
        if hasattr(p, "is_junction"):
            try:
                if p.is_junction():
                    return True
            except OSError:
                return True
        return False

    def _assert_no_symlink_or_junction(self, clean_path: str) -> None:
        raw_obj = Path(clean_path)
        if not raw_obj.is_absolute():
            anchor = self.workspace_root
            parts = raw_obj.parts
        else:
            anchor = Path(raw_obj.anchor)
            parts = raw_obj.parts[1:]

        current = anchor
        for part in parts:
            if part in ("", "."):
                continue
            if part == "..":
                current = current.parent
                continue
            current = current / part
            if self._is_link_or_junction(current):
                raise SecurityError(
                    f"Access Denied: Symlink or Windows Junction traversal prohibited at '{current}'."
                )

    def resolve_path(self, path_str: str) -> Path:
        clean_path = self._check_raw_syntax(path_str)
        # Normalize Windows backslashes before symlink checks and Path resolution on POSIX
        if not (len(clean_path) >= 2 and clean_path[1] == ":"):
            clean_path = clean_path.replace("\\", "/")
        self._assert_no_symlink_or_junction(clean_path)
        path_obj = Path(clean_path)
        if not path_obj.is_absolute():
            return (self.workspace_root / path_obj).resolve()
        return path_obj.resolve()

    def is_inside(self, target: Path, parent: Path) -> bool:
        try:
            target.relative_to(parent)
            return True
        except ValueError:
            return False

    def is_protected_core_file(self, target_path: Path) -> bool:
        try:
            rel = target_path.relative_to(self.workspace_root)
            rel_str = str(rel).replace("\\", "/").lower()
        except ValueError:
            return False

        if rel_str.startswith(".env."):
            return True

        for protected in PROTECTED_CORE_PATTERNS:
            prot_norm = protected.lower()
            if rel_str == prot_norm or rel_str.startswith(prot_norm + "/"):
                return True
        return False

    def validate_tenant_access(
        self,
        target_path_str: str,
        active_tenant_slug: Optional[str],
        is_write: bool = False,
    ) -> Path:
        resolved = self.resolve_path(target_path_str)

        # 1. Global Skills (if configured): read allowed, write triggers Owner approval (`force_ask`)
        if self.global_skills_root and self.is_inside(resolved, self.global_skills_root):
            if is_write:
                raise ChatApprovalRequiredError(
                    f"Access Denied: Global Skill path '{target_path_str}' requires Owner approval."
                )
            return resolved

        # 2. Workspace & Allowed External Read Roots Boundary
        in_workspace = self.is_inside(resolved, self.workspace_root)
        if not in_workspace:
            if not is_write and any(self.is_inside(resolved, root) for root in self.allowed_external_read_roots):
                return resolved
            raise SecurityError(
                f"Access Denied: Path '{target_path_str}' is outside the authorized workspace boundary."
            )

        # 3. Local Skills & Protected Core/Security Files (Native Owner approval required)
        if is_write:
            rel_str = str(resolved.relative_to(self.workspace_root)).replace("\\", "/").lower()
            for skill_prefix in SKILL_ROOT_PREFIXES:
                if rel_str == skill_prefix or rel_str.startswith(skill_prefix + "/"):
                    raise ChatApprovalRequiredError(
                        f"Access Denied: Skill '{target_path_str}' requires Owner approval."
                    )

            if self.is_protected_core_file(resolved):
                raise ChatApprovalRequiredError(
                    f"Access Denied: Path '{target_path_str}' targets protected system configuration (Owner approval required)."
                )

        # 4. Multi-Tenant Containment
        if self.is_inside(resolved, self.tenants_root):
            if not active_tenant_slug or not active_tenant_slug.strip():
                raise SecurityError(
                    "Access Denied: No active tenant slug specified (fail-closed)."
                )

            active_slug = active_tenant_slug.strip()
            allowed_tenant_dir = (self.tenants_root / active_slug).resolve()
            template_dir = (self.tenants_root / TEMPLATE_SLUG).resolve()

            if self.is_inside(resolved, template_dir):
                if is_write:
                    raise SecurityError(
                        "Access Denied: Direct writes to template directory are strictly forbidden."
                    )
                return resolved

            if not self.is_inside(resolved, allowed_tenant_dir):
                raise SecurityError(
                    f"Cross-Tenant Violation: Access to '{target_path_str}' denied. "
                    f"Active tenant is restricted strictly to '{active_slug}'."
                )

        return resolved