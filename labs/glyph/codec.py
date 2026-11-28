#!/usr/bin/env python3
"""Glyph codec v0 — conservative typed short-identifier rename and W1 round-trip."""
from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

CODEC_VERSION = 0
CODEC_PROFILE = "single-file-function-v1"

KEYWORDS = frozenset(
    {
        "abstract", "any", "as", "asserts", "async", "await", "boolean", "break",
        "case", "catch", "class", "const", "constructor", "continue", "debugger",
        "declare", "default", "delete", "do", "else", "enum", "export", "extends",
        "false", "finally", "for", "from", "function", "get", "if", "implements",
        "import", "in", "infer", "instanceof", "interface", "is", "keyof", "let",
        "module", "namespace", "never", "new", "null", "number", "object", "of",
        "package", "private", "protected", "public", "readonly", "require",
        "return", "set", "static", "string", "super", "switch", "symbol", "this",
        "throw", "true", "try", "type", "typeof", "undefined", "unique",
        "unknown", "var", "void", "while", "with", "yield",
    }
)

BUILTINS = frozenset(
    {
        "Array", "Boolean", "Date", "Error", "JSON", "Map", "Math", "Number",
        "Object", "Promise", "Proxy", "Reflect", "RegExp", "Set", "String",
        "Symbol", "WeakMap", "WeakSet", "console", "parseInt", "parseFloat",
        "isNaN", "isFinite", "encodeURIComponent", "decodeURIComponent",
        "undefined", "NaN", "Infinity", "globalThis", "process", "Buffer",
        "module", "exports", "require", "describe", "it", "test", "expect",
        "beforeEach", "afterEach", "beforeAll", "afterAll", "vi", "vitest",
    }
)

TYPE_NAMES = frozenset(
    {"string", "number", "boolean", "void", "null", "undefined", "never", "unknown", "any", "object"}
)
LITERALS = frozenset({"true", "false", "null", "undefined"})
RESERVED_GLYPH = re.compile(r"g[0-9][A-Za-z0-9_$]*")
GLYPH = re.compile(r"g[0-9][a-z]+")
IDENT = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
NUMBER = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
MULTI_SYMBOLS = (
    "===", "!==", ">>>", "**=", "&&=", "||=", "??=", "...", "=>", "==", "!=",
    "<=", ">=", "&&", "||", "??", "?.", "++", "--", "+=", "-=", "*=", "%=",
    "&=", "|=", "^=", "<<", ">>", "**",
)

KIND_TO_TYPE = {
    "nullish": "0",
    "int": "1",
    "string": "2",
    "float": "3",
    "boolean": "4",
    "object": "5",
    "array": "6",
    "function": "7",
    "class": "8",
    "unknown": "9",
}

BINARY_PRECEDENCE = {
    "??": 1,
    "||": 2,
    "&&": 3,
    "==": 4,
    "!=": 4,
    "===": 4,
    "!==": 4,
    "<": 5,
    ">": 5,
    "<=": 5,
    ">=": 5,
    "+": 6,
    "-": 6,
    "*": 7,
    "%": 7,
    "**": 8,
}


class CodecError(Exception):
    """Unsupported source, invalid map, or unsafe codec operation."""


@dataclass(frozen=True)
class LegendEntry:
    glyph: str
    human: str
    kind: str
    anchor: str


@dataclass
class EncodeResult:
    files_encoded: int
    legend_path: str
    map_path: str


@dataclass(frozen=True)
class _Token:
    text: str
    start: int
    end: int
    kind: str


@dataclass(frozen=True)
class _Declaration:
    name: str
    kind: str
    offset: int
    role: str


def serial_at(index: int) -> str:
    if index < 0:
        raise ValueError("serial index must be >= 0")
    n = index
    chars: list[str] = []
    while True:
        chars.append(chr(ord("a") + (n % 26)))
        n = n // 26 - 1
        if n < 0:
            break
    return "".join(reversed(chars))


