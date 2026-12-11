"""
SerpTect — Google Search Console Application Use Cases
Orchestrates read-only GSC operations, persists properties, and ensures provenance.
"""

from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

from core.providers.gsc_provider import GoogleSearchConsoleProvider, GSCSecurityViolation
from core.db.repository import GSCRepository, AuditRepository, ProjectRepository
from core.providers.provenance import DataProvenance


class GSCUseCases:
    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.provider = GoogleSearchConsoleProvider(workspace_root=self.workspace_root)
        self.gsc_repo = GSCRepository(workspace_root=self.workspace_root)
        self.audit_repo = AuditRepository(workspace_root=self.workspace_root)
        self.project_repo = ProjectRepository(workspace_root=self.workspace_root)

    def connect_property(self, tenant_slug: str, property_id: str, site_url: str = "") -> Dict[str, Any]:
        """
        Validates GSC connection, enforces read-only invariants, and registers property in DB.
        """
        conn_result = self.provider.check_connection(property_id)
        
        # Persist in SQLite gsc_properties table
        self.gsc_repo.upsert_property(
            tenant_slug=tenant_slug,
            property_id=property_id,
            site_url=site_url or property_id.replace("sc-domain:", "https://"),
            permission_level=conn_result.get("permission_level", "NONE"),
            connection_status=conn_result.get("status", "UNVERIFIED"),
            notes="; ".join(conn_result.get("diagnostic_details", []))
        )

        self.audit_repo.log(
            tenant_slug=tenant_slug,
            actor="GSC_USE_CASES",
            action="CONNECT_SEARCH_CONSOLE_PROPERTY",
            status=conn_result.get("status", "UNKNOWN"),
            details={"property_id": property_id, "read_only": True, "removals_blocked": True}
        )

        return conn_result

    def get_performance(self, tenant_slug: str, property_id: str, start_date: str, end_date: str) -> Dict[str, Any]:
        return self.provider.query_search_analytics(
            property_id=property_id,
            start_date=start_date,
            end_date=end_date,
            dimensions=["query", "page", "device", "country"]
        )

    def get_queries(self, tenant_slug: str, property_id: str, start_date: str, end_date: str, limit: int = 100) -> Dict[str, Any]:
        return self.provider.query_search_analytics(
            property_id=property_id,
            start_date=start_date,
            end_date=end_date,
            dimensions=["query"],
            row_limit=limit
        )

    def get_pages(self, tenant_slug: str, property_id: str, start_date: str, end_date: str, limit: int = 100) -> Dict[str, Any]:
        return self.provider.query_search_analytics(
            property_id=property_id,
            start_date=start_date,
            end_date=end_date,
            dimensions=["page"],
            row_limit=limit
        )

    def inspect_url(self, tenant_slug: str, property_id: str, url: str) -> Dict[str, Any]:
        res = self.provider.inspect_url(property_id=property_id, inspection_url=url)
        self.audit_repo.log(
            tenant_slug=tenant_slug,
            actor="GSC_USE_CASES",
            action="URL_INSPECTION",
            status="SUCCESS",
            details={"url": url, "indexing_state": res.get("indexing_state")}
        )
        return res

    def list_sitemaps(self, tenant_slug: str, property_id: str) -> Dict[str, Any]:
        return self.provider.list_sitemaps(property_id=property_id)
