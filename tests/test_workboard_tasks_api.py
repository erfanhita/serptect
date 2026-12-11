"""
Isolated tests for SerpTect Web UI Task API, Workboard v2 Pagination,
State Machine alignment, ICE score & anomaly fixes, All-Clients overview,
and Finding-to-Task Draft Proposals (strictly on tmp_path, zero prod DB touch).
"""
from __future__ import annotations

import os
from pathlib import Path
from fastapi.testclient import TestClient

from core.db import init_database
from core.application import TenantUseCases, ProjectUseCases, ManagementUseCases
from core.db.repository import AnomalyRepository
from core.web.app import app


def _setup_isolated_env(tmp_path: Path, monkeypatch):
    main_db = tmp_path / "data" / "serptect.db"
    tenants_dir = tmp_path / "tenants"
    monkeypatch.setenv("SERPTECT_ENV", "test")
    monkeypatch.setenv("PROD_DB_GUARD", "1")
    monkeypatch.setenv("SERPTECT_DB_PATH", str(main_db))
    monkeypatch.setenv("SERPTECT_TENANTS_DIR", str(tenants_dir))
    init_database(workspace_root=tmp_path)
    return TestClient(app)


def test_tasks_crud_pagination_filters_bulk_and_history(tmp_path, monkeypatch):
    client = _setup_isolated_env(tmp_path, monkeypatch)

    # Create tenant & project via API
    r_proj = client.post("/api/v1/projects", json={
        "slug": "client_alpha_ir",
        "brand_name_fa": "آلفا سئو",
        "primary_domain": "alpha.ir",
    })
    assert r_proj.status_code == 200

    # Create 15 tasks (including 1 overdue, mixed priorities/categories)
    created_ids = []
    for i in range(15):
        r = client.post("/api/v1/projects/client_alpha_ir/tasks", json={
            "title": f"اصلاح کنونیکال صفحه {i + 1}",
            "category": "TECHNICAL_SEO" if i % 2 == 0 else "ARCHITECTURE",
            "priority": "HIGH" if i < 5 else "MEDIUM",
            "impact": 5 if i < 3 else 3,
            "effort": 2,
            "confidence": 4,
            "urgency": 4,
            "owner": "erfan" if i == 0 else "UNASSIGNED",
            "due_date": "2020-01-01" if i == 0 else None,
            "related_urls": [f"https://alpha.ir/p-{i + 1}"],
            "related_keywords": [f"سئو {i + 1}"],
            "source_finding": f"CRAWL:canonical:p-{i + 1}",
        })
        assert r.status_code == 200
        created_ids.append(r.json()["task"]["task_id"])

    # Pagination page 1 & page 2
    p1 = client.get("/api/v1/projects/client_alpha_ir/tasks?page=1&page_size=10").json()
    assert p1["total_tasks"] == 15
    assert p1["filtered_count"] == 15
    assert p1["total_pages"] == 2
    assert len(p1["tasks"]) == 10
    assert p1["overdue_count"] == 1
    assert p1["status_counts"]["BACKLOG"] == 15

    p2 = client.get("/api/v1/projects/client_alpha_ir/tasks?page=2&page_size=10").json()
    assert len(p2["tasks"]) == 5

    # Search, category, owner, overdue filters
    f_ov = client.get("/api/v1/projects/client_alpha_ir/tasks?overdue_only=true").json()
    assert f_ov["filtered_count"] == 1
    assert f_ov["tasks"][0]["task_id"] == created_ids[0]
    assert f_ov["tasks"][0]["is_overdue"] is True

    f_search = client.get("/api/v1/projects/client_alpha_ir/tasks?search=p-12").json()
    assert f_search["filtered_count"] == 1

    # Update task (status transition BACKLOG -> READY -> IN_PROGRESS -> IN_REVIEW -> COMPLETED)
    tid = created_ids[0]
    for st in ("READY", "IN_PROGRESS", "IN_REVIEW", "COMPLETED"):
        ru = client.patch(f"/api/v1/projects/client_alpha_ir/tasks/{tid}", json={
            "status": st,
            "completion_notes": f"moved to {st}",
        })
        assert ru.status_code == 200
        assert ru.json()["task"]["status"] == st

    # Task detail includes change_history
    det = client.get(f"/api/v1/projects/client_alpha_ir/tasks/{tid}").json()
    assert det["task"]["status"] == "COMPLETED"
    assert len(det["history"]) >= 4

    # Bulk update on explicit user-selected subset only
    rb = client.post("/api/v1/projects/client_alpha_ir/tasks/bulk", json={
        "task_ids": created_ids[1:4],
        "status": "READY",
        "owner": "erfan",
        "priority": "CRITICAL",
    })
    assert rb.status_code == 200
    assert rb.json()["updated_count"] == 3

    # Workboard endpoint reflects real counts & canonical statuses (no 100 truncation, IN_REVIEW supported)
    wb = client.get("/api/v1/projects/client_alpha_ir/workflows/workboard?page=1&page_size=5").json()
    assert wb["total_tasks"] == 15
    assert wb["status_counts"]["READY"] == 3
    assert wb["status_counts"]["COMPLETED"] == 1
    assert wb["status_counts"]["BACKLOG"] == 11


