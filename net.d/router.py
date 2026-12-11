# net router: the keyword model of obs/nv. An empty query = the bare view, a partial word = the commands it prefixes, an exact keyword = that view only.
import config
import core as C
import dns
import known
import overview as O
import state
import ui
import wifi


def toggle_or_no_match(st, name, word, q):
    return O.toggle_row(st, name, word) or O.no_match(q)
def build(raw):
    words = raw.strip().lower().split()
    kw, sub = (words + ["", ""])[:2]
    st, err = state.read()
    if st is None: return [ui.R("NetworkManager is not answering", err, {"fill": "net "}, "", C.G_NET)]
    if kw in ("on", "off") and len(words) == 1: return toggle_or_no_match(st, "net-toggle", kw, kw)
    if kw == "wifi" and sub in ("on", "off") and len(words) == 2: return toggle_or_no_match(st, "wifi-toggle", sub, f"wifi {sub}")
    if kw == "wifi" and (sub == "scan" or len(words) == 1): return wifi.view(st, " ".join(words[2 if sub == "scan" else 1:]))
    if kw == "known": return known.view(" ".join(words[1:]))
    if kw == "config": return config.view(st, words[1:])
    if kw == "info" and len(words) == 1: return O.net_info(st)
    return O.bare(st, " ".join(words))


def dns_command_or_no_match(word, q):
    found = dns.bare(word)
    return found or [ui.R(f'No dns command matches "{q}"', "", {"fill": "dns "}, "", C.G_DNS)]
def build_dns(raw):
    words = raw.strip().lower().split()
    kw = words[0] if words else ""
    rest = " ".join(raw.split()[1:])
    if kw == "switch": return dns.view(rest)
    if kw == "add": return dns.add_view(rest)
    if kw == "info" and len(words) == 1: return dns.info(state.active()[0][2])
    if not kw: return dns.bare_rows()
    return dns_command_or_no_match(kw, kw)
