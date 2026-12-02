# Track C task candidates (2026-12-02)

Method: real past fix commits, SWE-bench style. A commit qualifies if it changed 1–2 non-test source files by 2–40 lines together with a test file, and its message starts with fix, bug, correct or repair. Each task's baseline is the fix's **parent** commit with the fix commit's **test files** overlaid. The task is to make that test pass. The commit's own source change is the reference fix, which is never shown to the worker.

The read set is the non-test `.ts`/`.tsx` files in the fixed file's directory at the parent commit. Token counts use the `o200k_base` proxy. Skeletons come from `skeleton_harness.py` with the default of 4 body lines.

Validation ran in scratch copies made with `git archive`, with `node_modules` junctioned in. Nothing was written to the source repos.

## Validated

| Rank | Repo @ fix | Read set | Full → skeleton | Reference fix | Baseline test | With reference fix | Typecheck |
|---|---|---|---|---|---|---|---|
| **1** | EchoesOfAion @ `a2e99bd` (economy: leave legacy state untouched when no supply convoys exist) | `packages/server/src/turn-resolution/`, 14 files | 37,709 → 7,187 (**−81%**) | 11 lines, 1 file | `npx vitest run tests/turn-resolution/supply-resolver.test.ts` (from `packages/server`): **1 failed / 3 passed** | **4/4 pass** | `tsc --noEmit -p packages/server` pass |
| **2** | Inkstead @ `c94b96e` (trade: price the sword above the metal it is forged from) | `src/sim/`, 47 files | 78,525 → 32,950 (**−58%**) | 16 lines, 1 file | `npx vitest run tests/metal-trade.test.ts`: **1 failed / 3 passed** | **4/4 pass** | `tsc -b` pass |

- **Candidate 1** matches the protocol's target size (at least about 20k tokens of reading over several files). It is a public repo, and its maturity was already chosen for the Luna operational pilot. Track C claims stay separate from that pilot.
- **Candidate 2** is a large-read condition, about 2× the size of candidate 1. Listing all 47 files as required reading may be unrealistic. Consider narrowing the read set to the trade/economy files plus their imports, and record the rule before registering.

## Rejected

| Repo @ fix | Reason |
|---|---|
| MRPGRealms @ `3797c59` | The test passes at baseline, so it doesn't detect the bug |
| agent-factory-mcp | Third-party upstream project, not the owner's code |
| DirtBikeVR | One commit; no history to mine |
| `spark.*` repos | Work code; excluded from a lab that publishes to GitHub |

## Not yet validated (more candidates if n>1 needs more tasks)

Inkstead `3d922b8`, `8182830`, `962fae3`, `f2399d9`; EchoesOfAion `640f0ca`, `645036a`; ZeroGTerm `7914f34` (`src/main/`, 11 files, 25.4k → 14.0k).

## Fixture build (once a candidate is chosen)

1. Under `fixtures/` (gitignored, so fixture code never reaches this repo), create a fresh git repo from `git archive <fix>^` plus the overlaid test files. Commit that as the baseline and tag it `c0-<repo>-baseline`.
2. Record the baseline commit, read-set rule, test command, typecheck command and reference fix SHA in `RESULTS.md` as the pre-registration.
3. Make isolated Raw and Skeleton worktrees from the baseline tag. On the Skeleton worktree only, run `skeleton_harness.py skeleton --path …` for every read-set file.
