#!/usr/bin/env python3
"""Harness-side token measurements for Glyph Track A (rename) vs Track C (skeleton).

Read-only: never writes the files it measures. Python sources only (uses `ast`).

For each file:
  - src:      tokens of the original source
  - glyph:    tokens after renaming every user-defined binding (function/class
              names, parameters, assigned names; not attributes, imports,
              builtins, keywords or `self`) to `g9<serial>` ids
  - legend:   tokens of a minimal `gid  name` legend for that file
  - skeleton: tokens of an `ast.unparse` view where every function body is
              replaced by its docstring (if any) plus `...`

The tokenizer is a proxy (tiktoken `o200k_base` by default), not the worker
model's own tokenizer. Results are directional, not a model-cost claim.

Usage:
  python runs/token_share.py [--tiktoken-path DIR] [--encoding NAME] FILE.py...
"""
from __future__ import annotations

import argparse
import ast
import builtins
import io
import itertools
import keyword
import string
import sys
import tokenize

EXCLUDED = set(dir(builtins)) | set(keyword.kwlist) | {"self", "cls"}


def glyph_ids():
    letters = string.ascii_lowercase
    serials = itertools.chain(letters, (a + b for a in letters for b in letters))
    return (f"g9{s}" for s in serials)


def user_bindings(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
    return names - EXCLUDED


def rename(src: str, mapping: dict[str, str]) -> str:
    toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    lines = src.splitlines(keepends=True)
    hits = [t for t in toks if t.type == tokenize.NAME and t.string in mapping]
    for t in sorted(hits, key=lambda t: t.start, reverse=True):
        row, col = t.start
        line = lines[row - 1]
        lines[row - 1] = line[:col] + mapping[t.string] + line[t.end[1]:]
    return "".join(lines)


def skeleton(src: str) -> str:
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            first = node.body[0] if node.body else None
            doc = (
                [first]
                if isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
                else []
            )
            node.body = doc + [ast.Expr(ast.Constant(...))]
    return ast.unparse(tree)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tiktoken-path", help="extra sys.path entry holding tiktoken")
    ap.add_argument("--encoding", default="o200k_base")
    ap.add_argument("files", nargs="+")
    args = ap.parse_args(argv)
    if args.tiktoken_path:
        sys.path.insert(0, args.tiktoken_path)
    import tiktoken  # noqa: PLC0415

    enc = tiktoken.get_encoding(args.encoding)
    count = lambda s: len(enc.encode(s))  # noqa: E731

    totals = dict(src=0, glyph=0, legend=0, skeleton=0)
    print(f"encoding={args.encoding}")
    for path in args.files:
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
        ids = glyph_ids()
        mapping = {name: next(ids) for name in sorted(user_bindings(ast.parse(src)))}
        legend = "\n".join(f"{g}  {name}" for name, g in mapping.items())
        row = dict(
            src=count(src),
            glyph=count(rename(src, mapping)),
            legend=count(legend),
            skeleton=count(skeleton(src)),
        )
        for k in totals:
            totals[k] += row[k]
        print(
            f"{path}: src={row['src']} glyph={row['glyph']} legend={row['legend']} "
            f"skeleton={row['skeleton']} ids={len(mapping)}"
        )
    t = totals
    print(
        f"TOTAL src={t['src']} glyph={t['glyph']} ({(t['glyph'] - t['src']) / t['src']:+.1%}) "
        f"glyph+legend={t['glyph'] + t['legend']} ({(t['glyph'] + t['legend'] - t['src']) / t['src']:+.1%}) "
        f"skeleton={t['skeleton']} ({(t['skeleton'] - t['src']) / t['src']:+.1%})"
    )
    for word in ["path", "source", "normalizeEmail", "rawInput", "g7a", "g2b", "g9ab"]:
        print(f"  ' {word}' -> {count(' ' + word)} tokens")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
