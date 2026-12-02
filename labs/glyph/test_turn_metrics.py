#!/usr/bin/env python3
"""Tests for runs/turn_metrics.py (Track C run extractor; read-only)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs"
spec = importlib.util.spec_from_file_location("turn_metrics", RUNS / "turn_metrics.py")
tm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tm)  # type: ignore[union-attr]

W = "C:\\w\\fixture-runs\\c0-skel"


def _assistant(mid, tools=(), usage=None, text=None):
    content = [{"type": "text", "text": text}] if text else []
    content += [{"type": "tool_use", "id": f"{mid}-{i}", "name": n, "input": inp} for i, (n, inp) in enumerate(tools)]
    return {"type": "assistant", "message": {"id": mid, "content": content, "usage": usage or {}}}


RESULT = {
    "type": "result",
    "subtype": "success",
    "num_turns": 4,
    "usage": {"input_tokens": 1000, "cache_read_input_tokens": 800, "output_tokens": 50, "total_tokens": 1050},
}

SAMPLE = [
    {"type": "system", "subtype": "init"},
    _assistant("m0", text="thinking"),  # streamed partial, no tools
    _assistant("m1", [("read_file", {"file_path": W + "\\SKELETON.md"}), ("read_file", {"file_path": W + "\\src\\domain\\users.ts"})]),
    _assistant("m2", [("run_shell_command", {"command": "python C:/lab/skeleton_harness.py hydrate --root . --path src/api/routes.ts --symbol Router.handle"})]),
    _assistant("m2", [("run_shell_command", {"command": "python C:/lab/skeleton_harness.py hydrate --root . --path src/api/routes.ts --symbol Router.handle"})]),  # duplicate envelope of same message
    _assistant("m3", [("edit", {"file_path": W + "\\src\\api\\routes.ts"}), ("run_shell_command", {"command": "type src\\API\\Routes.ts"})]),
    _assistant("m4", [("run_shell_command", {"command": "pnpm run typecheck"})]),
    RESULT,
]

SKELETONISED = ["src/domain/users.ts", "src/api/routes.ts"]


class TurnMetricsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.m = tm.build_metrics(SAMPLE, skeletonised=SKELETONISED, cache_read_ratio=0.1)

    def test_tool_turns_count_distinct_messages_with_tool_use(self) -> None:
        self.assertEqual(self.m["tool_turns"], 4)
        self.assertEqual(self.m["num_turns_reported"], 4)

    def test_tool_calls_by_name(self) -> None:
        self.assertEqual(self.m["tool_calls"], {"edit": 1, "read_file": 2, "run_shell_command": 3})

    def test_hydrate_calls_counted_and_not_bypass(self) -> None:
        self.assertEqual(self.m["hydrate_calls"], 1)

    def test_bypass_reads_full_reads_of_skeletonised_files(self) -> None:
        self.assertEqual(self.m["bypass_reads"], {"src/domain/users.ts": 1})
        self.assertEqual(self.m["bypass_shell_mentions"], {"src/api/routes.ts": 1})

    def test_edits_are_not_bypass(self) -> None:
        self.assertNotIn("src/api/routes.ts", self.m["bypass_reads"])

    def test_usage_and_cache_weighted_input(self) -> None:
        u = self.m["final_result_usage"]
        self.assertEqual(u["total_tokens"], 1050)
        self.assertEqual(self.m["uncached_input"], 200)
        self.assertAlmostEqual(self.m["cache_weighted_input"], 280.0)

    def test_missing_result_fails_closed(self) -> None:
        with self.assertRaises(tm.MetricsError):
            tm.build_metrics(SAMPLE[:-1], skeletonised=[], cache_read_ratio=0.1)

    def test_boolean_usage_rejected(self) -> None:
        bad = dict(RESULT, usage=dict(RESULT["usage"], input_tokens=True))
        with self.assertRaises(tm.MetricsError):
            tm.build_metrics(SAMPLE[:-1] + [bad], skeletonised=[], cache_read_ratio=0.1)

    def test_ratio_out_of_range_rejected(self) -> None:
        with self.assertRaises(tm.MetricsError):
            tm.build_metrics(SAMPLE, skeletonised=[], cache_read_ratio=1.5)

    def test_cli_writes_sidecar_without_touching_artifact_and_refuses_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            art = Path(tmp) / "run.json"
            art.write_text(json.dumps(SAMPLE), encoding="utf-8")
            before = hashlib.sha256(art.read_bytes()).hexdigest()
            out = Path(tmp) / "run-metrics.json"
            argv = ["--artifact", str(art), "--skeletonised", SKELETONISED[0], "--skeletonised", SKELETONISED[1],
                    "--cache-read-ratio", "0.1", "--out", str(out)]
            self.assertEqual(tm.main(argv), 0)
            self.assertEqual(hashlib.sha256(art.read_bytes()).hexdigest(), before)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["schema"], "glyph-turn-metrics-v1")
            self.assertEqual(data["artifact"]["sha256"], before)
            self.assertEqual(tm.main(argv), 2)

    def test_jsonl_artifact_loads(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            art = Path(tmp) / "run.jsonl"
            art.write_text("\n".join(json.dumps(x) for x in SAMPLE) + "\n", encoding="utf-8")
            self.assertEqual(tm.load_artifact(art), SAMPLE)

    def test_anthropic_usage_normalised_and_weighted(self) -> None:
        init = {"type": "system", "subtype": "init", "apiKeySource": "none", "model": "claude-sonnet-5-5"}
        cc_tools = [
            _assistant("c1", [("Read", {"file_path": W + "\\src\\domain\\users.ts"}), ("Read", {"file_path": W + "\\SKELETON.md"})]),
            _assistant("c2", [("Bash", {"command": "python C:/lab/skeleton_harness.py hydrate --root . --path src/api/routes.ts --symbol Router.handle"})]),
        ]
        result = {
            "type": "result", "num_turns": 3, "total_cost_usd": 0.5,
            "usage": {"input_tokens": 100, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 10000,
                      "output_tokens": 50, "cache_creation": {"ephemeral_5m_input_tokens": 200, "ephemeral_1h_input_tokens": 800}},
        }
        m = tm.build_metrics([init, *cc_tools, result], skeletonised=SKELETONISED, cache_read_ratio=0.05,
                             cache_write_5m_ratio=1.25, cache_write_1h_ratio=2.0)
        u = m["final_result_usage"]
        self.assertEqual(m["usage_schema"], "anthropic")
        self.assertEqual(u["input_tokens"], 11100)  # all input, cached or not
        self.assertEqual(u["cache_read_input_tokens"], 10000)
        self.assertEqual(u["cache_creation_input_tokens"], 1000)
        self.assertEqual(u["total_tokens"], 11150)
        self.assertEqual(m["uncached_input"], 1100)
        self.assertAlmostEqual(m["cache_weighted_input"], 100 + 250 + 1600 + 500)
        self.assertEqual(m["api_key_source"], "none")
        self.assertEqual(m["reported_cost_usd"], 0.5)
        self.assertEqual(m["tool_turns"], 2)
        self.assertEqual(m["hydrate_calls"], 1)
        self.assertEqual(m["bypass_reads"], {"src/domain/users.ts": 1})

    def test_qwen_usage_schema_unchanged(self) -> None:
        self.assertEqual(self.m["usage_schema"], "total_tokens")
        self.assertIsNone(self.m["api_key_source"])

    def test_g_a0_artifacts_turn_counts(self) -> None:
        raw = tm.build_metrics(tm.load_artifact(RUNS / "g-a0-raw-qwen.json"), skeletonised=[], cache_read_ratio=0.1)
        glyph = tm.build_metrics(tm.load_artifact(RUNS / "g-a0-glyph-qwen.json"), skeletonised=[], cache_read_ratio=0.1)
        self.assertEqual((raw["tool_turns"], glyph["tool_turns"]), (8, 10))
        self.assertEqual((raw["num_turns_reported"], glyph["num_turns_reported"]), (9, 11))
        self.assertEqual(raw["final_result_usage"]["total_tokens"], 188177)
        self.assertEqual(glyph["final_result_usage"]["total_tokens"], 254611)


if __name__ == "__main__":
    unittest.main()
