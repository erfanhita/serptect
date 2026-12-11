"""
Provider Quota & Response Cache Use Cases
"""

import hashlib
from pathlib import Path
from typing import Dict, Any, Optional
from core.db.repository import QuotaRepository, CacheRepository


class QuotaUseCases:
    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.quota_repo = QuotaRepository(workspace_root=self.workspace_root)
        self.cache_repo = CacheRepository(workspace_root=self.workspace_root)

    def get_provider_status(self, provider: str) -> Dict[str, Any]:
        status = self.quota_repo.get_status(provider)
        return {
            "status": "SUCCESS",
            "provider": provider,
            "daily_limit": status.get("daily_limit", 20),
            "current_usage": status.get("current_usage", 0),
            "remaining": max(0, status.get("daily_limit", 20) - status.get("current_usage", 0)),
            "reset_at": status.get("reset_at", "")
        }

    def get_provider_quota(self) -> Dict[str, Any]:
        providers = ["semrush", "kwfinder", "keywordtool", "motionarray"]
        results = {}
        for p in providers:
            results[p] = self.get_provider_status(p)
        return {
            "status": "SUCCESS",
            "quotas": results
        }

    def get_cached_research(self, provider: str, query: str, target_market: str = "IR") -> Optional[Dict[str, Any]]:
        norm_key = f"{provider.lower()}:{query.strip().lower()}:{target_market.upper()}"
        cache_key = hashlib.sha256(norm_key.encode("utf-8")).hexdigest()
        data = self.cache_repo.get(cache_key)
        if data:
            return {"status": "CACHE_HIT", "cache_key": cache_key, "data": data}
        return {"status": "CACHE_MISS", "cache_key": cache_key, "data": None}
