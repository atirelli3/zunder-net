# net selftest: the passphrase connect against a fake gi / libnm (what the real one is told, and every way it ends), the pinentry call.
import subprocess, sys, types

import connect
import core as C
from selftest_fx import eq
from selftest_verbs import PIN_CANCEL, PIN_EMPTY, PIN_OK, bins

WIFI, OTHER = 2, 1


class Fake:
    def __init__(self, states=(1, 2), error=None, ssids=("Studio 5G", "Studio 5G"), client_error=None, reason="no-secrets", finish_raises=None):
        self.states, self.error, self.timers, self.deadline, self.pending = list(states), error, [], None, None
        self.client_error, self.reason, self.finish_raises, self.versions, self.deadline_result = client_error, reason, finish_raises, [], None
        self.psk, self.picked, self.deleted, self.added, self.poll_ms, self.deadline_s, self.quit = None, None, False, 0, None, None, False
        self.aps = [self.ap(ssid, 40 + 40 * i) for i, ssid in enumerate(ssids)]

    def ap(self, ssid, strength):
        return types.SimpleNamespace(get_ssid=lambda: types.SimpleNamespace(get_data=lambda: ssid.encode()), get_strength=lambda: strength, get_path=lambda: f"/ap/{strength}")

    def modules(self):
        fk = self
        class Error(Exception):
            def __init__(self, message): self.message = message
        class Loop:
            def quit(self): fk.quit = True
            def run(self):
                if fk.pending: fk.pending()
                for _ in range(10):
                    if fk.quit: return
                    for t in list(fk.timers):
                        if not t(): fk.timers.remove(t)
                fk.deadline_result = fk.deadline()
        profile = types.SimpleNamespace(delete_async=lambda _, cb: (setattr(fk, "deleted", True), cb()))
        def state():
            now = fk.states.pop(0) if len(fk.states) > 1 else fk.states[0]
            if isinstance(now, Exception): raise now
            return now
        active = types.SimpleNamespace(get_state=state, get_connection=lambda: profile)
        if fk.reason is not False: active.get_state_reason = lambda: types.SimpleNamespace(value_nick=fk.reason)
        def add_async(con, dev, path, _, cb):
            fk.added, fk.picked = fk.added + 1, path
            fk.pending = lambda: cb(client, "res")
        def finish(res):
            if fk.finish_raises: raise fk.finish_raises
            if fk.error: raise Error(fk.error)
            return active
        wifi = types.SimpleNamespace(get_device_type=lambda: WIFI, get_access_points=lambda: fk.aps)
        other = types.SimpleNamespace(get_device_type=lambda: OTHER, get_access_points=lambda: 1 / 0)
        client = types.SimpleNamespace(get_devices=lambda: [other, wifi], add_and_activate_connection_async=add_async, add_and_activate_connection_finish=finish)
        sec = types.SimpleNamespace(set_property=lambda k, v: setattr(fk, "psk", (k, v)))
        con = types.SimpleNamespace(add_setting=lambda s: None)
        GLib = types.SimpleNamespace(MainLoop=Loop, Error=Error, timeout_add=lambda ms, fn: (setattr(fk, "poll_ms", ms), fk.timers.append(fn)),
                                     timeout_add_seconds=lambda s, fn: (setattr(fk, "deadline_s", s), setattr(fk, "deadline", fn)))
        def new_client(_):
            if fk.client_error: raise Error(fk.client_error)
            return client
        NM = types.SimpleNamespace(Client=types.SimpleNamespace(new=new_client), DeviceType=types.SimpleNamespace(WIFI=WIFI), utils_ssid_to_utf8=lambda d: d.decode(),
                                   SimpleConnection=types.SimpleNamespace(new=lambda: con), SettingWirelessSecurity=types.SimpleNamespace(new=lambda: sec),
                                   SETTING_WIRELESS_SECURITY_PSK="psk", ActiveConnectionState=types.SimpleNamespace(ACTIVATED=2, DEACTIVATED=4))
        repo = types.ModuleType("gi.repository")
        repo.GLib, repo.NM = GLib, NM
        gi = types.ModuleType("gi")
        gi.require_version = lambda *a: fk.versions.append(a)
        gi.repository = repo
        return {"gi": gi, "gi.repository": repo}