def type_key_for_kind(kind: str) -> str:
    return KIND_TO_TYPE.get(kind, "9")


def _annotation_kind(ann: str | None) -> str:
    if not ann:
        return "unknown"
    value = ann.strip()
    if value == "string":
        return "string"
    if value == "number":
        return "float"
    if value == "boolean":
        return "boolean"
    if value in {"void", "null", "undefined", "never"}:
        return "nullish"
    if value == "object":
        return "object"
    return "unknown"


def _tokenize(source: str) -> list[_Token]:
    tokens: list[_Token] = []
    i = 0
    size = len(source)
    while i < size:
        char = source[i]
        if char.isspace():
            i += 1
            continue
        if source.startswith("//", i):
            end = source.find("\n", i)
            if end < 0:
                end = size
            tokens.append(_Token(source[i:end], i, end, "comment"))
            i = end
            continue
        if source.startswith("/*", i):
            end = source.find("*/", i + 2)
            if end < 0:
                raise CodecError("unterminated block comment")
            end += 2
            tokens.append(_Token(source[i:end], i, end, "comment"))
            i = end
            continue
        if char in {'"', "'"}:
            quote = char
            end = i + 1
            while end < size:
                if source[end] == "\\":
                    end += 2
                    continue
                if source[end] == quote:
                    end += 1
                    break
                if source[end] in "\r\n":
                    raise CodecError("newline in string literal")
                end += 1
            else:
                raise CodecError("unterminated string literal")
            tokens.append(_Token(source[i:end], i, end, "string"))
            i = end
            continue
        if char == "`":
            raise CodecError("template literals are outside the conservative codec subset")
        if char == "/":
            raise CodecError("regex literals and division are outside the conservative codec subset")
        match = IDENT.match(source, i)
        if match:
            tokens.append(_Token(match.group(0), i, match.end(), "ident"))
            i = match.end()
            continue
        match = NUMBER.match(source, i)
        if match:
            tokens.append(_Token(match.group(0), i, match.end(), "number"))
            i = match.end()
            continue
        symbol = next((value for value in MULTI_SYMBOLS if source.startswith(value, i)), char)
        tokens.append(_Token(symbol, i, i + len(symbol), "symbol"))
        i += len(symbol)
    return tokens


