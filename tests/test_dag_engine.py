# -*- coding: utf-8 -*-
import sys
import pytest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.engine.dag_engine import WorkflowDAG, DAGNode, NodeState

def dummy_handler(node_input):
    return {'result': 'ok_' + str(node_input.get('client_slug'))}

def test_dag_execution_order_and_completion():
    dag = WorkflowDAG(run_id='test_run_01', client_slug='acme_coffee')
    dag.add_node(DAGNode(node_id='WF-01', name='Onboarding', handler=dummy_handler, dependencies=[]))
    dag.add_node(DAGNode(node_id='WF-04', name='Technical Audit', handler=dummy_handler, dependencies=['WF-01']))
    dag.add_node(DAGNode(node_id='WF-08', name='Keyword Research', handler=dummy_handler, dependencies=['WF-01']))
    dag.add_node(DAGNode(node_id='WF-09', name='Clustering', handler=dummy_handler, dependencies=['WF-08']))
    dag.add_node(DAGNode(node_id='WF-12', name='Content Strategy', handler=dummy_handler, dependencies=['WF-09']))
    dag.add_node(DAGNode(node_id='WF-18', name='Reporting', handler=dummy_handler, dependencies=['WF-04', 'WF-12']))

    res = dag.execute()
    assert res['status'] == 'SUCCESS'
    assert res['executed_count'] == 6
    assert dag.nodes['WF-18'].state == NodeState.COMPLETED

def test_dag_selective_stale_marking():
    dag = WorkflowDAG(run_id='test_run_02', client_slug='acme_coffee')
    dag.add_node(DAGNode(node_id='WF-01', name='Onboarding', handler=dummy_handler, dependencies=[]))
    dag.add_node(DAGNode(node_id='WF-04', name='Technical Audit', handler=dummy_handler, dependencies=['WF-01']))
    dag.add_node(DAGNode(node_id='WF-08', name='Keyword Research', handler=dummy_handler, dependencies=['WF-01']))
    dag.add_node(DAGNode(node_id='WF-09', name='Clustering', handler=dummy_handler, dependencies=['WF-08']))
    dag.add_node(DAGNode(node_id='WF-18', name='Reporting', handler=dummy_handler, dependencies=['WF-04', 'WF-09']))

    # First run completes everything
    dag.execute()
    assert all(n.state == NodeState.COMPLETED for n in dag.nodes.values())

    # User requests deepening keyword research: mark downstream of WF-08 as STALE
    stale_set = dag.mark_stale_downstream('WF-08')
    assert 'WF-08' in stale_set
    assert 'WF-09' in stale_set
    assert 'WF-18' in stale_set
    # Crucial invariant: WF-04 (Technical Audit) must NOT be stale!
    assert 'WF-04' not in stale_set
    assert dag.nodes['WF-04'].state == NodeState.COMPLETED

    # Execute again: WF-04 is skipped from checkpoint, WF-08/WF-09/WF-18 re-execute!
    rerun_res = dag.execute()
    assert rerun_res['status'] == 'SUCCESS'
    assert rerun_res['skipped_count'] >= 1  # WF-04 skipped!



def test_dag_topological_levels_and_parallel_execution():
    """Verifies wave grouping and multi-threaded parallel execution."""
    dag = WorkflowDAG(run_id='test_run_parallel', client_slug='acme_coffee')
    dag.add_node(DAGNode(node_id='WF-01', name='Onboarding', handler=dummy_handler, dependencies=[]))
    dag.add_node(DAGNode(node_id='WF-04', name='Technical Audit', handler=dummy_handler, dependencies=['WF-01']))
    dag.add_node(DAGNode(node_id='WF-08', name='Keyword Research', handler=dummy_handler, dependencies=['WF-01']))
    dag.add_node(DAGNode(node_id='WF-18', name='Reporting', handler=dummy_handler, dependencies=['WF-04', 'WF-08']))

    levels = dag.compute_topological_levels()
    assert len(levels) == 3
    assert levels[0] == ['WF-01']
    assert set(levels[1]) == {'WF-04', 'WF-08'}
    assert levels[2] == ['WF-18']

    res = dag.execute_parallel(max_workers=2)
    assert res['status'] == 'SUCCESS'
    assert res['executed_count'] == 4
    assert all(n.state == NodeState.COMPLETED for n in dag.nodes.values())


def test_task_graph_to_workflow_dag_conversion():
    """Verifies that TaskGraph converts cleanly to WorkflowDAG."""
    from core.engine.graph import TaskGraph
    from core.engine.task import WorkflowTask

    tg = TaskGraph()
    tg.add_task(WorkflowTask(task_id="T1", name="Task 1", handler=dummy_handler, dependencies=[]))
    tg.add_task(WorkflowTask(task_id="T2", name="Task 2", handler=dummy_handler, dependencies=["T1"]))
    tg.add_task(WorkflowTask(task_id="T3", name="Task 3", handler=dummy_handler, dependencies=["T1"]))

    levels = tg.compute_topological_levels()
    assert len(levels) == 2
    assert levels[0][0].task_id == "T1"
    assert {t.task_id for t in levels[1]} == {"T2", "T3"}

    dag = tg.to_workflow_dag(run_id="run_converted", client_slug="test_slug")
    assert len(dag.nodes) == 3
    assert "T1" in dag.nodes
    assert dag.nodes["T2"].dependencies == ["T1"]
