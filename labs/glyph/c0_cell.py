#!/usr/bin/env python3
"""Track C cell tool: build fixture, prepare arm worktrees, verify, remove.

  python labs/glyph/c0_cell.py build-fixture --config packets/C0-echoes.json --source <repo> --fixture <dir>
  python labs/glyph/c0_cell.py prepare --config ... --fixture <dir> --deps-from <repo> --worktree <dir> --arm raw|skeleton
  python labs/glyph/c0_cell.py verify  --config ... --worktree <dir> --source <repo> --out <verify.json>
  python labs/glyph/c0_cell.py remove  --config ... --fixture <dir> --worktree <dir>

Dependencies are junctioned (Windows) or symlinked from --deps-from, after
checking that its lockfile is byte-identical to the baseline's. `remove` unlinks
those links *before* deleting the worktree and refuses if any other link
remains, so a recursive delete can never reach the real node_modules.
`verify` runs acceptance, the full suite, typecheck and `git diff --check`,
classifies changed paths, then runs the fix commit's regression test (the
hidden root-cause check) and restores the original test bytes.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


class CellError(Exception):
    pass


def load_config(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _git(cwd: Path, *args: str, check: bool = True, binary: bool = False):
    proc = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, check=False)
    if check and proc.returncode != 0:
        raise CellError(f"git {' '.join(args)} failed: {proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc.stdout if binary else proc.stdout.decode("utf-8", "replace")


# --- link safety ----------------------------------------------------------------


def is_link(path: Path) -> bool:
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


def _make_link(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        proc = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True)
        if proc.returncode != 0:
            raise CellError(f"mklink failed for {link}")
    else:
        link.symlink_to(target, target_is_directory=True)


def _unlink(link: Path) -> None:
    if os.name == "nt" and not link.is_symlink():
        os.rmdir(link)  # removes a junction itself, never its target's contents
    else:
        link.unlink()


def unlink_dependency_links(worktree: Path, cfg: dict) -> list[Path]:
    removed = []
    for rel in cfg["node_modules_dirs"]:
        path = worktree / rel
        if not os.path.lexists(path):
            continue
        if not is_link(path):
            raise CellError(f"{rel} is a real directory, not a dependency link; refusing")
        _unlink(path)
        if os.path.lexists(path):
            raise CellError(f"failed to unlink {rel}")
        removed.append(path)
    return removed


def find_links(root: Path) -> list[Path]:
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        for name in list(dirnames) + filenames:
            p = Path(dirpath) / name
            if is_link(p):
                found.append(p)
                if name in dirnames:
                    dirnames.remove(name)
    return sorted(found)


# --- change classification --------------------------------------------------------


def _unquote(path: str) -> str:
    if len(path) >= 2 and path[0] == '"' and path[-1] == '"':
        return path[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape").encode("latin-1").decode("utf-8")
    return path


def _is_test(path: str) -> bool:
    if "/tests/" in f"/{path}" or path.endswith((".test.ts", ".spec.ts", ".test.tsx", ".spec.tsx")):
        return True
    # C#: anything inside a *.Tests project folder.
    return any(part.endswith(".Tests") for part in path.split("/")[:-1])


def classify_changes(porcelain: list[str], cfg: dict) -> dict[str, list[str]]:
    paths: set[str] = set()
    for line in porcelain:
        if not line.strip():
            continue
        body = line[3:]
        for part in body.split(" -> ") if line[0] in "RC" else [body]:
            paths.add(_unquote(part.strip()))
    out = {"owned": [], "harness": [], "drift": []}
    for p in sorted(paths):
        if any(p == a or (a.endswith("/") and p.startswith(a)) for a in cfg["harness_artifacts"]):
            out["harness"].append(p)
        elif p.startswith(cfg["owned_prefix"]) and not _is_test(p):
            out["owned"].append(p)
        else:
            out["drift"].append(p)
    return out


# --- commands ---------------------------------------------------------------------


def cmd_build_fixture(cfg: dict, source: Path, fixture: Path) -> str:
    if fixture.exists():
        raise CellError(f"fixture already exists: {fixture}")
    # autocrlf off: the archive must carry the committed blob bytes, not a Windows checkout's CRLF.
    data = _git(source, "-c", "core.autocrlf=false", "archive", "--format=tar", cfg["baseline_commit"], binary=True)
    fixture.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(fixture, filter="data")
    _git(fixture, "init", "-q")
    _git(fixture, "config", "core.autocrlf", "false")
    _git(fixture, "add", "-A")
    # Windows checkouts drop the executable bit; copy file modes from the source tree.
    for row in _git(source, "ls-tree", "-r", cfg["baseline_commit"]).splitlines():
        meta, path = row.split("\t", 1)
        if meta.startswith("100755 "):
            _git(fixture, "update-index", "--chmod=+x", "--", path)
    _git(fixture, "-c", "user.name=glyph-lab", "-c", "user.email=glyph-lab@localhost", "commit", "-q",
         "-m", f"baseline: {cfg['source_repo_name']}@{cfg['baseline_commit'][:7]} (parent of {cfg['fix_commit'][:7]})")
    source_tree = _git(source, "rev-parse", f"{cfg['baseline_commit']}^{{tree}}").strip()
    fixture_tree = _git(fixture, "rev-parse", "HEAD^{tree}").strip()
    if source_tree != fixture_tree:
        raise CellError(f"fixture tree {fixture_tree} != source tree {source_tree}; bytes differ from baseline")
    _git(fixture, "tag", cfg["baseline_tag"])
    return (f"fixture {fixture} at {_git(fixture, 'rev-parse', 'HEAD').strip()} tagged {cfg['baseline_tag']}; "
            f"tree {fixture_tree} == source tree")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_deps(cfg: dict, deps_from: Path, fixture: Path) -> str:
    """Lockfile guard for junctioned node_modules. Configs without a lockfile (C#: NuGet restores by version) skip it."""
    lock = cfg.get("lockfile")
    if not lock:
        return "deps check skipped (no lockfile)"
    # Compare git blob ids: hash-object applies the same eol normalisation as a commit would.
    deps_blob = _git(deps_from, "hash-object", "--", lock).strip()
    base_blob = _git(fixture, "rev-parse", f"{cfg['baseline_tag']}:{lock}").strip()
    if deps_blob != base_blob:
        raise CellError(f"{lock} in --deps-from ({deps_blob[:12]}) differs from baseline ({base_blob[:12]}); dependencies would not match")
    return f"{lock} matches baseline"


def hidden_argv(cfg: dict) -> list[str]:
    rel = Path(cfg["hidden_test"]).relative_to(cfg["package_dir"]).as_posix()
    template = cfg.get("hidden_cmd") or ["npx", "vitest", "run", "{rel}"]
    return [a.replace("{rel}", rel) for a in template]


def cmd_prepare(cfg: dict, fixture: Path, deps_from: Path, worktree: Path, arm: str) -> str:
    if arm not in ("raw", "skeleton"):
        raise CellError("arm must be raw or skeleton")
    if worktree.exists():
        raise CellError(f"worktree already exists: {worktree}")
    check_deps(cfg, deps_from, fixture)
    _git(fixture, "worktree", "add", "-q", "--detach", str(worktree), cfg["baseline_tag"])
    for rel in cfg["node_modules_dirs"]:
        target = deps_from / rel
        if not target.is_dir():
            raise CellError(f"missing dependency dir in --deps-from: {rel}")
        _make_link(worktree / rel, target)
    note = ""
    if arm == "skeleton":
        argv = [sys.executable, str(HERE / "skeleton_harness.py"), "skeleton", "--root", str(worktree)]
        for rel in cfg["read_set"]:
            argv += ["--path", rel]
        proc = subprocess.run(argv, capture_output=True, text=True)
        if proc.returncode != 0:
            raise CellError(f"skeleton failed: {proc.stderr.strip()}")
        note = "; " + proc.stdout.strip()
    status = _git(worktree, "status", "--porcelain", "--untracked-files=all").splitlines()
    unexpected = classify_changes(status, cfg)
    if unexpected["owned"] or unexpected["drift"]:
        raise CellError(f"worktree not clean after prepare: {unexpected}")
    return f"prepared {arm} worktree {worktree} at {_git(worktree, 'rev-parse', 'HEAD').strip()}{note}"


def _run(argv: list[str], cwd: Path) -> dict:
    exe = shutil.which(argv[0])
    if exe is None:
        raise CellError(f"command not found: {argv[0]}")
    proc = subprocess.run([exe, *argv[1:]], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = [ln for ln in (proc.stdout + proc.stderr).splitlines() if ln.strip()][-4:]
    return {"argv": argv, "exit": proc.returncode, "tail": tail}


def cmd_verify(cfg: dict, worktree: Path, source: Path, out: Path) -> dict:
    if out.exists():
        raise CellError(f"refusing to overwrite {out}")
    pkg = worktree / cfg["package_dir"]
    result = {
        "schema": "glyph-c0-verify-v1",
        "task": cfg["task"],
        "worktree": worktree.name,
        "head": _git(worktree, "rev-parse", "HEAD").strip(),
        "utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "acceptance": _run(cfg["acceptance"], pkg),
        "suite": _run(cfg["suite"], pkg),
        "typecheck": _run(cfg["typecheck"], pkg),
        "diff_check": {"exit": subprocess.run(["git", "-C", str(worktree), "diff", "--check"], capture_output=True).returncode},
        "changes": classify_changes(_git(worktree, "status", "--porcelain", "--untracked-files=all").splitlines(), cfg),
        "diff": _git(worktree, "diff", "--", cfg["owned_prefix"]),
    }
    hidden = worktree / cfg["hidden_test"]
    original = hidden.read_bytes() if hidden.exists() else None
    try:
        hidden.write_bytes(_git(source, "show", f"{cfg['fix_commit']}:{cfg['hidden_test']}", binary=True))
        result["hidden_root_cause_test"] = _run(hidden_argv(cfg), pkg)
    finally:
        if original is None:
            hidden.unlink(missing_ok=True)
        else:
            hidden.write_bytes(original)
    if (hidden.read_bytes() if hidden.exists() else None) != original:
        raise CellError("failed to restore hidden test file")
    ok = all(result[k]["exit"] == 0 for k in ("acceptance", "suite", "typecheck", "diff_check"))
    result["outcome"] = "passed" if ok and not result["changes"]["drift"] and result["changes"]["owned"] else "failed"
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    return result


def cmd_remove(cfg: dict, fixture: Path, worktree: Path) -> str:
    if not worktree.is_dir():
        raise CellError(f"no worktree at {worktree}")
    removed = unlink_dependency_links(worktree, cfg)
    leftover = find_links(worktree)
    if leftover:
        raise CellError(f"refusing to delete; links remain: {[str(p) for p in leftover]}")
    _git(fixture, "worktree", "remove", "--force", str(worktree))
    return f"unlinked {len(removed)} dependency link(s); removed worktree {worktree}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Track C cell tool")
    sub = ap.add_subparsers(dest="cmd", required=True)
    specs = {
        "build-fixture": ["source", "fixture"],
        "prepare": ["fixture", "deps-from", "worktree", "arm"],
        "verify": ["worktree", "source", "out"],
        "remove": ["fixture", "worktree"],
    }
    for name, opts in specs.items():
        p = sub.add_parser(name)
        p.add_argument("--config", type=Path, required=True)
        for o in opts:
            p.add_argument(f"--{o}", required=True, type=str if o == "arm" else Path)
    a = ap.parse_args(argv)
    try:
        cfg = load_config(a.config)
        if a.cmd == "build-fixture":
            print(cmd_build_fixture(cfg, a.source.resolve(), a.fixture.resolve()))
        elif a.cmd == "prepare":
            print(cmd_prepare(cfg, a.fixture.resolve(), a.deps_from.resolve(), a.worktree.resolve(), a.arm))
        elif a.cmd == "verify":
            r = cmd_verify(cfg, a.worktree.resolve(), a.source.resolve(), a.out.resolve())
            print(f"{r['outcome']}: acceptance={r['acceptance']['exit']} suite={r['suite']['exit']} "
                  f"typecheck={r['typecheck']['exit']} diff_check={r['diff_check']['exit']} "
                  f"hidden={r['hidden_root_cause_test']['exit']} drift={r['changes']['drift']}")
        elif a.cmd == "remove":
            print(cmd_remove(cfg, a.fixture.resolve(), a.worktree.resolve()))
    except (CellError, OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
