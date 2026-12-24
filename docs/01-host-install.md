# 01 — Host install (nautilus)

From a blank machine to: Docker with GPU, the encrypted ZFS pool `tank`,
snapshots, and the scratch disk. Every command is copy-paste. Values in
CAPITALS come from your recovery kit (`00-recovery-kit.md`).

Hardware this was written for: i7-9700K, 60 GB RAM, RTX 3060 12 GB,
1 TB NVMe (OS), 238 GB NVMe (scratch), 10 TB HDD (data).

## 1. Ubuntu Server

1. Install Ubuntu Server 26.04 LTS on the 1 TB NVMe (default LVM layout).
2. Enable OpenSSH during install and import your SSH key.
3. After first boot:

```sh
sudo apt update && sudo apt full-upgrade -y
sudo ubuntu-drivers install --gpgpu        # NVIDIA server driver (595 at time of writing)
sudo reboot
nvidia-smi                                  # must list the RTX 3060
```

## 1b. Static IP

nautilus lives at **192.168.3.10** (gateway and DNS 192.168.3.1). Keep that
address out of the router's DHCP range.

The card is matched by its MAC address (`ip -br link`), not by its name: the
name (`eno2`, `enp0s31f6`, ...) changes with BIOS settings, and a config tied
to the old name leaves the machine without network.

Write `/etc/netplan/50-cloud-init.yaml` (mode 600) with:

```yaml
network:
  version: 2
  ethernets:
    lan:
      match:
        macaddress: "MAC_OF_THE_WIRED_CARD"
      dhcp4: false
      addresses: [192.168.3.10/24]
      routes:
        - to: default
          via: 192.168.3.1
      nameservers:
        addresses: [192.168.3.1]
```

```sh
sudo chmod 600 /etc/netplan/50-cloud-init.yaml
# keep cloud-init from ever rewriting that file with the installer's network
echo 'network: {config: disabled}' | sudo tee /etc/cloud/cloud.cfg.d/99-disable-network-config.cfg
sudo netplan try      # press Enter within 120 s to keep it, otherwise it rolls back
```

## 2. Docker + NVIDIA container toolkit + ZFS tools

Docker comes from Ubuntu's own packages, so `unattended-upgrades` patches it.
The NVIDIA toolkit comes from NVIDIA's repo.

```sh
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
  | sudo gpg --dearmor --yes -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://nvidia.github.io/libnvidia-container/stable/deb/amd64 /" \
  | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list

sudo apt update
sudo apt install -y zfsutils-linux sanoid docker.io docker-compose-v2 docker-buildx \
                    nvidia-container-toolkit git make jq
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
sudo usermod -aG docker $USER               # log out and back in

# check: a container sees the GPU
docker run --rm --device nvidia.com/gpu=all ubuntu:24.04 nvidia-smi
```

## 3. The data pool `tank` (10 TB HDD)

**This erases the disk.** Find its stable name first:

```sh
ls -l /dev/disk/by-id/ | grep -v part      # pick the ata-... line of the 10 TB disk
DISK=/dev/disk/by-id/ata-TOSHIBA_MD10ADA10TV_XXXXXXXX
```

The pool is encrypted with your backup passphrase (recovery kit). The
passphrase is kept in a root-only file so the pool unlocks at boot.

```sh
sudo wipefs -a $DISK && sudo sgdisk --zap-all $DISK
sudo install -d -m 0700 /etc/zfs/keys
sudo sh -c 'umask 077; printf %s "BACKUP_PASSPHRASE" > /etc/zfs/keys/tank.passphrase'

sudo zpool create -f -o ashift=12 \
  -O encryption=aes-256-gcm -O keyformat=passphrase \
  -O keylocation=file:///etc/zfs/keys/tank.passphrase \
  -O compression=lz4 -O atime=off -O xattr=sa -O acltype=posixacl \
  -O dnodesize=auto -O normalization=formD \
  -O mountpoint=/mnt/data tank $DISK

for ds in documents notes paperless inbox sync appdata games mail archive; do
  sudo zfs create tank/$ds; done
for ds in music aurral media kiwix photos; do
  sudo zfs create -o recordsize=1M tank/$ds; done
sudo zfs create tank/photos/archive
sudo zfs create tank/photos/immich
```

What each dataset holds, and whether it syncs to your PC or is backed up:
see the data layout table in the plan and `README.md`.

### Unlock at boot

Ubuntu ships its own `zfs-load-key.service` masked. This repo's version
overrides it:

```sh
sudo cp host/systemd/zfs-load-key.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable zfs-load-key.service zfs-import-cache.service zfs-mount.service zfs.target
```

Test it without rebooting:

```sh
sudo zfs unmount -a && sudo zfs unload-key tank
sudo zfs load-key -a && sudo zfs mount -a
zfs get keystatus,mounted tank             # available / yes
```

### Changing the passphrase later

No data is re-encrypted; only the wrapping key changes.

```sh
sudo sh -c 'umask 077; printf %s "NEW_PASSPHRASE" > /etc/zfs/keys/tank.passphrase'
sudo zfs change-key -o keyformat=passphrase \
  -o keylocation=file:///etc/zfs/keys/tank.passphrase tank
```

