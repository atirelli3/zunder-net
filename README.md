# zunder-net

A [zunder](https://github.com/elyesghazel/zunder) plugin: Network.

Part of the [archx](https://github.com/atirelli3/archx) desktop's zunder plugin suite.

```
net info — everything about the connected network (Enter copies a value)
net on/off — Network On/Off, whichever applies
net wifi on/off — Wi-Fi On/Off (radio), whichever applies
net wifi scan [filter] — Scan Networks: Wi-Fi in range, Enter connects or disconnects, Ctrl+K copies or refreshes
net known [filter] — Known Networks: Wi-Fi + wired profiles, connect/disconnect/forget
net config [key value] — Network Configuration: IPv4, MAC address, Autoconnect, MTU, Metered on the connected profile
dns add <ip>[#tls-name] <name> — Add DNS Server (the `dns` plugin; with a name = DNS over TLS)
dns switch [filter] — Switch DNS (the `dns` plugin): presets and your own servers
```
