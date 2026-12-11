# net selftest: `net wifi scan [filter]` (Scan Networks): one row per access point, previews, Ctrl+K, empty and failure rows.
import router
from selftest_fx import U_CAFE, U_CASA, WIFI as WIFI_LINES, bad, eq, ok, world

WIFI = "; /z/zunder show 'net wifi scan '"
REFRESH = {"title": "Refresh", "run": f"/p/net --act scan{WIFI}"}


def titles(rows): return [r["title"] for r in rows]
def preview(*lines): return "\n".join(lines)


def t_one_row_per_access_point_in_use_first():
    with world() as fk: rows = router.build("wifi")
    eq(titles(rows), ["Casa Rossi", "Cafe Libero", "Bar: Cafe", "Studio 5G", "Casa Rossi", "Hidden Network", "Dash Net"], "in use first, the rest in nmcli order, no SSID dedup")
    eq([r["hint"] for r in rows], ["10.0.0.1", "WPA2", "open", "WPA3", "WPA2", "WPA2 WPA3", "open"], "the gateway on the in-use row, else the raw security string")
    eq([r["glyph"] for r in rows], [chr(0xF05E0)] + [chr(0xF05A9)] * 6, "check glyph for the network in use")
    assert all(r["subtitle"] == "" for r in rows)
    assert not fk.ran("nmcli", "device", "wifi", "rescan"), "rendering never scans"
    assert all("--rescan" not in c or c[c.index("--rescan") + 1] == "no" for c in fk.calls)


def t_in_use_row_shows_the_gateway():
    with world(): r = router.build("wifi")[0]
    eq(r["hint"], "10.0.0.1", "the active connection's gateway, from one nm_props(wlan0) read")


def t_row_in_use_disconnects():
    with world(): r = router.build("wifi")[0]
    eq(r["action"], {"run": f"/p/net --act disconnect-wifi{WIFI}"})
    eq(r["actions"], [{"title": "Disconnect", "run": f"/p/net --act disconnect-wifi{WIFI}"}, {"title": "Copy SSID", "copy": "Casa Rossi"},
                      {"title": "Copy BSSID", "copy": "AA:BB:CC:00:00:02"}, REFRESH])
    eq(r["preview"], preview("SSID            : Casa Rossi", "Signal Strength : 73%", "Rate            : 1170 Mbit/s", "Security        : WPA2", "Channel         : 36 (5180 MHz)", "",
                             "BSSID           : AA:BB:CC:00:00:02", "Mode            : Infra", "", "Status          : Connected"))


def t_saved_open_and_new_networks_connect_differently():
    with world(): rows = router.build("wifi")
    saved, bar, studio, again = rows[1], rows[2], rows[3], rows[4]
    eq(saved["action"], {"run": f"/p/net --act up-wifi {U_CAFE} 'Cafe Libero'{WIFI}"}, "a saved profile named like the SSID is brought up")
    eq(saved["actions"][0], {"title": "Connect", "run": f"/p/net --act up-wifi {U_CAFE} 'Cafe Libero'{WIFI}"})
    eq(bar["action"], {"run": f"/p/net --act join 'Bar: Cafe'{WIFI}"}, "an open network joins directly")
    eq(studio["action"], {"run": f"/p/net --connect 'Studio 5G'{WIFI}"}, "a secured new network asks for the passphrase")
    eq(again["action"], {"run": f"/p/net --act up-wifi {U_CASA} 'Casa Rossi'{WIFI}"}, "a second access point of the saved SSID, not in use")
    eq(again["preview"], preview("SSID            : Casa Rossi", "Signal Strength : 22%", "Rate            : 130 Mbit/s", "Security        : WPA2", "Channel         : 1 (2412 MHz)", "",
                                 "BSSID           : AA:BB:CC:00:00:05", "Mode            : Infra"), "no Status line when not in use")
    eq([a["title"] for a in studio["actions"]], ["Connect", "Copy SSID", "Copy BSSID", "Refresh"])
    eq(rows[6]["action"], {"run": f"/p/net --act join 'Dash Net'{WIFI}"}, "security -- is an open network")


def t_hidden_network_can_only_be_copied():
    with world(): r = router.build("wifi")[5]
    eq(r["action"], {"copy": "AA:BB:CC:00:00:06"})
    eq(r["actions"], [{"title": "Copy BSSID", "copy": "AA:BB:CC:00:00:06"}, REFRESH])
    assert r["preview"].startswith("SSID            : Hidden Network\n")


def t_filter_matches_the_title():
    with world(): eq(titles(router.build("wifi scan cafe")), ["Cafe Libero", "Bar: Cafe"])
    with world(): eq(titles(router.build("wifi scan HIDDEN")), ["Hidden Network"])
    with world(): rows = router.build("wifi scan zzz")
    eq(titles(rows), ['No Networks Match "zzz"'])
    eq((rows[0]["subtitle"], rows[0]["action"], rows[0]["glyph"]), ("Enter scans for new networks", {"run": f"/p/net --act scan{WIFI}"}, chr(0xF05A9)))