Backup sites store raw-encrypted copies: after a change, a restore of an
older snapshot may need the **old** passphrase. Keep old ones in the kit.

## 4. Snapshots (sanoid)

```sh
sudo install -d /etc/sanoid
sudo cp host/zfs/sanoid.conf /etc/sanoid/sanoid.conf
sudo systemctl enable --now sanoid.timer
sudo systemctl start sanoid.service
zfs list -t snapshot | head                 # autosnap_..._hourly / _daily
```

Two-way synced folders keep 48 hourly + 14 daily snapshots; the rest 14
daily. `tank/media` and `tank/kiwix` have none (re-downloadable).
Long-term history lives on the backup sites.

Get a deleted file back:

```sh
ls /mnt/data/documents/.zfs/snapshot/
cp -a /mnt/data/documents/.zfs/snapshot/SNAPSHOT_NAME/path/to/file /mnt/data/documents/path/to/
```

## 5. Scratch disk (238 GB NVMe)

Download unpacking only. Nothing on it is precious.

```sh
SCRATCH=/dev/disk/by-id/nvme-WALRAM_256G_XXXXXXXX
sudo wipefs -a $SCRATCH && sudo mkfs.ext4 -L scratch $SCRATCH
sudo install -d /mnt/scratch
echo "LABEL=scratch /mnt/scratch ext4 defaults,nofail,noatime 0 2" | sudo tee -a /etc/fstab
sudo mount /mnt/scratch
```

## 6. This repo

```sh
sudo install -d -o $USER -g $USER /srv/homelab
git clone git@github.com:nathmo/homeserver.git /srv/homelab
```

## Check before moving on

- [ ] `docker run --rm --device nvidia.com/gpu=all ubuntu:24.04 nvidia-smi` shows the GPU
- [ ] `zpool status tank` is ONLINE, no errors
- [ ] after `sudo reboot`: `zfs get keystatus,mounted tank` → available / yes
- [ ] `zfs list -t snapshot` shows fresh snapshots
- [ ] `df -h /mnt/scratch` shows ~234 GB

## 7. Portainer (the GUI)

Portainer is the only stack started from the command line, because it
cannot manage itself:

```sh
sudo install -d /srv/appdata /srv/models
cd /srv/homelab
bin/gen-secrets                 # creates every stacks/*/.env from .env.example
bin/stack up portainer
```

Open `https://LAN_IP:9443` within 5 minutes of the first start and create
the admin user (Portainer locks the setup page after that; if it does,
`docker restart portainer` and try again). Put the password in your
password manager.

### API token (lets the scripts create stacks)

1. Portainer > top right: your user > **My account** > **Access tokens** >
   **Add access token**, name it `homelab`, copy the token.
2. Save it on nautilus without it appearing on screen or in git:

   ```sh
   cd /srv/homelab
   read -rsp "token: " t && printf %s "$t" > .portainer-token && chmod 600 .portainer-token; unset t
   ```

   (paste with Ctrl+Shift+V, then Enter). `.portainer-token` is ignored by git.

## 8. Start every stack

```sh
cd /srv/homelab
bin/networks                    # shared Traefik networks
sudo bin/prepare-dirs           # host folders, owned by 1000:1000
bin/portainer-deploy infra      # Traefik, Pi-hole, certificates first
bin/portainer-deploy all        # everything else
```

Each stack becomes a Portainer **Git stack** pulled from GitHub, with the
values of its `.env` as Portainer variables. From then on:

- **Variables (passwords, keys, options):** edit them in Portainer >
  Stacks > *name* > Environment variables > **Update the stack**. Portainer
  is the truth for variables: a later `bin/portainer-deploy` keeps your
  edits and only adds keys that are new in `.env.example`.
- **Secrets you type:** `bin/set-secret <stack> KEY...` asks without
  echoing, stores it in `.env` and pushes it into Portainer (redeploys).
- **Compose files:** change them in git, never in Portainer's editor.
  Config files (Homepage, Traefik routes, DNS, ...) are mounted from
  `/srv/homelab`, which is **only updated when you pull it** (on purpose:
  if the GitHub repo were ever lost or tampered with, nothing on nautilus
  changes until you look). After a change on GitHub:
  `git -C /srv/homelab pull --ff-only`, then redeploy the stack in
  Portainer (or `bin/portainer-deploy <stack>`).
- **Logs, restart, console, re-pull images:** in Portainer.
- **Logins:** `bin/creds` prints every generated login (address, user,
  password) to your terminal; `bin/creds arr` or `bin/creds vpn` filters.
- **Media apps wired together:** `bin/setup-media` (see `stacks/jellyfin/README.md`).
- **Prepared stacks** (a `.prepared` file says what they wait for) are
  skipped until enabled: `FORCE=1 bin/portainer-deploy <stack>`.

If Portainer itself is broken, the containers keep running. Emergency
fallback for one stack: `bin/stack up <name>` (uses `.env`, not
Portainer's variables; remove it from Portainer first to avoid duplicates).
