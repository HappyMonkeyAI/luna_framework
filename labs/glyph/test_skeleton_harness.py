#!/usr/bin/env python3
"""Track C skeleton harness tests.

Run:  python labs/glyph/test_skeleton_harness.py
Needs: node on PATH and `npm install` in labs/glyph (pinned typescript).
"""
from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import skeleton_harness as sh  # noqa: E402
from skeleton_harness import SkeletonError  # noqa: E402

TS_AVAILABLE = shutil.which("node") is not None and (HERE / "node_modules" / "typescript").is_dir()
REQUIRES_TS = unittest.skipUnless(TS_AVAILABLE, "node + labs/glyph/node_modules/typescript required (npm install)")

SAMPLE = """\
import { readFileSync } from "node:fs";

export interface User {
    email: string;
    active: boolean;
}

/** Normalise an email for comparison. */
export function normalizeEmail(value: string): string {
    const trimmed = value.trim();
    const lowered = trimmed.toLowerCase();
    return lowered;
}

export function short(x: number): number {
    return x + 1;
}

export const loadUsers = (path: string): User[] => {
    const raw = readFileSync(path, "utf-8");
    const parsed = JSON.parse(raw) as User[];
    return parsed.filter((u) => u.active);
};

export class Registry {
    private readonly users: User[] = [];

    constructor(seed: User[]) {
        for (const u of seed) {
            this.users.push(u);
        }
    }

    find(email: string): User | undefined {
        const key = normalizeEmail(email);
        return this.users.find((u) => normalizeEmail(u.email) === key);
    }
}
"""


def _cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = sh.main(list(argv))
    return code, out.getvalue(), err.getvalue()


@REQUIRES_TS
class OutlineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.result = sh.outline_text(SAMPLE, min_body_lines=4)
        self.text = self.result.skeleton

    def test_long_function_body_elided_with_line_range(self) -> None:
        self.assertIn("export function normalizeEmail(value: string): string { /* L9-13 */ }", self.text)
        self.assertNotIn("toLowerCase", self.text)

    def test_jsdoc_imports_interfaces_and_fields_kept(self) -> None:
        self.assertIn("/** Normalise an email for comparison. */", self.text)
        self.assertIn('import { readFileSync } from "node:fs";', self.text)
        self.assertIn("    email: string;", self.text)
        self.assertIn("    private readonly users: User[] = [];", self.text)

    def test_short_body_kept_verbatim(self) -> None:
        self.assertIn("export function short(x: number): number {\n    return x + 1;\n}", self.text)

    def test_const_arrow_and_class_members_elided(self) -> None:
        self.assertIn("export const loadUsers = (path: string): User[] => { /* L19-23 */ };", self.text)
        self.assertIn("    constructor(seed: User[]) { /* L28-32 */ }", self.text)
        self.assertIn("    find(email: string): User | undefined { /* L34-37 */ }", self.text)
        self.assertNotIn("JSON.parse", self.text)
        self.assertNotIn("this.users.push", self.text)

    def test_symbols_listed_with_qualified_names_and_lines(self) -> None:
        got = {(s.name, s.start_line, s.end_line, s.elided) for s in self.result.symbols}
        self.assertIn(("normalizeEmail", 8, 13, True), got)
        self.assertIn(("short", 15, 17, False), got)
        self.assertIn(("loadUsers", 19, 23, True), got)
        self.assertIn(("Registry.constructor", 28, 32, True), got)
        self.assertIn(("Registry.find", 34, 37, True), got)

    def test_skeleton_is_smaller_and_deterministic(self) -> None:
        self.assertLess(len(self.text), len(SAMPLE))
        self.assertEqual(self.text, sh.outline_text(SAMPLE, min_body_lines=4).skeleton)

    def test_crlf_source_gets_same_line_numbers(self) -> None:
        crlf = sh.outline_text(SAMPLE.replace("\n", "\r\n"), min_body_lines=4)
        self.assertEqual(
            [(s.name, s.start_line, s.end_line) for s in crlf.symbols],
            [(s.name, s.start_line, s.end_line) for s in self.result.symbols],
        )

    def test_non_bmp_text_does_not_shift_elision(self) -> None:
        source = 'const tag = "\U0001F600";\n' + SAMPLE
        text = sh.outline_text(source, min_body_lines=4).skeleton
        self.assertIn("export function normalizeEmail(value: string): string { /* L10-14 */ }", text)

    def test_tsx_parsed_as_jsx_when_requested(self) -> None:
        src = (
            "export function Card(props: { title: string }) {\n"
            "    const t = props.title.trim();\n"
            "    return <div className=\"card\">{t}</div>;\n"
            "}\n"
        )
        with self.assertRaises(SkeletonError):
            sh.outline_text(src, min_body_lines=4)
        text = sh.outline_text(src, min_body_lines=4, tsx=True).skeleton
        self.assertIn("export function Card(props: { title: string }) { /* L1-4 */ }", text)
        self.assertIn("return <div", sh.hydrate_text(src, "Card", tsx=True))

    def test_syntax_error_fails_closed(self) -> None:
        with self.assertRaises(SkeletonError):
            sh.outline_text("export function broken( {\n", min_body_lines=4)


