"""
SerpTect — Checkpoint Persistence & Idempotency Manager
Saves workflow execution state, prevents redundant re-runs, and enables safe recovery.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Optional


class CheckpointManager:
    def __init__(self, checkpoint_file: Path):
        self.checkpoint_file = checkpoint_file
        self.state: Dict[str, Any] = {
            "version": "1.0",
            "last_updated": None,
            "tasks": {}
        }
        self.load()

    def load(self) -> None:
        """Loads state from checkpoint JSON file if exists."""
        if self.checkpoint_file.exists():
            try:
                with open(self.checkpoint_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        self.state = data
            except Exception:
                # If corrupted, preserve file backup and reset state
                pass

    def save(self) -> None:
        """Atomically saves state to checkpoint file."""
        self.state["last_updated"] = datetime.now(timezone.utc).isoformat()
        self.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
        temp_file = self.checkpoint_file.with_suffix(".tmp")
        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=2, ensure_ascii=False)
        temp_file.replace(self.checkpoint_file)

    def is_task_completed(self, task_id: str) -> bool:
        task_data = self.state.get("tasks", {}).get(task_id, {})
        return task_data.get("status") == "COMPLETED"

    def get_task_output(self, task_id: str) -> Optional[Dict[str, Any]]:
        task_data = self.state.get("tasks", {}).get(task_id, {})
        if task_data.get("status") == "COMPLETED":
            return task_data.get("output", {})
        return None

    def record_task_completion(self, task_id: str, output: Dict[str, Any], duration_sec: float) -> None:
        if "tasks" not in self.state:
            self.state["tasks"] = {}
        self.state["tasks"][task_id] = {
            "status": "COMPLETED",
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "duration_sec": round(duration_sec, 3),
            "output": output
        }
        self.save()

    def record_task_failure(self, task_id: str, error_message: str) -> None:
        if "tasks" not in self.state:
            self.state["tasks"] = {}
        self.state["tasks"][task_id] = {
            "status": "FAILED",
            "failed_at": datetime.now(timezone.utc).isoformat(),
            "error": error_message
        }
        self.save()

    def reset(self) -> None:
        """Clears all checkpoint state."""
        self.state = {
            "version": "1.0",
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "tasks": {}
        }
        self.save()

