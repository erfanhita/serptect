"""
SerpTect — Task Execution Profiles & Request Router
Categorizes agent requests into latency budgets and execution constraints:
- QUICK: Status, health, single metric lookup (< 200ms)
- STANDARD: Single workflow stage, single URL audit, cluster generation (< 2s)
- DEEP: Full multi-stage DAG run, live CDP extraction, comprehensive crawl (> 2s)
"""

from enum import Enum
from typing import Dict, Any, List
import re


class ExecutionProfile(str, Enum):
    QUICK = "QUICK"
    STANDARD = "STANDARD"
    DEEP = "DEEP"


# Classification patterns (English & Persian Unicode escapes for multilingual queries)
QUICK_PATTERNS = [
    r"\b(status|health|ping|info|version|state|quota)\b",
    r"\u0648\u0636\u0639\u06cc\u062a|\u0633\u0644\u0627\u0645\u062a|\u067e\u0631\u0648\u0698\u0647\u200c\u0647\u0627|\u0633\u0647\u0645\u06cc\u0647|\u0646\u0633\u062e\u0647|\u062e\u0644\u0627\u0635\u0647|\u0633\u0631\u06cc\u0639",
    r"^(hi|hello|\u0633\u0644\u0627\u0645|\u062f\u0631\u0648\u062f)$",
]

DEEP_PATTERNS = [
    r"\b(full\s*audit|deep|end-to-end|dag|crawl\s*all|pipeline|all\s*stages)\b",
    r"\u062a\u062d\u0642\u06cc\u0642 \u062c\u0627\u0645\u0639|\u06a9\u0631\u0627\u0644 \u06a9\u0627\u0645\u0644|\u0627\u062c\u0631\u0627\u06cc \u06a9\u0627\u0645\u0644|\u067e\u0627\u06cc\u067e\u200c\u0644\u0627\u06cc\u0646 \u06a9\u0627\u0645\u0644|\u0647\u0645\u0647 \u0645\u0631\u0627\u062d\u0644|\u0639\u0645\u06cc\u0642",
]


def classify_request_profile(user_input: str) -> ExecutionProfile:
    """
    Deterministically classifies user prompt or action into an ExecutionProfile.
    Defaults to STANDARD if ambiguous.
    """
    text = (user_input or "").strip().lower()
    if not text:
        return ExecutionProfile.QUICK

    # Check QUICK first
    for pattern in QUICK_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            # Ensure it's not actually deep
            if not any(re.search(dp, text, re.IGNORECASE) for dp in DEEP_PATTERNS):
                return ExecutionProfile.QUICK

    # Check DEEP
    for pattern in DEEP_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return ExecutionProfile.DEEP

    return ExecutionProfile.STANDARD


def get_profile_constraints(profile: ExecutionProfile) -> Dict[str, Any]:
    """Returns constraints and budgets associated with an execution profile."""
    if profile == ExecutionProfile.QUICK:
        return {
            "profile": ExecutionProfile.QUICK,
            "max_tool_calls": 1,
            "allowed_latency_ms": 250,
            "context_budget_tokens": 1500,
            "allow_network_crawl": False,
            "allow_browser_cdp": False,
            "allow_llm_chaining": False,
        }
    elif profile == ExecutionProfile.STANDARD:
        return {
            "profile": ExecutionProfile.STANDARD,
            "max_tool_calls": 3,
            "allowed_latency_ms": 2500,
            "context_budget_tokens": 6000,
            "allow_network_crawl": True,
            "allow_browser_cdp": False,
            "allow_llm_chaining": True,
        }
    else:  # DEEP
        return {
            "profile": ExecutionProfile.DEEP,
            "max_tool_calls": 15,
            "allowed_latency_ms": 30000,
            "context_budget_tokens": 20000,
            "allow_network_crawl": True,
            "allow_browser_cdp": True,
            "allow_llm_chaining": True,
        }
