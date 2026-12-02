// Track C parser bridge: TypeScript compiler API (pinned in labs/glyph/package.json).
// Reads one JSON request on stdin, writes one JSON response on stdout. Never writes files.
//
// request:  {"mode": "outline", "text": "...", "minBodyLines": 4, "tsx": false}
//           {"mode": "hydrate", "text": "...", "symbol": "Class.method"}
// response: {"ok": true, ...} | {"ok": false, "error": "..."}
import ts from "typescript";

function readStdin() {
  return new Promise((resolve, reject) => {
    const chunks = [];
    process.stdin.on("data", (c) => chunks.push(c));
    process.stdin.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    process.stdin.on("error", reject);
  });
}

const line = (sf, pos) => sf.getLineAndCharacterOfPosition(pos).line + 1;

function memberName(member, sf) {
  if (ts.isConstructorDeclaration(member)) return "constructor";
  const base = member.name ? member.name.getText(sf) : "<anonymous>";
  if (ts.isGetAccessorDeclaration(member)) return `get ${base}`;
  if (ts.isSetAccessorDeclaration(member)) return `set ${base}`;
  return base;
}

function functionLikeBody(init) {
  if (init && (ts.isArrowFunction(init) || ts.isFunctionExpression(init)) && init.body && ts.isBlock(init.body)) {
    return init.body;
  }
  return undefined;
}

// Collect outermost function bodies: top-level functions, const function values,
// and class members. Bodies are never recursed into, so ranges never overlap.
function collect(sf) {
  const out = [];
  const add = (name, kind, node, body) => out.push({ name, kind, node, body });
  for (const stmt of sf.statements) {
    if (ts.isFunctionDeclaration(stmt) && stmt.body) {
      add(stmt.name ? stmt.name.text : "default", "function", stmt, stmt.body);
    } else if (ts.isVariableStatement(stmt)) {
      const decls = stmt.declarationList.declarations;
      for (const d of decls) {
        const body = functionLikeBody(d.initializer);
        if (body && ts.isIdentifier(d.name)) {
          add(d.name.text, "const-function", decls.length === 1 ? stmt : d, body);
        }
      }
    } else if (ts.isClassDeclaration(stmt)) {
      const cls = stmt.name ? stmt.name.text : "default";
      for (const m of stmt.members) {
        let body;
        if (
          (ts.isMethodDeclaration(m) || ts.isConstructorDeclaration(m) ||
            ts.isGetAccessorDeclaration(m) || ts.isSetAccessorDeclaration(m)) && m.body
        ) {
          body = m.body;
        } else if (ts.isPropertyDeclaration(m)) {
          body = functionLikeBody(m.initializer);
        }
        if (body) add(`${cls}.${memberName(m, sf)}`, "method", m, body);
      }
    }
  }
  return out;
}

function parse(text, tsx) {
  const kind = tsx ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
  const sf = ts.createSourceFile(tsx ? "input.tsx" : "input.ts", text, ts.ScriptTarget.Latest, true, kind);
  const diags = sf.parseDiagnostics || [];
  if (diags.length) {
    const d = diags[0];
    const msg = ts.flattenDiagnosticMessageText(d.messageText, "\n");
    throw new Error(`syntax error at line ${line(sf, d.start ?? 0)}: ${msg}`);
  }
  return sf;
}

function outline(text, minBodyLines, tsx) {
  const sf = parse(text, tsx);
  const items = collect(sf);
  const symbols = items.map(({ name, kind, node, body }) => {
    const bodyStart = line(sf, body.getStart(sf));
    const bodyEnd = line(sf, body.end);
    return {
      name,
      kind,
      start_line: line(sf, node.getStart(sf, true)),
      end_line: line(sf, node.end),
      body_start_line: bodyStart,
      body_end_line: bodyEnd,
      elided: bodyEnd - bodyStart + 1 >= minBodyLines,
      _range: [body.getStart(sf), body.end],
    };
  });
  let skeleton = text;
  for (const s of [...symbols].reverse()) {
    if (!s.elided) continue;
    const [a, b] = s._range;
    skeleton = skeleton.slice(0, a) + `{ /* L${s.body_start_line}-${s.body_end_line} */ }` + skeleton.slice(b);
  }
  for (const s of symbols) delete s._range;
  return { skeleton, symbols, typescript: ts.version };
}

function hydrate(text, symbol, tsx) {
  const sf = parse(text, tsx);
  const items = collect(sf);
  const hits = items.filter((i) => i.name === symbol);
  if (hits.length !== 1) {
    const names = items.map((i) => i.name).join(", ");
    const why = hits.length ? `ambiguous symbol ${symbol}` : `unknown symbol ${symbol}`;
    throw new Error(`${why}; available: ${names}`);
  }
  const { node } = hits[0];
  return { start_line: line(sf, node.getStart(sf, true)), end_line: line(sf, node.end) };
}

try {
  const req = JSON.parse(await readStdin());
  let res;
  if (req.mode === "outline") res = outline(req.text, req.minBodyLines, Boolean(req.tsx));
  else if (req.mode === "hydrate") res = hydrate(req.text, req.symbol, Boolean(req.tsx));
  else throw new Error(`unknown mode ${req.mode}`);
  process.stdout.write(JSON.stringify({ ok: true, ...res }));
} catch (err) {
  process.stdout.write(JSON.stringify({ ok: false, error: String(err && err.message ? err.message : err) }));
}
