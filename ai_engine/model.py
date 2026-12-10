"""Thin wrapper around the local Ollama server.

Configure with environment variables:
  PR_SENTINEL_MODEL           model tag (default qwen2.5-coder:14b)
  PR_SENTINEL_FALLBACK_MODEL  used if the main model isn't installed
                              (default qwen2.5-coder:1.5b-instruct; set to "" to disable)
  OLLAMA_HOST                 server URL (default http://localhost:11434)
  PR_SENTINEL_TIMEOUT         request timeout in seconds (default 300)
  PR_SENTINEL_NUM_CTX         context window in tokens (default 8192)
  PR_SENTINEL_KEEP_ALIVE      how long Ollama keeps the model loaded (default 30m)
"""

from __future__ import annotations

import os
import re

from ollama import Client, ResponseError

from .prompts import SYSTEM_PROMPT

MODEL_NAME = os.getenv("PR_SENTINEL_MODEL", "qwen2.5-coder:14b")
FALLBACK_MODEL = os.getenv("PR_SENTINEL_FALLBACK_MODEL", "qwen2.5-coder:1.5b-instruct")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
TIMEOUT = float(os.getenv("PR_SENTINEL_TIMEOUT", "300"))
NUM_CTX = int(os.getenv("PR_SENTINEL_NUM_CTX", "8192"))
KEEP_ALIVE = os.getenv("PR_SENTINEL_KEEP_ALIVE", "30m")

_client: Client | None = None
_active_model: str = MODEL_NAME


def get_client() -> Client:
    global _client
    if _client is None:
        _client = Client(host=OLLAMA_HOST, timeout=TIMEOUT)
    return _client


def active_model() -> str:
    """The model actually in use (the fallback, if the main model isn't installed)."""
    return _active_model


def model_size_billions(name: str | None = None) -> float | None:
    """Parse the parameter count from a tag like 'qwen2.5-coder:14b' -> 14.0."""
    tag = (name or _active_model).split(":")[-1]
    m = re.search(r"(\d+(?:\.\d+)?)b\b", tag, re.I)
    return float(m.group(1)) if m else None


def _chat(model_name: str, prompt: str, schema: dict | None, seed: int, max_tokens: int) -> str:
    response = get_client().chat(
        model=model_name,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        format=schema,
        keep_alive=KEEP_ALIVE,     # stay loaded between reviews: loading 14B takes a while
        options={
            "temperature": 0,
            "seed": seed,          # reproducible output for the demo
            "num_ctx": NUM_CTX,
            "num_predict": max_tokens,
        },
    )
    return response.message.content


def generate_response(prompt: str, schema: dict | None = None, seed: int = 42,
                      max_tokens: int = 1536) -> str:
    global _active_model
    try:
        return _chat(_active_model, prompt, schema, seed, max_tokens)
    except ResponseError as e:
        model_missing = e.status_code == 404 or "not found" in str(e).lower()
        if not (model_missing and FALLBACK_MODEL and _active_model != FALLBACK_MODEL):
            raise
        _active_model = FALLBACK_MODEL   # e.g. a teammate hasn't pulled the 14B model
        return _chat(_active_model, prompt, schema, seed, max_tokens)
