# net selftest: every `net --act verb` against fake nmcli / notify-send / pkexec / resolvectl / pinentry first in PATH; the passphrase prompt.
import contextlib, os, subprocess, tempfile
from pathlib import Path

import connect
import core as C
import verbs
from selftest_fx import U_CAFE, eq

DEVICES = "wlan0:wifi:connected\np2p-dev-wlan0:wifi-p2p:disconnected\neth0:ethernet:disconnected\n"
LOG = 'printf "%s" "$0" >> "$NET_LOG"; for a in "$@"; do printf "|%s" "$a" >> "$NET_LOG"; done; echo >> "$NET_LOG"'
SCRIPTS = {"notify-send": "",
           "nmcli": 'args="$*"; IFS="|"; for f in $NET_NM_FAIL; do case "$args" in *"$f"*) echo "$NET_NM_ERR" >&2; exit 1;; esac; done\n'
                    '[ "$args" = "-t -f DEVICE,TYPE,STATE device status" ] && printf "%s" "$NET_NM_DEVICES"\nexit 0',
           "pkexec": 'if [ -n "$NET_PK_CODE" ]; then echo "$NET_PK_ERR" >&2; exit "$NET_PK_CODE"; fi',
           "resolvectl": 'if [ -n "$NET_RC_CODE" ]; then echo "$NET_RC_ERR" >&2; exit "$NET_RC_CODE"; fi',
           "pinentry-gnome3": 'while read -r l; do echo "$l"; done > "$NET_LOG.in"\nprintf "%s\\n" "$NET_PIN_OUT"\nexit "${NET_PIN_CODE:-0}"'}
ENV_KEYS = ("PATH", "NET_LOG", "NET_NM_FAIL", "NET_NM_ERR", "NET_NM_DEVICES", "NET_PK_CODE", "NET_PK_ERR", "NET_RC_CODE", "NET_RC_ERR", "NET_PIN_OUT", "NET_PIN_CODE")
PIN_OK = "OK ready\nOK\nOK\nOK\nD hunter2\nOK\nOK"
PIN_CANCEL = "OK ready\nOK\nOK\nOK\nERR 83886179 Operation cancelled\nOK"
PIN_EMPTY = "OK ready\nOK\nOK\nOK\nOK\nOK"
_scripts = tempfile.TemporaryDirectory(prefix="net-fake-")


def script(name):
    path = Path(_scripts.name) / name
    if not path.exists():
        path.write_text(f"#!/bin/sh\n{LOG.replace('$0', name)}\n{SCRIPTS[name]}\n")
        path.chmod(0o755)
    return path


class Bins:
    def __init__(self, root):
        self.root, self.log = root, root / "calls.log"
        (root / "bin").mkdir()
        for name in SCRIPTS: (root / "bin" / name).symlink_to(script(name))

    def pin(self, out, code=0): os.environ.update(NET_PIN_OUT=out, NET_PIN_CODE=str(code))
    def pkexec(self, code, err=""): os.environ.update(NET_PK_CODE=str(code), NET_PK_ERR=err)
    def resolvectl(self, code, err=""): os.environ.update(NET_RC_CODE=str(code), NET_RC_ERR=err)
    def calls(self): return self.log.read_text().splitlines() if self.log.exists() else []
    def nm(self): return [c for c in self.calls() if c.startswith("nmcli|")]
    def toasts(self): return [c.split("--|", 1)[1] for c in self.calls() if c.startswith("notify-send|")]


@contextlib.contextmanager
def bins(fail=(), err="boom", devices=DEVICES):
    with tempfile.TemporaryDirectory(prefix="net-vb-") as d:
        b = Bins(Path(d))
        old = {k: os.environ.get(k) for k in ENV_KEYS}
        for k in ENV_KEYS[2:]: os.environ.pop(k, None)
        os.environ.update(PATH=str(b.root / "bin"), NET_LOG=str(b.log), NET_NM_FAIL="|".join(fail), NET_NM_ERR=err, NET_NM_DEVICES=devices)
        pause = verbs.RESTART_PAUSE
        verbs.RESTART_PAUSE = 0
        try: yield b
        finally:
            verbs.RESTART_PAUSE = pause
            for k, v in old.items():
                if v is None: os.environ.pop(k, None)
                else: os.environ[k] = v


