"""Scorers. Every scorer returns a value in [0, 1].

Design rules (checked by the validation matrix):
  * the ground-truth answer scores exactly 1.0  (oracle check)
  * an empty / null answer scores exactly 0.0   (nop check; every task has a non-empty key)
  * any single realistic mistake scores < 1.0  (mutation check)
"""
from __future__ import annotations

import json
import re

from .catalog import resolve_name


# --------------------------------------------------------------------------- parsing
def parse_json(text):
    """Extract the first JSON object from a model reply. Returns (obj, error)."""
    if isinstance(text, dict):
        return text, None
    if text is None:
        return None, "empty response"
    s = str(text).strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", s, re.S)
    if fence:
        s = fence.group(1)
    else:
        i, j = s.find("{"), s.rfind("}")
        if i == -1 or j == -1:
            return None, "no JSON object found"
        s = s[i: j + 1]
    try:
        obj = json.loads(s)
    except json.JSONDecodeError as e:
        return None, f"invalid JSON: {e.msg}"
    if not isinstance(obj, dict):
        return None, "JSON is not an object"
    return obj, None


def _int(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return int(round(v))
    m = re.search(r"-?\d+(\.\d+)?", str(v))
    return int(round(float(m.group()))) if m else None


def _f1(pred: set, gold: set) -> float:
    if not gold and not pred:
        return 1.0
    if not gold or not pred:
        return 0.0
    tp = len(pred & gold)
    if tp == 0:
        return 0.0
    p, r = tp / len(pred), tp / len(gold)
    return 2 * p * r / (p + r)


def _names(items):
    out = set()
    for x in items or []:
        sid = resolve_name(x if not isinstance(x, dict) else x.get("product"))
        out.add(sid or f"?{x}")
    return out


# --------------------------------------------------------------------------- scorers
def score(task: dict, pred) -> dict:
    """Return dict(score, detail). `pred` is a parsed dict or None."""
    t, gold = task["type"], task["answer"]
    pred = pred if isinstance(pred, dict) else {}

    if t == "facing_count":
        p = _int(pred.get("count"))
        if p is None:
            return dict(score=0.0, detail="no count")
        return dict(score=1.0 if p == gold["count"] else 0.0, detail=f"pred {p} vs gold {gold['count']}",
                    abs_error=abs(p - gold["count"]))

    if t == "out_of_stock":
        g, p = _names(gold["out_of_stock"]), _names(pred.get("out_of_stock"))
        return dict(score=_f1(p, g), detail=f"pred {sorted(p)} vs gold {sorted(g)}")

    if t == "planogram_compliance":
        g = {(resolve_name(x["product"]), int(x["row"])) for x in gold["misplaced"]}
        p = set()
        for x in pred.get("misplaced") or []:
            if isinstance(x, dict):
                p.add((resolve_name(x.get("product")) or f"?{x.get('product')}", _int(x.get("row"))))
        return dict(score=_f1(p, g), detail=f"pred {sorted(map(str, p))} vs gold {sorted(map(str, g))}")

    if t == "price_check":
        g = {(resolve_name(x["product"]), int(x["tag_price"])) for x in gold["mismatches"]}
        p = set()
        for x in pred.get("mismatches") or []:
            if isinstance(x, dict):
                p.add((resolve_name(x.get("product")) or f"?{x.get('product')}", _int(x.get("tag_price"))))
        return dict(score=_f1(p, g), detail=f"pred {sorted(map(str, p))} vs gold {sorted(map(str, g))}")

    if t == "share_of_shelf":
        p = _int(pred.get("percent"))
        if p is None:
            return dict(score=0.0, detail="no percent")
        err = abs(p - gold["percent"])
        # full credit within 2 points, linear decay to 0 at 10 points
        s = 1.0 if err <= 2 else max(0.0, 1 - (err - 2) / 8)
        return dict(score=round(s, 4), detail=f"pred {p} vs gold {gold['percent']}", abs_error=err)

    if t == "locate":
        r, c = _int(pred.get("row")), _int(pred.get("slot"))
        row_ok = r == gold["row"]
        slot_ok = row_ok and c == gold["slot"]
        return dict(score=0.5 * row_ok + 0.5 * slot_ok, detail=f"pred ({r},{c}) vs gold ({gold['row']},{gold['slot']})")

    raise ValueError(f"unknown task type {t}")


def nop_answer(task: dict) -> dict:
    """The 'do nothing' answer used by the nop agent: empty lists / nulls."""
    return {"facing_count": {"count": None}, "out_of_stock": {"out_of_stock": []},
            "planogram_compliance": {"misplaced": []}, "price_check": {"mismatches": []},
            "share_of_shelf": {"percent": None}, "locate": {"row": None, "slot": None}}[task["type"]]
