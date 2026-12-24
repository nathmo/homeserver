# quantlab

[quantlab](https://github.com/nathmo/PortfolioFinance) collects market data and
runs paper-trading books every weekday at 23:30 Zurich. **No real orders.** An
LLM writes research proposals (weekly data-source scout, monthly strategy
ideas) and never trades. Reports: https://quant.home.aperture.blue (no login,
home network only). Failed jobs and the weekly report arrive on the ntfy topic
`quantlab`.

| Service | Does |
| --- | --- |
| `quantlab` | scheduler (`docker/crontab` in the quantlab repo) |
| `quantlab-reports` | nginx, the reports read-only |

State: `/srv/appdata/quantlab/{data,reports,paper}`. `paper` is the experiment
itself and cannot be rebuilt.

It reaches Ollama on the `llm` network and Open WebUI, SearXNG and ntfy on
`proxy`, so no other stack needs a change.

## First deploy

On nautilus, in `/srv/homelab`. Do it in one sitting and not around 23:30: the
scheduler starts with the deploy, and a tick that runs before the backfill makes
the days in between impossible to replay.

```bash
git pull --ff-only
bin/prepare-dirs                 # /srv/appdata/quantlab/{data,reports,paper}
bin/gen-secrets                  # creates stacks/quantlab/.env
```

Open WebUI key: in Open WebUI, first turn on **Admin Panel > Settings > General >
Enable API Keys** (off by default), then **Settings > Account > API keys >
Create new secret key**.

```bash
bin/set-secret quantlab OPENWEBUI_API_KEY
```

Bring over the data and paper ledgers from the PC, before the first start. They
come in through Syncthing (`ClawdDrive` = `/mnt/data/documents`). Check the path,
and that the PC has finished syncing:

```bash
SRC=/mnt/data/documents/Code/PortfolioFinance
ls $SRC/datastore $SRC/paper_state/*/events     # ledgers: 20261113.parquet
sudo cp -a $SRC/datastore/.   /srv/appdata/quantlab/data/
sudo cp -a $SRC/paper_state/. /srv/appdata/quantlab/paper/
sudo chown -R 1000:1000 /srv/appdata/quantlab
```

From then on nautilus owns the books: **stop running `paper tick` on the PC**, or
the two copies diverge.

Build the image, then deploy:

```bash
docker compose --project-directory stacks/quantlab --env-file stacks/quantlab/.env build
bin/portainer-deploy quantlab
```

Refresh the data, look up the model ids, and replay the missed days:

```bash
docker exec quantlab python -m quantlab ingest
docker exec quantlab python -m quantlab research models --provider openwebui
docker exec quantlab python -m quantlab research models --provider ollama
docker exec quantlab python -m quantlab paper backfill --from 2026-11-16
docker exec quantlab python -m quantlab paper status
docker exec quantlab python -m quantlab paper report
docker exec quantlab python -m quantlab notify --title "quantlab" --message "hello from nautilus"
```

Backfilled days are replayed from today's copy of the price history, so they are
not quite the same evidence as days ticked live.

Finally, the dashboard tile and the monitors:

```bash
docker restart homepage
bin/setup-uptime
```

## Choosing the model

The default is the local `qwen3:14b`. To use the model connected in Open WebUI
(take the exact id from `research models --provider openwebui`):

```bash
bin/set-secret quantlab QUANTLAB_LLM_PROVIDER    # type: openwebui
bin/set-secret quantlab QUANTLAB_LLM_MODEL       # paste the id
```

(Input is hidden. Each command redeploys and rebuilds; editing both variables in
Portainer works too.) `QUANTLAB_LLM_MODEL` applies to whichever provider is
used, so clear it in Portainer when going back to `ollama`.

Test it (writes `reports/research/datasource_proposals_<date>.md`):

```bash
docker exec quantlab python -m quantlab research scout --web
```

A hard limit of 200 LLM calls a month applies (`QUANTLAB_LLM_MONTHLY_BUDGET`).
With SearXNG, one scout run uses two.

## Day to day

```bash
docker logs -f quantlab                                      # scheduler output
docker exec quantlab python -m quantlab paper status         # NAV per book
docker exec quantlab python -m quantlab paper backfill --from YYYY-MM-DD   # after missed days
docker exec quantlab python /app/docker/healthcheck.py
```

`backfill` ticks every trading day from that date to yesterday that a book has
not reached yet, oldest first. It never goes back behind a book's last tick.

- A failed tick or collection sends a high-priority ntfy message.
- A day with no new data does not fail the tick; the healthcheck (and so Uptime
  Kuma) reports it the next weekday. A market holiday can trigger that too.
- The PC copy of `datastore/scout_registry.csv` is no longer the live one:
  approve or reject sources in `/srv/appdata/quantlab/data/scout_registry.csv`.

## Updating quantlab

Once the new code is on `master` on GitHub:

```bash
bin/portainer-deploy quantlab     # rebuilds from GitHub, recreates the container
docker logs --tail 20 quantlab
```

Do this, not Portainer's "Pull and redeploy": that would not rebuild the image.
