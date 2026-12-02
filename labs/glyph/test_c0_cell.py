#!/usr/bin/env python3
"""Tests for c0_cell.py: change classification and junction-safe worktree removal."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import c0_cell  # noqa: E402

CFG = {
    "owned_prefix": "packages/server/src/",
    "harness_artifacts": ["SKELETON.md", ".skeleton/"],
    "node_modules_dirs": ["node_modules", "packages/server/node_modules"],
}


def _link(link: Path, target: Path) -> None:
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
    else:
        link.symlink_to(target, target_is_directory=True)


class ClassifyTests(unittest.TestCase):
    def test_owned_harness_and_drift(self) -> None:
        porcelain = [
            " M packages/server/src/turn-resolution/supply-resolver.ts",
            "?? SKELETON.md",
            "?? .skeleton/manifest.json",
            " M packages/server/tests/turn-resolution/turn-pipeline.test.ts",
            " M packages/server/src/foo.test.ts",
            "?? .qwen/session.json",
            " M package.json",
        ]
        got = c0_cell.classify_changes(porcelain, CFG)
        self.assertEqual(got["owned"], ["packages/server/src/turn-resolution/supply-resolver.ts"])
        self.assertEqual(got["harness"], [".skeleton/manifest.json", "SKELETON.md"])
        self.assertEqual(
            got["drift"],
            [".qwen/session.json", "package.json", "packages/server/src/foo.test.ts",
             "packages/server/tests/turn-resolution/turn-pipeline.test.ts"],
        )

    def test_rename_uses_both_paths(self) -> None:
        got = c0_cell.classify_changes(["R  packages/server/src/a.ts -> packages/server/src/b.ts"], CFG)
        self.assertEqual(got["owned"], ["packages/server/src/a.ts", "packages/server/src/b.ts"])

    def test_quoted_paths_unquoted(self) -> None:
        got = c0_cell.classify_changes(['?? "packages/server/src/with space.ts"'], CFG)
        self.assertEqual(got["owned"], ["packages/server/src/with space.ts"])


class JunctionSafetyTests(unittest.TestCase):
    def test_unlink_dependency_links_never_touches_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            target = tmp / "real_node_modules"
            (target / "pkg").mkdir(parents=True)
            (target / "pkg" / "index.js").write_text("keep me", encoding="utf-8")
            wt = tmp / "wt"
            (wt / "packages" / "server").mkdir(parents=True)
            _link(wt / "node_modules", target)
            _link(wt / "packages" / "server" / "node_modules", target)
            removed = c0_cell.unlink_dependency_links(wt, CFG)
            self.assertEqual(len(removed), 2)
            self.assertFalse(os.path.lexists(wt / "node_modules"))
            self.assertEqual((target / "pkg" / "index.js").read_text(encoding="utf-8"), "keep me")

    def test_unlink_refuses_real_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wt = Path(tmp)
            (wt / "node_modules" / "x").mkdir(parents=True)
            with self.assertRaises(c0_cell.CellError):
                c0_cell.unlink_dependency_links(wt, CFG)
            self.assertTrue((wt / "node_modules" / "x").is_dir())

    def test_find_links_reports_unexpected_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            target = tmp / "t"
            target.mkdir()
            wt = tmp / "wt"
            (wt / "src").mkdir(parents=True)
            _link(wt / "src" / "sneaky", target)
            self.assertEqual(c0_cell.find_links(wt), [wt / "src" / "sneaky"])


if __name__ == "__main__":
    unittest.main()
