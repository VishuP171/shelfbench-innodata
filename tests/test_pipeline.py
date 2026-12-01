"""Fast end-to-end checks (about 15 s): python -m pytest -q"""
import json

import pytest

from shelfbench.audit import audit_dataset
from shelfbench.generate import generate, load_tasks
from shelfbench.models import make_model
from shelfbench.scoring import nop_answer, parse_json, score
from shelfbench.tasks import TASK_TYPES
from shelfbench.validate import mutants


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    d = tmp_path_factory.mktemp("sb")
    generate(d, scenes_per_level=2, seed=123, quiet=True)
    return d


def test_every_scene_has_all_six_task_types(data):
    tasks = load_tasks(data)
    assert len(tasks) == 6 * 6
    by_scene = {}
    for t in tasks:
        by_scene.setdefault(t["scene_id"], set()).add(t["type"])
    assert all(v == set(TASK_TYPES) for v in by_scene.values())


def test_pixel_audit_passes(data):
    bad = [r for r in audit_dataset(data) if not r["ok"]]
    assert not bad, bad


def test_oracle_one_nop_zero(data):
    for t in load_tasks(data):
        assert score(t, t["answer"])["score"] == 1.0, t["task_id"]
        assert score(t, nop_answer(t))["score"] == 0.0, t["task_id"]


def test_mutants_lose_points(data):
    for t in load_tasks(data):
        for name, ans in mutants(t):
            assert score(t, ans)["score"] < 1.0, (t["task_id"], name)


def test_determinism(tmp_path, data):
    m1 = json.loads((data / "manifest.json").read_text())
    m2 = generate(tmp_path, scenes_per_level=2, seed=123, quiet=True)
    assert m1["image_sha256"] == m2["image_sha256"]
    assert m1["tasks_sha256"] == m2["tasks_sha256"]


def test_fault_is_caught(tmp_path):
    generate(tmp_path, scenes_per_level=1, seed=5, faults=frozenset({"drop_facing_render"}), quiet=True)
    assert any(not r["ok"] for r in audit_dataset(tmp_path))


@pytest.mark.parametrize("text", ['{"count": 4}', '```json\n{"count": 4}\n```', 'Answer: {"count": "4"} done'])
def test_parser(text):
    obj, err = parse_json(text)
    assert err is None and score({"type": "facing_count", "answer": {"count": 4}}, obj)["score"] == 1.0


def test_cv_baseline_runs(data):
    m = make_model("cv_baseline")
    for t in load_tasks(data)[:6]:
        score(t, m.predict(t, str(data / t["image"])))
