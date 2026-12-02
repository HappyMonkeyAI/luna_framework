# Token levers for coding agents: landscape and lab candidates

This is a desk-research snapshot from 2026-12-02. It is **not lab evidence**. Each figure is the source's own claim, on its own benchmark and model. Items marked *[abstract/snippet]* were not checked against the full text. Use this file to choose experiments, not to make claims.

## What our own data says (lab evidence)

- Identifier spelling is not a lever. Opaque IDs cost more tokens than English names (`RESULTS.md`, Track A token audit).
- G-A0 run cost is driven by **turns × resent context**. About 15k tokens of fixed preamble is resent every turn, and extra verification turns cost more than any change of encoding.
- Skeleton views (`skeleton_harness.py`) cut tokens by −78% on lab Python and −47% on a 23-file TypeScript project. These are harness-side read-view numbers, not run results.

## Ranked levers

| # | Lever | Mechanism | Reported result | Source | Lab fit |
|---|---|---|---|---|---|
| 1 | **Observation masking** | Replace tool outputs older than the last M turns with a placeholder. Keep the actions and reasoning. | SWE-agent on SWE-bench Verified: −50.9 to −57.1% cost on 4 of 5 model setups, with solve rate within about ±2 points. LLM summarisation was no better and made runs about 15% longer. | arXiv 2508.21433; github.com/JetBrains-Research/the-complexity-trap | Needs scaffold control (our own loop, or a CLI hook). Our tasks are short, so expect a smaller gain. Track D candidate |
| 2 | **Skeleton → localise → read** | Show the declarations-only file view first, then fetch code on demand. | Agentless: the skeleton contained the true location in 58.3% of cases against 53.7% for the full file, at about 1/7 of the cost. | arXiv 2407.01489 (Table 2) | **Track C**: harness built and tested |
| 3 | **Windowed viewer + lint gate on edit** | 100-line file window, not the whole file. Edits that fail lint are rejected before they land. | SWE-agent ACI ablations: 100-line window 18.0% against full file 12.7%. With lint gate 18.0% against 15.0% without. Collapsing old history 18.0% against full history 15.0%. | arXiv 2405.15793 | Packet change: give an exact `tsc` or test command so a failed edit is caught in one turn |
| 4 | **Stable cached preamble** | Keep tools and system prompt byte-stable so the prefix stays cached. | Cache reads cost about 0.1× input (Anthropic docs). Changing a tool definition invalidates the cache. | Anthropic prompt-caching docs | Metric change: report **cache-weighted** input, not raw totals |
| 5 | **Deferred tool loading** | Keep tool definitions out of context until a search finds them. | More than 85% less tool-definition context. Not worth it below about 10 tools or about 10k tokens of definitions. | anthropic.com/engineering/advanced-tool-use | First measure how much of our about 15k preamble is tool definitions |
| 6 | **Goal-guided read pruning** | A small model keeps only the read lines relevant to the stated goal. | 23–54% fewer tokens on SWE-bench Verified, with no drop in solve rate *[abstract]*. | arXiv 2601.16746; github.com/Ayanami1314/swe-pruner | Heavier: needs a local model. Try after Track C |
| 7 | **Batching and exact commands** | Parallel tool calls, and one exact verification command. | Fewer rounds and fewer tokens *[snippets]*. Not measured rigorously. | arXiv 2602.11964, 2607.23722 | Cheap packet-level control. Hold it constant across arms |
| 8 | **Edit format** | Search/replace or unified diff instead of whole-file rewrites. | Aider (2024): unified diff 61% against 20% on a laziness benchmark. | aider.chat/docs/unified-diffs.html | Low: output is a small share of cost |
| 9 | **Prompt compression (LLMLingua-style)** | Drop low-information tokens. | Code tasks hold up to a compression ratio of about 0.6, then fall sharply *[snippet; single-author preprint]*. | arXiv 2602.15843 | Avoid: it breaks exact strings that edits must match |
| 10 | **Repo map** | tree-sitter definitions, ranked with PageRank and fitted to a token budget. | No published ablation found. | aider `repomap.py`; Serena `get_symbols_overview` / `find_symbol` (LSP skeleton + hydrate) | Only for multi-file tasks. Overlaps Track C |

Supporting evidence for closing Track A: removing or obfuscating identifiers degrades LLM code comprehension (arXiv 2510.03178, 2504.10557 *[abstract/snippet]*; 2307.12488, mostly pre-LLM models).

## Measurement notes for every future protocol

- **Report cache-weighted input as well as raw totals.** Raw `total_tokens` counts cached rereads at full weight. Record the provider's cache-read price ratio before dispatch.
- **Use n > 1.** Token use varies widely between runs of the same task (arXiv 2604.22750 *[abstract]*). Single pairs only show direction.
- **Hold packet-level levers constant across arms** (exact commands, batching instruction). Otherwise they confound the lever under test.

## Suggested lab order

1. **Track C**: skeleton + hydrate on a read-heavy task, per `TRACK-C-PROTOCOL.md`.
2. **Track D**: observation masking. It needs a loop we control. Register it only once Track C has n>1.
3. Preamble audit: measure how much of the about 15k preamble is tool definitions. Then decide on deferred tool loading.
