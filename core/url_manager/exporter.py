"""
SerpTect — URL Migration & Architecture Multi-Format Exporter Facade
Re-exports all 7 format exporters from `core.url_manager.exporters` and provides `export_all_formats`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from core.url_manager.exporters import (
    export_htaccess_rules,
    export_markdown_spec,
    export_nextjs_redirects_json,
    export_nginx_conf,
    export_redirects_csv,
    export_url_migration_docx,
    export_url_migration_xlsx,
)
from core.url_manager.migration_engine import load_tenant_url_migration


def export_all_formats(
    tenant_slug: str,
    data: Optional[Dict[str, Any]] = None,
    workspace_root: Optional[Path] = None,
) -> Dict[str, str]:
    """Builds and writes all 7 migration deliverables into tenants/<slug>/reports/."""
    loaded = data or load_tenant_url_migration(tenant_slug, workspace_root=workspace_root)
    if not loaded:
        raise FileNotFoundError(f"URL migration dataset not found for tenant '{tenant_slug}'")

    return {
        "xlsx": str(export_url_migration_xlsx(tenant_slug, loaded, workspace_root=workspace_root)),
        "docx": str(export_url_migration_docx(tenant_slug, loaded, workspace_root=workspace_root)),
        "csv": str(export_redirects_csv(tenant_slug, loaded, workspace_root=workspace_root)),
        "nginx": str(export_nginx_conf(tenant_slug, loaded, workspace_root=workspace_root)),
        "nextjs": str(export_nextjs_redirects_json(tenant_slug, loaded, workspace_root=workspace_root)),
        "htaccess": str(export_htaccess_rules(tenant_slug, loaded, workspace_root=workspace_root)),
        "md": str(export_markdown_spec(tenant_slug, loaded, workspace_root=workspace_root)),
    }


__all__ = [
    "export_all_formats",
    "export_url_migration_xlsx",
    "export_url_migration_docx",
    "export_redirects_csv",
    "export_nginx_conf",
    "export_nextjs_redirects_json",
    "export_htaccess_rules",
    "export_markdown_spec",
]
