# net config selftest: `net config [key value]` on the connected profile's IPv4/MAC/Gateway/Autoconnect/MTU/Metered
# + a DNS row crossing into the `dns` plugin, single-panel (label left, value right).
import config
import router
from selftest_fx import U_CASA, bad, eq, ok, world

VIEW = "net config "


def titles(rows): return [r["title"] for r in rows]
def nmcli(*args): return ("nmcli",) + args
def props_call(): return nmcli("-t", "-f", f"connection.uuid,{config.FIELDS}", "connection", "show", "uuid", U_CASA)
def block(**kw):
    fields = {"ipv4.method": "auto", "ipv4.addresses": "", "ipv4.gateway": "", "802-11-wireless.cloned-mac-address": "", "802-3-ethernet.cloned-mac-address": "",
              "802-11-wireless.mtu": "auto", "802-3-ethernet.mtu": "auto", "connection.autoconnect": "yes", "connection.metered": "unknown"}
    fields.update(kw)
    return "\n".join([f"connection.uuid:{U_CASA}"] + [f"{k}:{v}" for k, v in fields.items()]) + "\n"


def t_bare_view_seven_rows_dhcp_defaults():
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config")
    eq(titles(rows), ["IPv4", "MAC Address", "Gateway", "DNS", "Autoconnect", "MTU", "Metered"])
    eq([r["hint"] for r in rows], ["DHCP · 10.0.0.5/24", "Preserve · AA:BB:CC:DD:EE:FF", "DHCP · 10.0.0.1",
                                   "Cloudflare · 1.1.1.1, 1.0.0.1, 2606:4700:4700::1111", "yes", "Auto", "unknown"],
       "method/mode from the saved profile, the actual value from the live device")
    eq(rows[0]["action"], {"fill": "net config ipv4 "})
    eq(rows[1]["action"], {"fill": "net config mac "})
    eq(rows[2]["action"], {"fill": "net config ipv4 "}, "Gateway edits through the same static-IP command (nmcli bundles gateway with address)")
    eq(rows[3]["action"], {"fill": "dns switch "}, "DNS crosses into the dns plugin's own switch screen")
    eq(rows[5]["action"], {"fill": "net config mtu "})
    eq(rows[6]["action"], {"fill": "net config metered "})


def t_gateway_prefers_the_live_value_over_the_static_property():
    # ipv4.gateway is a static per-profile property that can be stale (not cleared just because the method
    # flipped back to auto some other way) - when a live gateway IS available it must win over it.
    with world(extra=[(props_call(), ok(block(**{"ipv4.gateway": "192.168.99.99"})))]): rows = router.build("config")
    eq(rows[2]["hint"], "DHCP · 10.0.0.1", "the live gateway is shown, not the (possibly stale) static ipv4.gateway value")


def t_ipv4_and_gateway_fall_back_to_the_static_value_when_live_is_silent():
    # a live read that succeeds but simply has no IP4.ADDRESS/IP4.GATEWAY yet (e.g. right after a change,
    # before NetworkManager finishes applying it) must still show the saved static value, not go blank.
    sparse_live = ok("GENERAL.DEVICE:wlan0\n")
    with world(wlan_show=sparse_live, extra=[(props_call(), ok(block(**{"ipv4.method": "manual", "ipv4.addresses": "192.168.1.50/24",
                                                                         "ipv4.gateway": "192.168.1.1"})))]):
        rows = router.build("config")
    eq(rows[0]["hint"], "Static · 192.168.1.50/24", "falls back to the saved static address")
    eq(rows[2]["hint"], "Static · 192.168.1.1", "falls back to the saved static gateway")


def t_live_read_failure_is_shown_not_hidden():
    # a TOTAL nm_props failure (nmcli errors, empty result) is a real problem worth surfacing - unlike a
    # merely-empty-so-far field, it must never look identical to "nothing to show yet".
    with world(wlan_show=bad("device vanished"), extra=[(props_call(), ok(block()))]): rows = router.build("config")
    eq(rows[0]["hint"], "DHCP · unreadable")
    eq(rows[1]["hint"], "Preserve · unreadable")
    eq(rows[2]["hint"], "DHCP · unreadable")
    eq(rows[3]["hint"], "Cloudflare · unreadable")


def t_mac_mode_falls_back_to_custom_for_a_literal_mac_address():
    # mac_of(block) returns whatever the raw cloned-mac-address property holds - if someone set a literal
    # MAC (not one of the 5 named modes) outside this app, the label must say "Custom", never echo that
    # raw address as if it were a mode name sitting right next to the live MAC it already shows.
    with world(extra=[(props_call(), ok(block(**{"802-11-wireless.cloned-mac-address": "02:11:22:33:44:55"})))]): rows = router.build("config")
    eq(rows[1]["hint"], "Custom · AA:BB:CC:DD:EE:FF")


def t_autoconnect_row_toggles_directly():
    with world(extra=[(props_call(), ok(block(**{"connection.autoconnect": "no"})))]): rows = router.build("config")
    auto = rows[4]
    eq((auto["title"], auto["hint"]), ("Autoconnect", "no"))
    eq(auto["action"], {"run": f"/p/net --act config-autoconnect {U_CASA} yes; /z/zunder show 'net config '"})


