# Glyph Lab Results Registry

## Status legend

- **Exploratory** — useful for hypothesis formation; not a superiority claim.
- **Matched** — Track A controls satisfied for the listed arms.
- **Incomplete** — insufficient evidence.

## Registered protocols

| ID | Track | Protocol | Status | Notes |
|---|---|---|---|---|
| G-A0 | A — Naming codec | `EVALUATION-PROTOCOL.md` (W1, codec v0) | **Exploratory** (n=1 pair) | Both arms passed independent verify on `qwen-code:qwen3.8-max` |

## Tooling evidence (not a model comparison)

| Check | Result |
|---|---|
| `python labs/glyph/test_codec.py` | 15/15 pass |
| `python labs/glyph/test_w1_harness.py` | 24/24 pass |
| `python labs/glyph/test_run_metrics.py` | 5/5 pass |
| Full suite (`python -m unittest discover` from `labs/glyph`) | 44/44 pass |
| Derived G-A0 metrics | `labs/glyph/runs/g-a0-metrics.json`; repeated extraction is byte-stable and original run artifacts remain unchanged |
| B1 W1 smoke in isolated fixture copy | Encode → Glyph edit → decode → `test:b1` pass → typecheck pass → exact reset; no fixture source change |

## G-A0 matched pair (2026-11-19)

| Item | Value |
|---|---|
| Fixture | `fixtures/routing-benchmark-ts` |
| Baseline tag | `benchmark-b1-stab` |
| Baseline commit | `a92eb1dd18b158b8c2670ac70f68dcca08faec00` |
| Raw worktree | `fixtures/fixture-runs/g-a0-raw` |
| Glyph worktree | `fixtures/fixture-runs/g-a0-glyph` |
| Packets | `labs/glyph/packets/G-A0-raw-b1.md`, `labs/glyph/packets/G-A0-glyph-b1.md` |
| Provider/model | `qwen-code` / `qwen3.8-max` (same both arms) |
| Approval | `--approval-mode yolo` |
| Dispatch order | Raw → Glyph |
| Codex attempt | Incomplete earlier (usage limit); superseded by qwen route |

### Outcomes (independent parent verification)

| Arm | Session | Elapsed (meta, non-comparative) | Final assistant `total_tokens` | Final result `total_tokens` | Owned diff | `test:b1` | `typecheck` | `git diff --check` | Outcome |
|---|---|---|---|---|---|---|---|---|---|
| Raw | `c8ada1e3-9732-43ac-a82d-e42a5eac5592` | 300s | 24502 (`[41]`) | 188177 (`[42]`) | `email.ts` only (+`.toLowerCase()`) | 0 | 0 | 0 | **Passed** |
| Glyph | `e3786876-a662-4552-ba16-39b09f819662` | 445s | 31429 (`[52]`) | 254611 (`[53]`) | Worker edited Glyph `g7a`/`g2b`; W1 decode → same human diff | 0 (after decode) | 0 | 0 | **Passed** |

Token values are derived by `labs/glyph/runs/g_a0_metrics.py` from the committed UTF-8 JSON arrays and stored in `labs/glyph/runs/g-a0-metrics.json`; bracketed indexes are zero-based. Extraction rule: final assistant is the last `type: "assistant"` item with integer `message.usage.total_tokens`; final result is the last `type: "result"` item with integer `usage.total_tokens`. The originally published `Last total_tokens` values 23279 (raw `[38]`) and 26367 (glyph `[40]`) came from `.meta` `total_tokens_last`, were intermediate assistant envelopes, and are now superseded rather than treated as final totals.

Glyph worker post-edit form before decode:

```ts
export function g7a(g2b: string): string {
    return g2b.trim().toLowerCase();
}
```

### Scope notes

- Tracked source change on both arms: only `src/domain/email.ts`.
- Glyph arm also had harness-owned untracked artifacts (`LEGEND.md`, `.glyph/`, `GLYPH-RULES.md`, packet copy) — not worker scope drift.
- Both worktrees grew incidental `?? .ijfw/` from the worker environment; not part of acceptance.

### Honest limits

- **Exploratory**, n=1, single dispatch order (Raw→Glyph).
- Route is **not** the originally intended `openai-codex:gpt-5.6-luna`; Codex was quota-blocked.
- Elapsed comes from raw `.meta`; final-assistant and final-result token columns come from raw JSON envelopes (warm-cache possible). None is a speed, cost, token-efficiency, or model ranking.
- Does **not** prove typed Glyph names help or hurt versus raw — only that this small-model-class worker can complete B1 in both presentations under W1.
- Does not reopen frozen Luna B4 claims.

