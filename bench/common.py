"""Shared helpers: client, key loading, usage extraction, pricing."""
import json
import os
import time
from pathlib import Path

from dotenv import dotenv_values
from google import genai

ROOT = Path(__file__).parent
ENV_FILE = ROOT.parent / ".env"  # optional; GEMINI_API_KEY in the environment also works

# List prices per 1M tokens (Gemini API pricing page, checked Nov 24 2026).
PRICES = {
    "gemini-4-hydrogen": {"input": 1.50, "cached": 0.075, "output": 7.50},
    "gemini-4-neon": {"input": 3.00, "cached": 0.15, "output": 15.00},
}


def client():
    """Gemini client on v1beta, where the Interactions API and tool retrieval live."""
    key = os.environ.get("GEMINI_API_KEY") or dotenv_values(ENV_FILE).get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("Set GEMINI_API_KEY in your environment or in a .env file at the repo root.")
    return genai.Client(api_key=key, http_options={"api_version": "v1beta"})


def to_dict(obj):
    if obj is None:
        return None
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json", exclude_none=True)
    return obj


def usage(interaction):
    """Return a flat usage dict from an interaction."""
    u = to_dict(getattr(interaction, "usage", None)) or {}
    return {
        "input": u.get("total_input_tokens", 0) or 0,
        "cached": u.get("total_cached_tokens", 0) or 0,
        "output": u.get("total_output_tokens", 0) or 0,
        "thought": u.get("total_thought_tokens", 0) or 0,
        "tool_use": u.get("total_tool_use_tokens", 0) or 0,
        "raw": u,
    }


def cost(model, u):
    p = PRICES[model]
    billed_in = u["input"] - u["cached"] + u["tool_use"]
    out = u["output"] + u["thought"]
    return (billed_in * p["input"] + u["cached"] * p["cached"] + out * p["output"]) / 1e6


def add_usage(a, b):
    return {k: a.get(k, 0) + b.get(k, 0) for k in ("input", "cached", "output", "thought", "tool_use")}


def timed(fn, *a, **kw):
    t = time.perf_counter()
    r = fn(*a, **kw)
    return r, time.perf_counter() - t


def save_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2, default=str))
