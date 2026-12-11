"""
SerpTect — Quality Stop Gate
Blocks pipeline execution and final export if QA standards are breached.
"""

from typing import List, Dict, Any, Optional
from core.qa.validator import QAValidator, QAResult


class QualityGateBlockedException(Exception):
    """Raised when deliverables fail quality assurance gate."""
    pass


class QualityStopGate:
    """Enforces non-negotiable pre-delivery quality checks."""

    @classmethod
    def audit_and_enforce(
        cls,
        findings: List[Dict[str, Any]],
        keywords: List[Any],
        crawl_results: Optional[List[Any]] = None
    ) -> Dict[str, Any]:
        findings_qa = QAValidator.validate_findings(findings)
        keywords_qa = QAValidator.validate_keywords(keywords)

        contradictions = []
        if crawl_results:
            contradictions = QAValidator.detect_contradictions(findings, crawl_results)

        all_errors = findings_qa.errors + keywords_qa.errors + contradictions
        all_warnings = findings_qa.warnings + keywords_qa.warnings

        if all_errors:
            error_details = "\n".join(f"- {e}" for e in all_errors)
            raise QualityGateBlockedException(
                f"Quality Stop Gate Blocked Deliverable Generation:\n{error_details}"
            )

        return {
            "qa_status": "PASSED",
            "findings_checked": findings_qa.total_checks,
            "keywords_checked": keywords_qa.total_checks,
            "contradictions_found": 0,
            "warnings_count": len(all_warnings),
            "warnings": all_warnings
        }

