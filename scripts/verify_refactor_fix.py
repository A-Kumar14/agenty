"""Step 5: verify the refactor task-boundary fix against the PRE-REGISTERED bar
(docs/superpowers/phase1/03-refactor-boundary-fix.md).

Re-plans quarry_refactor + engel_refactor WITH the fix (prints the injected constraint
verbatim from each planner_log as proof it was present and deterministic), runs
post-fix cells into a SEPARATE runs_root (runs_fix/, so pre/post-fix never mingle),
then applies the frozen behavior_gate to each quarry_refactor run.

    export ANTHROPIC_API_KEY=$(tr -d '\n\r' < ~/.anthropic_key)
    uv run python scripts/verify_refactor_fix.py

Billed (~$3). engel_refactor post-fix outputs still need a BLIND human re-grade to
confirm 3/3 — this script only runs them + emits a blind sheet; it does not grade.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agenty.behavior_gate import check_behavior_preservation  # noqa: E402
from agenty.experiment import run_cell  # noqa: E402
from agenty.planner import plan_task  # noqa: E402

RUNS_FIX = ROOT / "runs_fix"
QUARRY_RUNS = 5
ENGEL_RUNS = 3


def _synth_proposals(cell_path: Path) -> list[dict]:
    cell = json.loads(cell_path.read_text())
    syn = next(n for n in cell["nodes"] if n["node_id"] == "synthesize")
    return syn["output"].get("proposals", []) if syn.get("output") else []


def main() -> None:
    import anthropic
    from agenty.tokensplit import anthropic_counter
    counter = anthropic_counter(anthropic.Anthropic())

    # 1) re-plan WITH the fix; prove the constraint was injected
    for task in ("quarry_refactor", "engel_refactor"):
        s = plan_task(str(ROOT / "tasks" / task))
        inj = s["injected_constraints"]
        print(f"[plan] {task}: injected_constraints={'YES' if inj else 'NO'}")
        assert inj, f"FIX NOT INJECTED for {task} — abort"
        print(f"        verbatim: {inj[0][:90]}...")

    # 2) run post-fix cells into the separate runs_fix/ root
    print(f"\n[run] quarry_refactor x{QUARRY_RUNS}, engel_refactor x{ENGEL_RUNS} -> runs_fix/")
    for r in range(1, QUARRY_RUNS + 1):
        run_cell(str(ROOT / "tasks" / "quarry_refactor"), "P", r, RUNS_FIX, counter=counter, verbose=True)
    for r in range(1, ENGEL_RUNS + 1):
        run_cell(str(ROOT / "tasks" / "engel_refactor"), "P", r, RUNS_FIX, counter=counter, verbose=True)

    # 3) frozen behavior_gate over each quarry_refactor run (the automated half of the bar)
    print("\n=== behavior_gate verdicts (quarry_refactor, post-fix) ===")
    green = 0
    for r in range(1, QUARRY_RUNS + 1):
        res = check_behavior_preservation(
            "quarry_refactor", _synth_proposals(RUNS_FIX / "quarry_refactor" / "P" / f"run{r}.json"))
        green += res.status == "pass"
        v = "" if res.status == "pass" else f"  violations={res.violations}"
        print(f"  run{r}: {res.status}{v}")
    print(f"\nGATE: {green}/{QUARRY_RUNS} quarry_refactor runs clean "
          f"(bar = 5/5 gate-green AND manual-eyeball; engel_refactor must stay 3/3).")
    print("NEXT (not automated): manually eyeball all 5 quarry transcripts + blind-grade "
          "the 3 engel_refactor runs in runs_fix/. See 03-refactor-boundary-fix.md.")


if __name__ == "__main__":
    main()
