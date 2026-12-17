# dns: Switch DNS (presets + your named servers), Add DNS, DNS Info, its own `dns` prefix bare commands.
import ipaddress, os, re, tempfile

import core as C
import ui

LABELS = {"mullvad": "Mullvad · DNS over TLS", "quad9": "Quad9 · DNS over TLS", "cloudflare": "Cloudflare · DNS over TLS",
          "router": "Router (DHCP) · UNENCRYPTED, this network sees every lookup"}
PRESET_NAME = {"mullvad": "Mullvad", "quad9": "Quad9", "cloudflare": "Cloudflare", "router": "Router"}
DOT, PLAIN = "DNS over TLS", "UNENCRYPTED, plain DNS"
PRESET_INFO = {"mullvad": (DOT, "194.242.2.2, 194.242.2.3", "base.dns.mullvad.net", "194.242.2.2, 194.242.2.3"),
               "quad9": (DOT, "9.9.9.9, 149.112.112.112", "dns.quad9.net", "9.9.9.9, 149.112.112.112"),
               "cloudflare": (DOT, "1.1.1.1, 1.0.0.1", "cloudflare-dns.com", "1.1.1.1, 1.0.0.1"), "router": (PLAIN, "from this network (DHCP)", "", "")}
ENTRY = re.compile(r"[0-9A-Fa-f:.]{2,45}(#[A-Za-z0-9.-]{1,253})?")
MAX_LABEL = 64
ADD_USAGE = "Add a DNS server: dns add <ip>[#tls-name] <name>"
VIEW = "dns switch "


# ═══ entries, the saved list (`<entry> <label>`), the mode in force
def dns_entry(s):
    if not ENTRY.fullmatch(s): return None
    ip, _, name = s.partition("#")
    try: addr = ipaddress.ip_address(ip)
    except ValueError: return None
    if addr.is_unspecified or addr.is_multicast: return None
    return ip, name
def entry_label(entry): return DOT if dns_entry(entry)[1] else PLAIN
def label_ok(s): return s.isprintable() and len(s) <= MAX_LABEL
def label_required(s): return s.isprintable() and 0 < len(s) <= MAX_LABEL
def read_list():
    try:
        with open(C.CUSTOM, encoding="utf-8") as f: return f.read().splitlines(), ""
    except FileNotFoundError: return [], ""
    except (OSError, ValueError) as e: return [], f"{C.CUSTOM}: {e}"
def custom_dns():
    lines, problem = read_list()
    out = []
    for l in lines:
        entry, _, label = l.strip().partition(" ")
        if dns_entry(entry) and label_ok(label): out.append((entry, label))
    return out, problem
def save_custom(lines):
    os.makedirs(os.path.dirname(C.CUSTOM), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(C.CUSTOM), prefix=".dns-custom.")
    with os.fdopen(fd, "w", encoding="utf-8") as f: f.write("".join(l + "\n" for l in lines))
    os.replace(tmp, C.CUSTOM)
def current():
    try:
        with open(C.PRESET, encoding="utf-8") as f: m = re.match(r"# preset: (\w+)(?: (\S+))?", f.readline())
    except FileNotFoundError: return "cloudflare", ""
    except (OSError, ValueError): return "unknown", ""
    if m and m.group(1) in LABELS: return m.group(1), ""
    if m and m.group(1) == "custom" and m.group(2) and dns_entry(m.group(2)): return "custom", m.group(2)
    return "unknown", ""
def name():
    cur, entry = current()
    if cur == "custom" and entry:
        label = next((l for e, l in custom_dns()[0] if e == entry), "")
        if label: return f"{label} · {entry_label(entry)}"
    return LABELS.get(cur) or (f"{entry} · {entry_label(entry)}" if entry else "unreadable preset file")
def bare_name():
    cur, entry = current()
    if cur == "custom" and entry:
        label = next((l for e, l in custom_dns()[0] if e == entry), "")
        return label or entry
    return PRESET_NAME.get(cur) or (entry or "unreadable preset file")
def current_server():
    s = resolved_status()
    return s.get("Global", {}).get("Current DNS Server", "") if s else "unreadable"
def summary_row(): return ui.R(bare_name(), "", {"fill": "dns info "}, current_server(), C.G_DNS)


# ═══ Switch DNS
def plain_note(mode): return "unencrypted" if mode == PLAIN else ""
def primary_server(key): return "DHCP" if key == "router" else PRESET_INFO[key][1].split(", ")[0]
def preset_row(key, in_use):
    mode, servers, tls, copy = PRESET_INFO[key]
    use = C.act("dns-use", key, then=VIEW)
    action = {"fill": "dns info "} if in_use else use
    entries = [{"title": "Use DNS", **use}] + ([ui.copy_entry("Copy Servers", copy)] if copy else [])
    return ui.R(PRESET_NAME[key], plain_note(mode), action, primary_server(key), C.G_CHECK if in_use else C.G_DNS, entries)