class _Parser:
    def __init__(self, tokens: list[_Token], *, encoded: bool) -> None:
        self.tokens = [token for token in tokens if token.kind != "comment"]
        self.index = 0
        self.encoded = encoded
        self.declarations: list[_Declaration] = []
        self.names: dict[str, _Declaration] = {}

    def current(self) -> _Token | None:
        if self.index >= len(self.tokens):
            return None
        return self.tokens[self.index]

    def text(self) -> str | None:
        token = self.current()
        return token.text if token else None

    def take(self, expected: str | None = None) -> _Token:
        token = self.current()
        if token is None:
            raise CodecError(f"unexpected end of source; expected {expected or 'token'}")
        if expected is not None and token.text != expected:
            raise CodecError(f"expected {expected!r} at offset {token.start}, found {token.text!r}")
        self.index += 1
        return token

    def identifier(self, *, role: str) -> _Token:
        token = self.take()
        if token.kind != "ident":
            raise CodecError(f"expected identifier at offset {token.start}, found {token.text!r}")
        if token.text in KEYWORDS or token.text in BUILTINS:
            raise CodecError(f"cannot declare reserved identifier {token.text!r}")
        if RESERVED_GLYPH.fullmatch(token.text):
            if not self.encoded:
                raise CodecError(f"source identifier {token.text!r} uses the reserved Glyph namespace")
        elif self.encoded:
            raise CodecError(f"encoded declaration {token.text!r} is not a Glyph identifier")
        if token.text in self.names:
            raise CodecError(f"duplicate or shadowed identifier {token.text!r}")
        kind = "function" if role == "function" else "unknown"
        declaration = _Declaration(token.text, kind, token.start, role)
        self.declarations.append(declaration)
        self.names[token.text] = declaration
        return token

    def type_name(self) -> str:
        token = self.take()
        if token.kind != "ident" or token.text not in TYPE_NAMES:
            raise CodecError(f"unsupported type annotation {token.text!r} at offset {token.start}")
        return token.text

    def parse(self) -> list[_Declaration]:
        if self.text() == "export":
            self.take()
        if self.text() != "function":
            raise CodecError("conservative codec subset requires one function declaration")
        self.take()
        self.identifier(role="function")
        self.take("(")
        if self.text() != ")":
            while True:
                parameter = self.identifier(role="parameter")
                if self.text() == ":":
                    self.take()
                    annotation = self.type_name()
                    self._set_kind(parameter.text, _annotation_kind(annotation))
                if self.text() != ",":
                    break
                self.take()
                if self.text() == ")":
                    raise CodecError("trailing commas are outside the conservative codec subset")
        self.take(")")
        if self.text() == ":":
            self.take()
            self.type_name()
        self.take("{")
        while self.text() != "}":
            if self.text() is None:
                raise CodecError("unterminated function body")
            self.statement()
        self.take("}")
        if self.current() is not None:
            token = self.current()
            raise CodecError(f"unexpected trailing token {token.text!r} at offset {token.start}")
        return sorted(self.declarations, key=lambda item: item.offset)

    def _set_kind(self, name: str, kind: str) -> None:
        old = self.names[name]
        updated = _Declaration(old.name, kind, old.offset, old.role)
        self.names[name] = updated
        self.declarations = [updated if item.name == name else item for item in self.declarations]

    def statement(self) -> None:
        if self.text() == ";":
            self.take()
            return
        if self.text() in {"const", "let", "var"}:
            self.take()
            name = self.identifier(role="local")
            if self.text() == ":":
                self.take()
                annotation = self.type_name()
                self._set_kind(name.text, _annotation_kind(annotation))
            self.take("=")
            initializer = self.expression()
            if self.names[name.text].kind == "unknown":
                self._set_kind(name.text, self._infer_kind(initializer))
            self.take(";")
            return
        if self.text() == "return":
            self.take()
            self.expression()
            self.take(";")
            return
        token = self.current()
        raise CodecError(f"unsupported statement {token.text!r} at offset {token.start}")

    def _infer_kind(self, token: _Token) -> str:
        if token.kind == "string":
            return "string"
        if token.kind == "number":
            return "float"
        if token.text in {"true", "false"}:
            return "boolean"
        if token.text in {"null", "undefined"}:
            return "nullish"
        return "unknown"

    def expression(self, minimum: int = 0) -> _Token:
        left = self.unary()
        while True:
            operator = self.text()
            precedence = BINARY_PRECEDENCE.get(operator or "")
            if precedence is None or precedence < minimum:
                break
            self.take()
            right = self.expression(precedence + 1)
            left = right
        return left

    def unary(self) -> _Token:
        if self.text() in {"!", "-", "+", "typeof"}:
            self.take()
            return self.unary()
        return self.postfix()

    def postfix(self) -> _Token:
        token = self.primary()
        while True:
            if self.text() in {".", "?."}:
                self.take()
                property_name = self.take()
                if property_name.kind != "ident":
                    raise CodecError(f"expected property name at offset {property_name.start}")
                token = property_name
                continue
            if self.text() == "(":
                self.take()
                if self.text() != ")":
                    while True:
                        self.expression()
                        if self.text() != ",":
                            break
                        self.take()
                self.take(")")
                token = self.tokens[self.index - 1]
                continue
            if self.text() == "[":
                self.take()
                self.expression()
                self.take("]")
                token = self.tokens[self.index - 1]
                continue
            break
        return token

    def primary(self) -> _Token:
        token = self.take()
        if token.kind in {"string", "number"}:
            return token
        if token.kind == "ident":
            if token.text in LITERALS or token.text in BUILTINS:
                return token
            if token.text in KEYWORDS:
                raise CodecError(f"unsupported keyword {token.text!r} in expression")
            if token.text not in self.names:
                raise CodecError(f"unknown identifier {token.text!r} at offset {token.start}")
            if self.encoded and not RESERVED_GLYPH.fullmatch(token.text):
                raise CodecError(f"human identifier {token.text!r} remains in encoded source")
            return token
        if token.text == "(":
            result = self.expression()
            self.take(")")
            return result
        raise CodecError(f"unsupported expression token {token.text!r} at offset {token.start}")


