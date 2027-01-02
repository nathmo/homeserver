# osint

[BBOT](https://github.com/blacklanternsecurity/bbot) finds what is public
about a domain, an organisation or a person: subdomains, IPs, emails, web
pages, cloud buckets, leaked secrets. Each result feeds the next lookup, so
one command runs the whole chain. It has no web UI: you start scans over SSH,
and their results show up at https://osint.home.aperture.blue (File Browser,
read-only, `admin` / `bin/creds osint`).

## Deploy

```sh
bin/gen-secrets && bin/prepare-dirs && bin/portainer-deploy osint
```

## Scans (on nautilus, in /srv/homelab)

```sh
bin/bbot -lp                                                   # list presets
bin/bbot -t example.com -p subdomain-enum -rf passive          # passive: never touches the target
bin/bbot -t example.com -p subdomain-enum                      # + DNS brute force, resolves, probes
bin/bbot -t example.com -p email-enum -rf passive
bin/bbot -t example.com -p subdomain-enum web -rf safe -n acme # name the scan folder "acme"
```

- `-rf passive` uses only third-party sources (certificate logs, search
  engines, archives); without it BBOT sends DNS queries and HTTP requests to
  the target from your home IP. Active presets (`web-heavy`, `spider`,
  `kitchen-sink`, `baddns-heavy`) are for things you own or may test.
- Targets can be domains, IPs, CIDRs, emails, usernames, or a file:
  `-t /root/.bbot/scans/targets.txt` (put it in `/srv/appdata/osint/scans`).
- BBOT asks for Enter before it starts (`-y` skips that). Ctrl-C stops it;
  what it found so far stays.
- The first scan with a module installs its tools into
  `/srv/appdata/osint/bbot` (it takes a minute; later scans reuse them).

Each scan is a folder in `/srv/appdata/osint/scans/<name>/`: `subdomains.txt`,
`emails.txt`, `asset_inventory.csv`, `output.txt`, `output.json` (every event).
BBOT keeps the 20 newest.

## API keys (optional, free tiers)

Many modules work without a key. Others (Shodan, VirusTotal, SecurityTrails,
Censys, Chaos, dnsdumpster...) find much more with a free-tier key. They go
in `/srv/appdata/osint/config/secrets.yml` (created on the first scan):

```yaml
modules:
  shodan_dns:
    api_key: ...
  virustotal:
    api_key: ...
```

`bin/bbot -l` lists modules and which ones need a key. Keys apply from the
next scan; no redeploy needed.

## SpiderFoot (web UI)

[SpiderFoot](https://github.com/smicallef/spiderfoot) does the same kind of
recon with a browser UI: https://spiderfoot.home.aperture.blue (`admin` /
`bin/creds spiderfoot`, a Traefik login since SpiderFoot has none). New Scan:
give a target, then pick a use case:

- **Passive**: third-party sources only; the target never sees your IP.
- **Footprint** / **Investigate**: also query the target's DNS and web servers.
- **All**: every module, slow and loud. Only for things you own or may test.

Results, graphs and CSV/JSON exports stay in the UI. Everything (scans,
settings, API keys under Settings) is in
`/srv/appdata/osint/spiderfoot/spiderfoot.db`. There is no published image:
Portainer builds it from upstream's last commit (2023, the project is
dormant) on deploy; the first build takes a few minutes.

## From Iris

The hermes assistant can run both (stacks/hermes/README.md, "OSINT").

## Graph view (later)

BBOT can also write to Neo4j (`-om neo4j`) for a clickable graph of what it
found. It is not set up here: its browser UI needs a second address for the
database connection through Traefik.
