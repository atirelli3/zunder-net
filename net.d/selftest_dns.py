# dns selftest: `dns switch` (DNS Servers), `dns add`, `dns info`, the entry parser, the saved list file (`<entry> <label>`).
import os

import core as C
import dns
import router
from selftest_fx import U_CASA, bad, eq, ok, world

DNS = "; /z/zunder show 'dns switch '"
QUAD = "9.9.9.9#dns.quad9.net"


def titles(rows): return [r["title"] for r in rows]
def by(rows, title): return next(r for r in rows if r["title"] == title)
def fields(rows): return [(r["title"], r["hint"]) for r in rows]


def t_dns_view_rows_and_actions():
    with world(custom=f"{QUAD} My Quad9\n192.168.1.2 Pi-hole\n") as fk: rows = router.build_dns("switch")
    eq(titles(rows), ["Mullvad", "Quad9", "Cloudflare", "Router", "My Quad9", "Pi-hole", "Add DNS Server"],
       "bare provider/label names; custom servers trail the presets, Add DNS Server trails the list")
    cf = by(rows, "Cloudflare")
    eq((cf["action"], cf["glyph"], cf["subtitle"]), ({"fill": "dns info "}, chr(0xF05E0), ""), "the in-use preset opens info instead of switching, no 'in use' text")
    assert not fk.calls, "the DNS view reads files only"


def t_switch_filter_is_case_insensitive():
    with world(): rows = router.build_dns("switch Quad")
    assert any("Quad9" in t for t in titles(rows)), titles(rows)


def t_switch_filter_matches_the_displayed_title_not_a_stale_label():
    with world(): rows = router.build_dns("switch tls")
    eq(titles(rows), ['No DNS Server Matches "tls"'], "none of the displayed titles contain 'tls' anymore, so the filter must not match it either")


def t_preset_rows_carry_hint_and_ctrl_k():
    with world(): rows = router.build_dns("switch")
    quad = by(rows, "Quad9")
    eq((quad["subtitle"], quad["hint"], quad["glyph"], quad["action"]), ("", "9.9.9.9", chr(0xF01D6), {"run": f"/p/net --act dns-use quad9{DNS}"}))
    eq(quad["actions"], [{"title": "Use DNS", "run": f"/p/net --act dns-use quad9{DNS}"}, {"title": "Copy Servers", "copy": "9.9.9.9, 149.112.112.112"}])
    mullvad = by(rows, "Mullvad")
    eq((mullvad["subtitle"], mullvad["hint"]), ("", "194.242.2.2"))
    eq([a["title"] for a in mullvad["actions"]], ["Use DNS", "Copy Servers"], "Mullvad now shows its real servers, so Copy Servers appears")
    router_row = by(rows, "Router")
    eq((router_row["subtitle"], router_row["hint"]), ("unencrypted", "DHCP"))
    eq([a["title"] for a in router_row["actions"]], ["Use DNS"], "DHCP has no fixed server to copy")
    assert "preview" not in quad and "preview" not in mullvad and "preview" not in router_row, "single-panel: no preview field"


def t_custom_rows_carry_hint_and_ctrl_k():
    with world(custom=f"{QUAD} My Quad9\n192.168.1.2 Pi-hole\n"): rows = router.build_dns("switch")
    q, plain = by(rows, "My Quad9"), by(rows, "Pi-hole")
    eq((q["subtitle"], q["hint"], q["action"]), ("", "9.9.9.9", {"run": f"/p/net --act dns-use custom '{QUAD}'{DNS}"}))
    eq(q["actions"], [{"title": "Use DNS", "run": f"/p/net --act dns-use custom '{QUAD}'{DNS}"}, {"title": "Remove from list", "run": f"/p/net --dns-remove '{QUAD} My Quad9'{DNS}"},
                      {"title": "Copy Server", "copy": QUAD}])
    eq((plain["subtitle"], plain["hint"]), ("unencrypted", "192.168.1.2"))
    assert "preview" not in q and "preview" not in plain


def t_custom_entry_with_no_label_falls_back_to_its_ip():
    with world(custom="192.168.1.2\n"): rows = router.build_dns("switch")
    assert "192.168.1.2" in titles(rows), "a bare entry with no label is never silently dropped"


def t_custom_entry_in_use_shows_a_check_and_opens_info():
    with world(preset=f"# preset: custom {QUAD}\n[Resolve]\n", custom=f"{QUAD} My Quad9\n8.8.8.8 Google\n"): rows = router.build_dns("switch")
    cur = by(rows, "My Quad9")
    eq((cur["glyph"], cur["action"], cur["subtitle"]), (chr(0xF05E0), {"fill": "dns info "}, ""))
    assert "Google" in titles(rows)


