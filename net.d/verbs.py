# net verbs: every action that changes something. `net --act <verb> <args>` runs here; check() validates each argument first, nmcli gets an argv list.
import re, subprocess, sys, syslog, time

import core as C
import dns
import state

RESTART_PAUSE, SCAN_TICKS, QUICK_TIMEOUT = 1, 6, 5
ACTION_TIMEOUT, AUTH_TIMEOUT = 120, 300
UUID = re.compile(r"[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}")
IPV4_TEXT = re.compile(r"[0-9.]{7,15}(/[0-9]{1,2})?")
DEVICE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@-]{0,14}")
MAX_NAME, MAX_SSID = 255, 32


def printable_name(s, limit=MAX_NAME): return 0 < len(s.encode("utf-8", "replace")) <= limit and s.isprintable()
def ssid_ok(s): return printable_name(s, MAX_SSID)
def onoff(s): return s in ("on", "off")
def uuid_ok(s): return bool(UUID.fullmatch(s))
def device_ok(s): return bool(DEVICE.fullmatch(s))
def ipv4_text(s): return bool(IPV4_TEXT.fullmatch(s))
def preset_ok(s): return s in dns.LABELS
def mac_mode_ok(s): return s in state.MAC_MODES
def mtu_ok(s): return s == "auto" or (s.isdigit() and 576 <= int(s) <= 9000)
def metered_ok(s): return s in ("yes", "no", "unknown")
def yesno(s): return s in ("yes", "no")


def nmcli(*args): return C.run("nmcli", *args, timeout=ACTION_TIMEOUT)
def toast_failed(title, done, fallback, last=False): C.notify(title, (C.last_line(done.err) if last else C.first_line(done.err)) or fallback)


# ═══ Wi-Fi radio, networking, scan
def do_wifi(mode):
    if mode == "state":
        if nmcli("radio", "wifi").rc: C.notify("Wi-Fi State Unreadable", "Could not read the Wi-Fi state")
        return
    verb, past = ("Enable", "Enabled") if mode == "on" else ("Disable", "Disabled")
    if nmcli("radio", "wifi", mode).rc: return C.notify(f"Failed to {verb} Wi-Fi", f"Could not turn {mode} Wi-Fi")
    C.notify(f"Wi-Fi {past}", f"Wi-Fi has been turned {mode} successfully")
def do_networking(mode):
    done = nmcli("networking", mode)
    if done.rc: toast_failed(f"Failed to Turn Networking {mode.title()}", done, f"Could not turn networking {mode}")
def do_restart():
    C.notify("Restarting Wi-Fi", "Please wait while Wi-Fi services restart...")
    if nmcli("radio", "wifi", "off").rc > 0: return C.notify("Failed to Restart Wi-Fi", "Could not turn off Wi-Fi")
    time.sleep(RESTART_PAUSE)
    if nmcli("radio", "wifi", "on").rc and nmcli("radio", "wifi", "on").rc: return C.notify("Failed to Restart Wi-Fi", "Could not turn on Wi-Fi: Wi-Fi may be off")
    C.notify("Wi-Fi Restarted", "Wi-Fi services have been restarted successfully")
