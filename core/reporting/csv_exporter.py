"""
SerpTect — CSV Deliverable Exporter
Exports technical findings and keyword clusters to machine-readable CSV files.
"""

import csv
from pathlib import Path
from typing import List, Dict, Any
from core.keywords.clusterer import KeywordCluster


class CSVExporter:
    @staticmethod
    def export_findings(findings: List[Dict[str, Any]], output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fieldnames = [
            "finding_id", "category", "severity", "url", "status_code",
            "issue_summary", "data_provenance", "source", "remediation_recommendation"
        ]
        with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for finding in findings:
                row = {k: finding.get(k, "") for k in fieldnames}
                writer.writerow(row)
        return output_path

    @staticmethod
    def export_clusters(clusters: List[KeywordCluster], output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fieldnames = [
            "cluster_id", "cluster_name", "primary_intent", "total_volume",
            "avg_cpc", "keyword_count", "cannibalization_warnings"
        ]
        with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for c in clusters:
                writer.writerow({
                    "cluster_id": c.cluster_id,
                    "cluster_name": c.cluster_name,
                    "primary_intent": c.primary_intent,
                    "total_volume": c.total_volume,
                    "avg_cpc": c.avg_cpc,
                    "keyword_count": c.keyword_count,
                    "cannibalization_warnings": " | ".join(c.cannibalization_warnings)
                })
        return output_path

