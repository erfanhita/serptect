"""
SerpTect — Domain Repositories Facade
Re-exports bounded-context repositories from `core.db.repositories` for full backwards compatibility.
"""

from core.db.repositories import (
    ClosingConnection,
    BaseRepository,
    TenantRepository,
    ProjectRepository,
    WorkflowRepository,
    ArtifactRepository,
    ApprovalRepository,
    AuditRepository,
    CacheRepository,
    QuotaRepository,
    KeywordsBankRepository,
    KeywordMappingRepository,
    DriveRepository,
    GSCRepository,
    TaskRepository,
    ContentItemRepository,
    ChangeHistoryRepository,
    ClientCommunicationRepository,
    AnomalyRepository,
    MonthlyPerformanceRepository,
    GSCAnalyticsRepository,
)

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
