"""
Tenant Management Use Cases
"""

import json
from pathlib import Path
from typing import Dict, Any, List, Optional
from core.db.repository import TenantRepository, AuditRepository


class TenantUseCases:
    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.tenant_repo = TenantRepository(workspace_root=self.workspace_root)
        self.audit_repo = AuditRepository(workspace_root=self.workspace_root)

    def create_tenant(self, slug: str, brand_name_fa: str, primary_domain: str, profile: Optional[Dict[str, Any]] = None, status: str = "ACTIVE") -> Dict[str, Any]:
        clean_slug = slug.lower().strip()
        tenant_dir = self.workspace_root / "tenants" / clean_slug
        (tenant_dir / "data").mkdir(parents=True, exist_ok=True)
        (tenant_dir / "reports").mkdir(parents=True, exist_ok=True)
        (tenant_dir / "checkpoints").mkdir(parents=True, exist_ok=True)
        (tenant_dir / "knowledge").mkdir(parents=True, exist_ok=True)

        res = self.tenant_repo.create(
            slug=clean_slug,
            brand_name_fa=brand_name_fa,
            primary_domain=primary_domain,
            profile=profile,
            status=status
        )
        self.audit_repo.log(clean_slug, "APPLICATION", "CREATE_TENANT", "SUCCESS", {"slug": clean_slug, "domain": primary_domain})
        return res

    def get_tenant(self, slug: str) -> Optional[Dict[str, Any]]:
        return self.tenant_repo.get(slug)

    def list_tenants(self) -> List[Dict[str, Any]]:
        return self.tenant_repo.list_all()

    def update_tenant_profile(self, slug: str, profile: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        t = self.get_tenant(slug)
        if not t:
            return None
        updated_profile = dict(t.get("profile", {}))
        updated_profile.update(profile)
        res = self.tenant_repo.create(
            slug=slug,
            brand_name_fa=t["brand_name_fa"],
            primary_domain=t["primary_domain"],
            profile=updated_profile
        )
        self.audit_repo.log(slug, "APPLICATION", "UPDATE_TENANT_PROFILE", "SUCCESS", {"profile_keys": list(profile.keys())})
        return res
