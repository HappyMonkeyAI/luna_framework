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
| Full suite (`python -m unittest discover` from `labs/glyph`) | 44/44 pass (at `b52d268`; see Track C tooling below for the current count) |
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

## Track A token audit (2026-12-02)

Question: does the naming codec reduce tokens? Harness-side and run-log evidence say **no**. A0's token falsifier ("token savings that vanish once the legend is counted") is met. The savings are negative even before the legend is counted.

### Harness-side measurement (not a model run)

| Item | Value |
|---|---|
| Script | `labs/glyph/runs/token_share.py` (read-only; renames user bindings to `g9…`, builds a minimal legend and a body-stripped skeleton) |
| Tokenizer | tiktoken 0.14.0 `o200k_base`; this is a proxy, not the Qwen tokenizer. Qwen also splits digits singly, so `g<digit><serial>` is likely similar |
| Corpus | The 8 tracked `*.py` files at `b52d268` |
| Source | 24,003 tokens |
| Glyph-renamed | 28,468 (**+18.6%**) |
| Glyph + legend | 32,152 (**+33.9%**) |
| Skeleton (signatures + docstrings) | 5,211 (**−78.3%**) |

Per identifier: ` path`, ` source` = 1 token; ` normalizeEmail`, ` rawInput` = 2; ` g7a`, ` g2b`, ` g9ab` = **3**. English names are already compressed by tokenizers trained on code. The `g` + digit + serial shape costs more than the name it replaces.

### G-A0 run logs (re-read; still exploratory, n=1)

- The first-turn input was about 15.4k tokens on both arms. That is the fixed preamble: system prompt, tool definitions and packet. All required files together were about 6 KB of text, so identifier spelling was a negligible share.
- Run cost is driven by **turns × context**. The Glyph arm made 10 tool-call turns vs 8 for Raw (the result items report `num_turns` 11 vs 9), used 2× the output tokens (10,115 vs 5,212), and its final result was 254,611 vs 188,177 tokens (+35%). Weighting cache reads at 0.1 gives 51,215.6 vs 40,542.7 (+26%). These counts come from `runs/turn_metrics.py`; an earlier hand count of 8 vs 6 was wrong and is corrected here. The extra turns went on verification workarounds: tests cannot run on Glyph form, so the worker simulated W1 decode in `%TEMP%`. Single pair, single order, so this is not a ranking.

### Disposition

- Track A is **closed as a token-reduction route**. It may continue only under a separate, non-token hypothesis, such as whether typed names change reasoning quality. Any rerun should give the worker a harness `test` command (decode → test → re-encode), so the arm isn't penalised for friction.
- Token reduction moves to **Track C** (skeleton + lazy hydrate): see `TRACK-C-PROTOCOL.md` (draft, not registered). The −78% above is a harness-side upper bound on read savings, not a run-level result.

## Track C tooling (2026-12-02, not a model comparison)

| Check | Result |
|---|---|
| `python test_skeleton_harness.py` | 23/23 pass (needs node + `npm install` in `labs/glyph`; skipped otherwise) |
| `python test_turn_metrics.py` | 11/11 pass. `runs/turn_metrics.py` is a read-only extractor for tool turns, calls by name, hydrate calls, bypass reads and cache-weighted input; it refuses to overwrite a sidecar |
| `python test_c0_cell.py` | 6/6 pass (change classification; junction-safe removal never touches the link target) |
| Full suite (`python -m unittest discover`) | 86/86 pass (25 skeleton, 11 turn metrics, 6 cell, 15 codec, 24 W1, 5 run metrics) |
| Parser | TypeScript compiler API, `typescript` 5.9.3 pinned exact (7.x has no classic `createSourceFile` API) |
| Real-TS read view | 23 non-test `.ts` files from an unrelated local project: 29,034 → 15,457 tokens (**−46.8%**, `o200k_base` proxy), 0 parse failures |
| Line-endings fix | `.gitattributes` marks `labs/glyph/runs/*.json` `-text`. `test_committed_artifacts_reproduce_final_envelope_values` had failed on Windows checkouts because `core.autocrlf` rewrote the sidecar to CRLF |

Desk research on other levers is in `TOKEN-LEVERS.md` (not lab evidence).

## C0 pre-registration (2026-12-02): **FROZEN** at the commit containing this line

The route was chosen by the owner: Claude Code, subscription login only, never pay-as-you-go API.