def with_fake(fake, body):
    keep = {k: sys.modules.get(k, False) for k in ("gi", "gi.repository")}
    sys.modules.update(fake.modules())
    try:
        with bins() as b: body(b)
    finally:
        for k, v in keep.items():
            if v is False: sys.modules.pop(k, None)
            else: sys.modules[k] = v


def t_activation_succeeds_with_the_strongest_access_point():
    fk = Fake()
    def body(b):
        connect.activate("Studio 5G", "hunter2")
        eq(b.toasts(), ["Connection Successful|Successfully connected to Studio 5G"])
    with_fake(fk, body)
    eq((fk.psk, fk.picked, fk.added, fk.poll_ms, fk.deadline_s, fk.deleted), (("psk", "hunter2"), "/ap/80", 1, 500, 90, False))
    eq((fk.versions, fk.timers), ([("NM", "1.0")], []), "libnm 1.0 is requested and the poll timer removes itself")


def t_wrong_passphrase_deletes_the_new_profile():
    fk = Fake(states=(1, 4))
    def body(b):
        connect.activate("Studio 5G", "bad")
        eq(b.toasts(), ["Connection Failed|not connected (wrong passphrase?)"])
    with_fake(fk, body)
    assert fk.deleted


def t_libnm_error_is_reported():
    fk = Fake(error="denied")
    with_fake(fk, lambda b: (connect.activate("Studio 5G", "x"), eq(b.toasts(), ["Connection Failed|denied"])))
    assert not fk.deleted


def t_network_out_of_range():
    fk = Fake(ssids=("Other",))
    with_fake(fk, lambda b: (connect.activate("Studio 5G", "x"), eq(b.toasts(), ["Connection Failed|Studio 5G is not in range"])))
    eq(fk.added, 0)


def t_activation_timeout_is_a_failure():
    fk = Fake(states=(1,))
    with_fake(fk, lambda b: (connect.activate("Studio 5G", "x"), eq(b.toasts(), ["Connection Failed|timed out"])))
    assert fk.deleted, "the half-made profile is removed when the activation never finishes"
    eq(fk.deadline_result, False, "the deadline fires once")


def t_missing_libnm_namespace():
    fk = Fake()
    mods = fk.modules()
    def raising(*a): raise ValueError("Namespace NM not available")
    mods["gi"].require_version = raising
    keep = sys.modules.get("gi", False), sys.modules.get("gi.repository", False)
    sys.modules.update(mods)
    try:
        try: connect.activate("Studio 5G", "x")
        except C.Err as e: eq(str(e), "python-gobject is not installed")
        else: raise AssertionError("no libnm, no activation")
    finally:
        for k, v in zip(("gi", "gi.repository"), keep):
            if v is False: sys.modules.pop(k, None)
            else: sys.modules[k] = v


def t_connect_runs_prompt_then_activation():
    fk = Fake()
    def body(b):
        b.pin(PIN_OK)
        connect.connect("Studio 5G")
        eq(b.toasts(), ["Connecting...|Attempting to connect to Studio 5G", "Connection Successful|Successfully connected to Studio 5G"])
        assert not any("hunter2" in c for c in b.calls() if not c.startswith("pinentry"))
    with_fake(fk, body)
    eq(fk.psk, ("psk", "hunter2"))


def t_pinentry_is_called_with_the_exact_script_and_a_timeout():
    seen = {}
    keep = connect.subprocess.run
    def fake(argv, **kw):
        seen.update(argv=argv, **kw)
        return types.SimpleNamespace(stdout="OK\n", returncode=0)
    connect.subprocess.run = fake
    try: eq(connect.ask("Studio"), "")
    finally: connect.subprocess.run = keep
    eq(seen["argv"], ["pinentry-gnome3"])
    eq(seen["input"], "SETTITLE Wi-Fi\nSETDESC Wi-Fi network Studio\nSETPROMPT Passphrase:\nGETPIN\nBYE\n")
    eq(seen["timeout"], 300)
    eq(seen["encoding"], "utf-8")
    assert "text" not in seen
    connect.subprocess.run = lambda *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired("pinentry-gnome3", 300))
    try:
        try: connect.ask("x")
        except C.Err as e: eq(str(e), "the passphrase prompt failed")
        else: raise AssertionError("a timed out prompt is an error")
    finally: connect.subprocess.run = keep


