# quantlab

[quantlab](https://github.com/nathmo/PortfolioFinance) collects market data and
runs paper-trading books every weekday at 23:30 Zurich. **No real orders.** An
LLM writes research proposals (weekly data-source scout, monthly strategy
ideas) and never trades. Reports: https://quant.home.aperture.blue (no login,
home network only). Charts: https://quant-charts.home.aperture.blue. Failed jobs
and the weekly report arrive on the ntfy topic `quantlab`.

| Service | Does |
| --- | --- |
| `quantlab` | scheduler (`docker/crontab` in the quantlab repo) |
| `quantlab-reports` | nginx, the reports read-only |
| `quantlab-grafana` | Grafana, charts of the data and the paper books, read-only |

State: `/srv/appdata/quantlab/{data,reports,paper}`. `paper` is the experiment
itself and cannot be rebuilt. `/srv/appdata/quantlab/grafana` holds only
Grafana's users and the plugin, and can be deleted and recreated.

It reaches Ollama on the `llm` network and Open WebUI, SearXNG and ntfy on
`proxy`, so no other stack needs a change.

## First deploy

On nautilus, in `/srv/homelab`. Do it in one sitting and not around 23:30: the
scheduler starts with the deploy, and a tick that runs before the backfill makes
the days in between impossible to replay.

```bash
git pull --ff-only
bin/prepare-dirs                 # /srv/appdata/quantlab/{data,reports,paper,grafana}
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
docker compose --project-directory stacks/quantlab --env-file stacks/quantlab/.env \
  -f stacks/quantlab/compose.yaml -f stacks/quantlab/build.yaml build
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

## Charts

https://quant-charts.home.aperture.blue (home network only), without login. Two
dashboards, linked at the top of each:

| Dashboard | Shows |
| --- | --- |
| **Strategies** (opens first) | every portfolio (paper money and backtest at Degiro or IBKR) and every hypothesis tested; click a name for its rule, verdict, scores, holdings and trades |
| **Data sources** | every source with its freshness; prices of stocks, funds, currencies, commodities and crypto; every other series by source, metric and company or region; what is stored about one company |

The strategy tables and the pickers come from `/data/dashboard/`, which quantlab
rebuilds after each nightly job. By hand:

```bash
docker exec quantlab python -m quantlab dashboard export       # about a minute
docker exec quantlab python -m quantlab dashboard backtests    # long; also runs monthly
docker exec quantlab python -m quantlab dashboard compare      # every two portfolios, from the stored backtests; also after `backtests`
```

There is no time-series database. Grafana's DuckDB plugin
([motherduck-duckdb-datasource](https://github.com/motherduckdb/grafana-duckdb-datasource))
runs the SQL of each panel directly on quantlab's Parquet files:

```sql
SELECT * FROM read_parquet('/data/bars/*.parquet') LIMIT 10;                -- prices
SELECT * FROM read_parquet('/data/altdata/wikipedia/*.parquet') LIMIT 10;   -- one alt-data source
SELECT * FROM read_parquet('/paper/tsmom/events/*.parquet') LIMIT 10;       -- one book's ledger
```

- `data` and `paper` are mounted read-only, and DuckDB is limited to those two
  folders, so Grafana cannot change quantlab's state.
- The DuckDB database is in memory and holds nothing: every query reads the
  files again, so a new tick shows up on the next refresh. Nothing to back up.
- The data source and the dashboard are files in `grafana/provisioning/`. To
  change a dashboard for good: log in as `admin` (`GRAFANA_ADMIN_PASSWORD` in
  `.env`), edit, **Export > Export as JSON**, replace
  the file in `grafana/provisioning/dashboards/` (`quantlab.json` is Strategies,
  `quantlab-ticker.json` is Data sources), commit, and `git pull` on
  nautilus. Grafana reloads it within a minute. Edits made only in the UI are
  not kept.
- `GRAFANA_ADMIN_PASSWORD` is read only when Grafana first starts. After that,
  change the password in Grafana.
- The plugin (pinned in `compose.yaml`) is downloaded from GitHub on the first
  start. If the charts show "plugin not found", look at
  `docker logs quantlab-grafana`.

Adding the charts to a stack that already runs:

```bash
git pull --ff-only
bin/prepare-dirs && bin/gen-secrets      # the grafana folder, GRAFANA_ADMIN_PASSWORD
bin/portainer-deploy quantlab            # not around 23:30: this also rebuilds quantlab
docker restart homepage
bin/setup-uptime
```

## Updating quantlab

The code repo is private: the build logs in with `QUANTLAB_GIT_TOKEN` (read-only
GitHub token, see `.env.example`). If a deploy fails to fetch the repo, the token
has probably expired: make a new one, then `bin/set-secret quantlab QUANTLAB_GIT_TOKEN`.

Once the new code is on `master` on GitHub:

```bash
bin/portainer-deploy quantlab     # rebuilds from GitHub, recreates the container
docker logs --tail 20 quantlab
```

Do this, not Portainer's "Pull and redeploy": that would not rebuild the image.
