# 02 — VPN gateways (sharing one app with friends)

Each shared app has its own WireGuard gateway (wg-easy) inside its stack.
A friend's profile reaches **that app only**: no LAN, no internet, no other
service, no other friend. The household itself uses the router's WireGuard.

| Gateway | Router: forward UDP to 192.168.3.10 | Manage profiles | Friends open |
| --- | --- | --- | --- |
| wg-jellyfin | 51821 | https://vpn-jellyfin.home.aperture.blue | `http://dash.aperture.blue` → start page (Jellyfin, requests, download apps; their login: `ARR_USERNAME`/`ARR_PASSWORD`, set by `bin/arr-auth`) |
| wg-immich | 51822 | https://vpn-immich.home.aperture.blue | `http://dash.aperture.blue` (Immich) |
| wg-minecraft | 51824 | https://vpn-minecraft.home.aperture.blue | `http://dash.aperture.blue` (server address, map, files) |

Login: `admin`, password = `WG_ADMIN_PASSWORD` in the stack's variables
(Portainer, or `grep WG_ADMIN /srv/homelab/stacks/<stack>/.env`).

## Give someone access
1. Open the gateway's page, **New client**, name it after the person/device.
2. Show the QR code to their phone (WireGuard app), or download the `.conf`
   (PC, Raspberry Pi: `sudo cp x.conf /etc/wireguard/wg0.conf && sudo systemctl enable --now wg-quick@wg0`).
3. Revoke: disable or delete the client. Takes effect immediately.

Profiles only route the gateway's own address, so the person's internet
traffic stays direct. Their **DNS** goes to the gateway (`DNS = 10.8N.0.1`):
a small resolver behind it (CoreDNS, `host/wg/Corefile`) gives the shared
apps **the same names as at home**, pointing at the gateway instead of
nautilus, and forwards everything else to 1.1.1.1 / 9.9.9.9. It keeps no
query log and answers no other `*.home.aperture.blue` name.

So friends and you use the same links, with HTTPS:

| VPN | Start page | Names |
| --- | --- | --- |
| Jellyfin | `https://dash-jellyfin.home.aperture.blue` | `jellyfin.` `requests.` `sonarr.` `radarr.` `prowlarr.` `sabnzbd.` `bazarr.` `transmission.` |
| Immich | `https://dash-immich.home.aperture.blue` | `photos.` |
| Minecraft | `https://dash-minecraft.home.aperture.blue` | `map.` `mc-files.`, game server `mc.home.aperture.blue` |

Short address: `http://dash.aperture.blue` (redirects to the
start page of the VPN in use). In the Jellyfin and Immich apps the server is
`https://jellyfin.home.aperture.blue` / `https://photos.home.aperture.blue`.

How: port 443 (and 80) of each gateway lands on a small Caddy proxy
(`stacks/<stack>/friends/`) that only knows that VPN's apps, on the stack's
internal share network. Its certificate covers **only that VPN's names**:
Traefik gets it from Let's Encrypt with a second resolver
(`stacks/infra/traefik/dynamic/friend-certs.yml`) and `certs-dumper` copies it
to `/srv/appdata/infra/friend-certs/`; Caddy reloads it when renewed. The
`*.home` wildcard key never leaves Traefik.

The game server is also public: TCP 25565 is published on nautilus and the
router forwards it, so players can simply use `dyn.aperture.blue` without
any VPN. Offline mode lets anyone pick any name, so the whitelist is on
(`MC_WHITELIST_PLAYERS`, ops in `MC_OPS` bypass it); add players there before
they join, then "Update the stack". Names are case-sensitive (offline UUIDs are
computed from them); console `/whitelist` edits are replaced at the next start. Through the Minecraft VPN the name `mc.home.aperture.blue` still
works. Without DNS (IP only), apps stay reachable
on their own ports: Jellyfin `10.81.0.1:8096`, Seerr `:5055`, Sonarr `:8989`,
Radarr `:7878`, Prowlarr `:9696`, SABnzbd `:8080`, Bazarr `:6767`,
Transmission `:9091`, Immich
`10.82.0.1:2283`, map `10.84.0.1:8123`.

Adding an app to a VPN: its name in `host/wg/Corefile`, in the VPN's
`friend-certs.yml` sans, a site in its `friends/Caddyfile`, a link in
`friends/index.html`; then pull, redeploy infra + the stack, restart
`dns-<stack>`, run the isolation test.
If Traefik doesn't issue the changed certificate (no new folder in
`/srv/appdata/infra/friend-certs/`), it thinks the old one still covers it:
`docker stop traefik && sudo mv /srv/appdata/infra/acme/friends-acme.json{,.old} && docker start traefik`,
wait ~2 min (if `friends-acme.json` is still 0 bytes, `docker restart traefik`
once more: the first start may not request anything), `docker restart friends-<stack>`,
then delete the `.old` file. Symptom of this case: a new folder named after one of
the added names (e.g. `transmission.home.aperture.blue/`) instead of `dash-<stack>.…/`.

Catch: while the VPN is switched on, the friend's DNS depends on nautilus.
If nautilus is down, their internet looks dead until they switch the VPN
off. For someone who keeps it always on, edit their client in the gateway's
page and clear its DNS field (they then use the IPs and ports listed above).

Profiles created before 2026-12-05 have no DNS line: delete and recreate
them, or add `DNS = 10.8N.0.1` under `[Interface]` in their app.

## How isolation is enforced (and tested)
- `host/wg/wg-guard.sh` runs inside each gateway at every start (and every
  10 s): clients may reach only the listed app port(s); the container refuses
  to start if the rules cannot be applied. Settings in the web UI cannot loosen it.
- The VPN's HTTPS proxy only has a certificate and a route for that VPN's
  names; the test checks that `vault.` is unreachable by name and by Host header.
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
