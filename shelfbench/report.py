"""Pipeline step 4: aggregate predictions into findings (tables, charts, failure gallery)."""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from .tasks import SKILL, TASK_TYPES  # noqa: E402

LEVELS = ["easy", "medium", "hard"]
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
SEQ = LinearSegmentedColormap.from_list("seq", ["#eaf2fc", "#9cc3f0", "#257de0", "#0d3f78"])
VALIDATION_AGENTS = {"oracle", "nop"}

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID,
                     "axes.labelcolor": TEXT2, "xtick.color": TEXT2, "ytick.color": TEXT2,
                     "axes.spines.top": False, "axes.spines.right": False})


def load(data: Path) -> dict[str, list[dict]]:
    out = {}
    for f in sorted((data / "predictions").glob("*.jsonl")):
        last = {}
        for l in open(f, encoding="utf-8"):
            r = json.loads(l)
            prev = last.get(r["task_id"])
            if prev is None or not (r["error"] or "").startswith("API") or (prev["error"] or "").startswith("API"):
                last[r["task_id"]] = r
        if last:
            out[next(iter(last.values()))["model"]] = list(last.values())
    return out


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def _style(ax, title):
    ax.set_title(title, loc="left", color=TEXT, fontsize=12, fontweight="bold", pad=12)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def chart_by_type(models, res, path):
    fig, ax = plt.subplots(figsize=(10, 4.6), dpi=150)
    n = len(models)
    w = 0.8 / n
    for i, m in enumerate(models):
        vals = [mean(r["score"] for r in res[m] if r["type"] == t) * 100 for t in TASK_TYPES]
        xs = [k + (i - (n - 1) / 2) * w for k in range(len(TASK_TYPES))]
        bars = ax.bar(xs, vals, w * 0.92, color=SERIES[i % 8], label=m, edgecolor="white", linewidth=1)
        if n <= 3:
            for x, v in zip(xs, vals):
                ax.text(x, v + 1.5, f"{v:.0f}", ha="center", va="bottom", fontsize=8, color=TEXT2)
    ax.set_xticks(range(len(TASK_TYPES)))
    ax.set_xticklabels([t.replace("_", "\n") for t in TASK_TYPES])
    ax.set_ylim(0, 108)
    ax.set_ylabel("Mean score (%)")
    _style(ax, "Score by task type")
    if n > 1:
        ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=min(n, 4))
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def chart_by_difficulty(models, res, path):
    fig, ax = plt.subplots(figsize=(6.4, 4.2), dpi=150)
    for i, m in enumerate(models):
        vals = [mean(r["score"] for r in res[m] if r["difficulty"] == d) * 100 for d in LEVELS]
        ax.plot(LEVELS, vals, color=SERIES[i % 8], linewidth=2, marker="o", markersize=8,
                markeredgecolor="white", markeredgewidth=2, label=m)
        if len(models) <= 4:
            ax.annotate(f"{m}  {vals[-1]:.0f}", (2, vals[-1]), xytext=(8, 0), textcoords="offset points",
                        va="center", fontsize=8, color=TEXT)
    ax.set_ylim(0, 105)
    ax.set_xlim(-0.2, 2.9)
    ax.set_ylabel("Mean score (%)")
    _style(ax, "Score falls as photo conditions get harder")
    if len(models) > 1:
        ax.legend(frameon=False, loc="lower left", fontsize=8)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def chart_heatmap(models, res, path):
    fig, axes = plt.subplots(1, len(models), figsize=(max(6.8, 3.4 * len(models) + 2.2), 4.4), dpi=150, squeeze=False)
    for ax, m in zip(axes[0], models):
        grid = [[mean(r["score"] for r in res[m] if r["type"] == t and r["difficulty"] == d) * 100 for d in LEVELS]
                for t in TASK_TYPES]
        ax.imshow(grid, cmap=SEQ, vmin=0, vmax=100, aspect="auto")
        for y, row in enumerate(grid):
            for x, v in enumerate(row):
                ax.text(x, y, "-" if v != v else f"{v:.0f}", ha="center", va="center", fontsize=9,
                        color="white" if v == v and v > 55 else TEXT)
        ax.set_xticks(range(3))
        ax.set_xticklabels(LEVELS)
        ax.set_yticks(range(len(TASK_TYPES)))
        ax.set_yticklabels(TASK_TYPES if ax is axes[0][0] else [])
        ax.set_title(m, fontsize=10, color=TEXT, loc="left")
        for s in ax.spines.values():
            s.set_visible(False)
        ax.tick_params(length=0)
    fig.suptitle("Mean score (%) by task type and difficulty", x=0.02, ha="left", fontweight="bold", color=TEXT)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def findings(models, res) -> list[str]:
    """Plain-language headline findings computed from the numbers."""
    F = []
    for m in models:
        rs = res[m]
        overall = mean(r["score"] for r in rs) * 100
        by_t = {t: mean(r["score"] for r in rs if r["type"] == t) * 100 for t in TASK_TYPES}
        by_d = {d: mean(r["score"] for r in rs if r["difficulty"] == d) * 100 for d in LEVELS}
        best, worst = max(by_t, key=by_t.get), min(by_t, key=by_t.get)
        drop = {t: mean(r["score"] for r in rs if r["type"] == t and r["difficulty"] == "easy") * 100 -
                mean(r["score"] for r in rs if r["type"] == t and r["difficulty"] == "hard") * 100 for t in TASK_TYPES}
        fragile = max(drop, key=lambda t: drop[t] if drop[t] == drop[t] else -1)
        F.append(f"**{m}** - overall {overall:.0f}%. Strongest: *{best}* ({by_t[best]:.0f}%, {SKILL[best].lower()}). "
                 f"Weakest: *{worst}* ({by_t[worst]:.0f}%, {SKILL[worst].lower()}). Easy -> hard: "
                 f"{by_d['easy']:.0f}% -> {by_d['hard']:.0f}%; the biggest drop is on *{fragile}* ({drop[fragile]:.0f} points).")
        la = [r for r in rs if r["type"] == "facing_count" and r.get("lookalike")]
        nl = [r for r in rs if r["type"] == "facing_count" and not r.get("lookalike")]
        if la and nl:
            F.append(f"  - Look-alike pack sizes: counting accuracy {mean(r['score'] for r in la) * 100:.0f}% when a "
                     f"same-brand, same-colour pack size is on the shelf vs {mean(r['score'] for r in nl) * 100:.0f}% otherwise.")
        cnt = [r["abs_error"] for r in rs if r["type"] == "facing_count" and r.get("abs_error") is not None]
        if cnt:
            wrong = [r for r in rs if r["type"] == "facing_count" and r["score"] < 1 and r.get("abs_error")]
            over = 0
            for r in wrong:
                try:
                    _, p, _, _, g = r["detail"].split()
                    over += int(p) > int(g)
                except ValueError:
                    pass
            F.append(f"  - Counting error: mean absolute error {mean(cnt):.2f} units; {over} of {len(wrong)} "
                     "wrong counts were over-counts.")
        fmt = sum(1 for r in rs if (r["error"] or "").startswith("FORMAT"))
        api = sum(1 for r in rs if (r["error"] or "").startswith("API"))
        if fmt or api:
            F.append(f"  - Reliability: {fmt} replies were not valid JSON, {api} API errors (scored 0).")
    if len(models) > 1:
        for t in TASK_TYPES:
            sc = {m: mean(r["score"] for r in res[m] if r["type"] == t) * 100 for m in models}
            b = max(sc, key=sc.get)
            F.append(f"- *{t}*: best is {b} ({sc[b]:.0f}%)" +
                     "".join(f"; {m} {v:.0f}%" for m, v in sc.items() if m != b))
    return F


