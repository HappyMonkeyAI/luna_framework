# C0b Skeleton — EchoesOfAion turn-pipeline treaty lifecycle regression

## Protocol

- Glyph lab Track C, evaluation C0b (instruction-matched control; `labs/glyph/TRACK-C-PROTOCOL.md`)
- Arm: Skeleton
- Route: as pre-registered in `labs/glyph/RESULTS.md` (same on both arms)
- Baseline: `c0-echoes-baseline` → `e920a4ff05e6e14c12a75555173619f67919eb42`

## Objective

One server test fails: `Turn pipeline treaty lifecycle > persists proposal and lifecycle actions through the returned next-turn state` in `packages/server/tests/turn-resolution/turn-pipeline.test.ts`. Find the root cause in server source and fix it so the test passes and the rest of the server suite still passes. Don't change the test.

## Owned paths

- Any non-test file under `packages/server/src/`

## Required reading

- `packages/server/tests/turn-resolution/turn-pipeline.test.ts`
- `SKELETON.md` at the worktree root: signatures, types and JSDoc for the 14 files under `packages/server/src/turn-resolution/` plus `packages/server/src/services/economy.service.ts` (15 in all). Long bodies are elided as `{ /* Lstart-end */ }`.
- To read a body, run the `hydrate` command shown at the top of `SKELETON.md` (symbols are `name` or `Class.member`). Hydrate only what you need. You may still open files directly.

## Forbidden scope

Do not modify tests, package or lock files, documentation, `SKELETON.md` or `.skeleton/`, or any path outside the owned paths. Do not add dependencies. Do not commit, push, reset, stash, clean or delete.

## Acceptance criteria

1. The failing treaty lifecycle test passes.
2. The full server suite passes, with no new failures.
3. The server typecheck passes.
4. Only owned paths change.

## Verification (exact; run from `packages/server`, and nothing broader)

- `npx vitest run tests/turn-resolution/turn-pipeline.test.ts`
- `npx vitest run`
- `npx tsc --noEmit -p tsconfig.json`
- `git diff --check` (from the worktree root)

Run each command exactly as written, one per call. The tool reports the exit code, so don't add `echo $?`, `${PIPESTATUS}`, `$(…)` or redirects to files: those forms are blocked.

Batch independent reads and commands into one turn where you can.

## Handoff

Record model/provider, session ID, attempts, repairs, changed paths, scope drift, each verification command with its exit code, initial failures, the root cause in one sentence, and remaining blockers.
Also record which symbols you hydrated and any file you opened in full, with the reason.
