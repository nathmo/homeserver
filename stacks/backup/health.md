# Backup health: dead-man switch and dashboard (prepared)

Goal: you see on the home dashboard, without logging in anywhere, that each
backup site holds a recent, readable copy. Alerts arrive on ntfy when the
copy is old, broken, or when no report arrives at all. No news must never
look like good news.

## How it works

```
site (nightly, after syncoid)            nautilus                                dashboard / phone
-----------------------------            --------                                -----------------
backup-report  --ssh "report"-->  zfsbackup-shell writes            backup-health (hourly) reads it,
  pool, scrub, SMART,             /srv/appdata/backup/status/       pushes to Uptime Kuma  ---------->  Homepage tiles
  newest snapshot per dataset     <site>.json                       writes <site>.summary.json         ntfy topic "uptime"
```

1. **Site → nautilus, over the existing tunnel.** `backup-report` runs on
   every night after the pull, whether syncoid succeeded or failed. It sends
   a small JSON over the same SSH key the pull uses:
   `ssh zfsbackup@10.83.0.1 report < report.json`. No new port: the
   `wg-backup` guard still allows only TCP 22.
2. **The forced command accepts it.** `authorized_keys` names the site in the
   forced command, so a site cannot report for another site:
   `command="/srv/homelab/host/bin/zfsbackup-shell site-a",restrict ssh-ed25519 ...`.
   On `report`, `zfsbackup-shell` reads at most 64 KiB from stdin, checks
   that it is valid JSON (`jq`), adds `site` and `received_at`, and writes
   `/srv/appdata/backup/status/site-a.json` atomically (tmp + mv). It
   refuses everything else except the pull's `zfs` commands.
3. **nautilus judges.** `host/bin/backup-health` runs hourly (systemd timer).
   For each site it applies the checks below, then:
   - pushes to that site's Uptime Kuma **push monitor**:
     `status=up` or `status=down`, with a one-line `msg` (the reason);
   - writes `/srv/appdata/backup/status/site-a.summary.json` for the dashboard.
4. **Uptime Kuma is the dead-man switch.** A push monitor goes Down when no
   push arrives within its heartbeat interval. That catches the cases the
   checks can't see: `backup-health` crashed, its timer was disabled, or
   nautilus was down for hours. Kuma alerts on ntfy topic `uptime`, like
   every other monitor.

## What "healthy" means

`backup-health` pushes `down` if any of these fails, and names the first
failure in `msg`:

| Check | Fails when | Source in the report |
| --- | --- | --- |
| Report arrived | last `received_at` older than 26 h | (nautilus side) |
| Copy is recent | any backed-up dataset's newest snapshot on the site older than 36 h | `zfs list -Hp -t snapshot -o name,creation -s creation backup/nautilus/<ds>` |
| Nothing missing | a dataset in `host/zfs/sanoid.conf` has no copy on the site | same, compared with sanoid.conf |
| Pull succeeded | any syncoid exit code ≠ 0 last night | the site's pull script |
| Pool healthy | `backup` pool health is not `ONLINE` | `zpool get -Hp health backup` |
| Scrub done, clean | last scrub older than 35 days, or ended with errors | `zpool status backup` (the `scan:` line) |
| Room left | less than 15 % available | `zfs get -Hp available,used backup` |
| Disk healthy | SMART overall not PASSED, or reallocated / pending sectors > 0 | `smartctl -j -H -A /dev/sda` |
| Clock sane | site's `generated` differs from `received_at` by more than 10 min | (nautilus side) |

`backup-health` reads the expected datasets from `sanoid.conf`. A dataset
that is snapshotted but that the sites don't pull therefore shows up as
missing, rather than silently never being backed up.

### Report (site → nautilus)

```json
{
  "generated": "2026-12-23T03:41:12+01:00",
  "pool": { "health": "ONLINE", "available_bytes": 6012345678901, "used_bytes": 3876543210987,
            "scrub_end": "2026-12-07T05:12:01+01:00", "scrub_errors": 0 },
  "disk": { "model": "WDC WD101EFBX", "smart_passed": true, "reallocated": 0, "pending": 0, "power_on_hours": 812 },
  "datasets": {
    "documents": { "newest": "autosnap_2026-12-23_02:00:01_hourly", "newest_epoch": 1766451601, "syncoid_exit": 0 },
    "photos/immich": { "newest": "autosnap_2026-12-23_00:00:02_daily", "newest_epoch": 1766444402, "syncoid_exit": 0 }
  }
}
```