def t_deactivation_reports_the_real_reason():
    for reason, want in (("no-secrets", "wrong passphrase?"), ("login-failed", "wrong passphrase?"), ("device-disconnected", "device disconnected"), ("unknown", "unknown reason"), (False, "unknown reason")):
        fk = Fake(states=(1, 4), reason=reason)
        with_fake(fk, lambda b: (connect.activate("Studio 5G", "x"), eq(b.toasts(), [f"Connection Failed|not connected ({want})"])))
        assert fk.deleted


def t_exceptions_inside_glib_callbacks_become_the_outcome():
    fk = Fake(states=(1, RuntimeError("boom")))
    with_fake(fk, lambda b: (connect.activate("Studio 5G", "x"), eq(b.toasts(), ["Connection Failed|RuntimeError: boom"])))
    fk = Fake(finish_raises=ValueError("bad reply"))
    with_fake(fk, lambda b: (connect.activate("Studio 5G", "x"), eq(b.toasts(), ["Connection Failed|ValueError: bad reply"])))


def t_libnm_down_is_a_toast_not_a_crash():
    fk = Fake(client_error="NetworkManager is not running")
    def body(b):
        b.pin(PIN_OK)
        connect.connect("Studio 5G")
        eq(b.toasts(), ["Connecting...|Attempting to connect to Studio 5G", "Connection Failed|Error: NetworkManager is not running"])
    with_fake(fk, body)


def t_missing_libnm_is_known_before_the_passphrase_is_asked():
    keep = {k: sys.modules.get(k, False) for k in ("gi", "gi.repository")}
    sys.modules["gi"] = None
    try:
        with bins() as b:
            b.pin(PIN_OK)
            connect.connect("Studio 5G")
            eq(b.toasts(), ["Connection Failed|python-gobject is not installed"])
            assert not any(c.startswith("pinentry") for c in b.calls()), "no passphrase prompt"
    finally:
        for k, v in keep.items():
            if v is False: sys.modules.pop(k, None)
            else: sys.modules[k] = v


def t_only_a_cancel_is_silent():
    with bins() as b:
        b.pin("OK\nERR 83886179 Operation cancelled\nOK")
        eq(connect.ask("x"), None)
    with bins() as b:
        b.pin("OK\nERR 83886240 Not supported\nOK")
        try: connect.ask("x")
        except C.Err as e: eq(str(e), "the passphrase prompt failed: 83886240 Not supported")
        else: raise AssertionError("any other pinentry error is reported")


def t_a_crashing_prompt_is_a_toast():
    fk = Fake()
    keep = connect.ask
    connect.ask = lambda ssid: 1 / 0
    try: with_fake(fk, lambda b: (connect.connect("Studio 5G"), eq(b.toasts(), ["Connection Failed|ZeroDivisionError: division by zero"])))
    finally: connect.ask = keep


def t_empty_and_cancelled_prompts():
    for pin, want in ((PIN_EMPTY, ["Password Required|Please enter a password for the network."]), (PIN_CANCEL, [])):
        fk = Fake()
        def body(b):
            b.pin(pin)
            connect.connect("Studio 5G")
            eq(b.toasts(), want)
            eq(fk.added, 0)
        with_fake(fk, body)


def t_passphrase_never_reaches_a_command_line():
    fk = Fake()
    def body(b):
        b.pin(PIN_OK)
        connect.connect("Studio 5G")
        assert not any("hunter2" in c for c in b.calls() if not c.startswith("pinentry"))
    with_fake(fk, body)


def t_pinentry_output_that_is_not_utf8_is_replaced():
    with bins() as b:
        script = b.root / "bin" / "pinentry-gnome3"
        script.unlink()
        script.write_text('#!/bin/sh\nprintf "OK\\nD a\\377\\n"\n')
        script.chmod(0o755)
        eq(connect.ask("x"), "a\ufffd")
