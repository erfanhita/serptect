"""
SerpTect — External Integration Repositories (Google Drive, Google Search Console)
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.db.repositories.base import BaseRepository


class DriveRepository(BaseRepository):
    def record_item(
        self,
        tenant_slug: str,
        project_id: str,
        item_type: str,
        item_name: str,
        relative_path: str,
        drive_id: Optional[str] = None,
        drive_url: Optional[str] = None,
        parent_drive_id: Optional[str] = None,
        mime_type: Optional[str] = None,
        version: int = 1,
        sync_status: str = "PENDING"
    ) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(
                """
                INSERT INTO drive_registry (tenant_slug, project_id, item_type, item_name, relative_path, drive_id, drive_url, parent_drive_id, mime_type, version, sync_status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (tenant_slug, project_id, item_type, item_name, relative_path, drive_id, drive_url, parent_drive_id, mime_type, version, sync_status, now, now)
            )
            return cur.lastrowid

    def list_items(self, tenant_slug: str, project_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._conn(tenant_slug) as conn:
            if project_id:
                cur = conn.execute("SELECT * FROM drive_registry WHERE tenant_slug = ? AND project_id = ? ORDER BY id ASC", (tenant_slug, project_id))
            else:
                cur = conn.execute("SELECT * FROM drive_registry WHERE tenant_slug = ? ORDER BY id ASC", (tenant_slug,))
            return [dict(r) for r in cur.fetchall()]


class GSCRepository(BaseRepository):
    def upsert_property(
        self,
        tenant_slug: str,
        property_id: str,
        site_url: str,
        permission_level: str = "NONE",
        connection_status: str = "UNVERIFIED",
        notes: str = ""
    ) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn(tenant_slug) as conn:
            cur = conn.execute(
                """
                INSERT INTO gsc_properties (tenant_slug, property_id, site_url, permission_level, connection_status, last_checked_at, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(tenant_slug, property_id) DO UPDATE SET
                    site_url = excluded.site_url,
                    permission_level = excluded.permission_level,
                    connection_status = excluded.connection_status,
                    last_checked_at = excluded.last_checked_at,
                    notes = excluded.notes
                """,
                (tenant_slug, property_id, site_url, permission_level, connection_status, now, notes)
            )
            return cur.lastrowid

    def get_property(self, tenant_slug: str, property_id: str) -> Optional[Dict[str, Any]]:
        with self._conn(tenant_slug) as conn:
            cur = conn.execute("SELECT * FROM gsc_properties WHERE tenant_slug = ? AND property_id = ?", (tenant_slug, property_id))
            row = cur.fetchone()
            return dict(row) if row else None
