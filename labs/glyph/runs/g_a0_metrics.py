from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

SCHEMA = "glyph-run-metrics-v1"
SIDECAR_NAME = "g-a0-metrics.json"
ARMS = ("raw", "glyph")
PROTECTED_NAMES = frozenset(
    f"g-a0-{arm}-qwen.{ext}" for arm in ARMS for ext in ("json", "meta")
)
REQUIRED_META_KEYS = (
    "outcome",
    "provider",
    "model",
    "route",
    "session_id",
    "total_tokens_last",
)

EXTRACTION_RULE = {
    "final_assistant": "last JSON-array item with type='assistant' and integer message.usage.total_tokens",
    "final_result": "last JSON-array item with type='result' and integer usage.total_tokens",
    "json_artifacts": "read-only UTF-8 JSON arrays; no UTF-16, JSON Lines, or regex fallback",
    "meta_artifacts": "read-only UTF-16 key=value text",
    "original_artifacts": "never rewritten by extraction",
    "superseded_metric": "meta total_tokens_last is preserved under total_tokens_last_superseded and must not be reported as the final envelope",
}


class RunMetricsError(ValueError):
    pass


def _file_hash(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise RunMetricsError(f"cannot hash {path.name}: {exc}") from exc


def _artifact(path: Path, encoding: str) -> dict[str, object]:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise RunMetricsError(f"missing artifact {path.name}: {exc}") from exc
    return {
        "name": path.name,
        "encoding": encoding,
        "bytes": size,
        "sha256": _file_hash(path),
    }


def _read_json_artifact(path: Path) -> list[object]:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise RunMetricsError(f"missing artifact {path.name}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise RunMetricsError(
            f"{path.name} must remain a UTF-8 JSON array; refusing encoding fallback: {exc}"
        ) from exc
    except OSError as exc:
        raise RunMetricsError(f"cannot read {path.name}: {exc}") from exc

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RunMetricsError(
            f"{path.name} must be a JSON array; refusing JSON Lines or regex fallback: {exc}"
        ) from exc

    if not isinstance(data, list):
        raise RunMetricsError(f"{path.name} must contain a JSON array")
    return data


def _read_meta(path: Path) -> dict[str, object]:
    try:
        text = path.read_bytes().decode("utf-16")
    except FileNotFoundError as exc:
        raise RunMetricsError(f"missing artifact {path.name}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise RunMetricsError(f"{path.name} must be UTF-16 key=value text: {exc}") from exc
    except OSError as exc:
        raise RunMetricsError(f"cannot read {path.name}: {exc}") from exc

    meta: dict[str, object] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        if "=" not in line:
            raise RunMetricsError(f"{path.name} contains a non-key=value line")
        key, value = line.split("=", 1)
        meta[key.strip()] = value.strip()

    missing = [key for key in REQUIRED_META_KEYS if key not in meta]
    if missing:
        raise RunMetricsError(f"{path.name} is missing required keys: {', '.join(missing)}")

    try:
        meta["total_tokens_last_superseded"] = int(str(meta.pop("total_tokens_last")))
    except ValueError as exc:
        raise RunMetricsError(f"{path.name} has a non-integer total_tokens_last: {exc}") from exc

    return dict(sorted(meta.items()))


def _usage_snapshot(usage: dict[str, object]) -> dict[str, int]:
    snapshot: dict[str, int] = {}
    for key in sorted(usage):
        value = usage[key]
        if isinstance(value, int) and not isinstance(value, bool):
            snapshot[key] = value
    return snapshot


def _final_envelope(data: list[object], arm: str, kind: str) -> dict[str, object]:
    found: tuple[int, dict[str, object]] | None = None
    for index, item in enumerate(data):
        if not isinstance(item, dict) or item.get("type") != kind:
            continue
        if kind == "assistant":
            message = item.get("message")
            usage = message.get("usage") if isinstance(message, dict) else None
        else:
            usage = item.get("usage")
        if not isinstance(usage, dict):
            continue
        total = usage.get("total_tokens")
        if isinstance(total, int) and not isinstance(total, bool):
            found = (index, usage)

    if found is None:
        raise RunMetricsError(f"{arm}: no final {kind} total_tokens envelope")

    index, usage = found
    return {
        "index": index,
        "total_tokens": usage["total_tokens"],
        "usage": _usage_snapshot(usage),
    }


def _route(data: list[object], arm: str, meta: dict[str, object]) -> dict[str, str]:
    system = next(
        (item for item in data if isinstance(item, dict) and item.get("type") == "system"),
        None,
    )
    session_id = str(meta["session_id"])
    model = str(meta["model"])
    provider = str(meta["provider"])
    if isinstance(system, dict):
        if system.get("session_id") not in (None, session_id):
            raise RunMetricsError(f"{arm}: JSON and meta session IDs disagree")
        if system.get("model") not in (None, model):
            raise RunMetricsError(f"{arm}: JSON and meta models disagree")
    return {
        "provider": provider,
        "model": model,
        "session_id": session_id,
        "outcome": str(meta["outcome"]),
    }


def build_g_a0_metrics(runs_dir: Path | str) -> dict[str, object]:
    runs = Path(runs_dir)
    if not runs.is_dir():
        raise RunMetricsError(f"not a runs directory: {runs}")

    arms: dict[str, object] = {}
    for arm in ARMS:
        json_path = runs / f"g-a0-{arm}-qwen.json"
        meta_path = runs / f"g-a0-{arm}-qwen.meta"
        data = _read_json_artifact(json_path)
        meta = _read_meta(meta_path)
        arms[arm] = {
            "artifacts": {
                "json": _artifact(json_path, "utf-8"),
                "meta": _artifact(meta_path, "utf-16"),
            },
            "route": _route(data, arm, meta),
            "meta": meta,
            "final_assistant": _final_envelope(data, arm, "assistant"),
            "final_result": _final_envelope(data, arm, "result"),
        }

    return {
        "schema": SCHEMA,
        "extraction_rule": EXTRACTION_RULE,
        "arms": arms,
    }


def write_g_a0_metrics(runs_dir: Path | str, output: Path | str | None = None) -> Path:
    runs = Path(runs_dir)
    payload = build_g_a0_metrics(runs)
    sidecar = Path(output) if output is not None else runs / SIDECAR_NAME

    if sidecar.name in PROTECTED_NAMES:
        raise RunMetricsError(f"refusing to overwrite protected evidence artifact: {sidecar.name}")

    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    sidecar.write_text(text, encoding="utf-8", newline="\n")
    return sidecar


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runs-dir",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="directory containing the frozen g-a0 artifacts",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help=f"derived sidecar path; defaults to {SIDECAR_NAME} inside --runs-dir",
    )
    args = parser.parse_args()
    print(write_g_a0_metrics(args.runs_dir, args.output))


if __name__ == "__main__":
    main()
