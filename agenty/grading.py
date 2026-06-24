from __future__ import annotations

import json
import random
from pathlib import Path


def _sink_output(cell: dict, sink_node_id: str) -> str:
    """The graded artifact = the SINK node's output (the final report), located by
    id — not whatever is last in node order, which varies by tree shape."""
    node = next((n for n in cell["nodes"] if n["node_id"] == sink_node_id), None)
    out = (node or {}).get("output") or {}
    items = out.get("findings", out.get("proposals", []))
    return json.dumps({"summary": out.get("summary", ""), "items": items}, indent=2)


def export_grading_sheet(runs_root: Path, task: str, checklist: list[str],
                         arms: list[str], sink_node_id: str, out_dir: Path,
                         seed: int = 0) -> dict:
    """Emit an arm-anonymized, shuffled grading sheet + a separate hidden key."""
    runs_root, out_dir = Path(runs_root), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    cells = []
    for arm in arms:
        for cell_file in sorted((runs_root / task / arm).glob("run*.json")):
            run = int(cell_file.stem.replace("run", ""))
            cells.append((arm, run, json.loads(cell_file.read_text())))

    random.Random(seed).shuffle(cells)

    entries, key = [], {}
    for i, (arm, run, cell) in enumerate(cells):
        eid = f"e{i}"
        entries.append({"id": eid, "output": _sink_output(cell, sink_node_id)})  # NO arm label
        key[eid] = [arm, run]

    sheet = {"task": task, "checklist": checklist, "entries": entries}
    (out_dir / f"{task}.json").write_text(json.dumps(sheet, indent=2))
    (out_dir / f"{task}.key.json").write_text(json.dumps(key, indent=2))
    return sheet


def rejoin_grades(keyfile: Path, graded: dict[str, list[bool]]) -> dict:
    """Map {entry_id: [pass/fail per checklist item]} back to {(arm, run): grades}."""
    key = json.loads(Path(keyfile).read_text())
    return {tuple(key[eid]): grades for eid, grades in graded.items()}