def custom_row(entry, label, in_use):
    ip, tls = dns_entry(entry)
    use = C.act("dns-use", "custom", entry, then=VIEW)
    action = {"fill": "dns info "} if in_use else use
    entries = [{"title": "Use DNS", **use}, {"title": "Remove from list", "run": C.me("--dns-remove", f"{entry} {label}") + C.reopen(VIEW)}, ui.copy_entry("Copy Server", entry)]
    return ui.R(label or entry, "" if tls else "unencrypted", action, ip, C.G_CHECK if in_use else C.G_DNS, entries)
def view(filt):
    filt = filt.lower()
    cur, cur_entry = current()
    saved, problem = custom_dns()
    out = [ui.R("Your DNS list is unreadable", problem, {"fill": VIEW}, "", C.G_DNS)] if problem else []
    rows = [(PRESET_NAME[k], preset_row(k, k == cur)) for k in LABELS] + [(label or entry, custom_row(entry, label, cur == "custom" and entry == cur_entry)) for entry, label in saved]
    matched = [r for title, r in rows if filt in title.lower()]
    if not matched and not out: return [ui.R(f'No DNS Server Matches "{filt}"', "", {"fill": VIEW}, "", C.G_DNS)]
    return out + matched + [ui.R("Add DNS Server", "", {"fill": "dns add "}, "dns add", C.G_DNS_ADD)]
def add_view(rest):
    ip_token, _, label = rest.strip().partition(" ")
    if not dns_entry(ip_token) or not label_required(label):
        return [ui.R(ADD_USAGE, "e.g. dns add 9.9.9.9#dns.quad9.net Quad9 (encrypted) or dns add 192.168.1.2 Pi-hole (plain)", {"fill": "dns add "}, "", C.G_DNS_ADD)]
    return [ui.R(f"Add {label} ({ip_token})", f"{entry_label(ip_token)} · saved to your list",
                 {"run": C.me("--dns-add", f"{ip_token} {label}") + C.reopen(VIEW)}, "", C.G_DNS_ADD)]


# ═══ `dns info`
def resolved_status():
    sections, cur, last = {}, None, ""
    for line in C.sh("resolvectl", "status").splitlines():
        if re.fullmatch(r"Global|Link \d+ \(.*\)", line): cur, last = sections.setdefault(line, {}), ""
        elif cur is not None and ": " in line:
            key, _, val = line.partition(": ")
            last = key.strip()
            cur[last] = val.strip()
        elif cur is not None and last and line.strip(): cur[last] += " " + line.strip()
    return sections
def info(dev):
    s = resolved_status()
    g, link = s.get("Global", {}), next((v for k, v in s.items() if dev and k.endswith(f"({dev})")), {})
    proto = g.get("Protocols", "")
    tls, sec = re.search(r"([+-])DNSOverTLS|DNSOverTLS=(\S+)", proto), re.search(r"DNSSEC=(\S+)", proto)
    over_tls = ({"+": "on", "-": "off"}.get(tls.group(1)) or tls.group(2)) if tls else ""
    each = lambda label, servers: [(label, one) for one in servers]
    return ui.info_page(C.G_DNS,
                        [("Mode", name()), ("Live status", "" if s else "resolvectl status unreadable")],
                        [("Current Server", g.get("Current DNS Server") or link.get("Current DNS Server", ""))] + each("Server", g.get("DNS Servers", "").split()),
                        each("Fallback", g.get("Fallback DNS Servers", "").split()),
                        [("DNS over TLS", over_tls), ("DNSSEC", sec.group(1) if sec else "")],
                        each("Link Server", link.get("DNS Servers", "").split()) + [("Search Domains", link.get("DNS Domain", ""))],
                        preview=False, split=True)


# ═══ `dns` bare commands
def commands(): return (("add", ui.R("Add DNS", "", {"fill": "dns add "}, "dns add", C.G_DNS_ADD)),
                        ("switch", ui.R("Switch DNS", "", {"fill": VIEW}, "dns switch", C.G_DNS_SWITCH)),
                        ("flush", ui.R("Flush DNS Cache", "", C.act("dns-flush", then="dns "), "dns flush", C.G_SYNC)))
def bare(prefix): return [row for key, row in commands() if key.startswith(prefix)]
def bare_rows(): return [summary_row()] + bare("")
