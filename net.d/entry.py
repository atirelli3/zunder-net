# entry: the dispatch shared by `net` and `dns` (--act/--connect/--dns-add/--dns-remove/--scan-ticker/--selftest/show), parameterized by which router builds a plain query.
import json, sys, syslog, traceback

import core as C
import ui


def show(build, raw, prefix="net "):
    try: rows = build(raw)
    except Exception as e:
        syslog.syslog(C.text(traceback.format_exc())[:2000])
        rows = [ui.err_row(f"{type(e).__name__}: {e}", prefix)]
    for row in rows: print(json.dumps(row, ensure_ascii=False))
def guarded(title, fn, *args):
    try: fn(*args)
    except Exception as e: C.fail(title, e)
def main(argv, build, prefix="net "):
    if argv == ["--selftest"]:
        if not sys.stdout.isatty(): sys.exit("net: --selftest needs a terminal")
        import selftest
        selftest.run()
    elif argv == ["--scan-ticker"]:
        import verbs
        guarded("Scan Failed", verbs.scan_ticker)
    elif len(argv) >= 2 and argv[0] == "--act":
        import verbs
        verbs.run(argv[1:])
    elif len(argv) == 2 and argv[0] == "--connect":
        import connect
        guarded("Connection Failed", connect.connect, argv[1])
    elif len(argv) == 2 and argv[0] in ("--dns-add", "--dns-remove"):
        import verbs
        guarded("DNS List Not Saved", verbs.dns_list_edit, argv[0] == "--dns-add", argv[1])
    else: show(build, argv[0] if argv else "", prefix)
