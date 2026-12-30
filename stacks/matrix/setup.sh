#!/usr/bin/env bash
# Usage: stacks/matrix/setup.sh [bridge ...]     (default: all bridges except telegram)
# Generates and patches configs ONCE (existing files are kept). Safe to re-run.
#  - Synapse: server_name aperture.blue, Postgres, federation off, registration off
#  - each bridge: config.yaml (homeserver, Postgres DB, who may use it) + registration.yaml,
#    registered with Synapse via app_service_config_files
set -euo pipefail
cd "$(dirname "$0")/../.."
ENV=stacks/matrix/.env; get() { grep "^$1=" $ENV | cut -d= -f2-; }
SERVER=aperture.blue; A=/srv/appdata/matrix; DBPW=$(get MATRIX_DB_PASSWORD)
img() { grep -A3 "container_name: mautrix-$1" stacks/matrix/compose.yaml >/dev/null; grep -B1 "container_name: mautrix-$1" stacks/matrix/compose.yaml | grep image: | awk '{print $2}'; }
declare -A PORT=([whatsapp]=29318 [signal]=29328 [meta]=29319 [instagram]=29320 [slack]=29335 [discord]=29334 [telegram]=29317)
BRIDGES=("${@:-whatsapp signal meta instagram slack discord}"); BRIDGES=(${BRIDGES[@]})

# --- Synapse
if [[ ! -f $A/synapse/homeserver.yaml ]]; then
  sudo install -d -o 991 -g 991 $A/synapse
  docker run --rm -e SYNAPSE_SERVER_NAME=$SERVER -e SYNAPSE_REPORT_STATS=no -e UID=991 -e GID=991 \
    -v $A/synapse:/data "$(grep -A1 'synapse:$' stacks/matrix/compose.yaml | grep image: | awk '{print $2}')" generate
fi
regs=$(for b in "${BRIDGES[@]}"; do echo "/data/appservices/$b.yaml"; done; sudo ls $A/synapse/appservices 2>/dev/null | sed 's|^|/data/appservices/|' || true)
sudo python3 - $A/synapse/homeserver.yaml "$DBPW" $regs <<'PY'
import sys, yaml
p, pw, *regs = sys.argv[1:]
c = yaml.safe_load(open(p))
c["database"] = {"name": "psycopg2", "args": {"user": "synapse", "password": pw, "database": "synapse",
                 "host": "matrix-db", "cp_min": 5, "cp_max": 10}}
c["listeners"] = [{"port": 8008, "tls": False, "type": "http", "x_forwarded": True, "bind_addresses": ["0.0.0.0"],
                   "resources": [{"names": ["client"], "compress": False}]}]   # no federation listener
c["federation_domain_whitelist"] = []          # federation off
c["allow_public_rooms_over_federation"] = False
c["trusted_key_servers"] = []
c["enable_registration"] = False
c["public_baseurl"] = "https://matrix.home.aperture.blue/"
c["app_service_config_files"] = sorted(set(regs))
c["report_stats"] = False
yaml.safe_dump(c, open(p, "w"), sort_keys=False)
PY
sudo install -d -o 991 -g 991 $A/synapse/appservices

# --- bridges
for b in "${BRIDGES[@]}"; do
  d=$A/bridges/$b; image=$(img $b); sudo install -d -o 1337 -g 1337 $d
  # bridge added after the first start of matrix-db: initdb.sh no longer runs, create its database here
  if docker exec matrix-db true 2>/dev/null && ! docker exec matrix-db psql -U synapse -Atc "select 1 from pg_database where datname='mautrix_$b'" | grep -q 1; then
    docker exec matrix-db psql -v ON_ERROR_STOP=1 -U synapse -c "CREATE DATABASE mautrix_$b OWNER synapse ENCODING 'UTF8' LC_COLLATE 'C' LC_CTYPE 'C' TEMPLATE template0;"
  fi
  [[ -f $d/config.yaml ]] || docker run --rm -v $d:/data "$image" >/dev/null 2>&1 || true
  sudo python3 - $d/config.yaml $b "$SERVER" "postgres://synapse:$DBPW@matrix-db/mautrix_$b?sslmode=disable" ${PORT[$b]} \
      "$(get TELEGRAM_API_ID)" "$(get TELEGRAM_API_HASH)" <<'PY'
import sys, yaml
p, b, server, uri, port, tg_id, tg_hash = sys.argv[1:]
c = yaml.safe_load(open(p))
c["homeserver"]["address"] = "http://synapse:8008"
c["homeserver"]["domain"] = server
c["appservice"]["address"] = f"http://mautrix-{b}:{port}"
c["appservice"]["hostname"] = "0.0.0.0"; c["appservice"]["port"] = int(port)
db = c.get("database") if isinstance(c.get("database"), dict) else c["appservice"].get("database")
db["type"] = "postgres"; db["uri"] = uri
c["bridge"]["permissions"] = {"*": "relay", server: "user", f"@admin:{server}": "admin"}
if b == "telegram" and tg_id:
    c.setdefault("network", {})["api_id"] = int(tg_id); c["network"]["api_hash"] = tg_hash
yaml.safe_dump(c, open(p, "w"), sort_keys=False)
PY
  sudo rm -f $d/registration.yaml
  docker run --rm -v $d:/data "$image" >/dev/null 2>&1 || true      # writes registration.yaml
  sudo test -f $d/registration.yaml || { echo "!! $b: no registration.yaml" >&2; exit 1; }
  sudo install -o 991 -g 991 -m 640 $d/registration.yaml $A/synapse/appservices/$b.yaml
  echo "$b: configured"
done
echo "Done. Deploy: bin/portainer-deploy matrix   (or restart synapse if it is running)"
