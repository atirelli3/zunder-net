# net config: the CONNECTED profile's IPv4/MAC/Gateway/Autoconnect/MTU/Metered (read and set by UUID) + a DNS row
# that crosses into the `dns` plugin's own `dns switch` screen. Single-panel: label left, value right.
import core as C
import dns
import state
import ui

VIEW = "net config "
FIELDS = ("ipv4.method,ipv4.addresses,ipv4.gateway,802-11-wireless.cloned-mac-address,802-3-ethernet.cloned-mac-address,"
          "802-11-wireless.mtu,802-3-ethernet.mtu,connection.autoconnect,connection.metered")
USAGE = {"fill": VIEW}


def get(block, key, default=""): return block.get(key, [default])[0]


def ipv4_row(uuid, block, args):
    usage = ui.R("net config ipv4 dhcp | <address/prefix> <gateway>", "e.g. net config ipv4 192.168.1.50/24 192.168.1.1", USAGE, "", C.G_IP)
    if not args:
        dhcp = get(block, "ipv4.method") == "auto"
        return [ui.R("Switch to DHCP", "", C.act("config-ipv4", uuid, "dhcp", then=VIEW), "current" if dhcp else "", C.G_IP), usage]
    if args[0] == "dhcp": return [ui.R("Set IPv4 to DHCP", "", C.act("config-ipv4", uuid, "dhcp", then=VIEW), "", C.G_IP)]
    pair = C.static_pair(*(args[:2] + ["", ""])[:2])
    if not pair: return [usage]
    addr, gw = pair
    return [ui.R(f"Set static IP {addr} via {gw}", "Enter applies and reconnects", C.act("config-ipv4", uuid, "static", str(addr), str(gw), then=VIEW), "", C.G_IP)]
def mac_row(uuid, block, args):
    if not args:
        current = state.mac_of(block) or "preserve"
        return [ui.R(f"Set MAC address to {m}", "", C.act("config-mac", uuid, m, then=VIEW), "current" if m == current else "", C.G_CHIP) for m in state.MAC_MODES]
    if args[0] in state.MAC_MODES: return [ui.R(f"Set MAC address to {args[0]}", "", C.act("config-mac", uuid, args[0], then=VIEW), "", C.G_CHIP)]
    return [ui.R(f"net config mac {{{'|'.join(state.MAC_MODES)}}}", "", USAGE, "", C.G_CHIP)]
def mtu_row(uuid, block, args):
    usage = ui.R("net config mtu auto|<576-9000>", "", USAGE, "", C.G_RULER)
    if not args:
        return [ui.R("Set MTU to Auto", "", C.act("config-mtu", uuid, "auto", then=VIEW), "current" if not state.mtu_of(block) else "", C.G_RULER), usage]
    v = args[0]
    if v == "auto" or (v.isdigit() and 576 <= int(v) <= 9000): return [ui.R(f"Set MTU to {v}", "", C.act("config-mtu", uuid, v, then=VIEW), "", C.G_RULER)]
    return [usage]
def metered_row(uuid, block, args):
    if not args:
        current = get(block, "connection.metered", "unknown")
        return [ui.R(f"Set Metered to {m}", "", C.act("config-metered", uuid, m, then=VIEW), "current" if m == current else "", C.G_GAUGE) for m in ("yes", "no", "unknown")]
    if args[0] in ("yes", "no", "unknown"): return [ui.R(f"Set Metered to {args[0]}", "", C.act("config-metered", uuid, args[0], then=VIEW), "", C.G_GAUGE)]
    return [ui.R("net config metered yes|no|unknown", "", USAGE, "", C.G_GAUGE)]
SETTINGS = {"ipv4": ipv4_row, "mac": mac_row, "mtu": mtu_row, "metered": metered_row}


def bare(st, block):
    live = state.nm_props(st.dev)
    live_get = lambda *keys: state.props_get(live, *keys)
    def combo(label, live_value, static_fallback=""):
        value = live_value or static_fallback or ("unreadable" if not live else "")
        return f"{label} · {value}" if value else label
    method, autoconnect = get(block, "ipv4.method"), get(block, "connection.autoconnect", "yes")
    method_label = "DHCP" if method == "auto" else "Static"
    ipv4 = combo(method_label, live_get("IP4.ADDRESS"), get(block, "ipv4.addresses"))
    raw_mac_mode = state.mac_of(block) or "preserve"
    mac_mode = raw_mac_mode.title() if raw_mac_mode in state.MAC_MODES else "Custom"
    mac = combo(mac_mode, live_get("GENERAL.HWADDR"))
    gateway = combo(method_label, live_get("IP4.GATEWAY"), get(block, "ipv4.gateway"))
    dns_value = combo(dns.bare_name(), live_get("IP4.DNS", "IP6.DNS"))
    mtu = state.mtu_of(block) or "Auto"
    flip = "no" if autoconnect == "yes" else "yes"
    return [ui.R("IPv4", "", {"fill": "net config ipv4 "}, ipv4, C.G_IP),
            ui.R("MAC Address", "", {"fill": "net config mac "}, mac, C.G_CHIP),
            ui.R("Gateway", "", {"fill": "net config ipv4 "}, gateway, C.G_ROUTER),
            ui.R("DNS", "", {"fill": "dns switch "}, dns_value, C.G_DNS),
            ui.R("Autoconnect", "", C.act("config-autoconnect", st.uuid, flip, then=VIEW), autoconnect, C.G_SYNC),
            ui.R("MTU", "", {"fill": "net config mtu "}, mtu, C.G_RULER),
            ui.R("Metered", "", {"fill": "net config metered "}, get(block, "connection.metered", "unknown"), C.G_GAUGE)]
def view(st, args):
    if st.problem: return [ui.R(f"Could not read the active connection: {st.problem}", "Enter reads it again", USAGE, "error", C.G_IP)]
    if not st.conn or not st.uuid: return [ui.R("No active connection", "connect to a network first", {"fill": "net wifi scan "}, "", C.G_IP)]
    props = state.profile_props([st.uuid], FIELDS)
    if st.uuid not in props: return [ui.R("Could not read the network configuration", "Enter reads it again", USAGE, "error", C.G_IP)]
    block = props[st.uuid]
    if args and args[0] in SETTINGS: return SETTINGS[args[0]](st.uuid, block, args[1:])
    return bare(st, block)
