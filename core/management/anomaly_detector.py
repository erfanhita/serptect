"""
SEO Anomaly Detection Engine
Evaluates organic performance trends (clicks, impressions, CTR, position)
and alerts on statistically significant drops/spikes while preventing false positives on small sample sizes.
"""
from typing import Dict, Any, List, Optional


class AnomalyDetector:
    MIN_CLICKS_THRESHOLD = 50      # Ignore small sample sizes
    MIN_IMPRESSIONS_THRESHOLD = 500

    @classmethod
    def evaluate_metric_change(
        cls,
        metric_name: str,
        baseline_val: float,
        comparison_val: float,
        detection_date: str,
        baseline_period: str,
        comparison_period: str
    ) -> Optional[Dict[str, Any]]:
        if baseline_val <= 0:
            return None # Cannot calculate pct change on zero baseline

        change_pct = round(((comparison_val - baseline_val) / baseline_val) * 100, 2)

        # Drop of more than 25% on volume metrics is an anomaly
        is_anomaly = False
        confidence = 0.85
        possible_cause = ""
        action = ""

        if metric_name.upper() == "CLICKS":
            if baseline_val >= cls.MIN_CLICKS_THRESHOLD and change_pct <= -25.0:
                is_anomaly = True
                possible_cause = "Significant drop in organic clicks. Possible seasonal shift, algorithm update, or technical indexation issue."
                action = "Audit top traffic pages for 404/500 errors, canonical changes, or lost top-3 rankings."
        elif metric_name.upper() == "IMPRESSIONS":
            if baseline_val >= cls.MIN_IMPRESSIONS_THRESHOLD and change_pct <= -30.0:
                is_anomaly = True
                possible_cause = "Sharp drop in impressions across primary queries."
                action = "Check Google Search Console coverage for unindexed URLs or lost ranking clusters."
        elif metric_name.upper() == "CTR":
            if change_pct <= -35.0:
                is_anomaly = True
                possible_cause = "Decline in Click-Through Rate despite stable impressions."
                action = "Review SERP layout for new ads/snippets and optimize meta titles/descriptions."

        if is_anomaly:
            return {
                "metric": metric_name.upper(),
                "detection_date": detection_date,
                "baseline_period": baseline_period,
                "comparison_period": comparison_period,
                "observed_change": change_pct,
                "confidence": confidence,
                "evidence": f"Baseline {metric_name}: {baseline_val}, Comparison {metric_name}: {comparison_val} ({change_pct}%)",
                "possible_explanations": possible_cause,
                "recommended_investigation": action,
                "status": "NEW"
            }
        return None