def _parse(source: str, *, encoded: bool) -> tuple[list[_Token], list[_Declaration]]:
    tokens = _tokenize(source)
    declarations = _Parser(tokens, encoded=encoded).parse()
    return tokens, declarations


def _rename_tokens(source: str, rename: dict[str, str]) -> str:
    tokens = _tokenize(source)
    output: list[str] = []
    cursor = 0
    previous = ""
    for token in tokens:
        output.append(source[cursor:token.start])
        if token.kind == "ident" and token.text in rename and previous not in {".", "?."}:
            output.append(rename[token.text])
        else:
            output.append(token.text)
        cursor = token.end
        if token.kind != "comment":
            previous = token.text
    output.append(source[cursor:])
    return "".join(output)


def encode_text(
    source: str,
    *,
    path: str,
    start_serial: int = 0,
) -> tuple[str, list[LegendEntry]]:
    tokens, declarations = _parse(source, encoded=False)
    entries: list[LegendEntry] = []
    rename: dict[str, str] = {}
    function_glyph = ""
    serial = start_serial
    for declaration in declarations:
        glyph = f"g{type_key_for_kind(declaration.kind)}{serial_at(serial)}"
        serial += 1
        if declaration.role == "function":
            function_glyph = glyph
            anchor = path
        elif declaration.role == "parameter":
            anchor = f"parameter of {function_glyph}"
        else:
            anchor = f"local in {function_glyph}"
        entries.append(LegendEntry(glyph, declaration.name, declaration.kind, anchor))
        rename[declaration.name] = glyph
    return _rename_tokens(source, rename), entries


def _validate_legend(legend: list[LegendEntry]) -> None:
    if not legend:
        raise CodecError("invalid map: expected at least one legend entry")
    glyphs: set[str] = set()
    humans: set[str] = set()
    for entry in legend:
        if not GLYPH.fullmatch(entry.glyph):
            raise CodecError(f"invalid Glyph identifier {entry.glyph!r}")
        if not IDENT.fullmatch(entry.human) or entry.human in KEYWORDS or entry.human in BUILTINS:
            raise CodecError(f"invalid human identifier {entry.human!r}")
        if RESERVED_GLYPH.fullmatch(entry.human):
            raise CodecError(f"human identifier {entry.human!r} uses the reserved Glyph namespace")
        if entry.kind not in KIND_TO_TYPE:
            raise CodecError(f"invalid legend kind {entry.kind!r}")
        if entry.glyph[1] != type_key_for_kind(entry.kind):
            raise CodecError(f"Glyph type prefix does not match kind for {entry.glyph!r}")
        if not entry.anchor:
            raise CodecError(f"missing anchor for Glyph {entry.glyph!r}")
        if entry.glyph in glyphs:
            raise CodecError(f"duplicate Glyph mapping {entry.glyph!r}")
        if entry.human in humans:
            raise CodecError(f"duplicate human identifier {entry.human!r}")
        glyphs.add(entry.glyph)
        humans.add(entry.human)


