from __future__ import annotations

import sys
from pathlib import Path

from agenty.goaltree import load_tree
from agenty.orchestrator import run_tree
from agenty.runner import run_node

ENGEL_REPO = "/Users/arsshkumar/projects/engel/backend"


def main() -> int:
    tree = load_tree("trees/engel_security.json")
    out_path = Path("runs") / "engel_security_latest.jsonl"
    statuses = run_tree(tree, runner=run_node, repo_root=ENGEL_REPO, out_path=out_path)

    print("Node statuses:")
    for nid, st in statuses.items():
        print(f"  {nid:16} {st}")
    print(f"\nRun records: {out_path}")
    return 0 if all(s == "ok" for s in statuses.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
