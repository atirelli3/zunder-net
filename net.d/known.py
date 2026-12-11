# net known: Wi-Fi + wired profiles merged into one single-panel list (name, type as hint, "Connected · <type>" when active).
import core as C
import state
import ui

KINDS = (state.WIFI_KIND, state.WIRED_KIND)
STATE_GLYPH = {"activated": C.G_CHECK, "activating": C.G_CLOCK}
VIEW = "net known "


def kind_label(p): return "Wi-Fi" if p.kind == state.WIFI_KIND else "Wired"
def connected(p): return p.state == "activated" and p.device
def status_rows(q):
    found, err = state.profiles(KINDS)
    if err: return [], err
    ordered = sorted(found, key=lambda p: p.state != "activated")
    hits = [p for p in ordered if q in p.name.lower()]
    return [ui.R(p.name, f"{kind_label(p)}{' · Connected' if p.state == 'activated' else ''}", {} if connected(p) else {"fill": VIEW},
                 "", C.G_CHECK if p.state == "activated" else (C.G_WIFI if p.kind == state.WIFI_KIND else C.G_ETH)) for p in hits], ""


def row(p, filt):
    connect = C.act_entry("Connect", "up", p.uuid, p.name, then=VIEW)
    is_connected = connected(p)
    if is_connected:
        action = {"fill": "net info "}
        entries = [{"title": "Disconnect", **C.act("disconnect", p.device, then=VIEW)}, connect, {"title": "Show Details", "fill": "net info "}]
    else: action, entries = {k: v for k, v in connect.items() if k != "title"}, [connect]
    entries += [C.act_entry("Forget Network", "forget", p.uuid, p.name, then=VIEW), ui.copy_entry("Copy Network Name", p.name), ui.copy_entry("Copy UUID", p.uuid),
                {"title": "Refresh", "run": "true" + C.reopen(f"{VIEW}{filt}")}]
    hint = f"Connected · {kind_label(p)}" if is_connected else kind_label(p)
    return ui.R(p.name, "", action, hint, STATE_GLYPH.get(p.state, C.G_CIRCLE), entries)
def view(filt):
    found, err = state.profiles(KINDS)
    if err: return [ui.R("Failed to Load Networks", err, {"fill": VIEW}, "", C.G_SAVED)]
    if not found: return [ui.R("No Known Networks", "connect to a network first to save it", {"fill": VIEW}, "", C.G_SAVED)]
    shown = [p for p in found if filt in p.name.lower()]
    if not shown: return [ui.R(f'No Network Matches "{filt}"', "", {"fill": VIEW}, "", C.G_SAVED)]
    return [row(p, filt) for p in shown]
