"""
SerpTect — Bounded-Context SQLite Repositories Package
"""

from core.db.repositories.base import ClosingConnection, BaseRepository
from core.db.repositories.core_repos import (
    TenantRepository,
    ProjectRepository,
    WorkflowRepository,
    ArtifactRepository,
    ApprovalRepository,
    AuditRepository,
    CacheRepository,
    QuotaRepository,
)
from core.db.repositories.keyword_repos import (
    KeywordsBankRepository,
    KeywordMappingRepository,
)
from core.db.repositories.integration_repos import (
    DriveRepository,
    GSCRepository,
)
from core.db.repositories.management_repos import (
    TaskRepository,
    ContentItemRepository,
    ChangeHistoryRepository,
    ClientCommunicationRepository,
    AnomalyRepository,
    MonthlyPerformanceRepository,
)
from core.db.repositories.gsc_analytics_repo import GSCAnalyticsRepository

__all__ = [
    "ClosingConnection",
    "BaseRepository",
    "TenantRepository",
    "ProjectRepository",
    "WorkflowRepository",
    "ArtifactRepository",
    "ApprovalRepository",
    "AuditRepository",
    "CacheRepository",
    "QuotaRepository",
    "KeywordsBankRepository",
    "KeywordMappingRepository",
    "DriveRepository",
    "GSCRepository",
    "TaskRepository",
    "ContentItemRepository",
    "ChangeHistoryRepository",
    "ClientCommunicationRepository",
    "AnomalyRepository",
    "MonthlyPerformanceRepository",
    "GSCAnalyticsRepository",
]
