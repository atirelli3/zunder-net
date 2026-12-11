# net bare view: status + known networks, the six commands, the exact keywords; `net info`.
# DNS has its own `dns` prefix now - no Add DNS/Switch DNS shortcuts here.
import core as C
import known
import state
import ui


def commands(st):
    wifi = state.wifi_state(st)
    net_toggle, net_sub = ("off", "on") if st.on else ("on", "off")
    wifi_toggle = {"enabled": "off", "disabled": "on", "unreadable": "on"}[wifi]
    wifi_sub = {"enabled": "on", "disabled": "off"}.get(wifi, "unreadable")
    wifi_action = C.act("wifi", "state", then="net ") if wifi == "unreadable" else C.act("wifi", wifi_toggle, then="net wifi scan ")
    restart = [{"title": "Restart Wi-Fi", **C.act("restart", then="net ")}]
    return (("net-toggle", net_toggle, ui.R("Network On/Off", net_sub, C.act("networking", net_toggle, then="net "), f"net {net_toggle}", C.G_NET)),
            ("wifi-toggle", wifi_toggle, ui.R("Wi-Fi On/Off", wifi_sub, wifi_action, f"net wifi {wifi_toggle}", C.G_WIFI, restart)),
            ("scan", "scan", ui.R("Scan Networks", "", C.act("scan", then="net wifi scan "), "net wifi scan", C.G_SCAN)),
            ("info", "info", ui.R("Network Info", "", {"fill": "net info "}, "net info", C.G_INFO)),
            ("known", "known", ui.R("Known Networks", "", {"fill": "net known "}, "net known", C.G_SAVED)),
            ("config", "config", ui.R("Network Configuration", "", {"fill": "net config "}, "net config", C.G_IP)))
def command_rows(st, prefix): return [row for name, key, row in commands(st) if key.startswith(prefix)]
def toggle_row(st, name, word):
    return next(([row] for n, key, row in commands(st) if n == name and key == word), [])

def problem_row(st): return ui.R(f"Could not read the active connection: {st.problem}", "Enter reads it again", {"fill": "net "}, "error", C.G_NET)
def no_match(q): return [ui.R(f'No net command matches "{q}"', f"net wifi scan {q} searches the Wi-Fi networks", {"fill": f"net wifi scan {q} "}, "", C.G_WIFI)]
def known_failed_row(err): return ui.R("Could not read known networks", err, {"fill": "net "}, "", C.G_NET)
def bare(st, q):
    if not st.on: return ([problem_row(st)] if st.problem else []) + [ui.R("Off", "Enter turns networking on", C.act("networking", "on", then="net "), "", C.G_NET)] + command_rows(st, q)
    known_rows, known_err = known.status_rows(q)
    status = ([known_failed_row(known_err)] if known_err else []) + ([] if st.conn else [ui.R("On", "Not connected", {"fill": "net wifi scan "}, "", C.G_NET)]) + known_rows
    out = status + command_rows(st, q)
    if q and not out: out = no_match(q)
    return ([problem_row(st)] if st.problem else []) + out


FIELD_GLYPH = {"SSID": C.G_ID, "Details": C.G_ALERT, "Wi-Fi": C.G_ALERT, "IPv4": C.G_IP, "IPv4 Method": C.G_COG, "Gateway": C.G_ROUTER,
               "DNS": C.G_DNS, "Domains": C.G_DOMAIN, "IPv6": C.G_IP, "MAC": C.G_CHIP, "MTU": C.G_RULER,
               "Signal": C.G_SIGNAL, "Security": C.G_SHIELD, "Channel": C.G_RADIO, "Rate": C.G_SPEED, "BSSID": C.G_AP}
def net_info(st):
    if st.problem: return [problem_row(st)]
    if not st.conn: return [ui.R("No active connection", "connect to a network first" if st.on else "networking is off", {"fill": "net wifi scan "}, "", C.G_NET)]
    p, wifi, method = state.nm_props(st.dev), st.kind == state.WIFI_KIND, state.ipv4_method(st.conn)
    get = lambda *keys: state.props_get(p, *keys)
    aps, ap_err = state.access_points("ifname", st.dev) if wifi else ([], "")
    ap = next((a for a in aps if a.inuse == "*"), None)
    a = ap or state.AccessPoint(*[""] * 9)
    return ui.info_page({**FIELD_GLYPH, "Type": C.G_WIFI if wifi else C.G_ETH},
                        [("SSID", st.conn), ("Type", "Wi-Fi" if wifi else "Wired"), ("Details", "" if p else "nmcli device show failed"),
                         ("Wi-Fi", f"access point read failed: {ap_err}" if ap_err else "" if ap or not wifi else "access point not listed")],
                        [("IPv4", get("IP4.ADDRESS")), ("IPv4 Method", {"auto": "DHCP", "manual": "static"}.get(method, method)), ("Gateway", get("IP4.GATEWAY")),
                         ("DNS", get("IP4.DNS", "IP6.DNS")), ("Domains", get("IP4.DOMAIN")), ("IPv6", get("IP6.ADDRESS"))],
                        [("MAC", get("GENERAL.HWADDR")), ("MTU", get("GENERAL.MTU"))],
                        [("Signal", f"{a.signal}%" if a.signal else ""), ("Security", a.security), ("Channel", f"{a.chan} · {a.freq}" if a.chan else ""), ("Rate", a.rate),
                         ("BSSID", a.bssid)],
                        preview=False, split=True)
