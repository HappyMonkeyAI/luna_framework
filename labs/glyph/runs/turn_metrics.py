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
    data = json.loads(Path(path).read_bytes().decode("utf-8"))
    if not isinstance(data, list):
        raise MetricsError("artifact must be a JSON array")
    return data


def _final_usage(data: list) -> tuple[dict[str, int], object]:
    for item in reversed(data):
        if isinstance(item, dict) and item.get("type") == "result":
            usage = item.get("usage")
            if not isinstance(usage, dict):
                raise MetricsError("final result has no usage")
            out = {}
            for key in USAGE_KEYS:
                value = usage.get(key, 0)
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise MetricsError(f"final result usage.{key} is not a non-negative integer")
                out[key] = value
            return out, item.get("num_turns")
    raise MetricsError("no result item in artifact")


def build_metrics(data: list, *, skeletonised: list[str], cache_read_ratio: float) -> dict:
    if not 0.0 <= cache_read_ratio <= 1.0:
        raise MetricsError("cache_read_ratio must be within [0, 1]")
    usage, num_turns = _final_usage(data)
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
    uncached = usage["input_tokens"] - usage["cache_read_input_tokens"]
    if uncached < 0:
        raise MetricsError("cache_read_input_tokens exceeds input_tokens")
    return {
        "final_result_usage": usage,
        "num_turns_reported": num_turns,
        "uncached_input": uncached,
        "cache_read_ratio": cache_read_ratio,
        "cache_weighted_input": round(uncached + cache_read_ratio * usage["cache_read_input_tokens"], 1),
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
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        raw = args.artifact.read_bytes()
        metrics = build_metrics(load_artifact(args.artifact), skeletonised=args.skeletonised,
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