def t_defaults_are_pinned():
    eq(verbs.RESTART_PAUSE, 1, "restart waits 1 s between off and on")
    eq(verbs.SCAN_TICKS, 6, "the scan ticker refreshes about 6 times")
    eq(C.run("sh", "-c", "echo $LC_ALL").out.strip(), "C.UTF-8", "nmcli answers are read in English and keep non-ASCII names")
    eq(C.run("definitely-not-a-program").rc, -1, "a missing program is a failed result, not an exception")


def t_wifi_on_off_toasts():
    with bins() as b:
        verbs.run(["wifi", "on"])
        verbs.run(["wifi", "off"])
        eq(b.nm(), ["nmcli|radio|wifi|on", "nmcli|radio|wifi|off"])
        eq(b.toasts(), ["Wi-Fi Enabled|Wi-Fi has been turned on successfully", "Wi-Fi Disabled|Wi-Fi has been turned off successfully"])
    with bins(fail=("radio wifi on",)) as b:
        verbs.run(["wifi", "on"])
        eq(b.toasts(), ["Failed to Enable Wi-Fi|Could not turn on Wi-Fi"])
    with bins(fail=("radio wifi off",)) as b:
        verbs.run(["wifi", "off"])
        eq(b.toasts(), ["Failed to Disable Wi-Fi|Could not turn off Wi-Fi"])


def t_wifi_state_read():
    with bins() as b:
        verbs.run(["wifi", "state"])
        eq((b.nm(), b.toasts()), (["nmcli|radio|wifi"], []))
    with bins(fail=("radio wifi",)) as b:
        verbs.run(["wifi", "state"])
        eq(b.toasts(), ["Wi-Fi State Unreadable|Could not read the Wi-Fi state"])


def t_networking_toggle():
    with bins() as b:
        verbs.run(["networking", "off"])
        verbs.run(["networking", "on"])
        eq((b.nm(), b.toasts()), (["nmcli|networking|off", "nmcli|networking|on"], []))
    with bins(fail=("networking off",), err="denied") as b:
        verbs.run(["networking", "off"])
        eq(b.toasts(), ["Failed to Turn Networking Off|denied"])


def t_restart_stops_when_off_fails():
    with bins() as b:
        verbs.run(["restart"])
        eq(b.nm(), ["nmcli|radio|wifi|off", "nmcli|radio|wifi|on"])
        eq(b.toasts(), ["Restarting Wi-Fi|Please wait while Wi-Fi services restart...", "Wi-Fi Restarted|Wi-Fi services have been restarted successfully"])
    with bins(fail=("radio wifi off",)) as b:
        verbs.run(["restart"])
        eq(b.nm(), ["nmcli|radio|wifi|off"], "never turns it on again after a failed off")
        eq(b.toasts()[1:], ["Failed to Restart Wi-Fi|Could not turn off Wi-Fi"])
    with bins(fail=("radio wifi on",)) as b:
        verbs.run(["restart"])
        eq(b.nm(), ["nmcli|radio|wifi|off", "nmcli|radio|wifi|on", "nmcli|radio|wifi|on"], "the second try")
        eq(b.toasts()[1:], ["Failed to Restart Wi-Fi|Could not turn on Wi-Fi: Wi-Fi may be off"])


def t_restart_after_a_timed_out_off_still_turns_wifi_on():
    seen, keep = [], verbs.nmcli
    answers = iter([C.Result(-1, "", "nmcli timed out"), C.Result(0, "", "")])
    verbs.nmcli = lambda *a: seen.append(a) or next(answers)
    try:
        with bins() as b:
            verbs.run(["restart"])
            eq(b.toasts(), ["Restarting Wi-Fi|Please wait while Wi-Fi services restart...", "Wi-Fi Restarted|Wi-Fi services have been restarted successfully"])
    finally: verbs.nmcli = keep
    eq(seen, [("radio", "wifi", "off"), ("radio", "wifi", "on")])


