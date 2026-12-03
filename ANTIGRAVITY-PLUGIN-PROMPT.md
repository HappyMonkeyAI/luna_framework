# Antigravity `luna-workflow` Plugin Setup Prompt

Copy and paste the prompt below into an Antigravity session on any Windows, macOS, or Linux host to build, test, and baseline the global `luna-workflow` plugin.

````markdown
Build and verify a global Antigravity plugin named `luna-workflow` at `~/.gemini/config/plugins/luna-workflow/` that integrates the proven workflow and measurement levers from https://github.com/HappyMonkeyAI/luna_framework (branch `glyph/track-c`: scoped reading, exact root-relative commands, parallel read batching, opt-in owned-path scope guards, and cache-weighted Antigravity transcript auditing across TypeScript, Python, and C#). Do not modify any active project repository or hand-edit `~/.gemini/config/config.json`.

### 1. Preflight
- Check installed plugins via Antigravity's `GetAllPlugins` RPC (always filter output; never print raw unfiltered `SKILL.md` contents) to confirm `luna-workflow` does not collide with an existing plugin.
- Detect the host Python 3 binary (`python3` or `python`) so `hooks.json` uses the command available on this host.

### 2. Plugin files to create under `~/.gemini/config/plugins/luna-workflow/`

1. **`plugin.json`** — use ONLY documented top-level fields (`name`: `"luna-workflow"`, `displayName`: `"Luna Workflow"`, `version`: `"0.1.0"`, `description`, `author`, `repository`, `suggestedPrompts` with 3 starter prompts).
2. **`rules/AGENTS.md`** — plain markdown with **no YAML frontmatter**, strictly <= 8 lines (~120 tokens max to avoid bloating per-turn preamble):
   - Read narrowly: use search/identifiers first and read only the lines or files needed; never full-read every listed file by default.
   - Batch independent read-only tool calls into parallel turns to minimize resent-context turns.
   - Run exact, root-relative verification commands one per call; omit shell exit-code wrappers (`echo $?`, `$LASTEXITCODE`, `${PIPESTATUS}`) and redundant `cd .. &&` chaining.
   - Load `luna-packet` for bounded task packets, subagent/`/swarm` briefs, or `.luna-scope.json` guards; load `luna-measure` for transcript audits and pre/post comparisons.
3. **`README.md`** — concise docs covering bundle contents, toggling via `[Luna Workflow](customization://luna-workflow)`, opt-in `.luna-scope.json`, and CLI examples.
4. **`skills/luna-packet/SKILL.md`** — frontmatter (`name: luna-packet`, third-person `description`), codifying:
   - Bounded packet structure: objective, owned paths & forbidden scope, short candidate read set (*"read what you need; navigate by search/identifiers"* — never *"read all"*), exact root-relative verification commands without wrapper idioms, parallel read batching, routing narrow slices to cheaper models, and independent parent verification.
   - CLI usage for `scripts/scope_init.py` (`init`, `show`, `clear`) to manage local untracked `.luna-scope.json`.
   - Explicit non-defaults: do not use Track A identifier renaming or Track C skeleton maps by default (closed/unproven unless a broken name trail defeats text search).
5. **`skills/luna-measure/SKILL.md`** — frontmatter (`name: luna-measure`, third-person `description`), documenting `scripts/transcript_audit.py` (`audit`, `summary`, `compare`), `data/session-metrics.jsonl`, and Track C reporting rules (report cache-weighted input alongside raw totals, segment by language/model, report medians and sample counts `n`).
6. **`scripts/transcript_audit.py`** (Python stdlib only, strictly read-only on transcripts):
   - Parse Antigravity's `~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl` (`PLANNER_RESPONSE` steps where `input_tokens` = uncached input, `cache_read_tokens` = cached prefix read, `output_tokens` = output).
   - Decode JSON-encoded string values inside `tool_calls[].args` (`json.loads` with fallback).
   - Compute per session: `first_turn_preamble`, `peak_context_tokens`, `cumulative_uncached_input`, `cumulative_cache_read`, `cumulative_output`, `cumulative_total_tokens`, `cache_weighted_input` (`uncached + r * cache_read`, default `r = 0.1`), `by_model` breakdown, `planner_turns`, `tool_turns`, `total_tool_calls`, `avg_tools_per_tool_turn`, `full_file_reads` vs `windowed_reads` vs `repeat_file_reads`, `error_steps`, `hygiene_flags` (exit-code wrappers without trailing `\b` after `?`/`%`, `cd .. &&` chains, `/tmp/` redirects), `languages_touched` & `primary_language` (`typescript`, `python`, `csharp`, `other`), and `luna_skill_used`.
   - Subcommands:
     - `audit --transcript <path> [--cache-read-ratio 0.1] [--out <file>] [--force]` (refuse overwrite unless `--force`)
     - `summary [--brain-dir <dir>] [--recent 30] [--format markdown|json] [--out <file>] [--force]`
     - `compare --split-at <ISO-timestamp> [--brain-dir <dir>] [--metrics-log <path>] [--group-by all|language|model] [--format markdown|json]`
   - **Important**: when either `before` or `after` has `n == 0`, set that side's delta value to `None` (rendered as `—`) and `delta_pct` to `"n/a"` — never `-100.0%`.
