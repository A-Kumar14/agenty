from __future__ import annotations

import statistics

# Rule A thresholds (from the spec)
MIN_COST_SAVING = 0.25      # C must use <=75% of A's cost to count as cheaper
QUALITY_TOLERANCE_ITEMS = 1 # bands within 1 checklist item = equal quality


def quality_band(grades: list[list[bool]]) -> tuple[float, float]:
    """min-max fraction passed across runs. grades = [[bool per item] per run]."""
    fracs = [sum(run) / len(run) for run in grades]
    return (min(fracs), max(fracs))


def cost_median(totals: list[int]) -> float:
    return statistics.median(totals)


def c_beats_a_on_task(c_band, a_band, c_cost, a_cost, n_items: int) -> bool:
    """Rule A, per task: does the challenger (C) beat the baseline (A) on
    cost-at-equal-quality? Three explicit cases, no dead state:

      1. C clearly WORSE  — C's whole band > 1 item below A's whole band  -> False
      2. C equal-within-tol OR better quality                            -> cost decides
      3. cost decides = C must be materially (>=25%) cheaper than A
    """
    tol = QUALITY_TOLERANCE_ITEMS / n_items
    # Case 1: challenger strictly worse — entire band more than one item below A.
    if (a_band[0] - c_band[1]) > tol:
        return False
    # Cases 2 & 3: equal-within-tol or better -> Rule A requires a real cost saving.
    if a_cost <= 0:
        return False
    saving = (a_cost - c_cost) / a_cost
    return saving >= MIN_COST_SAVING


def gate_verdict(per_task: dict[str, bool], n_tasks: int) -> dict:
    c_wins = sum(1 for v in per_task.values() if v)
    majority = (n_tasks // 2) + 1
    return {"c_wins": c_wins, "n_tasks": n_tasks, "majority": majority,
            "passes_gate": c_wins >= majority}
