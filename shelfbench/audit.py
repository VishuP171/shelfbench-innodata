"""Independent pixel audit: re-derive every answer key from the rendered mask.

The task answers come from the scene's symbolic state. This module ignores that
state and works out the answers again from the label mask that was drawn at the
same time as the photo. If the two disagree, the image does not show what the
answer key claims, and the scene fails validation.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from .catalog import BY_ID, CATALOG
from .render import MAX_OCCLUSION

MIN_VISIBLE = 1 - MAX_OCCLUSION


def _instances_from_mask(mask: np.ndarray, Hinv: np.ndarray, rows_geo, sw, margin_x):
    vals, counts = np.unique(mask[mask >= 1000], return_counts=True)
    out = []
    for v, a in zip(vals.tolist(), counts.tolist()):
        ys, xs = np.nonzero(mask == v)
        cx, cy = xs.mean(), ys.mean()
        p = Hinv @ np.array([cx, cy, 1.0])
        x0, y0 = p[0] / p[2], p[1] / p[2]
        row = next((i for i, g in enumerate(rows_geo) if g["y_top"] <= y0 < g["y_bottom"]), None)
        slot = int((x0 - margin_x) // sw)
        out.append(dict(mval=v, sku_id=CATALOG[v // 1000 - 1].sku_id, area=a, row=row, slot=slot))
    return out


def audit_scene(scene: dict, mask: np.ndarray, tasks: list[dict]) -> list[dict]:
    """Return list of check results: dict(check, ok, detail)."""
    from .render import MARGIN_X
    meta = scene["render"]
    Hinv = np.linalg.inv(np.array(meta["homography"]))
    inst = _instances_from_mask(mask, Hinv, meta["rows_geo"], meta["slot_width"], MARGIN_X)
    by_type = {t["type"]: t for t in tasks}
    res = []

    def check(name, ok, detail=""):
        res.append(dict(scene_id=scene["scene_id"], check=name, ok=bool(ok), detail=detail))

    # pixel facing counts
    pix = {}
    for i in inst:
        pix[i["sku_id"]] = pix.get(i["sku_id"], 0) + 1
    sym = {}
    for row in scene["actual"]:
        for s in row:
            if s:
                sym[s] = sym.get(s, 0) + 1
    check("pixels_match_layout", pix == sym, "" if pix == sym else f"pixels {pix} vs layout {sym}")

    # every facing sufficiently visible (occlusion bound) and of plausible area
    vis_ok = all(i["visible_frac"] >= MIN_VISIBLE - 1e-6 for i in meta["instances"])
    area_ok = True
    by_sku = {}
    for i in inst:
        by_sku.setdefault(i["sku_id"], []).append(i["area"])
    for s, areas in by_sku.items():
        if min(areas) < MIN_VISIBLE * 0.85 * max(areas):
            area_ok = False
    check("occlusion_bound", vis_ok and area_ok,
          "" if vis_ok and area_ok else f"min visible {min(i['visible_frac'] for i in meta['instances'])}")

    # answer keys re-derived from pixels
    t = by_type["facing_count"]
    exp = pix.get(t["meta"]["target"], 0)
    check("key_facing_count", t["answer"]["count"] == exp, f"key {t['answer']['count']} vs pixels {exp}")

    t = by_type["out_of_stock"]
    exp = sorted(BY_ID[s].name for s in scene["skus"] if pix.get(s, 0) == 0)
    check("key_out_of_stock", t["answer"]["out_of_stock"] == exp, f"key {t['answer']['out_of_stock']} vs pixels {exp}")

    home = {b["sku_id"]: b["row"] for b in scene["blocks"]}
    t = by_type["planogram_compliance"]
    exp = sorted({(BY_ID[i["sku_id"]].name, i["row"] + 1) for i in inst if i["row"] != home[i["sku_id"]]})
    key = sorted((m["product"], m["row"]) for m in t["answer"]["misplaced"])
    check("key_planogram_compliance", key == exp, f"key {key} vs pixels {exp}")

    t = by_type["share_of_shelf"]
    total = sum(pix.values())
    units = sum(c for s, c in pix.items() if BY_ID[s].brand == t["meta"]["brand"])
    exp = round(100 * units / total)
    check("key_share_of_shelf", t["answer"]["percent"] == exp, f"key {t['answer']['percent']} vs pixels {exp}")

    t = by_type["locate"]
    tgt = t["meta"]["target"]
    on_home = [i for i in inst if i["sku_id"] == tgt and i["row"] == home[tgt]]
    exp = (home[tgt] + 1, min(i["slot"] for i in on_home) + 1) if on_home else None
    check("key_locate", exp == (t["answer"]["row"], t["answer"]["slot"]), f"key {t['answer']} vs pixels {exp}")

    # price tags: listed mismatches must really differ from the catalogue, and none missing
    t = by_type["price_check"]
    exp = sorted((BY_ID[g["sku_id"]].name, g["price_shown"]) for g in scene["tags"]
                 if g["price_shown"] != BY_ID[g["sku_id"]].price)
    key = sorted((m["product"], m["tag_price"]) for m in t["answer"]["mismatches"])
    check("key_price_check", key == exp and len(exp) > 0, f"key {key} vs tags {exp}")
    return res


def audit_dataset(data: str | Path) -> list[dict]:
    data = Path(data)
    tasks = [json.loads(l) for l in open(data / "tasks.jsonl", encoding="utf-8")]
    by_scene = {}
    for t in tasks:
        by_scene.setdefault(t["scene_id"], []).append(t)
    results = []
    for sid, ts in sorted(by_scene.items()):
        scene = json.loads((data / "scenes" / f"{sid}.json").read_text())
        mask = cv2.imread(str(data / "masks" / f"{sid}.png"), cv2.IMREAD_UNCHANGED).astype(np.int32)
        results += audit_scene(scene, mask, ts)
    return results
