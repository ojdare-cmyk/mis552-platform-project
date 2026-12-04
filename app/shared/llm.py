"""One model gateway for every feature: recorded-run cache, live calls, and the cost log (Ch. 7 cost note).

    result = llm.call("triage_labeler", messages, schema=MyPydanticModel)     # structured output
    result = llm.call("booking_agent", messages, tools=TOOL_SPECS)            # function calling

Order: replay from cache/<feature>.json if this exact request was recorded, else call the model if
OPENAI_API_KEY is set (and record it), else raise NoModel so the feature uses its offline fallback.
Callers redact user text before building messages (governance.redact), so the cache never stores PII.

The cache key is a hash of the model, the messages, the schema name and the tool specs, so changing a
prompt automatically stops old recordings from replaying. Recorded runs keep their token usage, so the
cost note can be computed from them in cached mode too.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

MODEL = os.environ.get("FIXFAIR_MODEL", "gpt-4o-mini")
CACHE_DIR = Path(__file__).resolve().parents[2] / "cache"
# USD per 1M tokens (input, output). gpt-4o-mini list price; update if the model changes.
PRICES = {"gpt-4o-mini": (0.15, 0.60), "gpt-4o": (2.50, 10.00), "gpt-4.1-mini": (0.40, 1.60)}

COST_LOG: list[dict] = []          # every call this process made or replayed, newest last


class NoModel(Exception):
    """No recording and no API key: the caller should use its offline fallback."""


class ModelFailed(NoModel, RuntimeError):
    """The live call errored, timed out, was refused or could not be read: fall back instead of crashing the page."""


@dataclass
class Result:
    content: str | None = None                       # assistant text
    parsed: dict | None = None                       # structured output, as a plain dict
    tool_calls: list[dict] = field(default_factory=list)   # [{"id", "name", "arguments": dict}]
    usage: dict = field(default_factory=dict)        # {"input": n, "output": n}
    source: str = ""                                 # "live" | "cached"


def live() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY"))


def cost_usd(usage: dict, model: str = MODEL) -> float:
    pin, pout = PRICES.get(model, PRICES["gpt-4o-mini"])
    return usage.get("input", 0) / 1e6 * pin + usage.get("output", 0) / 1e6 * pout


def _key(model, messages, schema, tools) -> str:
    blob = json.dumps({"m": model, "msgs": messages, "schema": getattr(schema, "__name__", None),
                       "schema_def": schema.model_json_schema() if schema else None, "tools": tools},
                      sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


def _cache_file(feature: str) -> Path:
    return CACHE_DIR / f"{feature}.json"


def _read(feature: str) -> dict:
    try:
        return json.loads(_cache_file(feature).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _write(feature: str, key: str, rec: dict) -> None:
    data = _read(feature)
    data[key] = rec
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    _cache_file(feature).write_text(json.dumps(data, indent=1, sort_keys=True))


def _log(feature: str, usage: dict, source: str, model: str) -> None:
    COST_LOG.append({"feature": feature, "model": model, "source": source, "input": usage.get("input", 0),
                     "output": usage.get("output", 0), "usd": round(cost_usd(usage, model), 6), "t": time.time()})


def log_usage(feature: str, usage: dict, source: str = "live", model: str = MODEL) -> None:
    """For features that call the model themselves (Snap & Scope) but still belong in the cost log."""
    _log(feature, usage, source, model)


def call(feature: str, messages: list[dict], *, schema=None, tools: list[dict] | None = None,
         model: str = MODEL, temperature: float = 0) -> Result:
    key = _key(model, messages, schema, tools)
    rec = _read(feature).get(key)
    if rec:
        r = Result(**{**rec, "source": "cached"})
        _log(feature, r.usage, "cached", model)
        return r
    if not live():
        raise NoModel(feature)

    from openai import OpenAI

    try:
        client = OpenAI()
        r = _send(client, messages, schema, tools, model, temperature)
    except Exception as e:
        raise ModelFailed(f"{feature}: {type(e).__name__}") from e
    if schema is not None and r.parsed is None:
        raise ModelFailed(f"{feature}: model refused or returned nothing")
    _write(feature, key, {"content": r.content, "parsed": r.parsed, "tool_calls": r.tool_calls, "usage": r.usage})
    _log(feature, r.usage, "live", model)
    return r


def _send(client, messages, schema, tools, model, temperature) -> Result:
    kwargs = {"model": model, "messages": messages, "temperature": temperature}
    if tools:
        kwargs["tools"] = tools
    if schema is not None:
        parse = getattr(client.chat.completions, "parse", None) or client.beta.chat.completions.parse
        resp = parse(response_format=schema, **kwargs)
    else:
        resp = client.chat.completions.create(**kwargs)
    msg = resp.choices[0].message
    parsed = getattr(msg, "parsed", None)
    return Result(
        content=msg.content,
        parsed=parsed.model_dump() if parsed is not None else None,
        tool_calls=[{"id": tc.id, "name": tc.function.name, "arguments": json.loads(tc.function.arguments or "{}")}
                    for tc in (msg.tool_calls or [])],
        usage={"input": resp.usage.prompt_tokens, "output": resp.usage.completion_tokens} if resp.usage else {},
        source="live",
    )


def recorded_usage() -> dict[str, dict]:
    """Average tokens per recorded call, per feature, from cache/*.json. Feeds the cost note."""
    out = {}
    for f in sorted(CACHE_DIR.glob("*.json")):
        recs = [v for v in json.loads(f.read_text() or "{}").values() if isinstance(v, dict) and v.get("usage")]
        if recs:
            out[f.stem] = {"calls": len(recs),
                           "input": sum(r["usage"]["input"] for r in recs) / len(recs),
                           "output": sum(r["usage"]["output"] for r in recs) / len(recs)}
    return out
