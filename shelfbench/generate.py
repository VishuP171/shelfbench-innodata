"""Pipeline step 1: generate scenes, images, masks and tasks."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import cv2

from . import __version__
from .render import render
from .scene import DIFFICULTY, make_scene
from .tasks import build_tasks

DIFFS = ["easy", "medium", "hard"]


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def generate(out: str | Path, scenes_per_level: int = 10, seed: int = 7, faults: frozenset = frozenset(),
             levels=DIFFS, quiet: bool = False) -> dict:
    out = Path(out)
    for sub in ("images", "masks", "scenes"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    all_tasks, hashes = [], {}
    for d in levels:
        for i in range(scenes_per_level):
            sid = f"{d[0]}{i:03d}"
            scene = make_scene(sid, seed, d, faults)
            jpg, mask, meta = render(scene, faults)
            (out / "images" / f"{sid}.jpg").write_bytes(jpg)
            cv2.imwrite(str(out / "masks" / f"{sid}.png"), mask)
            scene["render"] = meta
            (out / "scenes" / f"{sid}.json").write_text(json.dumps(scene, indent=1))
            tasks = build_tasks(scene, f"images/{sid}.jpg", faults)
            all_tasks += tasks
            hashes[sid] = sha256(jpg)
            if not quiet:
                print(f"  [{d:6}] {sid}: {scene['rows']}x{scene['slots_per_row']} slots, "
                      f"{len(scene['oos'])} OOS, {len(scene['misplaced'])} misplaced, "
                      f"{sum(t['mismatch'] for t in scene['tags'])} price errors -> {len(tasks)} tasks")
    with open(out / "tasks.jsonl", "w") as f:
        for t in all_tasks:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    manifest = dict(generator="shelfbench", version=__version__, seed=seed, scenes_per_level=scenes_per_level,
                    levels=list(levels), n_scenes=len(hashes), n_tasks=len(all_tasks), faults=sorted(faults),
                    difficulty_config={d: DIFFICULTY[d] for d in levels}, image_sha256=hashes,
                    tasks_sha256=sha256((out / "tasks.jsonl").read_bytes()),
                    seconds=round(time.time() - t0, 2))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest


def load_tasks(data: str | Path) -> list[dict]:
    return [json.loads(l) for l in open(Path(data) / "tasks.jsonl", encoding="utf-8")]
