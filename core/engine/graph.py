"""
SerpTect — Task Dependency Graph (DAG) & Topological Sorter
"""

from typing import Dict, List, Set, Optional
from core.engine.task import WorkflowTask


class GraphCycleError(Exception):
    """Raised when a cyclical dependency is detected in the workflow graph."""
    pass


class MissingDependencyError(Exception):
    """Raised when a task depends on an unregistered task ID."""
    pass


class TaskGraph:
    def __init__(self):
        self.tasks: Dict[str, WorkflowTask] = {}

    def add_task(self, task: WorkflowTask) -> None:
        self.tasks[task.task_id] = task

    def validate(self) -> None:
        """Verifies that all dependencies are registered."""
        for t_id, task in self.tasks.items():
            for dep in task.dependencies:
                if dep not in self.tasks:
                    raise MissingDependencyError(
                        f"Task '{t_id}' depends on '{dep}', which is not registered in the graph."
                    )

    def topological_sort(self) -> List[WorkflowTask]:
        """
        Computes valid linear execution order respecting dependencies.
        Raises GraphCycleError if a dependency cycle is detected.
        """
        self.validate()

        # In-degree computation
        in_degree: Dict[str, int] = {t_id: 0 for t_id in self.tasks}
        adjacency: Dict[str, List[str]] = {t_id: [] for t_id in self.tasks}

        for t_id, task in self.tasks.items():
            for dep in task.dependencies:
                adjacency[dep].append(t_id)
                in_degree[t_id] += 1

        queue = [t_id for t_id, deg in in_degree.items() if deg == 0]
        sorted_ids: List[str] = []

        while queue:
            # Deterministic ordering by sorting task IDs
            queue.sort()
            curr = queue.pop(0)
            sorted_ids.append(curr)

            for neighbor in adjacency[curr]:
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)

        if len(sorted_ids) != len(self.tasks):
            unresolved = [t_id for t_id in self.tasks if t_id not in sorted_ids]
            raise GraphCycleError(
                f"Cyclic dependency detected in task graph. Unresolved tasks: {unresolved}"
            )

        return [self.tasks[t_id] for t_id in sorted_ids]

    def compute_topological_levels(self) -> List[List[WorkflowTask]]:
        """
        Groups tasks into independent waves (levels).
        Tasks within the same level have no dependencies on each other
        and can be executed in parallel.
        """
        self.validate()
        in_degree: Dict[str, int] = {t_id: 0 for t_id in self.tasks}
        adjacency: Dict[str, List[str]] = {t_id: [] for t_id in self.tasks}

        for t_id, task in self.tasks.items():
            for dep in task.dependencies:
                adjacency[dep].append(t_id)
                in_degree[t_id] += 1

        levels: List[List[WorkflowTask]] = []
        current_level = [t_id for t_id, deg in in_degree.items() if deg == 0]

        while current_level:
            current_level.sort()
            levels.append([self.tasks[t_id] for t_id in current_level])
            next_level = []
            for t_id in current_level:
                for neighbor in adjacency[t_id]:
                    in_degree[neighbor] -= 1
                    if in_degree[neighbor] == 0:
                        next_level.append(neighbor)
            current_level = next_level

        total_nodes = sum(len(lvl) for lvl in levels)
        if total_nodes != len(self.tasks):
            unresolved = [t_id for t_id in self.tasks if not any(t_id == t.task_id for lvl in levels for t in lvl)]
            raise GraphCycleError(f"Cyclic dependency detected in task graph. Unresolved tasks: {unresolved}")

        return levels

    def to_workflow_dag(self, run_id: str, client_slug: str, checkpoint_path=None):
        """Converts TaskGraph into a WorkflowDAG instance."""
        from core.engine.dag_engine import WorkflowDAG, DAGNode
        dag = WorkflowDAG(run_id=run_id, client_slug=client_slug, checkpoint_path=checkpoint_path)
        for t_id, task in self.tasks.items():
            dag.add_node(DAGNode(
                node_id=t_id,
                name=task.name,
                handler=task.handler,
                dependencies=list(task.dependencies)
            ))
        return dag