def test_seo_overview_score_anomaly_and_all_clients_and_drafts(tmp_path, monkeypatch):
    client = _setup_isolated_env(tmp_path, monkeypatch)

    client.post("/api/v1/projects", json={
        "slug": "client_beta_ir",
        "brand_name_fa": "بتا شاپ",
        "primary_domain": "beta.ir",
    })

    # Insert high-score task (score = 5*5*4/1 = 100.0) & NEW anomaly
    client.post("/api/v1/projects/client_beta_ir/tasks", json={
        "title": "رفع خطای Canonical صفحه اصلی",
        "category": "TECHNICAL_SEO",
        "priority": "CRITICAL",
        "impact": 5, "effort": 1, "confidence": 5, "urgency": 4,
    })
    anom_repo = AnomalyRepository(tenant_slug="client_beta_ir")
    anom_repo.record_anomaly(
        tenant_slug="client_beta_ir",
        project_id="prj_client_beta_ir_001",
        metric="clicks",
        detection_date="2026-11-24",
        baseline_period="2026-09",
        comparison_period="2026-10",
        observed_change=-35.0,
        confidence=0.92,
        evidence="Drop in organic clicks",
        possible_explanations="Canonical misconfiguration",
        recommended_investigation="Audit canonical tags",
    )

    # Verify Bug 1 (score vs ice_score) & Bug 2 (NEW vs DETECTED anomaly)
    ov = client.get("/api/v1/projects/client_beta_ir/overview").json()
    assert ov["metrics"]["active_anomalies_count"]["value"] == 1
    assert len(ov["critical_tasks"]) == 1
    assert ov["critical_tasks"][0]["score"] >= 7.0

    # All-clients overview
    ac = client.get("/api/v1/tasks/all-clients").json()
    assert ac["status"] == "SUCCESS"
    assert ac["total_clients"] >= 1
    assert any(c["tenant_slug"] == "client_beta_ir" for c in ac["clients"])

    # Task Ownership Policy: Read-only findings report NEVER creates tasks,
    # and AI draft-generator endpoints are disabled/removed.
    before_count = client.get("/api/v1/projects/client_beta_ir/tasks").json()["total_tasks"]
    fr = client.get("/api/v1/projects/client_beta_ir/tasks/findings-report")
    assert fr.status_code == 200
    fr_data = fr.json()
    assert fr_data["read_only"] is True
    assert fr_data["auto_created_tasks"] == 0
    assert fr_data["task_generation_disabled"] is True

    after_count = client.get("/api/v1/projects/client_beta_ir/tasks").json()["total_tasks"]
    assert after_count == before_count  # Zero tasks auto-created!

    # Removed AI draft-generator / bulk-draft creation endpoints must not be callable (404 or 405)
    assert client.post("/api/v1/projects/client_beta_ir/tasks/propose-from-findings").status_code in (404, 405)
    assert client.post("/api/v1/projects/client_beta_ir/tasks/approve-drafts", json={"drafts": []}).status_code in (404, 405)
