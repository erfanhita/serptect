"""
Task Engine: Validates categories, statuses, dependencies, and priority scoring.
Formula: Priority Score = (Impact * Confidence * Urgency) / Effort
"""
from enum import Enum
from typing import Dict, Any, List, Optional


class TaskCategory(str, Enum):
    TECHNICAL_SEO = "Technical SEO"
    KEYWORD_RESEARCH = "Keyword Research"
    KEYWORD_TARGETING = "Keyword Targeting"
    COMPETITOR_ANALYSIS = "Competitor Analysis"
    CONTENT_PRODUCTION = "Content Production"
    ON_PAGE_SEO = "On-page SEO"
    INTERNAL_LINKING = "Internal Linking"
    REPORTING = "Reporting"
    ANALYTICS = "Analytics"
    STRATEGY = "Strategy"


class TaskStatus(str, Enum):
    BACKLOG = "BACKLOG"
    READY = "READY"
    IN_PROGRESS = "IN_PROGRESS"
    BLOCKED = "BLOCKED"
    IN_REVIEW = "IN_REVIEW"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class TaskPriority(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class TaskEngine:
    VALID_TRANSITIONS = {
        TaskStatus.BACKLOG: {TaskStatus.READY, TaskStatus.CANCELLED},
        TaskStatus.READY: {TaskStatus.IN_PROGRESS, TaskStatus.BLOCKED, TaskStatus.CANCELLED},
        TaskStatus.IN_PROGRESS: {TaskStatus.IN_REVIEW, TaskStatus.BLOCKED, TaskStatus.COMPLETED, TaskStatus.CANCELLED},
        TaskStatus.BLOCKED: {TaskStatus.READY, TaskStatus.IN_PROGRESS, TaskStatus.CANCELLED},
        TaskStatus.IN_REVIEW: {TaskStatus.COMPLETED, TaskStatus.IN_PROGRESS, TaskStatus.CANCELLED},
        TaskStatus.COMPLETED: {TaskStatus.IN_PROGRESS}, # allow reopening
        TaskStatus.CANCELLED: {TaskStatus.BACKLOG},     # allow resurrecting
    }

    @staticmethod
    def calculate_score(impact: int, effort: int, confidence: int = 4, urgency: int = 3) -> float:
        eff = max(1, min(5, effort))
        imp = max(1, min(5, impact))
        conf = max(1, min(5, confidence))
        urg = max(1, min(5, urgency))
        return round((imp * conf * urg) / eff, 2)

    @staticmethod
    def derive_priority(score: float, urgency: int = 3) -> TaskPriority:
        if urgency >= 5 or score >= 25.0:
            return TaskPriority.CRITICAL
        elif score >= 15.0:
            return TaskPriority.HIGH
        elif score >= 8.0:
            return TaskPriority.MEDIUM
        return TaskPriority.LOW

    @classmethod
    def validate_transition(cls, current_status: str, target_status: str) -> bool:
        try:
            curr = TaskStatus(current_status.upper())
            target = TaskStatus(target_status.upper())
            if curr == target:
                return True
            return target in cls.VALID_TRANSITIONS.get(curr, set())
        except ValueError:
            return False
