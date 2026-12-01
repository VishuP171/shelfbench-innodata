"""Pipeline step 2: validation evidence.

Six checks, all automatic:
  1. determinism        - regenerate with the same seed, compare SHA-256 of every image and the task file
  2. pixel audit        - every answer key re-derived from the label mask (audit.py)
  3. oracle matrix      - gold answer scores 1.0 on every task
  4. nop matrix         - empty answer scores 0.0 on every task
  5. answer mutation    - realistic wrong answers must score < 1.0 (scorer sensitivity)
  6. generator mutation - deliberately broken generators/scorers must be caught by checks 2-4
"""
from __future__ import annotations

import copy
import json
import shutil
import tempfile
import time
from pathlib import Path

from .audit import audit_dataset
from .catalog import BY_ID, CATALOG
from .generate import generate, load_tasks
from .scoring import nop_answer, parse_json, score

GENERATOR_FAULTS = {
    "drop_facing_render": "Renderer silently skips drawing one product facing",
    "count_off_by_one": "Answer key for facing_count is off by one",
    "misplace_in_home_row": "Misplaced unit is put back on its own home row (no real violation)",
    "price_not_applied": "Price-tag error is recorded in the key but not printed on the tag",
    "occluder_unbounded": "Occlusion limit disabled: shelf-talker can hide whole products",
}
SCORER_FAULTS = {
    "scorer_always_one": "Scorer returns 1.0 for any answer",
    "scorer_ignores_price": "price_check scorer ignores the tag price, only checks product names",
}


# --------------------------------------------------------------------------- answer mutants
def mutants(task: dict) -> list[tuple[str, dict]]:
    a, t = task["answer"], task["type"]
    other = next(s.name for s in CATALOG if s.name not in json.dumps(a))
    out = []
    if t == "facing_count":
        out += [("count+1", {"count": a["count"] + 1}), ("count-1", {"count": a["count"] - 1})]
    elif t == "out_of_stock":
        out += [("drop_one", {"out_of_stock": a["out_of_stock"][1:]}),
                ("add_wrong", {"out_of_stock": a["out_of_stock"] + [other]})]
    elif t == "planogram_compliance":
        m = a["misplaced"]
        out += [("drop_one", {"misplaced": m[1:]}),
                ("wrong_row", {"misplaced": [dict(m[0], row=m[0]["row"] % 9 + 1)] + m[1:]}),
                ("add_wrong", {"misplaced": m + [{"product": other, "row": 1}]})]
    elif t == "price_check":
        m = a["mismatches"]
        out += [("drop_one", {"mismatches": m[1:]}),
                ("wrong_price", {"mismatches": [dict(m[0], tag_price=m[0]["tag_price"] + 5)] + m[1:]}),
                ("list_price_instead", {"mismatches": [dict(m[0], tag_price=BY_ID[_sid(m[0]['product'])].price)] + m[1:]})]
    elif t == "share_of_shelf":
        out += [("off_by_5", {"percent": a["percent"] + 5}), ("off_by_15", {"percent": a["percent"] - 15})]
    elif t == "locate":
        out += [("wrong_slot", {"row": a["row"], "slot": a["slot"] + 1}),
                ("wrong_row", {"row": a["row"] + 1, "slot": a["slot"]})]
    return out


def _sid(name):
    return next(s.sku_id for s in CATALOG if s.name == name)


def _matrix(tasks, scorer):
    oracle = [scorer(t, t["answer"])["score"] for t in tasks]
    nop = [scorer(t, nop_answer(t))["score"] for t in tasks]
    return dict(oracle_pass=sum(s == 1.0 for s in oracle), nop_pass=sum(s == 0.0 for s in nop), n=len(tasks))


def _broken_scorer(kind):
    def f(task, pred):
        if kind == "scorer_always_one":
            return dict(score=1.0, detail="")
        if kind == "scorer_ignores_price" and task["type"] == "price_check":
            g = {x["product"] for x in task["answer"]["mismatches"]}
            p = {x.get("product") for x in (pred or {}).get("mismatches") or []}
            return dict(score=float(g == p), detail="")
        return score(task, pred)
    return f


