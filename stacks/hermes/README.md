# hermes

[Hermes Agent](https://github.com/NousResearch/hermes-agent) on the local Ollama
model. The assistant is called Iris. You talk to her in a Telegram chat with your own bot.

Webapp: https://iris.home.aperture.blue (user `admin`, password: `bin/creds iris`).
LAN and VPN only.

## First setup (on nautilus, in /srv/homelab)
```sh
bin/gen-secrets && bin/prepare-dirs
bin/portainer-deploy hermes
# Telegram: create a bot with @BotFather; @userinfobot tells you your numeric id
bin/set-secret hermes TELEGRAM_BOT_TOKEN TELEGRAM_ALLOWED_USERS
bin/hermes-matrix-login          # asks your Matrix password
bin/hermes-monitor-setup         # read-only SSH view of nautilus, BBOT scans
```
Then open your bot in Telegram and send `/start`.

## What it can do
| | |
| --- | --- |
| Model | `qwen3.5:9b` on Ollama (all on the GPU); change with `/model` or in config.yaml |
| Commands | in its own container: no Docker socket |
| nautilus | read-only: monitoring, logs, files, databases, download queues (`host/bin/hermes-monitor`, `hermes-read`); credentials refused, best effort |
| Network | internet and LAN |
| OSINT | start, stop, delete and read BBOT and SpiderFoot scans (skills/osint) |
| Obsidian | `/mnt/data/notes` read-write (hourly snapshots); its notes go in `LLM/` |
| Matrix | read and search your account; cannot send (see matrix-reader.conf) |

Risky commands ask for your approval in the chat (`approvals.mode: manual`).
That is a guard against mistakes, not a wall: the agent reads messages other
people send you, has a shell and network access. Do not put keys or passwords
in `/srv/appdata/hermes` that you would not give to it.

Your chat with the bot goes through Telegram's servers, so whatever it quotes
from your notes or messages leaves the house.

## Calendar and contacts
`bin/hermes-dav-setup` creates the Radicale account `iris`, which can read and
edit items of `nathann` but not delete whole collections
(stacks/calendar/config/rights; restart radicale after changing it).

## OSINT
BBOT goes through the SSH channel: `host/bin/hermes-osint` builds the command
line itself, so Iris chooses targets, presets and passive/safe/active but cannot
pass bbot options. SpiderFoot is used through its web API with the admin login,
which also reaches its settings and the API keys stored there. Passive scans
start on request; she is told to ask before any scan that touches the target
(an instruction, not a wall). Give her the SpiderFoot password once:
```sh
grep '^SPIDERFOOT_PASSWORD=' stacks/osint/.env >> stacks/hermes/.env  # no SPIDERFOOT_PASSWORD line there yet
bin/portainer-deploy hermes
```

## Config
`/srv/appdata/hermes/config.yaml` and `SOUL.md` are seeded from this folder once,
then yours. Restart the `hermes` container after editing.

The GPU is shared: a Hermes request unloads whatever model is loaded, and the
first answer after a pause waits for the model to load.