def decode_text(encoded: str, legend: list[LegendEntry]) -> str:
    _parse(encoded, encoded=True)
    _validate_legend(legend)
    lookup = {entry.glyph: entry.human for entry in legend}
    decoded = _rename_tokens(encoded, lookup)
    previous = ""
    for token in _tokenize(decoded):
        if (
            token.kind == "ident"
            and RESERVED_GLYPH.fullmatch(token.text)
            and previous not in {".", "?."}
        ):
            raise CodecError(f"unknown Glyph {token.text!r} remains after decode")
        if token.kind != "comment":
            previous = token.text
    return decoded


def render_legend(legend: list[LegendEntry]) -> str:
    lines = [
        "# Glyph LEGEND",
        "",
        f"codec_version: {CODEC_VERSION}",
        f"codec_profile: {CODEC_PROFILE}",
        "",
        "| glyph | human | kind | anchor |",
        "|---|---|---|---|",
    ]
    for entry in legend:
        lines.append(f"| `{entry.glyph}` | `{entry.human}` | {entry.kind} | {entry.anchor} |")
    lines.extend(["", "## Machine lines", ""])
    for entry in legend:
        lines.append(f"{entry.glyph}  {entry.human}  {entry.kind}  {entry.anchor}")
    lines.append("")
    return "\n".join(lines)


def _is_reparse_point(path: Path) -> bool:
    if path.is_symlink():
        return True
    if os.name == "nt":
        import stat

        try:
            attrs = os.lstat(path).st_file_attributes
        except (OSError, AttributeError):
            return False
        return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))
    return False


def _reject_linked_source_components(root: Path, relative: Path) -> None:
    current = root
    for part in relative.parts:
        current = current / part
        if _is_reparse_point(current):
            raise CodecError(f"source path component is a symlink or junction: {part!r}")


def _is_harness_artifact_path(casefolded: str) -> bool:
    return casefolded == "legend.md" or casefolded == ".glyph" or casefolded.startswith(".glyph/")


def _safe_source_path(root: Path, rel: str, *, must_exist: bool) -> tuple[Path, str]:
    if not isinstance(rel, str) or not rel or "\x00" in rel:
        raise CodecError("invalid source path")
    try:
        relative = Path(rel)
    except (OSError, RuntimeError, ValueError) as exc:
        raise CodecError(f"invalid source path {rel!r}: {exc}") from exc
    if relative.is_absolute() or relative.drive:
        raise CodecError(f"source path must be relative: {rel!r}")
    if _is_harness_artifact_path(relative.as_posix().casefold()):
        raise CodecError(f"source path conflicts with a harness artifact: {rel!r}")
    try:
        _reject_linked_source_components(root, relative)
        path = (root / relative).resolve()
    except CodecError:
        raise
    except (OSError, RuntimeError, ValueError) as exc:
        raise CodecError(f"invalid source path {rel!r}: {exc}") from exc
    if path == root or not path.is_relative_to(root):
        raise CodecError(f"source path escapes worktree: {rel!r}")
    normalized = path.relative_to(root).as_posix()
    if _is_harness_artifact_path(normalized.casefold()):
        raise CodecError(f"source path conflicts with a harness artifact: {rel!r}")
    if must_exist and not path.is_file():
        raise CodecError(f"path not found: {rel}")
    return path, normalized


def _owned_path(root: Path, rel: str) -> Path:
    path = root / rel
    try:
        resolved = path.resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise CodecError(f"invalid harness path {rel!r}: {exc}") from exc
    if not resolved.is_relative_to(root) or path.is_symlink():
        raise CodecError(f"harness path escapes worktree: {rel!r}")
    return path


def _snapshot_file(path: Path) -> tuple[bool, bytes | None]:
    if path.is_symlink():
        raise CodecError(f"refusing to replace symlink: {path}")
    if not path.exists():
        return False, None
    if not path.is_file():
        raise CodecError(f"expected a file: {path}")
    try:
        return True, path.read_bytes()
    except OSError as exc:
        raise CodecError(f"cannot read {path}: {exc}") from exc


