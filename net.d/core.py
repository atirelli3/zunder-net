# net core: paths, glyphs, running programs, nmcli tables, hostile-text cleaning, notifications, the reopen/verb command strings.
import collections, ipaddress, os, shlex, shutil, subprocess, sys, syslog, traceback, unicodedata

SELF = os.path.realpath(sys.argv[0])
ZUNDER = shutil.which("zunder") or os.path.expanduser("~/.cache/zunder-trial/zunder-0.3.6/zunder")
PRESET = "/etc/systemd/resolved.conf.d/zz-dns-preset.conf"
CUSTOM = os.path.expanduser("~/.config/zunder/dns-custom")
DNS_PRESET_HELPER = "/usr/local/bin/dns-preset"
TIMEOUT = 5
NO_CHARS = {"Cc", "Cf", "Zl", "Zp", "Cs", "Co", "Cn"}
G_NET, G_WIFI, G_ETH, G_DNS, G_IP, G_RESTART, G_SCAN, G_SAVED, G_CHECK, G_CLOCK, G_CIRCLE, G_DNS_ADD, G_DNS_SWITCH, G_INFO, \
    G_ID, G_ALERT, G_COG, G_ROUTER, G_DOMAIN, G_CHIP, G_RULER, G_SIGNAL, G_SHIELD, G_RADIO, G_SPEED, G_AP, G_SYNC, G_GAUGE = map(
    chr, (0xF0003, 0xF05A9, 0xF0200, 0xF01D6, 0xF0A5F, 0xF0709, 0xF16C4, 0xF0E0B, 0xF05E0, 0xF0150, 0xF0766, 0xF041A, 0xF04E1, 0xF02FD,
          0xF0EFE, 0xF05D6, 0xF0493, 0xF11E2, 0xF01D7, 0xF061A, 0xF046D, 0xF04A2, 0xF099D, 0xF043B, 0xF04C5, 0xF0469, 0xF04E6, 0xF029A))

class Err(Exception): pass
Result = collections.namedtuple("Result", "rc out err")


# ═══ running programs
def run(*argv, timeout=TIMEOUT):
    try:
        done = subprocess.run(argv, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, env={**os.environ, "LC_ALL": "C.UTF-8"})
    except OSError: return Result(-1, "", f"{argv[0]} is not available")
    except subprocess.TimeoutExpired: return Result(-1, "", f"{argv[0]} timed out")
    return Result(done.returncode, done.stdout, done.stderr)
def sh(*argv): return run(*argv).out
def nm(*args): return sh("nmcli", *args)
def split_t(line):
    fields, cur, esc = [], "", False
    for ch in line:
        if esc: cur, esc = cur + ch, False
        elif ch == "\\": esc = True
        elif ch == ":": fields, cur = fields + [cur], ""
        else: cur += ch
    return fields + [cur]
def table(*args, fallback="", valid=None):
    done = run("nmcli", "-t", *args)
    n = args[1].count(",") + 1
    parsed = [split_t(l) for l in done.out.splitlines() if l.strip()]
    good = [r for r in parsed if len(r) == n and (valid is None or valid(r))]
    if done.rc: return good, first_line(done.err) or fallback or f"nmcli exited {done.rc}"
    return good, (f"nmcli output not understood ({len(parsed) - len(good)} lines skipped)" if len(good) < len(parsed) else "")
def rows(*args): return table(*args)[0]
def first_line(text): return next((l.strip() for l in text.splitlines() if l.strip()), "")
def last_line(text): return next((l.strip() for l in reversed(text.splitlines()) if l.strip()), "")


# ═══ hostile text
def text(s): return "".join(" " if unicodedata.category(c) in NO_CHARS else c for c in str(s)).strip()


# ═══ notifications and the command strings a row runs
def notify(title, body=""):
    esc = lambda s: text(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    if run("notify-send", "-a", "Network", "--", esc(title), esc(body)).rc: print(f"{text(title)}: {text(body)}", file=sys.stderr)
def fail(title, exc):
    syslog.syslog(text(traceback.format_exc())[:2000])
    notify(title, f"{type(exc).__name__}: {last_line(str(exc))}")
def reopen(query): return f"; {shlex.quote(ZUNDER)} show {shlex.quote(query)}"
def me(*args): return " ".join([shlex.quote(SELF)] + [shlex.quote(a) for a in args])
def act(verb, *args, then=None): return {"run": me("--act", verb, *args) + (reopen(then) if then is not None else "")}
def act_entry(title, verb, *args, then=None): return {"title": title, **act(verb, *args, then=then)}
def static_pair(addr, gw):
    try: a, g = ipaddress.IPv4Interface(addr), ipaddress.IPv4Address(gw)
    except ValueError: return None
    return (a, g) if g in a.network and g != a.ip else None
