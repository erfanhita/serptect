"""
SerpTect — Multi-Tenant Database & Persistence Package
Provides SQLite WAL-mode connection management, schema definitions,
and domain repositories for projects, workflows, quota, cache, and audit.
"""

from core.db.connection import (
    get_db_connection,
    get_db_path,
    get_tenant_db_path,
    get_tenant_db_connection,
    init_tenant_database,
    init_database,
)
from core.db.repository import (
    TenantRepository,
    ProjectRepository,
    WorkflowRepository,
    QuotaRepository,
    CacheRepository,
    ArtifactRepository,
    ApprovalRepository,
    AuditRepository,
    KeywordsBankRepository,
    DriveRepository,
    GSCRepository,
    TaskRepository,
    KeywordMappingRepository,
    ContentItemRepository,
    ChangeHistoryRepository,
    ClientCommunicationRepository,
    AnomalyRepository,
    MonthlyPerformanceRepository,
)
from core.db.crawl_repository import (
    CrawlRepository,
    ensure_crawl_schema,
    rollback_crawl_schema,
)

__all__ = [
    "get_db_connection",
    "get_db_path",
    "get_tenant_db_path",
    "get_tenant_db_connection",
    "init_tenant_database",
    "init_database",
    "TenantRepository",
    "ProjectRepository",
    "WorkflowRepository",
    "QuotaRepository",
    "CacheRepository",
    "ArtifactRepository",
    "ApprovalRepository",
    "AuditRepository",
    "KeywordsBankRepository",
    "DriveRepository",
    "GSCRepository",
    "TaskRepository",
    "KeywordMappingRepository",
    "ContentItemRepository",
    "ChangeHistoryRepository",
    "ClientCommunicationRepository",
    "AnomalyRepository",
    "MonthlyPerformanceRepository",
    "CrawlRepository",
    "ensure_crawl_schema",
    "rollback_crawl_schema",
]
