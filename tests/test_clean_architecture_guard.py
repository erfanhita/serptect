"""Architectural hygiene and clean-layer invariant checks for SerpTect."""

import re
from pathlib import Path

from core.skills.skill_registry import SkillRegistry

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_sample_skill_registered_with_valid_frontmatter():
    skill_md = REPO_ROOT / "skills" / "sample-seo-check" / "SKILL.md"
    assert skill_md.is_file()
    content = skill_md.read_text(encoding="utf-8")
    assert content.startswith("---")
    assert "name: sample-seo-check" in content

    reg = SkillRegistry(workspace_root=REPO_ROOT)
    listing = reg.list_skills(include_global=False)
    slugs = [s["slug"] for s in listing["workspace_skills"]]
    assert "sample-seo-check" in slugs


def test_real_repository_passes_clean_hygiene_gates():
    # 1. No temporary scratch artifacts or personal skill directories in repo
    assert not (REPO_ROOT / "scratch").exists()
    assert not (REPO_ROOT / ".agents" / "skills").exists()

    # 2. Engineering scripts stay generic (no tenant-specific client scripts)
    scripts_dir = REPO_ROOT / "scripts"
    if scripts_dir.is_dir():
        for py_file in scripts_dir.glob("*.py"):
            lower = py_file.name.lower()
            assert not lower.startswith("client_"), f"Unexpected client script: {py_file.name}"


def test_web_api_routers_avoid_direct_sqlite_connect():
    api_dir = REPO_ROOT / "core" / "web" / "api"
    for py_file in api_dir.glob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        assert "sqlite3.connect(" not in text, f"Direct sqlite3.connect found in {py_file.name}"


def test_core_modules_avoid_runtime_host_specific_imports():
    core_dir = REPO_ROOT / "core"
    for py_file in core_dir.rglob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        assert not re.search(r"^\s*import\s+antigravity\b", text, flags=re.MULTILINE), (
            f"Forbidden stdlib Easter-egg import in {py_file}"
        )
