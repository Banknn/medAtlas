#!/usr/bin/env bash
# Back up a database of the project-local cluster, and check that a backup restores.
# Run it as `scripts/db.sh backup ...` or `scripts/db.sh restore-check ...`.
#
#   backup         --database NAME --out DIR (--storage-dir DIR | --no-storage)
#   restore-check  BACKUP_DIR --into medatlas_scratch_SUFFIX [--keep]
#
# What the safeguards are (docs/runbooks/dev-db-m7-migration.md, section 11, says why):
#   * `backup` only reads. Every session it opens is read-only, and pg_dump writes nothing to the
#     source. It never overwrites: DIR must not exist and must be inside the backup root
#     (.local/backups, git-ignored). It stops if the source changed while it ran.
#   * `restore-check` restores only into a database it creates itself, whose name must match
#     medatlas_scratch_<suffix> and must not exist. There is no --force, no default destination, no
#     rename, and no way to name an existing database. It drops what it created only after checking
#     again that it is the same database (name, oid, owner, not a template), and only when the
#     restore matched the backup. Otherwise it leaves the database and says which one it is. Two
#     small races remain: another session could replace the database between its creation and the
#     read of its oid (the replacement would be taken for the one this run made), and between the
#     last identity check and the DROP DATABASE statement, which names the database and not its
#     oid. Each window is a few milliseconds, and nothing here closes them.
#   * The client tools must be of the server's major version (pg_dump refuses a newer server).
#   * The password is kept in a shell variable and given only to psql, pg_dump, and pg_restore, never
#     exported to the other commands it starts; every other PG* variable the caller exported is
#     dropped (PGHOSTADDR or PGSERVICE could send a connection elsewhere than the host and port it
#     reports). What it writes is readable by the user alone (umask 077).
#   * It never prints the password or a connection URL, and refuses to run under `set -x`. Of what
#     pg_restore says it prints only the start of its first error line, because the rest (the
#     server's message, DETAIL, CONTEXT, the statement) can quote the contents of rows. What pg_dump
#     and psql print is passed through unfiltered; it was reviewed by reading, not exhaustively.
#
# What the comparison after a restore covers, and what it does not:
#   * Data: for each table of schema public, the row count and an md5 of all its rows.
#   * Schema, of schema public only: each column's table, position, name, type and nullability (not
#     its default); each constraint's table, name and type (not its definition); each index's table
#     and name; each non-internal trigger's table and name; each function's name and argument types.
#   * Not compared: sequence values, the definitions of constraints, indexes, views and functions,
#     types, extensions, other schemas, privileges, comments, roles, and large objects. The storage
#     archive is not restored: its number of files is compared with the directory's before and
#     after it is made, and its content is not compared.
#
# Connection settings: MEDATLAS_DB_PORT (54329), MEDATLAS_DB_USER (medatlas), MEDATLAS_DB_HOST
# (127.0.0.1), and the password, taken from MEDATLAS_DB_PASSWORD, else from PGPASSWORD as the caller
# exported it, else a development-only default. MEDATLAS_PG_BIN names the directory of the client
# tools; MEDATLAS_BACKUP_ROOT moves the backup root.
set -euo pipefail

case $- in
  *x*)
    echo "error: refusing to run with xtrace (set -x): it would print the password" >&2
    exit 2
    ;;
esac

umask 077 # what this writes (a dump, digests, an archive, temporary files) is readable by the user alone

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
HOST="${MEDATLAS_DB_HOST:-127.0.0.1}"
PORT="${MEDATLAS_DB_PORT:-54329}"
DB_USER="${MEDATLAS_DB_USER:-medatlas}"
DB_PASSWORD="${MEDATLAS_DB_PASSWORD:-${PGPASSWORD:-medatlas}}" # development only
# The password stays in this shell variable and is given only to the commands that connect (psql, pg_dump,
# pg_restore). Every other libpq variable the caller exported is dropped as well: PGHOSTADDR or PGSERVICE
# could send a connection somewhere other than the host and port this tool reports.
for name in $(compgen -e); do
  case "$name" in
    PG* | MEDATLAS_DB_PASSWORD) unset "$name" ;;
  esac
done
BACKUP_ROOT="${MEDATLAS_BACKUP_ROOT:-$ROOT/.local/backups}"
MAINT_DB=postgres