### Artifacts

- `labs/glyph/runs/g-a0-raw-qwen.{json,err,meta}`
- `labs/glyph/runs/g-a0-glyph-qwen.{json,err,meta}`
- Derived metrics: `labs/glyph/runs/g-a0-metrics.json`, SHA-256 `d304d124d0ef7cf04e03da9540bb19fe48ffc990c77c32a217b6d4b7e879f974`
- Extractor: `labs/glyph/runs/g_a0_metrics.py`; original JSON/meta artifacts are read-only
- Prompts: `labs/glyph/runs/g-a0-*-prompt.txt`

## Hardened codec readiness

### Frozen baseline (2026-11-28, commit `b6b578c`)

| Item | Value |
|---|---|
| Codec version/profile | `0` / `single-file-function-v1` |
| Verified `codec.py` SHA-256 | `8d360224694bb4650c41a7aef5e8cc5e0f68a2fbfe1e4fc8e4e259d34198da7e` |
| Revision state | Committed at `b6b578ce3df1f7541a0320b380924be6eeb85cf5`; the SHA-256 is the frozen identity for that baseline |
| Codec regressions | `python test_codec.py` — 15/15 pass from `labs/glyph` |
| W1 regressions | `python test_w1_harness.py` — 19/19 pass from `labs/glyph` |
| Syntax check | `python -m py_compile codec.py w1_harness.py test_codec.py test_w1_harness.py` — pass |
| Baseline typecheck | `pnpm run typecheck` from fixture root — pass |
| Baseline B1 | `pnpm run test:b1` from fixture root — expected fail: `Alice@Example.COM` vs `alice@example.com` |
| Isolated W1 acceptance | Temporary fixture copy; Vitest 1/1 pass and TypeScript pass after Glyph-form `.trim().toLowerCase()` edit and decode |
| Reset | Exact original bytes restored; `LEGEND.md` and `.glyph/` absent |
| Scope | `fixtures/routing-benchmark-ts` unchanged |

This table is scoped to the committed `b6b578c` baseline, including the W1 count that was current at that commit.

### Ralph 3 freeze (2026-11-28)

| Item | Value |
|---|---|
| Revision state | Commit containing this table; record its SHA before n>1 dispatch |
| Verified `codec.py` SHA-256 | `071ab4060b1870dd569cce24dfba60773ccd656289532e63eb09eed9e1374f54` |
| Extractor SHA-256 | `runs/g_a0_metrics.py` = `5c40eafe0049e00b287b6873392d56e208955dae4437403eeb2577481e9b1a02` |
| Derived sidecar SHA-256 | `runs/g-a0-metrics.json` = `d304d124d0ef7cf04e03da9540bb19fe48ffc990c77c32a217b6d4b7e879f974`; unchanged after extractor hardening |
| Full regressions | `python -m unittest discover` from `labs/glyph` — 44/44 pass: 15 codec, 24 W1, 5 run metrics |
| Syntax check | `python -m py_compile codec.py w1_harness.py test_codec.py test_w1_harness.py test_run_metrics.py runs/g_a0_metrics.py` — pass |
| Isolated W1 acceptance | Temporary fixture copy with junctioned `node_modules`; encode → Glyph-form `.trim().toLowerCase()` → decode → Vitest pass → `tsc --noEmit` pass |
| Reset | Exact original bytes restored; `LEGEND.md` and `.glyph/` absent |
| Scope | All 252 non-`node_modules` files in `fixtures/routing-benchmark-ts` hash-matched before and after smoke |
| Frozen G-A0 artifacts | Raw/Glyph JSON and meta SHA-256s unchanged |
| Independent review | No Critical issue. One Important stale registry count was fixed; one Minor boolean `total_tokens` acceptance was hardened with a red-first regression |

This is tooling-readiness evidence, not a model comparison. G-A0 remains exploratory; n>1 must satisfy the pre-registered, randomized, normalized-capture gate in `EVALUATION-PROTOCOL.md`. Before dispatch, record the commit containing this table plus the verified `codec.py` SHA-256 as the new frozen codec identity.

## Next

Optional: n>1 with randomized order; frequency-gated rename; or retry intended Luna-class Codex route when quota allows. Track B/C still deferred.