def t_unreadable_list_is_a_row():
    with world():
        os.mkdir(C.CUSTOM)
        rows = router.build_dns("switch")
    eq(titles(rows)[0], "Your DNS list is unreadable")


def t_dns_add_view():
    with world(): rows = router.build_dns(f"add {QUAD} Quad9")
    eq(titles(rows), [f"Add Quad9 ({QUAD})"])
    eq((rows[0]["subtitle"], rows[0]["glyph"], rows[0]["action"]), ("DNS over TLS · saved to your list", chr(0xF041A), {"run": f"/p/net --dns-add '{QUAD} Quad9'{DNS}"}))
    with world(): rows = router.build_dns("add 192.168.1.2 Pi-hole")
    eq((titles(rows), rows[0]["subtitle"]), (["Add Pi-hole (192.168.1.2)"], "UNENCRYPTED, plain DNS · saved to your list"))
    for bad_rest in (QUAD, "", "9.9.9 Quad9", "0.0.0.0 x", "1.1.1.1#x;rm name", "1.1.1.1 "):
        with world(): rows = router.build_dns(f"add {bad_rest}")
        eq((titles(rows), rows[0]["action"]), (["Add a DNS server: dns add <ip>[#tls-name] <name>"], {"fill": "dns add "}), bad_rest)
    with world(): rows = router.build_dns("add 1.1.1.1#a b Quad9")
    eq(titles(rows), ["Add b Quad9 (1.1.1.1#a)"], "only the first space separates the ip token from the (possibly multi-word) label")


def t_dns_entry_parser():
    eq(dns.dns_entry("9.9.9.9"), ("9.9.9.9", ""))
    eq(dns.dns_entry(QUAD), ("9.9.9.9", "dns.quad9.net"))
    assert dns.dns_entry("2620:fe::fe#dns.quad9.net") and dns.dns_entry("::1")
    for bad_entry in ("0.0.0.0", "::", "224.0.0.1", "9.9.9", "fe80::1%x\nDNSOverTLS=no", "1.1.1.1#a b", "1.1.1.1#x;rm", "1.1.1.1 8.8.8.8", "", "#name"):
        assert not dns.dns_entry(bad_entry), bad_entry
    eq(C.split_t(r"a\:b:c\\:d"), ["a:b", "c\\", "d"])
    eq(C.split_t("x"), ["x"])


def t_cloudflare_preset_hint_when_another_is_current():
    with world(preset="# preset: quad9\n"): rows = router.build_dns("switch")
    cf = by(rows, "Cloudflare")
    eq((cf["subtitle"], cf["hint"]), ("", "1.1.1.1"))
    eq(cf["actions"], [{"title": "Use DNS", "run": f"/p/net --act dns-use cloudflare{DNS}"}, {"title": "Copy Servers", "copy": "1.1.1.1, 1.0.0.1"}])


def t_unreadable_list_row_text():
    with world():
        os.mkdir(C.CUSTOM)
        r = router.build_dns("switch")[0]
        assert r["subtitle"].startswith(C.CUSTOM + ": "), r["subtitle"]
    eq((r["action"], r["glyph"], r["hint"]), ({"fill": "dns switch "}, chr(0xF01D6), ""))


def t_add_usage_text():
    with world(): r = router.build_dns("add")[0]
    eq((r["subtitle"], r["glyph"]), ("e.g. dns add 9.9.9.9#dns.quad9.net Quad9 (encrypted) or dns add 192.168.1.2 Pi-hole (plain)", chr(0xF041A)))


def t_dns_flush_row():
    with world(): rows = router.build_dns("flush")
    eq(titles(rows), ["Flush DNS Cache"])
    eq((rows[0]["subtitle"], rows[0]["hint"], rows[0]["action"]), ("", "dns flush", {"run": "/p/net --act dns-flush; /z/zunder show 'dns '"}))


def t_dns_bare_and_prefix_filtering():
    with world(): rows = router.build_dns("")
    eq(titles(rows), ["Cloudflare", "Add DNS", "Switch DNS", "Flush DNS Cache"])
    eq(rows[0]["hint"], "1.1.1.1#cloudflare-dns.com", "the STATUS row's hint is the live current server, not a fixed label")
    with world(): eq(titles(router.build_dns("swi")), ["Switch DNS"])
    with world(): eq(titles(router.build_dns("zzz")), ['No dns command matches "zzz"'])
    with world(resolved=ok("")): eq(router.build_dns("")[0]["hint"], "unreadable", "a failed resolvectl is distinct from a genuinely empty field")


def t_missing_preset_file_matches_the_project_baseline_not_a_stale_default():
    # a fresh install has never run dns-preset: current() must report whatever
    # dns-privacy.conf actually ships as baseline (Cloudflare since 2026-12-16),
    # not a stale pre-flip literal.
    with world(preset=None): rows = router.build_dns("")
    eq(rows[0]["title"], "Cloudflare", "the FileNotFoundError fallback must track the real systemd-resolved baseline")