def spawn_scan_ticker(popen=subprocess.Popen):
    popen([sys.executable, C.SELF, "--scan-ticker"], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def do_scan(spawn=spawn_scan_ticker):
    done = nmcli("device", "wifi", "rescan")
    if done.rc: return toast_failed("Scan Failed", done, "Failed to scan wifi networks")
    try: spawn()
    except OSError as e: C.notify("Scan Failed", str(e))
def scan_ticker(sleep=time.sleep, run=subprocess.run):
    # ponytail: nmcli's AP cache has no BlueZ-style "stuck Discovering" risk, so unlike bt's ticker
    # this one just ticks a plain refresh, no scanning marker / "Scanning…" row needed.
    for _ in range(SCAN_TICKS):
        sleep(1)
        try: run((C.ZUNDER, "refresh", "net wifi scan"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=QUICK_TIMEOUT)
        except (OSError, subprocess.TimeoutExpired) as e: syslog.syslog(f"net wifi scan: refresh tick failed: {type(e).__name__}: {e}"[:500])


# ═══ connect, disconnect, forget
def connecting(run_nmcli, begin, ok_title, ok_body, bad_body):
    C.notify("Connecting...", begin)
    done = run_nmcli()
    if done.rc: return toast_failed("Connection Failed", done, bad_body)
    C.notify(ok_title, ok_body)
def do_join(ssid):
    if ssid.startswith("-"): return C.notify("Connection Failed", f"Unsupported network name {ssid}")
    connecting(lambda: nmcli("device", "wifi", "connect", ssid), f"Attempting to connect to open network {ssid}", "Connection Successful",
               f"Successfully connected to {ssid}", f"Could not connect to {ssid}")
def do_up(uuid, name):
    connecting(lambda: nmcli("connection", "up", "uuid", uuid), f"Connecting to {name}", "Connected", f"Successfully connected to {name}", f"Could not connect to {name}")
def do_up_wifi(uuid, name):
    connecting(lambda: nmcli("connection", "up", "uuid", uuid), f"Connecting to saved network {name}", "Connection Successful", f"Successfully connected to {name}",
               f"Could not connect to {name}")
def do_dev_connect(dev):
    done = nmcli("device", "connect", dev)
    if done.rc: toast_failed("Connection Failed", done, f"Could not connect {dev}")
def do_disconnect(dev):
    C.notify("Disconnecting...", "Disconnecting from current network")
    done = nmcli("device", "disconnect", dev)
    if done.rc: return toast_failed("Disconnect Failed", done, "Could not disconnect from current network")
    C.notify("Disconnected", "Successfully disconnected from current network")
def do_disconnect_wifi():
    dev, err = state.wifi_device()
    if err: return C.notify("Disconnect Failed", err)
    if not dev: return C.notify("Disconnect Failed", "No Wi-Fi device found")
    do_disconnect(dev)
def do_forget(uuid, name):
    C.notify("Forgetting Network", f"Removing {name} from saved networks")
    done = nmcli("connection", "delete", "uuid", uuid)
    if done.rc: return toast_failed("Failed to Forget Network", done, f"Could not remove {name}")
    C.notify("Network Forgotten", f"{name} has been removed from saved networks")


# ═══ net config: by UUID, modify-then-up (autoconnect is modify-only)
def modify_and_up(title, uuid, *settings):
    saved = nmcli("connection", "modify", "uuid", uuid, *settings)
    if saved.rc: return toast_failed(title, saved, "Could not apply the setting")
    done = nmcli("connection", "up", "uuid", uuid)
    if done.rc: toast_failed(title, done, "Saved, but applying it now failed — it will take effect next time this connection comes up")
def do_config_ipv4(uuid, mode, addr="", gw=""):
    if mode == "dhcp": modify_and_up("IPv4 Failed", uuid, "ipv4.method", "auto", "ipv4.addresses", "", "ipv4.gateway", "")
    else: modify_and_up("IPv4 Failed", uuid, "ipv4.method", "manual", "ipv4.addresses", addr, "ipv4.gateway", gw)
def do_config_mac(uuid, mode):
    real = "" if mode == "default" else mode
    modify_and_up("MAC Address Failed", uuid, "802-11-wireless.cloned-mac-address", real, "802-3-ethernet.cloned-mac-address", real)
def do_config_mtu(uuid, value):
    real = "" if value == "auto" else value
    modify_and_up("MTU Failed", uuid, "802-11-wireless.mtu", real, "802-3-ethernet.mtu", real)
def do_config_metered(uuid, value): modify_and_up("Metered Failed", uuid, "connection.metered", value)
def do_config_autoconnect(uuid, value):
    done = nmcli("connection", "modify", "uuid", uuid, "connection.autoconnect", value)
    if done.rc: toast_failed("Autoconnect Failed", done, "Could not apply the setting")


# ═══ DNS
def do_dns_use(key, entry=None):
    done = C.run("pkexec", C.DNS_PRESET_HELPER, key, *([entry] if entry else []), timeout=AUTH_TIMEOUT)
    if done.rc: toast_failed("DNS Switch Failed", done, "Could not switch the DNS", last=True)
def do_dns_flush():
    done = C.run("resolvectl", "flush-caches", timeout=AUTH_TIMEOUT)
    if done.rc: return toast_failed("DNS Flush Failed", done, "Could not flush the DNS cache", last=True)
    C.notify("DNS Cache Flushed", "Cached DNS lookups cleared")
def dns_list_edit(add, line):
    entry, _, label = line.partition(" ")
    if not dns.dns_entry(entry): return C.notify("DNS Server Not Added", f"Not a DNS server: {entry}")
    if add and not dns.label_required(label): return C.notify("DNS Server Not Added", "Invalid label")
    lines, problem = dns.read_list()
    if problem: return C.notify("DNS List Not Saved", problem)
    try: dns.save_custom([l for l in lines if l.strip().split(" ", 1)[0] != entry] + ([line] if add else []))
    except OSError as e: C.notify("DNS List Not Saved", f"Could not save the DNS list: {e}")


VERBS = {"wifi": (do_wifi, (lambda s: onoff(s) or s == "state",)), "networking": (do_networking, (onoff,)), "restart": (do_restart, ()), "scan": (do_scan, ()),
         "join": (do_join, (ssid_ok,)), "up": (do_up, (uuid_ok, printable_name)), "up-wifi": (do_up_wifi, (uuid_ok, printable_name)), "dev-connect": (do_dev_connect, (device_ok,)),
         "disconnect": (do_disconnect, (device_ok,)), "disconnect-wifi": (do_disconnect_wifi, ()), "forget": (do_forget, (uuid_ok, printable_name)),
         "dns-use": (do_dns_use, (preset_ok,)), "dns-flush": (do_dns_flush, ()), "config-ipv4": (do_config_ipv4, (uuid_ok,)), "config-mac": (do_config_mac, (uuid_ok, mac_mode_ok)),
         "config-mtu": (do_config_mtu, (uuid_ok, mtu_ok)), "config-metered": (do_config_metered, (uuid_ok, metered_ok)), "config-autoconnect": (do_config_autoconnect, (uuid_ok, yesno))}
def check(verb, args):
    if verb == "dns-use" and args[:1] == ["custom"]: return len(args) == 2 and bool(dns.dns_entry(args[1]))
    if verb == "config-ipv4":
        if len(args) == 2: return uuid_ok(args[0]) and args[1] == "dhcp"
        return len(args) == 4 and uuid_ok(args[0]) and args[1] == "static" and C.static_pair(args[2], args[3]) is not None
    if verb not in VERBS or len(args) != len(VERBS[verb][1]): return False
    return all(ok(a) for ok, a in zip(VERBS[verb][1], args))
def run(argv):
    verb, args = (argv[0], argv[1:]) if argv else ("", [])
    if not check(verb, args):
        syslog.syslog(f"net: bad action {C.text(verb)} {[C.text(a) for a in args]}"[:500])
        return C.notify("Network", f"bad action: {C.text(verb)[:40] or '(none)'}")
    try: VERBS[verb][0](*args)
    except Exception as e: C.fail("Network", e)
