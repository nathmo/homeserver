# 00 — Recovery kit (template)

Fill this in **outside git**: in your password manager, and printed in a
sealed envelope at home and at each backup site. Never commit the filled
copy.

| Item | Where it is used | Value |
| --- | --- | --- |
| BACKUP_PASSPHRASE | unlocks `tank` and every backup copy | ________________ |
| Older backup passphrases | restoring snapshots made before a key change | ________________ |
| nautilus LAN IP | SSH, restores | ________________ |
| Site A: J5040 LAN IP at its home, SSH user | restores | ________________ |
| Site B: J5040 LAN IP at its home, SSH user | restores | ________________ |
| wg-backup private key | rebuilding the backup tunnel on new hardware | ________________ |
| Router admin login | port forwards, admin WireGuard | ________________ |
| DNS provider login + API token (aperture.blue) | certificates | ________________ |
| GitHub account (this repo) | cloning the config | ________________ |

**Without BACKUP_PASSPHRASE every backup is unreadable.** That is the
point; keep at least two copies of it in two different places.

Print `10-restore.md` and keep it with the envelope.
