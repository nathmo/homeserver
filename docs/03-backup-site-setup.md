# 03 — Backup site setup (the machine that pulls the backups)

Written for: you, rebuilding an offsite backup box from a blank machine.

A backup site is a small machine at another location (a J5040 or similar) with
its own ZFS pool `backup`. It **pulls** raw-encrypted snapshots from nautilus every
night. It never holds the backup passphrase, so a stolen or burnt site reveals
nothing readable. The design is in [stacks/backup/README.md](../stacks/backup/README.md),
the health checks in [stacks/backup/health.md](../stacks/backup/health.md).

Status: the nautilus side (`zfsbackup` user, tunnel) and the site scripts are
**not built yet**. This page is the build procedure. Update it as you go.

## 1. What to back up, and how much space it needs

Measured on nautilus on 2027-01-01 (`zfs list`, the USED column, which includes
snapshot history):

| Dataset | Used | Pulled to site | Note |
| --- | --- | --- | --- |
| `photos/immich` | 207 GiB | yes | phone photos, grows fastest |
| `documents` | 140 GiB | yes | code, CAD, KiCad, PDFs |
| `sync` | 63 GiB | yes | other Syncthing folders |
| `music` | 34 GiB | yes | music library |
| `appdata` | 33 GiB | yes | app data + DB dumps |
| `games` | 14 GiB | yes | Minecraft worlds |
| `notes` | 2 GiB | yes | Obsidian vault |
| `mail` | 1.4 GiB | yes | Maildir archive |
| `paperless` | 1.8 GiB | yes | scanned originals |
| `aurral` | 31 MiB | yes | music downloaded by Aurral |
| `inbox`, `archive`, `photos/archive` | ~1 GiB | yes | small |
| `media`, `kiwix` | 6.8 TiB / 167 GiB | **no** | re-downloadable, not copied |

**Critical data today: about 500 GiB (0.5 TiB).**

What to buy or allocate per site:

- **1 TB**: fits today's data with a few years of snapshot history. Tight.
- **2 TB**: recommended. Room for growth (mostly photos) and the longer history
  the sites keep (24 monthly + 10 yearly snapshots).
- **10 TB disks** (what the plan assumes): far more than needed. Fine, but a pool
  that is 85 % full is no longer healthy: `backup-health` alerts below 15 % free.
  Plan on staying under about 85 % used.

Re-check sizes once a year with `zfs list -o name,used -r tank` on nautilus.

## 2. Hardware and OS

- Any x86 box with 8 GB+ RAM (ZFS likes RAM; 4 GB works but is slow), one or two
  disks of 2 TB+ for the pool `backup`. A single disk is fine, but then the
  monthly scrub can only detect errors, not repair them.
- Ubuntu Server LTS with `zfsutils-linux`, `sanoid` (for snapshot pruning),
  `wireguard-tools`, `jq`, `curl`.
- Use a dedicated disk for the pool. Do not put the OS on the backup disks.

```bash
sudo apt update && sudo apt install -y zfsutils-linux sanoid wireguard-tools jq curl
```

## 3. Create the pool

Find the disk ids and create the pool. Use `/dev/disk/by-id` names, never `/dev/sdX`.

```bash
ls -l /dev/disk/by-id/ | grep -v part          # pick the ata-... or wwn-... lines
sudo zpool create -o ashift=12 -O compression=lz4 -O atime=off \
  -O mountpoint=none backup /dev/disk/by-id/ata-DISK_ID
zpool status backup                             # ONLINE, no errors
```

`mountpoint=none`: the site never needs to browse the data. Restores go through
`zfs send`/`zfs receive` or a clone, not through the filesystem.

No encryption key on the site: the copies arrive already encrypted (raw send, see
step 6), and the site never holds the key.

## 4. Network: the WireGuard tunnel to nautilus

The site reaches nautilus only through a WireGuard tunnel called `wg-backup`
(UDP 51823 on nautilus). Its guard allows only TCP 22 to nautilus. Nothing else
from the site can reach the LAN.

Planned addressing: nautilus = `10.83.0.1`, site A = `10.83.0.2`, site B = `10.83.0.3`.

Nautilus side (`wg-backup` config on nautilus, one `[Peer]` block per site):

```ini
[Peer]
PublicKey = SITE_PUBLIC_KEY
AllowedIPs = 10.83.0.2/32
```

Site side, `/etc/wireguard/wg0.conf` (mode 600):

```ini
[Interface]
Address = 10.83.0.2/32
PrivateKey = SITE_PRIVATE_KEY

[Peer]
PublicKey = NAUTILUS_PUBLIC_KEY
Endpoint = dyn.aperture.blue:51823
AllowedIPs = 10.83.0.1/32
PersistentKeepalive = 25
```

```bash
sudo chmod 600 /etc/wireguard/wg0.conf
sudo systemctl enable --now wg-quick@wg0
ping -c 3 10.83.0.1                             # reachable
ssh -o BatchMode=yes zfsbackup@10.83.0.1 true   # after step 5 works
```

