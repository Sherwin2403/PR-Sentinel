"""Thin wrapper around the local Ollama server.

Configure with environment variables:
  PR_SENTINEL_MODEL   model tag (default qwen2.5-coder:1.5b-instruct)
  OLLAMA_HOST         server URL (default http://localhost:11434)
  PR_SENTINEL_TIMEOUT request timeout in seconds (default 120)
"""

from __future__ import annotations

import os

from ollama import Client

from .prompts import SYSTEM_PROMPT

MODEL_NAME = os.getenv("PR_SENTINEL_MODEL", "qwen2.5-coder:1.5b-instruct")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
TIMEOUT = float(os.getenv("PR_SENTINEL_TIMEOUT", "120"))

_client: Client | None = None


def get_client() -> Client:
    global _client
    if _client is None:
        _client = Client(host=OLLAMA_HOST, timeout=TIMEOUT)
    return _client


def generate_response(prompt: str, schema: dict | None = None, seed: int = 42,
                      max_tokens: int = 1536) -> str:
    response = get_client().chat(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        format=schema,
        options={
            "temperature": 0,
            "seed": seed,          # reproducible output for the demo
            "num_ctx": 8192,
            "num_predict": max_tokens,
        },
    )
    return response.message.content