# State that the exit trap reports on (declared first so that it exists whatever fails).
OUT=""
BACKUP_DONE=0
BACKUP_DIR=""
INTO=""
SCRATCH_STATE="none"
SCRATCH_OID=""

NAME_RE='^[a-z][a-z0-9_]{0,62}$'
SCRATCH_RE='^medatlas_scratch_[a-z0-9_]{1,40}$'
LEAF_RE='^[A-Za-z0-9][A-Za-z0-9._-]{0,100}$'

die() {
  echo "error: $*" >&2
  exit 1
}

usage_error() {
  echo "error: $*" >&2
  echo "usage: scripts/db.sh backup --database NAME --out DIR (--storage-dir DIR | --no-storage)" >&2
  echo "       scripts/db.sh restore-check BACKUP_DIR --into medatlas_scratch_SUFFIX [--keep]" >&2
  exit 2
}

[[ $PORT =~ ^[0-9]{1,5}$ ]] || usage_error "MEDATLAS_DB_PORT must be a number"
[[ $HOST =~ ^[A-Za-z0-9._-]+$ ]] || usage_error "MEDATLAS_DB_HOST must be a host name or address"
[[ $DB_USER =~ ^[A-Za-z_][A-Za-z0-9_]{0,62}$ ]] || usage_error "MEDATLAS_DB_USER is not a plain role name"

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$@"
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$@"
  else
    die "neither sha256sum nor shasum is installed"
  fi
}

# --- PostgreSQL client tools ------------------------------------------------------------------------
PSQL=""
PG_DUMP=""
PG_RESTORE=""
SERVER_NUM=""
SERVER_VERSION=""
CLIENT_VERSION=""

candidate_dirs() {
  if [ -n "${MEDATLAS_PG_BIN:-}" ]; then
    echo "$MEDATLAS_PG_BIN"
    return
  fi
  if command -v psql >/dev/null 2>&1; then
    dirname "$(command -v psql)"
  fi
  local d
  for d in /opt/homebrew/opt/postgresql@*/bin /usr/local/opt/postgresql@*/bin \
    /Library/PostgreSQL/*/bin /usr/lib/postgresql/*/bin; do
    if [ -d "$d" ]; then
      echo "$d"
    fi
  done
}

major_of() { # "pg_dump (PostgreSQL) 18.4" -> 18
  sed -n 's/^.*(PostgreSQL) \([0-9][0-9]*\).*$/\1/p'
}

psql_with() { # $1 = psql binary, then arguments
  local bin="$1"
  shift
  PGPASSWORD="$DB_PASSWORD" PGOPTIONS='-c default_transaction_read_only=on' "$bin" -X -At -F ' | ' -v ON_ERROR_STOP=1 \
    -h "$HOST" -p "$PORT" -U "$DB_USER" --no-password "$@"
}

psql_ro() { # database, then psql arguments; read-only session
  local db="$1"
  shift
  psql_with "$PSQL" -d "$db" "$@"
}

psql_rw() { # database, then psql arguments; a session that may write (only to create or drop the scratch database)
  local db="$1"
  shift
  PGPASSWORD="$DB_PASSWORD" "$PSQL" -X -At -F ' | ' -v ON_ERROR_STOP=1 -h "$HOST" -p "$PORT" -U "$DB_USER" --no-password -d "$db" "$@"
}

select_tools() {
  local first="" d out found=""
  while IFS= read -r d; do
    if [ -x "$d/psql" ]; then
      first="$d/psql"
      break
    fi
  done < <(candidate_dirs)
  [ -n "$first" ] || die "psql was not found; install the PostgreSQL client tools or set MEDATLAS_PG_BIN to their directory"
  out="$(psql_with "$first" -d "$MAINT_DB" -c 'SHOW server_version_num' 2>&1)" ||
    die "cannot connect to $HOST:$PORT as $DB_USER: $out"
  SERVER_NUM="$out"
  [[ $SERVER_NUM =~ ^[0-9]{5,6}$ ]] || die "unexpected server_version_num"
  local server_major=$((SERVER_NUM / 10000))
  while IFS= read -r d; do
    if [ -x "$d/psql" ] && [ -x "$d/pg_dump" ] && [ -x "$d/pg_restore" ]; then
      local dm rm pm
      dm="$("$d/pg_dump" --version | major_of)"
      rm="$("$d/pg_restore" --version | major_of)"
      pm="$("$d/psql" --version | major_of)"
      found="$found pg_dump $dm in $d;"
      if [ "$dm" = "$server_major" ] && [ "$rm" = "$server_major" ] && [ "$pm" = "$server_major" ]; then
        PSQL="$d/psql"
        PG_DUMP="$d/pg_dump"
        PG_RESTORE="$d/pg_restore"
        break
      fi
    fi
  done < <(candidate_dirs)
  [ -n "$PSQL" ] ||
    die "no PostgreSQL client tools of the server's major version ($server_major) were found (found:${found:- none}); install them or set MEDATLAS_PG_BIN"
  SERVER_VERSION="$(psql_ro "$MAINT_DB" -c 'SHOW server_version')"
  CLIENT_VERSION="$("$PG_DUMP" --version | sed -n 's/^.*(PostgreSQL) \(.*\)$/\1/p')"
}

