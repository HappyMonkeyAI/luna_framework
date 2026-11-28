from pathlib import Path

runs = Path(__file__).resolve().parent
for arm in ("raw", "glyph"):
    p = runs / f"g-a0-{arm}-qwen.json"
    text = p.read_bytes().decode("utf-16")
    p.write_text(text, encoding="utf-8")
    print(arm, "rewrote utf-8", p.stat().st_size)

meta = {
    "raw": {
        "session": "c8ada1e3-9732-43ac-a82d-e42a5eac5592",
        "model": "qwen3.8-max",
        "total_tokens_last": 23279,
    },
    "glyph": {
        "session": "e3786876-a662-4552-ba16-39b09f819662",
        "model": "qwen3.8-max",
        "total_tokens_last": 26367,
    },
}
for arm, m in meta.items():
    path = runs / f"g-a0-{arm}-qwen.meta"
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    extra = (
        f"model={m['model']}\n"
        f"session_id={m['session']}\n"
        f"total_tokens_last={m['total_tokens_last']}\n"
        "outcome=passed_independent_verify\n"
    )
    path.write_text(old.rstrip() + "\n" + extra, encoding="utf-8")
    print("updated", path.name)
