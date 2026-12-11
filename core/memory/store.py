"""
SerpTect — Three-Tier Knowledge Architecture & Store
Implements strict separation between Global, Client, and Experimental Knowledge.
"""

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional


@dataclass
class KnowledgeEntry:
    entry_id: str
    tier: str  # GLOBAL | CLIENT | EXPERIMENTAL
    topic: str
    statement: str
    evidence_source: str
    sample_size: int = 1
    confidence_score: float = 0.5
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    client_slug: Optional[str] = None  # Populated only if CLIENT tier


class KnowledgeStore:
    def __init__(self, workspace_root: Path):
        self.workspace_root = workspace_root
        self.global_dir = workspace_root / "core" / "knowledge" / "global"
        self.experimental_dir = workspace_root / "core" / "knowledge" / "experimental"
        
        self.global_dir.mkdir(parents=True, exist_ok=True)
        self.experimental_dir.mkdir(parents=True, exist_ok=True)

    def get_client_dir(self, client_slug: str) -> Path:
        cdir = self.workspace_root / "tenants" / client_slug / "knowledge"
        cdir.mkdir(parents=True, exist_ok=True)
        return cdir

    def add_entry(self, entry: KnowledgeEntry) -> Path:
        """Saves a knowledge entry to its corresponding tier directory."""
        if entry.tier == "GLOBAL":
            target_file = self.global_dir / f"{entry.entry_id}.json"
        elif entry.tier == "EXPERIMENTAL":
            target_file = self.experimental_dir / f"{entry.entry_id}.json"
        elif entry.tier == "CLIENT":
            if not entry.client_slug:
                raise ValueError("Client knowledge entry requires a valid client_slug.")
            target_file = self.get_client_dir(entry.client_slug) / f"{entry.entry_id}.json"
        else:
            raise ValueError(f"Unrecognized knowledge tier '{entry.tier}'.")

        with open(target_file, "w", encoding="utf-8") as f:
            json.dump(asdict(entry), f, indent=2, ensure_ascii=False)

        return target_file

    def list_entries(self, tier: str, client_slug: Optional[str] = None) -> List[KnowledgeEntry]:
        """Lists entries in specified tier."""
        target_dir = None
        if tier == "GLOBAL":
            target_dir = self.global_dir
        elif tier == "EXPERIMENTAL":
            target_dir = self.experimental_dir
        elif tier == "CLIENT":
            if not client_slug:
                return []
            target_dir = self.get_client_dir(client_slug)
        else:
            return []

        entries = []
        for p in target_dir.glob("*.json"):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    entries.append(KnowledgeEntry(**data))
            except Exception:
                continue
        return entries

