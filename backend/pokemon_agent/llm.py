"""Thin Ollama client.

Phase 1 only needs a 'ping' round-trip. We keep this small and swappable so
later phases can plug in tool-calling without rewriting the surface.
"""
from __future__ import annotations

from typing import Any

import httpx

from .config import OLLAMA_HOST, OLLAMA_MODEL


class OllamaUnavailable(Exception):
    """Raised when the Ollama daemon is not reachable."""


async def ping(timeout: float = 5.0) -> dict[str, Any]:
    """Confirm the Ollama daemon is reachable and report which models are local."""
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.get(f"{OLLAMA_HOST}/api/tags")
            r.raise_for_status()
            data = r.json()
    except httpx.HTTPError as e:
        raise OllamaUnavailable(str(e)) from e

    models = [m.get("name") for m in data.get("models", [])]
    return {
        "host": OLLAMA_HOST,
        "configured_model": OLLAMA_MODEL,
        "configured_model_present": OLLAMA_MODEL in models,
        "available_models": models,
    }


async def generate(prompt: str, *, model: str | None = None, timeout: float = 60.0) -> str:
    """One-shot completion. Returns the response text."""
    payload = {
        "model": model or OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
    }
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(f"{OLLAMA_HOST}/api/generate", json=payload)
            r.raise_for_status()
            data = r.json()
    except httpx.HTTPError as e:
        raise OllamaUnavailable(str(e)) from e
    return data.get("response", "")
