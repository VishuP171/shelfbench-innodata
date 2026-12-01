"""Six task families, each built from one scene's ground truth.

Every family tests a different skill, so the variation is in what the model
has to do, not in how the question is worded:

  facing_count          fine-grained recognition + counting (look-alike pack sizes)
  out_of_stock          reasoning about absence against a reference list
  planogram_compliance  spatial reasoning against a reference layout
  price_check           OCR of small shelf-edge text + comparison with a price list
  share_of_shelf        aggregation across the whole image (brand-level ratio)
  locate                precise localisation on a row/slot grid
"""
from __future__ import annotations

import random

from .catalog import BY_ID
from .scene import facing_counts

TASK_TYPES = ["facing_count", "out_of_stock", "planogram_compliance", "price_check", "share_of_shelf", "locate"]

SKILL = {
    "facing_count": "Recognition + counting",
    "out_of_stock": "Absence detection vs. reference",
    "planogram_compliance": "Spatial compliance vs. layout",
    "price_check": "Small-text OCR + comparison",
    "share_of_shelf": "Whole-image aggregation",
    "locate": "Grid localisation",
}


def _preamble(scene):
    return (
        "You are auditing a photo of a retail shelf unit in a grocery store.\n"
        f"The unit has {scene['rows']} shelf rows, numbered from the top (row 1 = top shelf). "
        f"Each row has {scene['slots_per_row']} equal-width slot positions numbered from the left "
        "(slot 1 = leftmost); an empty gap still counts as a slot position. "
        "A 'unit' or 'facing' is one front-facing product pack. Price tags are on the shelf edge "
        "below the products they describe.\n"
    )


def _planogram_text(scene):
    lines = []
    for r in range(scene["rows"]):
        names = [BY_ID[b["sku_id"]].name for b in scene["blocks"] if b["row"] == r]
        lines.append(f"  Row {r + 1}: " + ", ".join(names))
    return "\n".join(lines)


def _all_names(scene):
    return [BY_ID[s].name for s in scene["skus"]]


def _json_rule(schema):
    return f"\nRespond with ONLY a JSON object, no other text, in exactly this format:\n{schema}"


