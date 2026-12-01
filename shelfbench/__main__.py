"""ShelfBench command line.

  python -m shelfbench demo                       # everything offline, one command
  python -m shelfbench generate --scenes 10       # scenes per difficulty level
  python -m shelfbench validate
  python -m shelfbench eval --model gemini:gemini-2.5-flash --per-cell 5
  python -m shelfbench report
  python -m shelfbench show e000-price_check      # print one task (prompt + answer)
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from .evaluate import evaluate
from .generate import generate, load_tasks
from .report import report
from .tasks import TASK_TYPES
from .validate import validate


def main(argv=None):
    ap = argparse.ArgumentParser(prog="shelfbench", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="output", help="dataset folder (default: output)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="generate scenes, images and tasks")
    g.add_argument("--scenes", type=int, default=10, help="scenes per difficulty level (6 tasks each)")
    g.add_argument("--seed", type=int, default=7)

    sub.add_parser("validate", help="run the validation suite")

    e = sub.add_parser("eval", help="run a model on the tasks")
    e.add_argument("--model", required=True,
                   help="cv_baseline | oracle | nop | gemini:<model> | openai:<model> | anthropic:<model>")
    e.add_argument("--per-cell", type=int, default=None,
                   help="tasks per (task type x difficulty) cell, to limit API cost; default all")
    e.add_argument("--workers", type=int, default=4)
    e.add_argument("--types", nargs="*", choices=TASK_TYPES)
    e.add_argument("--levels", nargs="*", choices=["easy", "medium", "hard"])

    sub.add_parser("report", help="build findings report from all predictions")

    d = sub.add_parser("demo", help="generate -> validate -> eval cv_baseline -> report (offline)")
    d.add_argument("--scenes", type=int, default=10)
    d.add_argument("--seed", type=int, default=7)

    s = sub.add_parser("show", help="print one task")
    s.add_argument("task_id")

    a = ap.parse_args(argv)
    t0 = time.time()
    if a.cmd in ("generate", "demo"):
        print(f"== generate: {a.scenes} scenes per level, seed {a.seed} -> {a.data}/")
        m = generate(a.data, a.scenes, a.seed)
        print(f"   {m['n_scenes']} scenes, {m['n_tasks']} tasks in {m['seconds']}s")
    if a.cmd in ("validate", "demo"):
        print("\n== validate")
        r = validate(a.data)
        if not r["all_passed"]:
            sys.exit(1)
    if a.cmd == "eval":
        evaluate(a.data, a.model, a.per_cell, a.workers, a.types, a.levels)
    if a.cmd == "demo":
        print("\n== eval: cv_baseline (offline classical CV)")
        evaluate(a.data, "cv_baseline", workers=1)
    if a.cmd in ("report", "demo"):
        print("\n== report")
        report(a.data)
    if a.cmd == "show":
        t = next(t for t in load_tasks(a.data) if t["task_id"] == a.task_id)
        print(f"image: {a.data}/{t['image']}\n\n{t['prompt']}\n\nANSWER KEY: {json.dumps(t['answer'], ensure_ascii=False)}")
    if a.cmd != "show":
        print(f"\ndone in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
