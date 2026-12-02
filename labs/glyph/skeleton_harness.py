#!/usr/bin/env python3
"""Track C skeleton + lazy-hydrate harness (read view only; never edits source).

  python labs/glyph/skeleton_harness.py skeleton --root DIR --path src/a.ts [--path ...] [--min-body-lines 4]
  python labs/glyph/skeleton_harness.py hydrate  --root DIR --path src/a.ts --symbol Class.method
  python labs/glyph/skeleton_harness.py status   --root DIR
  python labs/glyph/skeleton_harness.py reset    --root DIR

`skeleton` writes SKELETON.md (signatures, types, JSDoc; long function bodies
replaced by `{ /* Lstart-end */ }`) and .skeleton/manifest.json (source SHA-256s).
`hydrate` prints one symbol's *current* source with line numbers.
`status` reports which skeletonised files changed since generation.
`reset` removes the two harness artifacts and nothing else.

Parsing uses the TypeScript compiler API via `skeleton_ts.mjs` for .ts/.tsx
(needs node and `npm install` in labs/glyph), and Roslyn via `skeleton_cs/` for
.cs (needs `dotnet build -c Release labs/glyph/skeleton_cs`). Exit code 2 means refused.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRIDGE = HERE / "skeleton_ts.mjs"
CS_BRIDGE_DLL = HERE / "skeleton_cs" / "bin" / "Release" / "net10.0" / "SkeletonCs.dll"
HARNESS_VERSION = 1
SKELETON_NAME = "SKELETON.md"
STATE_DIR = ".skeleton"
TS_SUFFIXES = (".ts", ".tsx", ".mts", ".cts")
CS_SUFFIXES = (".cs",)
DEFAULT_MIN_BODY_LINES = 4


class SkeletonError(Exception):
    """Refused or failed operation; nothing was written."""


@dataclass(frozen=True)
class Symbol:
    name: str
    kind: str
    start_line: int
    end_line: int
    body_start_line: int
    body_end_line: int
    elided: bool


@dataclass(frozen=True)
class OutlineResult:
    skeleton: str
    symbols: list[Symbol]
    typescript: str


def _bridge_argv(lang: str) -> list[str]:
    if lang == "csharp":
        dotnet = shutil.which("dotnet")
        if dotnet is None:
            raise SkeletonError("dotnet not found on PATH")
        if not CS_BRIDGE_DLL.is_file():
            raise SkeletonError("C# bridge not built (run: dotnet build -c Release labs/glyph/skeleton_cs)")
        return [dotnet, str(CS_BRIDGE_DLL)]
    node = shutil.which("node")
    if node is None:
        raise SkeletonError("node not found on PATH")
    return [node, str(BRIDGE)]


def _bridge(request: dict, lang: str = "ts") -> dict:
    argv = _bridge_argv(lang)
    try:
        proc = subprocess.run(
            argv,
            input=json.dumps(request).encode("utf-8"),
            capture_output=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SkeletonError(f"parser bridge failed: {exc}") from exc
    try:
        res = json.loads(proc.stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        detail = proc.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or ["no output"]
        hint = "build labs/glyph/skeleton_cs?" if lang == "csharp" else "run npm install in labs/glyph?"
        raise SkeletonError(f"parser bridge failed ({hint}): {detail[0]}") from exc
    if not res.get("ok"):
        raise SkeletonError(res.get("error", "parser bridge error"))
    return res


def outline_text(text: str, min_body_lines: int = DEFAULT_MIN_BODY_LINES, *, tsx: bool = False,
                 lang: str | None = None) -> OutlineResult:
    if min_body_lines < 2:
        raise SkeletonError("min_body_lines must be >= 2")
    lang = lang or ("tsx" if tsx else "ts")
    res = _bridge({"mode": "outline", "text": text, "minBodyLines": min_body_lines, "tsx": lang == "tsx"}, lang)
    symbols = [Symbol(**s) for s in res["symbols"]]
    return OutlineResult(skeleton=res["skeleton"], symbols=symbols, typescript=res["typescript"])


def hydrate_text(text: str, symbol: str, *, tsx: bool = False, lang: str | None = None) -> str:
    lang = lang or ("tsx" if tsx else "ts")
    res = _bridge({"mode": "hydrate", "text": text, "symbol": symbol, "tsx": lang == "tsx"}, lang)
    lines = text.splitlines()
    start, end = res["start_line"], res["end_line"]
    return "".join(f"{n:4d}| {lines[n - 1]}\n" for n in range(start, end + 1))


# --- filesystem safety (mirrors codec.py's W1 rules) -------------------------


def _is_reparse_point(path: Path) -> bool:
    if path.is_symlink():
        return True
    if os.name == "nt":
        import stat

        try:
            attrs = os.lstat(path).st_file_attributes
        except (OSError, AttributeError):
            return False
        return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))
    return False


def _is_artifact(rel_posix: str) -> bool:
    folded = rel_posix.casefold()
    return folded == SKELETON_NAME.casefold() or folded == STATE_DIR or folded.startswith(STATE_DIR + "/")


def _root(raw: Path) -> Path:
    root = raw.resolve()
    if not root.is_dir():
        raise SkeletonError(f"root is not a directory: {raw}")
    return root


def _source_path(root: Path, rel: str) -> tuple[Path, str]:
    if not rel or "\x00" in rel:
        raise SkeletonError("invalid source path")
    relative = Path(rel)
    if relative.is_absolute() or relative.drive:
        raise SkeletonError(f"source path must be relative: {rel!r}")
    current = root
    for part in relative.parts:
        current = current / part
        if _is_reparse_point(current):
            raise SkeletonError(f"source path component is a symlink or junction: {part!r}")
    path = (root / relative).resolve()
    if path == root or not path.is_relative_to(root):
        raise SkeletonError(f"source path escapes root: {rel!r}")
    normalized = path.relative_to(root).as_posix()
    if _is_artifact(normalized):
        raise SkeletonError(f"source path conflicts with a harness artifact: {rel!r}")
    _lang(normalized)
    if not path.is_file():
        raise SkeletonError(f"path not found: {rel}")
    return path, normalized


def _is_tsx(rel_posix: str) -> bool:
    return rel_posix.casefold().endswith(".tsx")


def _lang(rel_posix: str) -> str:
    folded = rel_posix.casefold()
    if folded.endswith(CS_SUFFIXES):
        return "csharp"
    if folded.endswith(TS_SUFFIXES):
        return "tsx" if _is_tsx(folded) else "ts"
    raise SkeletonError(f"only TypeScript ({', '.join(TS_SUFFIXES)}) and C# (.cs) sources are supported: {rel_posix!r}")


SKIP_DIRS = {"bin", "obj", "node_modules", ".git", ".skeleton"}


def expand_dir(root: Path, rel_dir: str) -> list[str]:
    """Supported source files under rel_dir (sorted, posix), skipping build output and dependencies."""
    root = root.resolve()
    base = (root / rel_dir).resolve()
    if base != root and not base.is_relative_to(root):
        raise SkeletonError(f"--dir escapes root: {rel_dir!r}")
    if not base.is_dir():
        raise SkeletonError(f"--dir is not a directory: {rel_dir!r}")
    out = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not _is_reparse_point(Path(dirpath) / d)]
        for name in filenames:
            if name.casefold().endswith(TS_SUFFIXES + CS_SUFFIXES):
                out.append((Path(dirpath) / name).relative_to(root).as_posix())
    return sorted(out)


def _artifact_paths(root: Path) -> tuple[Path, Path]:
    return root / SKELETON_NAME, root / STATE_DIR


def _read(path: Path) -> tuple[bytes, str]:
    data = path.read_bytes()
    try:
        return data, data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SkeletonError(f"not UTF-8: {path.name}") from exc


# --- commands ------------------------------------------------------------------


def _harness_path(root: Path | None) -> str:
    """Path to this script as the worker should type it from `root`.

    Relative when possible: agent permission rules (e.g. Claude Code `Bash(prefix:*)`)
    treat ':' as a separator, so an absolute Windows path can't be allow-listed.
    """
    target = HERE / "skeleton_harness.py"
    if root is not None:
        try:
            return Path(os.path.relpath(target, root)).as_posix()
        except ValueError:  # different drive
            pass
    return target.as_posix()


def _fence(rel: str) -> str:
    # TSX keeps the historical "ts" fence so existing TS skeletons stay byte-identical.
    return "csharp" if _lang(rel) == "csharp" else "ts"


def render_document(entries: list[tuple[str, OutlineResult]], min_body_lines: int, root: Path | None = None) -> str:
    harness = _harness_path(root)
    out = [
        "# Skeleton view (Track C, read-only)",
        "",
        f"Function bodies of {min_body_lines}+ lines are elided as `{{ /* Lstart-end */ }}` "
        "(line numbers in the real file). Class members are named `Class.member`.",
        f"Read one body: `python {harness} hydrate --root . --path <file> --symbol <name>`",
        "Edit the real source files. This view is not updated after edits.",
        "",
    ]
    for rel, result in entries:
        body = result.skeleton.replace("\r\n", "\n").rstrip("\n")
        out += [f"## {rel}", "", f"```{_fence(rel)}", body, "```", ""]
    return "\n".join(out)


def cmd_skeleton(root: Path, rels: list[str], min_body_lines: int) -> str:
    skel_path, state_dir = _artifact_paths(root)
    for p in (skel_path, state_dir):
        if p.exists() or p.is_symlink():
            raise SkeletonError(f"harness artifact already exists: {p.name} (run reset first)")
    seen: set[str] = set()
    entries: list[tuple[str, OutlineResult]] = []
    hashes: dict[str, str] = {}
    source_chars = 0
    for rel in rels:
        path, normalized = _source_path(root, rel)
        if normalized in seen:
            raise SkeletonError(f"duplicate path: {normalized}")
        seen.add(normalized)
        data, text = _read(path)
        try:
            result = outline_text(text, min_body_lines, lang=_lang(normalized))
        except SkeletonError as exc:
            raise SkeletonError(f"{normalized}: {exc}") from exc
        entries.append((normalized, result))
        hashes[normalized] = hashlib.sha256(data).hexdigest()
        source_chars += len(text)
    document = render_document(entries, min_body_lines, root=root)
    manifest = {
        "schema": "glyph-skeleton-manifest-v1",
        "harness_version": HARNESS_VERSION,
        "typescript": entries[0][1].typescript if entries else None,
        "min_body_lines": min_body_lines,
        "paths": [rel for rel, _ in entries],
        "sha256": hashes,
        "skeleton_sha256": hashlib.sha256(document.encode("utf-8")).hexdigest(),
    }
    state_dir.mkdir()
    try:
        (state_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        skel_path.write_text(document, encoding="utf-8", newline="\n")
    except OSError:
        shutil.rmtree(state_dir, ignore_errors=True)
        skel_path.unlink(missing_ok=True)
        raise
    elided = sum(s.elided for _, r in entries for s in r.symbols)
    return (
        f"skeletonised {len(entries)} file(s); source_chars={source_chars} "
        f"skeleton_chars={len(document)} elided={elided}"
    )


def cmd_hydrate(root: Path, rel: str, symbol: str) -> str:
    path, normalized = _source_path(root, rel)
    _, text = _read(path)
    try:
        return f"// {normalized} :: {symbol}\n" + hydrate_text(text, symbol, lang=_lang(normalized))
    except SkeletonError as exc:
        raise SkeletonError(f"{normalized}: {exc}") from exc


def _load_manifest(root: Path) -> dict:
    _, state_dir = _artifact_paths(root)
    manifest_path = state_dir / "manifest.json"
    if _is_reparse_point(state_dir) or not manifest_path.is_file():
        raise SkeletonError("no skeleton manifest (run skeleton first)")
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def cmd_status(root: Path) -> str:
    manifest = _load_manifest(root)
    lines = []
    for rel in manifest["paths"]:
        path = root / rel
        if not path.is_file():
            lines.append(f"missing {rel}")
            continue
        same = hashlib.sha256(path.read_bytes()).hexdigest() == manifest["sha256"][rel]
        lines.append(f"{'unchanged' if same else 'changed'} {rel}")
    return "\n".join(lines)


def cmd_reset(root: Path) -> str:
    skel_path, state_dir = _artifact_paths(root)
    for p in (skel_path, state_dir):
        if _is_reparse_point(p):
            raise SkeletonError(f"refusing to remove linked artifact: {p.name}")
    if not skel_path.exists() and not state_dir.exists():
        raise SkeletonError("nothing to reset")
    if state_dir.exists():
        shutil.rmtree(state_dir)
    skel_path.unlink(missing_ok=True)
    return "removed skeleton artifacts"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Glyph Track C skeleton harness")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("skeleton", help="Write SKELETON.md + manifest for TypeScript/C# paths")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--path", action="append", dest="paths", default=[])
    p.add_argument("--dir", action="append", dest="dirs", default=[], help="add every .ts/.tsx/.cs file under this folder")
    p.add_argument("--min-body-lines", type=int, default=DEFAULT_MIN_BODY_LINES)
    p = sub.add_parser("hydrate", help="Print one symbol's current source")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--path", required=True)
    p.add_argument("--symbol", required=True)
    for name, help_text in (("status", "Report changed skeletonised files"), ("reset", "Remove harness artifacts")):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--root", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        root = _root(args.root)
        if args.cmd == "skeleton":
            paths = list(args.paths) + [p for d in args.dirs for p in expand_dir(root, d)]
            if not paths:
                raise SkeletonError("give --path or --dir")
            print(cmd_skeleton(root, paths, args.min_body_lines))
        elif args.cmd == "hydrate":
            sys.stdout.write(cmd_hydrate(root, args.path, args.symbol))
        elif args.cmd == "status":
            print(cmd_status(root))
        elif args.cmd == "reset":
            print(cmd_reset(root))
    except (SkeletonError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
