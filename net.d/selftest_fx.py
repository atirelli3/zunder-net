# net selftest fixtures: sanitized `nmcli -t` / `resolvectl` output shaped like the X1's, and a fake system that answers by argv prefix.
import contextlib, tempfile
from pathlib import Path

import core as C

SELF, ZUNDER = "/p/net", "/z/zunder"
U_CASA, U_CAFE, U_OLD, U_LOBBY, U_OFFICE, U_WIRED1 = (f"00000000-0000-4000-8000-00000000000{n}" for n in range(1, 7))
WIFI_FIELDS = "IN-USE,SSID,BSSID,CHAN,FREQ,RATE,SIGNAL,SECURITY,MODE"
CONN_FIELDS = "NAME,UUID,TYPE,DEVICE,STATE,TIMESTAMP"

WIFI = "\n".join([
    r" :Cafe Libero:AA\:BB\:CC\:00\:00\:01:6:2437 MHz:130 Mbit/s:41:WPA2:Infra",
    r"*:Casa Rossi:AA\:BB\:CC\:00\:00\:02:36:5180 MHz:1170 Mbit/s:73:WPA2:Infra",
    r" :Bar\: Cafe:AA\:BB\:CC\:00\:00\:03:11:2462 MHz:54 Mbit/s:30::Infra",
    r" :Studio 5G:AA\:BB\:CC\:00\:00\:04:149:5745 MHz:540 Mbit/s:55:WPA3:Infra",
    r":Casa Rossi:AA\:BB\:CC\:00\:00\:05:1:2412 MHz:130 Mbit/s:22:WPA2:Infra",
    r" ::AA\:BB\:CC\:00\:00\:06:6:2437 MHz:65 Mbit/s:18:WPA2 WPA3:Infra",
    r" :Dash Net:AA\:BB\:CC\:00\:00\:07:3:2422 MHz:54 Mbit/s:12:--:Infra"]) + "\n"
CONN = "\n".join([
    f"Casa Rossi:{U_CASA}:802-11-wireless:wlan0:activated:1794384272",
    "lo:00000000-0000-4000-8000-0000000000aa:loopback:lo:activated:1794384269",
    f"Cafe Libero:{U_CAFE}:802-11-wireless:::1793744754",
    f"Old Hotel:{U_OLD}:802-11-wireless:::1794266423",
    rf"Hotel\: Lobby:{U_LOBBY}:802-11-wireless:wlan0:activating:1794000000",
    f"Office LAN:{U_OFFICE}:802-3-ethernet:eth0:activated:1794390000",
    f"Wired connection 1:{U_WIRED1}:802-3-ethernet:::0"]) + "\n"
ACTIVE = f"Casa Rossi:{U_CASA}:802-11-wireless:wlan0\nlo:00000000-0000-4000-8000-0000000000aa:loopback:lo\n"
DEVICES = "wlan0:wifi:connected\nlo:loopback:connected (externally)\np2p-dev-wlan0:wifi-p2p:disconnected\neth0:ethernet:disconnected\nenp9s0:ethernet:unavailable\n"
WLAN_SHOW = "\n".join([r"GENERAL.DEVICE:wlan0", "GENERAL.TYPE:wifi", r"GENERAL.HWADDR:AA\:BB\:CC\:DD\:EE\:FF", "GENERAL.MTU:1500", "IP4.ADDRESS[1]:10.0.0.5/24",
                       "IP4.GATEWAY:10.0.0.1", "IP4.DNS[1]:1.1.1.1", "IP4.DNS[2]:1.0.0.1", r"IP6.DNS[1]:2606\:4700\:4700\:\:1111", r"IP6.ADDRESS[1]:fe80\:\:1/64", "IP6.GATEWAY:"]) + "\n"
ETH_SHOW = "GENERAL.DEVICE:eth0\nGENERAL.TYPE:ethernet\nIP4.ADDRESS[1]:10.0.0.7/24\nIP4.GATEWAY:10.0.0.1\nIP4.DNS[1]:10.0.0.1\nIP4.DNS[2]:8.8.8.8\n"
RESOLVED = """Global
           Protocols: LLMNR=resolve mDNS=resolve +DNSOverTLS
                      DNSSEC=allow-downgrade/supported
    resolv.conf mode: stub
  Current DNS Server: 1.1.1.1#cloudflare-dns.com
         DNS Servers: 1.1.1.1#cloudflare-dns.com 1.0.0.1#cloudflare-dns.com
Fallback DNS Servers: 9.9.9.9#dns.quad9.net
          DNS Domain: ~.

Link 2 (eth0)
    Current Scopes: none
     Default Route: no

Link 3 (wlan0)
    Current Scopes: DNS LLMNR/IPv4
         Protocols: +DefaultRoute LLMNR=resolve mDNS=resolve +DNSOverTLS
                    DNSSEC=allow-downgrade/supported
Current DNS Server: 8.8.8.8
       DNS Servers: 172.31.20.254 8.8.8.8 8.8.4.4
        DNS Domain: lan
     Default Route: yes
"""


def ok(out=""): return C.Result(0, out, "")
def bad(err="boom"): return C.Result(1, "", err)
def eq(got, want, why=""): assert got == want, f"{why}\n got  {got!r}\n want {want!r}"


class Fake:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, *argv, **kw):
        self.calls.append(argv)
        for key, res in self.answers:
            if argv[:len(key)] == key: return res
        raise AssertionError(f"unexpected command: {argv}")

    def ran(self, *prefix): return any(c[:len(prefix)] == prefix for c in self.calls)


def nmcli(*args): return ("nmcli",) + args
def answers(**over):
    base = {"networking": ok("enabled\n"), "radio": ok("enabled\n"), "active": ok(ACTIVE), "devices": ok(DEVICES), "wifi": ok(WIFI), "conn": ok(CONN),
            "method": ok("auto\n"), "wlan_show": ok(WLAN_SHOW), "eth_show": ok(ETH_SHOW), "resolved": ok(RESOLVED)}
    base.update(over)
    return [(nmcli("networking"), base["networking"]), (nmcli("radio", "wifi"), base["radio"]),
            (nmcli("-t", "-f", "NAME,UUID,TYPE,DEVICE", "connection", "show", "--active"), base["active"]),
            (nmcli("-t", "-f", "DEVICE,TYPE,STATE", "device", "status"), base["devices"]),
            (nmcli("-t", "-f", WIFI_FIELDS, "device", "wifi", "list"), base["wifi"]),
            (nmcli("-t", "-f", CONN_FIELDS, "connection", "show"), base["conn"]),
            (nmcli("-g", "ipv4.method", "connection", "show", "id"), base["method"]),
            (nmcli("-t", "device", "show", "wlan0"), base["wlan_show"]), (nmcli("-t", "device", "show", "eth0"), base["eth_show"]),
            (("resolvectl", "status"), base["resolved"])]


@contextlib.contextmanager
def world(preset="# preset: cloudflare\n", custom=None, **over):
    keep = {n: getattr(C, n) for n in ("run", "SELF", "ZUNDER", "PRESET", "CUSTOM")}
    with tempfile.TemporaryDirectory(prefix="net-st-") as d:
        root = Path(d)
        fk = Fake(over.pop("extra", []) + answers(**over))
        C.run, C.SELF, C.ZUNDER = fk, SELF, ZUNDER
        C.PRESET, C.CUSTOM = str(root / "preset.conf"), str(root / "dns-custom")
        if preset is not None: (root / "preset.conf").write_text(preset)
        if custom is not None: (root / "dns-custom").write_text(custom)
        try: yield fk
        finally:
            for n, v in keep.items(): setattr(C, n, v)
