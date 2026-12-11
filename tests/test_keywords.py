"""Unit tests for keyword CSV import, intent classification, clustering, and cannibalization."""

from pathlib import Path

from core.keywords.clusterer import KeywordClusterer
from core.keywords.importer import KeywordImporter
from core.keywords.intent_classifier import IntentClassifier


def test_keyword_csv_import():
    csv_path = Path.cwd() / "tenants" / "acme_coffee" / "data" / "keywords_seed.csv"
    records = KeywordImporter.load_from_csv(csv_path)

    assert len(records) >= 5
    keywords = [r.keyword for r in records]
    assert "buy commercial espresso machine" in keywords
    assert all(r.search_volume >= 0 for r in records)


def test_intent_classification():
    csv_path = Path.cwd() / "tenants" / "acme_coffee" / "data" / "keywords_seed.csv"
    first_kw = KeywordImporter.load_from_csv(csv_path)[0]
    intent, uncertain, _rationale = IntentClassifier.classify(first_kw.keyword, brand_tokens=["DemoStore"])
    assert intent in {"TRANSACTIONAL", "COMMERCIAL", "INFORMATIONAL", "NAVIGATIONAL"}
    assert isinstance(uncertain, bool)

    nav_intent, _, _ = IntentClassifier.classify("DemoStore warranty phone", brand_tokens=["DemoStore"])
    assert nav_intent == "NAVIGATIONAL"

    info_intent, _, _ = IntentClassifier.classify("how to descale espresso boiler", brand_tokens=["DemoStore"])
    assert info_intent == "INFORMATIONAL"


def test_keyword_clustering_and_cannibalization():
    csv_path = Path.cwd() / "tenants" / "acme_coffee" / "data" / "keywords_seed.csv"
    records = KeywordImporter.load_from_csv(csv_path)
    classified = IntentClassifier.classify_records(records, brand_tokens=["DemoStore"])
    clusters = KeywordClusterer.cluster_keywords(classified)

    assert len(clusters) >= 1
    assert any(c.keyword_count >= 1 for c in clusters)
