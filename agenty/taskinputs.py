from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from agenty.goaltree import load_tree
from agenty.models import GoalTree, OUTPUT_SCHEMAS


class TaskInputError(Exception):
    """A task folder is missing or malformed for the requested arms."""


@dataclass
class TaskInputs:
    task_id: str
    task_type: str
    repo_root: str
    tree: GoalTree
    checklist: list[str]
    ground_truth: list[str]
    ground_truth_complete: bool
    arm_a_files: list[str] | None
    arm_c: dict | None

    @property
    def output_schema(self):
        return OUTPUT_SCHEMAS[self.task_type]


def _read_json(folder: Path, name: str) -> dict:
    p = folder / name
    if not p.exists():
        raise TaskInputError(f"{folder.name}: missing {name}")
    return json.loads(p.read_text())


def load_task(folder: str, arms: list[str], tree_name: str = "tree.json") -> TaskInputs:
    """tree_name selects the tree variant: hand-B default, or 'tree_p.json' for
    planner-authored trees (arm P runs on identical machinery)."""
    d = Path(folder)
    if not d.is_dir():
        raise TaskInputError(f"task folder not found: {folder}")

    meta = _read_json(d, "meta.json")
    if meta.get("task_type") not in OUTPUT_SCHEMAS:
        raise TaskInputError(f"{d.name}: unknown task_type {meta.get('task_type')!r}")

    tree = load_tree(str(d / tree_name))   # validates DAG / dangling refs

    checklist = _read_json(d, "checklist.json")["items"]
    if not (8 <= len(checklist) <= 12):
        raise TaskInputError(f"{d.name}: checklist must be 8-12 items, got {len(checklist)}")

    gt = _read_json(d, "ground_truth.json")

    # Hard-fail on authored context for requested arms — NEVER compute it.
    arm_a_files = None
    if "A" in arms:
        if not (d / "arm_a_files.json").exists():
            raise TaskInputError(f"{d.name}: arm 'A' requested but arm_a_files.json missing")
        arm_a_files = _read_json(d, "arm_a_files.json")["files"]

    arm_c = None
    if "C" in arms:
        if not (d / "arm_c.json").exists():
            raise TaskInputError(f"{d.name}: arm 'C' requested but arm_c.json missing")
        arm_c = _read_json(d, "arm_c.json")

    return TaskInputs(
        task_id=d.name, task_type=meta["task_type"], repo_root=meta["repo_root"],
        tree=tree, checklist=checklist,
        ground_truth=gt["items"], ground_truth_complete=bool(gt.get("complete", False)),
        arm_a_files=arm_a_files, arm_c=arm_c,
    )
