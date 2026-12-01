"""Model registry."""
from __future__ import annotations

import json

from ..scoring import nop_answer


class Oracle:
    """Returns the answer key. Used for the oracle check: must score 1.0."""
    name = "oracle"

    def predict(self, task, image_path):
        return task["answer"]


class Nop:
    """Returns empty answers. Used for the nop check: must score 0.0."""
    name = "nop"

    def predict(self, task, image_path):
        return nop_answer(task)


def make_model(spec: str):
    if spec == "oracle":
        return Oracle()
    if spec == "nop":
        return Nop()
    if spec in ("cv", "cv_baseline"):
        from .cv_baseline import CVBaseline
        return CVBaseline()
    if ":" in spec:
        provider, model = spec.split(":", 1)
        from .vlm import VLM
        return VLM(provider, model)
    raise SystemExit(f"Unknown model '{spec}'. Use oracle | nop | cv_baseline | gemini:<m> | openai:<m> | anthropic:<m>")
