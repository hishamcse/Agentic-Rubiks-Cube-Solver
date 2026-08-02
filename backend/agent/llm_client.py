"""
Client for the small, locally-hosted router LLM -- used purely to decide
*which* subagent to dispatch to (see agent/graph.py's `route` node),
never to compute cube moves.

Built on `langchain_openai.ChatOpenAI`, which works with any
OpenAI-compatible chat-completions endpoint -- including Ollama (e.g.
`ollama serve`, exposing http://localhost:11434/v1) and llama.cpp's
server mode. Configure via environment variables:

  LLM_BASE_URL   e.g. http://localhost:11434/v1   (default)
  LLM_MODEL      e.g. llama3.2:3b or phi3:mini     (default: "llama3.2")
  LLM_API_KEY    only needed for hosted providers   (default: "ollama")

If no server is reachable, is_available() returns False and the graph's
router node falls back to a rule-based policy -- the whole system works
end to end without any LLM configured at all.
"""
from __future__ import annotations
import os
import urllib.request
from langchain_openai import ChatOpenAI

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


_llm: ChatOpenAI | None = None


def get_llm(timeout: float = 15.0) -> ChatOpenAI:
    """Returns a shared ChatOpenAI instance pointed at the configured
    OpenAI-compatible endpoint (Ollama by default)."""
    global _llm
    if _llm is None:
        _llm = ChatOpenAI(
            base_url=BASE_URL,
            api_key=API_KEY,
            model=MODEL,
            temperature=0.2,
            timeout=timeout,
        )
    return _llm
