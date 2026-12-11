# net state: what NetworkManager says right now (read-only): networking, radio, active connection, profiles, access points.
import collections, re

import core as C

State = collections.namedtuple("State", "on conn uuid dev kind wifi problem")
WIFI_KIND, WIRED_KIND = "802-11-wireless", "802-3-ethernet"
WIFI_FIELDS = "IN-USE,SSID,BSSID,CHAN,FREQ,RATE,SIGNAL,SECURITY,MODE"
BSSID = re.compile(r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")
PROFILE_FIELDS = "NAME,UUID,TYPE,DEVICE,STATE,TIMESTAMP"
AccessPoint = collections.namedtuple("AccessPoint", "inuse ssid bssid chan freq rate signal security mode")
Profile = collections.namedtuple("Profile", "name uuid kind device state stamp")


def active():
    found, err = C.table("-f", "NAME,UUID,TYPE,DEVICE", "connection", "show", "--active")
    return next(((n, u, d, k) for n, u, k, d in found if k in (WIFI_KIND, WIRED_KIND)), (None, None, None, None)), err
def read():
    done = C.run("nmcli", "networking")
    networking = done.out.strip()
    if networking not in ("enabled", "disabled"): return None, C.first_line(done.err) or "nmcli networking failed"
    (name, uuid, dev, kind), problem = active()
    return State(networking == "enabled", name, uuid, dev, kind, C.nm("radio", "wifi").strip(), problem), ""
def wifi_state(st): return st.wifi if st.wifi in ("enabled", "disabled") else "unreadable"
def ap_ok(r): return r[0].strip() in ("", "*") and bool(BSSID.fullmatch(r[2])) and r[6].isdigit()
def access_points(*extra):
    found, err = C.table("-f", WIFI_FIELDS, "device", "wifi", "list", *extra, "--rescan", "no", fallback="Failed to scan wifi networks", valid=ap_ok)
    return [AccessPoint(*r) for r in found], err
def profiles(kind):
    kinds = kind if isinstance(kind, tuple) else (kind,)
    found, err = C.table("-f", PROFILE_FIELDS, "connection", "show", fallback="Failed to load networks")
    mine = [Profile(*r[:5], int(r[5]) if r[5].isdigit() else 0) for r in found if r[2] in kinds]
    return sorted(mine, key=lambda p: -p.stamp), err
def wifi_device():
    found, err = C.table("-f", "DEVICE,TYPE,STATE", "device", "status")
    return next((d for d, kind, _ in found if kind == "wifi"), ""), err
def nm_props(dev):
    props = {}
    for line in C.nm("-t", "device", "show", dev).splitlines():
        key, *rest = C.split_t(line)
        props.setdefault(re.sub(r"\[\d+\]$", "", key), []).append(":".join(rest))
    return props
def props_get(props, *keys): return ", ".join(v for k in keys for v in props.get(k, []))
def ipv4_method(conn): return (C.nm("-g", "ipv4.method", "connection", "show", "id", conn).splitlines() or [""])[0].strip()
MAC_MODES = ("preserve", "permanent", "random", "stable", "default")
def prop(block, key, default=""): return block.get(key, [default])[0]
def mac_of(block): return prop(block, "802-11-wireless.cloned-mac-address") or prop(block, "802-3-ethernet.cloned-mac-address")
def mtu_of(block): return next((v for v in (prop(block, "802-11-wireless.mtu"), prop(block, "802-3-ethernet.mtu")) if v and v != "auto"), "")
def profile_props(uuids, fields):
    # a vanished uuid makes nmcli stop emitting further blocks entirely (confirmed on real nmcli);
    # keying by each block's own connection.uuid, not by request order, keeps that from misattributing data.
    if not uuids: return {}
    done = C.run("nmcli", "-t", "-f", f"connection.uuid,{fields}", "connection", "show", *(a for u in uuids for a in ("uuid", u)))
    blocks, cur = [], {}
    for line in done.out.splitlines():
        if not line.strip():
            if cur: blocks.append(cur)
            cur = {}
            continue
        key, *rest = C.split_t(line)
        cur.setdefault(re.sub(r"\[\d+\]$", "", key), []).append(":".join(rest))
    if cur: blocks.append(cur)
    return {b["connection.uuid"][0]: b for b in blocks if b.get("connection.uuid")}
