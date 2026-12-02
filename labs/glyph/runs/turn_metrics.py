#!/usr/bin/env python3
"""Read-only Track C run extractor for qwen-code / Claude-style JSON-array run logs.

Derives, from one committed run artifact:
  - final result usage (last `type: "result"` item with integer usage fields)
  - uncached input = input_tokens - cache_read_input_tokens
  - cache-weighted input = uncached + r * cache_read_input_tokens  (r pre-registered)
  - tool_turns: distinct assistant message ids carrying >= 1 tool_use
  - tool_calls by name (deduplicated by tool_use id; streamed envelopes repeat)
  - hydrate_calls: shell commands invoking `skeleton_harness.py ... hydrate`
  - bypass_reads: read_file calls on a skeletonised path
  - bypass_shell_mentions: other shell commands naming a skeletonised path
    (possible cat/type reads; explanatory, not proof of a read)

Never writes the artifact. Writes a sidecar only with --out, and never overwrites.

  python runs/turn_metrics.py --artifact runs/x.json --skeletonised src/a.ts --cache-read-ratio 0.1 --out runs/x-metrics.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

SCHEMA = "glyph-turn-metrics-v1"
USAGE_KEYS = ("input_tokens", "cache_read_input_tokens", "output_tokens", "total_tokens")
HYDRATE = re.compile(r"skeleton_harness\.py\b.*\bhydrate\b", re.IGNORECASE)
READ_TOOLS = {"read_file", "read", "read_many_files"}
SHELL_TOOLS = {"run_shell_command", "bash", "shell", "powershell"}


class MetricsError(Exception):
    pass


def _norm(text: str) -> str:
    return text.replace("\\", "/").casefold()


def load_artifact(path: Path | str) -> list:
    """A JSON array (qwen-code) or JSON Lines (Claude Code stream-json)."""
    text = Path(path).read_bytes().decode("utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = [json.loads(line) for line in text.splitlines() if line.strip()]
    if not isinstance(data, list):
        raise MetricsError("artifact must be a JSON array or JSON Lines")
    return data


def _int(usage: dict, key: str) -> int:
    value = usage.get(key, 0)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise MetricsError(f"final result usage.{key} is not a non-negative integer")
    return value


def _final_result(data: list) -> dict:
    for item in reversed(data):
        if isinstance(item, dict) and item.get("type") == "result":
            if not isinstance(item.get("usage"), dict):
                raise MetricsError("final result has no usage")
            return item
    raise MetricsError("no result item in artifact")


def _normalise_usage(usage: dict, r: float, w5m: float, w1h: float) -> tuple[str, dict, int, float]:
    """Return (schema, usage with input_tokens = ALL input, uncached input, cache-weighted input).

    total_tokens schema (qwen-code): input_tokens already includes cache reads; writes not reported.
    anthropic schema (Claude Code): input_tokens is uncached only; cache writes and reads are separate.
    """
    if "total_tokens" in usage and "cache_creation_input_tokens" not in usage:
        out = {k: _int(usage, k) for k in USAGE_KEYS}
        out["cache_creation_input_tokens"] = 0
        uncached = out["input_tokens"] - out["cache_read_input_tokens"]
        if uncached < 0:
            raise MetricsError("cache_read_input_tokens exceeds input_tokens")
        return "total_tokens", out, uncached, round(uncached + r * out["cache_read_input_tokens"], 1)
    fresh = _int(usage, "input_tokens")
    write = _int(usage, "cache_creation_input_tokens")
    read = _int(usage, "cache_read_input_tokens")
    output = _int(usage, "output_tokens")
    split = usage.get("cache_creation") if isinstance(usage.get("cache_creation"), dict) else {}
    w_1h = _int(split, "ephemeral_1h_input_tokens") if split else 0
    w_5m = write - w_1h
    if w_5m < 0:
        raise MetricsError("cache_creation split exceeds cache_creation_input_tokens")
    out = {
        "input_tokens": fresh + write + read,
        "cache_read_input_tokens": read,
        "cache_creation_input_tokens": write,
        "output_tokens": output,
        "total_tokens": fresh + write + read + output,
    }
    return "anthropic", out, fresh + write, round(fresh + w5m * w_5m + w1h * w_1h + r * read, 1)


def build_metrics(data: list, *, skeletonised: list[str], cache_read_ratio: float,
                  cache_write_5m_ratio: float = 1.25, cache_write_1h_ratio: float = 2.0) -> dict:
    if not 0.0 <= cache_read_ratio <= 1.0:
        raise MetricsError("cache_read_ratio must be within [0, 1]")
    if cache_write_5m_ratio < 1.0 or cache_write_1h_ratio < 1.0:
        raise MetricsError("cache write ratios must be >= 1")
    result = _final_result(data)
    schema, usage, uncached, weighted = _normalise_usage(
        result["usage"], cache_read_ratio, cache_write_5m_ratio, cache_write_1h_ratio)
    num_turns = result.get("num_turns")
    init = next((x for x in data if isinstance(x, dict) and x.get("type") == "system"
                 and x.get("subtype") == "init"), {})
    targets = [_norm(p).strip("/") for p in skeletonised]
    turn_ids: set[str] = set()
    seen_calls: set[str] = set()
    calls: Counter[str] = Counter()
    bypass: Counter[str] = Counter()
    mentions: Counter[str] = Counter()
    hydrates = 0
    for index, item in enumerate(data):
        if not (isinstance(item, dict) and item.get("type") == "assistant"):
            continue
        message = item.get("message") or {}
        uses = [c for c in message.get("content") or [] if isinstance(c, dict) and c.get("type") == "tool_use"]
        if not uses:
            continue
        turn_ids.add(str(message.get("id", f"#{index}")))
        for use in uses:
            call_id = str(use.get("id", f"#{index}:{use.get('name')}"))
            if call_id in seen_calls:
                continue
            seen_calls.add(call_id)
            name = str(use.get("name", "?"))
            calls[name] += 1
            inp = use.get("input") or {}
            lname = name.casefold()
            if lname in READ_TOOLS:
                path = _norm(str(inp.get("file_path") or inp.get("path") or ""))
                for target in targets:
                    if path == target or path.endswith("/" + target):
                        bypass[skeletonised[targets.index(target)]] += 1
            elif lname in SHELL_TOOLS:
                command = str(inp.get("command", ""))
                if HYDRATE.search(command):
                    hydrates += 1
                    continue
                normalized = _norm(command)
                for target in targets:
                    if target in normalized:
                        mentions[skeletonised[targets.index(target)]] += 1
    return {
        "usage_schema": schema,
        "final_result_usage": usage,
        "num_turns_reported": num_turns,
        "api_key_source": init.get("apiKeySource"),
        "model": init.get("model"),
        "reported_cost_usd": result.get("total_cost_usd"),
        "uncached_input": uncached,
        "cache_read_ratio": cache_read_ratio,
        "cache_write_ratios": {"5m": cache_write_5m_ratio, "1h": cache_write_1h_ratio},
        "cache_weighted_input": weighted,
        "tool_turns": len(turn_ids),
        "tool_calls": dict(sorted(calls.items())),
        "hydrate_calls": hydrates,
        "bypass_reads": dict(sorted(bypass.items())),
        "bypass_shell_mentions": dict(sorted(mentions.items())),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Track C run extractor (read-only)")
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--skeletonised", action="append", default=[])
    parser.add_argument("--cache-read-ratio", type=float, required=True)
    parser.add_argument("--cache-write-5m-ratio", type=float, default=1.25)
    parser.add_argument("--cache-write-1h-ratio", type=float, default=2.0)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        raw = args.artifact.read_bytes()
        metrics = build_metrics(load_artifact(args.artifact), skeletonised=args.skeletonised,
                                cache_write_5m_ratio=args.cache_write_5m_ratio,
                                cache_write_1h_ratio=args.cache_write_1h_ratio,
                                cache_read_ratio=args.cache_read_ratio)
        doc = {
            "schema": SCHEMA,
            "artifact": {"name": args.artifact.name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()},
            "skeletonised": args.skeletonised,
            **metrics,
        }
        text = json.dumps(doc, indent=2, sort_keys=True) + "\n"
        if args.out is None:
            sys.stdout.write(text)
        else:
            if args.out.exists():
                raise MetricsError(f"refusing to overwrite {args.out}")
            args.out.write_text(text, encoding="utf-8", newline="\n")
    except (MetricsError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
