#!/bin/sh
# One database per bridge, owned by the synapse role (first start of matrix-db only;
# setup.sh creates the database of a bridge added later).
set -e
for db in whatsapp signal meta instagram slack discord telegram; do
  psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -c "CREATE DATABASE mautrix_$db OWNER $POSTGRES_USER ENCODING 'UTF8' LC_COLLATE 'C' LC_CTYPE 'C' TEMPLATE template0;"
done
