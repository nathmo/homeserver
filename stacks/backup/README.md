# backup (prepared)

The two J5040 sites PULL raw-encrypted snapshots from nautilus (they never hold the key):

- nautilus: user `zfsbackup`, ZFS delegated `send,hold` only, SSH key with a forced
  command that allows `zfs send` only; reachable by the sites through `wg-backup` (UDP 51823),
  whose guard allows only TCP 22 to nautilus.
- each site: Ubuntu + ZFS pool `backup`, `syncoid --no-privilege-elevation --sendoptions=w
  zfsbackup@10.83.0.1:tank/<dataset> backup/nautilus/<dataset>` nightly, sanoid prune
  14 daily / 8 weekly / 24 monthly / 10 yearly, monthly scrub.

Health: each site reports nightly over the same SSH key, nautilus checks the copies hourly and
feeds an Uptime Kuma dead-man switch and a `Backup` group on the dashboard. See [health.md](health.md).

Waiting on: SSH access to both J5040s (IP, user), and their 10 TB disks installed.
