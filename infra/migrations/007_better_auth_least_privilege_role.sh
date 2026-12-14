#!/bin/sh
set -eu

# Provision dedicated least-privilege PostgreSQL role for Better Auth (`verikarya_auth`)
# NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS scoped exclusively to `better_auth` schema.
# Zero read/write privileges on `public.*` VeriKarya application tables!
AUTH_PW="${POSTGRES_AUTH_PASSWORD:?set POSTGRES_AUTH_PASSWORD}"
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -v auth_pw="$AUTH_PW" <<'EOSQL'
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'verikarya_auth') THEN
        CREATE ROLE verikarya_auth LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
END
$$;
SELECT format('ALTER ROLE verikarya_auth WITH LOGIN PASSWORD %L', :'auth_pw') \gexec
CREATE SCHEMA IF NOT EXISTS better_auth AUTHORIZATION verikarya_auth;
REVOKE ALL ON SCHEMA public FROM verikarya_auth;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM verikarya_auth;
GRANT USAGE, CREATE ON SCHEMA better_auth TO verikarya_auth;
ALTER ROLE verikarya_auth SET search_path = better_auth;
EOSQL