def report(data, out=None, log=print) -> Path:
    data = Path(data)
    out = Path(out or data / "report")
    out.mkdir(parents=True, exist_ok=True)
    res_all = load(data)
    models = [m for m in res_all if m not in VALIDATION_AGENTS]
    if not models:
        raise SystemExit("No model predictions found. Run `python -m shelfbench eval --model cv_baseline` first.")
    res = {m: res_all[m] for m in models}
    # restrict to tasks every model answered, so the comparison is fair
    common = set.intersection(*[{r["task_id"] for r in res[m]} for m in models])
    res = {m: [r for r in res[m] if r["task_id"] in common] for m in models}

    with open(out / "results.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["model", "task_type", "difficulty", "n", "mean_score"])
        for m in models:
            for t in TASK_TYPES:
                for d in LEVELS:
                    xs = [r["score"] for r in res[m] if r["type"] == t and r["difficulty"] == d]
                    if xs:
                        w.writerow([m, t, d, len(xs), round(mean(xs), 4)])
    chart_by_type(models, res, out / "fig_by_type.png")
    chart_by_difficulty(models, res, out / "fig_by_difficulty.png")
    chart_heatmap(models, res, out / "fig_heatmap.png")

    L = ["# ShelfBench findings", "",
         f"{len(common)} tasks answered by every model ({', '.join(models)}). Scores are 0-100; "
         "see docs/TECHNICAL.md for how each task type is scored.", "", "## Headline findings", ""]
    L += findings(models, res)
    L += ["", "![Score by task type](fig_by_type.png)", "", "![Score by difficulty](fig_by_difficulty.png)", "",
          "![Heatmap](fig_heatmap.png)", "", "## Scores by task type", "",
          "| Task type | Skill tested | " + " | ".join(models) + " |", "|---|---|" + "---|" * len(models)]
    for t in TASK_TYPES:
        L.append(f"| {t} | {SKILL[t]} | " + " | ".join(f"{mean(r['score'] for r in res[m] if r['type'] == t) * 100:.0f}"
                                                     for m in models) + " |")
    L.append("| **overall** | | " + " | ".join(f"**{mean(r['score'] for r in res[m]) * 100:.0f}**" for m in models) + " |")
    L += ["", "## Scores by difficulty", "", "| Difficulty | " + " | ".join(models) + " |", "|---|" + "---|" * len(models)]
    for d in LEVELS:
        L.append(f"| {d} | " + " | ".join(f"{mean(r['score'] for r in res[m] if r['difficulty'] == d) * 100:.0f}"
                                         for m in models) + " |")
    lat = {m: mean(r["latency_s"] for r in res[m]) for m in models}
    L += ["", "## Cost of a run", "", "| Model | Mean latency per task (s) |", "|---|---|"] + \
         [f"| {m} | {lat[m]:.2f} |" for m in models]
    L += ["", "## Failure gallery", "",
          "The lowest-scoring answers per model and task type (open the image to see why).", ""]
    for m in models:
        L.append(f"### {m}")
        for t in TASK_TYPES:
            bad = sorted([r for r in res[m] if r["type"] == t and r["score"] < 1], key=lambda r: (r["score"], r["task_id"]))[:2]
            for r in bad:
                why = r["error"] or r["detail"]
                L.append(f"- `{r['task_id']}` ({r['difficulty']}, score {r['score']:.2f}) - {why} - "
                         f"[image](../images/{r['scene_id']}.jpg)")
        L.append("")
    (out / "findings.md").write_text("\n".join(L) + "\n")
    log(f"report -> {out / 'findings.md'}")
    return out / "findings.md"
