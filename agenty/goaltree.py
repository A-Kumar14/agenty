from __future__ import annotations

import json
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

from agenty.models import GoalTree


class TreeError(Exception):
    """Invalid goal tree: dangling refs or a dependency cycle."""


def load_tree(path: str) -> GoalTree:
    data = json.loads(Path(path).read_text())
    tree = GoalTree.model_validate(data)

    ids = {sg.id for sg in tree.subgoals}
    for sg in tree.subgoals:
        for dep in sg.depends_on:
            if dep not in ids:
                raise TreeError(f"subgoal '{sg.id}' depends on unknown '{dep}'")
    for edge in tree.edges:
        if edge.from_id not in ids:
            raise TreeError(f"edge from unknown node '{edge.from_id}'")
        if edge.to_id not in ids:
            raise TreeError(f"edge to unknown node '{edge.to_id}'")
    return tree


def topological_order(tree: GoalTree) -> list[str]:
    graph = {sg.id: set(sg.depends_on) for sg in tree.subgoals}
    try:
        return list(TopologicalSorter(graph).static_order())
    except CycleError as e:
        raise TreeError(f"dependency cycle: {e}") from e
