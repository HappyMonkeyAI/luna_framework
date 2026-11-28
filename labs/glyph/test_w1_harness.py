#!/usr/bin/env python3
"""W1 harness tests: encode → edit glyphs → decode keeps edits.

Run:  python labs/glyph/test_w1_harness.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from codec import CodecError, decode_paths, decode_paths_from_edits, encode_paths, encode_text  # noqa: E402

SAMPLE = """\
export function normalizeEmail(value: string): string {
    return value.trim();
}
"""


class W1HarnessTests(unittest.TestCase):
    def test_decode_preserves_worker_body_edits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "src" / "domain" / "email.ts"
            path.parent.mkdir(parents=True)
            path.write_text(SAMPLE, encoding="utf-8")
            encode_paths(root, ["src/domain/email.ts"])
            body = path.read_text(encoding="utf-8")
            import re
            m = re.search(r"return (g2[a-z]+)\.trim\(\);", body)
            self.assertIsNotNone(m)
            assert m
            param = m.group(1)
            edited = body.replace(
                f"return {param}.trim();",
                f"return {param}.trim().toLowerCase();",
            )
            path.write_text(edited, encoding="utf-8")
            n = decode_paths_from_edits(root)
            self.assertEqual(n, 1)
            final = path.read_text(encoding="utf-8")
            self.assertIn("normalizeEmail", final)
            self.assertIn("value.trim().toLowerCase()", final)
            self.assertNotIn("g7", final)

    def test_decode_preserves_worker_newlines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            original = SAMPLE.replace("\n", "\r\n").encode("utf-8")
            path.write_bytes(original)
            encode_paths(root, ["a.ts"])
            encoded = path.read_bytes()
            path.write_bytes(encoded.replace(b".trim();", b".trim().toLowerCase();"))
            self.assertEqual(decode_paths_from_edits(root), 1)
            self.assertEqual(
                path.read_bytes(),
                original.replace(b".trim();", b".trim().toLowerCase();"),
            )

    def test_decode_rejects_unknown_glyph_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            path.write_text(SAMPLE, encoding="utf-8")
            encode_paths(root, ["a.ts"])
            body = path.read_text(encoding="utf-8")
            edited = body.replace("return ", "return g7z(").replace(".trim();", ".trim());")
            path.write_text(edited, encoding="utf-8")
            with self.assertRaises(CodecError):
                decode_paths_from_edits(root)
            self.assertEqual(path.read_text(encoding="utf-8"), edited)

    def test_decode_rejects_missing_mapping_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            path.write_text(SAMPLE, encoding="utf-8")
            encode_paths(root, ["a.ts"])
            map_path = root / ".glyph" / "map.json"
            payload = json.loads(map_path.read_text(encoding="utf-8"))
            payload["entries"] = payload["entries"][1:]
            map_path.write_text(json.dumps(payload), encoding="utf-8")
            encoded = path.read_bytes()
            with self.assertRaises(CodecError):
                decode_paths_from_edits(root)
            self.assertEqual(path.read_bytes(), encoded)

    def test_reset_restores_exact_bytes_and_removes_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            original = SAMPLE.replace("\n", "\r\n").encode("utf-8")
            path.write_bytes(original)
            encode_paths(root, ["a.ts"])
            self.assertEqual(decode_paths(root), 1)
            self.assertEqual(path.read_bytes(), original)
            self.assertFalse((root / "LEGEND.md").exists())
            self.assertFalse((root / ".glyph" / "map.json").exists())
            self.assertFalse((root / ".glyph").exists())

    def test_reset_preserves_lf_exactly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            original = SAMPLE.encode("utf-8")
            path.write_bytes(original)
            encode_paths(root, ["a.ts"])
            decode_paths(root)
            self.assertEqual(path.read_bytes(), original)

    def test_reset_preserves_unrelated_glyph_directory_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            original = SAMPLE.encode("utf-8")
            path.write_bytes(original)
            encode_paths(root, ["a.ts"])
            extra = root / ".glyph" / "keep.txt"
            extra.write_text("user-owned", encoding="utf-8")
            self.assertEqual(decode_paths(root), 1)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(extra.read_text(encoding="utf-8"), "user-owned")
            self.assertFalse((root / ".glyph" / "map.json").exists())
            self.assertFalse((root / "LEGEND.md").exists())

    def test_encode_rejects_path_escape(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "root"
            root.mkdir()
            outside = base / "outside.ts"
            outside.write_text(SAMPLE, encoding="utf-8")
            with self.assertRaises(CodecError):
                encode_paths(root, ["../outside.ts"])
            self.assertEqual(outside.read_text(encoding="utf-8"), SAMPLE)

    def test_decode_rejects_corrupt_map(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            path.write_text(SAMPLE, encoding="utf-8")
            encode_paths(root, ["a.ts"])
            edited = path.read_text(encoding="utf-8")
            (root / ".glyph" / "map.json").write_text("{", encoding="utf-8")
            with self.assertRaises(CodecError):
                decode_paths_from_edits(root)
            self.assertEqual(path.read_text(encoding="utf-8"), edited)

    def test_decode_rejects_wrong_codec_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            path.write_text(SAMPLE, encoding="utf-8")
            encode_paths(root, ["a.ts"])
            map_path = root / ".glyph" / "map.json"
            payload = json.loads(map_path.read_text(encoding="utf-8"))
            payload["codec_version"] = 999
            map_path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaises(CodecError):
                decode_paths_from_edits(root)

    def test_decode_rejects_wrong_codec_profile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            path.write_text(SAMPLE, encoding="utf-8")
            encode_paths(root, ["a.ts"])
            map_path = root / ".glyph" / "map.json"
            payload = json.loads(map_path.read_text(encoding="utf-8"))
            payload["codec_profile"] = "other-profile"
            map_path.write_text(json.dumps(payload), encoding="utf-8")
            encoded = path.read_bytes()
            with self.assertRaises(CodecError):
                decode_paths_from_edits(root)
            self.assertEqual(path.read_bytes(), encoded)

    def test_decode_rejects_duplicate_glyph_entries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            path.write_text(SAMPLE, encoding="utf-8")
            encode_paths(root, ["a.ts"])
            map_path = root / ".glyph" / "map.json"
            payload = json.loads(map_path.read_text(encoding="utf-8"))
            payload["entries"][1]["glyph"] = payload["entries"][0]["glyph"]
            map_path.write_text(json.dumps(payload), encoding="utf-8")
            encoded = path.read_bytes()
            with self.assertRaises(CodecError):
                decode_paths_from_edits(root)
            self.assertEqual(path.read_bytes(), encoded)

    def test_decode_rejects_mismatched_original_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            path.write_text(SAMPLE, encoding="utf-8")
            encode_paths(root, ["a.ts"])
            map_path = root / ".glyph" / "map.json"
            payload = json.loads(map_path.read_text(encoding="utf-8"))
            payload["originals"] = {"b.ts": payload["originals"]["a.ts"]}
            map_path.write_text(json.dumps(payload), encoding="utf-8")
            encoded = path.read_bytes()
            with self.assertRaises(CodecError):
                decode_paths_from_edits(root)
            self.assertEqual(path.read_bytes(), encoded)

    def test_decode_rejects_case_variant_artifact_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "legend.md"
            path.write_text(SAMPLE, encoding="utf-8")
            original = path.read_bytes()
            _encoded, entries = encode_text(SAMPLE, path="legend.md")
            (root / ".glyph").mkdir()
            map_path = root / ".glyph" / "map.json"
            map_path.write_text(
                json.dumps(
                    {
                        "codec_version": 0,
                        "codec_profile": "single-file-function-v1",
                        "paths": ["legend.md"],
                        "originals": {"legend.md": SAMPLE},
                        "entries": [
                            {
                                "glyph": entry.glyph,
                                "human": entry.human,
                                "kind": entry.kind,
                                "anchor": entry.anchor,
                            }
                            for entry in entries
                        ],
                    }
                ),
                encoding="utf-8",
            )
            original_map = map_path.read_bytes()
            with self.assertRaises(CodecError):
                decode_paths(root)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(map_path.read_bytes(), original_map)

    def test_decode_rejects_map_path_escape(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "root"
            root.mkdir()
            outside = base / "outside.ts"
            encoded, entries = encode_text(SAMPLE, path="outside.ts")
            outside.write_text(encoded, encoding="utf-8")
            (root / ".glyph").mkdir()
            (root / ".glyph" / "map.json").write_text(
                json.dumps(
                    {
                        "codec_version": 0,
                        "codec_profile": "single-file-function-v1",
                        "paths": ["../outside.ts"],
                        "originals": {"../outside.ts": SAMPLE},
                        "entries": [
                            {
                                "glyph": entry.glyph,
                                "human": entry.human,
                                "kind": entry.kind,
                                "anchor": entry.anchor,
                            }
                            for entry in entries
                        ],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(CodecError):
                decode_paths_from_edits(root)
            self.assertEqual(outside.read_text(encoding="utf-8"), encoded)

    def test_encode_rolls_back_when_legend_write_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            path.write_text(SAMPLE, encoding="utf-8")
            (root / "LEGEND.md").mkdir()
            with self.assertRaises(CodecError):
                encode_paths(root, ["a.ts"])
            self.assertEqual(path.read_text(encoding="utf-8"), SAMPLE)
            self.assertFalse((root / ".glyph" / "map.json").exists())

    def test_encode_refuses_existing_map(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            path.write_text(SAMPLE, encoding="utf-8")
            (root / ".glyph").mkdir()
            map_path = root / ".glyph" / "map.json"
            map_path.write_text("user-owned", encoding="utf-8")
            with self.assertRaises(CodecError):
                encode_paths(root, ["a.ts"])
            self.assertEqual(path.read_text(encoding="utf-8"), SAMPLE)
            self.assertEqual(map_path.read_text(encoding="utf-8"), "user-owned")
            self.assertFalse((root / "LEGEND.md").exists())

    def test_encode_rolls_back_when_later_replace_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            original = SAMPLE.encode("utf-8")
            path.write_bytes(original)
            real_replace = Path.replace

            def fail_legend_replace(temp_path: Path, target: Path) -> Path:
                if target.name == "LEGEND.md":
                    raise OSError("simulated legend replacement failure")
                return real_replace(temp_path, target)

            with patch.object(Path, "replace", fail_legend_replace):
                with self.assertRaises(CodecError):
                    encode_paths(root, ["a.ts"])
            self.assertEqual(path.read_bytes(), original)
            self.assertFalse((root / "LEGEND.md").exists())
            self.assertFalse((root / ".glyph" / "map.json").exists())
            self.assertFalse((root / ".glyph").exists())

    def test_encode_refuses_existing_legend(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "a.ts"
            path.write_text(SAMPLE, encoding="utf-8")
            legend = root / "LEGEND.md"
            legend.write_text("user-owned", encoding="utf-8")
            with self.assertRaises(CodecError):
                encode_paths(root, ["a.ts"])
            self.assertEqual(path.read_text(encoding="utf-8"), SAMPLE)
            self.assertEqual(legend.read_text(encoding="utf-8"), "user-owned")


if __name__ == "__main__":
    unittest.main()