@REQUIRES_TS
class HydrateTests(unittest.TestCase):
    def test_hydrate_returns_numbered_symbol_with_jsdoc(self) -> None:
        out = sh.hydrate_text(SAMPLE, "normalizeEmail")
        self.assertTrue(out.startswith("   8| /** Normalise an email for comparison. */\n"))
        self.assertIn("  11|     const lowered = trimmed.toLowerCase();\n", out)
        self.assertTrue(out.rstrip("\n").endswith("  13| }"))

    def test_hydrate_qualified_method(self) -> None:
        out = sh.hydrate_text(SAMPLE, "Registry.find")
        self.assertIn("  35|         const key = normalizeEmail(email);", out)
        self.assertNotIn("constructor", out)

    def test_hydrate_unknown_symbol_lists_candidates(self) -> None:
        with self.assertRaises(SkeletonError) as ctx:
            sh.hydrate_text(SAMPLE, "nope")
        self.assertIn("Registry.find", str(ctx.exception))

    def test_hydrate_overload_returns_implementation(self) -> None:
        src = (
            "export function f(a: string): string;\n"
            "export function f(a: number): number;\n"
            "export function f(a: any): any {\n"
            "    return a;\n"
            "}\n"
        )
        out = sh.hydrate_text(src, "f")
        self.assertIn("   3| export function f(a: any): any {", out)


