"""
SerpTect — Task Definition & Lifecycle States
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, List, Dict, Any, Optional


class TaskStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


@dataclass
class WorkflowTask:
    task_id: str
    name: str
    handler: Callable[[Dict[str, Any]], Dict[str, Any]]
    dependencies: List[str] = field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    max_retries: int = 1
    current_retry: int = 0
    output: Dict[str, Any] = field(default_factory=dict)
    error_message: Optional[str] = None
    execution_time_sec: float = 0.0
    idempotent: bool = True

