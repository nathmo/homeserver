# homeserver

Configuration and runbooks for **nautilus**, a self-hosted home server:
files, photos, music, media, calendar, home automation and a local AI,
with nothing exposed to the internet except WireGuard and Headscale.

Everything here is plain Docker Compose plus Markdown runbooks you can
follow over SSH. Secrets never live in this repo: every stack has a
committed `.env.example`, and the real `.env` is ignored by git.

## Everyday commands (on nautilus, in /srv/homelab)

| Command | Does |
| --- | --- |
| `bin/creds [filter]` | print generated logins (address, user, password) |
| `bin/set-secret <stack> KEY` | store a secret you type (hidden), pushes it to Portainer |
| `bin/portainer-deploy <stack>` | create / redeploy a stack in Portainer |
| `bin/hermes-matrix-login` | give the Hermes agent read access to your Matrix chats |
| `bin/hermes-monitor-setup` | read-only monitoring of nautilus for the Hermes agent |
| `bin/setup-media` | wire Jellyfin, Radarr, Sonarr, Prowlarr, Bazarr, Seerr, SABnzbd, Transmission together |
| `bin/setup-uptime` | add a monitor per service and ntfy alerts to Uptime Kuma |
| `git pull --ff-only` | take the latest repo (nothing pulls automatically) |
| `host/wg/isolation-test <stack>` | prove a friend VPN only reaches its apps |

## Layout

```
docs/                 runbooks, in the order you use them
  00-recovery-kit.md  what to keep in the password manager and on paper
  01-host-install.md  blank machine -> Docker, GPU, ZFS pool, snapshots
host/                 files copied onto the host (systemd units, sanoid)
stacks/<name>/        one Compose project per service group
```

## Storage

| Path | Disk | Holds |
| --- | --- | --- |
| `/srv/homelab` | NVMe | this repo |
| `/srv/appdata/<stack>` | NVMe | app config and databases |
| `/srv/models` | NVMe | AI models |
| `/mnt/scratch` | 238 GB NVMe | download unpacking |
| `/mnt/data/<dataset>` | 10 TB HDD | encrypted ZFS pool `tank` |

| Dataset | Holds | On the PC | Backed up |
| --- | --- | --- | --- |
| `tank/documents` | code, CAD, KiCad, PDFs | two-way | yes |
| `tank/notes` | Obsidian vault | two-way (+ phone) | yes |
| `tank/music` | music library, with Aurral's downloads in `_aurral` | two-way | yes |
| `tank/photos/archive` | your photo folders | two-way | yes |
| `tank/photos/immich` | phone uploads (Immich) | read-only | yes |
| `tank/paperless` | paperless originals | read-only | yes |
| `tank/inbox` | scan + music inbox | two-way | yes |
| `tank/sync` | other Syncthing folders | per folder | yes |
| `tank/appdata` | nightly copy of app data + DB dumps | no | yes |
| `tank/games` | Minecraft worlds | no | yes |
| `tank/mail` | mail archive + IMAP folders (Maildir) | no | yes |
| `tank/archive` | saved web pages | no | yes |
| `tank/aurral` | Aurral's work folder (its songs are in `tank/music/_aurral`) | no | yes |
| `tank/media` | films, series, downloads | no | no |
| `tank/kiwix` | offline Wikipedia | no | no |

Backups: two off-site machines pull raw-encrypted ZFS snapshots nightly.
They never hold the key.
