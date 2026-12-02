// Track C parser bridge: Roslyn (pinned in SkeletonCs.csproj). Same contract as skeleton_ts.mjs.
// Reads one JSON request on stdin, writes one JSON response on stdout. Never writes files.
//
// request:  {"mode": "outline", "text": "...", "minBodyLines": 4}
//           {"mode": "hydrate", "text": "...", "symbol": "Type.Member"}
// response: {"ok": true, ...} | {"ok": false, "error": "..."}
//
// Symbols: methods, constructors, operators, expression-bodied properties and accessors of every
// type declaration, named Type.Member (nested types dotted, accessors Type.Prop.get).
// Overloads are numbered in source order: Name, Name#2, ... Bodies are block bodies or
// `=> expr;` clauses and are never recursed into, so ranges never overlap.
using System.Text;
using System.Text.Json.Nodes;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.Text;

static class Bridge
{
    sealed record Item(string Name, string Kind, SyntaxNode Node, TextSpan BodySpan);

    static int Line(SourceText text, int pos) => text.Lines.GetLineFromPosition(pos).LineNumber + 1;

    static string TypeName(BaseTypeDeclarationSyntax t)
    {
        var parts = new List<string>();
        for (SyntaxNode? n = t; n is not null; n = n.Parent)
            if (n is BaseTypeDeclarationSyntax b) parts.Insert(0, b.Identifier.Text);
        return string.Join(".", parts);
    }

    static (string Name, string Kind)? MemberName(MemberDeclarationSyntax m) => m switch
    {
        MethodDeclarationSyntax x => (x.Identifier.Text, "method"),
        ConstructorDeclarationSyntax x => (x.Modifiers.Any(SyntaxKind.StaticKeyword) ? ".cctor" : ".ctor", "constructor"),
        DestructorDeclarationSyntax => ("~", "destructor"),
        OperatorDeclarationSyntax x => ("operator " + x.OperatorToken.Text, "operator"),
        ConversionOperatorDeclarationSyntax x => ("operator " + x.Type, "operator"),
        _ => null,
    };

    static TextSpan? BodySpan(BlockSyntax? block, ArrowExpressionClauseSyntax? arrow, SyntaxToken semicolon)
    {
        if (block is not null) return block.Span;
        if (arrow is not null)
            return TextSpan.FromBounds(arrow.SpanStart, semicolon.IsKind(SyntaxKind.None) ? arrow.Span.End : semicolon.Span.End);
        return null;
    }

    static string PropertyName(BasePropertyDeclarationSyntax prop) => prop switch
    {
        PropertyDeclarationSyntax p => p.Identifier.Text,
        EventDeclarationSyntax e => e.Identifier.Text,
        IndexerDeclarationSyntax => "this[]",
        _ => "?",
    };

    static List<Item> Collect(CompilationUnitSyntax root)
    {
        var raw = new List<(string Name, string Kind, SyntaxNode Node, TextSpan Span)>();
        var types = root.DescendantNodes(n => n is not (BaseMethodDeclarationSyntax or BasePropertyDeclarationSyntax))
                        .OfType<TypeDeclarationSyntax>();
        foreach (var type in types)
        {
            var owner = TypeName(type);
            foreach (var m in type.Members)
            {
                if (m is BaseMethodDeclarationSyntax bm && MemberName(m) is { } mn
                    && BodySpan(bm.Body, bm.ExpressionBody, bm.SemicolonToken) is { } span)
                {
                    raw.Add(($"{owner}.{mn.Name}", mn.Kind, m, span));
                }
                else if (m is BasePropertyDeclarationSyntax prop)
                {
                    var pname = PropertyName(prop);
                    if (prop is PropertyDeclarationSyntax { ExpressionBody: { } pe } pd)
                        raw.Add(($"{owner}.{pname}", "property", m, BodySpan(null, pe, pd.SemicolonToken)!.Value));
                    else if (prop is IndexerDeclarationSyntax { ExpressionBody: { } ie } id)
                        raw.Add(($"{owner}.{pname}", "property", m, BodySpan(null, ie, id.SemicolonToken)!.Value));
                    if (prop.AccessorList is { } list)
                        foreach (var acc in list.Accessors)
                            if (BodySpan(acc.Body, acc.ExpressionBody, acc.SemicolonToken) is { } aspan)
                                raw.Add(($"{owner}.{pname}.{acc.Keyword.Text}", "accessor", acc, aspan));
                }
            }
        }
        var seen = new Dictionary<string, int>(StringComparer.Ordinal);
        var items = new List<Item>();
        foreach (var r in raw)
        {
            var n = seen[r.Name] = seen.GetValueOrDefault(r.Name) + 1;
            items.Add(new Item(n == 1 ? r.Name : $"{r.Name}#{n}", r.Kind, r.Node, r.Span));
        }
        return items;
    }