def t_scan_rescans_and_spawns_a_detached_ticker_instead_of_blocking():
    spawned = []
    with bins() as b:
        verbs.do_scan(spawn=lambda: spawned.append(1))
        eq((b.nm(), b.toasts(), spawned), (["nmcli|device|wifi|rescan"], [], [1]), "rescan returns at once, the ticker does the waiting")
    with bins(fail=("wifi rescan",), err="Error: Scanning not allowed\nmore") as b:
        spawned.clear()
        verbs.do_scan(spawn=lambda: spawned.append(1))
        eq((b.toasts(), spawned), (["Scan Failed|Error: Scanning not allowed"], []), "a failed rescan never spawns a ticker")
    with bins() as b:
        def boom(): raise OSError("no python")
        verbs.do_scan(spawn=boom)
        eq(b.toasts(), ["Scan Failed|no python"], "a spawn failure is a toast, not a crash")


def t_scan_ticker_refreshes_without_blocking_on_a_slow_zunder():
    sleeps, calls = [], []
    def run(cmd, **kw):
        calls.append(cmd)
        if len(calls) == 2: raise subprocess.TimeoutExpired(cmd, kw.get("timeout", 0))
        return C.Result(0, "", "")
    verbs.scan_ticker(sleep=sleeps.append, run=run)
    eq(len(sleeps), verbs.SCAN_TICKS, "one sleep per tick")
    eq(len(calls), verbs.SCAN_TICKS, "a timed-out refresh does not stop the remaining ticks")
    assert all(c == (C.ZUNDER, "refresh", "net wifi scan") for c in calls)


def t_join_open_network():
    with bins() as b:
        verbs.run(["join", "Bar: Cafe"])
        eq(b.nm(), ["nmcli|device|wifi|connect|Bar: Cafe"])
        eq(b.toasts(), ["Connecting...|Attempting to connect to open network Bar: Cafe", "Connection Successful|Successfully connected to Bar: Cafe"])
    with bins(fail=("wifi connect",), err="Error: no suitable device\nmore") as b:
        verbs.run(["join", "Bar"])
        eq(b.toasts()[1:], ["Connection Failed|Error: no suitable device"])
    with bins(fail=("wifi connect",), err="") as b:
        verbs.run(["join", "Bar"])
        eq(b.toasts()[1:], ["Connection Failed|Could not connect to Bar"])
    with bins() as b:
        verbs.run(["join", "-x"])
        eq(b.nm(), [], "a name that nmcli would read as an option is refused")
        eq(b.toasts(), ["Connection Failed|Unsupported network name -x"])


def t_up_saved_profile():
    with bins() as b:
        verbs.run(["up", U_CAFE, "Cafe Libero"])
        eq(b.nm(), [f"nmcli|connection|up|uuid|{U_CAFE}"])
        eq(b.toasts(), ["Connecting...|Connecting to Cafe Libero", "Connected|Successfully connected to Cafe Libero"])
    with bins(fail=("connection up",), err="Error: Connection activation failed: Secrets were required") as b:
        verbs.run(["up", U_CAFE, "Cafe Libero"])
        eq(b.toasts()[1:], ["Connection Failed|Error: Connection activation failed: Secrets were required"])


def t_disconnect_wifi_finds_the_wifi_device_by_exact_type():
    with bins() as b:
        verbs.run(["disconnect-wifi"])
        eq(b.nm()[-1], "nmcli|device|disconnect|wlan0", "wifi-p2p is not wifi")
        eq(b.toasts(), ["Disconnecting...|Disconnecting from current network", "Disconnected|Successfully disconnected from current network"])
    with bins(devices="p2p-dev-wlan0:wifi-p2p:disconnected\n") as b:
        verbs.run(["disconnect-wifi"])
        eq((b.nm()[-1], b.toasts()), ("nmcli|-t|-f|DEVICE,TYPE,STATE|device|status", ["Disconnect Failed|No Wi-Fi device found"]))
    with bins(fail=("device status",), err="Error: no bus") as b:
        verbs.run(["disconnect-wifi"])
        eq(b.toasts(), ["Disconnect Failed|Error: no bus"], "an unreadable device list is not 'no Wi-Fi device'")
    with bins(fail=("device disconnect",), err="Error: not active") as b:
        verbs.run(["disconnect-wifi"])
        eq(b.toasts()[1:], ["Disconnect Failed|Error: not active"])
    with bins(fail=("device disconnect",), err="") as b:
        verbs.run(["disconnect", "eth0"])
        eq(b.toasts()[1:], ["Disconnect Failed|Could not disconnect from current network"])


