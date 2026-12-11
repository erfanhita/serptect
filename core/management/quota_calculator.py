"""
Global Shared SEO Quota Calculator
Calculates system-wide shared tool balances, usage by client, near-limit warnings,
and tracks unverified/unknown states.
"""
from typing import Dict, Any, List


class QuotaCalculator:
    NEAR_LIMIT_THRESHOLD_PCT = 80.0

    @classmethod
    def evaluate_global_quotas(
        cls,
        limits_data: List[Dict[str, Any]],
        ledger_usage_by_tenant: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        overview = {}
        alerts = []

        for row in limits_data:
            prov = row["provider"]
            limit = row["daily_limit"]
            usage = row["current_usage"]
            remaining = max(0, limit - usage)
            utilization_pct = round((usage / max(1, limit)) * 100, 1)

            is_near_limit = utilization_pct >= cls.NEAR_LIMIT_THRESHOLD_PCT
            if is_near_limit:
                alerts.append(f"Provider '{prov}' has reached {utilization_pct}% of daily limit ({usage}/{limit}).")

            overview[prov] = {
                "daily_limit": limit,
                "current_usage": usage,
                "remaining_balance": remaining,
                "utilization_pct": utilization_pct,
                "is_near_limit": is_near_limit,
                "reset_at": row.get("reset_at", "")
            }

        return {
            "status": "SUCCESS",
            "global_providers": overview,
            "near_limit_alerts": alerts,
            "usage_by_tenant": ledger_usage_by_tenant
        }
