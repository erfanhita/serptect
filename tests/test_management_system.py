"""
Automated tests for SEO Management System (Phases 1 - 10)
Validates Task Management, Keyword Mapping, Content Production, Change History,
Client Communication, Quota Calculation, Anomaly Detection, and QA Engine.
"""

import pytest
import sqlite3
from pathlib import Path
from core.management import (
    TaskEngine,
    KeywordMapper,
    ContentManager,
    QAEngine,
    AnomalyDetector,
    QuotaCalculator,
)
from core.application.management_use_cases import ManagementUseCases


@pytest.fixture
def mgmt():
    return ManagementUseCases()


def test_task_engine_scoring_and_transitions():
    score = TaskEngine.calculate_score(impact=4, effort=2, confidence=5, urgency=3)
    # (4 * 5 * 3) / 2 = 30.0
    assert score == 30.0
    priority = TaskEngine.derive_priority(score, urgency=3)
    assert priority == "CRITICAL"

    # Status transition rules
    assert TaskEngine.validate_transition("BACKLOG", "READY") is True
    assert TaskEngine.validate_transition("READY", "IN_PROGRESS") is True
    assert TaskEngine.validate_transition("BACKLOG", "COMPLETED") is False


def test_keyword_mapper_recommendations_and_cannibalization():
    rec = KeywordMapper.recommend_target_url(
        keyword="خرید کوله پشتی",
        intent="TRANSACTIONAL",
        domain="https://example.com",
        existing_urls=["https://example.com/product/backpack-50l"]
    )
    assert "https://example.com" in rec["target_url"]
    assert rec["recommended_page_type"] in ("PRODUCT_PAGE", "EXISTING_PAGE") or rec["recommended_page_type"].startswith("LEVEL_")

    # Cannibalization detection
    mappings = [
        {"target_url": "https://example.com/shoes", "primary_keyword": f"shoes {i}"}
        for i in range(7)
    ]
    warnings = KeywordMapper.detect_cannibalization(mappings)
    assert len(warnings) == 1
    assert warnings[0]["risk_level"] == "HIGH"


def test_content_manager_lifecycle():
    assert ContentManager.can_transition("IDEA", "RESEARCH") is True
    assert ContentManager.can_transition("RESEARCH", "BRIEF_READY") is True
    assert ContentManager.can_transition("BRIEF_READY", "WAITING_FOR_WRITER") is True
    assert ContentManager.can_transition("IDEA", "PUBLISHED") is False
    assert ContentManager.can_transition("SEO_REVIEW", "DRAFTING") is True # rejection


def test_qa_engine_validations():
    keywords = [
        {"keyword": "سئو سایت", "data_provenance": "FIRST_PARTY_MEASURED"},
        {"keyword": "سئو سایت", "data_provenance": "FIELD_OBSERVED"}, # duplicate!
    ]
    res = QAEngine.audit_keyword_research(keywords)
    assert res["passed"] is False
    assert res["issues_count"] >= 1

    mappings = [{"primary_keyword": "خرید کفش", "target_url": None, "status": "UNASSIGNED"}]
    map_res = QAEngine.audit_keyword_targeting(mappings)
    assert map_res["passed"] is False


def test_anomaly_detector_thresholds():
    # Significant drop with enough baseline volume
    drop = AnomalyDetector.evaluate_metric_change(
        metric_name="CLICKS",
        baseline_val=200.0,
        comparison_val=120.0,
        detection_date="2026-10-30",
        baseline_period="2026-09",
        comparison_period="2026-10"
    )
    assert drop is not None
    assert drop["observed_change"] == -40.0
    assert drop["status"] == "NEW"

    # Small sample size should be ignored
    small = AnomalyDetector.evaluate_metric_change(
        metric_name="CLICKS",
        baseline_val=10.0, # Below 50 threshold
        comparison_val=4.0,
        detection_date="2026-10-30",
        baseline_period="2026-09",
        comparison_period="2026-10"
    )
    assert small is None


def test_quota_calculator_near_limit():
    limits = [
        {"provider": "semrush", "daily_limit": 20, "current_usage": 18, "reset_at": "2026-10-31"},
        {"provider": "kwfinder", "daily_limit": 20, "current_usage": 5, "reset_at": "2026-10-31"},
    ]
    res = QuotaCalculator.evaluate_global_quotas(limits, [])
    assert res["status"] == "SUCCESS"
    assert res["global_providers"]["semrush"]["is_near_limit"] is True
    assert res["global_providers"]["kwfinder"]["is_near_limit"] is False
    assert len(res["near_limit_alerts"]) == 1


