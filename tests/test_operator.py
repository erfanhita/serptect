"""
SerpTect — Conversational Operator Acceptance Tests
Verifies the 13 core requirements for chat-first autonomous operations,
intent routing, project registry, versioned deliverables, and dependency-aware execution.
"""

import csv
import json
import os
import pytest
from pathlib import Path

from core.operator import (
    ConversationalOperator,
    ProjectRegistry,
    ConversationalIntake,
    FeedbackTracker,
    FeedbackEntry
)
from core.intake.models import ProjectBrief, BusinessProfile, TechnicalContext, GovernanceLimits
from core.security.path_guard import PathGuard, SecurityError


@pytest.fixture
def test_workspace(tmp_path):
    """Sets up an isolated workspace for operator testing."""
    # Create tenants/_template scaffolding
    template_dir = tmp_path / "tenants" / "_template"
    template_dir.mkdir(parents=True, exist_ok=True)
    (template_dir / "project_brief.yaml").write_text("""
project_id: "prj_template_001"
client_slug: "_template"
created_at: "2026-10-29"
business_profile:
  brand_name_fa: "Template Brand"
  brand_name_en: "Template"
  primary_domain: "https://example.com"
  business_models: ["ecommerce"]
technical_context:
  cms_or_framework: "WordPress"
governance_limits:
  max_crawl_urls: 50
""", encoding="utf-8")
    return tmp_path


# 1. Natural-language new-project request creates exactly one project
def test_1_nl_new_project_creates_exactly_one_project(test_workspace):
    op = ConversationalOperator(workspace_root=test_workspace)
    initial_count = len(op.registry.list_all())
    prompt = 'Create a new SEO project for "Sprint Sports" at https://sprint-sports.example.com for running shoes.'
    res = op.handle_create_project(prompt)

    assert res["status"] == "SUCCESS"
    assert res["client_slug"] == "sprint_sports_example"
    assert (test_workspace / "tenants" / "sprint_sports_example" / "reports" / "seo_deliverable_report.md").exists()

    all_projs = op.registry.list_all()
    assert len(all_projs) == initial_count + 1
    assert any(p.client_slug == "sprint_sports_example" for p in all_projs)


# 2. Repeating the same request does not silently create a duplicate
def test_2_repeating_same_request_prevents_duplicate(test_workspace):
    op = ConversationalOperator(workspace_root=test_workspace)
    initial_count = len(op.registry.list_all())
    prompt = 'Create a new SEO project for "Sprint Sports" at https://sprint-sports.example.com.'
    res1 = op.handle_create_project(prompt)
    assert res1["status"] == "SUCCESS"

    # Repeat request
    res2 = op.handle_create_project(prompt)
    assert res2["status"] == "ALREADY_EXISTS"
    assert "already registered" in res2["message"]

    # Verify no duplicate created
    assert len(op.registry.list_all()) == initial_count + 1


# 3. Request referring to an existing project selects the correct project
def test_3_request_referring_to_existing_project_selects_correct_project(test_workspace):
    op = ConversationalOperator(workspace_root=test_workspace)
    op.handle_create_project('Create SEO project for "Sprint Sports" at https://sprint-sports.example.com')
    op.handle_create_project('Create SEO project for "Northstar Shop" at https://northstar-shop.example.com')

    # Ask referring to first project
    rec1, clarification = op.resolve_active_project("Show report for Sprint Sports")
    assert clarification is None
    assert rec1 is not None
    assert rec1.client_slug == "sprint_sports_example"

    # Ask referring to second project
    rec2, _ = op.resolve_active_project("What is the status of northstar-shop")
    assert rec2 is not None
    assert rec2.client_slug == "northstar_shop_example"


# 4. System retrieves persistent state after a fresh execution context
def test_4_persistent_state_retrieval_across_fresh_contexts(test_workspace):
    op1 = ConversationalOperator(workspace_root=test_workspace)
    op1.handle_create_project('Create SEO project for "Sprint Sports" at https://sprint-sports.example.com')

    # Brand new operator instance simulating new conversation session
    op2 = ConversationalOperator(workspace_root=test_workspace)
    status_res = op2.handle_project_status("sprint_sports_example")

    assert status_res["status"] == "SUCCESS"
    assert status_res["record"]["brand_name_fa"] == "Sprint Sports"
    assert status_res["record"]["status"] == "DELIVERED"
    assert status_res["deliverables"]["report_exists"] is True


