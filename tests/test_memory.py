"""
SerpTect — Memory & Improvement Loop Unit Tests
"""

import pytest
from pathlib import Path
from core.memory import KnowledgeStore, KnowledgeEntry, KnowledgePromoter, PromotionError


def test_three_tier_knowledge_storage(tmp_path: Path):
    store = KnowledgeStore(workspace_root=tmp_path)

    # 1. Global entry
    g_entry = KnowledgeEntry(
        entry_id="G-001",
        tier="GLOBAL",
        topic="Sitemaps",
        statement="Sitemaps must exclude noindex URLs.",
        evidence_source="Google Search Central Guidelines"
    )
    g_path = store.add_entry(g_entry)
    assert g_path.exists()
    assert "core/knowledge/global" in str(g_path).replace("\\", "/")

    # 2. Client entry
    c_entry = KnowledgeEntry(
        entry_id="C-001",
        tier="CLIENT",
        topic="Brand Strategy",
        statement="Client prioritizes high-margin commercial espresso machines.",
        evidence_source="Client Onboarding Brief",
        client_slug="client_test"
    )
    c_path = store.add_entry(c_entry)
    assert c_path.exists()
    assert "tenants/client_test/knowledge" in str(c_path).replace("\\", "/")

    # 3. Experimental entry
    e_entry = KnowledgeEntry(
        entry_id="E-001",
        tier="EXPERIMENTAL",
        topic="Faceted Navigation",
        statement="Faceted parameter URLs without canonical drop parent ranking by 15%.",
        evidence_source="Crawl observation on 4 ecommerce sites",
        sample_size=4,
        confidence_score=0.85
    )
    e_path = store.add_entry(e_entry)
    assert e_path.exists()
    assert "core/knowledge/experimental" in str(e_path).replace("\\", "/")


def test_knowledge_promotion_success(tmp_path: Path):
    store = KnowledgeStore(workspace_root=tmp_path)

    e_entry = KnowledgeEntry(
        entry_id="EXP-101",
        tier="EXPERIMENTAL",
        topic="Internal Linking",
        statement="Adding breadcrumbs with structured data improves crawl depth by 25%.",
        evidence_source="Cross-site audit",
        sample_size=5,
        confidence_score=0.9
    )
    store.add_entry(e_entry)

    promoted = KnowledgePromoter.promote_to_global(
        store=store,
        experimental_id="EXP-101",
        reviewer_name="Principal SEO Engineer",
        forbidden_client_tokens=["client_test", "client_alpha"]
    )

    assert promoted.tier == "GLOBAL"
    assert promoted.entry_id == "GLOBAL_EXP-101"
    assert "Reviewed by Principal SEO Engineer" in promoted.evidence_source


def test_knowledge_promotion_anonymization_failure(tmp_path: Path):
    store = KnowledgeStore(workspace_root=tmp_path)

    leaky_entry = KnowledgeEntry(
        entry_id="EXP-LEAK",
        tier="EXPERIMENTAL",
        topic="Competitor Analysis",
        statement="Client Alpha outranks competitor coffee-store-example.",
        evidence_source="Observation",
        sample_size=5,
        confidence_score=0.9
    )
    store.add_entry(leaky_entry)

    with pytest.raises(PromotionError) as exc:
        KnowledgePromoter.promote_to_global(
            store=store,
            experimental_id="EXP-LEAK",
            reviewer_name="Auditor",
            forbidden_client_tokens=["client alpha", "coffee-store"]
        )

    assert "Anonymization Violation" in str(exc.value)

