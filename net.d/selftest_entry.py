# net selftest: the entry file as a program (argument dispatch, the tty gate), the DNS list edits, the notification fallback.
import contextlib, importlib.machinery, importlib.util, io, json, subprocess, sys

import core as C
import router
import verbs
from selftest_bare import titles
from selftest_fx import eq
from selftest_verbs import bins

QUAD = "9.9.9.9#dns.quad9.net"


def entry(b, *argv):
    done = subprocess.run([sys.executable, "-B", C.SELF, *argv], capture_output=True, text=True, timeout=30, env={"PATH": str(b.root / "bin"), "NET_LOG": str(b.log), "HOME": str(b.root)})
    return done


def t_selftest_needs_a_terminal():
    with bins() as b:
        done = entry(b, "--selftest")
        eq((done.returncode, done.stdout, done.stderr.strip()), (1, "", "net: --selftest needs a terminal"))


def t_entry_dispatches_the_sentinel_modes():
    with bins() as b:
        entry(b, "--act", "bogus")
        entry(b, "--dns-add", "0.0.0.0")
        eq(b.toasts(), ["Network|bad action: bogus", "DNS Server Not Added|Not a DNS server: 0.0.0.0"])


def t_a_typed_query_is_never_a_verb():
    import os
    is_dns = os.path.basename(C.SELF) == "dns"
    with bins() as b:
        for typed in ("--act wifi off", "--act", "--connect x", "--connect", "--dns-add 1.1.1.1", "--dns-add", "--dns-remove"):
            rows = [json.loads(l) for l in entry(b, typed).stdout.splitlines()]
            want = f'No dns command matches "{typed.split()[0]}"' if is_dns else "NetworkManager is not answering"
            eq(titles(rows), [want], typed)
        eq([c for c in b.calls() if "radio|wifi|off" in c], [], "one argv element is a query, never `--act`")


def t_dns_list_edits():
    with bins() as b:
        path, keep = b.root / "dns-custom", C.CUSTOM
        C.CUSTOM = str(path)
        try:
            for add, e in ((True, f"{QUAD} Quad9"), (True, "192.168.1.2 Pi-hole"), (True, f"{QUAD} Quad9 Renamed")): verbs.dns_list_edit(add, e)
            eq(path.read_text(), f"192.168.1.2 Pi-hole\n{QUAD} Quad9 Renamed\n", "adding twice keeps one entry, last, label can change")
            verbs.dns_list_edit(False, "192.168.1.2 Pi-hole")
            eq(path.read_text(), f"{QUAD} Quad9 Renamed\n")
            verbs.dns_list_edit(False, "8.8.8.8 x")
            eq(path.read_text(), f"{QUAD} Quad9 Renamed\n", "removing an unknown entry changes nothing")
            eq(b.toasts(), [])
            verbs.dns_list_edit(True, "1.1.1.1\nx")
            eq(b.toasts(), ["DNS Server Not Added|Not a DNS server: 1.1.1.1 x"])
            locked = b.root / "locked"
            locked.mkdir()
            C.CUSTOM = str(locked / "dns-custom")
            locked.chmod(0o500)
            verbs.dns_list_edit(True, f"{QUAD} Quad9")
            locked.chmod(0o700)
            assert b.toasts()[-1].startswith("DNS List Not Saved|Could not save the DNS list: "), b.toasts()
        finally: C.CUSTOM = keep


def t_dns_list_edit_validates_its_own_label():
    # the label must be validated here, not only by dns.add_view()'s UI layer - this is a
    # separate --dns-add boundary, reachable directly, that must not trust its caller.
    with bins() as b:
        path, keep = b.root / "dns-custom", C.CUSTOM
        C.CUSTOM = str(path)
        try:
            verbs.dns_list_edit(True, "192.168.1.2 " + "x" * 65)
            eq(b.toasts(), ["DNS Server Not Added|Invalid label"])
            assert not path.exists(), "an invalid label is never written to the list file"
            verbs.dns_list_edit(True, "192.168.1.2")
            eq(b.toasts()[-1], "DNS Server Not Added|Invalid label", "a missing label is rejected on add")
            assert not path.exists()
        finally: C.CUSTOM = keep


def t_scan_ticker_sentinel_is_guarded():
    mod = load_entry()
    keep = verbs.scan_ticker
    verbs.scan_ticker = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
    try:
        with bins() as b:
            mod.main(["--scan-ticker"])
            eq(b.toasts(), ["Scan Failed|RuntimeError: boom"])
    finally: verbs.scan_ticker = keep