# 5. Missing essential information triggers a focused clarification
def test_5_missing_essential_info_triggers_focused_clarification(test_workspace):
    op = ConversationalOperator(workspace_root=test_workspace)
    # Prompt lacks both brand name and domain
    res = op.handle_create_project("create a new project for me right away")

    assert res["status"] == "NEED_CLARIFICATION"
    assert "Please specify the brand name or website domain" in res["message"]


# 6. Work that does not depend on missing inputs can proceed
def test_6_work_proceeds_when_inputs_available(test_workspace):
    op = ConversationalOperator(workspace_root=test_workspace)
    # Provided brand and domain, but no competitors, GSC keys, or custom budget limits
    res = op.handle_create_project('Create SEO project for "Bookstore Demo" at https://bookstore-demo.example.com.')

    assert res["status"] == "SUCCESS"
    # Verification that pipeline executed and generated reports without blocking
    assert Path(res["deliverable_path"]).exists()
    assert Path(res["technical_findings_path"]).exists()


# 7. Request to deepen research does not recreate the entire project
def test_7_deepen_research_does_not_recreate_project(test_workspace):
    op = ConversationalOperator(workspace_root=test_workspace)
    init_res = op.handle_create_project('Create SEO project for "Sprint Sports" at https://sprint-sports.example.com')
    slug = init_res["client_slug"]

    # Initial keywords count
    kw_path = test_workspace / "tenants" / slug / "data" / "keywords_seed.csv"
    initial_kws = kw_path.read_text(encoding="utf-8").splitlines()

    # Request deeper research
    deepen_res = op.handle_deepen_research(slug, additional_keywords=[
        "buy marathon running shoes,1100,0.60,0.50,THIRD_PARTY_ESTIMATE",
        "best road running shoes guide,2300,0.70,0.65,THIRD_PARTY_ESTIMATE"
    ])

    assert deepen_res["status"] == "SUCCESS"
    updated_kws = kw_path.read_text(encoding="utf-8").splitlines()
    assert len(updated_kws) > len(initial_kws)
    assert "buy marathon running shoes" in kw_path.read_text(encoding="utf-8")


# 8. Deliverable modification preserves previous version
def test_8_deliverable_modification_preserves_previous_version(test_workspace):
    op = ConversationalOperator(workspace_root=test_workspace)
    init_res = op.handle_create_project('Create SEO project for "Sprint Sports" at https://sprint-sports.example.com')
    slug = init_res["client_slug"]

    report_v1 = test_workspace / "tenants" / slug / "reports" / "seo_deliverable_report_v1.md"
    active_report = test_workspace / "tenants" / slug / "reports" / "seo_deliverable_report.md"

    # Modify deliverable
    mod_res = op.handle_modify_deliverable(
        slug=slug,
        feedback_text="Prioritize optimizing running shoe category landing pages"
    )

    assert mod_res["status"] == "SUCCESS"
    assert mod_res["active_version"] == 2
    # Verify previous version v1 was preserved on disk!
    assert report_v1.exists()
    assert "Revision Note v2" in active_report.read_text(encoding="utf-8")


# 9. Changed upstream artifact triggers only dependent workflows
def test_9_changed_upstream_triggers_only_dependent_workflows(test_workspace):
    op = ConversationalOperator(workspace_root=test_workspace)
    init_res = op.handle_create_project('Create SEO project for "Sprint Sports" at https://sprint-sports.example.com')
    slug = init_res["client_slug"]

    # Deepen research (modifies keywords dataset upstream)
    deepen_res = op.handle_deepen_research(slug)

    # WF-01 and WF-04 were resumed from checkpoint, WF-08 and WF-18 re-executed
    summary = deepen_res["pipeline_summary"]
    assert summary["resumed_from_checkpoint"] == 2  # WF-01 and WF-04
    assert summary["executed"] == 2  # WF-08 and WF-18


# 10. Failed tasks can resume from a valid checkpoint
def test_10_failed_tasks_resume_from_valid_checkpoint(test_workspace):
    op = ConversationalOperator(workspace_root=test_workspace)
    init_res = op.handle_create_project('Create SEO project for "Sprint Sports" at https://sprint-sports.example.com')
    slug = init_res["client_slug"]

    resume_res = op.handle_resume_failed_task(slug)
    assert resume_res["status"] == "SUCCESS"
    assert resume_res["resumed_from_checkpoint"] == 4  # All 4 completed tasks resumed idempotently
    assert resume_res["executed"] == 0


