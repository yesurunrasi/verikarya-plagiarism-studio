#!/bin/sh
set -eu

# Provision LOGIN + password on least-privilege verikarya_app role (NOSUPERUSER NOBYPASSRLS)
# Uses psql -v parameter binding to avoid SQL injection from special characters in passwords.
APP_PW="${POSTGRES_APP_PASSWORD:-$POSTGRES_PASSWORD}"
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -v app_pw="$APP_PW" <<'EOSQL'
SELECT format('ALTER ROLE verikarya_app WITH LOGIN PASSWORD %L', :'app_pw') \gexec
EOSQL
