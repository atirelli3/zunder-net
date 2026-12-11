# net selftest: `net info`.
import router
from selftest_fx import U_CASA, U_OFFICE, bad, eq, ok, world


def fields(rows): return [(r["title"], r["hint"]) for r in rows]


def t_net_info_of_a_wifi_connection():
    with world() as fk: rows = router.build("info")
    eq(fields(rows), [("SSID", "Casa Rossi"), ("Type", "Wi-Fi"), ("IPv4", "10.0.0.5/24"), ("IPv4 Method", "DHCP"), ("Gateway", "10.0.0.1"),
                      ("DNS", "1.1.1.1, 1.0.0.1, 2606:4700:4700::1111"), ("IPv6", "fe80::1/64"), ("MAC", "AA:BB:CC:DD:EE:FF"), ("MTU", "1500"), ("Signal", "73%"),
                      ("Security", "WPA2"), ("Channel", "36 · 5180 MHz"), ("Rate", "1170 Mbit/s"), ("BSSID", "AA:BB:CC:00:00:02")],
       "one row per fact, the in-use access point, empty facts skipped, the first IPv4 method line, no Device/Network rows (single-panel mockup)")
    gateway = next(r for r in rows if r["title"] == "Gateway")
    eq({k: v for k, v in gateway.items() if k != "actions"}, {"title": "Gateway", "subtitle": "", "glyph": chr(0xF11E2), "hint": "10.0.0.1",
                                                             "action": {"copy": "10.0.0.1"}}, "Enter copies the value, no colon-joined title, no preview")
    assert "preview" not in gateway, "single panel: no side preview"
    eq([a["title"] for a in gateway["actions"]], ["Copy Gateway", "Copy All"])
    eq(gateway["actions"][0], {"title": "Copy Gateway", "copy": "10.0.0.1"})
    everything = gateway["actions"][1]["copy"]
    eq(everything, "SSID        : Casa Rossi\nType        : Wi-Fi\n\nIPv4        : 10.0.0.5/24\nIPv4 Method : DHCP\nGateway     : 10.0.0.1\n"
                   "DNS         : 1.1.1.1, 1.0.0.1, 2606:4700:4700::1111\nIPv6        : fe80::1/64\n\nMAC         : AA:BB:CC:DD:EE:FF\nMTU         : 1500\n\n"
                   "Signal      : 73%\nSecurity    : WPA2\nChannel     : 36 · 5180 MHz\nRate        : 1170 Mbit/s\nBSSID       : AA:BB:CC:00:00:02")
    wifi = next(c for c in fk.calls if c[3:5] == ("IN-USE,SSID,BSSID,CHAN,FREQ,RATE,SIGNAL,SECURITY,MODE", "device"))
    eq(wifi[-4:], ("ifname", "wlan0", "--rescan", "no"), "reading the access point never triggers a scan")


def t_net_info_of_an_ethernet_connection():
    active = ok(f"Office LAN:{U_OFFICE}:802-3-ethernet:eth0\n")
    with world(active=active): rows = router.build("info")
    assert ("Type", "Wired") in fields(rows) and not any(t[0].startswith(("Signal", "BSSID", "Wi-Fi")) for t in fields(rows)), "no Wi-Fi facts on a wired connection"
    eq(next(r for r in rows if r["title"] == "Type")["glyph"], chr(0xF0200), "Type's glyph follows the connection kind")


def t_net_info_rows_carry_a_meaning_specific_glyph():
    with world(): rows = router.build("info")
    glyph = {r["title"]: r["glyph"] for r in rows}
    eq(glyph["SSID"], chr(0xF0EFE))
    eq(glyph["Type"], chr(0xF05A9), "a Wi-Fi connection's Type matches the Wi-Fi glyph")
    eq(glyph["IPv4"], chr(0xF0A5F))
    eq(glyph["IPv6"], chr(0xF0A5F), "IPv4 and IPv6 intentionally share the one IP glyph")
    eq(glyph["IPv4 Method"], chr(0xF0493))
    eq(glyph["Gateway"], chr(0xF11E2))
    eq(glyph["DNS"], chr(0xF01D6))
    eq(glyph["MAC"], chr(0xF061A))
    eq(glyph["MTU"], chr(0xF046D))
    eq(glyph["Signal"], chr(0xF04A2))
    eq(glyph["Security"], chr(0xF099D))
    eq(glyph["Channel"], chr(0xF043B))
    eq(glyph["Rate"], chr(0xF04C5))
    eq(glyph["BSSID"], chr(0xF0469))
    non_ip = {k: v for k, v in glyph.items() if k not in ("IPv4", "IPv6")}
    eq(len(set(non_ip.values())), len(non_ip), "every other field gets its own distinct glyph")


def t_net_info_failures_are_rows():
    with world(active=ok(f"lo:{U_CASA}:loopback:lo\n")): rows = router.build("info")
    eq((rows[0]["title"], rows[0]["subtitle"], rows[0]["action"]), ("No active connection", "connect to a network first", {"fill": "net wifi scan "}))
    with world(networking=ok("disabled\n"), active=ok("")): eq(router.build("info")[0]["subtitle"], "networking is off")
    with world(wlan_show=bad("x"), wifi=ok(""), method=ok("")): rows = router.build("info")
    eq(fields(rows), [("SSID", "Casa Rossi"), ("Type", "Wi-Fi"), ("Details", "nmcli device show failed"), ("Wi-Fi", "access point not listed")],
       "failed reads say so and Wi-Fi is never relabelled Wired")
    eq({r["glyph"] for r in rows if r["title"] in ("Details", "Wi-Fi")}, {chr(0xF05D6)}, "both error-indicator rows share the alert glyph")


def t_static_method_and_domains():
    with world(method=ok("manual\n"), wlan_show=ok("IP4.ADDRESS[1]:10.0.0.5/24\nIP4.DOMAIN[1]:lan\nIP4.DOMAIN[2]:corp\n")): rows = router.build("info")
    assert ("IPv4 Method", "static") in fields(rows) and ("Domains", "lan, corp") in fields(rows), fields(rows)
    eq(next(r for r in rows if r["title"] == "Domains")["glyph"], chr(0xF01D7))
    with world(method=ok("shared\n")): assert ("IPv4 Method", "shared") in fields(router.build("info"))


def t_net_info_access_point_read_failure_is_not_reported_as_unlisted():
    with world(wifi=bad("scan denied")): rows = router.build("info")
    assert ("Wi-Fi", "access point read failed: scan denied") in fields(rows), fields(rows)
    with world(wifi=ok("")): assert ("Wi-Fi", "access point not listed") in fields(router.build("info"))
