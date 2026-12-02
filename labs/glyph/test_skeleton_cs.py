#!/usr/bin/env python3
"""Track C skeleton harness: C# (Roslyn bridge) tests.

Run:  python labs/glyph/test_skeleton_cs.py
Needs: dotnet on PATH and `dotnet build -c Release labs/glyph/skeleton_cs` (pinned Roslyn).
"""
from __future__ import annotations

import io
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import skeleton_harness as sh  # noqa: E402
from skeleton_harness import SkeletonError  # noqa: E402

CS_AVAILABLE = shutil.which("dotnet") is not None and sh.CS_BRIDGE_DLL.is_file()
REQUIRES_CS = unittest.skipUnless(CS_AVAILABLE, "dotnet + built labs/glyph/skeleton_cs required")

SAMPLE = """\
using System;

namespace Demo;

/// <summary>Counts things.</summary>
public sealed class Counter(int start)
{
    private int _value = start;

    public int Value => _value;

    /// <summary>Adds and reports.</summary>
    public int Add(int amount)
    {
        var before = _value;
        _value += amount;
        return before;
    }

    public int Add(int a, int b)
    {
        var sum = a + b;
        _value += sum;
        return _value;
    }

    public void Reset() { _value = 0; }

    public string Describe() =>
        string.Join(",",
            _value,
            start);

    public sealed class Nested
    {
        public static int Twice(int x)
        {
            var y = x * 2;
            return y;
        }
    }
}
"""


def _cli(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = sh.main(list(args))
    return code, out.getvalue(), err.getvalue()


@REQUIRES_CS
class CsOutlineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.res = sh.outline_text(SAMPLE, 4, lang="csharp")

    def test_long_method_body_elided_with_line_range(self) -> None:
        self.assertIn("public int Add(int amount)\n    { /* L14-18 */ }", self.res.skeleton)
        self.assertNotIn("var before", self.res.skeleton)

    def test_short_body_and_doc_comments_kept(self) -> None:
        self.assertIn("public void Reset() { _value = 0; }", self.res.skeleton)
        self.assertIn("/// <summary>Adds and reports.</summary>", self.res.skeleton)
        self.assertIn("public int Value => _value;", self.res.skeleton)

    def test_multiline_expression_body_elided(self) -> None:
        self.assertIn("public string Describe() { /* L29-32 */ }", self.res.skeleton)

    def test_names_qualify_nested_types_and_number_overloads(self) -> None:
        names = [s.name for s in self.res.symbols]
        self.assertIn("Counter.Add", names)
        self.assertIn("Counter.Add#2", names)
        self.assertIn("Counter.Nested.Twice", names)
        self.assertIn("Counter.Reset", names)

    def test_parser_version_reported(self) -> None:
        self.assertTrue(self.res.typescript.startswith("roslyn "), self.res.typescript)

    def test_syntax_error_fails_closed(self) -> None:
        with self.assertRaises(SkeletonError) as ctx:
            sh.outline_text("class A { void M( { }", 4, lang="csharp")
        self.assertIn("syntax error", str(ctx.exception))


@REQUIRES_CS
class CsHydrateTests(unittest.TestCase):
    def test_hydrate_method_with_doc_comment(self) -> None:
        out = sh.hydrate_text(SAMPLE, "Counter.Add", lang="csharp")
        self.assertIn("  12|     /// <summary>Adds and reports.</summary>", out)
        self.assertIn("  15|         var before = _value;", out)
        self.assertNotIn("var sum", out)

    def test_hydrate_overload_and_nested(self) -> None:
        self.assertIn("var sum = a + b;", sh.hydrate_text(SAMPLE, "Counter.Add#2", lang="csharp"))
        self.assertIn("var y = x * 2;", sh.hydrate_text(SAMPLE, "Counter.Nested.Twice", lang="csharp"))

    def test_unknown_symbol_lists_candidates(self) -> None:
        with self.assertRaises(SkeletonError) as ctx:
            sh.hydrate_text(SAMPLE, "Counter.Nope", lang="csharp")
        self.assertIn("Counter.Add#2", str(ctx.exception))


@REQUIRES_CS
class CsCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "src").mkdir()
        (self.root / "src" / "Counter.cs").write_text(SAMPLE, encoding="utf-8", newline="\n")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_skeleton_uses_csharp_fence_and_hydrate_works(self) -> None:
        code, out, err = _cli("skeleton", "--root", str(self.root), "--path", "src/Counter.cs")
        self.assertEqual(code, 0, err)
        doc = (self.root / "SKELETON.md").read_text(encoding="utf-8")
        self.assertIn("```csharp", doc)
        self.assertIn("{ /* L14-18 */ }", doc)
        code, out, err = _cli("hydrate", "--root", str(self.root), "--path", "src/Counter.cs", "--symbol", "Counter.Add")
        self.assertEqual(code, 0, err)
        self.assertIn("var before = _value;", out)


class DirExpansionTests(unittest.TestCase):
    def test_dir_lists_supported_sources_sorted_and_skips_build_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ("src/B/Two.cs", "src/A/One.cs", "src/A/obj/Gen.cs", "src/A/bin/X.cs",
                        "src/web/node_modules/m.ts", "src/web/app.ts", "src/readme.md"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("x", encoding="utf-8")
            self.assertEqual(sh.expand_dir(root, "src"), ["src/A/One.cs", "src/B/Two.cs", "src/web/app.ts"])

    def test_dir_must_stay_inside_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SkeletonError):
                sh.expand_dir(Path(tmp), "..")

    def test_cli_requires_path_or_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = _cli("skeleton", "--root", tmp)
            self.assertEqual(code, 2)
            self.assertIn("--path or --dir", err)


class CsPathTests(unittest.TestCase):
    def test_cs_suffix_accepted_by_language_detection(self) -> None:
        self.assertEqual(sh._lang("src/A.cs"), "csharp")
        self.assertEqual(sh._lang("src/a.ts"), "ts")
        self.assertEqual(sh._lang("src/a.tsx"), "tsx")
        with self.assertRaises(SkeletonError):
            sh._lang("notes.md")


if __name__ == "__main__":
    unittest.main()
