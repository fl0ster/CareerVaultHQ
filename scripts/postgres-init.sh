#!/bin/sh
# Run once by the postgres image on an empty data volume (docker-compose.managed.yml).
# Creates the app's role, an ordinary one (no superuser, no BYPASSRLS, so row-level security
# applies to it), and its database. The app creates and migrates the tables itself.
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres -v password="$APP_DB_PASSWORD" <<'SQL'
CREATE ROLE careervault LOGIN PASSWORD :'password' NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
CREATE DATABASE careervault OWNER careervault;
SQL
