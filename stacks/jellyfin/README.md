# Jellyfin, downloads and Seerr: first setup

This one stack holds the whole media chain: Jellyfin (watch), Seerr
(request), Sonarr/Radarr (find and import), Prowlarr (indexers), Bazarr
(subtitles) and two download clients, SABnzbd (Usenet) and Transmission
(torrents).

## Usenet or torrents: what's the difference

|  | Usenet (SABnzbd) | Torrents (Transmission) |
| --- | --- | --- |
| Where files come from | your provider's servers, over TLS | other people's computers (peers) |
| What you need | a **provider** (paid, ~3–10 €/month: the servers) + an **indexer** (NZB search site, often ~10 €/year) | nothing paid: public trackers, added in Prowlarr |
| Who sees you | only the provider | every peer sees your IP (hence the VPN, below) |
| You upload? | never | yes, while seeding (that is how torrents work) |
| Speed | your full line, steady | depends on how many peers have it |
| Old / obscure stuff | depends on provider retention (years) | depends on someone still seeding |
| Files land in | `/data/downloads/movies` or `/tv`, then moved | `/data/torrents/movies` or `/tv`, then hardlinked (keeps seeding, no double space) |

## Languages (what gets downloaded, what Jellyfin shows)

- **Audio:** English. A French film stays in French. Another original
  (Korean, Japanese, ...) is taken only when no English dub is found.
  Dubs in any other language (e.g. a French dub of an American film) are
  refused; a release with a French dub *next to* the right language is
  only taken when nothing cleaner exists (its default track is often French).
  These are the custom formats *Audio: English*, *Audio: original*,
  *VO française*, *Extra French audio*, *MULTi release*, *Wrong language* in
  Radarr/Sonarr (Settings → Custom Formats, scores in Settings → Profiles);
  the scoring table is at `LANGUAGE RULES` in `bin/setup-media`.
- **Subtitles (Bazarr, profile *English + French*):** English subtitles
  for English audio, French subtitles unless the audio is French. Free
  providers only; an OpenSubtitles.com account (free) finds many more:
  Bazarr → Settings → Providers.
- **Jellyfin:** subtitles *Always*, English (set for users still on the
  defaults; each user can change it under their profile → Subtitles). So
  English films play with English subtitles, French films without.
  After adding Jellyfin users, run `bin/setup-media` again.

Quality: Seerr requests use the **HD-1080p** profile (1080p Blu-ray/WEB,
no ~30 GB remuxes).

## Indexers

Prowlarr has public torrent indexers (no account): Knaben (searches many
sites, incl. 1337x and EZTV), YTS, The Pirate Bay, LimeTorrents, and the
French Torrent9 and World-torrent (French films). Sites behind Cloudflare
(1337x, EZTV direct) are left out. Add a Usenet indexer there when you have
one; `PUBLIC_INDEXERS` in `bin/setup-media` lists the torrent ones.

Sonarr/Radarr search both kinds of indexers in Prowlarr. When the same
release exists on both, their default **delay profile** (Settings →
Profiles) prefers Usenet; change *Preferred protocol* there if you want
torrents first. In the queue (Activity) the column *Protocol* shows which
one fetched each item.

**Shortcut:** after the Jellyfin wizard (step 1, first part: your admin
account) and Seerr's Jellyfin sign-in (step 3, items 1–3), run

```sh
bin/setup-media
```

