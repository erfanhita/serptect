"""
SerpTect — Database Migration & Registry Synchronization
Seeds and synchronizes data/projects_registry.json with data/serptect.db
"""

import json
from pathlib import Path
from typing import Optional
from core.db.connection import init_database
from core.db.repository import TenantRepository, ProjectRepository


def sync_registry_to_db(workspace_root: Optional[Path] = None) -> int:
    """Reads projects_registry.json and ensures all entries exist in SQLite database."""
    ws = (workspace_root or Path.cwd()).resolve()
    init_database(ws)

    reg_file = ws / "data" / "projects_registry.json"
    if not reg_file.exists():
        return 0

    try:
        data = json.loads(reg_file.read_text(encoding="utf-8"))
    except Exception:
        return 0

    tenant_repo = TenantRepository(workspace_root=ws)
    project_repo = ProjectRepository(workspace_root=ws)

    synced_count = 0
    for slug, p in data.items():
        status = p.get("status", "ACTIVE")
        tenant_repo.create(
            slug=slug,
            brand_name_fa=p.get("brand_name_fa", slug),
            primary_domain=p.get("primary_domain", "https://example.com"),
            status=status,
            profile={
                "business_category": p.get("business_category", ""),
                "target_market": p.get("target_market", {}),
                "is_test_fixture": p.get("is_test_fixture", False),
            }
        )
        project_repo.create_or_update(
            project_id=p.get("project_id", f"prj_{slug}_001"),
            tenant_slug=slug,
            name=p.get("brand_name_fa", slug),
            status=status,
            current_stage=p.get("current_stage", "DELIVERED"),
            metadata=p
        )
        synced_count += 1

    return synced_count
