"""
SerpTect — Base Repository & Connection Context Manager
"""

import sqlite3
from pathlib import Path
from typing import Optional
from core.db.connection import get_db_connection, get_tenant_db_connection


class ClosingConnection:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def __enter__(self):
        self._conn.__enter__()
        return self._conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            self._conn.__exit__(exc_type, exc_val, exc_tb)
        finally:
            self._conn.close()

    def __getattr__(self, name):
        return getattr(self._conn, name)


class BaseRepository:
    def __init__(self, workspace_root: Optional[Path] = None, tenant_slug: Optional[str] = None):
        self.workspace_root = workspace_root
        self.tenant_slug = tenant_slug

    def _conn(self, tenant_slug: Optional[str] = None) -> ClosingConnection:
        target_slug = tenant_slug or self.tenant_slug
        if target_slug:
            raw_conn = get_tenant_db_connection(target_slug, self.workspace_root)
        else:
            raw_conn = get_db_connection(self.workspace_root)
        return ClosingConnection(raw_conn)
