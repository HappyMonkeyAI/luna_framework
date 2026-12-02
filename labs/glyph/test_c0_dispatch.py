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


if __name__ == "__main__":
    unittest.main()
