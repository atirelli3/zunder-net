# net ui: the JSON row zunder reads, aligned preview text, the Ctrl+K entries every list shares.
import re
import textwrap
import core as C

PREVIEW_COLS = 24

def R(title, sub="", action=None, hint="", glyph="", actions=(), preview=None):
    row = {"title": C.text(title), "subtitle": C.text(sub), "glyph": glyph, "hint": C.text(hint), "actions": list(actions)}
    action = {"fill": "net "} if action is None else action
    if action != {}: row["action"] = action
    if preview is not None: row["preview"] = preview
    return row
def err_row(msg, fallback="net "): return R(msg, "Enter goes back", {"fill": fallback}, "error", C.G_NET)
def text_table(*groups):
    width = max(len(k) for g in groups for k, _ in g)
    return "\n\n".join("\n".join(f"{k:<{width}} : {C.text(v)}" for k, v in g) for g in groups if g)
def matches(q, *parts): return q in " ".join(parts).lower()
def copy_entry(title, value): return {"title": title, "copy": C.text(value)}
def wrapped(label, value):
    parts = [line for part in re.split(r",\s*", C.text(value)) for line in (textwrap.wrap(part, PREVIEW_COLS) or [""])]
    return "\n".join([label] + parts)
def info_page(glyph, *groups, preview=True, split=False):
    groups = [[(k, v) for k, v in g if C.text(v) not in ("", "--")] for g in groups]
    if isinstance(glyph, dict):
        missing = {k for g in groups for k, _ in g} - set(glyph)
        assert not missing, f"info_page: no glyph mapped for {missing}"
    width = max(len(k) for g in groups for k, _ in g)
    everything = {"title": "Copy All", "copy": text_table(*groups)}
    def row(k, v):
        title, hint = (k, C.text(v)) if split else (f"{k:<{width}} : {C.text(v)}", "copy")
        g = glyph[k] if isinstance(glyph, dict) else glyph
        return R(title, "", {"copy": C.text(v)}, hint, g, [copy_entry(f"Copy {k}", v), everything], wrapped(k, v) if preview else None)
    return [row(k, v) for g in groups for k, v in g]
