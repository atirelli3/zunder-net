# net wifi scan: one row per access point (the list nmcli already knows; a scan runs only on the Refresh action).
import core as C
import state
import ui

VIEW = "net wifi scan "
HIDDEN = "Hidden Network"
ROW_CAP = 150


def refresh(): return C.act_entry("Refresh", "scan", then=VIEW)
def named(ap): return ap.ssid not in ("", "--")
def label(ap): return ap.ssid if named(ap) else HIDDEN
def is_open(ap): return ap.security in ("", "--")
def preview(ap):
    facts = [("SSID", label(ap)), ("Signal Strength", f"{ap.signal}%"), ("Rate", ap.rate), ("Security", "open" if is_open(ap) else ap.security),
             ("Channel", f"{ap.chan} ({ap.freq})")]
    return ui.text_table(facts, [("BSSID", ap.bssid), ("Mode", ap.mode)], [("Status", "Connected")] if ap.inuse == "*" else [])
def primary(ap, saved):
    if ap.inuse == "*": return "Disconnect", C.act("disconnect-wifi", then=VIEW)
    if not named(ap): return None, {"copy": ap.bssid}
    if ap.ssid in saved: return "Connect", C.act("up-wifi", saved[ap.ssid], ap.ssid, then=VIEW)
    if is_open(ap): return "Connect", C.act("join", ap.ssid, then=VIEW)
    return "Connect", {"run": C.me("--connect", ap.ssid) + C.reopen(VIEW)}
def row(ap, saved, gateway):
    title, action = primary(ap, saved)
    entries = ([{"title": title, **action}] if title else []) + ([ui.copy_entry("Copy SSID", ap.ssid)] if named(ap) else []) + [ui.copy_entry("Copy BSSID", ap.bssid), refresh()]
    hint = gateway if ap.inuse == "*" and gateway else ("open" if is_open(ap) else ap.security)
    return ui.R(label(ap), "", action, hint, C.G_CHECK if ap.inuse == "*" else C.G_WIFI, entries, preview(ap))
def view(st, filt):
    state_now = state.wifi_state(st)
    if state_now == "disabled": return [ui.R("Wi-Fi is off", "Enter turns it on", C.act("wifi", "on", then=VIEW), "", C.G_WIFI)]
    if state_now == "unreadable": return [ui.R("Scan Failed", "could not read the Wi-Fi state", {"fill": VIEW}, "", C.G_WIFI)]
    aps, err = state.access_points()
    if err and not aps: return [ui.R("Scan Failed", err, {"fill": VIEW}, "", C.G_WIFI)]
    notice = [ui.R("Some networks were skipped", err, {"fill": VIEW}, "", C.G_WIFI)] if err else []
    scan = C.act("scan", then=VIEW)
    if not aps: return [ui.R("No Networks Found", "No wifi networks were found. Make sure wifi is enabled.", scan, "", C.G_WIFI)]
    profiles, problem = state.profiles(state.WIFI_KIND)
    if problem: return [ui.R("Failed to Load Networks", problem, {"fill": VIEW}, "", C.G_SAVED)]
    saved = {}
    for p in profiles: saved.setdefault(p.name, p.uuid)
    gateway = ", ".join(state.nm_props(st.dev).get("IP4.GATEWAY", [])) if st.dev and st.kind == state.WIFI_KIND and any(a.inuse == "*" for a in aps) else ""
    hits = [ap for ap in sorted(aps, key=lambda a: a.inuse != "*") if filt in label(ap).lower()][:ROW_CAP]
    return notice + [row(ap, saved, gateway) for ap in hits] or [ui.R(f'No Networks Match "{filt}"', "Enter scans for new networks", scan, "", C.G_WIFI)]
