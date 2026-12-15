# Network

everything about the connected network (Enter copies a value)

Part of the [zunder](https://github.com/atirelli3/zunder) launcher plugin set used by [archx](https://github.com/atirelli3/archx) — see it listed in [zunder-plugins](https://github.com/atirelli3/zunder-plugins). Vendored into archx by commit + sha256 pin in `tools/vendor/zunder-plugins.txt`.

## Commands

- `net info` — everything about the connected network (Enter copies a value)
- `net on/off` — Network On/Off, whichever applies
- `net wifi on/off` — Wi-Fi On/Off (radio), whichever applies
- `net wifi scan [filter]` — Scan Networks: Wi-Fi in range, Enter connects or disconnects, Ctrl+K copies or refreshes
- `net known [filter]` — Known Networks: Wi-Fi + wired profiles, connect/disconnect/forget
- `net config [key value]` — Network Configuration: IPv4, MAC address, Autoconnect, MTU, Metered on the connected profile
- `dns add <ip>[#tls-name] <name>` — Add DNS Server (the `dns` plugin, with a name = DNS over TLS)
- `dns switch [filter]` — Switch DNS (the `dns` plugin): presets and your own servers

## Demo

![Network demo](demo.gif)

## Requirements

Needs the [zunder](https://github.com/atirelli3/zunder) launcher itself. See the plugin's own source for any further runtime dependency.
