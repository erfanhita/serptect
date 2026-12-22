"""
Tenant Management Use Cases
"""

import json
import re
import shutil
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

    def delete_tenant(self, slug: str, delete_files: bool = True) -> Dict[str, Any]:
        """Safely removes a tenant (including seo_demo_001) from DB, registry, and disk."""
        clean_slug = (slug or "").lower().strip()
        if not re.fullmatch(r"[a-z0-9_-]+", clean_slug) or clean_slug in ("_template",):
            raise ValueError(f"Refusing to delete protected or invalid tenant slug: '{slug}'")

        existing = self.tenant_repo.get(clean_slug)
        tenants_root = (self.workspace_root / "tenants").resolve()
        tenant_dir = (tenants_root / clean_slug).resolve()
        if not tenant_dir.is_relative_to(tenants_root) or tenant_dir == tenants_root:
            raise ValueError(f"Path safety check failed for tenant '{clean_slug}'.")

        if not existing and not tenant_dir.exists():
            return {"status": "NOT_FOUND", "slug": clean_slug}

        # 1. Remove from central SQLite DB (cascade handles dependent records)
        with self.tenant_repo._conn() as conn:
            conn.execute("DELETE FROM projects WHERE tenant_slug = ?", (clean_slug,))
            conn.execute("DELETE FROM tenants WHERE slug = ?", (clean_slug,))
            conn.commit()

        # 2. Remove from projects_registry.json so restart sync won't resurrect it
        reg_file = self.workspace_root / "data" / "projects_registry.json"
        if reg_file.exists():
            try:
                reg = json.loads(reg_file.read_text(encoding="utf-8"))
                if isinstance(reg, dict) and clean_slug in reg:
                    reg.pop(clean_slug, None)
                    reg_file.write_text(json.dumps(reg, indent=2, ensure_ascii=False), encoding="utf-8")
            except Exception:
                pass

        # 3. Optionally remove isolated tenant workspace directory (tenants/<slug>/)
        files_deleted = False
        if delete_files and tenant_dir.exists():
            shutil.rmtree(tenant_dir)
            files_deleted = True

        return {
            "status": "DELETED",
            "slug": clean_slug,
            "files_deleted": files_deleted,
        }
