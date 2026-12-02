#!/usr/bin/env python3
"""Dispatch the pre-registered C0 cells to headless Claude Code (subscription login only).

  python labs/glyph/c0_dispatch.py --source <EchoesOfAion repo> [--study c0|c0b] [--cells 1-raw,1-skeleton,...] [--dry-run]

For each cell, in the seeded order: prepare worktree -> run `claude -p` with
the arm's packet on stdin -> verify -> extract metrics -> remove worktree.

Billing guard: never `--bare` (it forces API-key auth), strips every API-key /
third-party-provider variable from the worker environment, and kills the run
and stops the batch if the session's init event reports any apiKeySource other
than "none".
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
RUNS = HERE / "runs"
WORKTREES = REPO / "fixtures" / "fixture-runs"
PAIRS = 3
MODEL = "claude-sonnet-5-5"
EFFORT = "high"
MAX_TURNS = 80
CELL_TIMEOUT_S = 45 * 60
CACHE_READ_RATIO = 0.05  # Sonnet 5.5: $0.10 cache read / $2.00 input
BILLING_VARS = {
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "ANTHROPIC_PROFILE",
    "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
}
EXEC_LINE = (
    "\n\nExecute this task packet now. Work only inside the current working directory. "
    "Your final message is the handoff report."
)


class DispatchError(Exception):
    pass


NODE_RULES = ("Bash(npx vitest run:*)", "Bash(npx tsc:*)")
DOTNET_RULES = ("Bash(dotnet test:*)", "Bash(dotnet build:*)")


@dataclass(frozen=True)
class Study:
    prefix: str
    seed: int
    arms: tuple[str, str]
    packets: dict
    config: Path
    fixture: Path
    runs: Path
    bash_rules: tuple[str, ...]


_P = HERE / "packets"
_C1 = REPO / "fixtures" / "c1-private"
_C2 = REPO / "fixtures" / "c2-private"
SKELETON_GEN_RULE = "Bash(python ../../../labs/glyph/skeleton_harness.py skeleton:*)"  # gitignored: C1 derives from a work repo; only numbers go public
STUDIES = {
    # C0: frozen pre-registration (RESULTS.md); seed and order must not change.
    "c0": Study("c0", 20261202, ("raw", "skeleton"),
                {"raw": _P / "C0-raw-echoes.md", "skeleton": _P / "C0-skeleton-echoes.md"},
                _P / "C0-echoes.json", REPO / "fixtures" / "c0-echoes", RUNS, NODE_RULES),
    # C0b: instruction-matched control; Raw-list gets the scope as a list, no read-all instruction.
    "c0b": Study("c0b", 20261203, ("raw-list", "skeleton"),
                 {"raw-list": _P / "C0b-raw-list-echoes.md", "skeleton": _P / "C0b-skeleton-echoes.md"},
                 _P / "C0-echoes.json", REPO / "fixtures" / "c0-echoes", RUNS, NODE_RULES),
    # C1: C# (Roslyn skeleton), 41-file read set, injected fault; config, packets and artifacts stay private.
    "c1": Study("c1", 20261204, ("raw-list", "skeleton"),
                {"raw-list": _C1 / "C1-raw-list-bus.md", "skeleton": _C1 / "C1-skeleton-bus.md"},
                _C1 / "C1-bus.json", REPO / "fixtures" / "c1-bus", _C1 / "runs", DOTNET_RULES),
    # C2: grep-resistant injected fault; both arms get a plain list, List+fallback adds the
    # "if two searches miss, build the map" rule. Both arms may run the generator (same allow-list).
    "c2": Study("c2", 20261205, ("list", "list-fallback"),
                {"list": _C2 / "C2-list-bus.md", "list-fallback": _C2 / "C2-list-fallback-bus.md"},
                _C2 / "C2-bus.json", REPO / "fixtures" / "c2-bus", _C2 / "runs", DOTNET_RULES + (SKELETON_GEN_RULE,)),
}


def prepare_arm(arm: str) -> str:
    """c0_cell.prepare knows raw/skeleton only; any non-skeleton arm gets a plain worktree."""
    return "skeleton" if arm == "skeleton" else "raw"


def worker_env(base: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in base.items() if k not in BILLING_VARS}


def worker_argv(claude: str, *, model: str, effort: str, bash_rules: tuple[str, ...] = NODE_RULES) -> list[str]:
    # Relative, as SKELETON.md prints it for worktrees in fixtures/fixture-runs/<cell>;
    # an absolute "C:/..." can't be allow-listed because ':' is the rule's prefix separator.
    hydrate = "Bash(python ../../../labs/glyph/skeleton_harness.py hydrate:*)"
    allowed = [
        "Read", "Grep", "Glob", "Edit(./**)", "Write(./**)",
        *bash_rules, "Bash(git diff:*)", "Bash(git status:*)",
        "Bash(cd:*)", "Bash(echo:*)", "Bash(ls:*)", "Bash(pwd)",
        hydrate,
    ]
    argv = [
        claude, "-p",
        "--model", model,
        "--effort", effort,
        "--output-format", "stream-json", "--verbose",
        "--strict-mcp-config",
        "--no-session-persistence",
        "--tools", "Read,Edit,Write,Grep,Glob,Bash",
        "--permission-mode", "dontAsk",
        "--allowedTools", ",".join(allowed),
        "--max-turns", str(MAX_TURNS),
    ]
    if "--bare" in argv:
        raise DispatchError("--bare forces API-key auth; refusing")
    return argv


def check_init(event: dict) -> None:
    if event.get("apiKeySource") != "none":
        raise DispatchError(f"worker auth is not subscription login (apiKeySource={event.get('apiKeySource')!r}); stopping")


def cell_order(seed: int, pairs: int, arms: tuple[str, str] = ("raw", "skeleton")) -> list[tuple[int, str]]:
    rng = random.Random(seed)
    order = []
    for pair in range(1, pairs + 1):
        # Same RNG draw as the frozen C0 order: a choice between two options.
        first = rng.choice(["a-first", "b-first"])
        seq = [arms[0], arms[1]] if first == "a-first" else [arms[1], arms[0]]
        order += [(pair, arm) for arm in seq]
    return order


def _utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _py(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], capture_output=True, text=True)


def run_cell(study: Study, pair: int, arm: str, source: Path, claude: str, dry_run: bool) -> dict:
    name = f"{study.prefix}-p{pair}-{arm}"
    wt = WORKTREES / name
    runs = study.runs
    jsonl, err, meta_path = runs / f"{name}.jsonl", runs / f"{name}.err", runs / f"{name}.meta.json"
    verify_path, metrics_path = runs / f"{name}-verify.json", runs / f"{name}-metrics.json"
    for p in (jsonl, err, meta_path, verify_path, metrics_path):
        if p.exists():
            raise DispatchError(f"artifact exists, refusing to overwrite: {p.name}")
    argv = worker_argv(claude, model=MODEL, effort=EFFORT, bash_rules=study.bash_rules)
    if dry_run:
        return {"cell": name, "argv": argv}
    cfg = ["--config", str(study.config)]
    prep = _py(str(HERE / "c0_cell.py"), "prepare", *cfg, "--fixture", str(study.fixture), "--deps-from", str(source),
               "--worktree", str(wt), "--arm", prepare_arm(arm))
    if prep.returncode != 0:
        raise DispatchError(f"{name}: prepare failed: {prep.stderr.strip()}")
    prompt = study.packets[arm].read_text(encoding="utf-8") + EXEC_LINE
    meta = {"cell": name, "study": study.prefix, "seed": study.seed, "pair": pair, "arm": arm, "argv": argv[1:], "start_utc": _utc(),
            "claude_version": subprocess.run([claude, "--version"], capture_output=True, text=True).stdout.strip(),
            "prepare": prep.stdout.strip()}
    auth_error = None
    try:
        with jsonl.open("w", encoding="utf-8", newline="\n") as out, err.open("w", encoding="utf-8") as errf:
            proc = subprocess.Popen(argv, cwd=wt, env=worker_env(dict(__import__("os").environ)),
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errf,
                                    text=True, encoding="utf-8", errors="replace")
            proc.stdin.write(prompt)
            proc.stdin.close()
            started = datetime.now(timezone.utc)
            for line in proc.stdout:
                out.write(line)
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.get("type") == "system" and event.get("subtype") == "init":
                    try:
                        check_init(event)
                        meta["api_key_source"] = event.get("apiKeySource")
                    except DispatchError as exc:
                        auth_error = exc
                        proc.kill()
                        break
                if (datetime.now(timezone.utc) - started).total_seconds() > CELL_TIMEOUT_S:
                    proc.kill()
                    meta["timeout"] = True
                    break
            meta["exit"] = proc.wait()
        meta["end_utc"] = _utc()
        if auth_error:
            raise auth_error
        ver = _py(str(HERE / "c0_cell.py"), "verify", *cfg, "--worktree", str(wt), "--source", str(source),
                  "--out", str(verify_path))
        meta["verify"] = (ver.stdout or ver.stderr).strip()
        met = _py(str(RUNS / "turn_metrics.py"), "--artifact", str(jsonl), "--cache-read-ratio", str(CACHE_READ_RATIO),
                  *[a for p in json.loads(study.config.read_text(encoding="utf-8"))["read_set"] for a in ("--skeletonised", p)],
                  "--out", str(metrics_path))
        meta["metrics"] = "ok" if met.returncode == 0 else met.stderr.strip()
    finally:
        rem = _py(str(HERE / "c0_cell.py"), "remove", *cfg, "--fixture", str(study.fixture), "--worktree", str(wt))
        meta["remove"] = (rem.stdout or rem.stderr).strip()
        meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8", newline="\n")
    return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--study", choices=sorted(STUDIES), default="c0")
    ap.add_argument("--cells", help="comma list like 1-raw,1-skeleton (default: all, seeded order)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    claude = shutil.which("claude")
    if claude is None:
        print("error: claude CLI not found", file=sys.stderr)
        return 2
    study = STUDIES[a.study]
    order = cell_order(study.seed, PAIRS, study.arms)
    if a.cells:
        wanted = {(int(c.split("-", 1)[0]), c.split("-", 1)[1]) for c in a.cells.split(",")}
        order = [c for c in order if c in wanted]
    for pair, arm in order:
        try:
            meta = run_cell(study, pair, arm, a.source.resolve(), claude, a.dry_run)
        except DispatchError as exc:
            print(f"STOP: {exc}", file=sys.stderr)
            return 2
        print(json.dumps({k: meta.get(k) for k in ("cell", "exit", "verify", "metrics", "remove", "argv") if k in meta}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