def t_disconnect_a_device():
    with bins() as b:
        verbs.run(["disconnect", "eth0"])
        eq(b.nm(), ["nmcli|device|disconnect|eth0"])


def t_dev_connect():
    with bins() as b:
        verbs.run(["dev-connect", "eth0"])
        eq((b.nm(), b.toasts()), (["nmcli|device|connect|eth0"], []))
    with bins(fail=("device connect",), err="Error: no carrier") as b:
        verbs.run(["dev-connect", "eth0"])
        eq(b.toasts(), ["Connection Failed|Error: no carrier"])


def t_forget():
    with bins() as b:
        verbs.run(["forget", U_CAFE, "Cafe Libero"])
        eq(b.nm(), [f"nmcli|connection|delete|uuid|{U_CAFE}"])
        eq(b.toasts(), ["Forgetting Network|Removing Cafe Libero from saved networks", "Network Forgotten|Cafe Libero has been removed from saved networks"])
    with bins(fail=("connection delete",), err="") as b:
        verbs.run(["forget", U_CAFE, "Cafe Libero"])
        eq(b.toasts()[1:], ["Failed to Forget Network|Could not remove Cafe Libero"])


def t_config_ipv4_dhcp_and_static():
    with bins() as b:
        verbs.run(["config-ipv4", U_CAFE, "dhcp"])
        eq(b.nm(), [f"nmcli|connection|modify|uuid|{U_CAFE}|ipv4.method|auto|ipv4.addresses||ipv4.gateway|", f"nmcli|connection|up|uuid|{U_CAFE}"])
    with bins() as b:
        verbs.run(["config-ipv4", U_CAFE, "static", "192.168.1.50/24", "192.168.1.1"])
        eq(b.nm(), [f"nmcli|connection|modify|uuid|{U_CAFE}|ipv4.method|manual|ipv4.addresses|192.168.1.50/24|ipv4.gateway|192.168.1.1", f"nmcli|connection|up|uuid|{U_CAFE}"])
    with bins(fail=("connection modify",), err="Error: invalid") as b:
        verbs.run(["config-ipv4", U_CAFE, "static", "192.168.1.50/24", "192.168.1.1"])
        eq((len(b.nm()), b.toasts()), (1, ["IPv4 Failed|Error: invalid"]), "no reconnect after a failed modify")
    with bins(fail=("connection up",), err="Error: down") as b:
        verbs.run(["config-ipv4", U_CAFE, "dhcp"])
        eq(b.toasts(), ["IPv4 Failed|Error: down"])
    for args in (["config-ipv4", U_CAFE, "static", "192.168.1.50/24", "192.168.2.1"], ["config-ipv4", U_CAFE, "static", "192.168.1.50/32", "192.168.1.1"],
                 ["config-ipv4", U_CAFE, "static", "x", "y"], ["config-ipv4", "not-a-uuid", "dhcp"]):
        with bins() as b:
            verbs.run(args)
            eq((b.nm(), b.toasts()), ([], ["Network|bad action: config-ipv4"]), args)


def t_config_mac_sets_both_kind_properties():
    with bins() as b:
        verbs.run(["config-mac", U_CAFE, "random"])
        eq(b.nm(), [f"nmcli|connection|modify|uuid|{U_CAFE}|802-11-wireless.cloned-mac-address|random|802-3-ethernet.cloned-mac-address|random",
                    f"nmcli|connection|up|uuid|{U_CAFE}"])
    with bins() as b:
        verbs.run(["config-mac", U_CAFE, "default"])
        eq(b.nm()[0], f"nmcli|connection|modify|uuid|{U_CAFE}|802-11-wireless.cloned-mac-address||802-3-ethernet.cloned-mac-address|", "default clears to empty")
    with bins() as b:
        verbs.run(["config-mac", U_CAFE, "nope"])
        eq((b.nm(), b.toasts()), ([], ["Network|bad action: config-mac"]))