It wires everything else together with the API keys it reads from the apps'
own config files (libraries, NVENC, root folders, SABnzbd and Transmission
in Radarr/Sonarr, Transmission folders and seed limits, language rules,
public torrent indexers, subtitle languages and providers,
Jellyfin refresh, Prowlarr → Radarr/Sonarr, Bazarr → Sonarr/Radarr, Seerr →
Radarr/Sonarr, finishes Seerr's wizard). Safe to re-run: it only adds what
is missing. Left for you: the Usenet provider in SABnzbd and a Usenet
indexer in Prowlarr (only if you want Usenet), an optional OpenSubtitles.com
account in Bazarr, and users. The manual steps below are what it does, for reference.


Do it in this order: Jellyfin → the download apps → Seerr.
Seerr needs Jellyfin libraries and the Radarr/Sonarr root folders to exist,
otherwise its **Continue** button stays disabled.

The folders already exist (`sudo bin/prepare-dirs` creates them):

| On disk | Jellyfin sees | Sonarr/Radarr/SABnzbd see |
| --- | --- | --- |
| `/mnt/data/media/movies` | `/media/movies` | `/data/movies` |
| `/mnt/data/media/shows` | `/media/shows` | `/data/shows` |
| `/mnt/data/media/downloads` | — | `/data/downloads` (SABnzbd, finished) |
| `/mnt/data/media/torrents` | — | `/data/torrents` (Transmission, finished + seeding) |
| `/mnt/scratch/sabnzbd` | — | `/incomplete` (SABnzbd, unpacking) |
| `/mnt/scratch/transmission` | — | `/incomplete` (Transmission, partial files) |

App settings live in `/srv/appdata/jellyfin/<app>`.

Apps talk to each other by container name over Docker networks: use
`http://jellyfin:8096`, `sonarr:8989`, `radarr:7878`, `sabnzbd:8080`,
`transmission:9091`, `prowlarr:9696` inside the apps, never the
`https://….home.aperture.blue` names.

## 1. Jellyfin — https://jellyfin.home.aperture.blue

Setup wizard:

1. **Language**: your choice.
2. **User**: your admin name and a strong password (save it in Vaultwarden).
3. **Media libraries** (can also be done later in Dashboard → Libraries):
   - *Add Media Library* → type **Movies**, name `Movies`, folder `/media/movies`.
   - *Add Media Library* → type **Shows**, name `Shows`, folder `/media/shows`.
   - Optional: type **Music**, folder `/music` (Navidrome stays the main player).
   - Keep the default metadata options; set *Preferred download language*
     and *Country* to yours.
4. **Metadata language**: same as above.
5. **Remote access**: keep *Allow remote connections* **on** (friends come
   through the VPN gateway); turn *Enable automatic port mapping* **off**.
6. Finish, sign in.

Then in **Dashboard**:

- **Playback → Transcoding**: Hardware acceleration **NVIDIA NVENC**; tick
  the codecs H264, HEVC, VC1, VP9, AV1 decoding, and *Allow encoding in HEVC*.
  Save. (The RTX 3060 is shared with Ollama; transcoding needs ~300 MB VRAM.)
- **Networking**: *Known proxies* `172.20.0.0/16` (Traefik's network; lets
  Jellyfin see real client IPs). *Published server URIs*: leave empty.
- **API Keys** → `+` → name `seerr`: copy it for step 3.
- **Users**: one account per friend/family member. Untick *Allow media
  deletion*; untick *Allow remote access* only for household-only users.

## 2. Download apps

Each has a login already (`ARR_USERNAME` / `ARR_PASSWORD` in this stack's
variables in Portainer, set by `bin/arr-auth`; Transmission takes it from
the compose file). `bin/creds arr` prints it.

**SABnzbd** — https://sabnzbd.home.aperture.blue

1. Wizard: language, then your **Usenet provider** (host, port 563, SSL on,
   username, password, connections as your plan allows). *Test server*.
2. Folders are already set: temporary `/incomplete`, completed
   `/data/downloads`. Don't change them.
3. Config → Categories: make sure `movies` and `tv` exist (defaults do).
4. Config → General: copy the **API key** (for Sonarr and Radarr).

**Transmission** — https://transmission.home.aperture.blue

Nothing to set by hand: `bin/setup-media` points finished downloads to
`/data/torrents`, partial files to `/incomplete`, and stops seeding at ratio
1.0 or after 30 min idle (`SEED_RATIO` / `SEED_IDLE_MIN` in the script).
Radarr/Sonarr add torrents with a category (`movies` / `tv`, a subfolder)
and remove them once imported and done seeding. The peer port is 51413:
forwarding it (TCP+UDP) on the router to 192.168.3.10 is optional, it only
brings more peers. Friends on the Jellyfin VPN reach it too
(`https://transmission.home.aperture.blue`, start page link).

**Prowlarr** — https://prowlarr.home.aperture.blue

1. Indexers → *Add Indexer* → your Usenet indexer(s), with their API key,
   and/or torrent indexers (filter *Protocol: torrent*; public ones need no
   account). Prowlarr pushes each one to Radarr/Sonarr with its protocol.
2. Settings → Apps → `+` **Radarr**: Prowlarr server `http://prowlarr:9696`,
   Radarr server `http://radarr:7878`, API key from Radarr (Settings →
   General). Same with **Sonarr** (`http://sonarr:8989`). *Test*, *Save*.
   Prowlarr then pushes the indexers into both.

**Radarr** — https://radarr.home.aperture.blue

1. Settings → Media Management → *Add Root Folder* → `/data/movies`.
   Tick *Rename Movies*.
2. Settings → Download Clients → `+` **SABnzbd**: host `sabnzbd`, port
   `8080`, API key from SABnzbd, category `movies`. *Test*, *Save*.
   `+` **Transmission**: host `transmission`, port `9091`, URL base
   `/transmission/`, `ARR_USERNAME` / `ARR_PASSWORD`, category `movies`.
3. Settings → Profiles: keep `HD-1080p` (or pick what you want as default).
4. Settings → Connect → `+` **Emby / Jellyfin**: host `jellyfin`, port
   `8096`, API key from Jellyfin, *Update library* on. (New films appear
   in Jellyfin immediately.)

**Sonarr** — https://sonarr.home.aperture.blue

Same as Radarr with root folder `/data/shows`, category `tv` (SABnzbd and Transmission),
*Rename Episodes* on, and the Jellyfin connection.

**Bazarr** — https://bazarr.home.aperture.blue (subtitles, optional)

1. Settings → Languages: profile *English + French* (see Languages above),
   default for movies and series.
2. Settings → Providers: the free ones are on; add OpenSubtitles.com (free account).
3. Settings → Sonarr: host `sonarr`, port `8989`, API key. Settings →
   Radarr: host `radarr`, port `7878`, API key.

## 3. Seerr — https://requests.home.aperture.blue

1. **Choose your server type**: Jellyfin.
2. **Sign in with Jellyfin**:
   - *Jellyfin URL*: hostname `jellyfin`, port `8096`, *Use SSL* **off**,
     URL base empty.
   - *Email*: yours (only used inside Seerr).
   - *Username / Password*: your Jellyfin admin account from step 1.
3. **Configure Jellyfin**:
   - *API key*: the `seerr` key from Jellyfin.
   - *External URL*: `https://jellyfin.home.aperture.blue` (the "Play on
     Jellyfin" links).
   - *Forgot Password URL*: leave empty.
   - **Save Changes**, then **Sync Libraries**, then switch **Movies** and
     **Shows** on. *Start Scan* is optional. **Continue** unlocks now.
4. **Configure services**:
   - *Add Radarr server*: default server on, name `Radarr`, hostname
     `radarr`, port `7878`, SSL off, API key, *Test* → then pick quality
     profile `HD-1080p`, root folder `/data/movies`, minimum availability
     *Released*. External URL `https://radarr.home.aperture.blue`. Save.
   - *Add Sonarr server*: same with `sonarr`, `8989`, root folder
     `/data/shows`, *Season folders* on.
   - **Finish Setup**.
5. Settings → Users: *Import Jellyfin users*; give friends the **Request**
   permission, and **Auto-approve** only to people you trust with disk space.
6. Settings → General: *Application URL* `https://requests.home.aperture.blue`.

## Friends (through the Jellyfin VPN)

With the VPN on they use the same addresses as you (`https://jellyfin.home.aperture.blue`,
`https://requests.home.aperture.blue`, ...), or the start page
`http://dash.aperture.blue`. Details in `docs/02-vpn-gateways.md`.

## Torrents through ProtonVPN

Today Transmission talks to peers directly: they see the home IP. The
`gluetun` service is already in `compose.yaml` (profile `vpn`, so it never
starts) and set up for ProtonVPN with port forwarding. To switch:

1. Proton account → **Downloads → WireGuard configuration**: platform
   Router, **NAT-PMP (port forwarding) on**, a **P2P** server (double-arrow
   icon), *Create*. Copy only the `PrivateKey = …` value.
2. On nautilus: `bin/set-secret jellyfin PROTON_WG_PRIVATE_KEY` (paste it).
   Optional: `PROTON_COUNTRIES` (default Switzerland) in Portainer.
3. In `compose.yaml`, under `transmission`: delete `PEERPORT`, and replace
   its `networks`, `ports` and `labels` with
   ```yaml
       network_mode: service:gluetun
       depends_on: [gluetun]
   ```
   Under `gluetun`: delete the `profiles: [vpn]` line. Commit, push.
4. On nautilus: `git pull --ff-only && bin/portainer-deploy jellyfin`.
5. Check: `docker logs gluetun` shows `port forwarded is NNNNN` then
   `transmission peer port -> NNNNN` (`transmission-port` sets it);
   `docker exec transmission wget -qO- https://ipinfo.io/ip` prints a Proton
   IP, not the home one. Sonarr/Radarr need no change (Gluetun answers to
   the name `transmission`). Remove the router's 51413 forward if you made one.

If the tunnel drops, Transmission has no network at all (nothing leaks); it
resumes when Gluetun reconnects.
