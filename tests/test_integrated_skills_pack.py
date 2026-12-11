"""Verification tests for the open-core SkillRegistry, sample educational skill, and MCP server tools."""

from pathlib import Path

from core.mcp_server import get_skill_specification, list_installed_skills, server
from core.skills.skill_registry import SkillRegistry

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_sample_skill_structure_and_readme_clean():
    skills_dir = REPO_ROOT / "skills"
    assert skills_dir.is_dir()
    assert (skills_dir / "README.md").is_file()

    sample_skill = skills_dir / "sample-seo-check" / "SKILL.md"
    assert sample_skill.is_file()
    text = sample_skill.read_text(encoding="utf-8")
    assert "sample-seo-check" in text
    assert "http" in text.lower()


def test_skill_registry_lists_workspace_skills_without_personal_pack():
    reg = SkillRegistry(workspace_root=REPO_ROOT)
    res = reg.list_skills(include_global=False)
    assert res["status"] == "SUCCESS"
    assert res["workspace_skills_count"] >= 1
    assert any(s["slug"] == "sample-seo-check" for s in res["workspace_skills"])

    details = reg.get_skill_details("sample-seo-check")
    assert details["status"] == "SUCCESS"
    assert details["slug"] == "sample-seo-check"


def test_default_architecture_engine_deterministic_fallback():
    from core.keywords.default_architecture_engine import PageArchitectureEngine

    eng = PageArchitectureEngine()
    out = eng.build_architecture(
        domain="https://acme-coffee.example.com",
        keywords=[
            {
                "keyword": "buy commercial espresso machine",
                "search_volume": 1800,
                "search_intent": "TRANSACTIONAL",
                "serp_urls": [{"url": "https://comp.example.com/espresso", "title": "Buy Commercial Espresso Machine"}],
            }
        ],
    )
    recs = out["records"]
    assert len(recs) >= 1
    assert recs[0]["Page Action"] == "CREATE"
    assert recs[0]["Primary Keyword"] == "buy commercial espresso machine"


def test_mcp_server_tools_and_skill_tools_registered():
    assert server.name == "serptect-mcp"
    listed = list_installed_skills(include_global=False)
    assert listed["status"] == "SUCCESS"
    assert any(s["slug"] == "sample-seo-check" for s in listed["workspace_skills"])

    spec = get_skill_specification("sample-seo-check")
    assert spec["status"] == "SUCCESS"
    assert spec["slug"] == "sample-seo-check"