    // Start of a member including its doc comment (like the TS bridge's JSDoc), excluding blank lines.
    static int StartWithDocs(SyntaxNode node)
    {
        foreach (var t in node.GetLeadingTrivia())
            if (t.IsKind(SyntaxKind.SingleLineDocumentationCommentTrivia) || t.IsKind(SyntaxKind.MultiLineDocumentationCommentTrivia))
                return Math.Min(node.SpanStart, t.SpanStart);
        return node.SpanStart;
    }

    static (SourceText Source, CompilationUnitSyntax Root) Parse(string text)
    {
        var options = new CSharpParseOptions(LanguageVersion.Preview, DocumentationMode.Parse);
        var tree = CSharpSyntaxTree.ParseText(text, options);
        var error = tree.GetDiagnostics().FirstOrDefault(d => d.Severity == DiagnosticSeverity.Error);
        if (error is not null)
            throw new InvalidOperationException(
                $"syntax error at line {error.Location.GetLineSpan().StartLinePosition.Line + 1}: {error.GetMessage()}");
        return (tree.GetText(), tree.GetCompilationUnitRoot());
    }

    static JsonObject Outline(string text, int minBodyLines)
    {
        var (source, root) = Parse(text);
        var symbols = new JsonArray();
        var elisions = new List<(TextSpan Span, string Marker)>();
        foreach (var it in Collect(root))
        {
            int bodyStart = Line(source, it.BodySpan.Start), bodyEnd = Line(source, it.BodySpan.End);
            var elided = bodyEnd - bodyStart + 1 >= minBodyLines;
            symbols.Add(new JsonObject
            {
                ["name"] = it.Name,
                ["kind"] = it.Kind,
                ["start_line"] = Line(source, StartWithDocs(it.Node)),
                ["end_line"] = Line(source, it.Node.Span.End),
                ["body_start_line"] = bodyStart,
                ["body_end_line"] = bodyEnd,
                ["elided"] = elided,
            });
            if (elided) elisions.Add((it.BodySpan, $"{{ /* L{bodyStart}-{bodyEnd} */ }}"));
        }
        var sb = new StringBuilder(text);
        foreach (var (span, marker) in elisions.OrderByDescending(e => e.Span.Start))
            sb.Remove(span.Start, span.Length).Insert(span.Start, marker);
        var version = typeof(CSharpSyntaxTree).Assembly.GetName().Version;
        return new JsonObject { ["skeleton"] = sb.ToString(), ["symbols"] = symbols, ["typescript"] = $"roslyn {version}" };
    }

    static JsonObject Hydrate(string text, string symbol)
    {
        var (source, root) = Parse(text);
        var items = Collect(root);
        var hits = items.Where(i => i.Name == symbol).ToList();
        if (hits.Count != 1)
            throw new InvalidOperationException($"unknown symbol {symbol}; available: {string.Join(", ", items.Select(i => i.Name))}");
        return new JsonObject
        {
            ["start_line"] = Line(source, StartWithDocs(hits[0].Node)),
            ["end_line"] = Line(source, hits[0].Node.Span.End),
        };
    }

    static int Main()
    {
        JsonObject res;
        try
        {
            using var stdin = new StreamReader(Console.OpenStandardInput(), new UTF8Encoding(false));
            var req = JsonNode.Parse(stdin.ReadToEnd())!.AsObject();
            var mode = (string?)req["mode"];
            res = mode switch
            {
                "outline" => Outline((string)req["text"]!, (int)req["minBodyLines"]!),
                "hydrate" => Hydrate((string)req["text"]!, (string)req["symbol"]!),
                _ => throw new InvalidOperationException($"unknown mode {mode}"),
            };
            res["ok"] = true;
        }
        catch (Exception ex)
        {
            res = new JsonObject { ["ok"] = false, ["error"] = ex.Message };
        }
        using var stdout = Console.OpenStandardOutput();
        stdout.Write(Encoding.UTF8.GetBytes(res.ToJsonString()));
        return 0;
    }
}
