#!/bin/sh
set -eu
: "${ELP_RUNTIME_PASSWORD:?ELP_RUNTIME_PASSWORD must be set}"
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set=runtime_password="$ELP_RUNTIME_PASSWORD" <<'SQL'
CREATE ROLE elp_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS PASSWORD :'runtime_password';
SQL