7. **`scripts/scope_init.py`** (stdlib only): `init`, `show`, `clear` for local untracked `<root>/.luna-scope.json` (`taskId`, `mode: enforce|ask`, `ownedPaths`, `forbiddenPaths`, `allowedCommandPrefixes`).
8. **`hooks/luna_guard.py`** (`PreToolUse`, stdlib only, **strictly fail-open** to `{"decision": "allow"}` on parse/IO errors):
   - On `run_command`: deny exit-code wrappers (`${PIPESTATUS`, `; echo $?`, `&& echo $?`, `$LASTEXITCODE`, `%ERRORLEVEL%`), and if `.luna-scope.json` exists with `allowedCommandPrefixes`, enforce them.
   - On edit/write tools (`edit_file`, `write_file`, `replace_file_content`, `multi_replace_file_content`, `write_to_file`): if `.luna-scope.json` exists in `cwd` (walking up to `.git`), enforce `forbiddenPaths` and `ownedPaths` using POSIX-normalized `**`-aware glob matching (always allowing `.luna-scope.json` and `artifactDirectoryPath`). If no `.luna-scope.json` exists, allow immediately.
   - Log non-allow decisions to `${PLUGIN_DATA:-<plugin_root>/data}/guard-events.jsonl`.
9. **`hooks/luna_stop_audit.py`** (`Stop`, stdlib only, **strictly fail-open**):
   - Always output `{"decision": "allow"}` (never `"continue"`).
   - When `terminationReason == "NO_TOOL_CALL"`, `fullyIdle` is truthy, and `transcriptPath` exists, parse the transcript via `scripts/transcript_audit.py` and append the metrics JSON line to `${PLUGIN_DATA:-<plugin_root>/data}/session-metrics.jsonl`.
10. **`hooks.json`** at the plugin root:
    - `PreToolUse` uses the **grouped** format (`[{"matcher": "run_command|edit_file|write_file|replace_file_content|multi_replace_file_content|write_to_file", "hooks": [{"type": "command", "command": "<python> hooks/luna_guard.py", "timeout": 10}]}]`).
    - `Stop` uses the **flat** format (`[{"type": "command", "command": "<python> hooks/luna_stop_audit.py", "timeout": 10}]`) — do NOT wrap `Stop` in `matcher`/`hooks`.
11. **`scripts/test_luna_workflow.py`**: unit tests covering `transcript_audit.py` (including empty-bucket `compare` returning `—` / `n/a`), `scope_init.py`, `luna_guard.py` (hygiene denial, `**` globs, `ask` mode, fail-open), and `luna_stop_audit.py`.

### 3. Verify and report
1. Run `unittest` over `scripts/test_*.py` — all tests must pass.
2. Smoke-test `hooks/luna_guard.py` (allow + wrapper deny) and `hooks/luna_stop_audit.py` (allow) via the host shell with a temp `PLUGIN_DATA` dir, confirming exit code 0 and clean single-object JSON stdout.
3. Re-run the filtered `GetAllPlugins` RPC inventory and confirm `luna-workflow` is discovered active with `skills: ["luna-measure", "luna-packet"]`, `rules` containing `AGENTS.md`, and `hooks: true`.
4. Capture the host's initial baseline snapshot to `~/.gemini/config/plugins/luna-workflow/data/baseline-snapshot.json` (`summary --recent 30 --format json --out ...`) and print the markdown summary table plus the exact `compare --split-at "<generated_at>" --group-by all` command.
5. Link the plugin as `[Luna Workflow](customization://luna-workflow)` in your final reply.
````
