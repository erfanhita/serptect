"""
SerpTect — Database Connection Manager
Configures SQLite in Write-Ahead Logging (WAL) mode with strict pragmas.
Provides central system database connection and isolated per-tenant databases
(tenants/<slug>/data/tenant_seo.db) to eliminate concurrency locks.
"""

import inspect
import os
import sqlite3
import sys
from pathlib import Path
from typing import Optional, Union

DEFAULT_DB_REL_PATH = Path("data") / "serptect.db"
LEGACY_DB_REL_PATH = Path("data") / "seo_factory.db"


def resolve_env_value(serptect_key: str, default: str = "") -> str:
    """Resolve SERPTECT_* env vars with clean fallback to legacy SEO_FACTORY_* keys."""
    val = os.environ.get(serptect_key)
    if val is not None and val != "":
        return val
    if serptect_key.startswith("SERPTECT_"):
        legacy_key = "SEO_FACTORY_" + serptect_key[len("SERPTECT_"):]
        legacy_val = os.environ.get(legacy_key)
        if legacy_val is not None and legacy_val != "":
            return legacy_val
    return default


def resolve_workspace_root(fallback_root: Optional[Union[Path, str]] = None) -> Path:
    """Resolve active workspace root (preferring SERPTECT_HOME for editable installs)."""
    env_home = resolve_env_value("SERPTECT_HOME").strip()
    if env_home:
        return Path(env_home).expanduser().resolve()
    if fallback_root is not None:
        return Path(fallback_root).resolve()
    return Path.cwd().resolve()


class ProductionDatabaseAccessProhibitedError(RuntimeError):
    """Raised when any test execution environment attempts to access production database files."""
    pass


def _is_test_environment() -> bool:
    """Detects whether execution is running within a test framework or test file."""
    if os.environ.get("PROD_DB_GUARD") == "1":
        return True
    if resolve_env_value("SERPTECT_ENV") == "test":
        return True
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return True
    if "pytest" in sys.modules:
        return True
    for frame_info in inspect.stack()[:15]:
        fn = frame_info.filename.lower()
        if "test_" in fn or "_test.py" in fn or "\\tests\\" in fn or "/tests/" in fn:
            return True
    return False


PROJECT_ROOT = resolve_workspace_root(Path(__file__).resolve().parent.parent.parent)
PROD_MAIN_DB = (PROJECT_ROOT / DEFAULT_DB_REL_PATH).resolve()
PROD_LEGACY_DB = (PROJECT_ROOT / LEGACY_DB_REL_PATH).resolve()
PROD_TENANTS_DIR = (PROJECT_ROOT / "tenants").resolve()


def _validate_safe_db_path(target_path: Path, workspace_root: Optional[Path] = None) -> None:
    """
    Prevents tests from connecting to real production databases.
    Raises ProductionDatabaseAccessProhibitedError if a test attempts to open production DBs.
    """
    if not _is_test_environment():
        return

    resolved_target = target_path.resolve()

    # Disallow direct access to production main database in test mode
    if resolved_target in (PROD_MAIN_DB, PROD_LEGACY_DB):
        raise ProductionDatabaseAccessProhibitedError(
            f"CRITICAL TEST ISOLATION FAILURE: Test process attempted direct connection to production database '{resolved_target}'! "
            "All tests must use an isolated temporary database via tmp_path."
        )

    # Disallow direct access to production tenants directory in test mode
    try:
        if resolved_target.is_relative_to(PROD_TENANTS_DIR):
            raise ProductionDatabaseAccessProhibitedError(
                f"CRITICAL TEST ISOLATION FAILURE: Test process attempted direct connection to production tenant database '{resolved_target}'! "
                "All tests must use isolated tenant databases via tmp_path."
            )
    except AttributeError:
        pass


def get_db_path(workspace_root: Optional[Union[Path, str]] = None) -> Path:
    ws = Path(workspace_root).resolve() if workspace_root else resolve_workspace_root()
    env_override = resolve_env_value("SERPTECT_DB_PATH")
    if env_override:
        p = Path(env_override).resolve()
        _validate_safe_db_path(p, workspace_root=ws)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p
    db_path = ws / DEFAULT_DB_REL_PATH
    _validate_safe_db_path(db_path, workspace_root=ws)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return db_path


def get_tenant_db_path(tenant_slug: str, workspace_root: Optional[Union[Path, str]] = None) -> Path:
    clean_slug = tenant_slug.lower().strip()
    ws = Path(workspace_root).resolve() if workspace_root else resolve_workspace_root()
    env_tenants_dir = resolve_env_value("SERPTECT_TENANTS_DIR")
    if env_tenants_dir:
        db_path = Path(env_tenants_dir).resolve() / clean_slug / "data" / "tenant_seo.db"
    else:
        db_path = ws / "tenants" / clean_slug / "data" / "tenant_seo.db"
        _validate_safe_db_path(db_path, workspace_root=ws)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return db_path


