#!/usr/bin/env bash
# Manage the project-local PostgreSQL cluster used for development and tests.
#
#   scripts/db.sh start    create the cluster if needed, start it, ensure the dev database exists
#   scripts/db.sh stop     stop the cluster
#   scripts/db.sh status   report whether the cluster accepts connections
#   scripts/db.sh reset    DESTROY the dev cluster and recreate it (asks nothing; dev data only)
#   scripts/db.sh psql     open psql on the dev database
#   scripts/db.sh backup         --database NAME --out DIR (--storage-dir DIR | --no-storage)
#                          read-only backup of one database; never overwrites (scripts/db-backup.sh)
#   scripts/db.sh restore-check  BACKUP_DIR --into medatlas_scratch_SUFFIX [--keep]
#                          restore a backup into a NEW scratch database and compare it; never touches
#                          an existing database (scripts/db-backup.sh). Both are handed to that script
#                          unchanged, before this one looks for server binaries or sets PGPASSWORD, so they
#                          honor MEDATLAS_PG_BIN and a PGPASSWORD the caller exported (see its header).
#
# The cluster lives in .local/postgres (git-ignored), listens on 127.0.0.1 only, uses TCP only (no unix
# socket), and authenticates with a development-only password. It never touches any other PostgreSQL
# installation on the machine. See docs/adr/0011-local-development-and-repository-layout.md.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_DIR="${MEDATLAS_PGDATA:-$ROOT/.local/postgres/data}"
LOG_FILE="${MEDATLAS_PGLOG:-$ROOT/.local/postgres/postgres.log}"
PORT="${MEDATLAS_DB_PORT:-54329}"
DB_USER="${MEDATLAS_DB_USER:-medatlas}"
DB_PASSWORD="${MEDATLAS_DB_PASSWORD:-medatlas}" # development only
DB_NAME="${MEDATLAS_DB_NAME:-medatlas}"
HOST=127.0.0.1

# Locate PostgreSQL server binaries (16 or newer): PATH first, then common install locations.
find_pg_bin() {
  if command -v initdb >/dev/null 2>&1; then
    dirname "$(command -v initdb)"
    return
  fi
  local candidate
  for candidate in \
    /opt/homebrew/opt/postgresql@*/bin \
    /usr/local/opt/postgresql@*/bin \
    /Library/PostgreSQL/*/bin \
    /usr/lib/postgresql/*/bin; do
    if [ -x "$candidate/initdb" ]; then
      echo "$candidate"
      return
    fi
  done
  echo "error: PostgreSQL server binaries (initdb, pg_ctl) not found. Install PostgreSQL 16 or newer." >&2
  exit 1
}

# backup and restore-check are handed over before this script looks for server binaries or sets PGPASSWORD below: they need
# only the client tools, and scripts/db-backup.sh finds them itself (MEDATLAS_PG_BIN) and reads the password itself
# (MEDATLAS_DB_PASSWORD, then PGPASSWORD as the caller set it, then the development default). Nothing here may touch either first.
case "${1:-}" in
  backup | restore-check) exec "$ROOT/scripts/db-backup.sh" "$@" ;;
esac

PG_BIN="$(find_pg_bin)"
export PGPASSWORD="$DB_PASSWORD"

is_running() { "$PG_BIN/pg_isready" -q -h "$HOST" -p "$PORT"; }

cmd_start() {
  mkdir -p "$(dirname "$DATA_DIR")"
  if [ ! -f "$DATA_DIR/PG_VERSION" ]; then
    echo "Creating PostgreSQL cluster in $DATA_DIR"
    local pwfile
    pwfile="$(mktemp)"
    printf '%s' "$DB_PASSWORD" >"$pwfile"
    "$PG_BIN/initdb" -D "$DATA_DIR" -U "$DB_USER" --auth=scram-sha-256 --pwfile="$pwfile" \
      --encoding=UTF8 --no-locale >/dev/null
    rm -f "$pwfile"
  fi
  if is_running; then
    echo "PostgreSQL already running on $HOST:$PORT"
  else
    "$PG_BIN/pg_ctl" -D "$DATA_DIR" -l "$LOG_FILE" -w \
      -o "-c listen_addresses=$HOST -c port=$PORT -c unix_socket_directories=''" start >/dev/null
    echo "PostgreSQL started on $HOST:$PORT"
  fi
  if ! "$PG_BIN/psql" -h "$HOST" -p "$PORT" -U "$DB_USER" -d postgres -tAc \
    "SELECT 1 FROM pg_database WHERE datname = '$DB_NAME'" | grep -q 1; then
    "$PG_BIN/createdb" -h "$HOST" -p "$PORT" -U "$DB_USER" "$DB_NAME"
    echo "Created database $DB_NAME"
  fi
}

cmd_stop() {
  if [ -f "$DATA_DIR/PG_VERSION" ] && is_running; then
    "$PG_BIN/pg_ctl" -D "$DATA_DIR" -m fast -w stop >/dev/null
    echo "PostgreSQL stopped"
  else
    echo "PostgreSQL is not running"
  fi
}

cmd_status() {
  if is_running; then
    echo "PostgreSQL accepting connections on $HOST:$PORT"
  else
    echo "PostgreSQL not running on $HOST:$PORT"
    exit 1
  fi
}

cmd_reset() {
  cmd_stop
  rm -rf "$DATA_DIR"
  cmd_start
}

cmd_psql() {
  exec "$PG_BIN/psql" -h "$HOST" -p "$PORT" -U "$DB_USER" -d "$DB_NAME"
}

case "${1:-}" in
  start) cmd_start ;;
  stop) cmd_stop ;;
  status) cmd_status ;;
  reset) cmd_reset ;;
  psql) cmd_psql ;;
  *)
    echo "usage: scripts/db.sh {start|stop|status|reset|psql|backup|restore-check}" >&2
    exit 2
    ;;
esac
