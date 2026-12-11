"""Thin wrapper around the local Ollama server.

Configure with environment variables:
  PR_SENTINEL_MODEL           model tag (default qwen2.5-coder:14b)
  PR_SENTINEL_FALLBACK_MODEL  used if the main model isn't installed
                              (default qwen2.5-coder:1.5b-instruct; set to "" to disable)
  OLLAMA_HOST                 server URL (default http://localhost:11434)
  PR_SENTINEL_TIMEOUT         request timeout in seconds (default 300)
  PR_SENTINEL_NUM_CTX         context window in tokens (default 8192)
  PR_SENTINEL_KEEP_ALIVE      how long Ollama keeps the model loaded (default 30m)
  PR_SENTINEL_WARMUP          load the model when the API starts (default 1; 0 to skip)
  PR_SENTINEL_GPU_LAYERS      how many model layers to put on the GPU (default: Ollama decides).
                              When the model is bigger than the GPU, Ollama is cautious; on an
                              8 GB RTX 4060 with the 14B model, 36 (of 49) writes ~26% faster
                              than its default of 31. Too many spills into shared memory and is
                              slower, so tune per machine.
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
GPU_LAYERS = os.getenv("PR_SENTINEL_GPU_LAYERS", "").strip()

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


def _load_options() -> dict:
    """Options that decide how the model is loaded. Every request must send the same ones:
    if they differ, Ollama reloads the model (~20 s)."""
    opts = {"num_ctx": NUM_CTX}
    if GPU_LAYERS.isdigit():
        opts["num_gpu"] = int(GPU_LAYERS)
    return opts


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
            **_load_options(),
            "temperature": 0,
            "seed": seed,          # reproducible output for the demo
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


def warm_up() -> str | None:
    """Load the model into memory ahead of the first review (loading 14B takes ~40 s).
    Sends an empty request, which makes Ollama load the model without generating
    anything. Returns the model that was loaded, or None if Ollama isn't reachable."""
    global _active_model
    for name in dict.fromkeys([_active_model, FALLBACK_MODEL]):
        if not name:
            continue
        try:
            get_client().generate(model=name, prompt="", keep_alive=KEEP_ALIVE,
                                  options=_load_options())
            _active_model = name
            return name
        except ResponseError as e:
            if not (e.status_code == 404 or "not found" in str(e).lower()):
                return None
        except Exception:
            return None
    return None
