"""Run the milestone-1 planner over all 6 tasks. Writes tree_p.json +
planner_log.json into each task folder and prints a summary.

Usage:
    export ANTHROPIC_API_KEY=$(tr -d '\n\r' < ~/.anthropic_key)
    uv run python scripts/plan_all.py
"""
import glob
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # repo root

from agenty.planner import plan_task  # noqa: E402


def main() -> None:
    total = {"input_tokens": 0, "output_tokens": 0}
    for t in sorted(p for p in glob.glob("tasks/*") if Path(p).is_dir()):
        s = plan_task(t)
        u = s["planner_usage"]
        total["input_tokens"] += u.get("input_tokens", 0)
        total["output_tokens"] += u.get("output_tokens", 0)
        print(f"{s['task']:<20} planner-tokens in={u.get('input_tokens', 0):>7,} "
              f"out={u.get('output_tokens', 0):>6,}  decisions={s['decisions']}")
        for e in s["d1_actions"]:
            print(f"    D1 {e['action']:<24} {e['file']}"
                  + (f" -> +{e['pulled_in']}" if "pulled_in" in e else "")
                  + (f" -> node {e['xctx_node']} (+{e['usage_file']})" if "xctx_node" in e else ""))
    print(f"\nplanner overhead total: in={total['input_tokens']:,} out={total['output_tokens']:,} "
          f"(reported separately from execution cost, never mixed into Rule A)")


if __name__ == "__main__":
    main()
