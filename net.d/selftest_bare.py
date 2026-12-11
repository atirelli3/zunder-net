# net selftest: the bare view (status + known networks, the six commands), the exact keywords, the no-wrong-word-reversal toggles.
import router
from selftest_fx import bad, eq, ok, world

KNOWN = ["Office LAN", "Casa Rossi", "Old Hotel", "Hotel: Lobby", "Cafe Libero", "Wired connection 1"]
COMMANDS = ["Network On/Off", "Wi-Fi On/Off", "Scan Networks", "Network Info", "Known Networks", "Network Configuration"]
NET, WIFI = "; /z/zunder show 'net '", "; /z/zunder show 'net wifi scan '"


def titles(rows): return [r["title"] for r in rows]
def by(rows, title): return next(r for r in rows if r["title"] == title)


def t_bare_view_order_and_hints():
    with world() as fk: rows = router.build("")
    eq(titles(rows), KNOWN + COMMANDS, "known networks connected-first, then the six commands")
    eq([r["hint"] for r in rows[len(KNOWN):]], ["net off", "net wifi off", "net wifi scan", "net info", "net known", "net config"])
    assert all(r["hint"] == "" for r in rows[:len(KNOWN)]), "known rows carry no hint"
    eq([r["subtitle"] for r in rows], ["Wired · Connected", "Wi-Fi · Connected", "Wi-Fi", "Wi-Fi", "Wi-Fi", "Wired", "on", "on", "", "", "", ""])
    assert all("preview" not in r for r in rows), "the bare view never carries a preview"
    assert all(r["actions"] == [] for r in rows if r["title"] != "Wi-Fi On/Off"), "only the Wi-Fi toggle carries a Ctrl+K action (Restart Wi-Fi)"
    eq(by(rows, "Wi-Fi On/Off")["actions"], [{"title": "Restart Wi-Fi", "run": f"/p/net --act restart{NET}"}])
    assert not fk.ran("nmcli", "device", "wifi", "rescan"), "rendering never scans"


def t_known_rows_fill_into_the_full_view():
    with world(): rows = router.build("")
    assert "action" not in by(rows, "Casa Rossi"), "the connected network's Enter does nothing (true no-op, not a re-render)"
    eq(by(rows, "Cafe Libero")["action"], {"fill": "net known "})


def t_command_actions():
    with world(): rows = router.build("")
    eq(by(rows, "Network On/Off")["action"], {"run": f"/p/net --act networking off{NET}"})
    eq(by(rows, "Wi-Fi On/Off")["action"], {"run": f"/p/net --act wifi off{WIFI}"})
    eq(by(rows, "Scan Networks")["action"], {"run": f"/p/net --act scan{WIFI}"})
    eq(by(rows, "Network Info")["action"], {"fill": "net info "})
    eq(by(rows, "Known Networks")["action"], {"fill": "net known "})
    eq(by(rows, "Network Configuration")["action"], {"fill": "net config "})


def t_networking_toggle_never_reverses_on_the_wrong_word():
    with world(): rows = router.build("on")
    eq(titles(rows), ['No net command matches "on"'], "networking is already on: typing the ON word matches nothing")
    with world(): rows = router.build("off")
    eq((titles(rows), rows[0]["hint"], rows[0]["action"]), (["Network On/Off"], "net off", {"run": f"/p/net --act networking off{NET}"}))
    with world(networking=ok("disabled\n")): rows = router.build("off")
    eq(titles(rows), ['No net command matches "off"'], "networking is already off: typing the OFF word matches nothing")
    with world(networking=ok("disabled\n")): rows = router.build("on")
    eq((titles(rows), rows[0]["action"]), (["Network On/Off"], {"run": f"/p/net --act networking on{NET}"}))


def t_wifi_toggle_never_reverses_on_the_wrong_word():
    with world(): rows = router.build("wifi off")
    eq((titles(rows), rows[0]["hint"]), (["Wi-Fi On/Off"], "net wifi off"))
    with world(): rows = router.build("wifi on")
    eq(titles(rows), ['No net command matches "wifi on"'], "Wi-Fi is already on")
    with world(radio=ok("disabled\n")): rows = router.build("wifi on")
    eq((titles(rows), rows[0]["action"]), (["Wi-Fi On/Off"], {"run": f"/p/net --act wifi on{WIFI}"}), "turning Wi-Fi on opens the list")
    with world(radio=ok("disabled\n")): rows = router.build("wifi off")
    eq(titles(rows), ['No net command matches "wifi off"'])
    with world(radio=bad("timeout")): rows = router.build("wifi off")
    eq(titles(rows), ['No net command matches "wifi off"'], "an unreadable radio only matches the 'on' word (its only valid next action)")
    with world(radio=bad("timeout")): rows = router.build("wifi on")
    eq((titles(rows), rows[0]["action"]), (["Wi-Fi On/Off"], {"run": f"/p/net --act wifi state{NET}"}), "never a fake off, re-reads the state")


def t_off_state_shows_one_status_row_then_the_commands():
    with world(networking=ok("disabled\n")): rows = router.build("")
    eq(titles(rows), ["Off"] + COMMANDS)
    off = rows[0]
    eq((off["subtitle"], off["action"]), ("Enter turns networking on", {"run": f"/p/net --act networking on{NET}"}))


def t_on_but_not_connected_shows_a_status_row():
    with world(active=ok("")): rows = router.build("")
    eq(titles(rows)[0], "On")
    eq((rows[0]["subtitle"], rows[0]["action"]), ("Not connected", {"fill": "net wifi scan "}))


def t_networking_unreadable_is_a_row():
    with world(networking=bad("Error: NetworkManager is not running.\nmore")): rows = router.build("")
    eq((titles(rows), rows[0]["subtitle"], rows[0]["action"]), (["NetworkManager is not answering"], "Error: NetworkManager is not running.", {"fill": "net "}))
    with world(networking=ok("")): eq(router.build("")[0]["subtitle"], "nmcli networking failed")


def t_partial_words_filter_the_commands():
    with world(): rows = router.build("sc")
    eq(titles(rows), ["Scan Networks"])
    with world(): rows = router.build("kno")
    eq(titles(rows), ["Known Networks"])
    with world(): rows = router.build("inf")
    eq(titles(rows), ["Network Info"])
    with world(): rows = router.build("conf")
    eq(titles(rows), ["Network Configuration"])


def t_free_text_matches_known_networks_or_points_to_scan():
    with world(): rows = router.build("casa")
    eq(titles(rows), ["Casa Rossi"], "a free word first matches the known networks")
    with world(): rows = router.build("casa mia")
    eq(titles(rows), ['No net command matches "casa mia"'])
    eq((rows[0]["subtitle"], rows[0]["action"], rows[0]["glyph"]), ("net wifi scan casa mia searches the Wi-Fi networks", {"fill": "net wifi scan casa mia "}, rows[0]["glyph"]))


def t_unreadable_active_connection_is_a_row_but_the_rest_still_shows():
    with world(active=bad("Error: denied")): rows = router.build("")
    eq(rows[0]["title"], "Could not read the active connection: Error: denied")
    eq((rows[0]["action"], rows[0]["hint"]), ({"fill": "net "}, "error"))
    assert "Network On/Off" in titles(rows) and "Known Networks" in titles(rows), "a failed active-connection read never hides the rest of the view"
    with world(active=ok("garbage\n")): r = router.build("")[0]
    eq(r["title"], "Could not read the active connection: nmcli output not understood (1 lines skipped)")
    with world(active=bad("Error: denied")): rows = router.build("info")
    eq(rows[0]["title"], "Could not read the active connection: Error: denied")
