from pathlib import Path
import json
import re

runs = Path(__file__).resolve().parent
for arm in ("raw", "glyph"):
    p = runs / f"g-a0-{arm}-qwen.json"
    raw = p.read_bytes()
    text = None
    for enc in ("utf-16", "utf-16-le", "utf-8-sig", "utf-8"):
        try:
            cand = raw.decode(enc)
        except Exception:
            continue
        if "session_id" in cand or '"type"' in cand:
            text = cand
            print(arm, "decoded", enc, "chars", len(text))
            break
    if text is None:
        text = raw.decode("utf-16", errors="replace")
    text = text.replace("\x00", "")
    patterns = {
        "session_id": r'"session_id"\s*:\s*"([^"]+)"',
        "model": r'"model"\s*:\s*"([^"]+)"',
        "input_tokens": r'"input_tokens"\s*:\s*(\d+)',
        "output_tokens": r'"output_tokens"\s*:\s*(\d+)',
        "total_tokens": r'"total_tokens"\s*:\s*(\d+)',
        "prompt_tokens": r'"prompt_tokens"\s*:\s*(\d+)',
    }
    for name, pat in patterns.items():
        ms = re.findall(pat, text)
        if ms:
            print(arm, name, ms[:8])
    lines = [ln for ln in text.splitlines() if ln.strip().startswith("{")]
    print(arm, "jsonlines", len(lines))
    if lines:
        try:
            last = json.loads(lines[-1])
            print(arm, "last_type", last.get("type"), list(last)[:20])
            print(json.dumps(last)[:800])
        except Exception as exc:
            print(arm, "last_parse_fail", exc, lines[-1][:200])