def _stage_file(path: Path, data: bytes) -> Path:
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{path.name}.",
            suffix=".tmp",
            dir=path.parent,
            delete=False,
        ) as handle:
            temp_path = Path(handle.name)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        return temp_path
    except OSError as exc:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise CodecError(f"cannot stage {path}: {exc}") from exc


def _restore_file(path: Path, snapshot: tuple[bool, bytes | None]) -> None:
    existed, data = snapshot
    if existed:
        assert data is not None
        _stage_file(path, data).replace(path)
    else:
        path.unlink(missing_ok=True)


def _apply_transaction(
    replacements: list[tuple[Path, bytes]],
    *,
    removals: list[Path] | None = None,
    remove_dirs: list[Path] | None = None,
) -> None:
    removals = removals or []
    remove_dirs = remove_dirs or []
    snapshots: dict[Path, tuple[bool, bytes | None]] = {}
    staged: list[tuple[Path, Path]] = []
    applied: list[tuple[str, Path]] = []
    try:
        for target, _data in replacements:
            snapshots[target] = _snapshot_file(target)
        for target in removals:
            snapshots[target] = _snapshot_file(target)
        for target, data in replacements:
            staged.append((_stage_file(target, data), target))
        for temp_path, target in staged:
            temp_path.replace(target)
            applied.append(("file", target))
        for target in removals:
            if target.exists():
                target.unlink()
                applied.append(("file", target))
        for target in remove_dirs:
            if target.exists():
                target.rmdir()
                applied.append(("dir", target))
    except OSError as exc:
        rollback_errors: list[str] = []
        for kind, target in reversed(applied):
            try:
                if kind == "dir":
                    target.mkdir(exist_ok=True)
                else:
                    _restore_file(target, snapshots[target])
            except (OSError, CodecError) as rollback_exc:
                rollback_errors.append(f"{target}: {rollback_exc}")
        if rollback_errors:
            raise CodecError(
                f"filesystem transaction failed: {exc}; rollback failed: "
                + "; ".join(rollback_errors)
            ) from exc
        raise CodecError(f"filesystem transaction failed: {exc}") from exc
    finally:
        for temp_path, _target in staged:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def encode_paths(root: Path, rel_paths: list[str]) -> EncodeResult:
    root = root.resolve()
    if len(rel_paths) != 1:
        raise CodecError("conservative codec subset supports exactly one source file")
    path, rel = _safe_source_path(root, rel_paths[0], must_exist=True)
    legend_path = _owned_path(root, "LEGEND.md")
    glyph_dir = _owned_path(root, ".glyph")
    map_path = _owned_path(root, ".glyph/map.json")
    if legend_path.exists() or legend_path.is_symlink():
        raise CodecError("refusing to overwrite existing LEGEND.md")
    if glyph_dir.exists():
        if not glyph_dir.is_dir():
            raise CodecError("expected .glyph to be a directory")
        if any(glyph_dir.iterdir()):
            raise CodecError("refusing to overwrite existing .glyph artifacts")
    try:
        source = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise CodecError(f"cannot read source {rel!r}: {exc}") from exc
    encoded, entries = encode_text(source, path=rel)
    payload = {
        "codec_version": CODEC_VERSION,
        "codec_profile": CODEC_PROFILE,
        "paths": [rel],
        "originals": {rel: source},
        "entries": [asdict(entry) for entry in entries],
    }
    replacements = [
        (path, encoded.encode("utf-8")),
        (map_path, (json.dumps(payload, indent=2) + "\n").encode("utf-8")),
        (legend_path, render_legend(entries).encode("utf-8")),
    ]
    created_glyph_dir = False
    try:
        if not glyph_dir.exists():
            glyph_dir.mkdir()
            created_glyph_dir = True
    except OSError as exc:
        raise CodecError(f"cannot create .glyph directory: {exc}") from exc
    try:
        _apply_transaction(replacements)
    except BaseException:
        if created_glyph_dir:
            try:
                glyph_dir.rmdir()
            except OSError:
                pass
        raise
    return EncodeResult(1, "LEGEND.md", ".glyph/map.json")


