"""Scene generation: planogram (the expected layout) + actual shelf state.

A scene is a plain JSON-serialisable dict, so it can be saved, audited and
re-derived. The ground truth of every task comes from this structure, never
from the rendered pixels. The pixel audit in audit.py checks the two agree.
"""
from __future__ import annotations

import random
from copy import deepcopy

from .catalog import BY_ID, CATALOG, base_skus, lookalike_pairs

DIFFICULTY = {
    "easy": dict(rows=(3, 3), slots=7, blocks_per_row=(2, 3), n_oos=(1, 1), n_low=(1, 1),
                 n_mis=(1, 1), n_price=(1, 1), lookalikes=False, occluders=(0, 0), glare=(0, 0),
                 persp=0.0, rotate=0.0, blur=0.0, jpeg=92, noise=2.0, light=0.0),
    "medium": dict(rows=(4, 4), slots=9, blocks_per_row=(3, 3), n_oos=(1, 2), n_low=(1, 2),
                   n_mis=(1, 2), n_price=(1, 2), lookalikes=False, occluders=(1, 1), glare=(1, 1),
                   persp=0.035, rotate=1.5, blur=0.7, jpeg=75, noise=4.0, light=0.25),
    "hard": dict(rows=(4, 4), slots=11, blocks_per_row=(3, 4), n_oos=(2, 2), n_low=(2, 2),
                 n_mis=(2, 2), n_price=(2, 2), lookalikes=True, occluders=(2, 2), glare=(1, 2),
                 persp=0.07, rotate=3.0, blur=1.2, jpeg=55, noise=7.0, light=0.4),
}

CATEGORY_ORDER = ["detergent", "juice", "tea", "biscuits", "noodles", "soap"]


def _split(total: int, parts: int, rng: random.Random, min_each: int = 2) -> list[int]:
    """Split `total` facings into `parts` blocks, each >= min_each."""
    counts = [min_each] * parts
    for _ in range(total - min_each * parts):
        counts[rng.randrange(parts)] += 1
    return counts


def make_scene(scene_id: str, seed: int, difficulty: str, faults: frozenset = frozenset()) -> dict:
    cfg = DIFFICULTY[difficulty]
    rng = random.Random(f"{seed}:{scene_id}:{difficulty}")
    n_rows = rng.randint(*cfg["rows"])
    n_slots = cfg["slots"]

    # ---- choose SKUs -------------------------------------------------------
    blocks_per_row = [rng.randint(*cfg["blocks_per_row"]) for _ in range(n_rows)]
    n_blocks = sum(blocks_per_row)
    pool = list(base_skus())
    rng.shuffle(pool)
    chosen = []
    if cfg["lookalikes"]:
        pairs = lookalike_pairs()
        rng.shuffle(pairs)
        for a, b in pairs[: rng.randint(1, 2)]:
            chosen += [a, b]
    for s in pool:
        if len(chosen) >= n_blocks:
            break
        if s not in chosen:
            chosen.append(s)
    chosen = chosen[:n_blocks]
    # group by category so each row looks like a real aisle section
    chosen.sort(key=lambda s: (CATEGORY_ORDER.index(s.category), s.sku_id))

    # ---- planogram -----------------------------------------------------------
    planogram, blocks, i = [], [], 0
    for r in range(n_rows):
        row_skus = chosen[i: i + blocks_per_row[r]]
        i += blocks_per_row[r]
        counts = _split(n_slots, len(row_skus), rng)
        row, col = [], 0
        for s, c in zip(row_skus, counts):
            blocks.append(dict(sku_id=s.sku_id, row=r, start=col, end=col + c - 1, facings=c))
            row += [s.sku_id] * c
            col += c
        planogram.append(row)
    actual = deepcopy(planogram)
    block_of = {b["sku_id"]: b for b in blocks}
    present = [b["sku_id"] for b in blocks]

    # ---- out of stock --------------------------------------------------------
    n_oos = rng.randint(*cfg["n_oos"])
    oos = rng.sample(present, n_oos)
    for sid in oos:
        b = block_of[sid]
        for c in range(b["start"], b["end"] + 1):
            actual[b["row"]][c] = None

    # ---- low stock (some facings gone, at least one left) ---------------------
    cands = [s for s in present if s not in oos and block_of[s]["facings"] >= 3]
    low = rng.sample(cands, min(len(cands), rng.randint(*cfg["n_low"])))
    for sid in low:
        b = block_of[sid]
        cols = list(range(b["start"], b["end"] + 1))
        k = rng.randint(1, len(cols) - 1)
        for c in rng.sample(cols[1:], k):        # keep the leftmost facing
            actual[b["row"]][c] = None

    # ---- misplaced facings ---------------------------------------------------
    misplaced = []
    disturbed = set(oos) | set(low)
    cands = [s for s in present if s not in disturbed]
    rng.shuffle(cands)
    n_mis = rng.randint(*cfg["n_mis"])
    for sid in cands:
        if len(misplaced) >= n_mis:
            break
        home = block_of[sid]["row"]
        gaps = [(r, c) for r in range(n_rows) if r != home for c in range(n_slots) if actual[r][c] is None]
        if gaps:
            r, c = rng.choice(gaps)
            replaced = None
        else:
            opts = [(r, c) for r in range(n_rows) if r != home for c in range(n_slots)
                    if actual[r][c] and actual[r][c] not in disturbed and actual[r][c] != sid
                    and sum(x == actual[r][c] for x in actual[r]) >= 3]
            if not opts:
                continue
            r, c = rng.choice(opts)
            replaced = actual[r][c]
            disturbed.add(replaced)
        if "misplace_in_home_row" in faults:      # injected bug for mutation testing
            r = home
        actual[r][c] = sid
        misplaced.append(dict(sku_id=sid, row=r, slot=c, replaced=replaced))
        disturbed.add(sid)
    if not misplaced:
        raise RuntimeError("could not place a misplaced facing")

    # ---- price tags -------------------------------------------------------------
    tags = []
    for b in blocks:
        s = BY_ID[b["sku_id"]]
        tags.append(dict(sku_id=s.sku_id, row=b["row"], slot=b["start"], price_list=s.price,
                         price_shown=s.price, mismatch=False))
    for t in rng.sample(tags, rng.randint(*cfg["n_price"])):
        p = t["price_list"]
        delta = rng.choice([-1, 1]) * max(2, int(round(p * rng.choice([0.1, 0.15, 0.2, 0.25]))))
        if p + delta <= 0:
            delta = abs(delta)
        if "price_not_applied" not in faults:
            t["price_shown"] = p + delta
        t["mismatch"] = True

    return dict(
        scene_id=scene_id, seed=seed, difficulty=difficulty, rows=n_rows, slots_per_row=n_slots,
        config=cfg, skus=present, planogram=planogram, blocks=blocks, actual=actual,
        oos=sorted(oos), low_stock=sorted(low), misplaced=misplaced, tags=tags,
    )


def facing_counts(scene: dict) -> dict[str, int]:
    counts = {s: 0 for s in scene["skus"]}
    for row in scene["actual"]:
        for sid in row:
            if sid:
                counts[sid] = counts.get(sid, 0) + 1
    return counts