def t_config_mtu_auto_or_in_range():
    with bins() as b:
        verbs.run(["config-mtu", U_CAFE, "1350"])
        eq(b.nm()[0], f"nmcli|connection|modify|uuid|{U_CAFE}|802-11-wireless.mtu|1350|802-3-ethernet.mtu|1350")
    with bins() as b:
        verbs.run(["config-mtu", U_CAFE, "auto"])
        eq(b.nm()[0], f"nmcli|connection|modify|uuid|{U_CAFE}|802-11-wireless.mtu||802-3-ethernet.mtu|")
    for bad in ("575", "9001", "x", ""):
        with bins() as b:
            verbs.run(["config-mtu", U_CAFE, bad])
            eq(b.nm(), [], bad)


def t_config_metered_three_values():
    for value in ("yes", "no", "unknown"):
        with bins() as b:
            verbs.run(["config-metered", U_CAFE, value])
            eq(b.nm(), [f"nmcli|connection|modify|uuid|{U_CAFE}|connection.metered|{value}", f"nmcli|connection|up|uuid|{U_CAFE}"])
    with bins() as b:
        verbs.run(["config-metered", U_CAFE, "maybe"])
        eq(b.nm(), [])


def t_config_autoconnect_modifies_only_never_reconnects():
    with bins() as b:
        verbs.run(["config-autoconnect", U_CAFE, "no"])
        eq(b.nm(), [f"nmcli|connection|modify|uuid|{U_CAFE}|connection.autoconnect|no"], "no connection up call")
    with bins(fail=("connection modify",), err="Error: denied") as b:
        verbs.run(["config-autoconnect", U_CAFE, "yes"])
        eq(b.toasts(), ["Autoconnect Failed|Error: denied"])
    with bins() as b:
        verbs.run(["config-autoconnect", U_CAFE, "maybe"])
        eq(b.nm(), [])


def t_empty_stderr_falls_back_to_a_sentence():
    with bins(fail=("device connect",), err="") as b:
        verbs.run(["dev-connect", "eth0"])
        eq(b.toasts(), ["Connection Failed|Could not connect eth0"])
    with bins(fail=("connection up",), err="") as b:
        verbs.run(["config-ipv4", U_CAFE, "static", "192.168.1.50/24", "192.168.1.1"])
        eq(b.toasts(), ["IPv4 Failed|Saved, but applying it now failed — it will take effect next time this connection comes up"])
    with bins(fail=("networking on",), err="") as b:
        verbs.run(["networking", "on"])
        eq(b.toasts(), ["Failed to Turn Networking On|Could not turn networking on"])


def t_slow_programs_get_long_timeouts():
    calls = []
    keep = C.run
    C.run = lambda *argv, **kw: calls.append((argv, kw.get("timeout"))) or C.Result(0, "", "")
    try:
        verbs.run(["up", U_CAFE, "x"])
        verbs.run(["dns-use", "quad9"])
        verbs.run(["dns-flush"])
    finally: C.run = keep
    eq([c for c in calls if c[0][0] != "notify-send"], [(("nmcli", "connection", "up", "uuid", U_CAFE), 120), (("pkexec", "/usr/local/bin/dns-preset", "quad9"), 300),
                                                          (("resolvectl", "flush-caches"), 300)])
    eq((verbs.ACTION_TIMEOUT, verbs.AUTH_TIMEOUT), (120, 300))


def t_dns_use_runs_the_root_helper():
    with bins() as b:
        verbs.run(["dns-use", "quad9"])
        verbs.run(["dns-use", "custom", "9.9.9.9#dns.quad9.net"])
        eq([c for c in b.calls() if c.startswith("pkexec")], ["pkexec|/usr/local/bin/dns-preset|quad9", "pkexec|/usr/local/bin/dns-preset|custom|9.9.9.9#dns.quad9.net"])
    with bins() as b:
        b.pkexec(126, "denied")
        verbs.run(["dns-use", "quad9"])
        eq(b.toasts(), ["DNS Switch Failed|denied"])
    with bins() as b:
        b.pkexec(1, "Traceback (most recent call last):\n  File \"x\", line 1\nValueError: bad preset")
        verbs.run(["dns-use", "quad9"])
        eq(b.toasts(), ["DNS Switch Failed|ValueError: bad preset"], "the last line of a Python traceback")
    with bins() as b:
        for args in (["dns-use", "evil"], ["dns-use", "custom", "0.0.0.0"], ["dns-use", "custom"], ["dns-use", "quad9", "x"], ["dns-use", "custom", "1.1.1.1\nx"]):
            verbs.run(args)
        eq([c for c in b.calls() if c.startswith("pkexec")], [], "only a known preset or a valid entry reaches the root helper")


