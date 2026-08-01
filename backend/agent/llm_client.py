"""
A minimal client for a small, locally-hosted LLM used purely as a
*router* (deciding which subagent/tool to call, and narrating what
happened) -- never for actually computing cube moves.

Works with any OpenAI-compatible chat-completions endpoint, which
includes Ollama (e.g. `ollama serve`, exposing
http://localhost:11434/v1/chat/completions) and llama.cpp's server mode.
Configure via environment variables:

  LLM_BASE_URL   e.g. http://localhost:11434/v1   (default)
  LLM_MODEL      e.g. llama3.2:3b or phi3:mini     (default: "llama3.2")
  LLM_API_KEY    only needed for hosted providers   (default: "ollama")

If no server is reachable, is_available() returns False and the
orchestrator falls back to a rule-based policy -- the whole system works
end to end without any LLM configured at all.
"""
from __future__ import annotations
import json
import os
import urllib.request
import urllib.error

BASE_URL = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
MODEL = os.environ.get("LLM_MODEL", "llama3.2")
API_KEY = os.environ.get("LLM_API_KEY", "ollama")

_availability_cache: bool | None = None


def is_available(timeout: float = 1.5) -> bool:
    global _availability_cache
    if _availability_cache is not None:
        return _availability_cache
    try:
        req = urllib.request.Request(BASE_URL.rstrip("/") + "/models",
                                      headers={"Authorization": f"Bearer {API_KEY}"})
        urllib.request.urlopen(req, timeout=timeout)
        _availability_cache = True
    except Exception:
        _availability_cache = False
    return _availability_cache


def chat(messages: list[dict], tools: list[dict] | None = None, timeout: float = 30.0) -> dict:
    """Returns the assistant message dict (may include 'tool_calls')."""
    body = {"model": MODEL, "messages": messages, "temperature": 0.2}
    if tools:
        body["tools"] = tools
    req = urllib.request.Request(
        BASE_URL.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]
