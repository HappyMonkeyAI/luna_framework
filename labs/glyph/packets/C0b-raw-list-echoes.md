# C0b Raw-list — EchoesOfAion turn-pipeline treaty lifecycle regression

## Protocol

- Glyph lab Track C, evaluation C0b (instruction-matched control; `labs/glyph/TRACK-C-PROTOCOL.md`)
- Arm: Raw-list
- Route: as pre-registered in `labs/glyph/RESULTS.md` (same on both arms)
- Baseline: `c0-echoes-baseline` → `e920a4ff05e6e14c12a75555173619f67919eb42`

## Objective

One server test fails: `Turn pipeline treaty lifecycle > persists proposal and lifecycle actions through the returned next-turn state` in `packages/server/tests/turn-resolution/turn-pipeline.test.ts`. Find the root cause in server source and fix it so the test passes and the rest of the server suite still passes. Don't change the test.

## Owned paths

- Any non-test file under `packages/server/src/`

## Required reading

- `packages/server/tests/turn-resolution/turn-pipeline.test.ts`
- The code in scope is these 15 files. Read what you need:
  - `packages/server/src/turn-resolution/coalition-resolver.ts`
  - `packages/server/src/turn-resolution/combat-resolver.ts`
  - `packages/server/src/turn-resolution/contact-resolver.ts`
  - `packages/server/src/turn-resolution/diplomacy-resolver.ts`
  - `packages/server/src/turn-resolution/fleet-command-resolver.ts`
  - `packages/server/src/turn-resolution/fleet-formation-resolver.ts`
  - `packages/server/src/turn-resolution/fleet-standing-orders.ts`
  - `packages/server/src/turn-resolution/growth-resolver.ts`
  - `packages/server/src/turn-resolution/movement-resolver.ts`
  - `packages/server/src/turn-resolution/order-validator.ts`
  - `packages/server/src/turn-resolution/supply-resolver.ts`
  - `packages/server/src/turn-resolution/troop-cargo.service.ts`
  - `packages/server/src/turn-resolution/turn-pipeline.ts`
  - `packages/server/src/turn-resolution/war-resolver.ts`
  - `packages/server/src/services/economy.service.ts`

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
Also record which files you opened in full, with the reason.
