# C0 packet template (Track C: Raw vs Skeleton)

Fill every `<…>` once, before pre-registration. Then copy it into two packets: `C0-raw-<task>.md` and `C0-skeleton-<task>.md`. The arms may differ **only** in the blocks marked `[RAW]` / `[SKELETON]`. Everything else must be byte-identical across the two packets, which you can check with `diff`.

---

# C0 <Raw|Skeleton> — <task id>: <one-line objective>

## Protocol

- Glyph lab Track C, evaluation C0 (`labs/glyph/TRACK-C-PROTOCOL.md`)
- Arm: <Raw|Skeleton>
- Route: <provider>:<model> (same on both arms)
- Baseline: <fixture tag> → <commit>

## Objective

<Behavioural objective, phrased without naming the function to edit. Locating the change is part of the task.>

## Owned paths

- <path>

## Required reading

[RAW]
- <every source file in the read set, listed in full>
- <tests file>

[SKELETON]
- `SKELETON.md` (signatures, types and JSDoc for every source file in the read set; long bodies are elided as `{ /* Lstart-end */ }`)
- <tests file>
- To read a body, run: `python <abs path>/labs/glyph/skeleton_harness.py hydrate --root . --path <file> --symbol <name|Class.member>`. Hydrate only what you need. You may still open files directly.

## Forbidden scope

Do not modify tests, package files, documentation, unowned paths, `SKELETON.md` or `.skeleton/`. Do not add dependencies. Do not commit, push, reset, stash, clean or delete.

## Acceptance criteria

1. <deterministic behavioural check>
2. `<focused test command>` passes.
3. `<typecheck command>` passes.
4. Only owned paths change.

## Verification (exact; run these and nothing broader)

- `<focused test command>`
- `<typecheck command>`
- `git diff --check`

Batch independent reads and commands into one turn where you can.

## Handoff

Record model/provider, session ID, attempts, repairs, changed paths, scope drift, each verification command with its exit code, initial failures and remaining blockers.
[SKELETON] Also record which symbols you hydrated and any file you opened in full, with the reason.