def test_management_use_cases_end_to_end(mgmt):
    tenant_slug = "alpine_camp_example"
    project_id = "prj_alpine_001"
    # Ensure test fixture tenant is registered
    mgmt.tenant_repo.create(tenant_slug, "Alpine Camp Outfitters", "https://alpine-camp.example.com", {"is_test_fixture": True}, status="FIXTURE")
    mgmt.project_repo.create_or_update(project_id, tenant_slug, "Alpine Camp Outfitters", status="FIXTURE")

    # 1. Create Task
    task_res = mgmt.create_seo_task(
        tenant_slug=tenant_slug,
        project_id=project_id,
        title="رفع خطای کنونیکال تگ‌های صفحه اصلی",
        category="Technical SEO",
        priority="HIGH",
        impact=4,
        effort=2,
        urgency=4
    )
    assert task_res["status"] == "SUCCESS"
    task_id = task_res["task"]["task_id"]

    # 2. Update Task
    update_res = mgmt.update_seo_task(task_id, tenant_slug, status="READY")
    assert update_res["status"] == "SUCCESS"
    assert update_res["task"]["status"] == "READY"

    # 3. Create Keyword Mapping
    map_res = mgmt.create_keyword_mapping(
        tenant_slug=tenant_slug,
        project_id=project_id,
        primary_keyword="خرید چادر مسافرتی ۴ نفره",
        target_url="https://alpine-camp.example.com/tent-4p",
        search_intent="TRANSACTIONAL",
        search_volume=1200
    )
    assert map_res["status"] == "SUCCESS"
    map_id = map_res["mapping"]["mapping_id"]

    # Review mapping
    rev_res = mgmt.review_keyword_mapping(map_id, tenant_slug, decision="APPROVED")
    assert rev_res["status"] == "SUCCESS"
    assert rev_res["mapping"]["status"] == "APPROVED"

    # 4. Create Content Item
    content_res = mgmt.create_content_item(
        tenant_slug=tenant_slug,
        project_id=project_id,
        title="راهنمای جامع خرید چادر کوهنوردی ضدآب",
        primary_keyword="چادر کوهنوردی ضدآب",
        status="IDEA"
    )
    assert content_res["status"] == "SUCCESS"
    cnt_id = content_res["content_item"]["content_id"]

    # 5. Log Client Communication
    comm_res = mgmt.log_client_communication(
        tenant_slug=tenant_slug,
        project_id=project_id,
        date="2026-10-30",
        communication_type="Meeting",
        subject="بررسی استراتژی سئوی زمستان ۱۴۰۵",
        summary="توافق روی اولویت‌بندی تجهیزات کوهنوردی زمستانه"
    )
    assert comm_res["status"] == "SUCCESS"

    # 6. Verify Change History Audit Trail
    events = mgmt.get_project_change_history(tenant_slug, project_id)
    assert len(events) >= 3
    event_types = [e["event_type"] for e in events]
    assert "TASK_CREATED" in event_types
    assert "KEYWORD_MAPPING_UPDATED" in event_types

    # 7. Check Management Overview
    overview = mgmt.get_management_overview()
    assert overview["status"] == "SUCCESS"
    assert overview["total_tenants"] >= 1
    assert overview["total_open_tasks"] >= 1

    # 8. Check Project Dashboard
    dash = mgmt.get_project_dashboard(tenant_slug)
    assert dash["status"] == "SUCCESS"
    assert dash["tenant_slug"] == tenant_slug
    assert dash["total_keyword_mappings"] >= 1


def test_tenant_isolation_boundary_in_management(mgmt):
    # Create task in tenant A
    task_a = mgmt.create_seo_task("alpine_camp_example", "prj_001", "Task for Alpine Camp", "Technical SEO")
    task_id_a = task_a["task"]["task_id"]

    # Attempt to fetch or update task from tenant B
    foreign_get = mgmt.task_repo.get_task(task_id_a, "tenant_beta")
    assert foreign_get is None

    foreign_update = mgmt.update_seo_task(task_id_a, "tenant_beta", status="COMPLETED")
    assert foreign_update["status"] == "NOT_FOUND"

    # Mappings isolation
    map_a = mgmt.create_keyword_mapping("alpine_camp_example", "prj_001", "isolated keyword alpine")
    map_id_a = map_a["mapping"]["mapping_id"]

    foreign_map = mgmt.mapping_repo.get_mapping(map_id_a, "tenant_beta")
    assert foreign_map is None
