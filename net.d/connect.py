# net connect: `net --connect <ssid>` asks the passphrase in a pinentry popup, then libnm adds and activates the profile; the passphrase never reaches argv.
import subprocess, urllib.parse

import core as C

PINENTRY = "pinentry-gnome3"
CANCELLED = "83886179"
ACTIVATE_SECONDS = 90
POLL_MS = 500
WRONG_PASSPHRASE = {"no-secrets": "wrong passphrase?", "login-failed": "wrong passphrase?"}


def ask(ssid):
    desc = "".join(c for c in ssid if c.isprintable()).replace("%", "%25")
    script = f"SETTITLE Wi-Fi\nSETDESC Wi-Fi network {desc}\nSETPROMPT Passphrase:\nGETPIN\nBYE\n"
    try: done = subprocess.run([PINENTRY], capture_output=True, encoding="utf-8", errors="replace", timeout=300, input=script)
    except (OSError, subprocess.TimeoutExpired): raise C.Err("the passphrase prompt failed") from None
    lines = done.stdout.splitlines()
    error = next((l for l in lines if l.startswith("ERR")), None)
    if error and CANCELLED in error: return None
    if error: raise C.Err(f"the passphrase prompt failed: {error[4:]}")
    secret = next((l[2:] for l in lines if l.startswith("D ")), None)
    if secret is None and done.returncode: raise C.Err("the passphrase prompt failed")
    return urllib.parse.unquote(secret or "")


def load_libnm():
    try:
        import gi
        gi.require_version("NM", "1.0")
        from gi.repository import GLib, NM
    except (ImportError, ValueError): raise C.Err("python-gobject is not installed") from None
    return GLib, NM


def deactivation_reason(ac):
    try: nick = ac.get_state_reason().value_nick
    except Exception: nick = ""
    return f"not connected ({WRONG_PASSPHRASE.get(nick) or nick.replace('-', ' ') if nick and nick != 'unknown' else 'unknown reason'})"


def activate(ssid, psk):
    GLib, NM = load_libnm()
    client = NM.Client.new(None)
    for dev in client.get_devices():
        aps = [a for a in dev.get_access_points() if a.get_ssid() and NM.utils_ssid_to_utf8(a.get_ssid().get_data()) == ssid] \
            if dev.get_device_type() == NM.DeviceType.WIFI else []
        if aps: break
    else: return C.notify("Connection Failed", f"{ssid} is not in range")
    con = NM.SimpleConnection.new()
    sec = NM.SettingWirelessSecurity.new()
    sec.set_property(NM.SETTING_WIRELESS_SECURITY_PSK, psk)
    con.add_setting(sec)
    loop, outcome, created = GLib.MainLoop(), [], []

    def finish(result):
        outcome.append(result)
        if created and result is not True: created[0].delete_async(None, lambda *_: loop.quit())
        else: loop.quit()

    def done(c, res):
        try: ac = c.add_and_activate_connection_finish(res)
        except GLib.Error as e: return finish(e.message)
        except Exception as e: return finish(f"{type(e).__name__}: {e}")
        created.append(ac.get_connection())

        def poll():
            try:
                now = ac.get_state()
                if now == NM.ActiveConnectionState.ACTIVATED: finish(True)
                elif now == NM.ActiveConnectionState.DEACTIVATED: finish(deactivation_reason(ac))
                else: return True
            except Exception as e: finish(f"{type(e).__name__}: {e}")
            return False
        GLib.timeout_add(POLL_MS, poll)

    def timeout():
        if not outcome: finish("timed out")
        return False
    client.add_and_activate_connection_async(con, dev, max(aps, key=lambda a: a.get_strength()).get_path(), None, done)
    GLib.timeout_add_seconds(ACTIVATE_SECONDS, timeout)
    loop.run()
    if outcome == [True]: return C.notify("Connection Successful", f"Successfully connected to {ssid}")
    C.notify("Connection Failed", outcome[0])


def connect(ssid):
    try:
        load_libnm()
        psk = ask(ssid)
        if psk is None: return
        if not psk: return C.notify("Password Required", "Please enter a password for the network.")
        C.notify("Connecting...", f"Attempting to connect to {ssid}")
        activate(ssid, psk)
    except C.Err as e: C.notify("Connection Failed", str(e))
    except Exception as e: C.fail("Connection Failed", e)