def t_notify_falls_back_to_stderr():
    with bins() as b:
        (b.root / "bin" / "notify-send").unlink()
        err = io.StringIO()
        with contextlib.redirect_stderr(err): C.notify("Title", "Body")
        eq(err.getvalue(), "Title: Body\n")


def t_entry_dns_flags_edit_the_saved_list():
    with bins() as b:
        entry(b, "--dns-add", f"{QUAD} Quad9")
        entry(b, "--dns-add", "192.168.1.2 Pi-hole")
        path = b.root / ".config" / "zunder" / "dns-custom"
        eq(path.read_text(), f"{QUAD} Quad9\n192.168.1.2 Pi-hole\n")
        entry(b, "--dns-remove", f"{QUAD} Quad9")
        eq(path.read_text(), "192.168.1.2 Pi-hole\n")
        eq(b.toasts(), [])


def t_entry_prints_rows_and_turns_a_crash_into_a_row():
    import entry
    keep_build, keep_log, logged = router.build, entry.syslog.syslog, []
    entry.syslog.syslog = lambda m: logged.append(m)
    buf = io.StringIO()
    try:
        router.build = lambda raw: [{"title": "x" + chr(0xF0003)}]
        with contextlib.redirect_stdout(buf): entry.show(router.build, "q")
        eq(buf.getvalue(), '{"title": "x' + chr(0xF0003) + '"}\n', "glyphs are written as characters, one JSON row per line")
        router.build = lambda raw: 1 / 0
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): entry.show(router.build, "q")
    finally: router.build = keep_build
    row = json.loads(buf.getvalue())
    eq((row["title"], row["subtitle"], row["hint"], row["action"]), ("ZeroDivisionError: division by zero", "Enter goes back", "error", {"fill": "net "}))
    eq(len(logged), 1)
    assert "ZeroDivisionError" in logged[0] and len(logged[0]) <= 2000
    router.build = lambda raw: 1 / 0 if raw else (_ for _ in ()).throw(ValueError("x" * 5000))
    try:
        with contextlib.redirect_stdout(io.StringIO()): entry.show(router.build, "")
    finally: router.build, entry.syslog.syslog = keep_build, keep_log
    eq(len(logged[1]), 2000, "a long traceback is cut at 2000 characters")


def t_unreadable_dns_list_is_never_overwritten():
    for how in ("dir", "binary", "denied"):
        with bins() as b:
            path, keep = b.root / "dns-custom", C.CUSTOM
            C.CUSTOM = str(path)
            try:
                if how == "dir": path.mkdir()
                else:
                    path.write_bytes(b"\xff\xfe1.1.1.1\n")
                    if how == "denied": path.chmod(0)
                verbs.dns_list_edit(True, f"{QUAD} Quad9")
                toast = b.toasts()[-1]
                assert toast.startswith(f"DNS List Not Saved|{path}: "), (how, toast)
                if how != "dir":
                    path.chmod(0o600)
                    eq(path.read_bytes(), b"\xff\xfe1.1.1.1\n", how)
            finally: C.CUSTOM = keep


def t_hand_written_lines_survive_a_list_edit():
    with bins() as b:
        path, keep = b.root / "dns-custom", C.CUSTOM
        C.CUSTOM = str(path)
        try:
            path.write_text(f"# mine\n192.168.1.2\n{QUAD}\n")
            verbs.dns_list_edit(True, "8.8.8.8 Google")
            eq(path.read_text(), f"# mine\n192.168.1.2\n{QUAD}\n8.8.8.8 Google\n")
            verbs.dns_list_edit(False, "192.168.1.2")
            eq(path.read_text(), f"# mine\n{QUAD}\n8.8.8.8 Google\n")
        finally: C.CUSTOM = keep


def load_entry():
    spec = importlib.util.spec_from_loader("net_entry", importlib.machinery.SourceFileLoader("net_entry", C.SELF))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def t_entry_guards_every_sentinel_mode():
    import connect
    mod = load_entry()
    keep = connect.connect, verbs.dns_list_edit, C.syslog.syslog
    logged = []
    def boom(*a): raise RuntimeError("NetworkManager is not running\nlast line")
    connect.connect, verbs.dns_list_edit, C.syslog.syslog = boom, boom, logged.append
    try:
        with bins() as b:
            mod.main(["--connect", "x"])
            mod.main(["--dns-add", "1.1.1.1"])
            mod.main(["--dns-remove", "1.1.1.1"])
            eq(b.toasts(), ["Connection Failed|RuntimeError: last line", "DNS List Not Saved|RuntimeError: last line", "DNS List Not Saved|RuntimeError: last line"])
    finally: connect.connect, verbs.dns_list_edit, C.syslog.syslog = keep
    eq(len(logged), 3)
