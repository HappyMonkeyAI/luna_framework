#!/usr/bin/env python3
"""Tests for Glyph codec v0 (naming + legend + round-trip).

Run:  python labs/glyph/test_codec.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from codec import (  # noqa: E402
    CodecError,
    decode_text,
    encode_paths,
    encode_text,
    render_legend,
    serial_at,
    type_key_for_kind,
)


SAMPLE = """\
export function normalizeEmail(value: string): string {
    return value.trim();
}
"""


class SerialTests(unittest.TestCase):
    def test_serial_is_base26_letters(self) -> None:
        self.assertEqual(serial_at(0), "a")
        self.assertEqual(serial_at(25), "z")
        self.assertEqual(serial_at(26), "aa")


class TypeKeyTests(unittest.TestCase):
    def test_known_kinds(self) -> None:
        self.assertEqual(type_key_for_kind("function"), "7")
        self.assertEqual(type_key_for_kind("string"), "2")
        self.assertEqual(type_key_for_kind("unknown"), "9")


class EncodeDecodeTests(unittest.TestCase):
    def test_encode_renames_function_and_param(self) -> None:
        encoded, legend = encode_text(SAMPLE, path="src/domain/email.ts")
        self.assertIn("export function g7", encoded)
        self.assertNotIn("normalizeEmail", encoded)
        self.assertNotIn("value", encoded)
        self.assertIn(": string", encoded)  # type annotation text stays
        names = {e.human for e in legend}
        self.assertEqual(names, {"normalizeEmail", "value"})

    def test_round_trip_restores_source(self) -> None:
        encoded, legend = encode_text(SAMPLE, path="src/domain/email.ts")
        restored = decode_text(encoded, legend)
        self.assertEqual(restored, SAMPLE)

    def test_does_not_rename_inside_string_literals(self) -> None:
        src = 'export function label(): string { return "normalizeEmail"; }\n'
        encoded, legend = encode_text(src, path="a.ts")
        self.assertIn('"normalizeEmail"', encoded)
        self.assertEqual(decode_text(encoded, legend), src)

    def test_skips_keywords_and_builtins(self) -> None:
        src = "export function wrap(x: string): string { return String(x); }\n"
        encoded, _legend = encode_text(src, path="a.ts")
        self.assertIn("String(", encoded)

    def test_deterministic_across_calls(self) -> None:
        a, la = encode_text(SAMPLE, path="src/domain/email.ts")
        b, lb = encode_text(SAMPLE, path="src/domain/email.ts")
        self.assertEqual(a, b)
        self.assertEqual(
            [(e.glyph, e.human) for e in la],
            [(e.glyph, e.human) for e in lb],
        )

    def test_serials_follow_source_order(self) -> None:
        src = "export function f(value: string): string { const label = value; return label; }\n"
        _encoded, legend = encode_text(src, path="a.ts")
        self.assertEqual([e.human for e in legend], ["f", "value", "label"])

    def test_property_names_are_not_renamed(self) -> None:
        src = "export function f(value: string): string { const trim = value; return value.trim; }\n"
        encoded, _legend = encode_text(src, path="a.ts")
        self.assertIn(".trim;", encoded)
        self.assertNotIn(".g", encoded)

    def test_glyph_shaped_property_names_round_trip(self) -> None:
        src = "export function f(value: object): unknown { return value.g7tool; }\n"
        encoded, legend = encode_text(src, path="a.ts")
        self.assertIn(".g7tool;", encoded)
        self.assertNotIn("g7tool", [entry.human for entry in legend])
        self.assertEqual(decode_text(encoded, legend), src)

    def test_rejects_unsupported_constructs(self) -> None:
        cases = {
            "template": 'export function f(name: string): string { return `hi ${name}`; }\n',
            "regex": 'export function f(value: string): boolean { return /value/.test(value); }\n',
            "import": 'import { readFile } from "node:fs";\nexport function f(): void { readFile("x"); }\n',
            "shadow": 'export function f(value: string): string { const value = "x"; return value; }\n',
            "glyph": 'export function g7a(): string { return "x"; }\n',
            "object": 'export function f(): object { return { value: 1 }; }\n',
            "arrow": 'export const f = (value: string): string => value;\n',
            "control": 'export function f(value: boolean): string { if (value) { return "x"; } return "y"; }\n',
        }
        for label, src in cases.items():
            with self.subTest(label=label), self.assertRaises(CodecError):
                encode_text(src, path="a.ts")


class LegendTests(unittest.TestCase):
    def test_legend_format_has_glyph_human_kind_anchor(self) -> None:
        _enc, legend = encode_text(SAMPLE, path="src/domain/email.ts")
        text = render_legend(legend)
        self.assertRegex(text, r"g7[a-z]+\s+normalizeEmail\s+function\s+src/domain/email\.ts")
        self.assertRegex(text, r"g2[a-z]+\s+value\s+string\s+")


class PathEncodeTests(unittest.TestCase):
    def test_encode_paths_writes_legend_and_map(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src" / "domain"
            src.mkdir(parents=True)
            target = src / "email.ts"
            target.write_text(SAMPLE, encoding="utf-8")
            result = encode_paths(root, ["src/domain/email.ts"])
            self.assertTrue((root / "LEGEND.md").is_file())
            self.assertTrue((root / ".glyph" / "map.json").is_file())
            body = target.read_text(encoding="utf-8")
            self.assertNotIn("normalizeEmail", body)
            self.assertIn("normalizeEmail", (root / "LEGEND.md").read_text(encoding="utf-8"))
            mapping = json.loads((root / ".glyph" / "map.json").read_text(encoding="utf-8"))
            self.assertIn("entries", mapping)
            self.assertEqual(result.files_encoded, 1)

    def test_encode_missing_path_fails_loudly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(CodecError):
                encode_paths(root, ["nope.ts"])

    def test_rejected_source_is_not_modified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "a.ts"
            source = 'export function f(name: string): string { return `hi ${name}`; }\n'
            target.write_text(source, encoding="utf-8")
            with self.assertRaises(CodecError):
                encode_paths(root, ["a.ts"])
            self.assertEqual(target.read_text(encoding="utf-8"), source)
            self.assertFalse((root / "LEGEND.md").exists())
            self.assertFalse((root / ".glyph" / "map.json").exists())


if __name__ == "__main__":
    unittest.main()
