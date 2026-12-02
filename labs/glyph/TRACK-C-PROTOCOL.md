# Glyph Track C — Skeleton + Lazy Hydrate Protocol (draft, not registered)

## Purpose

Test whether giving a coding worker a **signature skeleton** of the source, and fetching function bodies only on demand, lowers total run tokens. Success must still be verified independently, under the same controls as Track A.

Status: **Draft**. No dispatch until the readiness gate below is frozen and the design is pre-registered in `RESULTS.md`.

## Why Track C now

Track A's token hypothesis is falsified at harness level. See `RESULTS.md`, *Track A token audit*: Glyph IDs cost more tokens than English names, and source text is a small part of agent spend. A harness-side measurement of the same corpus shows a skeleton view at **−78%** of the source tokens (`runs/token_share.py`). On real TypeScript (23 non-test files in an unrelated local project) the same view is **−46.8%**, because types and interfaces stay. Both are upper bounds on read savings, not run-level results. Prior art: Agentless reports that its skeleton localised bugs at least as well as full files, at about 1/7 of the cost. See `TOKEN-LEVERS.md`. Run-level cost also depends on turn count and on how often the worker hydrates or bypasses the skeleton.

## Hypothesis (C0)

On a read-heavy, multi-file task, a worker given skeletons plus a hydrate command will keep the independently verified success rate of a Raw worker given full files, at lower cumulative run tokens.

Falsifiers:

- verified failure on the Skeleton arm where Raw passes (same packet, model and order rules);
- cumulative tokens not lower, because extra hydrate turns or full-file bypass reads cancel the saving;
- the worker edits from a stale skeleton and the edit lands wrong.

## Key difference from Track A

The skeleton is a **read view only**. The worker edits the real human-named files after hydrating what it needs. There is no codec, no legend and no decode step, so the verification friction seen in G-A0 cannot arise.

## Arms

| Arm | Worker is told to read | Edits |
|---|---|---|
| **Raw** | Full source files listed in the packet | Human source, directly |
| **Skeleton** | `SKELETON.md`: signatures, types, docstrings and `...` bodies for the same files, plus the hydrate command | Human source, directly, after hydrating |

Harness: `labs/glyph/skeleton_harness.py`, which uses the TypeScript compiler API through `skeleton_ts.mjs`, pinned `typescript` 5.9.3:

```text
python labs/glyph/skeleton_harness.py skeleton --root <worktree> --path <file> [--path ...]   # writes SKELETON.md + .skeleton/manifest.json
python labs/glyph/skeleton_harness.py hydrate  --root <worktree> --path <file> --symbol <name|Class.member>
python labs/glyph/skeleton_harness.py status   --root <worktree>   # which skeletonised files changed
python labs/glyph/skeleton_harness.py reset    --root <worktree>   # remove artifacts only
```

Bodies of 4 or more lines are elided as `{ /* Lstart-end */ }`. `hydrate` prints the symbol's *current* source, with line numbers and JSDoc. The worker's normal file-read tool stays available. A full read of a skeletonised file is **not forbidden**: it is recorded as a *bypass* and counted.

## Fixture requirement

B1 is not suitable. Its owned file is about 300 characters and all required reading is about 6 KB, so a skeleton cannot move run cost against the roughly 15k-token fixed preamble per turn. Choose a task where:

1. required reading is at least about 20k source tokens over several files;
2. the fix touches one or two functions whose location is not obvious from the packet;
3. acceptance tests are deterministic, with one or two owned paths.

Candidate: a B4-class task from the Luna routing fixture (`b4r-*`, `b4a*`). Record the exact task, fixture commit and required-reading token count before registering.

## Controls (inherit Track A / Luna)

1. Common fixture commit for both arms; isolated worktrees with identical starting bytes.
2. Identical objective, owned paths, acceptance and verification commands. Only the *Required reading* section and the hydrate note differ.
3. Same model route both arms, explicitly captured.
4. Independent verification by the operator: tests, typecheck, owned-path diff and `git diff --check`.
5. `SKELETON.md` is generated deterministically from the baseline commit and is identical across cells.
6. Harness artifacts (`SKELETON.md`, the harness copy) are untracked, and removed and byte-checked on reset.

## Metrics

| Metric | Definition | Role |
|---|---|---|
| Outcome | Passed / failed / blocked / incomplete (independent) | Gate |
| Run tokens | Final `type: "result"` `usage.total_tokens` (G-A0 extractor rule) | **Primary** |
| Uncached input | `input_tokens − cache_read_input_tokens` from the same envelope | Secondary |
| Cache-weighted input | uncached input + *r* × `cache_read_input_tokens`, with *r* = the provider's cache-read price ratio, recorded before dispatch | **Co-primary** (closest to cost) |
| Output tokens | Final result `usage.output_tokens` | Secondary |
| Turns | Count of assistant envelopes with tool calls | Explanatory |
| Hydrate calls | Count of hydrate invocations | Explanatory |
| Bypass reads | Full reads of skeletonised files | Explanatory; a high rate means the view isn't trusted |
| Scope drift | Unowned path changes | Gate |

Aggregation rule, fixed before dispatch: report each pair; report the median per-arm run tokens over **passing** cells only, plus paired pass/fail counts. Do not average across a failed cell.

## Readiness gate (before any dispatch)

1. ~~`skeleton_harness.py` committed with red-first tests~~: **done**. `test_skeleton_harness.py` has 23 tests covering deterministic bytes, CRLF and non-BMP line numbers, failing closed on syntax errors, hydrate after edit, overloads, path safety, and reset removing only the artifacts. Record the commit and the `skeleton_harness.py` / `skeleton_ts.mjs` SHA-256s when freezing.
5. Packet-level levers held constant across arms: the same exact verification commands (including `typecheck`) and the same tool-batching guidance. See `TOKEN-LEVERS.md`.
2. Fixture commit, task packet pair, model route, n and a randomisation seed for arm order recorded in `RESULTS.md`.
3. ~~Run-metrics extractor~~: **done**. `runs/turn_metrics.py` (`test_turn_metrics.py`, 11 tests) emits tool turns, calls, hydrate calls, bypass reads and shell mentions, plus uncached and cache-weighted input, as a sidecar that is never overwritten. Pass every skeletonised path with `--skeletonised` on **both** arms, so Raw's full reads are counted the same way.
4. Required-reading token counts (Raw vs `SKELETON.md`) measured with `runs/token_share.py`'s tokenizer and recorded as harness-side context.

## Claim boundary

Exploratory at n=1. With n>1 and the pre-registered aggregation rule, the only allowed claim is: for this task class, model route and harness, verified success held or changed, and run tokens moved in a recorded direction. Make no general cost claim and no model ranking. Do not reopen Luna B4 claims.
