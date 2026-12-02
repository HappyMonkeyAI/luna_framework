#!/usr/bin/env python3
"""Tests for c0_dispatch.py: subscription-only guards, worker argv, seeded order."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import c0_dispatch as cd  # noqa: E402


class GuardTests(unittest.TestCase):
    def test_env_strips_every_api_billing_variable(self) -> None:
        env = cd.worker_env({
            "PATH": "x", "ANTHROPIC_API_KEY": "k", "ANTHROPIC_AUTH_TOKEN": "t", "ANTHROPIC_BASE_URL": "u",
            "CLAUDE_CODE_USE_BEDROCK": "1", "CLAUDE_CODE_USE_VERTEX": "1", "CLAUDE_CODE_USE_FOUNDRY": "1",
            "ANTHROPIC_PROFILE": "p",
        })
        self.assertEqual(env, {"PATH": "x"})

    def test_argv_never_bare_and_subscription_safe(self) -> None:
        argv = cd.worker_argv("claude", model="claude-sonnet-5-5", effort="high")
        self.assertNotIn("--bare", argv)
        self.assertNotIn("--settings", argv)
        self.assertIn("--strict-mcp-config", argv)
        self.assertEqual(argv[argv.index("--tools") + 1], "Read,Edit,Write,Grep,Glob,Bash")
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "dontAsk")
        self.assertEqual(argv[argv.index("--model") + 1], "claude-sonnet-5-5")

    def test_allowed_tools_cover_packet_commands_and_hydrate(self) -> None:
        argv = cd.worker_argv("claude", model="m", effort="high")
        allowed = argv[argv.index("--allowedTools") + 1].split(",")
        for rule in ("Read", "Grep", "Glob", "Edit(./**)", "Write(./**)", "Bash(npx vitest run:*)",
                     "Bash(npx tsc:*)", "Bash(git diff:*)", "Bash(cd:*)", "Bash(echo:*)"):
            self.assertIn(rule, allowed)
        self.assertTrue(any("skeleton_harness.py hydrate" in r for r in allowed))

    def test_auth_check(self) -> None:
        cd.check_init({"type": "system", "subtype": "init", "apiKeySource": "none"})
        for bad in ("ANTHROPIC_API_KEY", "apiKeyHelper", None):
            with self.assertRaises(cd.DispatchError):
                cd.check_init({"type": "system", "subtype": "init", "apiKeySource": bad})


class OrderTests(unittest.TestCase):
    def test_seeded_order_matches_preregistration(self) -> None:
        self.assertEqual(
            cd.cell_order(20261202, 3),
            [(1, "raw"), (1, "skeleton"), (2, "skeleton"), (2, "raw"), (3, "raw"), (3, "skeleton")],
        )

    def test_c0_study_keeps_frozen_seed_and_arms(self) -> None:
        s = cd.STUDIES["c0"]
        self.assertEqual((s.seed, s.prefix, s.arms), (20261202, "c0", ("raw", "skeleton")))
        self.assertEqual(cd.cell_order(s.seed, 3, s.arms), cd.cell_order(20261202, 3))


class StudyTests(unittest.TestCase):
    def test_c0b_study_has_own_packets_seed_and_prefix(self) -> None:
        s = cd.STUDIES["c0b"]
        self.assertEqual(s.prefix, "c0b")
        self.assertEqual(s.arms, ("raw-list", "skeleton"))
        self.assertNotEqual(s.seed, cd.STUDIES["c0"].seed)
        self.assertEqual(s.packets["raw-list"].name, "C0b-raw-list-echoes.md")
        self.assertEqual(s.packets["skeleton"].name, "C0b-skeleton-echoes.md")
        for p in s.packets.values():
            self.assertTrue(p.exists(), p)

    def test_c0b_order_uses_its_arm_names(self) -> None:
        s = cd.STUDIES["c0b"]
        order = cd.cell_order(s.seed, 3, s.arms)
        self.assertEqual(len(order), 6)
        for pair in (1, 2, 3):
            self.assertEqual(sorted(a for p, a in order if p == pair), ["raw-list", "skeleton"])

    def test_c0_studies_keep_node_rules_config_and_public_runs(self) -> None:
        for key in ("c0", "c0b"):
            s = cd.STUDIES[key]
            self.assertEqual(s.config.name, "C0-echoes.json")
            self.assertEqual(s.runs, cd.RUNS)
            self.assertIn("Bash(npx vitest run:*)", s.bash_rules)

    def test_c1_study_is_csharp_and_private(self) -> None:
        s = cd.STUDIES["c1"]
        self.assertEqual((s.prefix, s.arms), ("c1", ("raw-list", "skeleton")))
        self.assertNotIn(s.seed, {cd.STUDIES["c0"].seed, cd.STUDIES["c0b"].seed})
        self.assertTrue(s.runs.is_relative_to(cd.REPO / "fixtures"), "C1 artifacts must stay in gitignored fixtures/")
        self.assertTrue(s.config.is_relative_to(cd.REPO / "fixtures"))
        for p in s.packets.values():
            self.assertTrue(p.is_relative_to(cd.REPO / "fixtures"))
        self.assertIn("Bash(dotnet test:*)", s.bash_rules)
        self.assertIn("Bash(dotnet build:*)", s.bash_rules)
        self.assertFalse(any("npx" in r for r in s.bash_rules))

    def test_c2_study_both_arms_plain_worktrees_with_skeleton_generation_allowed(self) -> None:
        s = cd.STUDIES["c2"]
        self.assertEqual((s.prefix, s.arms), ("c2", ("list", "list-fallback")))
        self.assertEqual({cd.prepare_arm(a) for a in s.arms}, {"raw"})
        self.assertNotIn(s.seed, {cd.STUDIES[k].seed for k in ("c0", "c0b", "c1")})
        for p in (s.config, s.runs, *s.packets.values()):
            self.assertTrue(p.is_relative_to(cd.REPO / "fixtures"))
        self.assertIn("Bash(dotnet test:*)", s.bash_rules)
        self.assertIn("Bash(python ../../../labs/glyph/skeleton_harness.py skeleton:*)", s.bash_rules)

    def test_worker_argv_uses_given_bash_rules(self) -> None:
        argv = cd.worker_argv("claude", model="m", effort="high", bash_rules=cd.STUDIES["c1"].bash_rules)
        allowed = argv[argv.index("--allowedTools") + 1].split(",")
        self.assertIn("Bash(dotnet test:*)", allowed)
        self.assertNotIn("Bash(npx vitest run:*)", allowed)
        for rule in ("Read", "Grep", "Glob", "Edit(./**)", "Write(./**)"):
            self.assertIn(rule, allowed)
        self.assertTrue(any("skeleton_harness.py hydrate" in r for r in allowed))

    def test_skeleton_prepare_arm_mapping(self) -> None:
        # c0_cell.prepare only knows raw/skeleton; raw-list is prepared as raw (no SKELETON.md).
        self.assertEqual(cd.prepare_arm("raw-list"), "raw")
        self.assertEqual(cd.prepare_arm("raw"), "raw")
        self.assertEqual(cd.prepare_arm("skeleton"), "skeleton")


if __name__ == "__main__":
    unittest.main()