def t_bare_name_does_not_split_on_a_label_that_contains_the_separator():
    with world(preset=f"# preset: custom {QUAD}\n[Resolve]\n", custom=f"{QUAD} My · Server\n"):
        eq(router.build_dns("")[0]["title"], "My · Server", "a custom label containing the ' · ' join text must not be truncated")


def t_unreadable_preset_file_does_not_break_the_view():
    # no row in `switch` claims any preset is in use when the preset file itself can't be read
    # (nothing silently marked current); `dns info` still reports it explicitly.
    with world() as fk:
        os.remove(C.PRESET)
        os.mkdir(C.PRESET)
        rows = router.build_dns("switch")
    eq((titles(rows)[0], len(rows)), ("Mullvad", 5))
    assert not any(r["glyph"] == chr(0xF05E0) for r in rows), "nothing is marked in-use when the preset file is unreadable"
    with world(preset=None) as fk:
        open(C.PRESET, "wb").write(b"# preset: \xff\xfe\n")
        eq(titles(router.build_dns("switch"))[0], "Mullvad")
        eq(router.build_dns("info")[0]["hint"], "unreadable preset file")


def t_unusable_preset_headers():
    for header in ("garbage\n", "", "# preset: custom\n", "# preset: custom 0.0.0.0\n", "# preset: custom 1.1.1.1x#\n"):
        with world(preset=header):
            rows = router.build_dns("switch")
            eq(titles(rows)[0], "Mullvad", repr(header))
            assert not any(r["glyph"] == chr(0xF05E0) for r in rows), repr(header)
    # a valid-but-unsaved active custom entry has no row to mark in-use (it isn't in the saved list)
    with world(preset="# preset: custom 1.1.1.1\n"):
        rows = router.build_dns("switch")
        eq(titles(rows)[0], "Mullvad")
        assert not any(r["glyph"] == chr(0xF05E0) for r in rows)


def t_dns_info():
    with world(custom=f"{QUAD} Quad9\n"): rows = router.build_dns("info")
    eq(fields(rows), [("Mode", "Cloudflare · DNS over TLS"), ("Current Server", "1.1.1.1#cloudflare-dns.com"),
                      ("Server", "1.1.1.1#cloudflare-dns.com"), ("Server", "1.0.0.1#cloudflare-dns.com"), ("Fallback", "9.9.9.9#dns.quad9.net"),
                      ("DNS over TLS", "on"), ("DNSSEC", "allow-downgrade/supported"),
                      ("Link Server", "172.31.20.254"), ("Link Server", "8.8.8.8"), ("Link Server", "8.8.4.4"), ("Search Domains", "lan")],
       "the key is the title, the value is the hint (right-aligned, no colon, no 'copy' word); the saved list is not echoed here (mockup drops that group)")
    eq({(r["glyph"], r["subtitle"]) for r in rows}, {(chr(0xF01D6), "")})
    assert all(r["action"] == {"copy": r["hint"]} for r in rows), "Enter still copies the shown value"
    assert not any("preview" in r for r in rows), "single-panel: dns info has no preview field"
    eq([a["title"] for a in rows[0]["actions"]], ["Copy Mode", "Copy All"])
    with world(resolved=ok("")): rows = router.build_dns("info")
    eq(fields(rows), [("Mode", "Cloudflare · DNS over TLS"), ("Live status", "resolvectl status unreadable")])
    text = "Global\n         Protocols: DNSOverTLS=opportunistic\n\nLink 3 (wlan0)\nCurrent DNS Server: 8.8.8.8\n"
    with world(resolved=ok(text)): rows = router.build_dns("info")
    eq(fields(rows), [("Mode", "Cloudflare · DNS over TLS"), ("Current Server", "8.8.8.8"), ("DNS over TLS", "opportunistic")], "an opportunistic setting and a link-only server still show")
    with world(active=ok(f"lo:{U_CASA}:loopback:lo\n")): eq(fields(router.build_dns("info"))[1][0], "Current Server")


def t_dns_info_variants():
    text = "Global\nstray line\n         Protocols: -DNSOverTLS\n   DNS Servers: 1.1.1.1\n                8.8.8.8\n"
    with world(resolved=ok(text), custom="9.9.9.9 x\n1.1.1.1#cloudflare-dns.com y\n"): rows = router.build_dns("info")
    eq(fields(rows), [("Mode", "Cloudflare · DNS over TLS"), ("Server", "1.1.1.1"), ("Server", "8.8.8.8"), ("DNS over TLS", "off")],
       "the saved custom list no longer leaks into dns info (dropped per the mockup; still managed from dns switch/add)")