def t_empty_off_and_failed_scan_rows():
    with world(wifi=ok("")): rows = router.build("wifi")
    eq(titles(rows), ["No Networks Found"])
    eq((rows[0]["subtitle"], rows[0]["action"]), ("No wifi networks were found. Make sure wifi is enabled.", {"run": f"/p/net --act scan{WIFI}"}), "Enter = Refresh")
    with world(radio=ok("disabled\n")) as fk: rows = router.build("wifi")
    eq(titles(rows), ["Wi-Fi is off"])
    eq((rows[0]["subtitle"], rows[0]["action"]), ("Enter turns it on", {"run": f"/p/net --act wifi on{WIFI}"}))
    assert not fk.ran("nmcli", "-t", "-f", "IN-USE,SSID,BSSID,CHAN,FREQ,RATE,SIGNAL,SECURITY,MODE"), "no list read while the radio is off"
    with world(wifi=bad("Error: scan\nsecond line")): rows = router.build("wifi")
    eq(titles(rows), ["Scan Failed"])
    eq((rows[0]["subtitle"], rows[0]["action"]), ("Error: scan", {"fill": "net wifi scan "}))
    with world(wifi=bad("")): eq(router.build("wifi")[0]["subtitle"], "Failed to scan wifi networks")
    with world(radio=bad("x")): rows = router.build("wifi")
    eq((titles(rows), rows[0]["subtitle"]), (["Scan Failed"], "could not read the Wi-Fi state"))


def t_unreadable_profiles_never_send_saved_networks_to_the_passphrase_flow():
    with world(conn=bad("denied")): rows = router.build("wifi")
    eq((titles(rows), rows[0]["subtitle"], rows[0]["action"], rows[0]["glyph"]), (["Failed to Load Networks"], "denied", {"fill": "net wifi scan "}, chr(0xF0E0B)))
    with world(conn=ok("garbage\n")): rows = router.build("wifi")
    eq((titles(rows), rows[0]["subtitle"]), (["Failed to Load Networks"], "nmcli output not understood (1 lines skipped)"))


def t_hostile_ssid_control_characters_are_cleaned_in_the_row_not_in_the_action():
    line = " :a\x1b[31m<i>&:AA\\:BB\\:CC\\:00\\:00\\:09:1:2412 MHz:54 Mbit/s:10:WPA2:Infra\n"
    with world(wifi=ok(line)): r = router.build("wifi")[0]
    eq(r["title"], "a [31m<i>&")
    eq(r["actions"][1], {"title": "Copy SSID", "copy": "a [31m<i>&"}, "pasted text never carries control characters")
    assert "\x1b" not in r["preview"] and "SSID            : a [31m<i>&" in r["preview"]


def t_forged_or_malformed_rows_are_reported_not_listed():
    forged = WIFI_LINES + "evil:AA\\:BB\n"
    with world(wifi=ok(forged)): rows = router.build("wifi")
    eq(titles(rows)[:2], ["Some networks were skipped", "Casa Rossi"])
    eq((rows[0]["subtitle"], rows[0]["action"], rows[0]["glyph"]), ("nmcli output not understood (1 lines skipped)", {"fill": "net wifi scan "}, chr(0xF05A9)))
    for line in ("x:Evil:notamac:1:2412 MHz:54 Mbit/s:10:WPA2:Infra", "*:Evil:AA\\:BB\\:CC\\:00\\:00\\:09:1:2412 MHz:54 Mbit/s:abc:WPA2:Infra", "xx:Evil:AA\\:BB\\:CC\\:00\\:00\\:09:1:2412 MHz:54 Mbit/s:10:WPA2:Infra"):
        with world(wifi=ok(WIFI_LINES + line + "\n")): rows = router.build("wifi")
        eq((titles(rows)[0], "Evil" in titles(rows)), ("Some networks were skipped", False), line)
    with world(wifi=ok("junk\n")): rows = router.build("wifi")
    eq((titles(rows), rows[0]["subtitle"]), (["Scan Failed"], "nmcli output not understood (1 lines skipped)"))


def t_a_flood_of_networks_is_filtered_then_capped():
    flood = "".join(f" :Flood {n}:AA\\:BB\\:CC\\:00\\:{n // 256:02X}\\:{n % 256:02X}:1:2412 MHz:54 Mbit/s:10:WPA2:Infra\n" for n in range(300))
    with world(wifi=ok(flood + "*:Mine:AA\\:BB\\:CC\\:11\\:00\\:01:1:2412 MHz:54 Mbit/s:99:WPA2:Infra\n")): rows = router.build("wifi")
    eq((len(rows), titles(rows)[:2]), (150, ["Mine", "Flood 0"]), "in use first, then the cap")
    with world(wifi=ok(flood)): rows = router.build("wifi scan flood 29")
    eq(titles(rows)[0], "Flood 29", "the filter runs before the cap")
    eq(len(rows), 11)


def t_double_dash_ssid_is_a_hidden_network():
    line = " :--:AA\\:BB\\:CC\\:00\\:00\\:09:1:2412 MHz:54 Mbit/s:10:WPA2:Infra\n"
    with world(wifi=ok(line)): r = router.build("wifi")[0]
    eq((r["title"], r["action"], [a["title"] for a in r["actions"]]), ("Hidden Network", {"copy": "AA:BB:CC:00:00:09"}, ["Copy BSSID", "Refresh"]))


def t_open_networks_and_unreadable_radio_rows():
    with world(): bar = router.build("wifi")[2]
    eq((bar["actions"][0]["title"], bar["preview"].splitlines()[3]), ("Connect", "Security        : open"))
    with world(radio=bad("x")): eq(router.build("wifi")[0]["action"], {"fill": "net wifi scan "})
    with world(wifi=bad("denied")): eq(router.build("wifi")[0]["action"], {"fill": "net wifi scan "})
