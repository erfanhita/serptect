"""
SerpTect — Conversational Feedback & Decision Tracker
Records user iterations, approved changes, and rejected recommendations to prevent regressions.
"""

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional


@dataclass
class FeedbackEntry:
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    user_feedback: str = ""
    action_taken: str = ""
    affected_artifacts: List[str] = field(default_factory=list)
    decision: str = "REVISED"  # APPROVED | REVISED | REJECTED
    rationale: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class FeedbackTracker:
    """Manages persistent conversational feedback and rejected recommendations per client."""

    def __init__(self, client_slug: str, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.client_slug = client_slug.strip().lower()
        self.feedback_file = (
            self.workspace_root / "tenants" / self.client_slug / "knowledge" / "feedback_log.json"
        )
        self.entries: List[FeedbackEntry] = []
        self.rejected_recommendations: List[Dict[str, str]] = []
        self.load()

    def load(self) -> None:
        """Loads existing feedback history from disk."""
        if self.feedback_file.exists():
            try:
                with open(self.feedback_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        for e in data.get("entries", []):
                            self.entries.append(FeedbackEntry(**e))
                        self.rejected_recommendations = data.get("rejected_recommendations", [])
            except Exception:
                pass

    def save(self) -> None:
        """Atomically saves feedback and rejection logs."""
        self.feedback_file.parent.mkdir(parents=True, exist_ok=True)
        temp_file = self.feedback_file.with_suffix(".tmp")
        payload = {
            "client_slug": self.client_slug,
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "entries": [e.to_dict() for e in self.entries],
            "rejected_recommendations": self.rejected_recommendations
        }
        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        temp_file.replace(self.feedback_file)

    def log(self, entry: FeedbackEntry) -> None:
        """Appends a new feedback event to the client log."""
        self.entries.append(entry)
        self.save()

    def record_rejection(self, recommendation_text: str, reason: str = "") -> None:
        """Records a human-rejected recommendation so it is not repeated."""
        self.rejected_recommendations.append({
            "recommendation": recommendation_text.strip(),
            "reason": reason.strip(),
            "rejected_at": datetime.now(timezone.utc).isoformat()
        })
        self.save()

    def is_rejected(self, recommendation_text: str) -> bool:
        """Checks if a recommendation was previously rejected by the user."""
        target = recommendation_text.strip().lower()
        for r in self.rejected_recommendations:
            if r.get("recommendation", "").lower() in target or target in r.get("recommendation", "").lower():
                return True
        return False

    def get_entries(self) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self.entries]