# 11. System distinguishes synthetic data, measured data, third-party estimates, and hypotheses
def test_11_data_provenance_distinction(test_workspace):
    op = ConversationalOperator(workspace_root=test_workspace)
    init_res = op.handle_create_project('Create SEO project for "Sprint Sports" at https://sprint-sports.example.com')
    slug = init_res["client_slug"]

    report_text = Path(init_res["deliverable_path"]).read_text(encoding="utf-8")
    assert "FIELD_OBSERVED" in report_text
    assert "THIRD_PARTY_ESTIMATE" in report_text
    assert "MODEL_HYPOTHESIS" in report_text

    # Findings CSV check
    with open(init_res["technical_findings_path"], "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            assert row["data_provenance"] in ["FIELD_OBSERVED", "FIRST_PARTY_MEASURED", "THIRD_PARTY_ESTIMATE", "MODEL_HYPOTHESIS"]


# 12. Operator refuses to claim unavailable integrations or unverified findings
def test_12_operator_refuses_fake_integrations(test_workspace):
    op = ConversationalOperator(workspace_root=test_workspace)
    init_res = op.handle_create_project('Create SEO project for "Sprint Sports" at https://sprint-sports.example.com')
    slug = init_res["client_slug"]

    brief_path = test_workspace / "tenants" / slug / "project_brief.yaml"
    import yaml
    with open(brief_path, "r", encoding="utf-8") as f:
        b = yaml.safe_load(f)

    # In MVP, GSC and GA4 are explicitly false unless live credentials provided
    assert b["technical_context"]["has_gsc_readonly_access"] is False
    assert b["technical_context"]["has_ga4_readonly_access"] is False


# 13. Security boundaries remain intact
def test_13_security_boundaries_remain_intact(test_workspace):
    guard = PathGuard(workspace_root=test_workspace)

    # Permitted write inside active tenant
    valid_path = guard.validate_tenant_access("tenants/client_x/data/seed.csv", active_tenant_slug="client_x", is_write=True)
    assert "client_x" in str(valid_path)

    # Denied cross-tenant write
    with pytest.raises(SecurityError) as exc_info:
        guard.validate_tenant_access("tenants/client_y/secrets.txt", active_tenant_slug="client_x", is_write=True)
    assert "Cross-Tenant Violation" in str(exc_info.value)

    # Denied write to template directory
    with pytest.raises(SecurityError) as exc_info:
        guard.validate_tenant_access("tenants/_template/project_brief.yaml", active_tenant_slug="client_x", is_write=True)
    assert "strictly forbidden" in str(exc_info.value)


# 14. Deepen research archives previous version and allows version comparison
def test_14_deepen_research_archives_version_and_allows_comparison(test_workspace):
    op = ConversationalOperator(workspace_root=test_workspace)
    init_res = op.handle_create_project('Create SEO project for "Sprint Sports" at https://sprint-sports.example.com')
    slug = init_res["client_slug"]

    assert op.registry.get(slug).active_deliverable_version == 1

    deepen_res = op.handle_deepen_research(slug)
    assert deepen_res["status"] == "SUCCESS"

    report_dir = test_workspace / "tenants" / slug / "reports"
    assert (report_dir / "seo_deliverable_report_v1.md").exists()
    assert (report_dir / "seo_deliverable_report.md").exists()
    assert op.registry.get(slug).active_deliverable_version == 2

    comp_res = op.handle_compare_reports(slug)
    assert comp_res["status"] == "COMPARISON_READY"
    assert comp_res["v1"] == 1
    assert comp_res["v2"] == 2


# 15. Review results exposes executive summary, data provenance, and limitations
def test_15_review_results_exposes_executive_summary_and_provenance(test_workspace):
    op = ConversationalOperator(workspace_root=test_workspace)
    init_res = op.handle_create_project('Create SEO project for "Sprint Sports" at https://sprint-sports.example.com')
    slug = init_res["client_slug"]

    review_res = op.handle_review_results(slug)
    assert review_res["status"] == "SUCCESS"
    assert len(review_res["executive_summary"]) > 0
    assert "FIELD_OBSERVED" in review_res["message"]
    assert "THIRD_PARTY_ESTIMATE" in review_res["message"]
    assert "Google Search Console" in review_res["message"]