def t_static_ipv4_and_gateway_and_mac_and_mtu_shown_when_set():
    with world(extra=[(props_call(), ok(block(**{"ipv4.method": "manual", "ipv4.addresses": "192.168.1.50/24", "ipv4.gateway": "192.168.1.1",
                                                  "802-11-wireless.cloned-mac-address": "random", "802-11-wireless.mtu": "1350"})))]):
        rows = router.build("config")
    eq(rows[0]["hint"], "Static · 10.0.0.5/24", "the label reflects the saved method, the address is the live one in effect")
    eq(rows[1]["hint"], "Random · AA:BB:CC:DD:EE:FF", "the label reflects the saved mode, the address is the live one in effect")
    eq(rows[2]["hint"], "Static · 10.0.0.1")
    eq(rows[5]["hint"], "1350")


def t_no_active_connection():
    with world(active=ok("")): rows = router.build("config")
    eq((titles(rows), rows[0]["action"]), (["No active connection"], {"fill": "net wifi scan "}))


def t_problem_row():
    with world(active=bad("denied")): rows = router.build("config")
    eq(rows[0]["title"], "Could not read the active connection: denied")


def t_ipv4_no_args_offers_dhcp_switch_and_static_usage():
    # the bug this guards: typing just "net config ipv4 " (no further text) used to silently fall back
    # to the bare 7-row list - Enter on IPv4 looked like it did nothing at all.
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config ipv4")
    eq(titles(rows), ["Switch to DHCP", "net config ipv4 dhcp | <address/prefix> <gateway>"])
    eq((rows[0]["hint"], rows[0]["action"]), ("current", {"run": f"/p/net --act config-ipv4 {U_CASA} dhcp; /z/zunder show 'net config '"}), "already on DHCP")
    with world(extra=[(props_call(), ok(block(**{"ipv4.method": "manual", "ipv4.addresses": "192.168.1.50/24"})))]): rows = router.build("config ipv4")
    eq(rows[0]["hint"], "", "static mode: DHCP is not current")


def t_mac_no_args_lists_every_mode():
    with world(extra=[(props_call(), ok(block(**{"802-11-wireless.cloned-mac-address": "random"})))]): rows = router.build("config mac")
    eq(titles(rows), [f"Set MAC address to {m}" for m in ("preserve", "permanent", "random", "stable", "default")])
    eq([r["hint"] for r in rows], ["", "", "current", "", ""])
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config mac")
    eq([r["hint"] for r in rows], ["current", "", "", "", ""], "an unset MAC means preserve (the bare view's own 'Default (preserve)' label)")


def t_mtu_no_args_offers_auto_and_usage():
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config mtu")
    eq(titles(rows), ["Set MTU to Auto", "net config mtu auto|<576-9000>"])
    eq(rows[0]["hint"], "current", "unset MTU means Auto is already in effect")
    with world(extra=[(props_call(), ok(block(**{"802-11-wireless.mtu": "1350"})))]): rows = router.build("config mtu")
    eq(rows[0]["hint"], "", "a set MTU means Auto is not current")


def t_metered_no_args_lists_every_value():
    with world(extra=[(props_call(), ok(block(**{"connection.metered": "yes"})))]): rows = router.build("config metered")
    eq(titles(rows), ["Set Metered to yes", "Set Metered to no", "Set Metered to unknown"])
    eq([r["hint"] for r in rows], ["current", "", ""])
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config metered")
    eq([r["hint"] for r in rows], ["", "", "current"], "the default block() has connection.metered=unknown")


def t_ipv4_dhcp_and_static_confirm_rows():
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config ipv4 dhcp")
    eq(rows[0], {"title": "Set IPv4 to DHCP", "subtitle": "", "glyph": rows[0]["glyph"], "hint": "", "action": {"run": f"/p/net --act config-ipv4 {U_CASA} dhcp; /z/zunder show 'net config '"}, "actions": []})
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config ipv4 192.168.1.50/24 192.168.1.1")
    eq(rows[0]["title"], "Set static IP 192.168.1.50/24 via 192.168.1.1")
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config ipv4 bad input")
    eq(rows[0]["action"], {"fill": VIEW})


def t_mac_valid_and_invalid():
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config mac random")
    eq(rows[0]["action"], {"run": f"/p/net --act config-mac {U_CASA} random; /z/zunder show 'net config '"})
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config mac nope")
    eq(rows[0]["action"], {"fill": VIEW})


def t_mtu_valid_and_invalid():
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config mtu auto")
    eq(rows[0]["action"], {"run": f"/p/net --act config-mtu {U_CASA} auto; /z/zunder show 'net config '"})
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config mtu 9001")
    eq(rows[0]["action"], {"fill": VIEW})
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config mtu 1350")
    eq(rows[0]["action"], {"run": f"/p/net --act config-mtu {U_CASA} 1350; /z/zunder show 'net config '"})


def t_metered_valid_and_invalid():
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config metered yes")
    eq(rows[0]["action"], {"run": f"/p/net --act config-metered {U_CASA} yes; /z/zunder show 'net config '"})
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config metered maybe")
    eq(rows[0]["action"], {"fill": VIEW})


def t_unreadable_profile_shows_an_error_not_a_fake_default():
    # a vanished/unresolvable uuid leaves it out of profile_props entirely (real nmcli behavior) -
    # this must never fall through to bare()'s "yes"/"Default (preserve)"/"Auto" defaults.
    with world(extra=[(props_call(), ok(""))]): rows = router.build("config")
    eq(titles(rows), ["Could not read the network configuration"])


def t_unrecognized_key_falls_back_to_bare():
    with world(extra=[(props_call(), ok(block()))]): rows = router.build("config nope x")
    eq(titles(rows)[0], "IPv4")