def _mutation_kill(tasks, scorer):
    total, killed, survivors = 0, 0, []
    for t in tasks:
        for name, ans in mutants(t):
            total += 1
            if scorer(t, ans)["score"] < 1.0:
                killed += 1
            else:
                survivors.append(f"{t['task_id']}:{name}")
    return total, killed, survivors


# --------------------------------------------------------------------------- main
def validate(data: str | Path, out: str | Path | None = None, fault_scenes: int = 4, log=print) -> dict:
    data = Path(data)
    out = Path(out or data / "validation")
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((data / "manifest.json").read_text())
    tasks = load_tasks(data)
    report = dict(dataset=str(data), n_tasks=len(tasks), n_scenes=manifest["n_scenes"], started=time.ctime())
    t0 = time.time()

    # 1. determinism
    log("[1/6] determinism: regenerating with the same seed ...")
    with tempfile.TemporaryDirectory() as tmp:
        m2 = generate(tmp, manifest["scenes_per_level"], manifest["seed"], levels=manifest["levels"], quiet=True)
    same_imgs = sum(m2["image_sha256"][k] == v for k, v in manifest["image_sha256"].items())
    report["determinism"] = dict(images_identical=same_imgs, images_total=len(manifest["image_sha256"]),
                                 tasks_identical=m2["tasks_sha256"] == manifest["tasks_sha256"])
    log(f"      {same_imgs}/{len(manifest['image_sha256'])} images byte-identical, "
        f"task file identical: {report['determinism']['tasks_identical']}")

    # 2. pixel audit
    log("[2/6] pixel audit: re-deriving every answer key from the label masks ...")
    audit = audit_dataset(data)
    by_check = {}
    for r in audit:
        c = by_check.setdefault(r["check"], [0, 0])
        c[0] += r["ok"]
        c[1] += 1
    report["pixel_audit"] = {k: dict(passed=v[0], total=v[1]) for k, v in by_check.items()}
    report["pixel_audit_failures"] = [r for r in audit if not r["ok"]]
    for k, v in by_check.items():
        log(f"      {k:28} {v[0]}/{v[1]}")

    # 3 + 4. oracle / nop
    log("[3/6] oracle check (gold answers must score 1.0) ...")
    log("[4/6] nop check (empty answers must score 0.0) ...")
    mx = _matrix(tasks, score)
    report["oracle"] = dict(passed=mx["oracle_pass"], total=mx["n"])
    report["nop"] = dict(passed=mx["nop_pass"], total=mx["n"])
    log(f"      oracle {mx['oracle_pass']}/{mx['n']}   nop {mx['nop_pass']}/{mx['n']}")

    # 5. answer mutation
    log("[5/6] answer-mutation testing (wrong answers must lose points) ...")
    total, killed, surv = _mutation_kill(tasks, score)
    report["answer_mutation"] = dict(mutants=total, killed=killed, survivors=surv[:20])
    log(f"      {killed}/{total} mutants killed")

    # 6. generator + scorer mutation (fault injection)
    log("[6/6] fault injection: each deliberately broken pipeline must be caught ...")
    fi = []
    for fault, desc in GENERATOR_FAULTS.items():
        tmp = Path(tempfile.mkdtemp())
        try:
            generate(tmp, fault_scenes, manifest["seed"] + 1000, faults=frozenset({fault}), quiet=True)
            a = audit_dataset(tmp)
            failed = sorted({r["check"] for r in a if not r["ok"]})
            mx2 = _matrix(load_tasks(tmp), score)
            if mx2["oracle_pass"] < mx2["n"]:
                failed.append("oracle")
            if mx2["nop_pass"] < mx2["n"]:
                failed.append("nop")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        fi.append(dict(fault=fault, description=desc, detected=bool(failed), caught_by=failed))
        log(f"      {fault:24} {'CAUGHT' if failed else 'MISSED'} by {', '.join(failed) or '-'}")
    for fault, desc in SCORER_FAULTS.items():
        f = _broken_scorer(fault)
        mx3 = _matrix(tasks, f)
        tot, kil, _ = _mutation_kill(tasks, f)
        failed = []
        if mx3["nop_pass"] < mx3["n"]:
            failed.append("nop")
        if kil < tot:
            failed.append("answer_mutation")
        fi.append(dict(fault=fault, description=desc, detected=bool(failed), caught_by=failed))
        log(f"      {fault:24} {'CAUGHT' if failed else 'MISSED'} by {', '.join(failed) or '-'}")
    report["fault_injection"] = fi

    # parser robustness
    samples = ['{"count": 3}', '```json\n{"count": 3}\n```', 'Sure! Here is the answer: {"count": 3} hope it helps',
               '{"count": "3 units"}']
    report["parser_selftest"] = all(score({"type": "facing_count", "answer": {"count": 3}}, parse_json(s)[0])["score"] == 1
                                    for s in samples)

    ok = (report["determinism"]["images_identical"] == report["determinism"]["images_total"]
          and report["determinism"]["tasks_identical"] and not report["pixel_audit_failures"]
          and mx["oracle_pass"] == mx["n"] and mx["nop_pass"] == mx["n"] and killed == total
          and all(f["detected"] for f in fi) and report["parser_selftest"])
    report["all_passed"] = ok
    report["seconds"] = round(time.time() - t0, 1)
    (out / "validation_report.json").write_text(json.dumps(report, indent=1))
    (out / "validation_report.md").write_text(_markdown(report))
    log(f"\nVALIDATION {'PASSED' if ok else 'FAILED'} in {report['seconds']}s -> {out / 'validation_report.md'}")
    return report


