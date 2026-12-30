# kiwix
Download ZIM files from https://download.kiwix.org/zim/ into /mnt/data/kiwix, e.g.
```sh
cd /mnt/data/kiwix
wget -c https://download.kiwix.org/zim/wikipedia/wikipedia_fr_all_maxi_2026-11.zim   # pick the current file name
```
Then deploy (`bin/portainer-deploy kiwix`); add files later and restart the container.