Keep a copy of the site's `PrivateKey` in the recovery kit (`wg-backup private
key` row in [00-recovery-kit.md](00-recovery-kit.md)).

## 5. Nautilus side: the pull user (do this before the site)

The site may only run `zfs send` on nautilus, and only for the datasets it backs up.

```bash
# on nautilus
sudo useradd -m -s /bin/sh zfsbackup
sudo -u zfsbackup install -d -m 700 /home/zfsbackup/.ssh
```

Delegate the ZFS permissions. Check the real dataset names first: the repo
documents `tank/<dataset>`, but the live pool shows `tank/tank/<dataset>`
(the pool root dataset is `tank/tank`, mounted at `/mnt/data`).

```bash
zfs list -o name -r tank | head -30             # use these exact names below
sudo zfs allow zfsbackup send,hold tank/tank    # delegated to the children
```

Add the site's key with a forced command, so the key can do nothing else:

```text
# /home/zfsbackup/.ssh/authorized_keys   (one line per site, all on one line)
command="/srv/homelab/host/bin/zfsbackup-shell site-a",restrict ssh-ed25519 AAAA... site-a
```

`zfsbackup-shell` (to build, see [stacks/backup/health.md](../stacks/backup/health.md))
accepts the `zfs send` calls that `syncoid` makes, plus the `report` command from
step 8, and refuses everything else.

## 6. Site side: the nightly pull

Create the target and the pull. The `-w` flag sends raw (still encrypted); the
site stores exactly what nautilus stores.

```bash
sudo zfs create backup/nautilus
# one line per dataset, with the exact source names from step 5
sudo syncoid --no-privilege-elevation --sendoptions=w \
  zfsbackup@10.83.0.1:tank/tank/documents backup/nautilus/documents
```

Put the full list in `/usr/local/sbin/backup-pull` (one `syncoid` per dataset,
record each exit code for the report, do not stop at the first failure). Then:

```ini
# /etc/systemd/system/backup-pull.timer
[Timer]
OnCalendar=*-*-* 03:00
Persistent=true
[Install]
WantedBy=timers.target
```

The `.service` runs `/usr/local/sbin/backup-pull`. Nautilus writes the daily
appdata copy at 01:30, so 03:00 pulls after it.

Snapshot pruning on the site, `/etc/sanoid/sanoid.conf`:

```ini
[backup/nautilus]
	use_template = offsite
	recursive = yes
	autoprune = yes
	autosnap = no          # snapshots come from nautilus, the site only prunes

[template_offsite]
	daily = 14
	weekly = 8
	monthly = 24
	yearly = 10
```

Monthly scrub (`zpool scrub backup`) from cron or a systemd timer on the 1st.

## 7. Health reporting (nightly, after the pull)

Each site reports to nautilus every night, whether the pull worked or not, over the
same SSH key. If the report stops, nautilus raises the alarm (dead-man switch).
The report format and every check are in [stacks/backup/health.md](../stacks/backup/health.md).

```bash
# on the site: backup-report, run after backup-pull, always
ssh zfsbackup@10.83.0.1 report < /var/lib/backup-report/report.json
```

If the site cannot reach nautilus on two nights in a row, it posts to a private
ntfy.sh topic (long random name, subscribed in the ntfy app). See the health doc.

## 8. First run and checks

1. Run `backup-pull` by hand once. The first pull of ~500 GiB takes hours.
2. `zfs list -t snapshot -r backup/nautilus | tail` shows the same snapshot names as nautilus.
3. `zpool status backup`: ONLINE, no errors.
4. `zfs get -H -o value encryption,keystatus backup/nautilus/documents`: the encryption
   is on and the key status is `unavailable`. The site cannot read its own data, as intended.
5. Run the test table in [health.md](../stacks/backup/health.md) ("Test it") once.

## 9. Restore test (do this once a year)

A backup you never restored is a hope, not a backup. Once a year:

Do it on a scratch machine, not on the site. The site cannot read its copies, so the
test must load the key from the recovery kit:

1. Receive one dataset from the site into a test pool (or a file on the scratch machine),
   for example `zfs receive -u scratch/documents-test < <(ssh ... zfs send ...)`.
2. `zfs load-key scratch/documents-test` with `BACKUP_PASSPHRASE` from the recovery kit.
3. Mount it and check a few files against what is on nautilus.

Restoring one file from nautilus is simpler: use the snapshot directory, as shown in
section 4 of [01-host-install.md](01-host-install.md). A full restore needs
`BACKUP_PASSPHRASE` from the recovery kit. Without it every copy is unreadable, which
is the point: keep the passphrase in two places.

## 10. Checklist

- [ ] `zpool status backup` ONLINE, scrub scheduled
- [ ] storage: 2 TB or more, below 85 % used
- [ ] `wg-quick@wg0` up, `ssh zfsbackup@10.83.0.1 true` works
- [ ] nautilus: `zfsbackup` user, delegated `send,hold`, forced-command key
- [ ] `backup-pull.timer` enabled, first full pull finished
- [ ] nightly `backup-report` arriving on nautilus (`status/<site>.json` updated)
- [ ] Uptime Kuma push monitor for this site is Up
- [ ] WireGuard private key and site IP are in the recovery kit