def _markdown(r: dict) -> str:
    L = ["# ShelfBench validation report", "",
         f"Dataset: `{r['dataset']}` - {r['n_scenes']} scenes, {r['n_tasks']} tasks. "
         f"Overall: **{'PASSED' if r['all_passed'] else 'FAILED'}** ({r['seconds']} s).", "",
         "| Check | Result |", "|---|---|"]
    d = r["determinism"]
    L.append(f"| Determinism (same seed, byte-identical images) | {d['images_identical']}/{d['images_total']} images, "
             f"task file {'identical' if d['tasks_identical'] else 'DIFFERENT'} |")
    for k, v in r["pixel_audit"].items():
        L.append(f"| Pixel audit: `{k}` | {v['passed']}/{v['total']} |")
    L.append(f"| Oracle (gold answer scores 1.0) | {r['oracle']['passed']}/{r['oracle']['total']} |")
    L.append(f"| Nop (empty answer scores 0.0) | {r['nop']['passed']}/{r['nop']['total']} |")
    am = r["answer_mutation"]
    L.append(f"| Answer mutation (wrong answers lose points) | {am['killed']}/{am['mutants']} killed |")
    L.append(f"| Parser self-test (fenced / chatty JSON) | {'pass' if r['parser_selftest'] else 'FAIL'} |")
    L += ["", "## Fault injection (mutation testing of the pipeline itself)", "",
          "Each row deliberately breaks one part of the generator or scorer, regenerates data, and re-runs the "
          "checks. A fault counts as caught when at least one check fails.", "",
          "| Injected fault | What it breaks | Caught? | Caught by |", "|---|---|---|---|"]
    for f in r["fault_injection"]:
        L.append(f"| `{f['fault']}` | {f['description']} | {'yes' if f['detected'] else '**NO**'} | "
                 f"{', '.join(f['caught_by']) or '-'} |")
    if r["pixel_audit_failures"]:
        L += ["", "## Audit failures", ""] + [f"- {x['scene_id']} {x['check']}: {x['detail']}"
                                              for x in r["pixel_audit_failures"][:50]]
    return "\n".join(L) + "\n"
