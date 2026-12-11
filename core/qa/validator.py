"""
SerpTect — QA Validator & Contradiction Detector
Verifies schema compliance, provenance tags, and detects logical contradictions.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Any, Optional

from core.qa.provenance import ProvenanceEnforcer


@dataclass
class QAResult:
    is_valid: bool
    total_checks: int
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class QAValidator:
    """Performs pre-delivery audit on technical findings, keywords, and file outputs."""

    @classmethod
    def validate_findings(cls, findings: List[Dict[str, Any]]) -> QAResult:
        errors = []
        warnings = []
        checks = 0

        seen_ids = set()
        for idx, f in enumerate(findings):
            checks += 1
            f_id = f.get("finding_id", f"INDEX_{idx}")
            if f_id in seen_ids:
                errors.append(f"Duplicate finding_id '{f_id}'.")
            seen_ids.add(f_id)

            # Check mandatory fields
            for req in ["category", "severity", "issue_summary", "source"]:
                if req not in f or not f[req]:
                    errors.append(f"Finding '{f_id}' missing required field '{req}'.")

            # Check provenance
            prov_errors = ProvenanceEnforcer.validate_record_provenance(f, f"Finding '{f_id}'")
            errors.extend(prov_errors)

            # Check severity level
            if f.get("severity") not in {"CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"}:
                errors.append(f"Finding '{f_id}' has unrecognized severity '{f.get('severity')}'.")

        return QAResult(is_valid=(len(errors) == 0), total_checks=checks, errors=errors, warnings=warnings)

    @classmethod
    def validate_keywords(cls, keyword_records: List[Any]) -> QAResult:
        errors = []
        warnings = []
        checks = 0

        for idx, k in enumerate(keyword_records):
            checks += 1
            kw_name = getattr(k, "keyword", None) or (k.get("keyword") if isinstance(k, dict) else f"KW_{idx}")
            vol = getattr(k, "search_volume", None) if hasattr(k, "search_volume") else k.get("search_volume")
            intent = getattr(k, "intent", None) if hasattr(k, "intent") else k.get("intent")
            prov = getattr(k, "data_provenance", None) if hasattr(k, "data_provenance") else k.get("data_provenance")

            if not kw_name:
                errors.append(f"Keyword at index {idx} has empty keyword string.")

            if vol is None or vol < 0:
                errors.append(f"Keyword '{kw_name}' has invalid search volume '{vol}'.")

            if not intent or intent == "UNKNOWN":
                warnings.append(f"Keyword '{kw_name}' has UNKNOWN search intent.")

            dict_form = {"data_provenance": prov}
            prov_errs = ProvenanceEnforcer.validate_record_provenance(dict_form, f"Keyword '{kw_name}'")
            errors.extend(prov_errs)

        return QAResult(is_valid=(len(errors) == 0), total_checks=checks, errors=errors, warnings=warnings)

    @classmethod
    def detect_contradictions(cls, findings: List[Dict[str, Any]], crawl_results: List[Any]) -> List[str]:
        """Detects contradictions between crawl results and technical findings."""
        contradictions = []

        url_statuses = {}
        for cr in crawl_results:
            url = getattr(cr, "url", None) or cr.get("url")
            status = getattr(cr, "status_code", None) or cr.get("status_code")
            if url:
                url_statuses[url] = status

        for f in findings:
            url = f.get("url")
            if not url or url not in url_statuses:
                continue

            actual_status = url_statuses[url]
            issue = f.get("issue_summary", "").lower()

            # Contradiction: flagged as 404, but crawl returned 200
            if "404" in issue and actual_status == 200:
                contradictions.append(
                    f"Contradiction detected for '{url}': Finding claims HTTP 404, but crawl status is 200 OK."
                )

        return contradictions