def build_tasks(scene: dict, image_rel: str, faults: frozenset = frozenset()) -> list[dict]:
    rng = random.Random(f"tasks:{scene['seed']}:{scene['scene_id']}")
    counts = facing_counts(scene)
    pre = _preamble(scene)
    sid = scene["scene_id"]
    disturbed = set(scene["oos"]) | set(scene["low_stock"]) | {m["sku_id"] for m in scene["misplaced"]} | \
        {m["replaced"] for m in scene["misplaced"] if m["replaced"]}
    lookalike_ids = {s for s in scene["skus"] if BY_ID[s].lookalike_of or
                     any(BY_ID[o].lookalike_of == s for o in scene["skus"])}
    tasks = []

    def add(ttype, prompt, answer, schema, **meta):
        tasks.append(dict(task_id=f"{sid}-{ttype}", scene_id=sid, difficulty=scene["difficulty"], type=ttype,
                          skill=SKILL[ttype], image=image_rel, prompt=prompt, answer_schema=schema,
                          answer=answer, meta=meta))

    # 1. facing count ---------------------------------------------------------
    present = [s for s, c in counts.items() if c > 0]
    pool = [s for s in present if s in lookalike_ids] if scene["difficulty"] == "hard" else []
    if not pool:
        pool = [s for s in present if s in disturbed] if rng.random() < 0.6 else present
    pool = pool or present
    target = rng.choice(sorted(pool))
    n = counts[target]
    if "count_off_by_one" in faults:
        n += 1
    schema = '{"count": <integer>}'
    add("facing_count",
        pre + f"\nTask: Count every visible unit of the product \"{BY_ID[target].name}\" anywhere on the shelf, "
        "including units placed on the wrong row. Count only this exact pack size, not other sizes of the "
        "same brand and variant." + _json_rule(schema),
        {"count": n}, schema, target=target, lookalike=target in lookalike_ids)

    # 2. out of stock -----------------------------------------------------------
    schema = '{"out_of_stock": ["<product name>", ...]}'
    add("out_of_stock",
        pre + "\nThe planogram says these products should be on this unit:\n  - " + "\n  - ".join(_all_names(scene)) +
        "\n\nTask: Which of these products are completely out of stock, i.e. have zero units visible anywhere on "
        "the shelf? A product with even one visible unit is NOT out of stock. Use the product names exactly as "
        "listed." + _json_rule(schema),
        {"out_of_stock": sorted(BY_ID[s].name for s in scene["oos"])}, schema)

    # 3. planogram compliance ---------------------------------------------------
    schema = '{"misplaced": [{"product": "<product name>", "row": <integer>}, ...]}'
    add("planogram_compliance",
        pre + "\nPlanogram (products that belong on each row, left to right):\n" + _planogram_text(scene) +
        "\n\nTask: Find every unit that is sitting on a row where it does not belong according to the planogram. "
        "Report the product name and the row number where the stray unit actually is. Ignore empty gaps and "
        "products that are only low on stock." + _json_rule(schema),
        {"misplaced": sorted(({"product": BY_ID[m["sku_id"]].name, "row": m["row"] + 1}
                              for m in scene["misplaced"]), key=lambda x: (x["row"], x["product"]))}, schema)

    # 4. price check -------------------------------------------------------------
    schema = '{"mismatches": [{"product": "<product name>", "tag_price": <integer rupees>}, ...]}'
    plist = "\n".join(f"  - {BY_ID[s].name}: ₹{BY_ID[s].price}" for s in scene["skus"])
    add("price_check",
        pre + "\nOfficial price list:\n" + plist +
        "\n\nTask: Read every shelf-edge price tag and compare its printed price with the official price list. "
        "List each product whose tag shows a different price, together with the price printed on the tag. "
        "Tags remain on the shelf edge even when the product above them is out of stock." + _json_rule(schema),
        {"mismatches": sorted(({"product": BY_ID[t["sku_id"]].name, "tag_price": t["price_shown"]}
                               for t in scene["tags"] if t["mismatch"]), key=lambda x: x["product"])}, schema)

    # 5. share of shelf ------------------------------------------------------------
    total = sum(counts.values())
    by_brand = {}
    for s, c in counts.items():
        by_brand.setdefault(BY_ID[s].brand, []).append(c)
    brands = [b for b, cs in by_brand.items() if sum(cs) > 0]
    multi = [b for b in brands if len(by_brand[b]) >= 2]
    brand = rng.choice(sorted(multi or brands))
    pct = round(100 * sum(by_brand[brand]) / total)
    schema = '{"percent": <integer 0-100>}'
    add("share_of_shelf",
        pre + f"\nTask: What percentage of all product units currently on the shelf belong to the brand "
        f"\"{brand}\"? Count units (facings), not distinct products, across every row and every pack size; "
        "ignore empty gaps. Round to the nearest whole number." + _json_rule(schema),
        {"percent": pct}, schema, brand=brand, brand_units=sum(by_brand[brand]), total_units=total)

    # 6. locate ---------------------------------------------------------------------
    calm = [b for b in scene["blocks"] if b["sku_id"] not in disturbed]
    b = rng.choice(calm) if calm else rng.choice([b for b in scene["blocks"] if b["sku_id"] not in scene["oos"]])
    row = scene["actual"][b["row"]]
    leftmost = min(c for c in range(len(row)) if row[c] == b["sku_id"])
    schema = '{"row": <integer>, "slot": <integer>}'
    add("locate",
        pre + f"\nTask: Locate the product \"{BY_ID[b['sku_id']].name}\" on its home row. Give the row number and "
        "the slot position of its leftmost unit on that row." + _json_rule(schema),
        {"row": b["row"] + 1, "slot": leftmost + 1}, schema, target=b["sku_id"])
    return tasks