The report holds names and numbers only: no file names, nothing from inside
the encrypted datasets (the site couldn't read them anyway).

### Summary (nautilus → dashboard)

```json
{ "status": "OK", "last_copy": "2026-12-23T00:00:02+01:00", "free_pct": 61,
  "scrub": "7 Dec, 0 errors", "report_age_h": 9 }
```

`last_copy` is the **oldest** of the per-dataset newest snapshots: the copy
is only as fresh as its most outdated dataset. When a check fails, `status`
holds the reason, e.g. `PROBLEM: photos/immich 52 h old`.

## Uptime Kuma

One push monitor per site, in a `Backup` group, added by `bin/setup-uptime`
(add `push(...)` entries next to `web` and `ctr`):

| Monitor | Type | Heartbeat interval | Retries | Push token |
| --- | --- | --- | --- | --- |
| Backup site A | push | 7200 s | 0 | `KUMA_PUSH_SITE_A` in `stacks/backup/.env` |
| Backup site B | push | 7200 s | 0 | `KUMA_PUSH_SITE_B` |

The 2 h interval with an hourly timer means one missed run is tolerated, and
a dead `backup-health` is noticed within about 2 h. Retries are 0 because
`backup-health` already allows for slack (26 h, 36 h).

Add a Kuma **status page** with slug `backup` that holds both monitors. The
dashboard reads it.

`backup-health` pushes through Traefik like a browser would:
`curl -fsS "https://status.home.aperture.blue/api/push/$TOKEN?status=up&msg=..."`.

## Home dashboard (Homepage)

A small internal file server makes the summaries readable by Homepage. It
gets no Traefik label, so only containers on `proxy` can reach it. Add it to
`stacks/platform/compose.yaml`:

```yaml
  backup-status:
    image: nginx:1.29-alpine
    container_name: backup-status
    restart: unless-stopped
    volumes:
      - /srv/appdata/backup/status:/usr/share/nginx/html:ro
    networks: [proxy]
```

Then add a `Backup` group to `stacks/platform/homepage/services.yaml`. Put it
right after `Admin`, so a problem is visible without scrolling:

```yaml
- Backup:
    - Backup health:  { href: https://status.home.aperture.blue/status/backup, icon: mdi-shield-check, description: "dead-man switch · status.home.aperture.blue",
                        widget: { type: uptimekuma, url: http://uptime-kuma:3001, slug: backup } }
    - Site A:         { icon: mdi-backup-restore, description: "Quartz64 · offsite",
                        widget: { type: customapi, url: http://backup-status/site-a.summary.json, refreshInterval: 300000,
                                  mappings: [ { field: status, label: Status },
                                              { field: last_copy, label: Last copy, format: relativeDate },
                                              { field: free_pct, label: Free, format: percent },
                                              { field: scrub, label: Scrub } ] } }
    - Site B:         { icon: mdi-backup-restore, description: "J5040 · offsite",
                        widget: { type: customapi, url: http://backup-status/site-b.summary.json, refreshInterval: 300000,
                                  mappings: [ { field: status, label: Status },
                                              { field: last_copy, label: Last copy, format: relativeDate },
                                              { field: free_pct, label: Free, format: percent },
                                              { field: scrub, label: Scrub } ] } }
```

What you see:

- **Backup health**: Up / Down counts and uptime from Kuma. Green here means
  both sites reported, passed every check, and the checker itself is alive.
- **Site A / B**: last copy ("9 hours ago"), free space, last scrub, and
  `OK` or the reason it isn't. These values come from files, so they can go
  stale: trust them only while **Backup health** is green.

## When nautilus itself is down

Then the dashboard, Kuma and ntfy are down too, and nothing above can alert.
The sites cover this case: if `backup-report` can't reach nautilus on two
nights in a row, it posts to a private topic on the public **ntfy.sh**. Use a
long random topic name and subscribe to it in the ntfy app. Because the topic
is public, the message says only `site-a: cannot reach nautilus since
<date>`, nothing more.

## Test it (once, after setup, and after changing anything here)

| Do | Expect |
| --- | --- |
| `systemctl stop backup-health.timer` on nautilus | Kuma "Backup site A/B" Down within ~2 h, ntfy alert |
| skip one night on a site (`systemctl disable --now backup-pull.timer`) | next morning: Down, `no report for 26 h` |
| send a report with an old `newest_epoch`: `ssh ... report < old.json` from the site | Down within 1 h, names the dataset |
| send a report with `"health": "DEGRADED"` (a single-disk pool can't be degraded for real) | Down, `pool DEGRADED` |
| block the tunnel on a site for two nights | ntfy.sh message from that site |

Re-enable everything afterwards and check that both sites return to Up.

## To build when the sites go live

| File | Where | Does |
| --- | --- | --- |
| `host/bin/zfsbackup-shell` | nautilus | forced command: the pull's `zfs` commands + `report` |
| `host/bin/backup-health` | nautilus | checks above, Kuma push, summary files |
| `host/systemd/backup-health.{service,timer}` | nautilus | hourly |
| `stacks/backup/site/backup-pull` + `backup-report` | sites | nightly pull, then report (always), ntfy.sh fallback |
| `bin/setup-uptime` | nautilus | `Backup` group with the two push monitors |
| `stacks/platform/…` | nautilus | `backup-status` container and `Backup` tiles (above) |
