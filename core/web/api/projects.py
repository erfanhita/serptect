"""
SerpTect — Web UI Projects Management API
Handles listing tenants, inspecting profiles, and registering new SEO projects.
Exclusively serves production client projects and isolates test fixtures.
"""

from typing import Optional, Dict, Any
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from core.application import TenantUseCases, ProjectUseCases

router = APIRouter(prefix="/api/v1/projects", tags=["Projects"])

NON_PRODUCTION_SLUGS = {
    "hypothetical_shop",
    "temp_tenant_iso_a",
    "temp_tenant_iso_b"
}


class CreateProjectRequest(BaseModel):
    slug: str = Field(..., description="Unique alphanumeric identifier (e.g. brand_name)")
    brand_name_fa: Optional[str] = Field(None, description="Brand display name (legacy alias for brand_name_local)")
    brand_name_local: Optional[str] = Field(None, description="Brand display name")
    primary_domain: str = Field(..., description="Canonical root domain (e.g. example.com)")
    project_name: Optional[str] = Field(None, description="Human readable project name")
    profile: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Business profile details")


@router.get("")
def list_all_projects(include_fixtures: bool = Query(False, description="Include test fixture tenants")):
    """
    Returns production SEO projects.
    Test fixtures and temporary isolation tenants are strictly excluded by default.
    """
    t_uc = TenantUseCases()
    p_uc = ProjectUseCases()

    all_tenants = t_uc.list_tenants()
    all_projects = p_uc.list_projects()

    # Filter out test fixtures and temporary testing tenants unless explicitly requested
    is_inc = False
    if isinstance(include_fixtures, bool):
        is_inc = include_fixtures
    elif hasattr(include_fixtures, "default") and isinstance(include_fixtures.default, bool):
        is_inc = include_fixtures.default
    elif str(include_fixtures).lower() in ("true", "1", "yes"):
        is_inc = True

    if not is_inc:
        tenants = [
            t for t in all_tenants
            if t.get("slug") not in NON_PRODUCTION_SLUGS
            and not str(t.get("slug", "")).startswith(("temp_", "test_", "mock_", "demo_"))
            and str(t.get("status", "")).upper() not in ("FIXTURE", "TEST", "TEST_FIXTURE")
            and not (isinstance(t.get("profile"), dict) and t.get("profile", {}).get("is_test_fixture"))
        ]
    else:
        tenants = all_tenants

    projects_by_tenant = {}
    for p in all_projects:
        t_slug = p.get("tenant_slug")
        if t_slug not in projects_by_tenant:
            projects_by_tenant[t_slug] = []
        projects_by_tenant[t_slug].append(p)

    enriched_tenants = []
    for t in tenants:
        slug = t.get("slug")
        t_projects = projects_by_tenant.get(slug, [])
        enriched = dict(t)
        enriched["projects"] = t_projects
        enriched["projects_count"] = len(t_projects)
        enriched["primary_project"] = t_projects[0] if t_projects else None
        enriched_tenants.append(enriched)

    return {
        "status": "SUCCESS",
        "data_provenance": "FIRST_PARTY_MEASURED",
        "total": len(enriched_tenants),
        "tenants": enriched_tenants
    }


@router.get("/{tenant_slug}")
def get_project_details(tenant_slug: str):
    """Returns detailed tenant configuration and project state."""
    t_uc = TenantUseCases()
    tenant = t_uc.get_tenant(tenant_slug)
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Tenant '{tenant_slug}' not found.")

    p_uc = ProjectUseCases()
    projects = [p for p in p_uc.list_projects() if p.get("tenant_slug") == tenant_slug]

    return {
        "status": "SUCCESS",
        "data_provenance": "FIRST_PARTY_MEASURED",
        "tenant": tenant,
        "projects": projects
    }


@router.post("")
def create_project(req: CreateProjectRequest):
    """Creates a new tenant and initializes its SEO project."""
    t_uc = TenantUseCases()
    p_uc = ProjectUseCases()

    clean_slug = req.slug.lower().strip()
    display_brand = (req.brand_name_local or req.brand_name_fa or clean_slug).strip()
    existing = t_uc.get_tenant(clean_slug)
    if existing:
        raise HTTPException(status_code=400, detail=f"Tenant slug '{clean_slug}' already exists.")

    tenant = t_uc.create_tenant(
        slug=clean_slug,
        brand_name_fa=display_brand,
        primary_domain=req.primary_domain,
        profile=req.profile or {},
        status="ACTIVE"
    )

    from core.db.repository import ProjectRepository
    proj_name = req.project_name or f"SEO Project - {display_brand}"
    proj_repo = ProjectRepository()
    project = proj_repo.create_or_update(
        project_id=f"prj_{clean_slug}_001",
        tenant_slug=clean_slug,
        name=proj_name,
        status="ACTIVE",
        current_stage="ONBOARDING",
        metadata={"primary_domain": req.primary_domain},
    )

    return {
        "status": "SUCCESS",
        "data_provenance": "FIRST_PARTY_MEASURED",
        "message": f"Tenant '{clean_slug}' and project created successfully.",
        "tenant": tenant,
        "project": project
    }


@router.delete("/{tenant_slug}")
def delete_project(tenant_slug: str, delete_files: bool = Query(True, description="Also remove isolated tenants/<slug>/ folder")):
    """Deletes a project/tenant (including the seo_demo_001 starter demo) cleanly."""
    t_uc = TenantUseCases()
    try:
        res = t_uc.delete_tenant(tenant_slug, delete_files=delete_files)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if res.get("status") == "NOT_FOUND":
        raise HTTPException(status_code=404, detail=f"Tenant '{tenant_slug}' not found.")

    return {
        "status": "SUCCESS",
        "message": f"Project '{res['slug']}' deleted.",
        "slug": res["slug"],
        "files_deleted": res.get("files_deleted", False),
    }
