"""
SerpTect — Phase 5 DAG Engine, PageRank & Page Architecture Tests
Verifies parallel wave execution, NetworkX internal PageRank calculation,
and canonical PageArchitectureAdapter integration with tenant DB and tasks.
"""

import pytest
from pathlib import Path
from core.crawler.pagerank import InternalPageRankAnalyzer
from core.engine.dag_engine import WorkflowDAG, DAGNode, NodeState
from core.engine.graph import TaskGraph
from core.engine.task import WorkflowTask
from core.keywords.page_architecture_adapter import PageArchitectureAdapter
from core.providers.provenance import DataProvenance


def test_internal_pagerank_analyzer():
    """Verifies internal link directed graph, PageRank distribution, and orphan detection."""
    crawl_data = [
        {
            "url": "https://alborzcamp.example.com/",
            "internal_links": [
                "https://alborzcamp.example.com/tents",
                "https://alborzcamp.example.com/backpacks",
            ]
        },
        {
            "url": "https://alborzcamp.example.com/tents",
            "internal_links": [
                "https://alborzcamp.example.com/",
                "https://alborzcamp.example.com/tents/camping",
            ]
        },
        {
            "url": "https://alborzcamp.example.com/backpacks",
            "internal_links": [
                "https://alborzcamp.example.com/",
            ]
        },
        {
            "url": "https://alborzcamp.example.com/tents/camping",
            "internal_links": [
                "https://alborzcamp.example.com/tents",
            ]
        },
        {
            # Orphan page: not linked from any crawled page
            "url": "https://alborzcamp.example.com/old-discontinued",
            "internal_links": []
        }
    ]

    res = InternalPageRankAnalyzer.calculate_pagerank(crawl_data)

    assert res["total_pages"] == 5
    assert res["total_internal_links"] == 6
    assert res["data_provenance"] == DataProvenance.FIELD_OBSERVED.value

    # Homepage has highest in-flow
    dist = res["pagerank_distribution"]
    assert "https://alborzcamp.example.com" in dist
    assert dist["https://alborzcamp.example.com"] > dist["https://alborzcamp.example.com/tents/camping"]

    # Orphan page identified
    assert "https://alborzcamp.example.com/old-discontinued" in res["orphan_pages"]
    assert len(res["top_hubs"]) >= 3


def test_dag_parallel_wave_execution():
    """Verifies that WorkflowDAG groups nodes into levels and executes parallel waves."""
    call_log = []

    def make_handler(name):
        def h(inp):
            call_log.append(name)
            return {"task": name, "status": "done"}
        return h

    dag = WorkflowDAG(run_id="wave_run_01", client_slug="demo_client")
    dag.add_node(DAGNode(node_id="L0", name="Init", handler=make_handler("L0"), dependencies=[]))
    dag.add_node(DAGNode(node_id="L1_A", name="Audit A", handler=make_handler("L1_A"), dependencies=["L0"]))
    dag.add_node(DAGNode(node_id="L1_B", name="Audit B", handler=make_handler("L1_B"), dependencies=["L0"]))
    dag.add_node(DAGNode(node_id="L2", name="Final", handler=make_handler("L2"), dependencies=["L1_A", "L1_B"]))

    levels = dag.compute_topological_levels()
    assert len(levels) == 3
    assert levels[0] == ["L0"]
    assert set(levels[1]) == {"L1_A", "L1_B"}
    assert levels[2] == ["L2"]

    exec_res = dag.execute_parallel(max_workers=2)
    assert exec_res["status"] == "SUCCESS"
    assert exec_res["executed_count"] == 4
    assert call_log[0] == "L0"
    assert set(call_log[1:3]) == {"L1_A", "L1_B"}
    assert call_log[3] == "L2"


def test_page_architecture_adapter_pipeline(tmp_path):
    """Verifies PageArchitectureAdapter invokes canonical rules and syncs to tenant DB."""
    adapter = PageArchitectureAdapter(workspace_root=tmp_path)
    client_slug = "demo_runner_test"
    domain = "https://demo-runner.example.com"

    keywords = [
        {"keyword": "کفش رانینگ مردانه", "search_intent": "TRANSACTIONAL", "data_provenance": "FIELD_OBSERVED"},
        {"keyword": "کفش رانینگ نایک", "search_intent": "TRANSACTIONAL", "data_provenance": "FIELD_OBSERVED"},
        {"keyword": "راهنمای خرید کفش رانینگ", "search_intent": "INFORMATIONAL", "data_provenance": "FIELD_OBSERVED"},
    ]

    existing_pages = [
        {"url": "https://demo-runner.example.com/", "title": "Demo Runner Store", "status_code": 200}
    ]

    res = adapter.run_architecture_pipeline(
        client_slug=client_slug,
        domain=domain,
        keywords=keywords,
        existing_pages=existing_pages,
        sync_to_db=True,
        create_tasks=True
    )

    assert res["status"] == "SUCCESS"
    assert res["total_pages_planned"] >= 3
    assert Path(res["csv_path"]).exists()

    # Verify 21-field CSV format
    import csv
    with open(res["csv_path"], "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        assert "Page ID" in fields
        assert "Primary Keyword" in fields
        assert "Proposed URL" in fields
        assert "Page Action" in fields
        assert "SERP Evidence" in fields
        assert len(fields) == 21

    # Verify DB sync and task creation
    assert res["synced_db_mappings"] >= 3
    assert res["created_tasks_count"] >= 1