| Item | Value |
|---|---|
| Task | `C0-echoes-a2e99bd` (`packets/C0-echoes.json`). The symptom is the failing pipeline test `Turn pipeline treaty lifecycle > persists proposal and lifecycle actions through the returned next-turn state`. The root cause is in `supply-resolver.ts` and the packet does not name it |
| Source | EchoesOfAion (owner's public repo). Baseline `cdf5eff`, the parent of reference fix `a2e99bd` (11 lines, 1 file) |
| Fixture | `fixtures/c0-echoes` (gitignored), commit `e920a4ff05e6e14c12a75555173619f67919eb42`, tag `c0-echoes-baseline`, tree `1cb9b503d712501d5011c7f493f832452e731195`, which **equals the source baseline tree** (checked by `c0_cell.py build-fixture`) |
| Dependencies | Junctioned from the owner's EchoesOfAion checkout. `pnpm-lock.yaml` blob id checked equal to the baseline on every `prepare` |
| Baseline behaviour | Full server suite: 1 failed / 768 passed / 22 skipped. The only failure is the target test. Typecheck passes |
| Reference-fix behaviour | 769 passed / 0 failed. Typecheck passes. The hidden root-cause test (`a2e99bd`'s `supply-resolver.test.ts`) passes; it fails at baseline |
| Read set | 15 files: `turn-resolution/*.ts` (14) + `services/economy.service.ts`. Raw arm **43,129** tokens in full; Skeleton arm `SKELETON.md` **8,672** tokens (−79.9%, `o200k_base` proxy; the `hydrate` path is printed relative) |
| Packets | `packets/C0-raw-echoes.md`, `packets/C0-skeleton-echoes.md`. They differ only in the arm label, required reading and one skeleton handoff line, as the template allows |
| Tool blob ids (`git rev-parse 9c78b62:labs/glyph/<path>`) | `skeleton_harness.py` `155689f`, `skeleton_ts.mjs` `63bbffe`, `c0_cell.py` `548f2fa`, `c0_dispatch.py` `95b5604`, `runs/turn_metrics.py` `85de9cb`, `packets/C0-echoes.json` `fbc77de`, raw packet `741f988`, skeleton packet `72456cd` |
| Design | n = **3 pairs**, one fresh worktree per cell from the tag, removed after verify |
| Order | Seed `20261202`: `random.Random(20261202).choice(['raw-first','skeleton-first'])` drawn 3 times gives **raw-first, skeleton-first, raw-first** |
| Route | Claude Code `2.1.334`, `claude -p`, model `claude-sonnet-5-5`, `--effort high`, `--max-turns 80`, 45 min per cell, run by `c0_dispatch.py`. **Subscription login only**: never `--bare` (it forces API-key auth), API-key and provider variables stripped, and the batch stops if `apiKeySource` ≠ `none`. Tools `Read,Edit,Write,Grep,Glob,Bash`; no MCP (`--strict-mcp-config`), no subagents, no web. `--permission-mode dontAsk` with allow-rules: `Read`, `Grep`, `Glob`, `Edit(./**)`, `Write(./**)`, `npx vitest run`, `npx tsc`, `git diff`, `git status`, `cd`, `echo`, `ls`, `pwd`, and the relative `hydrate` command. Anything else is denied and recorded as `permission_denials`. The same flags apply to both arms. The CLI's own built-in safe read-only commands (for example `head`) also run |
| Cache weights | Sonnet 5.5 list prices: cache read *r* = 0.05 ($0.10 vs $2.00 per MTok); cache write 1.25× (5-minute) or 2× (1-hour; Claude Code writes 1-hour). Cache-weighted input = uncached + 1.25·w5m + 2·w1h + 0.05·read. Also reported: the CLI's `total_cost_usd`, an estimate at list prices; it is not billed on a subscription |
| Primary metrics | Final-result `total_tokens`, plus cache-weighted input (`runs/turn_metrics.py`, run with `--skeletonised` for all 15 read-set paths on **both** arms) |
| Gate | `c0_cell.py verify` outcome `passed`: acceptance, full suite, typecheck and `git diff --check` all exit 0, ≥1 owned change, no drift |
| Secondary | Hidden root-cause test pass (fixed the real cause vs patched around it); tool turns; hydrate calls; bypass reads |
| Aggregation | Report all 3 pairs. Median per arm over **passing** cells only. Paired pass/fail counts. No averaging across failed cells |
| Claim boundary | Exploratory, n=3, one task, one route. Direction only; no general cost claim |

### Worker smoke test (not a cell; throwaway worktree, no edits)

The first smoke test was **denied** compound commands (`cd packages/server && npx vitest …; echo …`) and `hydrate`: allow-rules can't match an absolute `C:/` path, because `:` is the rule's prefix separator. Two fixes followed: `cd`, `echo`, `ls` and `pwd` were allowed, and `SKELETON.md` now prints a relative `hydrate` path. The second smoke test showed `apiKeySource: none`, **0 denials**, and the test command, `git diff --check` and `hydrate` all ran. The skeleton-arm fixed preamble (system prompt and tools) was about 37.5k tokens in an earlier probe.

### Dry run (tooling evidence, no worker)

`c0-dry` skeleton cell went through prepare → verify (baseline: acceptance 1, suite 1, typecheck 0, hidden 1 → `failed`) → apply the reference fix → verify (all 0, hidden 0, no drift → `passed`) → remove. The owner's EchoesOfAion `node_modules` entry count (288) and clean `git status` were unchanged afterwards. Two defects were found and fixed before freezing:

- `git archive` on a Windows checkout produced CRLF bytes. The build now forces `core.autocrlf=false` and asserts tree equality.
- The lockfile guard compared a CRLF working file with an LF blob. It now compares blob ids.

## C0 results (2026-12-02): **Exploratory, n=3 pairs, all 6 cells passed**

Route as pre-registered. Every cell reported `apiKeySource: none` (subscription login). Order as seeded: p1 raw→skeleton, p2 skeleton→raw, p3 raw→skeleton.

| Pair | Arm | Verify | Hidden root-cause test | Final `total_tokens` | Cache-weighted input | CLI `total_cost_usd` (list-price estimate, not billed) | Output tokens | Tool turns / `num_turns` | Hydrate calls | Full reads of read-set files | Denials |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Raw | passed | pass | 467,341 | 182,301.0 | 0.413 | 4,846 | 6 / 17 | 0 | 8 | 3 |
| 1 | Skeleton | passed | pass | 232,386 | 61,692.1 | 0.165 | 4,189 | 8 / 18 | **0** | 3 | 5 |
| 2 | Raw | passed | pass | 256,542 | 84,905.4 | 0.207 | 3,727 | 6 / 14 | 0 | 4 | 4 |
| 2 | Skeleton | passed | pass | 230,846 | 50,521.1 | 0.131 | 2,950 | 9 / 12 | **0** | 0 | 1 |
| 3 | Raw | passed | pass | 1,266,950 | 262,322.2 | 0.645 | 12,062 | 14 / 34 | 0 | 12 | 5 |
| 3 | Skeleton | passed | pass | 266,416 | 76,269.2 | 0.192 | 3,918 | 10 / 16 | **0** | 3 | 2 |

Paired change, Skeleton vs Raw: total tokens −50.3%, −10.0%, −79.0%; cache-weighted input −66.2%, −40.5%, −70.9%. Skeleton was cheaper in **3/3 pairs** on both primary metrics.

Pre-registered aggregation (median over passing cells; all 6 passed):

| Metric | Raw median | Skeleton median | Change |
|---|---|---|---|
| Final `total_tokens` | 467,341 | 232,386 | −50.3% |
| Cache-weighted input | 182,301.0 | 61,692.1 | −66.2% |
| CLI cost estimate (USD, not billed) | 0.413 | 0.165 | −60.0% |

All six workers made the same root-cause fix: a 3-line change in `supply-resolver.ts` that keeps a legacy state without an economy unchanged. It is equivalent to the reference fix `a2e99bd`, and its hidden regression test passed. No scope drift.

### What actually happened (read before quoting the numbers)

- **The lazy-hydrate path was never used** (0 calls in all three skeleton cells). Skeleton workers used `SKELETON.md` as a **map**: `head` and `grep` on it, then targeted `grep`/`sed -n` on real files, or full `Read`s of 0–3 read-set files. The measured saving therefore comes from *skeleton-as-index plus targeted reads*. It does not show that on-demand body fetching works.
- **Raw workers also did not read all 15 required files.** They read 4–12 in full, and p3 also read 8 files outside the read set. The Raw cost is driven by breadth of exploration; p3 Raw is the outlier, at 1.27M tokens over 34 turns. The skeleton appears to cut that breadth.
- **Tool turns were not lower on the Skeleton arm** (median 9 vs 6). The saving is per-turn context size (smaller tool results, less cache write), not fewer turns.
- **Denials:** 20 in total (Raw 12, Skeleton 8). Nearly all were the worker's *own* final verification commands written with `${PIPESTATUS[0]}`, `$(…)` or `> /tmp/…`, which the allow-rules don't cover. Some workers retried simpler forms. Two skeleton cells (p1, p2) never ran the full suite themselves. Independent verification is unaffected, but denied retries add turns to both arms.
- The `bypass_shell_mentions` metric **undercounts**: workers that `cd` first use relative paths (`turn-resolution/supply-resolver.ts`) that don't match the full read-set path.

### Claim boundary

Exploratory: n=3 pairs, one task, one route (Claude Code 2.1.334, Sonnet 5.5, effort high). Allowed claim: *on this task and route, a skeleton map of the read set kept verified success at 3/3 and lowered run tokens in every pair (median −50% total, −66% cache-weighted input).* It is **not** evidence for lazy hydration, for other tasks or models, or for a general cost saving. The Raw packet's "read every file in full" instruction is part of the treatment contrast.

### Artifacts

`labs/glyph/runs/c0-p{1,2,3}-{raw,skeleton}{.jsonl,.err,.meta.json,-verify.json,-metrics.json}`. The JSONL files are the raw stream-json logs and are never rewritten. Metrics come from `runs/turn_metrics.py` with r=0.05 and cache-write weights 1.25 (5-minute) / 2.0 (1-hour).

## C0b pre-registration (2026-12-02): **FROZEN** at the commit containing this line

Question: in C0 the Raw packet told workers to read all 15 files in full. Does the saving survive when the Raw arm gets the same scope **without** that instruction?

| Item | Value |
|---|---|
| Task, fixture, dependencies, gate, metrics, cache weights, aggregation | **Identical to C0** (above). The fixture was re-checked: commit `e920a4f`, tree `1cb9b50` |
| Arms | **Raw-list**: the 15 read-set paths as a list, "Read what you need", with no skeleton and no read-all instruction. **Skeleton**: as in C0, minus the "same set the Raw arm reads in full" phrase |
| Change to both arms | One added line: run each command exactly as written, one per call, with no `echo $?`, `${PIPESTATUS}`, `$(…)` or redirects. This is meant to stop the C0 denial loops. Because it applies to both arms, C0b numbers are **not** directly comparable with C0 numbers |
| Packets | `packets/C0b-raw-list-echoes.md` (blob `2ba26e2`) and `packets/C0b-skeleton-echoes.md` (blob `a70cb9f`). They differ only in the arm label, required reading and one handoff line |
| Tool blob ids (`9f08916`) | `c0_dispatch.py` `af01438` (adds `--study c0b`; the C0 seed and order are unchanged and tested). All other tools are as in C0: `c0_cell.py` `548f2fa`, `skeleton_harness.py` `155689f`, `skeleton_ts.mjs` `63bbffe`, `runs/turn_metrics.py` `85de9cb`. Raw-list is prepared as a plain worktree (no `SKELETON.md`) |
| Design | n = **3 fresh pairs**; C0 cells are not reused |
| Order | Seed `20261203`, drawn the same way as C0, gives **raw-list-first in all 3 pairs**. This is kept as drawn. Possible order effects (for example, CLI-side cache warm-up) therefore all fall on the same side, which is disclosed as a limitation. Each `claude -p` run is a fresh session with `--no-session-persistence` |
| Route | Identical to C0: Claude Code `2.1.334`, Sonnet 5.5, effort high, the same flags and allow-rules. **Subscription login only**; the batch stops if `apiKeySource` ≠ `none` |
| Artifacts | `runs/c0b-p{1,2,3}-{raw-list,skeleton}{.jsonl,.err,.meta.json,-verify.json,-metrics.json}` |
| Reading | If Skeleton is lower than Raw-list on both primary metrics in ≥2/3 pairs, the map has an effect beyond the reading instruction (exploratory). If the medians are within ±15% or the direction is mixed, the C0 saving is attributed mainly to the read-all instruction. A pass-rate gap is reported first and takes priority |
| Claim boundary | Exploratory, n=3, one task, one route. No general cost claim |

## C0b results (2026-12-02): **Exploratory, n=3 pairs, all 6 cells passed. The C0 saving did not survive the control**

Route as pre-registered. Every cell reported `apiKeySource: none` (subscription login). The order was raw-list first in every pair, as seeded.

| Pair | Arm | Verify | Hidden root-cause test | Final `total_tokens` | Cache-weighted input | CLI `total_cost_usd` (list-price estimate, not billed) | Output tokens | Tool turns / `num_turns` | Hydrate calls | Denials |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Raw-list | passed | pass | 513,893 | 116,379.8 | 0.275 | 4,270 | 12 / 20 | 0 | 2 |
| 1 | Skeleton | passed | pass | 417,360 | 104,648.9 | 0.253 | 4,410 | 12 / 23 | 0 | 0 |
| 2 | Raw-list | passed | pass | 485,423 | 119,255.2 | 0.283 | 4,403 | 11 / 18 | 0 | 2 |
| 2 | Skeleton | passed | pass | 541,261 | 136,196.0 | 0.311 | 3,903 | 10 / 18 | **6** | 3 |
| 3 | Raw-list | passed | pass | 343,311 | 96,676.1 | 0.226 | 3,242 | 9 / 15 | 0 | 0 |
| 3 | Skeleton | passed | pass | 501,916 | 131,103.4 | 0.307 | 4,519 | 10 / 19 | **5** | 3 |

Paired change, Skeleton vs Raw-list: total tokens −18.8%, +11.5%, +46.2%; cache-weighted input −10.1%, +14.2%, +35.6%. Skeleton was lower on both metrics in **1/3 pairs**.

| Metric | Raw-list median | Skeleton median | Change |
|---|---|---|---|
| Final `total_tokens` | 485,423 | 501,916 | +3.4% |
| Cache-weighted input | 116,379.8 | 131,103.4 | +12.7% |
| CLI cost estimate (USD, not billed) | 0.275 | 0.307 | +11.6% |

**Pre-registered reading:** the direction was mixed (1/3), so the C0 saving is attributed **mainly to the Raw packet's read-all instruction, not to the skeleton map**. On this task, a plain list of the in-scope files was as cheap as the skeleton, or cheaper.

All six workers made the same root-cause fix in `supply-resolver.ts` (a 3–4 line diff), and the hidden test passed in every cell. No scope drift.

### What actually happened

- **Raw-list workers read narrowly without any map:** 3–4 in-scope files in full (`turn-pipeline.ts`, `supply-resolver.ts`, `economy.service.ts`, sometimes `diplomacy-resolver.ts`). That is close to what C0 Skeleton workers read.
- **This time hydrate was used**, in p2 and p3 skeleton (6 and 5 calls). Those were the two pairs where Skeleton cost *more*. Hydrated bodies plus reading `SKELETON.md` itself (about 8.7k tokens, resent as context on every later turn) cost more than reading a few whole files. p1 skeleton used no hydrate calls and was the one cheaper cell.
- **Denials fell from 20 (C0) to 10.** All 10 were the worker's final `git diff --check` / `git status`, written as `cd ../.. && git …` or `git -C ../.. …` from `packages/server`. The no-`$(…)`/redirect line worked; the compound-`cd` form is not matched by the allow-rules.
- C0b totals are higher than C0 Skeleton's (about 500k vs 230k), mostly from more turns (15–23 vs 12–18). Because both arms got the new verification line, **C0b and C0 numbers are not compared with each other**, as pre-registered.
- Order limitation: Raw-list always ran first. The arm that ran second (Skeleton) gained no benefit from that.

### Claim boundary

Exploratory: n=3, one task, one route. Allowed claim: *on this task and route, a skeleton map gave no token saving over a plain list of the same files. The C0 −50% came from the comparison arm being told to read everything.* This does not show that skeletons never help. A larger or less familiar read set, where a plain list gives no clue which file matters, remains untested.

### Artifacts

`labs/glyph/runs/c0b-p{1,2,3}-{raw-list,skeleton}{.jsonl,.err,.meta.json,-verify.json,-metrics.json}`, never rewritten. Metrics come from `runs/turn_metrics.py` with the same weights as C0.

## C1 pre-registration (2026-12-02): **FROZEN** at the commit containing this line

Question: C0b found no saving from the skeleton on a 15-file TypeScript read set where file names pointed at the answer. Does a skeleton help on a **larger C# read set**, where the symptom surfaces far from the faulty file?

| Item | Value |
|---|---|
| Source | An internal C# repository (owner-approved for this study; tooling code, not clinical): 41 source files, 7,480 lines, 459 xUnit tests, .NET 10. **Only numbers and hashes are published here.** The source copy, fixture, config, packets and run artifacts all stay in gitignored `fixtures/` |
| Task (synthetic) | Bug injection, because the repository has no small fix commits with regression tests. One-character boundary fault in a helper class (an off-by-one in a lockout threshold). At baseline, exactly 2 of 459 tests fail, both end-to-end approval-lockout tests. Neither names the faulty file. The worker is told the two failing tests and the scope, not the cause |
| Source repo (local) | `fixtures/c1-bus-source`: reference `f4e8e01` (tree equals the original commit's tree) → baseline `31fdc02` (fault) → fix `7c7dbd1` (revert plus hidden test) |
| Fixture | `fixtures/c1-bus`, commit `8f06a4b`, tag `c1-bus-baseline`, tree `6b92ed8`, which equals the source baseline tree (checked by `build-fixture`) |
| Dry run | Baseline verify: acceptance 1, suite 1 (2 failed / 457 passed), build 0, hidden 1 → `failed`. Reference fix: all 0, hidden 0, no drift → `passed`. Worker smoke test: `apiKeySource: none`, 0 denials, `dotnet build` and `hydrate` ran |
| Hidden root-cause test | Four direct unit tests of the helper class (`7c7dbd1`), added only at verify time. A fix made around the helper (for example, changing the threshold passed in by the caller) fails them |
| Read set | All 41 `src/**/*.cs`. In full **93,941** tokens; `SKELETON.md` **37,817** (−59.7%, `o200k_base` proxy). The skeleton is 4.4× C0's |
| Arms | **Raw-list**: the 41 paths as a list, "Read what you need". **Skeleton**: `SKELETON.md` plus `hydrate` (Roslyn; symbols `Type.Member`, overloads `#2`). Same packet text otherwise, including the C0b "run commands exactly as written" line, with all commands run from the worktree root (no `cd`) |
| Private file hashes (sha256, first 16) | `C1-bus.json` `1ec92d38a7211457`; Raw-list packet `b38ff034ab65eac8`; Skeleton packet `e6600eec521152ab` |
| Tool blob ids (`86a4349`) | `c0_dispatch.py` `74db82f`, `c0_cell.py` `09124a1`, `skeleton_harness.py` `a815790`, `skeleton_cs/Program.cs` `55325db`, `skeleton_cs/SkeletonCs.csproj` `cfbf2eb` (Roslyn `Microsoft.CodeAnalysis.CSharp` 5.12.0 pinned), `runs/turn_metrics.py` `85de9cb` |
| Design | n = **3 fresh pairs** |
| Order | Seed `20261204` gives **skeleton-first, raw-list-first, skeleton-first** |
| Route | As C0/C0b: Claude Code `2.1.334`, Sonnet 5.5, effort high, `--max-turns 80`, 45 min per cell, **subscription login only** (the batch stops if `apiKeySource` ≠ `none`). The Bash allow-rules swap `npx vitest`/`npx tsc` for `dotnet test`/`dotnet build`; everything else is the same |
| Gate, metrics, aggregation | As C0: verify `passed`; primary metrics are final `total_tokens` and cache-weighted input (r = 0.05, writes 1.25/2.0); medians over passing cells; all pairs reported |
| Reading | If Skeleton is lower than Raw-list on both primary metrics in ≥2/3 pairs, the map helps on this larger C# set (exploratory). If the medians are within ±15% or the direction is mixed, there is no skeleton effect here either. A pass-rate gap is reported first and takes priority |
| Claim boundary | Exploratory, n=3, one synthetic task, one route |

## C1 results (2026-12-02): **Exploratory, n=3 pairs, all 6 cells passed. The skeleton cost more in every pair**

Route as pre-registered. Every cell reported `apiKeySource: none` (subscription login). The order was as seeded. Run artifacts are kept privately in `fixtures/c1-private/runs/`.

| Pair | Arm | Verify | Hidden root-cause test | Final `total_tokens` | Cache-weighted input | CLI `total_cost_usd` (list-price estimate, not billed) | Output tokens | Tool turns / `num_turns` | Hydrate calls | `Read` calls on read-set files | Denials |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Raw-list | passed | pass | 231,879 | 63,712.5 | 0.149 | 2,197 | 7 / 11 | 0 | 2 | 0 |
| 1 | Skeleton | passed | pass | 286,672 | 74,348.7 | 0.176 | 2,683 | 8 / 16 | 4 | 0 | 0 |
| 2 | Raw-list | passed | pass | 229,555 | 52,507.2 | 0.128 | 2,263 | 7 / 11 | 0 | 2 | 0 |
| 2 | Skeleton | passed | pass | 255,079 | 56,386.3 | 0.134 | 2,075 | 8 / 13 | 1 | 1 | 0 |
| 3 | Raw-list | passed | pass | 174,435 | 51,427.0 | 0.123 | 1,978 | 5 / 10 | 0 | 2 | 0 |
| 3 | Skeleton | passed | pass | 223,977 | 53,892.4 | 0.130 | 2,248 | 7 / 13 | 4 | 0 | 0 |

Paired change, Skeleton vs Raw-list: total tokens +23.6%, +11.1%, +28.4%; cache-weighted input +16.7%, +7.4%, +4.8%. Skeleton was **higher in 3/3 pairs** on both primary metrics.

| Metric | Raw-list median | Skeleton median | Change |
|---|---|---|---|
| Final `total_tokens` | 229,555 | 255,079 | +11.1% |
| Cache-weighted input | 52,507.2 | 56,386.3 | +7.4% |

**Pre-registered reading:** there was no skeleton saving on this larger C# set. The direction was consistently against it.

All six workers fixed the fault in the helper class itself with a one-line change, and the hidden root-cause tests passed in every cell. **0 denials** in all 6 cells: running every command from the worktree root fixed the C0b leftovers.

### What actually happened

- **Workers navigated by searching for the symptom, not by the map.** Every Raw-list worker read the failing test, ran one `Grep` for the symptom word, opened the helper file and a 50–60-line slice of its caller, and fixed it. That is 2 `Read` calls (one whole file) out of 41 files.
- **Skeleton workers did the same search, then added steps.** They read slices of `SKELETON.md` (no worker read the whole 37.8k-token file) and hydrated 1–4 bodies, ending at the same file. The extra turns, each with the context resent, are the extra cost.
- The design hypothesis was that the faulty file is not obvious from the list. It didn't matter: a text search on the symptom found it immediately. A skeleton could only add value where search fails, for example when the symptom vocabulary doesn't appear in the faulty code.
- Runs were much shorter than in C0/C0b (10–16 turns, about 0.13–0.18 USD list-price estimate), so this task was easy for both arms.

### Claim boundary

Exploratory: n=3, one synthetic C# task, one route. Allowed claim: *on this task and route, a C# skeleton map cost 5–28% more than a plain file list, with the same verified fix.* Together with C0b, there is now **no evidence of a skeleton saving** in Claude Code on either language. The working levers remain scoping (C0b) and exact commands (denials 20 → 10 → 0).

## C2 pre-registration (2026-12-02): **FROZEN** at the commit containing this line

Question: C0b and C1 showed that a skeleton offered *up front* costs more than a plain list when text search finds the cause. Does a **conditional** rule pay off on a task where the symptom gives search nothing useful? The rule: "if two searches miss, build the map".

| Item | Value |
|---|---|
| Source | The same internal C# repository as C1 (owner-approved; only numbers and hashes published). Source copy, fixture, config, packets and artifacts in gitignored `fixtures/` |
| Task (synthetic) | One injected fault in a statement builder: two fields written under each other's names. Nothing in the repository's own unit tests catches it. At baseline, 15 of 459 tests fail, all end-to-end on the consent path. The visible symptom is an HTTP `BadRequest` from the consent endpoint, **with no error text in the test output**. The rejection happens in innocent checking code, two files away from the fault |
| Source repo (local) | `fixtures/c2-bus-source`: reference `f4e8e01` (original tree) → baseline `d48b851` → fix `c32c20e` (revert plus hidden test) |
| Fixture | `fixtures/c2-bus`, commit `3b09540`, tag `c2-bus-baseline`, tree `9188d3c` = source baseline tree |
| Dry run | Baseline: acceptance 1, suite 1, build 0, hidden 1 → `failed`. Reference fix: all 0, hidden 0, no drift → `passed`. Smoke test: `apiKeySource: none`, 0 denials, and `skeleton --dir src` plus `hydrate` ran in a plain worktree |
| Hidden root-cause test | 3 direct tests of the statement builder (`c32c20e`): the signed bytes carry each field under its own name, plus a round trip. A workaround in the parser or the checkers fails them |
| Arms | **List**: the 41 paths as a list, "Read what you need" (C1 Raw-list wording, the current fan-out guide practice). **List+fallback**: identical, plus one section: *if two searches for names or messages from the failing test haven't shown the cause, run `skeleton --root . --dir src`, then search or read the parts of `SKELETON.md` you need (not the whole file), and hydrate or open bodies*. Both are plain worktrees with no map pre-built. **Both arms have the same allow-list**, including the generate command |
| Private file hashes (sha256, first 16) | `C2-bus.json` `5f4f4a9755ba9b91`; List packet `77a5ced8b6838540`; List+fallback packet `3d1ea676e226d21d` |
| Tool blob ids (`94cd2bd`) | `c0_dispatch.py` `f4a8529`, `c0_cell.py` `09124a1`, `skeleton_harness.py` `3484824` (adds `--dir`), `skeleton_cs/Program.cs` `55325db`, `runs/turn_metrics.py` `85de9cb` |
| Design / order | n = **3 fresh pairs**. Seed `20261205`: **list-first, fallback-first, list-first** |
| Route | As C1: Claude Code `2.1.334`, Sonnet 5.5, effort high, `--max-turns 80`, 45 min per cell, subscription login only. Allow-rules: `dotnet test`, `dotnet build`, `git diff`/`git status`, `cd`, `echo`, `ls`, `pwd`, `hydrate`, and `skeleton` (generate) |
| Gate, metrics, aggregation | As C0/C1. Also recorded: whether each List+fallback worker built the map, and after how many searches |
| Reading | If List+fallback is lower on both primary metrics in ≥2/3 pairs, the rule helps on grep-resistant faults. If the medians are within ±15% or the direction is mixed, it doesn't. A pass-rate gap is reported first and takes priority. If no fallback worker builds the map, the result says only that the rule costs nothing when unused. It then says **nothing** about the map, and the task was not grep-resistant enough |
| Claim boundary | Exploratory, n=3, one synthetic task, one route |

## C2 results (2026-12-02): **Exploratory, n=3 pairs, all 6 cells passed. No worker built the map**

Route as pre-registered. Every cell reported `apiKeySource: none`. The order was as seeded. Artifacts are private in `fixtures/c2-private/runs/`.

| Pair | Arm | Verify | Hidden root-cause test | Final `total_tokens` | Cache-weighted input | CLI `total_cost_usd` (list-price estimate, not billed) | Output tokens | Tool turns / `num_turns` | Map built | `Read` calls on read-set files | Denials |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | List | passed | pass | 231,732 | 57,323.8 | 0.145 | 3,032 | 9 / 14 | – | 1 | 0 |
| 1 | List+fallback | passed | pass | 373,969 | 89,059.4 | 0.214 | 3,594 | 11 / 19 | **no** | 4 | 0 |
| 2 | List | passed | pass | 246,194 | 45,764.8 | 0.120 | 2,895 | 10 / 14 | – | 1 | 0 |
| 2 | List+fallback | passed | pass | 222,854 | 49,928.8 | 0.125 | 2,554 | 8 / 12 | **no** | 1 | 0 |
| 3 | List | passed | pass | 256,957 | 54,078.8 | 0.139 | 3,068 | 9 / 15 | – | 3 | 0 |
| 3 | List+fallback | passed | pass | 216,320 | 35,808.2 | 0.100 | 2,816 | 10 / 13 | **no** | 1 | 0 |

Paired change, List+fallback vs List: total tokens +61.4%, −9.5%, −15.8%; cache-weighted input +55.4%, +9.1%, −33.8%. Lower on both metrics in **1/3 pairs**. Medians: total 246,194 → 222,854 (−9.5%); cache-weighted 54,078.8 → 49,928.8 (−7.7%).

**Pre-registered reading:** no List+fallback worker built the map (0 generate runs, 0 hydrate calls, no harness artifacts). Per the pre-registration, this result says only that **the rule costs nothing systematic when unused**. The arm differences are run-to-run variance, with p1's +61% coming from extra caller reading, not from the rule. It says **nothing about the map**, and the task was not grep-resistant enough.

All six workers repaired the statement builder itself, and the hidden tests passed in every cell. 0 denials.

### What actually happened

- **Searching never "missed".** With no error text in the output, workers searched for the endpoint (`BadRequest`, then `consent`, then the consent handler), followed the statement type by name, read the builder file, and spotted the swapped fields. That took 3–6 `Grep` calls and 1–4 reads, with every search turning up something to follow. The rule's trigger ("two searches haven't shown the cause") was never met, so following identifiers from the test was enough even without symptom text.
- Making a fault that search can't find is harder than expected. Removing the error text wasn't enough while the call chain is named consistently (endpoint → handler → statement type → builder). A real search failure probably needs a broken *name* trail: dynamic dispatch, configuration or reflection, generated code, or a cross-language or cross-process boundary.

### Claim boundary

Exploratory: n=3, one synthetic task, one route. Allowed claim: *on this task, adding the conditional map rule did not change how workers searched and caused no systematic cost.* It is not evidence that the map helps or hurts when search fails.

## Next

0. **After C2:** across C0b, C1 and C2 (TypeScript and C#), a scoped file list plus exact commands was enough every time. Workers navigate by `Grep` and following identifiers, and no task so far defeated that. The conditional rule is **harmless but unproven**. Keep it out of the fan-out guide until a task where search actually fails shows it helps. Further skeleton work only pays off with such a task (see the C2 notes on broken name trails).

0b. **After C1:** stop the skeleton line in Claude Code. It is beaten by `Grep` plus a scoped list on both tasks so far. Port nothing further. The practical output of Track C is the prompt rules, now in the fan-out guide (`spark.ai.agent-fanout` branch `docs/scoped-file-lists`). Only revisit skeletons for a task where text search can't find the cause.

0a. **After C0b:** the C0 headline (−50%) should be quoted only together with C0b. The practical lever shown is *scope the task to a short file list and don't instruct full reads*. That costs nothing and needs no tooling. C1 (hydrate as the mechanism) looks weak: hydrate use went with higher cost in C0b. A skeleton test is only worth running on a task where the relevant file is not obvious from the list (a bigger read set, or vaguer naming).

1. **C1 (hydrate as the mechanism):** to test lazy hydration itself, make `hydrate` the natural path. Options: put the `hydrate` usage line at the top of the packet, show a hydrate example, or drop the "you may still open files directly" line. Pre-register it as a separate protocol; do not edit C0.
2. ~~**C0b (instruction-matched control)**~~ done (see C0b results): the map had no effect beyond the reading instruction on this task.
3. Denials: the "run commands as written" line halved them (C0b). The rest are `cd ../.. && git diff --check` from a subdirectory; packets could give the root-relative form explicitly.
4. A second task (Inkstead `c94b96e`) before any generalisation. Track A n>1 only under a non-token hypothesis. Track D (observation masking) remains a candidate.
