# Glyph Codec Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Make Glyph codec v0 conservative and fail-closed so the n>1 Track A experiment cannot silently corrupt unsupported TypeScript.

**Architecture:** Keep a standard-library-only Python codec. Validate one file against a narrow function/parameter/local/return subset before writing anything; assign Glyphs by source offset; rename only binding references while preserving property names. Harden the W1 map lifecycle with schema/path validation, atomic writes, exact reset, and post-decode unknown-Glyph rejection.

**Tech Stack:** Python 3.12 standard library; existing `unittest` suites; TypeScript/Vitest fixture only for acceptance verification.

**Spec:** `EVALUATION-PROTOCOL.md` and the conservative-subset decision approved in chat on 2026-11-28.

## Global Constraints

- Standard library only; do not add Python or Node dependencies.
- Encode exactly one source file per operation; multi-file/cross-module renaming remains deferred.
- Fail closed with `CodecError` before any source/map/legend write when input is unsupported.
- Human-readable source remains the source of truth; W1 decode must preserve intentional worker edits.
- Do not commit unless the user explicitly requests it.
- Every production behavior change starts with a failing regression test.

---

### Task 1: Freeze the conservative contract and regression suite

**Files:**
- Modify: `test_codec.py`
- Modify: `EVALUATION-PROTOCOL.md`

**Interfaces:**
- Consumes: existing `encode_text`, `encode_paths`, `LegendEntry`, `CodecError`.
- Produces: executable contract for source-order serials, property preservation, rejected syntax, reserved Glyphs, shadowing, and no-write-on-reject.

- [x] **Step 1: Add source-order regression**

```python
def test_serials_follow_source_order(self) -> None:
    src = "export function f(value: string): string { const label = value; return label; }\n"
    _encoded, legend = encode_text(src, path="a.ts")
    self.assertEqual([e.human for e in legend], ["f", "value", "label"])
```

- [x] **Step 2: Add property-name regression**

```python
def test_property_names_are_not_renamed(self) -> None:
    src = "export function f(value: string): string { const trim = value; return value.trim; }\n"
    encoded, _legend = encode_text(src, path="a.ts")
    self.assertIn(".trim;", encoded)
    self.assertNotIn(".g", encoded)
```

- [x] **Step 3: Add rejected-syntax regressions**

```python
def test_rejects_unsupported_constructs(self) -> None:
    cases = {
        "template": 'export function f(name: string): string { return `hi ${name}`; }\n',
        "regex": 'export function f(value: string): boolean { return /value/.test(value); }\n',
        "import": 'import { readFile } from "node:fs";\nexport function f(): void { readFile("x"); }\n',
        "shadow": 'export function f(value: string): string { const value = "x"; return value; }\n',
        "glyph": 'export function g7a(): string { return "x"; }\n',
    }
    for label, src in cases.items():
        with self.subTest(label=label), self.assertRaises(CodecError):
            encode_text(src, path="a.ts")
```

- [x] **Step 4: Add no-write-on-reject regression**

```python
def test_rejected_source_is_not_modified(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        target = root / "a.ts"
        source = 'export function f(name: string): string { return `hi ${name}`; }\n'
        target.write_text(source, encoding="utf-8")
        with self.assertRaises(CodecError):
            encode_paths(root, ["a.ts"])
        self.assertEqual(target.read_text(encoding="utf-8"), source)
        self.assertFalse((root / "LEGEND.md").exists())
        self.assertFalse((root / ".glyph" / "map.json").exists())
```

- [x] **Step 5: Run tests and verify expected red**

Run: `python test_codec.py`
Expected: new regressions fail because current codec misorders serials, renames property names, accepts unsupported syntax, and writes before rejecting.

- [x] **Step 6: Document the exact subset**

Add a `Conservative v0 subset` section to `EVALUATION-PROTOCOL.md`: one exported or local function declaration; simple named parameters; optional primitive annotations; simple `const`/`let`/`var` locals; `return` expressions using literals, identifiers, calls, indexing, property access, unary operators, and binary operators. Reject imports, classes, types/interfaces, nested blocks/object literals, templates, regex/division, arrow functions, control flow, destructuring, defaults/rest parameters, shadowing, and source identifiers matching `^g[0-9]`.

### Task 2: Implement fail-closed codec v0

**Files:**
- Modify: `codec.py`
- Test: `test_codec.py`

**Interfaces:**
- Consumes: Task 1 regressions.
- Produces: `encode_text(source, *, path, start_serial=0) -> tuple[str, list[LegendEntry]]`; `decode_text(encoded, legend) -> str`; strict single-file `encode_paths`.

- [x] **Step 1: Replace token scanning with validated tokens**

Implement a tokenizer that preserves comments/strings, recognizes identifiers/numbers/multi-character operators, and raises `CodecError` for backticks or any non-comment `/`. This deliberately rejects templates, regex literals, and division.

- [x] **Step 2: Parse the narrow function grammar**

