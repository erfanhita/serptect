"""
SerpTect — Deterministic Workflow Runner
Executes task DAGs with topological ordering, checkpoint resumption, retries, and error boundaries.
"""

import time
from typing import Dict, Any, Optional
from core.engine.graph import TaskGraph
from core.engine.task import WorkflowTask, TaskStatus
from core.engine.checkpoint import CheckpointManager


class WorkflowExecutionError(Exception):
    """Raised when a critical workflow task fails and cannot recover."""
    pass


class WorkflowRunner:
    def __init__(self, graph: TaskGraph, checkpoint_mgr: CheckpointManager, force_rerun: bool = False):
        self.graph = graph
        self.checkpoint_mgr = checkpoint_mgr
        self.force_rerun = force_rerun
        self.context: Dict[str, Any] = {}

    def run(self) -> Dict[str, Any]:
        """
        Executes all tasks in topological order.
        Returns full execution summary and context.
        """
        ordered_tasks = self.graph.topological_sort()
        summary = {
            "total_tasks": len(ordered_tasks),
            "executed": 0,
            "resumed_from_checkpoint": 0,
            "failed": 0,
            "task_results": {}
        }

        for task in ordered_tasks:
            # 1. Check idempotency / checkpoint resume
            if not self.force_rerun and self.checkpoint_mgr.is_task_completed(task.task_id):
                cached_output = self.checkpoint_mgr.get_task_output(task.task_id) or {}
                task.status = TaskStatus.COMPLETED
                task.output = cached_output
                self.context[task.task_id] = cached_output
                summary["resumed_from_checkpoint"] += 1
                summary["task_results"][task.task_id] = {
                    "status": "COMPLETED (CACHED)",
                    "output_keys": list(cached_output.keys())
                }
                continue

            # 2. Prepare task input from context and dependencies
            task_input = {
                "task_id": task.task_id,
                "context": self.context
            }

            # 3. Execute with retry policy
            task.status = TaskStatus.RUNNING
            success = False
            last_err = None
            start_t = time.time()

            for attempt in range(task.max_retries + 1):
                try:
                    task.current_retry = attempt
                    output = task.handler(task_input)
                    if not isinstance(output, dict):
                        output = {"result": output}

                    duration = time.time() - start_t
                    task.status = TaskStatus.COMPLETED
                    task.output = output
                    task.execution_time_sec = duration

                    # Persist completion
                    self.checkpoint_mgr.record_task_completion(task.task_id, output, duration)
                    self.context[task.task_id] = output

                    summary["executed"] += 1
                    summary["task_results"][task.task_id] = {
                        "status": "COMPLETED",
                        "duration_sec": round(duration, 3),
                        "output_keys": list(output.keys())
                    }
                    success = True
                    break

                except Exception as exc:
                    last_err = exc
                    if attempt < task.max_retries:
                        time.sleep(0.1 * (attempt + 1))  # Backoff
                    continue

            if not success:
                duration = time.time() - start_t
                task.status = TaskStatus.FAILED
                task.error_message = str(last_err)
                task.execution_time_sec = duration

                self.checkpoint_mgr.record_task_failure(task.task_id, str(last_err))
                summary["failed"] += 1
                summary["task_results"][task.task_id] = {
                    "status": "FAILED",
                    "error": str(last_err)
                }
                raise WorkflowExecutionError(
                    f"Workflow halted: Task '{task.task_id}' failed after {task.max_retries + 1} attempts. Error: {last_err}"
                )

        return summary

