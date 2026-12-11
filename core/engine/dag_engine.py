"""
SerpTect — Advanced Workflow DAG Engine
Provides state-machine workflow management with selective re-execution,
dependency resolution, idempotency hashing, multi-threaded wave execution, and checkpoint recovery.
"""

import concurrent.futures
import hashlib
import json
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Dict, Any, List, Optional, Callable, Set, Tuple


class NodeState(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    STALE = "STALE"
    BLOCKED = "BLOCKED"
    CANCELLED = "CANCELLED"


@dataclass
class DAGNode:
    node_id: str
    name: str
    handler: Callable[[Dict[str, Any]], Dict[str, Any]]
    dependencies: List[str] = field(default_factory=list)
    state: NodeState = NodeState.PENDING
    idempotency_key: Optional[str] = None
    output: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    execution_time_sec: float = 0.0


class WorkflowDAG:
    """
    Directed Acyclic Graph engine managing workflow tasks, dependency ordering,
    selective re-execution, multi-threaded wave execution, and checkpoint resumption.
    """

    def __init__(self, run_id: str, client_slug: str, checkpoint_path: Optional[Path] = None):
        self.run_id = run_id
        self.client_slug = client_slug.lower().strip()
        self.checkpoint_path = checkpoint_path
        self.nodes: Dict[str, DAGNode] = {}

    def add_node(self, node: DAGNode) -> None:
        self.nodes[node.node_id] = node

    def compute_idempotency_key(self, node_id: str, inputs: Dict[str, Any]) -> str:
        serialized = json.dumps(inputs, sort_keys=True, default=str)
        return hashlib.sha256(f"{self.client_slug}:{node_id}:{serialized}".encode("utf-8")).hexdigest()

    def mark_stale_downstream(self, changed_node_id: str) -> Set[str]:
        """
        Recursively marks all downstream dependent nodes of changed_node_id as STALE.
        Unrelated parallel nodes remain COMPLETED!
        """
        stale_nodes = set()

        def _traverse(target_id: str):
            for n_id, node in self.nodes.items():
                if target_id in node.dependencies:
                    node.state = NodeState.STALE
                    stale_nodes.add(n_id)
                    _traverse(n_id)

        if changed_node_id in self.nodes:
            self.nodes[changed_node_id].state = NodeState.STALE
            stale_nodes.add(changed_node_id)
            _traverse(changed_node_id)

        return stale_nodes

    def load_checkpoint(self) -> None:
        if not self.checkpoint_path or not self.checkpoint_path.exists():
            return
        try:
            data = json.loads(self.checkpoint_path.read_text(encoding="utf-8"))
            completed_tasks = data.get("completed_tasks", {})
            for n_id, res in completed_tasks.items():
                if n_id in self.nodes and self.nodes[n_id].state != NodeState.STALE:
                    self.nodes[n_id].state = NodeState.COMPLETED
                    self.nodes[n_id].output = res.get("output")
        except Exception:
            pass

    def save_checkpoint(self) -> None:
        if not self.checkpoint_path:
            return
        self.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "run_id": self.run_id,
            "client_slug": self.client_slug,
            "saved_at": time.time(),
            "completed_tasks": {
                n_id: {
                    "node_id": n_id,
                    "state": node.state.value,
                    "idempotency_key": node.idempotency_key,
                    "output": node.output,
                    "execution_time_sec": node.execution_time_sec,
                }
                for n_id, node in self.nodes.items()
                if node.state == NodeState.COMPLETED
            },
        }
        self.checkpoint_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def compute_topological_levels(self) -> List[List[str]]:
        """
        Groups nodes into independent parallel waves (levels) using NetworkX topological_generations.
        Level 0 has no dependencies.
        Level N depends only on nodes in levels < N.
        All nodes within the same level can execute concurrently!
        """
        try:
            import networkx as nx
            G = nx.DiGraph()
            for n_id in self.nodes:
                G.add_node(n_id)
            for n_id, node in self.nodes.items():
                for dep in node.dependencies:
                    if dep in self.nodes:
                        G.add_edge(dep, n_id)
            return [sorted(list(gen)) for gen in nx.topological_generations(G)]
        except Exception:
            pass

        # Fallback manual calculation
        in_degree = {n_id: 0 for n_id in self.nodes}
        adjacency: Dict[str, List[str]] = {n_id: [] for n_id in self.nodes}

        for n_id, node in self.nodes.items():
            for dep in node.dependencies:
                if dep in self.nodes:
                    adjacency[dep].append(n_id)
                    in_degree[n_id] += 1

        levels: List[List[str]] = []
        current_level = [n_id for n_id, deg in in_degree.items() if deg == 0]

        while current_level:
            levels.append(sorted(current_level))
            next_level = []
            for n_id in current_level:
                for neighbor in adjacency[n_id]:
                    in_degree[neighbor] -= 1
                    if in_degree[neighbor] == 0:
                        next_level.append(neighbor)
            current_level = next_level

        return levels

    def execute_parallel(
        self, max_workers: int = 4, initial_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Executes DAG using thread pools for independent nodes in each topological wave.
        Resumes completed nodes from checkpoint and skips re-execution for untouched nodes.
        """
        self.load_checkpoint()
        context = dict(initial_context or {})
        executed_count = 0
        skipped_count = 0

        levels = self.compute_topological_levels()

        for level_nodes in levels:
            nodes_to_run = []
            for n_id in level_nodes:
                node = self.nodes[n_id]
                if node.state == NodeState.COMPLETED and node.output is not None:
                    context[n_id] = node.output
                    skipped_count += 1
                    continue

                failed_deps = [d for d in node.dependencies if self.nodes[d].state == NodeState.FAILED]
                if failed_deps:
                    node.state = NodeState.BLOCKED
                    node.error = f"Blocked by failed dependencies: {failed_deps}"
                    continue

                nodes_to_run.append(node)

            if not nodes_to_run:
                continue

            def _run_single(n: DAGNode) -> Tuple[str, bool, Any, float]:
                t0 = time.time()
                try:
                    node_input = {"context": context, "client_slug": self.client_slug}
                    n.idempotency_key = self.compute_idempotency_key(n.node_id, node_input)
                    out = n.handler(node_input)
                    return n.node_id, True, out, round(time.time() - t0, 4)
                except Exception as exc:
                    return n.node_id, False, str(exc), round(time.time() - t0, 4)

            if len(nodes_to_run) == 1:
                n_id, ok, res, dur = _run_single(nodes_to_run[0])
                node = self.nodes[n_id]
                node.execution_time_sec = dur
                if ok:
                    node.output = res
                    node.state = NodeState.COMPLETED
                    context[n_id] = res
                    executed_count += 1
                else:
                    node.state = NodeState.FAILED
                    node.error = str(res)
                    self.save_checkpoint()
                    return {
                        "status": "FAILED",
                        "failed_node": n_id,
                        "error": str(res),
                        "executed_count": executed_count,
                        "skipped_count": skipped_count,
                        "node_states": {k: v.state.value for k, v in self.nodes.items()},
                    }
            else:
                workers = min(len(nodes_to_run), max_workers)
                with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
                    futures = [executor.submit(_run_single, n) for n in nodes_to_run]
                    for fut in concurrent.futures.as_completed(futures):
                        n_id, ok, res, dur = fut.result()
                        node = self.nodes[n_id]
                        node.execution_time_sec = dur
                        if ok:
                            node.output = res
                            node.state = NodeState.COMPLETED
                            context[n_id] = res
                            executed_count += 1
                        else:
                            node.state = NodeState.FAILED
                            node.error = str(res)
                            self.save_checkpoint()
                            return {
                                "status": "FAILED",
                                "failed_node": n_id,
                                "error": str(res),
                                "executed_count": executed_count,
                                "skipped_count": skipped_count,
                                "node_states": {k: v.state.value for k, v in self.nodes.items()},
                            }

            self.save_checkpoint()

        return {
            "status": "SUCCESS",
            "executed_count": executed_count,
            "skipped_count": skipped_count,
            "node_states": {k: v.state.value for k, v in self.nodes.items()},
            "final_outputs": {k: v.output for k, v in self.nodes.items() if v.state == NodeState.COMPLETED},
        }

    def execute(self, initial_context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Executes DAG in topological dependency order.
        Resumes completed nodes from checkpoint and skips re-execution for untouched nodes!
        """
        self.load_checkpoint()
        context = dict(initial_context or {})
        executed_count = 0
        skipped_count = 0

        # Resolve execution order via topological sort
        visited = set()
        order = []

        def visit(n_id: str):
            if n_id in visited:
                return
            for dep in self.nodes[n_id].dependencies:
                if dep in self.nodes:
                    visit(dep)
            visited.add(n_id)
            order.append(n_id)

        for n_id in self.nodes:
            visit(n_id)

        for n_id in order:
            node = self.nodes[n_id]

            # If already completed from checkpoint and not marked STALE
            if node.state == NodeState.COMPLETED and node.output is not None:
                context[n_id] = node.output
                skipped_count += 1
                continue

            # Check if any dependencies failed or are blocked
            failed_deps = [d for d in node.dependencies if self.nodes[d].state == NodeState.FAILED]
            if failed_deps:
                node.state = NodeState.BLOCKED
                node.error = f"Blocked by failed dependencies: {failed_deps}"
                continue

            # Execute node
            node.state = NodeState.RUNNING
            t0 = time.time()
            try:
                node_input = {"context": context, "client_slug": self.client_slug}
                node.idempotency_key = self.compute_idempotency_key(n_id, node_input)
                output = node.handler(node_input)
                node.output = output
                node.state = NodeState.COMPLETED
                node.execution_time_sec = round(time.time() - t0, 4)
                context[n_id] = output
                executed_count += 1
                self.save_checkpoint()
            except Exception as exc:
                node.state = NodeState.FAILED
                node.error = str(exc)
                node.execution_time_sec = round(time.time() - t0, 4)
                self.save_checkpoint()
                return {
                    "status": "FAILED",
                    "failed_node": n_id,
                    "error": str(exc),
                    "executed_count": executed_count,
                    "skipped_count": skipped_count,
                    "node_states": {k: v.state.value for k, v in self.nodes.items()},
                }

        return {
            "status": "SUCCESS",
            "executed_count": executed_count,
            "skipped_count": skipped_count,
            "node_states": {k: v.state.value for k, v in self.nodes.items()},
            "final_outputs": {k: v.output for k, v in self.nodes.items() if v.state == NodeState.COMPLETED},
        }
