"""
SerpTect — Continuous Improvement Knowledge Promotion Workflow
Promotes verified, anonymized experimental observations into Global Knowledge.
"""

from typing import Tuple, List
from core.memory.store import KnowledgeStore, KnowledgeEntry


class PromotionError(Exception):
    """Raised when an experimental entry fails promotion requirements."""
    pass


class KnowledgePromoter:
    MIN_CONFIDENCE = 0.8
    MIN_SAMPLE_SIZE = 3

    @classmethod
    def validate_for_promotion(cls, entry: KnowledgeEntry, forbidden_client_tokens: List[str] = None) -> None:
        """Enforces quality and anonymization criteria before global promotion."""
        if entry.confidence_score < cls.MIN_CONFIDENCE:
            raise PromotionError(
                f"Confidence score {entry.confidence_score} is below promotion threshold {cls.MIN_CONFIDENCE}."
            )

        if entry.sample_size < cls.MIN_SAMPLE_SIZE:
            raise PromotionError(
                f"Sample size {entry.sample_size} is below required threshold {cls.MIN_SAMPLE_SIZE}."
            )

        # Anonymization check
        if forbidden_client_tokens:
            statement_lower = entry.statement.lower()
            for token in forbidden_client_tokens:
                if token and len(token) > 2 and token.lower() in statement_lower:
                    raise PromotionError(
                        f"Anonymization Violation: Statement contains proprietary client token '{token}'."
                    )

    @classmethod
    def promote_to_global(
        cls,
        store: KnowledgeStore,
        experimental_id: str,
        reviewer_name: str,
        forbidden_client_tokens: List[str] = None
    ) -> KnowledgeEntry:
        """Promotes an experimental observation to the Global tier."""
        entries = store.list_entries(tier="EXPERIMENTAL")
        target_entry = next((e for e in entries if e.entry_id == experimental_id), None)
        if not target_entry:
            raise PromotionError(f"Experimental entry '{experimental_id}' not found.")

        # Validate
        cls.validate_for_promotion(target_entry, forbidden_client_tokens)

        # Create global versioned entry
        global_entry = KnowledgeEntry(
            entry_id=f"GLOBAL_{target_entry.entry_id}",
            tier="GLOBAL",
            topic=target_entry.topic,
            statement=target_entry.statement,
            evidence_source=f"{target_entry.evidence_source} (Reviewed by {reviewer_name})",
            sample_size=target_entry.sample_size,
            confidence_score=target_entry.confidence_score,
            client_slug=None
        )

        store.add_entry(global_entry)
        return global_entry

