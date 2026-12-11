"""
SerpTect — Search Intent Classifier
Deterministic pattern-based & heuristic search intent categorization for English and Persian.
Includes full support for service-industry transactions (e.g., repair, service, install, dealer).
"""

import re
from typing import Tuple, List
from core.keywords.importer import KeywordRecord

TRANSACTIONAL_MODIFIERS = {
    # Purchase
    "\u062e\u0631\u06cc\u062f", "\u0642\u06cc\u0645\u062a", "\u0633\u0641\u0627\u0631\u0634", "\u0641\u0631\u0648\u0634", "\u0641\u0631\u0648\u0634\u06af\u0627\u0647", "\u062e\u0631\u06cc\u062f \u0622\u0646\u0644\u0627\u06cc\u0646", "\u062e\u0631\u06cc\u062f \u0627\u06cc\u0646\u062a\u0631\u0646\u062a\u06cc",
    "buy", "price", "order", "shop", "purchase", "cheap", "discount",
    # Service / Repair transactional
    "\u062a\u0639\u0645\u06cc\u0631", "\u062a\u0639\u0645\u06cc\u0631\u0627\u062a", "\u062a\u0639\u0645\u06cc\u0631\u06af\u0627\u0647", "\u062a\u0639\u0645\u06cc\u0631\u06a9\u0627\u0631", "\u0633\u0631\u0648\u06cc\u0633", "\u0633\u0631\u0648\u06cc\u0633\u06a9\u0627\u0631", "\u0646\u0635\u0628",
    "\u062a\u0639\u0648\u06cc\u0636", "\u0634\u0627\u0631\u0698 \u06af\u0627\u0632", "\u0644\u0648\u0644\u0647 \u06a9\u0634\u06cc", "\u0627\u0639\u0632\u0627\u0645", "\u0646\u0645\u0627\u06cc\u0646\u062f\u06af\u06cc", "\u062a\u0639\u0645\u06cc\u0631 \u062a\u062e\u0635\u0635\u06cc",
    "repair", "service", "fix", "installation", "maintenance"
}

COMMERCIAL_MODIFIERS = {
    "\u0628\u0647\u062a\u0631\u06cc\u0646", "\u0645\u0642\u0627\u06cc\u0633\u0647", "\u0628\u0631\u0631\u0633\u06cc", "\u0627\u0631\u0632\u0627\u0646", "\u0627\u0631\u0632\u0627\u0646\u062a\u0631\u06cc\u0646", "\u0627\u0631\u0632\u0627\u0646\u200c\u062a\u0631\u06cc\u0646", "\u0627\u0646\u0648\u0627\u0639", "\u0645\u0627\u0631\u06a9",
    "\u0628\u0631\u0646\u062f", "\u0645\u0634\u062e\u0635\u0627\u062a", "\u062a\u0633\u062a", "\u0646\u0642\u062f \u0648 \u0628\u0631\u0631\u0633\u06cc", "review", "best", "top", "vs", "compare"
}

INFORMATIONAL_MODIFIERS = {
    "\u0686\u06cc\u0633\u062a", "\u0686\u06af\u0648\u0646\u0647", "\u0631\u0627\u0647\u0646\u0645\u0627", "\u0622\u0645\u0648\u0632\u0634", "\u0646\u062d\u0648\u0647", "\u0639\u0644\u062a", "\u0637\u0631\u0632 \u06a9\u0627\u0631", "\u0637\u0631\u06cc\u0642\u0647", "\u0686\u0631\u0627",
    "\u0637\u0631\u0632 \u062a\u0647\u06cc\u0647", "\u0645\u0639\u0627\u06cc\u0628", "\u0645\u0632\u0627\u06cc\u0627", "\u0645\u0639\u0631\u0641\u06cc", "\u0627\u0631\u0648\u0631", "\u06a9\u062f \u062e\u0637\u0627", "\u062f\u0641\u062a\u0631\u0686\u0647", "\u0639\u0644\u0627\u0626\u0645", "\u0639\u06cc\u0628 \u06cc\u0627\u0628\u06cc",
    "what", "how", "guide", "tutorial", "why", "tips", "error"
}

NAVIGATIONAL_MODIFIERS = {
    "\u0648\u0631\u0648\u062f", "\u0644\u0627\u06af\u06cc\u0646", "\u062b\u0628\u062a \u0646\u0627\u0645", "\u067e\u0646\u0644", "\u067e\u0648\u0631\u062a\u0627\u0644", "\u062a\u0645\u0627\u0633", "\u0633\u0627\u06cc\u062a", "\u0622\u062f\u0631\u0633", "\u0634\u0645\u0627\u0631\u0647 \u062a\u0644\u0641\u0646",
    "login", "sign in", "portal", "contact", "support", "official"
}


class IntentClassifier:
    """Classifies keyword query intent deterministically."""

    @classmethod
    def classify(cls, keyword: str, brand_tokens: List[str] = None) -> Tuple[str, bool, str]:
        """
        Returns: (intent, is_uncertain, rationale)
        """
        kw_clean = keyword.strip().lower()
        tokens = set(re.findall(r"[\w\u0600-\u06FF]+", kw_clean))

        # 1. Navigational Check
        if brand_tokens:
            for b in brand_tokens:
                b_clean = b.strip().lower()
                if b_clean and (b_clean in kw_clean or b_clean in tokens):
                    return "NAVIGATIONAL", False, f"Matches brand entity '{b}'."

        for mod in NAVIGATIONAL_MODIFIERS:
            if mod in tokens or mod in kw_clean:
                return "NAVIGATIONAL", False, f"Matches navigational modifier '{mod}'."

        # 2. Informational Guide Check (Higher precedence for educational/guide phrases)
        for mod in INFORMATIONAL_MODIFIERS:
            if mod in tokens or mod in kw_clean:
                return "INFORMATIONAL", False, f"Matches question/guide modifier '{mod}'."

        # 3. Transactional Check (Direct purchase or service request intent)
        for mod in TRANSACTIONAL_MODIFIERS:
            if mod in tokens or f" {mod} " in f" {kw_clean} " or kw_clean.startswith(mod + " ") or kw_clean.endswith(" " + mod):
                return "TRANSACTIONAL", False, f"Matches direct transactional token '{mod}'."

        # 4. Commercial Investigation Check
        for mod in COMMERCIAL_MODIFIERS:
            if mod in tokens or f" {mod} " in f" {kw_clean} ":
                return "COMMERCIAL", False, f"Matches commercial comparison/review token '{mod}'."

        # 5. Default Fallback
        # Short head terms (1-2 tokens) without modifiers default to Commercial with uncertainty flag
        if len(tokens) <= 2:
            return "COMMERCIAL", True, "Short product/head term without modifier; potential mixed intent."

        return "INFORMATIONAL", True, "Broad search query without explicit purchase modifier."

    @classmethod
    def classify_records(cls, records: List[KeywordRecord], brand_tokens: List[str] = None) -> List[KeywordRecord]:
        for rec in records:
            intent, uncertain, rationale = cls.classify(rec.keyword, brand_tokens)
            rec.intent = intent
            rec.uncertainty_flag = uncertain
            rec.notes = rationale
        return records
