# -*- coding: utf-8 -*-
"""
SerpTect — Unified Skill Registry & Deterministic Script Executor
Discovers, validates, categorizes, and executes deterministic helper scripts
across workspace skills in `skills/` (or optional external global skills dir).
Strictly enforces Multi-Tenant PathGuard.
"""

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.db.connection import resolve_env_value, resolve_workspace_root
from core.providers.provenance import DataProvenance
from core.security.path_guard import PathGuard


SKILL_DOMAIN_CATEGORIES: Dict[str, str] = {
    "sample-seo-check": "general",
}


class SkillRegistry:
    """Central registry for discovering, inspecting, and running SerpTect skills."""

    def __init__(self, workspace_root: Optional[Path] = None):
        if workspace_root is None:
            self.workspace_root = resolve_workspace_root(Path(__file__).resolve().parent.parent.parent)
        else:
            self.workspace_root = Path(workspace_root).resolve()

        default_skills = self.workspace_root / "skills"
        legacy_skills = self.workspace_root / ".agents" / "skills"
        self.skills_root = default_skills if default_skills.is_dir() else legacy_skills

        global_env = resolve_env_value("SERPTECT_GLOBAL_SKILLS_DIR").strip()
        self.global_skills_root: Optional[Path] = (
            Path(global_env).expanduser().resolve() if global_env else None
        )
        self.path_guard = PathGuard(workspace_root=self.workspace_root)

    @staticmethod
    def _parse_frontmatter(md_text: str) -> Dict[str, str]:
        match = re.match(r"^---\s*\r?\n(.*?)\r?\n---\s*\r?\n", md_text, flags=re.DOTALL)
        if not match:
            return {}
        block = match.group(1)
        result: Dict[str, str] = {}
        for line in block.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                result[k.strip()] = v.strip().strip('"').strip("'")
        return result

    def list_skills(self, category: Optional[str] = None, include_global: bool = True) -> Dict[str, Any]:
        """Lists all workspace and optional external skills with metadata and companion files."""
        workspace_skills: List[Dict[str, Any]] = []
        if self.skills_root.is_dir():
            for skill_dir in sorted(self.skills_root.iterdir()):
                if not skill_dir.is_dir():
                    continue
                skill_md = skill_dir / "SKILL.md"
                if not skill_md.exists():
                    continue
                slug = skill_dir.name
                text = skill_md.read_text(encoding="utf-8", errors="replace")
                fm = self._parse_frontmatter(text)
                cat = fm.get("category") or SKILL_DOMAIN_CATEGORIES.get(slug, "general")
                if category and cat != category:
                    continue

                scripts = [
                    str(p.relative_to(skill_dir)).replace("\\", "/")
                    for p in sorted((skill_dir / "scripts").rglob("*"))
                    if p.is_file()
                ] if (skill_dir / "scripts").is_dir() else []
                references = [
                    str(p.relative_to(skill_dir)).replace("\\", "/")
                    for p in sorted((skill_dir / "references").rglob("*"))
                    if p.is_file()
                ] if (skill_dir / "references").is_dir() else []
                assets = [
                    str(p.relative_to(skill_dir)).replace("\\", "/")
                    for p in sorted((skill_dir / "assets").rglob("*"))
                    if p.is_file()
                ] if (skill_dir / "assets").is_dir() else []

                workspace_skills.append({
                    "slug": slug,
                    "name": fm.get("name", slug),
                    "description": fm.get("description", ""),
                    "category": cat,
                    "scope": "workspace",
                    "scripts_count": len(scripts),
                    "references_count": len(references),
                    "assets_count": len(assets),
                    "scripts": scripts,
                    "references": references,
                })

        global_skills: List[Dict[str, Any]] = []
        if include_global and self.global_skills_root and self.global_skills_root.is_dir():
            for g_dir in sorted(self.global_skills_root.iterdir()):
                if not g_dir.is_dir():
                    continue
                g_md = g_dir / "SKILL.md"
                if not g_md.exists():
                    continue
                slug = g_dir.name
                text = g_md.read_text(encoding="utf-8", errors="replace")
                fm = self._parse_frontmatter(text)
                global_skills.append({
                    "slug": slug,
                    "name": fm.get("name", slug),
                    "description": fm.get("description", ""),
                    "scope": "global",
                    "immutable_read_only": True,
                })

        by_cat: Dict[str, int] = {}
        for s in workspace_skills:
            c = s["category"]
            by_cat[c] = by_cat.get(c, 0) + 1

        return {
            "status": "SUCCESS",
            "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
            "workspace_skills_count": len(workspace_skills),
            "global_skills_count": len(global_skills),
            "categories_summary": by_cat,
            "workspace_skills": workspace_skills,
            "global_skills": global_skills,
        }

    def get_skill_details(self, skill_slug: str) -> Dict[str, Any]:
        """Returns full specification, headings, and companion resources for a skill."""
        clean_slug = re.sub(r"[^a-zA-Z0-9_\-]", "", skill_slug or "")
        skill_dir = self.skills_root / clean_slug
        scope = "workspace"
        if not (skill_dir / "SKILL.md").exists():
            if self.global_skills_root and (self.global_skills_root / clean_slug / "SKILL.md").exists():
                skill_dir = self.global_skills_root / clean_slug
                scope = "global"
            else:
                return {
                    "status": "NOT_FOUND",
                    "message": f"Skill '{skill_slug}' not found in workspace or global skills.",
                }

        skill_md = skill_dir / "SKILL.md"
        content = skill_md.read_text(encoding="utf-8", errors="replace")
        fm = self._parse_frontmatter(content)
        headings = [
            line.strip()
            for line in content.splitlines()
            if line.strip().startswith("#")
        ]
        companion_files = [
            str(p.relative_to(skill_dir)).replace("\\", "/")
            for p in sorted(skill_dir.rglob("*"))
            if p.is_file() and p.name != "SKILL.md"
        ]

        return {
            "status": "SUCCESS",
            "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
            "slug": clean_slug,
            "name": fm.get("name", clean_slug),
            "description": fm.get("description", ""),
            "category": fm.get("category") or SKILL_DOMAIN_CATEGORIES.get(clean_slug, "general"),
            "scope": scope,
            "immutable_read_only": scope == "global",
            "char_length": len(content),
            "headings": headings[:40],
            "companion_files": companion_files,
        }

    def run_quality_linter(
        self,
        linter_type: str,
        target_file_path: str,
        tenant_slug: str,
    ) -> Dict[str, Any]:
        """
        Executes an optional deterministic skill linter script safely on a tenant file.
        Linter scripts live under `skills/<skill>/scripts/<script>.py` when installed locally.
        """
        linter_map = {
            "html_validator": self.skills_root / "html-validator" / "scripts" / "validate_html.py",
            "english_voice": self.skills_root / "english-voice" / "scripts" / "check_english_voice.py",
            "client_report": self.skills_root / "client-reporting" / "scripts" / "report_lint.py",
        }
        if linter_type not in linter_map:
            return {
                "status": "INVALID_LINTER",
                "supported_linters": list(linter_map.keys()),
            }

        script_path = linter_map[linter_type]
        if not script_path.exists():
            return {
                "status": "SCRIPT_MISSING",
                "script_path": str(script_path),
            }

        resolved_target = self.path_guard.validate_tenant_access(
            target_path_str=target_file_path,
            active_tenant_slug=tenant_slug,
            is_write=False,
        )
        if not resolved_target.exists():
            return {
                "status": "FILE_NOT_FOUND",
                "target_file": str(resolved_target),
            }

        proc = subprocess.run(
            [sys.executable, str(script_path), str(resolved_target)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            cwd=str(self.workspace_root),
        )

        return {
            "status": "SUCCESS" if proc.returncode == 0 else "LINT_FINDINGS",
            "linter_type": linter_type,
            "exit_code": proc.returncode,
            "target_file": str(resolved_target.relative_to(self.workspace_root)).replace("\\", "/"),
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "data_provenance": DataProvenance.FIRST_PARTY_MEASURED.value,
        }