@REQUIRES_TS
class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.src = self.root / "src" / "users.ts"
        self.src.parent.mkdir(parents=True)
        self.src.write_bytes(SAMPLE.encode("utf-8"))
        self.original = self.src.read_bytes()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_skeleton_writes_artifacts_and_never_touches_source(self) -> None:
        code, out, err = _cli("skeleton", "--root", str(self.root), "--path", "src/users.ts")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.src.read_bytes(), self.original)
        doc = (self.root / "SKELETON.md").read_text(encoding="utf-8")
        self.assertIn("## src/users.ts", doc)
        self.assertIn("skeleton_harness.py hydrate", doc)
        self.assertIn("{ /* L9-13 */ }", doc)
        manifest = json.loads((self.root / ".skeleton" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["paths"], ["src/users.ts"])
        self.assertIn("src/users.ts", manifest["sha256"])
        self.assertIn("skeleton_chars", out)

    def test_hydrate_command_has_no_drive_colon(self) -> None:
        # Claude Code allow-rules use ':' as the prefix separator, so `C:/...` cannot be matched.
        root = HERE.parent.parent / "fixtures" / "fixture-runs" / "c0-x"
        doc = sh.render_document([], 4, root=root)
        line = next(ln for ln in doc.splitlines() if "hydrate" in ln and "python" in ln)
        self.assertIn("`python ../../../labs/glyph/skeleton_harness.py hydrate --root .", line)
        self.assertNotIn(":/", line)

    def test_skeleton_output_is_byte_stable(self) -> None:
        _cli("skeleton", "--root", str(self.root), "--path", "src/users.ts")
        first = (self.root / "SKELETON.md").read_bytes()
        _cli("reset", "--root", str(self.root))
        _cli("skeleton", "--root", str(self.root), "--path", "src/users.ts")
        self.assertEqual((self.root / "SKELETON.md").read_bytes(), first)

    def test_skeleton_refuses_existing_artifacts(self) -> None:
        (self.root / "SKELETON.md").write_text("x", encoding="utf-8")
        code, _, err = _cli("skeleton", "--root", str(self.root), "--path", "src/users.ts")
        self.assertEqual(code, 2)
        self.assertIn("SKELETON.md", err)
        self.assertEqual((self.root / "SKELETON.md").read_text(encoding="utf-8"), "x")

    def test_hydrate_reads_current_file_after_edit(self) -> None:
        _cli("skeleton", "--root", str(self.root), "--path", "src/users.ts")
        self.src.write_text(SAMPLE.replace("toLowerCase", "toUpperCase"), encoding="utf-8")
        code, out, err = _cli("hydrate", "--root", str(self.root), "--path", "src/users.ts", "--symbol", "normalizeEmail")
        self.assertEqual(code, 0, err)
        self.assertIn("toUpperCase", out)

    def test_status_reports_changed_files(self) -> None:
        _cli("skeleton", "--root", str(self.root), "--path", "src/users.ts")
        code, out, _ = _cli("status", "--root", str(self.root))
        self.assertEqual(code, 0)
        self.assertIn("unchanged src/users.ts", out)
        self.src.write_text(SAMPLE + "\n// edit\n", encoding="utf-8")
        _, out, _ = _cli("status", "--root", str(self.root))
        self.assertIn("changed src/users.ts", out)

    def test_reset_removes_only_artifacts(self) -> None:
        _cli("skeleton", "--root", str(self.root), "--path", "src/users.ts")
        code, _, err = _cli("reset", "--root", str(self.root))
        self.assertEqual(code, 0, err)
        self.assertFalse((self.root / "SKELETON.md").exists())
        self.assertFalse((self.root / ".skeleton").exists())
        self.assertEqual(self.src.read_bytes(), self.original)

    def test_reset_without_artifacts_fails(self) -> None:
        code, _, err = _cli("reset", "--root", str(self.root))
        self.assertEqual(code, 2)
        self.assertIn("nothing to reset", err)

    def test_rejects_unsafe_paths(self) -> None:
        for bad in ["../outside.ts", str(self.src), "SKELETON.md", ".skeleton/manifest.json"]:
            with self.subTest(path=bad):
                code, _, err = _cli("skeleton", "--root", str(self.root), "--path", bad)
                self.assertEqual(code, 2, bad)
                self.assertFalse((self.root / "SKELETON.md").exists())

    def test_cli_handles_tsx_files(self) -> None:
        view = self.root / "src" / "Card.tsx"
        view.write_text("export function Card() {\n    const a = 1;\n    return <b>{a}</b>;\n}\n", encoding="utf-8")
        code, _, err = _cli("skeleton", "--root", str(self.root), "--path", "src/Card.tsx")
        self.assertEqual(code, 0, err)
        code, out, err = _cli("hydrate", "--root", str(self.root), "--path", "src/Card.tsx", "--symbol", "Card")
        self.assertEqual(code, 0, err)
        self.assertIn("<b>{a}</b>", out)

    def test_rejects_non_typescript_path(self) -> None:
        (self.root / "notes.md").write_text("# hi", encoding="utf-8")
        code, _, err = _cli("skeleton", "--root", str(self.root), "--path", "notes.md")
        self.assertEqual(code, 2)
        self.assertIn(".ts", err)

    def test_script_runs_as_subprocess(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(HERE / "skeleton_harness.py"), "hydrate", "--root", str(self.root),
             "--path", "src/users.ts", "--symbol", "short"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("return x + 1;", proc.stdout)


if __name__ == "__main__":
    unittest.main()