versions_line() {
  echo "versions: server $SERVER_VERSION; pg_dump/pg_restore/psql $CLIENT_VERSION (same major version, as required)"
}

# --- reads of a database (all read-only) ------------------------------------------------------------
db_identity() { # a validated name -> "oid | owner | is_template", or nothing if there is no such database
  psql_ro "$MAINT_DB" -v "n=$1" <<'SQL'
SELECT d.oid, r.rolname, d.datistemplate FROM pg_database d JOIN pg_roles r ON r.oid = d.datdba WHERE d.datname = :'n'
SQL
}

digests() { # table | rows | md5 of all rows, for every public table of database $1
  psql_ro "$1" <<'SQL' | LC_ALL=C sort
SELECT format('SELECT %L, count(*), md5(coalesce(string_agg(x::text, E''\n'' ORDER BY x::text), '''')) FROM public.%I x', tablename, tablename)
FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename
\gexec
SQL
}

schema_fingerprint() { # the columns, constraints, indexes, triggers, and functions of database $1
  psql_ro "$1" <<'SQL' | LC_ALL=C sort
SELECT 'column | ' || c.table_name || ' | ' || c.ordinal_position || ' | ' || c.column_name || ' | ' || c.data_type || ' | ' || c.is_nullable
  FROM information_schema.columns c WHERE c.table_schema = 'public'
UNION ALL
SELECT 'constraint | ' || conrelid::regclass::text || ' | ' || conname || ' | ' || contype::text
  FROM pg_constraint WHERE connamespace = 'public'::regnamespace
UNION ALL
SELECT 'index | ' || tablename || ' | ' || indexname FROM pg_indexes WHERE schemaname = 'public'
UNION ALL
SELECT 'trigger | ' || t.tgrelid::regclass::text || ' | ' || t.tgname
  FROM pg_trigger t JOIN pg_class cl ON cl.oid = t.tgrelid WHERE NOT t.tgisinternal AND cl.relnamespace = 'public'::regnamespace
UNION ALL
SELECT 'function | ' || p.proname || '(' || pg_get_function_identity_arguments(p.oid) || ')'
  FROM pg_proc p WHERE p.pronamespace = 'public'::regnamespace
SQL
}

table_count() {
  psql_ro "$1" -c "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'"
}

# --- backup -----------------------------------------------------------------------------------------
backup_exit() {
  if [ -n "$OUT" ] && [ "$BACKUP_DONE" != 1 ] && [ -d "$OUT" ]; then
    echo "backup INCOMPLETE: $OUT was left in place and is marked INCOMPLETE; do not use it. Nothing was changed in the database." >&2
  fi
}

validate_out() { # $1 = the --out argument; sets OUT to an absolute path that is new and inside the backup root
  local out="$1" abs leaf parent parent_real root_real
  [ -n "$out" ] || usage_error "--out is empty"
  case "$out" in
    *$'\n'* | *$'\r'*) usage_error "--out contains a line break" ;;
    /*) abs="$out" ;;
    *) abs="$PWD/$out" ;;
  esac
  case "/$abs/" in
    */../* | */./*) usage_error "--out must not contain '.' or '..' components" ;;
  esac
  leaf="$(basename "$abs")"
  parent="$(dirname "$abs")"
  [[ $leaf =~ $LEAF_RE ]] || usage_error "the last part of --out may use only letters, digits, '.', '_' and '-'"
  if [ ! -d "$BACKUP_ROOT" ] && [ "$parent" = "$BACKUP_ROOT" ]; then
    mkdir -p "$BACKUP_ROOT"
  fi
  [ -d "$parent" ] || usage_error "the parent directory of --out does not exist: $parent"
  [ -d "$BACKUP_ROOT" ] || usage_error "the backup root does not exist: $BACKUP_ROOT"
  parent_real="$(cd "$parent" && pwd -P)"
  root_real="$(cd "$BACKUP_ROOT" && pwd -P)"
  case "$parent_real/" in
    "$root_real"/*) ;;
    *) usage_error "--out must be inside the backup root $BACKUP_ROOT" ;;
  esac
  if [ -e "$parent_real/$leaf" ] || [ -L "$parent_real/$leaf" ]; then
    die "$parent_real/$leaf already exists; a backup is never overwritten"
  fi
  OUT="$parent_real/$leaf"
}

cmd_backup() {
  local database="" out="" storage="" no_storage=0
  while [ $# -gt 0 ]; do
    case "$1" in
      --database)
        [ $# -ge 2 ] || usage_error "--database needs a value"
        database="$2"
        shift 2
        ;;
      --out)
        [ $# -ge 2 ] || usage_error "--out needs a value"
        out="$2"
        shift 2
        ;;
      --storage-dir)
        [ $# -ge 2 ] || usage_error "--storage-dir needs a value"
        storage="$2"
        shift 2
        ;;
      --no-storage)
        no_storage=1
        shift
        ;;
      -h | --help)
        usage
        exit 0
        ;;
      *) usage_error "unknown argument: $1" ;;
    esac
  done
  [ -n "$database" ] || usage_error "--database is required"
  [ -n "$out" ] || usage_error "--out is required"
  [[ $database =~ $NAME_RE ]] || usage_error "invalid database name (lower case letters, digits and '_', starting with a letter)"
  case "$database" in
    postgres | template0 | template1) usage_error "refusing to back up the system database $database" ;;
  esac
  if [ -n "$storage" ] && [ "$no_storage" = 1 ]; then usage_error "give --storage-dir or --no-storage, not both"; fi
  if [ -z "$storage" ] && [ "$no_storage" = 0 ]; then usage_error "give --storage-dir DIR (the original files the database refers to) or --no-storage"; fi
  local storage_real=""
  if [ -n "$storage" ]; then
    [ -d "$storage" ] || usage_error "--storage-dir is not a directory: $storage"
    [ ! -L "$storage" ] || usage_error "--storage-dir must not be a symbolic link"
    storage_real="$(cd "$storage" && pwd -P)"
  fi
  validate_out "$out"
  if [ -n "$storage_real" ]; then
    case "$OUT/" in
      "$storage_real"/*) usage_error "--storage-dir must not contain the backup directory $OUT: the archive would try to include itself" ;;
    esac
  fi

  select_tools
  local ident
  ident="$(db_identity "$database")"
  [ -n "$ident" ] || die "database $database does not exist on $HOST:$PORT"
  local oid owner is_template
  oid="$(echo "$ident" | cut -d'|' -f1 | tr -d ' ')"
  owner="$(echo "$ident" | cut -d'|' -f2 | tr -d ' ')"
  is_template="$(echo "$ident" | cut -d'|' -f3 | tr -d ' ')"
  [ "$is_template" = f ] || die "database $database is a template"
  echo "backing up database $database (oid $oid, owner $owner) from $HOST:$PORT"
  versions_line

  mkdir "$OUT" || die "cannot create $OUT"
  : >"$OUT/INCOMPLETE"

  local tables
  tables="$(table_count "$database")"
  digests "$database" >"$OUT/digests.txt"
  schema_fingerprint "$database" >"$OUT/schema.txt"
  local storage_files=""
  if [ -n "$storage_real" ]; then
    storage_files="$(find "$storage_real" ! -type d | wc -l | tr -d ' ')"
  fi

  PGPASSWORD="$DB_PASSWORD" PGOPTIONS='-c default_transaction_read_only=on' "$PG_DUMP" --format=custom --no-password \
    -h "$HOST" -p "$PORT" -U "$DB_USER" --dbname "$database" --file "$OUT/database.dump"

  local entries
  entries="$("$PG_RESTORE" --list "$OUT/database.dump" | awk '/ TABLE DATA public / {n++} END {print n+0}')"
  [ "$entries" = "$tables" ] || die "the dump lists $entries table data entries but the database has $tables tables"

  digests "$database" >"$OUT/digests.after"
  cmp -s "$OUT/digests.txt" "$OUT/digests.after" || die "the data of $database changed while the backup ran; the backup cannot be trusted"
  schema_fingerprint "$database" >"$OUT/schema.after"
  cmp -s "$OUT/schema.txt" "$OUT/schema.after" || die "the schema of $database changed while the backup ran; the backup cannot be trusted"
  rm -f "$OUT/digests.after" "$OUT/schema.after"

  local files="database.dump backup.info digests.txt schema.txt" storage_note="not-included"
  if [ -n "$storage_real" ]; then
    tar -czf "$OUT/storage.tgz" -C "$(dirname "$storage_real")" "$(basename "$storage_real")"
    local archived after
    archived="$(tar -tzf "$OUT/storage.tgz" | awk '!/\/$/ {n++} END {print n+0}')"
    after="$(find "$storage_real" ! -type d | wc -l | tr -d ' ')"
    [ "$archived" = "$storage_files" ] && [ "$after" = "$storage_files" ] ||
      die "the storage directory changed while it was archived ($storage_files files before, $archived archived, $after after)"
    files="$files storage.tgz"
    storage_note="included"
  fi
  {
    echo "format_version=1"
    echo "database=$database"
    echo "database_oid=$oid"
    echo "database_owner=$owner"
    echo "created_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "server_version=$SERVER_VERSION"
    echo "server_version_num=$SERVER_NUM"
    echo "client_version=$CLIENT_VERSION"
    echo "tables=$tables"
    echo "storage=$storage_note"
    echo "storage_files=${storage_files:-0}"
  } >"$OUT/backup.info"

  # shellcheck disable=SC2086  # the file names are fixed words without spaces
  (cd "$OUT" && sha256 $files >MANIFEST.sha256 && sha256 -c MANIFEST.sha256 >/dev/null) || die "the checksum manifest did not verify"
  rm -f "$OUT/INCOMPLETE"
  BACKUP_DONE=1
  chmod a-w "$OUT"/*
  echo "backup written to $OUT"
  echo "  database.dump  PostgreSQL custom format; its table of contents lists data for all $tables tables"
  echo "  digests.txt    per-table row counts and content digests, taken before and after the dump (identical)"
  echo "  schema.txt     columns, constraints, indexes, triggers, and functions"
  if [ -n "$storage_real" ]; then
    local noun="files"
    [ "$storage_files" = 1 ] && noun="file"
    echo "  storage.tgz    the $storage_files $noun of $(basename "$storage_real"); the number of files was compared with the directory's before and after (their content was not)"
  else
    echo "  storage        NOT included (--no-storage): the files the database refers to are not in this backup"
  fi
  echo "  MANIFEST.sha256 SHA-256 of each file above, verified once after writing"
}

# --- restore-check ----------------------------------------------------------------------------------
restore_exit() {
  if [ "$SCRATCH_STATE" = created ]; then
    echo "the scratch database $INTO (oid $SCRATCH_OID) was created by this run and is STILL THERE; drop it yourself once you are sure it is yours" >&2
  fi
}

info_get() { # key of backup.info -> value
  sed -n "s/^$1=//p" "$BACKUP_DIR/backup.info" | head -1
}

verify_backup_dir() {
  [ -d "$BACKUP_DIR" ] || die "not a directory: $BACKUP_DIR"
  [ ! -e "$BACKUP_DIR/INCOMPLETE" ] || die "$BACKUP_DIR is marked INCOMPLETE; it is not a usable backup"
  [ -f "$BACKUP_DIR/MANIFEST.sha256" ] || die "$BACKUP_DIR has no MANIFEST.sha256; it is not a finished backup"
  local listed f out
  listed="$(awk '{print $2}' "$BACKUP_DIR/MANIFEST.sha256" | sed 's/^\*//')"
  for f in database.dump backup.info digests.txt schema.txt; do
    echo "$listed" | grep -qx "$f" || die "the manifest does not list $f"
  done
  for f in $listed; do
    [[ $f =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || die "the manifest names a file outside the backup directory"
    [ -f "$BACKUP_DIR/$f" ] && [ ! -L "$BACKUP_DIR/$f" ] || die "the manifest lists $f, which is not a plain file of the backup"
  done
  out="$(cd "$BACKUP_DIR" && sha256 -c MANIFEST.sha256 2>&1)" || {
    echo "$out" | grep -v ': OK$' >&2 || true
    die "checksum verification of $BACKUP_DIR failed; the backup was changed or is damaged"
  }
}

# What pg_restore said, without anything a row could be in (AGENTS.md section 10). After `ERROR:` the
# server's message can quote a rejected value, and the DETAIL, CONTEXT, and `Command was:` lines can hold a
# key, a COPY line, or a statement with data. So only the first `pg_restore: error:` line is used, cut
# at its `ERROR:`, which leaves the tool's own words (which step failed, for which table). A failure is
# still a failure: the caller reports it and exits 1 whether or not there is anything to print.
restore_error_start() { # $1 = the file pg_restore's stderr went to
  local first
  first="$(grep -m 1 '^pg_restore: error:' "$1" | sed 's/ERROR:.*$//' | tr -c '[:print:]' ' ' | cut -c1-160 || true)"
  if [ -n "$first" ]; then
    echo "${first}[the server's message is withheld: it can quote rows]"
  else
    echo "[its output is withheld: it can quote rows]"
  fi
}

drop_scratch() { # re-check the identity of the scratch database this run created, then drop it
  local ident oid owner is_template
  ident="$(db_identity "$INTO")"
  oid="$(echo "$ident" | cut -d'|' -f1 | tr -d ' ')"
  owner="$(echo "$ident" | cut -d'|' -f2 | tr -d ' ')"
  is_template="$(echo "$ident" | cut -d'|' -f3 | tr -d ' ')"
  if [[ $INTO =~ $SCRATCH_RE ]] && [ "$oid" = "$SCRATCH_OID" ] && [ "$owner" = "$DB_USER" ] && [ "$is_template" = f ]; then
    psql_rw "$MAINT_DB" -v "n=$INTO" <<'SQL' >/dev/null
DROP DATABASE :"n"
SQL
    SCRATCH_STATE="dropped"
    echo "the scratch database $INTO was dropped after its identity (name, oid $SCRATCH_OID, owner, not a template) was checked again"
  else
    SCRATCH_STATE="kept"
    echo "NOT DROPPED: the database now called $INTO is not the one this run created (expected oid $SCRATCH_OID owned by $DB_USER; found: ${ident:-nothing}). Nothing was dropped." >&2
    return 1
  fi
}

cmd_restore_check() {
  local keep=0
  while [ $# -gt 0 ]; do
    case "$1" in
      --into)
        [ $# -ge 2 ] || usage_error "--into needs a value"
        INTO="$2"
        shift 2
        ;;
      --keep)
        keep=1
        shift
        ;;
      -h | --help)
        usage
        exit 0
        ;;
      -*) usage_error "unknown argument: $1" ;;
      *)
        [ -z "$BACKUP_DIR" ] || usage_error "only one backup directory can be given"
        BACKUP_DIR="$1"
        shift
        ;;
    esac
  done
  [ -n "$BACKUP_DIR" ] || usage_error "the backup directory is required"
  [ -n "$INTO" ] || usage_error "--into is required (there is no default destination)"
  [[ $INTO =~ $SCRATCH_RE ]] || usage_error "--into must match medatlas_scratch_<suffix> (lower case letters, digits and '_', suffix of 1 to 40 characters)"
  verify_backup_dir

  local source num_info
  source="$(info_get database)"
  num_info="$(info_get server_version_num)"
  [[ $source =~ $NAME_RE ]] || die "backup.info names no valid source database"
  [[ $num_info =~ ^[0-9]{5,6}$ ]] || die "backup.info has no valid server_version_num"
  [ "$INTO" != "$source" ] || die "--into is the source database of this backup; a backup is never restored over its source"

  select_tools
  [ $((SERVER_NUM / 10000)) = $((num_info / 10000)) ] ||
    die "the backup was made on PostgreSQL major version $((num_info / 10000)); this server is $((SERVER_NUM / 10000)). Restore it on a server of the same major version"
  [ -z "$(db_identity "$INTO")" ] || die "a database called $INTO already exists; restore-check never uses or overwrites an existing database"
  echo "checking backup $BACKUP_DIR (database $source)"
  versions_line

  psql_rw "$MAINT_DB" -v "n=$INTO" <<'SQL' >/dev/null
CREATE DATABASE :"n" TEMPLATE template0
SQL
  SCRATCH_STATE="created"
  SCRATCH_OID="(not read yet)"
  local ident
  ident="$(db_identity "$INTO")"
  SCRATCH_OID="$(echo "$ident" | cut -d'|' -f1 | tr -d ' ')"
  [ -n "$SCRATCH_OID" ] || die "could not read the identity of the database just created"
  [ "$(echo "$ident" | cut -d'|' -f2 | tr -d ' ')" = "$DB_USER" ] && [ "$(echo "$ident" | cut -d'|' -f3 | tr -d ' ')" = f ] ||
    die "the database just created is not owned by $DB_USER or is a template"
  echo "created the scratch database $INTO (oid $SCRATCH_OID)"

  local problems=0 errfile
  errfile="$(mktemp)"
  if PGPASSWORD="$DB_PASSWORD" "$PG_RESTORE" --exit-on-error --single-transaction --no-password -h "$HOST" -p "$PORT" -U "$DB_USER" \
    --dbname "$INTO" "$BACKUP_DIR/database.dump" 2>"$errfile"; then
    echo "pg_restore finished without error (that alone does not prove the restore; the checks follow)"
  else
    local restore_status=$?
    echo "FAIL: pg_restore failed with exit status $restore_status: $(restore_error_start "$errfile")" >&2
    problems=1
  fi
  rm -f "$errfile"

  if [ "$problems" = 0 ]; then
    local got_digests got_schema
    got_digests="$(mktemp)"
    got_schema="$(mktemp)"
    digests "$INTO" >"$got_digests"
    schema_fingerprint "$INTO" >"$got_schema"
    if cmp -s "$BACKUP_DIR/digests.txt" "$got_digests"; then
      echo "ok: $(wc -l <"$got_digests" | tr -d ' ') tables, with the same row counts and content digests as the source had"
    else
      echo "FAIL: the restored data differs from the backup's digests:" >&2
      diff "$BACKUP_DIR/digests.txt" "$got_digests" | head -20 >&2 || true
      problems=1
    fi
    if cmp -s "$BACKUP_DIR/schema.txt" "$got_schema"; then
      echo "ok: $(wc -l <"$got_schema" | tr -d ' ') schema items (names and types of the columns, constraints, indexes, triggers, and functions of schema public; not their definitions) are the same"
    else
      echo "FAIL: the restored schema differs from the backup's:" >&2
      diff "$BACKUP_DIR/schema.txt" "$got_schema" | head -20 >&2 || true
      problems=1
    fi
    rm -f "$got_digests" "$got_schema"
  fi

  if [ "$problems" != 0 ]; then
    SCRATCH_STATE="kept"
    echo "RESULT: FAIL. The scratch database $INTO (oid $SCRATCH_OID) was LEFT IN PLACE for inspection; nothing else was touched." >&2
    echo "  When you are done with it, and only after checking that it is this one, drop it: dropdb -h $HOST -p $PORT -U $DB_USER $INTO" >&2
    return 1
  fi
  if [ "$keep" = 1 ]; then
    SCRATCH_STATE="kept"
    echo "RESULT: PASS. The scratch database $INTO (oid $SCRATCH_OID) was kept (--keep). Drop it yourself when done: dropdb -h $HOST -p $PORT -U $DB_USER $INTO"
    return 0
  fi
  drop_scratch || return 1
  echo "RESULT: PASS. The backup restored into a new database and matched; the scratch database is gone."
}

# One exit trap: report what an interrupted run left behind, and turn any failure into status 1
# (a usage error stays 2), so that callers see the same codes whatever tool failed.
on_exit() {
  local rc=$?
  backup_exit
  restore_exit
  if [ "$rc" -ne 0 ] && [ "$rc" -ne 2 ]; then
    rc=1
  fi
  exit "$rc"
}
trap on_exit EXIT

usage() { # the comment block at the top of this file
  awk 'NR == 1 { next } /^#/ { sub(/^# ?/, ""); print; next } { exit }' "${BASH_SOURCE[0]}"
}

case "${1:-}" in
  backup)
    shift
    cmd_backup "$@"
    ;;
  restore-check)
    shift
    cmd_restore_check "$@"
    ;;
  -h | --help | help)
    usage
    ;;
  *)
    usage_error "expected a subcommand: backup or restore-check"
    ;;
esac
