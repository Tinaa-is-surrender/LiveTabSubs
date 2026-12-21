"""Page text is untrusted: it is cut here and given to the model only as data."""
FIELDS = {"game": 100, "title": 200, "channel": 100}


def _clean(s, limit):
    s = " ".join(s.split())
    return "".join(ch for ch in s if ch.isprintable())[:limit]


def parse(msg):
    ctx = {}
    for k, limit in FIELDS.items():
        v = msg.get(k)
        if isinstance(v, str) and v.strip():
            ctx[k] = _clean(v, limit)
    return ctx


def mt_context(ctx):
    # shortcut: labels are Japanese, match the spoken language if others translate worse
    lines = [f"{label}: {ctx[k]}" for k, label in
             (("game", "ゲーム"), ("channel", "チャンネル"), ("title", "タイトル")) if ctx.get(k)]
    return "\n".join(lines) or None
