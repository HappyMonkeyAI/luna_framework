from __future__ import annotations

import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs"
MODULE_PATH = RUNS / "g_a0_metrics.py"
SIDECAR_NAME = "g-a0-metrics.json"

RAW_HASH = "2d2cde928e6bd7a4320f4cda31157729e1b322f12e0faac572e6372b9a55df32"
GLYPH_HASH = "43106a9631ee9bf5435982bff9db16c3ac6e3a3f82a2458a9e4cc5d819c2b4bf"
RAW_META_HASH = "e307e6b7af249a548653956ec714b1d968f8fffdb13a3f65fe34d1480f2a8c21"
GLYPH_META_HASH = "ab4dcf80fad3b0efa10af86542e92d8f4126a98e24a8b57bab7f717bb5cd1f74"


def load_module():
    if not MODULE_PATH.is_file():
        raise FileNotFoundError(f"missing safe extractor: {MODULE_PATH}")
    spec = importlib.util.spec_from_file_location("g_a0_metrics", MODULE_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot import {MODULE_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(directory: Path) -> dict[str, tuple[str, int]]:
    return {
        path.name: (file_hash(path), path.stat().st_size)
        for path in sorted(directory.iterdir())
        if path.is_file() and path.name != SIDECAR_NAME
    }


def write_meta(directory: Path, arm: str, session: str, old_total: int) -> Path:
    path = directory / f"g-a0-{arm}-qwen.meta"
    text = (
        f"route=glyph-g-a0-{arm}\n"
        "provider=test-provider\n"
        "model=test-model\n"
        f"session_id={session}\n"
        f"total_tokens_last={old_total}\n"
        "outcome=passed_independent_verify\n"
    )
    path.write_text(text, encoding="utf-16", newline="\n")
    return path


def assistant(index: int, session: str, total: int) -> dict[str, object]:
    return {
        "type": "assistant",
        "session_id": session,
        "uuid": f"assistant-{index}",
        "message": {
            "usage": {
                "input_tokens": total - 10,
                "output_tokens": 10,
                "cache_read_input_tokens": 0,
                "total_tokens": total,
            }
        },
    }


def result(index: int, session: str, total: int) -> dict[str, object]:
    return {
        "type": "result",
        "session_id": session,
        "uuid": f"result-{index}",
        "usage": {
            "input_tokens": total - 20,
            "output_tokens": 20,
            "cache_read_input_tokens": 0,
            "total_tokens": total,
        },
    }


def write_arm(directory: Path, arm: str, session: str, old_total: int, final_total: int, result_total: int) -> None:
    data = [
        {"type": "system", "session_id": session, "model": "test-model"},
        assistant(1, session, old_total),
        assistant(2, session, final_total),
        result(3, session, result_total),
    ]
    path = directory / f"g-a0-{arm}-qwen.json"
    path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8", newline="\n")
    write_meta(directory, arm, session, old_total)


class GA0MetricsTest(unittest.TestCase):
    def test_extractor_writes_reproducible_sidecar_without_mutating_originals(self) -> None:
        module = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            write_arm(runs, "raw", "raw-session", 23279, 24502, 188177)
            write_arm(runs, "glyph", "glyph-session", 26367, 31429, 254611)
            before = snapshot(runs)

            sidecar = module.write_g_a0_metrics(runs)
            self.assertEqual(sidecar, runs / SIDECAR_NAME)
            first = sidecar.read_bytes()
            payload = json.loads(first.decode("utf-8"))

            self.assertEqual(payload["schema"], "glyph-run-metrics-v1")
            self.assertEqual(payload["arms"]["raw"]["final_assistant"]["index"], 2)
            self.assertEqual(payload["arms"]["raw"]["final_assistant"]["total_tokens"], 24502)
            self.assertEqual(payload["arms"]["raw"]["final_result"]["index"], 3)
            self.assertEqual(payload["arms"]["raw"]["final_result"]["total_tokens"], 188177)
            self.assertEqual(payload["arms"]["raw"]["meta"]["total_tokens_last_superseded"], 23279)
            self.assertEqual(payload["arms"]["glyph"]["final_assistant"]["total_tokens"], 31429)
            self.assertEqual(payload["arms"]["glyph"]["final_result"]["total_tokens"], 254611)
            self.assertEqual(before, snapshot(runs))

            module.write_g_a0_metrics(runs)
            self.assertEqual(first, sidecar.read_bytes())
            self.assertEqual(before, snapshot(runs))

    def test_committed_artifacts_reproduce_final_envelope_values(self) -> None:
        module = load_module()
        before = snapshot(RUNS)

        payload = module.build_g_a0_metrics(RUNS)

        self.assertEqual(before, snapshot(RUNS))
        self.assertEqual(payload["arms"]["raw"]["artifacts"]["json"]["sha256"], RAW_HASH)
        self.assertEqual(payload["arms"]["glyph"]["artifacts"]["json"]["sha256"], GLYPH_HASH)
        self.assertEqual(payload["arms"]["raw"]["artifacts"]["meta"]["sha256"], RAW_META_HASH)
        self.assertEqual(payload["arms"]["glyph"]["artifacts"]["meta"]["sha256"], GLYPH_META_HASH)
        self.assertEqual(payload["arms"]["raw"]["final_assistant"]["index"], 41)
        self.assertEqual(payload["arms"]["raw"]["final_assistant"]["total_tokens"], 24502)
        self.assertEqual(payload["arms"]["raw"]["final_result"]["index"], 42)
        self.assertEqual(payload["arms"]["raw"]["final_result"]["total_tokens"], 188177)
        self.assertEqual(payload["arms"]["glyph"]["final_assistant"]["index"], 52)
        self.assertEqual(payload["arms"]["glyph"]["final_assistant"]["total_tokens"], 31429)
        self.assertEqual(payload["arms"]["glyph"]["final_result"]["index"], 53)
        self.assertEqual(payload["arms"]["glyph"]["final_result"]["total_tokens"], 254611)
        self.assertEqual(payload["arms"]["raw"]["meta"]["session_id"], "c8ada1e3-9732-43ac-a82d-e42a5eac5592")
        self.assertEqual(payload["arms"]["glyph"]["meta"]["session_id"], "e3786876-a662-4552-ba16-39b09f819662")

        expected_sidecar = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
        self.assertEqual((RUNS / SIDECAR_NAME).read_bytes(), expected_sidecar)

    def test_rejects_boolean_total_tokens_as_non_integer(self) -> None:
        module = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            write_arm(runs, "glyph", "glyph-session", 26367, 31429, 254611)
            raw_json = runs / "g-a0-raw-qwen.json"
            raw_json.write_text(
                json.dumps(
                    [
                        {"type": "system", "session_id": "raw-session", "model": "test-model"},
                        {
                            "type": "assistant",
                            "session_id": "raw-session",
                            "message": {
                                "usage": {
                                    "input_tokens": 1,
                                    "output_tokens": 1,
                                    "cache_read_input_tokens": 0,
                                    "total_tokens": True,
                                }
                            },
                        },
                        {
                            "type": "result",
                            "session_id": "raw-session",
                            "usage": {
                                "input_tokens": 1,
                                "output_tokens": 1,
                                "cache_read_input_tokens": 0,
                                "total_tokens": 188177,
                            },
                        },
                    ],
                    separators=(",", ":"),
                ),
                encoding="utf-8",
                newline="\n",
            )
            write_meta(runs, "raw", "raw-session", 23279)
            before = snapshot(runs)

            with self.assertRaises(module.RunMetricsError):
                module.build_g_a0_metrics(runs)

            self.assertEqual(before, snapshot(runs))

    def test_rejects_jsonlines_instead_of_silent_regex_fallback(self) -> None:
        module = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            write_arm(runs, "glyph", "glyph-session", 26367, 31429, 254611)
            bad = runs / "g-a0-raw-qwen.json"
            bad.write_text(
                '{"type":"assistant","message":{"usage":{"total_tokens":24502}}}\n'
                '{"type":"result","usage":{"total_tokens":188177}}\n',
                encoding="utf-8",
                newline="\n",
            )
            write_meta(runs, "raw", "raw-session", 23279)

            with self.assertRaises(module.RunMetricsError):
                module.build_g_a0_metrics(runs)

    def test_destructive_one_off_helpers_are_removed(self) -> None:
        self.assertFalse((RUNS / "_normalize_meta.py").exists())
        self.assertFalse((RUNS / "_parse_qwen.py").exists())


if __name__ == "__main__":
    unittest.main()
