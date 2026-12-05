# Jellyfin, downloads and Seerr: first setup

**Shortcut:** after the Jellyfin wizard (step 1, first part: your admin
account) and Seerr's Jellyfin sign-in (step 3, items 1–3), run

```sh
bin/setup-media
```

It wires everything else together with the API keys it reads from the apps'
own config files (libraries, NVENC, root folders, SABnzbd in Radarr/Sonarr,
Jellyfin refresh, Prowlarr → Radarr/Sonarr, Bazarr → Sonarr/Radarr, Seerr →
Radarr/Sonarr, finishes Seerr's wizard). Safe to re-run: it only adds what
is missing. Left for you: the Usenet provider in SABnzbd, indexers in
Prowlarr (they sync to Radarr/Sonarr by themselves), subtitle providers in
Bazarr, and users. The manual steps below are what it does, for reference.


Do it in this order: Jellyfin → the download apps (arr stack) → Seerr.
Seerr needs Jellyfin libraries and the Radarr/Sonarr root folders to exist,
otherwise its **Continue** button stays disabled.

The folders already exist (`sudo bin/prepare-dirs` creates them):

| On disk | Jellyfin sees | Sonarr/Radarr/SABnzbd see |
| --- | --- | --- |
| `/mnt/data/media/movies` | `/media/movies` | `/data/movies` |
| `/mnt/data/media/shows` | `/media/shows` | `/data/shows` |
| `/mnt/data/media/downloads` | — | `/data/downloads` (SABnzbd, finished) |
| `/mnt/scratch/sabnzbd` | — | `/incomplete` (SABnzbd, unpacking) |

Apps talk to each other by container name over Docker networks: use
`http://jellyfin:8096`, `sonarr:8989`, `radarr:7878`, `sabnzbd:8080`,
`prowlarr:9696` inside the apps, never the `https://….home.aperture.blue` names.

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

Each has a login already (`ARR_USERNAME` / `ARR_PASSWORD` in the arr stack's
variables in Portainer, set by `bin/arr-auth`).

**SABnzbd** — https://sabnzbd.home.aperture.blue

1. Wizard: language, then your **Usenet provider** (host, port 563, SSL on,
   username, password, connections as your plan allows). *Test server*.
2. Folders are already set: temporary `/incomplete`, completed
   `/data/downloads`. Don't change them.
3. Config → Categories: make sure `movies` and `tv` exist (defaults do).
4. Config → General: copy the **API key** (for Sonarr and Radarr).

**Prowlarr** — https://prowlarr.home.aperture.blue

1. Indexers → *Add Indexer* → your Usenet indexer(s), with their API key.
2. Settings → Apps → `+` **Radarr**: Prowlarr server `http://prowlarr:9696`,
   Radarr server `http://radarr:7878`, API key from Radarr (Settings →
   General). Same with **Sonarr** (`http://sonarr:8989`). *Test*, *Save*.
   Prowlarr then pushes the indexers into both.

**Radarr** — https://radarr.home.aperture.blue

1. Settings → Media Management → *Add Root Folder* → `/data/movies`.
   Tick *Rename Movies*.
2. Settings → Download Clients → `+` **SABnzbd**: host `sabnzbd`, port
   `8080`, API key from SABnzbd, category `movies`. *Test*, *Save*.
3. Settings → Profiles: keep `HD-1080p` (or pick what you want as default).
4. Settings → Connect → `+` **Emby / Jellyfin**: host `jellyfin`, port
   `8096`, API key from Jellyfin, *Update library* on. (New films appear
   in Jellyfin immediately.)

**Sonarr** — https://sonarr.home.aperture.blue

Same as Radarr with root folder `/data/shows`, SABnzbd category `tv`,
*Rename Episodes* on, and the Jellyfin connection.

**Bazarr** — https://bazarr.home.aperture.blue (subtitles, optional)

1. Settings → Languages: add a profile (e.g. French + English), set it as
   default for movies and series.
2. Settings → Providers: OpenSubtitles.com (free account) and others.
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

With the VPN on they open `http://friends.aperture.blue`: a start page with
Jellyfin (`http://jellyfin.friends.aperture.blue`, also the server address
in the Jellyfin apps), Requests and the download apps. Details in
`docs/02-vpn-gateways.md`.
