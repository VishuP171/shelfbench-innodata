"""Pipeline step 3: run a model over the tasks and score it.

Predictions are appended to <data>/predictions/<model>.jsonl as they finish, so
an interrupted run (rate limits, laptop sleep) resumes where it stopped.
"""
from __future__ import annotations

import json
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .generate import load_tasks
from .models import make_model
from .scoring import parse_json, score


def slug(spec: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", spec)


def select(tasks, per_cell: int | None, types=None, levels=None, seed: int = 0):
    ts = [t for t in tasks if (not types or t["type"] in types) and (not levels or t["difficulty"] in levels)]
    if not per_cell:
        return ts
    cells = {}
    for t in ts:
        cells.setdefault((t["type"], t["difficulty"]), []).append(t)
    rng = random.Random(seed)
    out = []
    for k in sorted(cells):
        c = sorted(cells[k], key=lambda t: t["task_id"])
        rng.shuffle(c)
        out += c[:per_cell]
    return sorted(out, key=lambda t: t["task_id"])


def evaluate(data, model_spec: str, per_cell: int | None = None, workers: int = 4, types=None, levels=None,
             log=print) -> Path:
    data = Path(data)
    model = make_model(model_spec)
    tasks = select(load_tasks(data), per_cell, types, levels)
    out = data / "predictions" / f"{slug(model_spec)}.jsonl"
    out.parent.mkdir(exist_ok=True)
    done = set()
    if out.exists():
        for l in open(out, encoding="utf-8"):
            r = json.loads(l)
            if r.get("error") is None or not r["error"].startswith("API"):
                done.add(r["task_id"])
    todo = [t for t in tasks if t["task_id"] not in done]
    log(f"{model_spec}: {len(tasks)} tasks selected, {len(done & {t['task_id'] for t in tasks})} already done, "
        f"{len(todo)} to run")
    lock = threading.Lock()
    n_ok, t0 = 0, time.time()

    def run(t):
        st = time.time()
        raw, parsed, err = None, None, None
        try:
            if hasattr(model, "predict_raw"):
                raw = model.predict_raw(t, str(data / t["image"]))
                parsed, perr = parse_json(raw)
                err = f"FORMAT: {perr}" if perr else None
            else:
                parsed = model.predict(t, str(data / t["image"]))
                raw = json.dumps(parsed)
        except Exception as e:  # noqa
            err = f"API: {type(e).__name__}: {str(e)[:300]}"
        s = score(t, parsed) if err is None or err.startswith("FORMAT") else dict(score=0.0, detail="api error")
        return dict(task_id=t["task_id"], scene_id=t["scene_id"], type=t["type"], difficulty=t["difficulty"],
                    model=model_spec, raw=raw, parsed=parsed, error=err, score=s["score"], detail=s.get("detail"),
                    abs_error=s.get("abs_error"), latency_s=round(time.time() - st, 2),
                    lookalike=t["meta"].get("lookalike"))

    with open(out, "a", encoding="utf-8") as f, ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        futs = [ex.submit(run, t) for t in todo]
        for i, fu in enumerate(as_completed(futs), 1):
            r = fu.result()
            with lock:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                f.flush()
                n_ok += r["error"] is None
            if i % 10 == 0 or i == len(todo):
                log(f"  {i}/{len(todo)} done ({time.time() - t0:.0f}s)" +
                    (f", last error: {r['error'][:120]}" if r["error"] else ""))
    if hasattr(model, "usage"):
        log(f"  token usage this run: {model.usage}")
    return out
