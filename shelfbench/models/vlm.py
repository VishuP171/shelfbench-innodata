"""Vision-language model adapters (standard library only: urllib + json).

Specs accepted by `make_model`:
  gemini:<model>       GEMINI_API_KEY (or GOOGLE_API_KEY)
  openai:<model>       OPENAI_API_KEY, optional OPENAI_BASE_URL for any OpenAI-compatible server
                       (OpenRouter, Groq, Together, vLLM, Ollama, LM Studio ...)
  anthropic:<model>    ANTHROPIC_API_KEY
"""
from __future__ import annotations

import base64
import json
import os
import random
import time
import urllib.error
import urllib.request

SYSTEM = "You are a precise retail shelf auditor. Follow the output format exactly."


class APIError(RuntimeError):
    pass


def _post(url, headers, body, timeout=120):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="replace")[:600]
        raise APIError(f"HTTP {e.code}: {msg}") from None


def _b64(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


class VLM:
    def __init__(self, provider: str, model: str, max_retries: int = 5):
        self.provider, self.model, self.max_retries = provider, model, max_retries
        self.name = f"{provider}:{model}"
        self.usage = {"input_tokens": 0, "output_tokens": 0}
        self._temp_ok = True
        if provider == "gemini":
            self.key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
            var = "GEMINI_API_KEY"
        elif provider == "openai":
            self.key = os.environ.get("OPENAI_API_KEY")
            self.base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
            var = "OPENAI_API_KEY"
        elif provider == "anthropic":
            self.key = os.environ.get("ANTHROPIC_API_KEY")
            var = "ANTHROPIC_API_KEY"
        else:
            raise ValueError(f"unknown provider {provider}")
        if not self.key:
            raise SystemExit(f"Set the {var} environment variable to use {self.name}")

    # ------------------------------------------------------------------ providers
    def _gemini(self, prompt, img):
        base = os.environ.get("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        url = f"{base}/models/{self.model}:generateContent"
        body = {"systemInstruction": {"parts": [{"text": SYSTEM}]},
                "contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": "image/jpeg", "data": img}},
                                                        {"text": prompt}]}],
                "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}
        r = _post(url, {"x-goog-api-key": self.key}, body)
        u = r.get("usageMetadata", {})
        self.usage["input_tokens"] += u.get("promptTokenCount", 0)
        self.usage["output_tokens"] += u.get("candidatesTokenCount", 0)
        parts = r.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))

    def _openai(self, prompt, img):
        body = {"model": self.model,
                "messages": [{"role": "system", "content": SYSTEM},
                             {"role": "user", "content": [
                                 {"type": "text", "text": prompt},
                                 {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img}"}}]}]}
        if self._temp_ok:
            body["temperature"] = 0
        try:
            r = _post(f"{self.base}/chat/completions", {"Authorization": f"Bearer {self.key}"}, body)
        except APIError as e:
            if "temperature" in body and "temperature" in str(e):
                self._temp_ok = False          # some reasoning models reject temperature
                return self._openai(prompt, img)
            raise
        u = r.get("usage", {})
        self.usage["input_tokens"] += u.get("prompt_tokens", 0)
        self.usage["output_tokens"] += u.get("completion_tokens", 0)
        return r["choices"][0]["message"].get("content") or ""

    def _anthropic(self, prompt, img):
        body = {"model": self.model, "max_tokens": 1024, "system": SYSTEM,
                "messages": [{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": img}},
                    {"type": "text", "text": prompt}]}]}
        if self._temp_ok:
            body["temperature"] = 0
        try:
            base = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
            r = _post(f"{base}/v1/messages",
                      {"x-api-key": self.key, "anthropic-version": "2023-06-01"}, body)
        except APIError as e:
            if "temperature" in body and "temperature" in str(e):
                self._temp_ok = False
                return self._anthropic(prompt, img)
            raise
        u = r.get("usage", {})
        self.usage["input_tokens"] += u.get("input_tokens", 0)
        self.usage["output_tokens"] += u.get("output_tokens", 0)
        return "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text")

    # ------------------------------------------------------------------ public
    def predict_raw(self, task: dict, image_path: str) -> str:
        img = _b64(image_path)
        fn = {"gemini": self._gemini, "openai": self._openai, "anthropic": self._anthropic}[self.provider]
        delay = 4.0
        for attempt in range(self.max_retries + 1):
            try:
                return fn(task["prompt"], img)
            except (APIError, urllib.error.URLError, TimeoutError, ConnectionError) as e:
                retryable = any(c in str(e) for c in ("429", "500", "502", "503", "504", "overloaded", "timed out",
                                                     "RESOURCE_EXHAUSTED", "UNAVAILABLE")) or not isinstance(e, APIError)
                if not retryable or attempt == self.max_retries:
                    raise
                time.sleep(delay + random.uniform(0, 1))
                delay = min(delay * 2, 60)
        return ""
