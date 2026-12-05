# 02 — VPN gateways (sharing one app with friends)

Each shared app has its own WireGuard gateway (wg-easy) inside its stack.
A friend's profile reaches **that app only**: no LAN, no internet, no other
service, no other friend. The household itself uses the router's WireGuard.

| Gateway | Router: forward UDP to 192.168.3.10 | Manage profiles | Friends open |
| --- | --- | --- | --- |
| wg-jellyfin | 51821 | https://vpn-jellyfin.home.aperture.blue | Jellyfin `http://10.81.0.1`, requests `:5055`; download manager: Sonarr `:8989`, Radarr `:7878`, Prowlarr `:9696`, SABnzbd `:8080`, Bazarr `:6767` (login `ARR_USERNAME`/`ARR_PASSWORD`, set by `bin/arr-auth`) |
| wg-immich | 51822 | https://vpn-immich.home.aperture.blue | Immich `http://10.82.0.1` |
| wg-minecraft | 51824 | https://vpn-minecraft.home.aperture.blue | Minecraft server `10.84.0.1` |

Login: `admin`, password = `WG_ADMIN_PASSWORD` in the stack's variables
(Portainer, or `grep WG_ADMIN /srv/homelab/stacks/<stack>/.env`).

## Give someone access
1. Open the gateway's page, **New client**, name it after the person/device.
2. Show the QR code to their phone (WireGuard app), or download the `.conf`
   (PC, Raspberry Pi: `sudo cp x.conf /etc/wireguard/wg0.conf && sudo systemctl enable --now wg-quick@wg0`).
3. Revoke: disable or delete the client. Takes effect immediately.

Profiles only route the gateway's own address, so the person's internet
traffic stays direct. Their **DNS** goes to the gateway (`DNS = 10.8N.0.1`):
a small resolver behind it (CoreDNS, `host/wg/Corefile`) answers the
friendly names below and forwards everything else to 1.1.1.1 / 9.9.9.9. It
keeps no query log and never answers `*.home.aperture.blue`.

| Name (with the VPN on) | Goes to |
| --- | --- |
| `jellyfin.friends.aperture.blue` | Jellyfin |
| `requests.friends.aperture.blue:5055` | Seerr |
| `sonarr.` / `radarr.` / `prowlarr.` / `sabnzbd.` / `bazarr.friends.aperture.blue` + port | download apps |
| `photos.friends.aperture.blue` | Immich |
| `mc.friends.aperture.blue` | Minecraft server (in the game) |
| `map.friends.aperture.blue` | Minecraft live map |

Catch: while the VPN is switched on, the friend's DNS depends on nautilus.
If nautilus is down, their internet looks dead until they switch the VPN
off. For someone who keeps it always on, edit their client in the gateway's
page and clear its DNS field (they then use the IPs, e.g. `http://10.81.0.1`).

Profiles created before 2026-12-05 have no DNS line: delete and recreate
them, or add `DNS = 10.8N.0.1` under `[Interface]` in their app.

## How isolation is enforced (and tested)
- `host/wg/wg-guard.sh` runs inside each gateway at every start (and every
  10 s): clients may reach only the listed app port(s); the container refuses
  to start if the rules cannot be applied. Settings in the web UI cannot loosen it.
- `wg-host-guard.service` on the host drops any new connection coming out of the
  gateways' edge networks (172.31.80.0/20): second, independent layer. The
  resolvers' own networks (172.31.96.0/20) may only send DNS to 1.1.1.1 / 9.9.9.9.
- `host/wg/set-defaults <stack>` sets profile defaults (DNS = gateway, AllowedIPs = gateway only, keepalive 25 s).
- `host/wg/isolation-test <stack>` connects two hostile test peers and checks
  that only the app and the DNS answer (and DNS refuses household names). **Run it after any change to a gateway, before
  handing out profiles.** Exit 0 = PASS.

## Public address
Profiles embed the endpoint `WG_PUBLIC_HOST` = `dyn.aperture.blue` (OVH dynDNS),
so they keep working when the home IP changes.
