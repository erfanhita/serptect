"""
SerpTect — Workflow Engine & DAG Unit Tests
"""

import pytest
from pathlib import Path
from core.engine import (
    TaskGraph,
    WorkflowTask,
    GraphCycleError,
    MissingDependencyError,
    CheckpointManager,
    WorkflowRunner,
    WorkflowExecutionError,
)


def test_topological_sort_correct_order():
    graph = TaskGraph()
    graph.add_task(WorkflowTask(task_id="T3", name="Report", handler=lambda x: {}, dependencies=["T2"]))
    graph.add_task(WorkflowTask(task_id="T1", name="Intake", handler=lambda x: {}, dependencies=[]))
    graph.add_task(WorkflowTask(task_id="T2", name="Crawl", handler=lambda x: {}, dependencies=["T1"]))

    ordered = graph.topological_sort()
    order_ids = [t.task_id for t in ordered]
    assert order_ids == ["T1", "T2", "T3"]


def test_cycle_detection_raises_error():
    graph = TaskGraph()
    graph.add_task(WorkflowTask(task_id="A", name="A", handler=lambda x: {}, dependencies=["B"]))
    graph.add_task(WorkflowTask(task_id="B", name="B", handler=lambda x: {}, dependencies=["A"]))

    with pytest.raises(GraphCycleError):
        graph.topological_sort()


def test_missing_dependency_raises_error():
    graph = TaskGraph()
    graph.add_task(WorkflowTask(task_id="A", name="A", handler=lambda x: {}, dependencies=["NON_EXISTENT"]))

    with pytest.raises(MissingDependencyError):
        graph.topological_sort()


def test_checkpoint_idempotency_and_resume(tmp_path: Path):
    checkpoint_file = tmp_path / "test_cp.json"
    cp_mgr = CheckpointManager(checkpoint_file)

    call_count = {"T1": 0, "T2": 0}

    def h1(inp):
        call_count["T1"] += 1
        return {"data": "step1"}

    def h2(inp):
        call_count["T2"] += 1
        return {"data": "step2"}

    graph = TaskGraph()
    graph.add_task(WorkflowTask(task_id="T1", name="Task 1", handler=h1, dependencies=[]))
    graph.add_task(WorkflowTask(task_id="T2", name="Task 2", handler=h2, dependencies=["T1"]))

    # First run
    runner1 = WorkflowRunner(graph, cp_mgr)
    summary1 = runner1.run()
    assert summary1["executed"] == 2
    assert summary1["resumed_from_checkpoint"] == 0
    assert call_count["T1"] == 1
    assert call_count["T2"] == 1

    # Second run without force_rerun (must resume and skip execution)
    graph2 = TaskGraph()
    graph2.add_task(WorkflowTask(task_id="T1", name="Task 1", handler=h1, dependencies=[]))
    graph2.add_task(WorkflowTask(task_id="T2", name="Task 2", handler=h2, dependencies=["T1"]))

    runner2 = WorkflowRunner(graph2, cp_mgr)
    summary2 = runner2.run()
    assert summary2["executed"] == 0
    assert summary2["resumed_from_checkpoint"] == 2
    assert call_count["T1"] == 1  # Not executed again!
    assert call_count["T2"] == 1


def test_retry_on_transient_failure(tmp_path: Path):
    checkpoint_file = tmp_path / "test_cp_retry.json"
    cp_mgr = CheckpointManager(checkpoint_file)

    attempts = 0

    def flaky_handler(inp):
        nonlocal attempts
        attempts += 1
        if attempts < 2:
            raise ValueError("Temporary connection timeout")
        return {"status": "recovered"}

    graph = TaskGraph()
    graph.add_task(WorkflowTask(
        task_id="FLAKY",
        name="Flaky Task",
        handler=flaky_handler,
        dependencies=[],
        max_retries=2
    ))

    runner = WorkflowRunner(graph, cp_mgr)
    summary = runner.run()
    assert summary["executed"] == 1
    assert attempts == 2