def get_tenant_db_connection(
    tenant_slug: str,
    workspace_root: Optional[Path] = None,
    timeout: float = 15.0
) -> sqlite3.Connection:
    """
    Creates and configures an isolated SQLite connection for a specific tenant
    in WAL mode with foreign keys and busy timeout.
    """
    clean_slug = tenant_slug.lower().strip()
    db_path = get_tenant_db_path(clean_slug, workspace_root)
    needs_init = not db_path.exists() or db_path.stat().st_size == 0
    conn = sqlite3.connect(str(db_path), timeout=timeout)
    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 15000;")

    if needs_init:
        init_tenant_database(clean_slug, workspace_root, conn=conn)
    else:
        from core.db.crawl_repository import ensure_crawl_schema
        ensure_crawl_schema(conn)

    return conn


def init_tenant_database(
    tenant_slug: str,
    workspace_root: Optional[Path] = None,
    conn: Optional[sqlite3.Connection] = None
) -> None:
    """
    Initializes tables for a tenant-specific database and migrates any existing
    historical records from the central database.
    """
    from core.db.schema import CREATE_TABLES_SQL

    clean_slug = tenant_slug.lower().strip()
    close_after = False
    if conn is None:
        db_path = get_tenant_db_path(clean_slug, workspace_root)
        conn = sqlite3.connect(str(db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 15000;")
        close_after = True

    try:
        with conn:
            conn.executescript(CREATE_TABLES_SQL)
            # Seed stub tenant row so foreign keys succeed in tenant db
            conn.execute(
                """
                INSERT OR IGNORE INTO tenants (slug, brand_name_fa, primary_domain, status, created_at, updated_at)
                VALUES (?, ?, ?, 'ACTIVE', datetime('now'), datetime('now'))
                """,
                (clean_slug, clean_slug, f"https://{clean_slug}.com")
            )

            # Check if main database exists and has historical records to migrate
            main_db_path = get_db_path(workspace_root)
            if main_db_path.exists() and main_db_path.resolve() != get_tenant_db_path(clean_slug, workspace_root).resolve():
                try:
                    cur = conn.cursor()
                    cur.execute("SELECT COUNT(*) FROM keywords_bank")
                    if cur.fetchone()[0] == 0:
                        with sqlite3.connect(f"file:{main_db_path}?mode=ro", uri=True) as mconn:
                            mconn.row_factory = sqlite3.Row
                            mcur = mconn.cursor()
                            tables = [
                                "projects",
                                "keywords_bank",
                                "keyword_clusters",
                                "keyword_mappings",
                                "seo_tasks",
                                "content_items",
                                "change_history",
                                "client_communications",
                                "drive_registry",
                                "gsc_properties",
                                "artifacts",
                                "workflow_runs",
                                "stage_states",
                                "seo_anomalies",
                                "monthly_performance"
                            ]
                            for tbl in tables:
                                try:
                                    mcur.execute(f"SELECT * FROM {tbl} WHERE tenant_slug = ?", (clean_slug,))
                                    rows = mcur.fetchall()
                                    if rows:
                                        cols = [col[0] for col in mcur.description]
                                        placeholders = ", ".join(["?"] * len(cols))
                                        col_names = ", ".join(cols)
                                        conn.executemany(
                                            f"INSERT OR IGNORE INTO {tbl} ({col_names}) VALUES ({placeholders})",
                                            [tuple(r) for r in rows]
                                        )
                                except sqlite3.OperationalError:
                                    pass
                except Exception:
                    pass
    finally:
        if close_after:
            conn.close()


def get_db_connection(
    workspace_root: Optional[Path] = None,
    tenant_slug: Optional[str] = None,
    timeout: float = 15.0
) -> sqlite3.Connection:
    """
    Creates and configures a SQLite connection with WAL journal mode,
    foreign key enforcement, and standard row factory. If tenant_slug is provided,
    routes to the isolated tenant database.
    """
    if tenant_slug:
        return get_tenant_db_connection(tenant_slug, workspace_root, timeout=timeout)

    db_path = get_db_path(workspace_root)
    conn = sqlite3.connect(str(db_path), timeout=timeout)
    conn.row_factory = sqlite3.Row

    # Enforce SQLite WAL and safety pragmas
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 15000;")

    return conn


def init_database(workspace_root: Optional[Path] = None) -> None:
    """Initializes tables and seeds default quota limits if not already present."""
    from core.db.schema import CREATE_TABLES_SQL, SEED_QUOTA_SQL
    conn = get_db_connection(workspace_root)
    try:
        with conn:
            conn.executescript(CREATE_TABLES_SQL)
            conn.executescript(SEED_QUOTA_SQL)
    finally:
        conn.close()