def t_dns_flush_runs_resolvectl():
    with bins() as b:
        verbs.run(["dns-flush"])
        eq([c for c in b.calls() if c.startswith("resolvectl")], ["resolvectl|flush-caches"])
        eq(b.toasts(), ["DNS Cache Flushed|Cached DNS lookups cleared"])
    with bins() as b:
        b.resolvectl(1, "Failed to issue method call: Access denied")
        verbs.run(["dns-flush"])
        eq(b.toasts(), ["DNS Flush Failed|Failed to issue method call: Access denied"])
    with bins() as b:
        verbs.run(["dns-flush", "x"])
        eq([c for c in b.calls() if c.startswith("resolvectl")], [], "dns-flush takes no args")


def t_bad_actions_run_nothing():
    cases = [[], ["nope"], ["wifi"], ["wifi", "maybe"], ["wifi", "on", "x"], ["up", "not-a-uuid", "x"], ["up", U_CAFE.upper(), "x\x00y"], ["up", U_CAFE, "x\ny"], ["up", U_CAFE, ""],
             ["forget", U_CAFE + "0", "x"], ["join", "x" * 33], ["join", "é" * 17], ["join", ""], ["disconnect", "bad dev"], ["disconnect", "-x"], ["disconnect", "a" * 16],
             ["dev-connect", ""], ["networking", "wifi"], ["scan", "x"], ["restart", "x"], ["dhcp", "a" * 256], ["dhcp", "x\x1b[0m"], ["forget", U_CAFE, "a" + chr(0x202E) + "b"], ["join", "\udc80x"]]
    with bins() as b:
        for args in cases: verbs.run(args)
        eq(b.nm(), [], "nothing validated, nothing run")
        eq(len(b.toasts()), len(cases), "every refusal says so")
        eq(b.toasts()[:5], ["Network|bad action: (none)", "Network|bad action: nope", "Network|bad action: wifi", "Network|bad action: wifi", "Network|bad action: wifi"])
        eq(b.toasts()[-1], "Network|bad action: join")
        assert all(t.startswith("Network|bad action: ") for t in b.toasts())
    with bins() as b:
        verbs.run(["join", "é" * 16])
        eq(len(b.nm()), 1, "32 bytes is the SSID limit, counted in bytes")


def t_a_crashing_verb_is_a_toast_and_a_log_line():
    logged, keep = [], verbs.syslog.syslog
    verbs.syslog.syslog = logged.append
    old = verbs.VERBS["scan"]
    verbs.VERBS["scan"] = (lambda: 1 / 0, ())
    try:
        with bins() as b:
            verbs.run(["scan"])
            eq(b.toasts(), ["Network|ZeroDivisionError: division by zero"])
    finally: verbs.VERBS["scan"], verbs.syslog.syslog = old, keep
    assert len(logged) == 1 and "ZeroDivisionError" in logged[0]


def t_toasts_are_escaped():
    with bins() as b:
        verbs.run(["join", "<b>&x</b>"])
        eq(b.toasts()[0], "Connecting...|Attempting to connect to open network &lt;b&gt;&amp;x&lt;/b&gt;")


def t_missing_programs_are_toasts():
    with bins() as b:
        (b.root / "bin" / "nmcli").unlink()
        verbs.run(["wifi", "on"])
        verbs.run(["join", "Bar"])
        eq(b.toasts(), ["Failed to Enable Wi-Fi|Could not turn on Wi-Fi", "Connecting...|Attempting to connect to open network Bar", "Connection Failed|nmcli is not available"])
    with bins() as b:
        (b.root / "bin" / "pkexec").unlink()
        verbs.run(["dns-use", "quad9"])
        eq(b.toasts(), ["DNS Switch Failed|pkexec is not available"])
    with bins() as b:
        (b.root / "bin" / "resolvectl").unlink()
        verbs.run(["dns-flush"])
        eq(b.toasts(), ["DNS Flush Failed|resolvectl is not available"])


