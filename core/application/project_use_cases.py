"""
Project Management & Context Retrieval Use Cases
"""

import json
from pathlib import Path
from typing import Dict, Any, List, Optional
from core.db.repository import ProjectRepository, TenantRepository, AuditRepository
from core.intake import BriefValidator, ProjectBrief


class ProjectUseCases:
    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.project_repo = ProjectRepository(workspace_root=self.workspace_root)
        self.tenant_repo = TenantRepository(workspace_root=self.workspace_root)
        self.audit_repo = AuditRepository(workspace_root=self.workspace_root)

    def create_seo_project(self, client_slug: str, brief_dict: Dict[str, Any]) -> Dict[str, Any]:
        clean_slug = client_slug.lower().strip()
        brief, warnings = BriefValidator.validate_and_parse(brief_dict)
        BriefValidator.initialize_client_workspace(self.workspace_root, brief)

        # Save to database
        self.tenant_repo.create(
            slug=clean_slug,
            brand_name_fa=brief.business_profile.brand_name_fa,
            primary_domain=brief.business_profile.primary_domain,
            profile=brief_dict
        )

        project_record = self.project_repo.create_or_update(
            project_id=brief.project_id,
            tenant_slug=clean_slug,
            name=brief.business_profile.brand_name_fa,
            status="ACTIVE",
            current_stage="ONBOARDING",
            metadata=brief_dict
        )

        self.audit_repo.log(clean_slug, "APPLICATION", "CREATE_PROJECT", "SUCCESS", {"project_id": brief.project_id, "warnings_count": len(warnings)})

        return {
            "status": "SUCCESS",
            "project_id": brief.project_id,
            "client_slug": clean_slug,
            "brand_name_fa": brief.business_profile.brand_name_fa,
            "primary_domain": brief.business_profile.primary_domain,
            "warnings": warnings,
            "project": project_record
        }

    def get_project_state(self, project_id_or_slug: str) -> Optional[Dict[str, Any]]:
        # Try direct project ID
        p = self.project_repo.get(project_id_or_slug)
        if p:
            return p
        # Try tenant slug
        projects = self.project_repo.get_by_tenant(project_id_or_slug)
        if projects:
            return projects[0]
        return None

    def get_project_context(self, client_slug: str) -> Dict[str, Any]:
        clean_slug = client_slug.lower().strip()
        tenant = self.tenant_repo.get(clean_slug)
        if not tenant:
            return {"status": "NOT_FOUND", "message": f"Tenant '{clean_slug}' not found"}

        projects = self.project_repo.get_by_tenant(clean_slug)
        p = projects[0] if projects else None

        tenant_dir = self.workspace_root / "tenants" / clean_slug
        report_path = tenant_dir / "reports" / "seo_deliverable_report.md"
        report_snippet = ""
        if report_path.exists():
            try:
                lines = report_path.read_text(encoding="utf-8").splitlines()
                report_snippet = "\n".join(lines[:25])
            except Exception:
                pass

        return {
            "status": "SUCCESS",
            "tenant_slug": clean_slug,
            "brand_name_fa": tenant["brand_name_fa"],
            "primary_domain": tenant["primary_domain"],
            "project_id": p["project_id"] if p else None,
            "project_status": p["status"] if p else "UNREGISTERED",
            "current_stage": p["current_stage"] if p else "NONE",
            "latest_report_excerpt": report_snippet,
            "data_files": {
                "keywords_seed": (tenant_dir / "data" / "keywords_seed.csv").exists(),
                "findings_json": (tenant_dir / "data" / "autonomous_research_findings.json").exists(),
                "sitemap_xml": (tenant_dir / "data" / "sitemap_sample.xml").exists(),
            }
        }

    def list_projects(self, tenant_slug: Optional[str] = None) -> List[Dict[str, Any]]:
        if tenant_slug:
            return self.project_repo.get_by_tenant(tenant_slug)
        all_tenants = self.tenant_repo.list_all()
        results = []
        for t in all_tenants:
            results.extend(self.project_repo.get_by_tenant(t["slug"]))
        return results

    def update_project_status(self, project_id: str, status: str, current_stage: str) -> Optional[Dict[str, Any]]:
        p = self.project_repo.get(project_id)
        if not p:
            return None
        return self.project_repo.create_or_update(
            project_id=project_id,
            tenant_slug=p["tenant_slug"],
            name=p["name"],
            status=status,
            current_stage=current_stage,
            metadata=p.get("metadata")
        )