_MAP_FIELDS = frozenset({"codec_version", "codec_profile", "paths", "originals", "entries"})
_ENTRY_FIELDS = frozenset({"glyph", "human", "kind", "anchor"})


def _load_map(root: Path) -> tuple[Path, str, list[LegendEntry]]:
    glyph_dir = _owned_path(root, ".glyph")
    map_path = _owned_path(root, ".glyph/map.json")
    if glyph_dir.is_symlink() or not glyph_dir.is_dir() or not map_path.is_file():
        raise CodecError("missing .glyph/map.json — nothing to decode")
    try:
        payload = json.loads(map_path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CodecError(f"invalid .glyph/map.json: {exc}") from exc
    if not isinstance(payload, dict) or set(payload) != _MAP_FIELDS:
        raise CodecError("invalid .glyph/map.json: unexpected schema")
    if type(payload["codec_version"]) is not int or payload["codec_version"] != CODEC_VERSION:
        raise CodecError("unsupported codec version in .glyph/map.json")
    if payload["codec_profile"] != CODEC_PROFILE:
        raise CodecError("unsupported codec profile in .glyph/map.json")
    paths = payload["paths"]
    if not isinstance(paths, list) or len(paths) != 1 or not isinstance(paths[0], str):
        raise CodecError("invalid map: expected exactly one path")
    source_path, rel = _safe_source_path(root, paths[0], must_exist=False)
    originals = payload["originals"]
    if not isinstance(originals, dict) or set(originals) != {rel} or not isinstance(originals[rel], str):
        raise CodecError("invalid map: original path does not match source path")
    original = originals[rel]
    try:
        original.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise CodecError(f"invalid map original: {exc}") from exc
    _parse(original, encoded=False)
    raw_entries = payload["entries"]
    if not isinstance(raw_entries, list) or not raw_entries:
        raise CodecError("invalid map: expected legend entries")
    entries: list[LegendEntry] = []
    for raw in raw_entries:
        if not isinstance(raw, dict) or set(raw) != _ENTRY_FIELDS:
            raise CodecError("invalid map: unexpected legend entry schema")
        if any(not isinstance(raw[field], str) for field in _ENTRY_FIELDS):
            raise CodecError("invalid map: legend entry fields must be strings")
        entries.append(LegendEntry(**raw))
    _validate_legend(entries)
    return source_path, original, entries


def decode_paths(root: Path) -> int:
    root = root.resolve()
    source_path, original, _entries = _load_map(root)
    legend_path = _owned_path(root, "LEGEND.md")
    map_path = _owned_path(root, ".glyph/map.json")
    if legend_path.exists() and not legend_path.is_file():
        raise CodecError("expected LEGEND.md to be a file")
    removals = [map_path]
    if legend_path.exists():
        removals.append(legend_path)
    glyph_dir = map_path.parent
    remove_dirs: list[Path] = []
    if glyph_dir.exists():
        try:
            contents = list(glyph_dir.iterdir())
        except OSError as exc:
            raise CodecError(f"cannot inspect .glyph directory: {exc}") from exc
        if all(item == map_path for item in contents):
            remove_dirs.append(glyph_dir)
    _apply_transaction(
        [(source_path, original.encode("utf-8"))],
        removals=removals,
        remove_dirs=remove_dirs,
    )
    return 1


def decode_paths_from_edits(root: Path) -> int:
    root = root.resolve()
    source_path, _original, entries = _load_map(root)
    if not source_path.is_file():
        raise CodecError("encoded source file is missing")
    try:
        body = source_path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise CodecError(f"cannot read encoded source: {exc}") from exc
    decoded = decode_text(body, entries)
    _apply_transaction([(source_path, decoded.encode("utf-8"))])
    return 1