def t_passphrase_prompt():
    with bins() as b:
        b.pin(PIN_OK)
        eq(connect.ask("Studio 5G"), "hunter2")
        text = Path(str(b.log) + ".in").read_text()
        assert "SETDESC Wi-Fi network Studio 5G\n" in text and "GETPIN\n" in text, text
    with bins() as b:
        b.pin(PIN_OK)
        connect.ask("x\nSETPROMPT evil 100%")
        text = Path(str(b.log) + ".in").read_text()
        assert "SETDESC Wi-Fi network xSETPROMPT evil 100%25\n" in text and text.count("SETPROMPT") == 2, text
    with bins() as b:
        b.pin(PIN_CANCEL)
        eq(connect.ask("x"), None)
    with bins() as b:
        b.pin(PIN_EMPTY)
        eq(connect.ask("x"), "")
    with bins() as b:
        b.pin("OK\nD a%20b%25\nOK")
        eq(connect.ask("x"), "a b%", "Assuan escapes in the answer are decoded")
    with bins() as b:
        b.pin("", 1)
        try: connect.ask("x")
        except C.Err as e: eq(str(e), "the passphrase prompt failed")
        else: raise AssertionError("a crashed pinentry is an error, not an empty passphrase")
    with bins() as b:
        (b.root / "bin" / "pinentry-gnome3").unlink()
        try: connect.ask("x")
        except C.Err as e: eq(str(e), "the passphrase prompt failed")
        else: raise AssertionError("a missing pinentry is an error")


def t_saved_wifi_network_uses_the_scan_view_wording():
    with bins() as b:
        verbs.run(["up-wifi", U_CAFE, "Cafe Libero"])
        eq(b.nm(), [f"nmcli|connection|up|uuid|{U_CAFE}"])
        eq(b.toasts(), ["Connecting...|Connecting to saved network Cafe Libero", "Connection Successful|Successfully connected to Cafe Libero"])
    with bins(fail=("connection up",), err="Error: Secrets were required") as b:
        verbs.run(["up-wifi", U_CAFE, "Cafe Libero"])
        eq(b.toasts()[1:], ["Connection Failed|Error: Secrets were required"])
    with bins(fail=("connection up",), err="") as b:
        verbs.run(["up-wifi", U_CAFE, "Cafe Libero"])
        eq(b.toasts()[1:], ["Connection Failed|Could not connect to Cafe Libero"])
    with bins() as b:
        verbs.run(["up-wifi", "nope", "x"])
        verbs.run(["up-wifi", U_CAFE])
        eq((b.nm(), b.toasts()), ([], ["Network|bad action: up-wifi"] * 2))


def t_refused_actions_are_logged_clean():
    logged, keep = [], verbs.syslog.syslog
    verbs.syslog.syslog = logged.append
    try:
        with bins():
            verbs.run(["join\x1b[1m", "a\nb"])
    finally: verbs.syslog.syslog = keep
    eq(logged, ["net: bad action join [1m ['a b']"])


def t_remaining_fallback_sentences_and_log_caps():
    with bins(fail=("wifi rescan",), err="") as b:
        verbs.run(["scan"])
        eq(b.toasts(), ["Scan Failed|Failed to scan wifi networks"])
    with bins(fail=("connection up",), err="") as b:
        verbs.run(["up", U_CAFE, "Cafe"])
        eq(b.toasts()[1:], ["Connection Failed|Could not connect to Cafe"])
    with bins() as b:
        b.pkexec(1, "")
        verbs.run(["dns-use", "quad9"])
        eq(b.toasts(), ["DNS Switch Failed|Could not switch the DNS"])
    logged, keep = [], verbs.syslog.syslog
    verbs.syslog.syslog = logged.append
    try:
        with bins() as b:
            verbs.run(["v" * 60, "a" * 800])
            eq(b.toasts(), ["Network|bad action: " + "v" * 40])
    finally: verbs.syslog.syslog = keep
    eq(len(logged[0]), 500)