Parse optional `export`, `function`, name, simple parameter list, optional primitive return type, one body brace pair, semicolon-terminated local declarations, and `return` expressions. Reject trailing tokens, nested braces, unsupported keywords, and malformed expressions.

- [x] **Step 3: Collect declarations by offset**

Return function, parameter, and local declarations in lexical source order. Reject duplicate human names and Glyph-like source identifiers before assigning serials.

- [x] **Step 4: Rename bindings but not properties**

Apply the human→Glyph map only to identifier tokens whose preceding significant token is not `.` or `?.`. Keep comments, strings, keywords, builtins, type annotations, and property names unchanged.

- [x] **Step 5: Validate decode input and preserve edits**

Tokenize and grammar-check encoded worker source before applying Glyph→human mapping. Unknown Glyphs are rejected by the harness in Task 3.

- [x] **Step 6: Run codec tests**

Run: `python test_codec.py`
Expected: all original and new tests pass.

### Task 3: Harden W1 map and filesystem lifecycle

**Files:**
- Modify: `codec.py`
- Modify: `test_w1_harness.py`

**Interfaces:**
- Consumes: strict codec from Task 2.
- Produces: validated `.glyph/map.json` profile `single-file-function-v1`; safe `encode_paths`, `decode_paths_from_edits`, and `decode_paths`.

- [x] **Step 1: Add harness failure regressions**

```python
def test_decode_rejects_unknown_glyph(self) -> None:
    # Encode SAMPLE, append a call to g7z, assert CodecError and unchanged file.

def test_reset_removes_harness_artifacts(self) -> None:
    # Encode, reset, assert exact original and absent LEGEND.md/.glyph/map.json.

def test_encode_rejects_unsafe_path(self) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        with self.assertRaises(CodecError):
            encode_paths(Path(tmp), ["../outside.ts"])
```

Add corrupt-map and wrong-version cases using real JSON files.

- [x] **Step 2: Verify red**

Run: `python test_w1_harness.py`
Expected: unknown Glyph, reset cleanup, unsafe path, corrupt map, and version tests fail against current behavior.

- [x] **Step 3: Validate map and paths**

Require exact codec version/profile, one safe relative path, valid unique entries, and matching originals. Resolve every path and require it to remain under the resolved worktree root.

- [x] **Step 4: Preflight and write atomically**

Build all encoded/map/legend content before filesystem mutation. Write temporary siblings and replace them; restore prior content if a later replacement fails.

- [x] **Step 5: Reject unknown Glyphs after decode**

After mapping known Glyphs, scan decoded identifiers for `^g[0-9][A-Za-z0-9_$]*$`; raise before writing if any remain.

- [x] **Step 6: Make reset exact and owned**

Restore original source atomically, remove `LEGEND.md` and `.glyph/map.json`, and remove `.glyph` only when empty.

- [x] **Step 7: Run both suites**

Run: `python test_codec.py && python test_w1_harness.py`
Expected: all tests pass.

### Task 4: Verify B1 and freeze n>1 readiness

**Files:**
- Modify: `EVALUATION-PROTOCOL.md`
- Modify: `RESULTS.md`
- Verify: `fixtures/routing-benchmark-ts`

- [x] **Step 1: Run local suites**

Run: `python test_codec.py && python test_w1_harness.py`
Expected: all tests pass.

- [x] **Step 2: Run baseline fixture checks**

Run from fixture root: `pnpm run typecheck` and `pnpm run test:b1`.
Expected: typecheck passes; B1 test fails because baseline lacks `.toLowerCase()`.

- [x] **Step 3: Run W1 dry run in a temporary fixture copy**

Encode `src/domain/email.ts`, apply `.trim().toLowerCase()` in Glyph form, decode, run focused test/typecheck, then reset and assert exact original plus artifact cleanup.

- [x] **Step 4: Check scope and diff hygiene**

Run: `git diff --check` and `git status --short`.
Expected: no whitespace errors; no fixture source modification; only intended lab files are dirty.

- [x] **Step 5: Record readiness evidence**

Update protocol/results with codec profile, exact commands, test counts, baseline expected failure, dry-run success, and randomized n>1 capture requirements. Do not claim token/cost/success improvement.

### Task 5: Ralph review loop

**Files:**
- Review: all Task 1–4 changes.
- Modify: whichever shipped file the review identifies.

- [x] **Step 1: Review the complete diff against the protocol**

Check unsupported-syntax rejection, source-order determinism, property preservation, map/path safety, reset cleanup, and evidence honesty.

- [x] **Step 2: Persist a new prioritized task list**

Use Taskflow to add only concrete gaps found by review; do not invent work when no blocker remains.

- [x] **Step 3: Implement highest-priority gap test-first**

Write failing regression, verify red, implement minimal fix, verify green.

- [x] **Step 4: Repeat review**

Stop only when a fresh review finds no unresolved correctness or experiment-readiness blocker and every gate remains green.
