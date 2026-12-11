# net selftest: the small helpers (text cleaning, running programs, nmcli tables, the notification call) and the pinned constants.
import os, shutil

import core as C
import ui
from selftest_fx import bad, eq, ok, world
from selftest_verbs import bins


def t_text_drops_control_and_invisible_characters():
    for ch in ("\x1b", chr(0x200B), chr(0x2028), chr(0x2029), chr(0xE000), chr(0xD800), chr(0x378)):
        eq(C.text(f"a{ch}b"), "a b", hex(ord(ch)))
    eq(C.text("  a<b>&c  "), "a<b>&c")
    eq(C.text(5), "5")


def t_run_results():
    eq(C.run("sh", "-c", "echo out; echo err >&2; exit 3"), C.Result(3, "out\n", "err\n"))
    eq(C.run("sh", "-c", "printf '\\377'").out, "�", "undecodable bytes are replaced, never an exception")
    eq(C.run("sleep", "5", timeout=0.2), C.Result(-1, "", "sleep timed out"))
    eq(C.run("definitely-not-a-program"), C.Result(-1, "", "definitely-not-a-program is not available"))
    eq(C.TIMEOUT, 5)


def t_table_reports_failures():
    with world(extra=[(("nmcli", "-t", "-f", "A,B", "x"), bad("e1\ne2")), (("nmcli", "-t", "-f", "A,B", "y"), bad(""))]):
        eq(C.table("-f", "A,B", "x"), ([], "e1"))
        eq(C.table("-f", "A,B", "y"), ([], "nmcli exited 1"))
        eq(C.table("-f", "A,B", "y", fallback="fb"), ([], "fb"))


def t_paths_and_helpers_are_pinned():
    eq(C.PRESET, "/etc/systemd/resolved.conf.d/zz-dns-preset.conf")
    eq(C.CUSTOM, os.path.expanduser("~/.config/zunder/dns-custom"))
    eq(C.DNS_PRESET_HELPER, "/usr/local/bin/dns-preset")
    eq(C.ZUNDER, shutil.which("zunder") or os.path.expanduser("~/.cache/zunder-trial/zunder-0.3.6/zunder"))


def t_notify_call_and_escaping():
    with bins() as b:
        C.notify("T <b>", "B & c\x1b")
        eq(b.calls(), ["notify-send|-a|Network|--|T &lt;b&gt;|B &amp; c"])


def t_table_counts_what_it_cannot_read():
    out = "a:b\n\nonly\nc:d:e\nf:g\n"
    with world(extra=[(("nmcli", "-t", "-f", "A,B", "x"), ok(out)), (("nmcli", "-t", "-f", "A,B", "ok"), ok("a:b\n\n")), (("nmcli", "-t", "-f", "A,B", "all"), ok("x\ny\n")),
                      (("nmcli", "-t", "-f", "A,B", "none"), ok(""))]):
        eq(C.table("-f", "A,B", "x"), ([["a", "b"], ["f", "g"]], "nmcli output not understood (2 lines skipped)"))
        eq(C.table("-f", "A,B", "ok"), ([["a", "b"]], ""), "blank lines are not rows")
        eq(C.table("-f", "A,B", "all"), ([], "nmcli output not understood (2 lines skipped)"))
        eq(C.table("-f", "A,B", "none"), ([], ""))
        eq(C.table("-f", "A,B", "x", valid=lambda r: r[0] == "a"), ([["a", "b"]], "nmcli output not understood (3 lines skipped)"))


def t_last_line_and_the_failure_helper():
    eq(C.last_line("a\n\nTraceback\n  File x\nValueError: bad \n\n"), "ValueError: bad")
    eq(C.last_line(""), "")
    logged, keep = [], C.syslog.syslog
    C.syslog.syslog = logged.append
    try:
        with bins() as b:
            try: raise ValueError("first\nsecond\x1b[0m")
            except ValueError as e: C.fail("Title", e)
            eq(b.toasts(), ["Title|ValueError: second [0m"])
    finally: C.syslog.syslog = keep
    assert len(logged) == 1 and "\n" not in logged[0] and "\x1b" not in logged[0] and "ValueError" in logged[0], logged


def t_rows_clean_their_hint_and_copies():
    r = ui.R("t", "s", None, "a\x1bb")
    eq(r["hint"], "a b")
    eq(ui.copy_entry("Copy", "x\x1b[31my\n"), {"title": "Copy", "copy": "x [31my"})


def t_notify_fallback_prints_clean_text():
    import contextlib, io
    with bins() as b:
        (b.root / "bin" / "notify-send").unlink()
        err = io.StringIO()
        with contextlib.redirect_stderr(err): C.notify("T\x1b[1m", "B\n")
        eq(err.getvalue(), "T [1m: B\n")


def t_failure_log_line_is_capped():
    logged, keep = [], C.syslog.syslog
    C.syslog.syslog = logged.append
    try:
        with bins():
            try: raise ValueError("x" * 5000)
            except ValueError as e: C.fail("T", e)
    finally: C.syslog.syslog = keep
    eq(len(logged[0]), 2000)


def t_row_defaults_and_info_rows():
    eq(ui.R("t")["action"], {"fill": "net "})
    rows = ui.info_page("g", [("A", "x"), ("B", "--")], [("C", ""), ("D", "y, z")], [("E", "")])
    everything = {"title": "Copy All", "copy": "A : x\n\nD : y, z"}
    eq(rows, [{"title": "A : x", "subtitle": "", "glyph": "g", "hint": "copy", "action": {"copy": "x"}, "preview": "A\nx", "actions": [{"title": "Copy A", "copy": "x"}, everything]},
              {"title": "D : y, z", "subtitle": "", "glyph": "g", "hint": "copy", "action": {"copy": "y, z"}, "preview": "D\ny\nz", "actions": [{"title": "Copy D", "copy": "y, z"}, everything]}],
       "one row per fact: empty and `--` values and empty groups are dropped, Enter copies the value, Copy All the whole table")
    eq(ui.wrapped("L", "a, b"), "L\na\nb")
    eq(ui.wrapped("L", "x" * 30), "L\n" + "x" * 24 + "\n" + "xxxxxx", "a long token is broken at the preview width")


def t_info_page_per_field_glyph():
    rows = ui.info_page({"A": "ga", "D": "gd"}, [("A", "x")], [("D", "y, z")])
    eq([r["glyph"] for r in rows], ["ga", "gd"], "a dict maps each field to its own glyph instead of one glyph for the whole page")
    try:
        ui.info_page({"A": "ga"}, [("A", "x")], [("D", "y, z")])
        assert False, "a field with no glyph entry must fail loudly, not silently fall back"
    except AssertionError as e: assert "D" in str(e), e
    eq(ui.wrapped("L", "one two three four five six"), "L\none two three four five\nsix", "a sentence wraps at spaces")
    eq(ui.wrapped("L", "a, , b"), "L\na\n\nb")
