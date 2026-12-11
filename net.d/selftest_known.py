# net known selftest: `net known [filter]`, merged Wi-Fi + wired profiles, single-panel rows (name, "Connected · <type>" hint when active).
import known
import router
from selftest_fx import U_CAFE, bad, eq, ok, world

VIEW = "net known "


def titles(rows): return [r["title"] for r in rows]
def no_profile_props_calls(fk): return not any("connection.uuid" in str(c) for c in fk.calls)


def t_known_lists_wifi_and_wired_merged_newest_first():
    with world() as fk: rows = router.build("known Casa")
    eq(titles(rows), ["Casa Rossi"])
    assert no_profile_props_calls(fk), "the single-panel view needs no per-profile property read at all"


def t_status_rows_are_cheap_and_connected_first():
    with world() as fk: rows, err = known.status_rows("")
    eq(err, "")
    eq(titles(rows)[0], "Office LAN", "newest-timestamp-first base order from state.profiles")
    assert all(r.get("preview") is None for r in rows), "status rows never build a preview"
    assert "action" not in rows[0], "a genuinely-connected row in status_rows is a no-op"
    assert no_profile_props_calls(fk), "status_rows never calls profile_props"


def t_status_rows_surface_a_read_failure():
    with world(conn=bad("denied")): rows, err = known.status_rows("")
    eq((rows, err), ([], "denied"))


def t_status_rows_no_op_matches_rows_stricter_connected_check():
    # nmcli can report a profile "activated" with an empty DEVICE field (a disconnect race); status_rows()
    # must treat that the same way known.row() already does (connected() requires p.device too), so the
    # no-op action and the real "open net known" action never silently disagree between the two views.
    ghost = "Ghost Net:00000000-0000-4000-8000-000000000099:802-11-wireless::activated:999\n"
    with world(conn=ok(ghost)): rows, err = known.status_rows("")
    eq(err, "")
    eq(rows[0]["action"], {"fill": VIEW}, "activated with no device is not really connected: Enter still opens the full list, not a no-op")
    eq(rows[0]["subtitle"], "Wi-Fi · Connected", "known gap: subtitle still says Connected even though action above shows it isn't treated as such")


def t_connected_wifi_row_hint_marks_connected_no_preview():
    with world() as fk: rows = router.build("known Casa")
    r = rows[0]
    eq((r["title"], r["subtitle"], r["hint"]), ("Casa Rossi", "", "Connected · Wi-Fi"))
    eq(r["action"], {"fill": "net info "}, "a connected row's Enter opens net info")
    assert "preview" not in r, "single panel: no side preview"
    eq([a["title"] for a in r["actions"]], ["Disconnect", "Connect", "Show Details", "Forget Network", "Copy Network Name", "Copy UUID", "Refresh"])
    assert no_profile_props_calls(fk), "the single-panel view needs no per-profile property read at all"


def t_inactive_wifi_profile_connect_action():
    with world(): r = router.build("known Cafe")[0]
    eq((r["title"], r["subtitle"], r["hint"]), ("Cafe Libero", "", "Wi-Fi"))
    eq(r["action"]["run"].startswith(f"/p/net --act up {U_CAFE} 'Cafe Libero'"), True)
    eq([a["title"] for a in r["actions"]], ["Connect", "Forget Network", "Copy Network Name", "Copy UUID", "Refresh"], "no Disconnect when not connected")


def t_wired_rows_say_wired_not_ethernet():
    with world(): r = router.build("known Wired connection")[0]
    eq((r["title"], r["hint"]), ("Wired connection 1", "Wired"))
    with world(): r = router.build("known Office")[0]
    eq((r["title"], r["hint"]), ("Office LAN", "Connected · Wired"))


def t_no_match_and_empty():
    with world(): rows = router.build("known zzz")
    eq(titles(rows), ['No Network Matches "zzz"'])
    with world(conn=ok("lo:00000000-0000-4000-8000-0000000000aa:loopback:lo:activated:1\n")): rows = router.build("known")
    eq(titles(rows), ["No Known Networks"])


def t_failed_profile_read_is_an_error_row():
    with world(conn=bad("denied")): rows = router.build("known")
    eq((titles(rows), rows[0]["subtitle"]), (["Failed to Load Networks"], "denied"))


def t_refresh_keeps_the_filter():
    with world(): r = router.build("known casa")[0]
    eq(r["actions"][-1], {"title": "Refresh", "run": "true; /z/zunder show 'net known casa'"})
