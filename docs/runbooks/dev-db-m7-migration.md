# Runbook: bring the development database to M7 (migrations 0015 and 0016, then the terminology)

**Status (2026-11-04): THE MIGRATIONS 0015 TO 0020 AND THE SEED WERE RUN ON THE DEVELOPMENT DATABASE `medatlas` ON 2026-11-04, AND THE WORKER WAS STARTED; THE TERMINOLOGY LOAD
(SECTION 5) HAS NOT BEEN RUN.** Section 12 is the record of that run, made from its recorded output. It is a record, not a procedure and not a go-ahead: **`make terminology`
still needs the owner's explicit approval and the owner's decision about the UCUM file (section 5)**, and any further run of section 4 or 5 needs an approval of its own. A successful
rehearsal on a scratch database is not that approval. Sections 1 to 3 only read the development database; 4 and 5 write to it.

**Everything from here to section 11 is the text of 2026-10-21 and its dated notes, kept as written.** It was written for migrations 0015 and 0016 and was **adapted, not re-run as written**,
for the run of 2026-11-04 (six migrations, not two). Where it says "not executed", "not authorized", "at 0014", "16 migrations", "applied 2", or "33 tables", it describes the
state on its date; the figures of the run of 2026-11-04 (20 ledger rows, 37 tables) are in section 12.

*As first written on 2026-10-21 (superseded for the migration by the status above; the rule about the terminology stands):* **NOT EXECUTED, AND NOT AUTHORIZED.** Nothing in this document had
been run against the development database `medatlas`, and it was not connected to while this was written. **On 2026-10-21 the owner confirmed that neither the migration (section 4) nor the
terminology load (section 5) is authorized**; they stay blocked until a separate, explicit approval for that run.

**Note added 2026-10-22, after M8 (the rest of this runbook is as written on 2026-10-21 and was not re-run).** The repository now also has
migration `0017_procedure_event.sql` (M8, ADR-0021), which this runbook does not know about. On a tree that has it, `make migrate` in section 4
applies **three** migrations (`0015_verification`, `0016_terminology`, `0017_procedure_event`), not two, and the counts and "Expected" lines that
say 16 migrations, "applied 2", or "migrations 0001 to 0016" describe the tree as it was at M7. The runbook still has **not been executed and is not
authorized**; if the owner approves a run, the counts and the sections that name the last migration need revising first, and migration 0017 needs the
same rehearsal on a restored copy that 0015 and 0016 had.

**Note added 2026-10-22, after M9 (the rest of this runbook was not re-run).** M9 added `make integrity` (`python -m medatlas integrity check`), a read-only check of the evidence and provenance records that exits 2 and says `schema_out_of_date` while any migration is unapplied, as the development database is now. After a migration the owner approves, it is a further read-only check beside section 6 (exit 0: every check ran and found nothing). It was **not** run against `medatlas` and is not part of the authorized steps; this note changes no step.

**Note added 2026-10-23, after M10 (the rest of this runbook was not re-run).** The repository now also has migration `0018_synthetic_generator.sql` (M10, ADR-0023, Accepted), so `make migrate` applies **four**
migrations to a database at `0014` (`0015` to `0018`), and the counts above are older still. `0018` changes two tables that already exist, `synthetic_batch` (new columns, a new check, an immutability trigger) and `subject` (the
`evaluation` purpose, a check, a composite foreign key, an index), and rewrites no row: every batch and subject that exists keeps its values and is for research. It has been applied from empty, and (by `tests/db/test_synthetic_generator_upgrade.py`) to a scratch database at `0017` holding a batch, subjects, and
documents, which came through unchanged; it has **not** been applied to a copy of the populated development database, and the runbook still has **not been executed and is not authorized**.

**Note added 2026-10-24, after M11 (the rest of this runbook was not re-run).** The repository now also has migration `0019_text_chunk.sql` (M11, ADR-0024, **Accepted**; the acceptance authorises no database operation), so `make migrate` applies **five**
migrations to a database at `0014` (`0015` to `0019`), and the counts above are older still. `0019` adds one table (`text_chunk`) and five full-text indexes (on `fact_condition`, `fact_observation`,
`fact_medication_statement`, `fact_procedure`, and `fact_event`), widens the check on the stage and on the parent run of `processing_run` to allow the stage `chunk`, and adds two uniqueness constraints
(`processing_run (id, parent_run_id)` and `segment (id, parse_run_id)`); it rewrites no row. It has been applied from empty and, by `tests/db/test_text_chunk_upgrade.py`, to a scratch database at `0018` holding
runs, segments, and facts of all five kinds with a decision and a correction (every old row identical afterwards, the old facts found by a search at once, the old parse chunkable); it has **not** been applied to a copy
of the populated development database, which is still recorded at `0014`, and the runbook still has **not been executed and is not authorized**. Building five indexes on a large fact table takes a lock on that table
for the time it takes (a short time at the sizes this project has had, and not measured on the development database).

**What was verified, and how.** On 2026-10-21, after the last edit of this document, a throwaway script (not in the repository) took the code
blocks out of this very file and ran them in order against **scratch databases only**, on the project-local cluster (127.0.0.1:54329), and
compared what they printed with the "Expected" blocks written here. That includes `scripts/db.sh backup` and `scripts/db.sh restore-check` (section
11), which ran for real. It did so in a shell as typed at a prompt and again under `set -euo pipefail`; both passed. The one change it made: in
sections 4 and 5, `make migrate` and `make terminology` were given the scratch database's URL on that command, because as written they use the
Makefile's default, which is the development database. A second scratch database exercised the sample-only path of section 5. The scratch
"development database" was a restore of the sealed backup of 2026-10-20 (a database at migration 0014), used as **test material: it says nothing
about the real development database now.** The real one has not been looked at; its state is what section 1 finds out. The scratch databases were
dropped afterwards, each only after its name matched a scratch pattern, it was not one that existed before, and its owner and not-a-template flag
were checked. **This is not a go-ahead: sections 4 and 5 need the owner's explicit approval for each run (section 10).**

**What changed after that run, and was not run again.** The backup tool was changed after the harness run above, in a later review of the same day:
`scripts/db.sh` now hands `backup` and `restore-check` over before it looks for server binaries or sets a password; the tool drops every `PG*` variable the caller
exported, keeps the password out of the environment of the commands that do not connect, writes with `umask 077`, and refuses a storage directory that contains the backup directory; it prints only the start of
`pg_restore`'s first error line; and two lines it prints were reworded (the `storage.tgz` line in section 2 and the `ok: <n> schema items` line in section 3,
whose Expected text here was edited by hand to match), as was its help text. **They were then run against PostgreSQL 18.4 on 2026-10-22 (local time) in an authorized
run that used scratch databases only** (section 11, "Verified, and when"): the 72 tests, a manual smoke test through `scripts/db.sh`, and a rehearsal of the
tool-related blocks of sections 0, 2, 3, and 4, whose Expected text (the two hand-edited lines included) matched. **Still not run again:** the `make migrate` and
`make terminology` lines of section 3 and `post_checks`, sections 1 and 4 to 9 against `medatlas`, and anything that needs a database at migration 0014.

## What this does, in one table

| Step | Target database | What | Writes to `medatlas`? | Expected effect |
|---|---|---|---|---|
| 0 | none (the repository) | Check the repository and stop everything that uses the database | No | Clean tree at a commit that has migrations 0001 to 0016; no API, worker, or web server running |
| 1 | `medatlas`, read-only sessions | Confirm which server and database this is, and its ledger | No | PostgreSQL 18 on port 54329 in this repository's `.local/postgres/data`; database `medatlas`, owner `medatlas`; ledger exactly 0001 to 0014; nobody else connected |
| 2 | `medatlas`, read-only (`pg_dump` only reads) | Take a fresh backup | No | A dump, a storage archive, row digests, checksums, in `.local/backups/` (git-ignored) |
| 3 | **A new scratch database only** (`medatlas` is read once more, to prove it was not touched) | Prove the backup restores, and rehearse the migration and the terminology on the restored copy | No | The restore equals the live database; `make migrate` applies 0015 and 0016 there; the terminology loads there; the checks of section 6 pass there; `medatlas` is still at 14 |
| 4 | **`medatlas`: WRITES** | `make migrate` | **Yes** | `applied 2 migration(s): 0015_verification, 0016_terminology`; five new tables |
| 5 | **`medatlas`: WRITES** | `make terminology` | **Yes** | `loaded:` for the sample (47 concepts) and the UCUM subset (52 concepts) |
| 6 | `medatlas`, read-only | Check the result | No | Section 6 passes; the API's `/api/v1/health` returns 200 |
| 7 | A new database; then, only with the owner's say-so, a rename of `medatlas` | Recovery, only if needed | Only with the owner's say-so | A restored copy swapped in by rename; nothing is dropped |

Everything in sections 0 to 3 can be done before the owner decides anything about 4 and 5; it proves the plan, and changes nothing in `medatlas`.

**Decide before step 5.** A terminology file is immutable once loaded: loading a file whose content differs under a loaded `(code, version)`
is refused, and a change is a new version. So if the owner wants any change to `backend/fixtures/terminology/ucum-2.2-s1.json` (its licence
note, or a correction after a person has reviewed the 52 codes: see `docs/reviews/M7-ucum-licence.md`), make it **before** step 5. The
current file loads as `ucum 2.2-s1`; the rehearsal of 2026-10-21 03:02, recorded in the M7 report, loaded the earlier label `2.1-s1` and is
not evidence for the current file (the checks below are). **The files this runbook was verified with** are pinned in section 5; if they
differ when step 5 comes, stop (section 8).

## 0. Before you start

Open a **bash** shell (`bash`; the commands use bash features) at the repository root. Do not use `set -x` or paste a password into a command.

```bash
git status --short                      # expect: nothing, or only files you know about
git rev-parse --short HEAD              # expect: 472577b or a later commit
git log --oneline -1 -- backend/migrations/0016_terminology.sql      # expect: e831c3f (never edited since)
ls backend/migrations | tail -3         # expect: 0014_..., 0015_verification.sql, 0016_terminology.sql
```

Stop `make api`, `make worker`, `make web`, and anything else that talks to `medatlas` (a terminal running `python -m medatlas ...`). Then, once:

```bash
export PATH="/Library/PostgreSQL/18/bin:$PATH"       # the client tools; the backup tool uses the first psql on PATH
pg_dump --version; psql --version                    # expect: both 18.x (the server is 18.4)
export PGHOST=127.0.0.1 PGPORT=54329 PGUSER=medatlas
read -rs -p "Development database password: " PGPASSWORD; export PGPASSWORD; echo    # typed, never written to a file

ro_psql() { PGOPTIONS='-c default_transaction_read_only=on' psql -X -At -F ' | ' --no-password "$@"; }
digests() { # table | rows | md5 of all rows, for every public table of database $1 (fine for this small database)
  ro_psql -d "$1" <<'SQL' | LC_ALL=C sort
SELECT format('SELECT %L, count(*), md5(coalesce(string_agg(x::text, E''\n'' ORDER BY x::text), '''')) FROM public.%I x', tablename, tablename)
FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename
\gexec
SQL
}
identity() { # the database $1, read through the maintenance database
  ro_psql -d postgres -c "SELECT d.oid, d.datname, r.rolname, d.datistemplate FROM pg_database d JOIN pg_roles r ON r.oid = d.datdba WHERE d.datname = '$1'"
}
post_checks() { # database $1, after migrate and terminology (read-only)
  ro_psql -d "$1" -c "SELECT migration_id FROM _yoyo_migration ORDER BY applied_at_utc, migration_id" > "$RUN/ledger-after-$1.txt"
  wc -l < "$RUN/ledger-after-$1.txt" | tr -d ' '
  ls backend/migrations | sed 's/\.sql$//' | diff - "$RUN/ledger-after-$1.txt" && echo "ledger = the files on disk"
  ro_psql -d "$1" -c "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'"
  digests "$1" > "$RUN/digests-after-$1.txt"
  diff <(cut -d'|' -f1,2 "$RUN/backup/digests.txt" | grep -v -E '^_yoyo_(log|migration) ') \
       <(cut -d'|' -f1,2 "$RUN/digests-after-$1.txt" | grep -v -E '^(_yoyo_log|_yoyo_migration|concept|concept_mapping|concept_term|terminology_system|verification_decision) ') \
    && echo "the 26 other tables: same row counts"
  ro_psql -d "$1" -c "SELECT code, version, kind, (SELECT count(*) FROM concept c WHERE c.system_id = s.id) FROM terminology_system s ORDER BY code"
  ro_psql -d "$1" -c "SELECT domain, count(*) FROM concept GROUP BY 1 ORDER BY 1"
  ro_psql -d "$1" -c "SELECT kind, count(*) FROM concept_term GROUP BY 1 ORDER BY 1"
  ro_psql -d "$1" -c "SELECT (SELECT count(*) FROM concept_mapping), (SELECT count(*) FROM verification_decision)"
}
DB=medatlas
RUN=".local/backups/m7-0016-$(date +%Y%m%d-%H%M%S)"; (umask 077; mkdir -p "$RUN"); echo "$RUN"
```

`ro_psql` opens every session read-only (`default_transaction_read_only=on`), so a typing mistake cannot write. The password never appears in
a command line or in the output of anything below. `scripts/db.sh backup` and `restore-check` use the `PGPASSWORD` typed above: they hand
over to `scripts/db-backup.sh` before `db.sh` sets a password of its own, and that script reads `MEDATLAS_DB_PASSWORD` first, then
`PGPASSWORD`, then the development default (section 11). Do not set `MEDATLAS_DB_PASSWORD` or `MEDATLAS_PG_BIN` for this runbook: section 1
stops on any `MEDATLAS_*` variable, and the tool finds the client tools on `PATH`. `post_checks` is used in section 3 (on the scratch copy) and in section 6 (on `medatlas`).

## 1. Gates: is this the database we mean? (read-only)

**Target: `medatlas`, read-only sessions.**

```bash
test ! -e .env && echo "no .env file"
vars=$(env | cut -d= -f1 | grep '^MEDATLAS_' || true); [ -z "$vars" ] && echo "no MEDATLAS_* variable in this shell" || echo "STOP: set in this shell: $vars"
grep -n 'MEDATLAS_DATABASE_URL ?=' Makefile | sed -E 's#//[^@]*@#//***@#'
ro_psql -d postgres -c "SELECT split_part(version(), ' on ', 1)" -c "SHOW port" -c "SHOW data_directory"
identity "$DB" | tee "$RUN/identity-before.txt"
ro_psql -d "$DB" -c "SELECT migration_id FROM _yoyo_migration ORDER BY applied_at_utc, migration_id" > "$RUN/ledger-before.txt"
wc -l < "$RUN/ledger-before.txt" | tr -d ' '
ls backend/migrations | sed 's/\.sql$//' | head -14 | diff - "$RUN/ledger-before.txt" && echo "ledger = the first 14 files"
ro_psql -d "$DB" -c "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'"
ro_psql -d "$DB" -c "SELECT count(*) FROM pg_stat_activity WHERE datname = '$DB' AND pid <> pg_backend_pid()"
```

**Expected** (the values seen on the scratch database are in brackets; the live ones must match these):

| Check | Expected |
|---|---|
| `no .env file`, and no `MEDATLAS_*` variable | so `make migrate` uses the Makefile's default: `postgresql://***@127.0.0.1:54329/medatlas` (the password is masked by the `sed`) |
| server | `PostgreSQL 18.4` (any 18.x), port `54329`, data directory `<this repository>/.local/postgres/data` |
| identity | exactly one row: `<oid> \| medatlas \| medatlas \| f` (name, owner, not a template). **Write the oid down: it is checked again before step 4** |
| ledger | 14 lines, `0001_baseline` to `0014_fact_observation_medication_temporal`, and `ledger = the first 14 files` |
| tables | `28` (the number at 0014 on 2026-10-20; a different number is a stop condition until explained) |
| other connections | `0` |

If any of them differs, **stop** (section 8). Do not reason that the difference is harmless and continue.

## 2. Backup (reads the development database; changes nothing in it)

**Target: `medatlas`, read-only: the tool opens only read-only sessions, and `pg_dump` runs in a snapshot and writes nothing to it. Its files go to `.local/backups/`.**
The tool is `scripts/db.sh backup` (`scripts/db-backup.sh`); section 11 says what it checks and what it refuses.

```bash
scripts/db.sh backup --database "$DB" --storage-dir .local/storage --out "$RUN/backup"
```

**Expected** (the figures are those of the scratch database; the live ones are whatever the database and `.local/storage` hold):

```
backing up database medatlas (oid <oid>, owner medatlas) from 127.0.0.1:54329
versions: server 18.4; pg_dump/pg_restore/psql 18.4 (same major version, as required)
backup written to <this repository>/.local/backups/m7-0016-<timestamp>/backup
  database.dump  PostgreSQL custom format; its table of contents lists data for all 28 tables
  digests.txt    per-table row counts and content digests, taken before and after the dump (identical)
  schema.txt     columns, constraints, indexes, triggers, and functions
  storage.tgz    the 11 files of storage; the number of files was compared with the directory's before and after (their content was not)
  MANIFEST.sha256 SHA-256 of each file above, verified once after writing
```

The oid must be the one section 1 wrote down, and the table count the one section 1 found. Any other output, or a non-zero exit, **stops the run**:
the tool then leaves the directory in place marked `INCOMPLETE`, and nothing in the database has changed. `--storage-dir` archives the original
files the database refers to (the architecture keeps them outside the database, ADR-0012), so the restore point is whole; the migration does not
touch them. Use `--no-storage` only to say, on purpose, that the files are not part of this backup.

This backup replaces the one of 2026-10-20 17:07 (`.local/backups/m6-0015-20261020-170739`), which is **not** evidence of the database's current
content and is not used here except as the test material for the rehearsal described at the top.

## 3. Prove the backup restores, and rehearse on the restored copy (a separate scratch database)

**Target: a NEW scratch database, `medatlas_scratch_m7_<timestamp>`, which `restore-check` creates. Nothing here may write to `medatlas`.**
`restore-check` restores only into a database it creates itself, refuses any name that is not `medatlas_scratch_<suffix>` or that already exists,
and compares what it restored with what the backup recorded (section 11). It is run with `--keep` so that the rehearsal can use the copy. The
rehearsal's `make` commands take their target from `MEDATLAS_DATABASE_URL` set on that one command; that works only because section 1 showed there
is no `.env` (a `.env` would override it, since the Makefile includes it), so the last line below checks that `medatlas` did not move.

```bash
SCRATCH="medatlas_scratch_m7_$(date +%Y%m%d_%H%M%S)"
scripts/db.sh restore-check "$RUN/backup" --into "$SCRATCH" --keep
identity "$SCRATCH" | tee "$RUN/scratch.identity"
SCRATCH_URL="postgresql://$PGUSER:$PGPASSWORD@$PGHOST:$PGPORT/$SCRATCH"
MEDATLAS_DATABASE_URL="$SCRATCH_URL" make migrate 2>&1 | tail -1
MEDATLAS_DATABASE_URL="$SCRATCH_URL" make migrate 2>&1 | tail -1
MEDATLAS_DATABASE_URL="$SCRATCH_URL" make terminology 2>&1 | tail -2
MEDATLAS_DATABASE_URL="$SCRATCH_URL" make terminology 2>&1 | tail -2
post_checks "$SCRATCH"
ro_psql -d "$DB" -c "SELECT count(*) FROM _yoyo_migration"      # still 14: the rehearsal did not touch medatlas
```

**Expected, in this order:**

```
checking backup .local/backups/m7-0016-<timestamp>/backup (database medatlas)
versions: server 18.4; pg_dump/pg_restore/psql 18.4 (same major version, as required)
created the scratch database medatlas_scratch_m7_<timestamp> (oid <oid>)
pg_restore finished without error (that alone does not prove the restore; the checks follow)
ok: 28 tables, with the same row counts and content digests as the source had
ok: <n> schema items (names and types of the columns, constraints, indexes, triggers, and functions of schema public; not their definitions) are the same
RESULT: PASS. The scratch database medatlas_scratch_m7_<timestamp> (oid <oid>) was kept (--keep). Drop it yourself when done: dropdb ...
<oid> | medatlas_scratch_m7_<timestamp> | medatlas | f
applied 2 migration(s): 0015_verification, 0016_terminology
applied 0 migration(s): none pending
loaded: medatlas-sample 1 (local_sample), 47 concept(s)
loaded: ucum 2.2-s1 (external_subset), 52 concept(s)
already loaded: medatlas-sample 1 (local_sample), 47 concept(s)
already loaded: ucum 2.2-s1 (external_subset), 52 concept(s)
```

If the first lines say `RESULT: FAIL`, the tool leaves the scratch database it made in place and says which one it is (name and oid): **stop**,
look at it, and report; do not go on to step 4. `post_checks "$SCRATCH"` prints what section 6 lists as expected, and the last command prints
`14`. Only if **all** of this matches is the rehearsal a pass. Nothing in this section touches `medatlas`: `make migrate` and `make terminology`
read `MEDATLAS_DATABASE_URL` from the environment of that one command, which points at the scratch database. Keep the scratch database until
step 6 has passed on the real one; drop it afterwards (section 9).

## 4. Migrate `medatlas` (**writes**; the owner's go-ahead for this run is required)

**Target: `medatlas`. The first block only reads; the second WRITES.** First, nothing may have changed since the backup, and `make migrate` must
still be going to the database section 1 identified (it takes its target from the Makefile and `.env`, not from anything typed below):

```bash
test ! -e .env && echo "no .env file"
vars=$(env | cut -d= -f1 | grep '^MEDATLAS_' || true); [ -z "$vars" ] && echo "no MEDATLAS_* variable in this shell" || echo "STOP: set in this shell: $vars"
identity "$DB"                                        # the same oid as in section 1
ro_psql -d "$DB" -c "SELECT count(*) FROM _yoyo_migration"             # 14
digests "$DB" > "$RUN/digests-just-before.txt"; diff "$RUN/backup/digests.txt" "$RUN/digests-just-before.txt" && echo "unchanged since the backup"
ro_psql -d "$DB" -c "SELECT count(*) FROM pg_stat_activity WHERE datname = '$DB' AND pid <> pg_backend_pid()"      # 0
```

If the oid differs, the ledger is not 14, the digests differ (the database changed after the backup), anyone is connected, or either of the first two
lines does not print what it should: **stop**, and for a change in the data start again at section 2 so the backup is current. Otherwise:

```bash
make migrate        # prints: applied 2 migration(s): 0015_verification, 0016_terminology
make migrate        # prints: applied 0 migration(s): none pending
```

`make migrate` runs `python -m medatlas migrate` in `backend/` with the Makefile's default URL (section 1 showed it is the development database). It
applies **every** pending migration, each in its own transaction, under a database lock (ADR-0008); there is no option to stop at one. What they
do, from the M6 and M7 reports: 0015 adds `verification_decision`, replaces the rules that made `fact` and `fact_revision` immutable with the
verification rules, adds `fact.last_decision_number` and `fact_revision.created_by_user_id`, and makes `created_by_run_id` nullable; 0016 adds
`terminology_system`, `concept`, `concept_term`, `concept_mapping`, allows the `normalize` stage in `processing_run`, and gives
`verification_decision` a second target. Neither deletes a row or rewrites the original columns of one (the upgrade tests of both compare every
row), and the rehearsal shows the same row counts afterwards; 0015 does add columns to `fact` and `fact_revision`.

## 5. Load the terminology (**writes**; the owner's go-ahead is required, and so is a decision about the UCUM file)

**Target: `medatlas`. The first block only reads; the second WRITES.** The UCUM file carries a licence note that says its use and sharing are
not settled, and a loaded file cannot be edited. So before loading it the owner must have read that note (the Terminology page shows it; it
is also in `backend/fixtures/terminology/ucum-2.2-s1.json`) and `docs/reviews/M7-ucum-licence.md`, and decided to load `ucum 2.2-s1` as it is.
First, the files must be the ones this runbook was verified with:

```bash
( cd backend/fixtures/terminology && shasum -a 256 medatlas-sample-1.json ucum-2.2-s1.json )
shasum -a 256 backend/migrations/0015_verification.sql backend/migrations/0016_terminology.sql
```

```
2b6aa626933d26eea2b5833d0cf72a21bb2a7985117fdc5faf0f52e03e888f7f  medatlas-sample-1.json
29b60ba772494347160081e5debfb0cdcbe8703b01764e7aebcc1346988242ca  ucum-2.2-s1.json
3175cff39bbe920f1b0fe86112a86c2c6df4d0eeeb96a19bc642b954398736b2  backend/migrations/0015_verification.sql
95b38b7438ea45ed385293e37ad494c1ad894f3e3a9263a5bb9723ad31f5f20b  backend/migrations/0016_terminology.sql
```

These are the files as of the audit of 2026-10-21 (uncommitted at the time; the two migrations are the committed ones, `e831c3f` and `5a32642`).

If a hash differs, **stop**: the rehearsal of section 3 and the expected counts below belong to other files. Then, with the owner's go-ahead:

```bash
make terminology    # prints the two `loaded:` lines of section 3
make terminology    # prints the two `already loaded:` lines
```

It loads the two files of `backend/fixtures/terminology/` and is safe to repeat. A file whose content differs under a loaded version is
refused with an error and a non-zero exit.

**If the owner has not decided about the UCUM file**, the migration (step 4) can still be done and only the sample loaded; the UCUM file is
then loaded later by the same command. Units are then not matched (they come only from the UCUM file), and the checks of section 6 expect
the sample alone, not the two systems: one system (`medatlas-sample | 1 | local_sample | 47`); the concepts by domain are `condition | 21`, `observation | 17`,
`substance | 9` (no `unit`); the terms are `code | 47`, `display | 47`, `synonym | 43`; and `0 | 0` for mappings and decisions. Verified on a scratch database:

```bash
DEV_URL="postgresql://$PGUSER:$PGPASSWORD@$PGHOST:$PGPORT/$DB"
( cd backend && MEDATLAS_DATABASE_URL="$DEV_URL" uv run python -m medatlas terminology load --file fixtures/terminology/medatlas-sample-1.json )
# prints: loaded: medatlas-sample 1 (local_sample), 47 concept(s)
```

## 6. Checks (read-only)

**Target: `medatlas`, read-only.** `post_checks` is defined in section 0.

```bash
post_checks "$DB"
```

**Expected (the same on the rehearsed scratch copy):**

```
16
ledger = the files on disk
33
the 26 other tables: same row counts
medatlas-sample | 1 | local_sample | 47
ucum | 2.2-s1 | external_subset | 52
condition | 21
observation | 17
substance | 9
unit | 52
code | 99
display | 99
synonym | 104
0 | 0
```

That is: 16 ledger rows equal to the 16 files; 33 tables (the 28, plus `concept`, `concept_mapping`, `concept_term`, `terminology_system`,
`verification_decision`); every table that existed before has the same number of rows, except the two yoyo ledger tables (14 to 16 rows each);
two systems; 99 concepts (47 + 52); 302 terms (99 codes, 99 display texts, 104 synonyms); no mapping and no decision yet.

Then start the API (`make api`, in another terminal) and check it:

```bash
curl -s http://127.0.0.1:8000/api/v1/health         # expect HTTP 200 and "status":"ok", with the check "migrations" ok
```

On a scratch database the same endpoint answered **503** with `migrations: failed` before the migration and **200** `ok` after it. (This is the
"schema out of date" state the System status page shows until the migration is applied.) Stop the API afterwards if nothing else needs it.

## 7. Recovery (only with the owner's say-so; nothing here drops a database)

- **`make migrate` stops with an error.** Read the error; do not retry blindly. Each migration is its own transaction, so the ledger (section 1's
  query) shows how far it got: 14 rows means neither applied, 15 means 0015 applied. Migrations are forward-only (ADR-0008): never edit
  `0015` or `0016`; a mistake in a migration is fixed by a new one. `make migrate` is safe to run again and resumes at the first pending
  migration. If it reports a held lock, stop and ask: do not delete from `yoyo_lock`.
- **`make terminology` is refused.** Nothing was changed by the refused file. Read the message (a changed file under a loaded version, or a
  contradictory file) and stop.
- **Going back to the backup.** Stop everything that uses the database. Restore the dump into a **new** database and prove it equals the backup,
  then swap by rename. Verified on a scratch database:

```bash
RESTORED="medatlas_scratch_restored_$(date +%Y%m%d_%H%M%S)"
scripts/db.sh restore-check "$RUN/backup" --into "$RESTORED" --keep       # creates and proves the copy: PASS, or stop
# only after the owner agrees, with nobody connected to either database (no tool does the rename):
FAILED="medatlas_failed_$(date +%Y%m%d_%H%M%S)"
psql -X --no-password -d postgres -c "ALTER DATABASE \"$DB\" RENAME TO \"$FAILED\"" -c "ALTER DATABASE \"$RESTORED\" RENAME TO \"$DB\""
ro_psql -d "$DB" -c "SELECT count(*) FROM _yoyo_migration"            # 14 again
```

  The failed database is **kept** under its new name until the owner decides what to do with it. The storage archive needs restoring only if
  `.local/storage` changed (a migration does not change it): `tar -xzf "$RUN/storage.tgz" -C .local` after the owner has looked at the difference.

## 8. Stop conditions (stop, change nothing more, report what you saw)

| Area | Stop if |
|---|---|
| Repository | the tree is dirty in `backend/migrations` or `backend/fixtures/terminology`; HEAD does not contain migrations 0001 to 0016; `0016_terminology.sql` has a commit after `e831c3f` (it would need a new rehearsal) |
| Identity | `.env` exists or a `MEDATLAS_*` variable is set (the target may not be what the Makefile shows); the server is not PostgreSQL 18 on port 54329; its data directory is not `<this repository>/.local/postgres/data`; `medatlas` is missing, not owned by `medatlas`, or a template; its oid changed between section 1 and step 4; the client tools are not 18.x |
| Activity | any other connection to `medatlas` |
| Ledger | the table `_yoyo_migration` is missing; it does not list exactly `0001` to `0014` in order; it lists a migration the repository does not have; it has 15 or 16 rows already (someone migrated: find out who and when before anything else) |
| Backup | `scripts/db.sh backup` exits non-zero, says `INCOMPLETE`, or prints an oid, a table count, or versions that differ from what section 1 found (the tool itself stops on a checksum, a table-of-contents count, a change while it ran, or a storage count that does not match) |
| Restore | `restore-check` does not print `RESULT: PASS`; the rehearsal's output differs from section 3's expected text in any line; `post_checks` fails on the scratch copy; the scratch database it kept is not the one it named |
| Data | before step 4 the digests differ from the backup's (the data changed: back up again); after step 5 any line of section 6 differs from the expected text; a table that existed before has a different row count |
| Terminology | `make terminology` exits non-zero; a count differs (47, 52, 21, 17, 9, 52, 99, 99, 104); a file hash of section 5 differs (the files were changed after this runbook was verified; verify again); the owner has not decided to load the UCUM file as it is |
| Target | `.env` exists or a `MEDATLAS_*` variable is set at step 4 or 5, or the rehearsal of section 3 left `medatlas` anywhere but 14 ledger rows |
| Authorization | the owner has not approved this run's steps 4 and 5 |

## 9. Afterwards

- Drop the rehearsal scratch database (kept by `--keep`) only after its identity matches what section 3 recorded (`$RUN/scratch.identity`, and the oid
  `restore-check` printed): check with `identity "$SCRATCH"`, compare oid, owner, and `f` by eye with that file, and then
  `dropdb --no-password "$SCRATCH"` (a command no tool here runs for you, for a database that was kept). Never run `dropdb`,
  `DROP DATABASE`, or `make db-reset` on `medatlas`.
- Keep the whole `$RUN` directory (it is git-ignored) and write down: the date and time, the commit (`git rev-parse HEAD`), the oid, the
  ledger before and after, the outputs of sections 3 to 6, and who authorized steps 4 and 5. The M7 report (`docs/milestones/M7.md`) says the
  development database was not migrated; update it, and the roadmap, when this is done. **Superseded 2026-11-04:** the milestone reports are historical records and were left as written; the
  roadmap has a dated note (section 8) and a change-log row, and section 12 is the record of the run.
- At the backup of 2026-10-20 the development database held documents but no facts (not known for now). After step 6, to see the M7 screens
  on them the documents must be parsed, extracted, and then matched (the Playbook describes how); that is not part of this runbook.

## 10. What this runbook does not cover

Production or any other database; the system PostgreSQL on port 5432; the `seed` command; starting the worker; loading any terminology other
than the two files in the repository; and any change to a migration. The backup of 2026-10-20 was made by a script that lived in an earlier
session's scratch directory and is not in the repository; this runbook uses the repository's `scripts/db.sh backup` and `restore-check` (section 11),
the PostgreSQL client tools for the read-only checks, and the repository's own `make migrate` and `make terminology`.

**Approval gates.** Nothing in sections 0 to 3 changes `medatlas`, and they may be done to prepare. **Section 4 (`make migrate`) and section 5
(`make terminology`) each need the owner's explicit go-ahead for that run**, given after the section 3 rehearsal passed and the section 5 decisions
about the UCUM file were made; an earlier approval of this document, of the ADR, or of a rehearsal is not one. The tools in section 11 do not remove
those gates: they cannot migrate, load, restore over, or rename any database.

## 11. The backup and restore-check tools: what they do, what they refuse, and what is not verified

`scripts/db.sh backup` and `scripts/db.sh restore-check` are two subcommands of `scripts/db-backup.sh` (a standalone script, because a backup needs only the
PostgreSQL **client** tools and `db.sh` looks for the **server** binaries). `db.sh` hands them over, with the caller's environment unchanged, before it looks for
server binaries or sets a password of its own. Their tests are `backend/tests/db/test_db_backup_script.py`. They take their connection settings from
`MEDATLAS_DB_PORT`, `MEDATLAS_DB_USER`, and `MEDATLAS_DB_HOST`; the password from `MEDATLAS_DB_PASSWORD`, else the `PGPASSWORD` the caller exported, else a
development-only default (in that order, whether the tool is started through `db.sh` or directly); `MEDATLAS_PG_BIN` (the directory of the client tools, used
alone when set) and `MEDATLAS_BACKUP_ROOT` (the backup root; default `.local/backups`). It reads the password once, keeps it in a shell variable, and gives it only to
`psql`, `pg_dump`, and `pg_restore` when they connect; **every other `PG*` variable the caller exported is dropped** (the `PGHOST`, `PGPORT`, and `PGUSER` of section 0 are
not used by the tool, which connects to `MEDATLAS_DB_HOST`:`MEDATLAS_DB_PORT` as `MEDATLAS_DB_USER`, by default `127.0.0.1:54329` as `medatlas`, the values section 0 sets; `PGHOSTADDR` or
`PGSERVICE` could otherwise send a connection somewhere else). What it writes (the dump, the digests, the archive, temporary files) is readable by the user alone (`umask 077`). **Before the later review of 2026-10-21, `db.sh` set `PGPASSWORD` itself before handing over, so a
password typed into `PGPASSWORD`, as section 0 does, was ignored by `scripts/db.sh backup`, and `db.sh` required server binaries even for `backup`.**

**`scripts/db.sh backup --database NAME --out DIR (--storage-dir DIR | --no-storage)`**

| It does | It refuses, or stops |
|---|---|
| Opens only read-only sessions on the source (`default_transaction_read_only=on`, also in `pg_dump`'s environment); writes nothing to any database | A database name that is not plain (`^[a-z][a-z0-9_]{0,62}$`), and `postgres`, `template0`, `template1` |
| Writes `database.dump` (PostgreSQL custom format), `digests.txt` (per-table row counts and content digests), `schema.txt` (columns, constraints, indexes, triggers, functions), `backup.info` (database, oid, owner, versions, table count, whether storage is included), `storage.tgz` if asked, and `MANIFEST.sha256`; then makes them read-only | An `--out` that exists (file, directory, or link), has a `.` or `..` component, has an unusual last component, whose parent does not exist, or that is not inside the backup root; nothing is overwritten, and nothing is created when it refuses |
| Checks that the dump's table of contents lists data for every public table, that digests and schema taken before and after the dump are identical (the source did not change while it ran), and that the storage directory did not change while it was archived | A source that changed while it ran: the directory stays, marked `INCOMPLETE` and without a manifest, and the tool says so. Neither `--storage-dir` nor `--no-storage`, or both: the choice is made explicitly. A storage directory that is a link, is missing, or contains the backup directory (the archive would include itself) |
| Reports the server and client versions and the oid and owner of the source | Client tools (`pg_dump`, `pg_restore`, `psql`) whose major version is not the server's; no tools found; no connection; a wrong password (the message names the host, port, and user, never the password); `set -x` (the script refuses to run under xtrace) |

What a backup contains: **the one database**, and, only with `--storage-dir`, the original files in that directory (ADR-0012 keeps document files outside the
database, content-addressed; a database without them has references to files it cannot read). It does not contain roles, other databases, the
cluster's configuration, `.env`, or the application's logs. `digests.txt` reads every row of every public table twice, which is fine for this
development database and not for a large one.

**`scripts/db.sh restore-check BACKUP_DIR --into medatlas_scratch_SUFFIX [--keep]`**

| It does | It refuses, or stops |
|---|---|
| Verifies every checksum of the backup before it connects to anything | A directory that is missing, has no manifest, is marked `INCOMPLETE`, lacks a required file in its manifest, lists a file that is not a plain file, or whose checksums do not verify |
| Creates the destination itself, from `template0`, and reads back its oid, owner, and template flag | A destination that does not match `^medatlas_scratch_[a-z0-9_]{1,40}$`, none given, one that **already exists**, or the source of the backup. There is no default, no `--force`, no overwrite, no rename |
| Restores with `--exit-on-error --single-transaction`, then compares the restored row counts and digests, and the schema items, with those recorded in the backup | A backup made on another major version of PostgreSQL; client tools of another major version |
| On **PASS**, drops the database it made, but only after reading its identity again: same name pattern, same oid as when it was created, same owner, not a template | On **FAIL**, or if the identity changed, it drops nothing, leaves the database, and prints its name and oid; with `--keep` it leaves it on PASS too |

It never restores over the source and never touches an existing database, and it has no rollback: the rename in section 7 is a manual step that
no tool performs. A restore that "finished without error" is not taken as proof; the comparison is.

**What the comparison covers, and what it does not.** *Data:* for each table of schema `public`, the row count and an md5 of all its rows, taken
before and after the dump and again after the restore. *Schema, of schema `public` only:* each column's table, position, name, type, and nullability
(not its default); each constraint's table, name, and type (not its definition); each index's table and name (not its definition); each
non-internal trigger's table and name; each function's name and argument types (not its body). **Not compared:** sequence values, the definitions of
constraints, indexes, views, and functions, types, extensions, other schemas, privileges, comments, roles, and large objects. The storage archive is not
restored by `restore-check`: when it is made, its number of files is compared with the directory's before and after, and the content of those files is
not compared. A PASS therefore means that the rows and the named schema items match, and nothing more.

**Three residual risks, stated.** (1) After the last identity check and before the `DROP DATABASE` that follows it, another session could replace the
scratch database; the statement names the database and not its oid, the window is a few milliseconds, and nothing here closes it (the tool creates
and drops only its own `medatlas_scratch_...` database, so what could be lost is another scratch database of that name). (1b) Likewise between the creation of the
scratch database and the read of its oid: a replacement in that window would be taken for the one this run made. (2) Of what `pg_restore` says,
the tool prints only the start of its first `pg_restore: error:` line, cut before the server's `ERROR:` text, plus the exit status: the server's message,
`DETAIL`, `CONTEXT`, and `Command was:` lines can quote rows, and are withheld (the output of `pg_dump` and `psql` is passed through unfiltered;
that was reviewed by reading and not exhaustively). To read the full message, run `pg_restore` yourself on the kept scratch database.

**Verified, and when.** *Reported, from the earlier session of 2026-10-21 (not re-run in the later review):* the 63 tests that the file then had passed on a machine
with PostgreSQL 18 client tools for its PostgreSQL 18 server; twenty deliberate breakages of the script, one for each safeguard in the tables
above, were each caught by a test; and the runbook's own blocks (sections 0 to 7) were run, through this tool, against scratch databases. *Executed in the later review,
after the changes described at the top and in this section:* the 54 tests that need no database (45 that existed, plus 9 added: the password
and tool path through `db.sh`, the order of the hand-over in `db.sh`, `pg_restore` failures that must print no row contents, the `PG*` variables and the password each command
is given, and the privacy of what the tool writes) were run, with the 18 real-run tests deselected, and **54 passed**, with `MEDATLAS_TEST_ADMIN_URL` pointed at a port where
nothing listens and no database created, read, or changed. Eight deliberate breakages of the new behaviour (the first two checked in the earlier review of that day, the other six in the later one: the old order in `db.sh`; the old raw printing of `pg_restore`'s
output; the password exported to every command; the caller's other `PG*` variables kept; no `umask`; `pg_dump` or `pg_restore` not handed the password; a storage directory that holds the backup accepted) were each caught by
the new tests. *Executed on 2026-10-22 (local time), in a later run authorized for scratch databases only, on macOS with bash 3.2.57, PostgreSQL 18.4 client tools and server (the
project-local cluster, 127.0.0.1:54329, data directory `.local/postgres/data`; `medatlas` was never connected to, and its oid, owner, and template flag were read from the catalog before and
after and were identical):* **all 72 tests of the file passed, none skipped** (20 s), and they left the list of databases as it was. A manual smoke test through `scripts/db.sh`, on a scratch database with
invented rows, two tables, a foreign key, an index, and two invented storage files: `backup` (exit 0, manifest verified with `shasum -c`, files `-r--------` in a `drwx------`
directory, the table of contents lists data for both tables); `restore-check --keep` (PASS; the oid in the message matched the catalog; rows and the column and index lines of `schema.txt` matched an
independent query); `restore-check` without `--keep` (PASS; the tool dropped what it made after the identity check); refusals with nothing changed (an existing destination, exit 1; `--into medatlas`, exit 2; the
backup's own source, exit 1; a backup whose `digests.txt` had one more byte, exit 1, nothing created); a restore that disagrees with a record whose manifest was rewritten to match it (FAIL, exit 1, the scratch
database left in place, named, with an oid that matched the catalog); and, against the real server, that a `PGPASSWORD` set by the caller reaches the tool through `db.sh`, that `MEDATLAS_DB_PASSWORD` wins over it, and that
`PGHOSTADDR`, `PGHOST`, `PGPORT`, `PGSERVICE`, and `PGSSLMODE` set to other values are ignored. No `postgresql://` URL, no `PGPASSWORD` assignment, and none of the deliberately wrong passwords appeared in any output.
**The development default password is the same string as the role name `medatlas`, so on this machine "the real password did not appear" could not be told apart from "the role name appeared":** what was checked is the
patterns above and the wrong-password sentinels, not the default itself. The corrected line of section 4 (`... && echo "unchanged since the backup"`) ran and printed that text.
**This does not prove more than what the tool compares:** the schema comparison is of names and types
only, the storage check is of file counts (the content of the files is not compared), and a matching checksum shows that a file was not changed since the manifest was written, not who wrote it. Every refusal that comes before a connection is tested with the tool pointed at a closed
port, so reaching the database would fail the test. In the offline refusal tests the names `medatlas`, `postgres`, and `medatlas_test_abc123` are given
to the tool, which must refuse before it connects; no test that has a database behind it names them.

**Not verified, and why it matters.**

- **Only macOS bash 3.2.57 and PostgreSQL 18.4 client and server were used.** No Linux, no newer bash (none installed here), no `shellcheck`. ADR-0011
  already says `db.sh` is tested only on macOS. **A pass on this machine is not evidence that the tool or its tests work in CI.**
- **Client tools and CI: the behaviour, and a deferred decision.** The tool refuses client tools whose major version is not the server's, because a
  `pg_dump` older than its server refuses it. The real-run tests need the same: `psql`, `pg_dump`, and `pg_restore` of the test server's major
  version (18 for the `postgres:18` service in CI). Where they are not found, or are of another version, those 18 tests are **skipped, not
  passed**, and the skip reason says what is needed (the server's major version), what was found (each directory and the versions in it), and what to do
  (install the client tools of the server's version, or set `MEDATLAS_PG_BIN`), and that CI does not install them. The other 54 tests need only
  bash and sh. *Reported earlier, for the 63-test file and not re-run in the later review:* with the tools hidden, or replaced by stubs that report version 16, a
  local run gave **45 passed and 18 skipped** (pytest's `-ra` summary, which `pyproject.toml` already turns on, lists each skip with its reason). For the 72-test
  file the same configuration would be expected to give 54 passed and 18 skipped; **that was not run**, because deciding to skip needs the test server's major
  version, which needs a connection.
- **What CI is expected to do, not observed.** The CI job runs on `ubuntu-latest`, whose official image list for the run of 2026-10-21 (image version
  `20261012.334.1`, `ubuntu-24.04`) names **PostgreSQL 16.15** and says its service is disabled; CI installs no client tools. So as configured the 18
  real-run tests are expected to be skipped there. **That was not observed in CI** (nothing was pushed); it is read from the image list and from
  how the tests choose their tools.
- **The CI decision is deferred.** On 2026-10-21 the owner decided that PostgreSQL client 18 is **not** to be installed in CI in this task. Whether to
  add a CI step that installs it (a change to CI and a new package source) is a separate, later decision; nothing was added, and `.github/workflows/ci.yml`
  is unchanged. Until then the real-run behaviour is verified only on machines that have the right client tools.
- The tool has not been run against `medatlas`, by instruction. **Superseded on 2026-11-04:** `scripts/db.sh backup` was run against `medatlas` (read-only sessions) and `restore-check` on the
  backup it made, in the run of section 12. What is said above about what the tools compare and do not compare still applies to that run.

## 12. Execution record: migrations 0015 to 0020, the seed, and the worker (2026-11-04)

**Written 2026-11-04, after the run, from the files the run left in `.local/backups/m12-0020-20261104-002712/` (git-ignored, so not in the repository) and from the output of its commands. It
records what was done and what was seen. It is not a procedure, not a backup policy, and not a go-ahead for any other operation.** The machine's local time is UTC+7: the run began at 00:27 local on
2026-11-04, which is 17:27 UTC on 2026-11-03, and the tools print UTC (the backup's `created_utc` is `2026-11-03T17:27:41Z`). A date without a time is the local date.

**Authorization and scope.** The owner's written task for this run ("Apply Dev DB Migrations, Seed, and Start Worker") authorized `make migrate` (migration 0020 included), `make seed`, and the worker,
on `medatlas` at `127.0.0.1:54329` only, after a backup and a restore rehearsal on a separate scratch database, and said to stop if any safety gate failed. No gate failed. It authorized no terminology
load, and none was run. The run changed no code, test, or document, and staged and committed nothing (the tree was clean at the gate).

### 12.1 The target (read-only checks, before anything was changed)

| Check | What was seen |
|---|---|
| Database | `medatlas`, oid `16384`, owner `medatlas`, not a template (`16384 \| medatlas \| medatlas \| f`) |
| Server | PostgreSQL 18.4 at `127.0.0.1:54329`; `pg_dump`, `pg_restore`, and `psql` 18.4 |
| Which database this is | The repository's local development database, not a template. The server reported its data directory as `/Users/bank/healthproj/.local/postgres/data`; that path and this repository's `.local/postgres/data` have the same device and inode (`16777231:15930799`). They differ only in the letter case of `HealthProj` (the file system is APFS). |
| Environment | no `.env` file, no `MEDATLAS_*` variable in the shell, so `make` used the Makefile's default database |
| Ledger | 14 rows, equal to the first 14 migration files (`0001_baseline` to `0014_fact_observation_medication_temporal`) |
| Size and tables | 10,335,935 bytes; 28 tables |
| Other connections | 0 |

### 12.2 Backup and restore rehearsal

- **Backup.** `scripts/db.sh backup --database medatlas --storage-dir .local/storage --out .local/backups/m12-0020-20261104-002712/backup` finished and printed the lines section 2 expects (oid 16384, owner
  `medatlas`, server and tools 18.4, data for all 28 tables). The directory holds five files, `database.dump`, `backup.info`, `digests.txt`, `schema.txt`, and `storage.tgz`, and `MANIFEST.sha256`. **The number 11 is
  the number of files inside `storage.tgz`** (the files of `.local/storage`; counted again when this record was written), not the number of files of the backup. The tool verified the checksums after writing, and
  `shasum -a 256 -c MANIFEST.sha256` was run again when this record was written: all five files `OK`.
- **The database did not change between the backup and the migration**: the row counts and content digests taken just before the migration were identical to the backup's `digests.txt`.
- **Restore rehearsal.** `scripts/db.sh restore-check ... --keep` restored the backup into a new scratch database, `medatlas_scratch_m12_20261104_002749` (oid `2766371`, owner `medatlas`, not a template) and printed
  `RESULT: PASS`: 28 tables with the same row counts and content digests, and 721 schema items (names and types of the columns, constraints, indexes, triggers, and functions of schema `public`) the same.
- **Migration rehearsal on that copy** (`make migrate` with `MEDATLAS_DATABASE_URL` set to the scratch database on that one command): `applied 6 migration(s): 0015_verification, 0016_terminology,
  0017_procedure_event, 0018_synthetic_generator, 0019_text_chunk, 0020_embedding`, then `applied 0 migration(s): none pending`; the ledger had 20 rows equal to the 20 files on disk; 37 tables; the new
  tables empty; the row counts of the old tables as in the backup.
- **Seed rehearsal on that copy**, with a throwaway storage directory: `fixture set 'hand-authored-fixtures-v1' is already loaded; nothing changed` twice; the throwaway storage received no file; the copy still
  had 16 subjects and 21 documents.

This is one backup, taken before this run and tested by one restore on this machine. **It is not a backup policy** (nothing here schedules or keeps backups) **and it guarantees recovery of no more than the
comparison of section 11 covers** (rows and the named schema items; the content of the storage files is not compared).

### 12.3 The migrations on `medatlas`

- **Gate immediately before** (read-only): the same oid and identity as in 12.1, ledger 14, digests identical to the backup's, 0 other connections, working tree clean.
- **`make migrate`**, 17:28:53 to 17:28:54 UTC: `applied 6 migration(s): 0015_verification, 0016_terminology, 0017_procedure_event, 0018_synthetic_generator, 0019_text_chunk, 0020_embedding`. The second run:
  `applied 0 migration(s): none pending`.
- **After:** the ledger has **20** rows, equal to the 20 files on disk. There are **37** tables, the 28 that existed and nine new ones: `concept`, `concept_mapping`, `concept_term`, `terminology_system`,
  `verification_decision`, `fact_event`, `fact_procedure`, `text_chunk`, and `embedding`. All nine were empty immediately after the migration.
- **The 28 tables that existed have the same row counts as before**, except the two migration ledgers (`_yoyo_log` and `_yoyo_migration`, 14 to 20 rows each). Only row counts were compared after the migration
  (migrations 0015 and 0018 add columns to existing tables, so a content digest of those tables would differ by design).
- **The schema equals the rehearsed copy's**: column names, types, and nullability, constraint names, and index names were identical (names, not definitions). Migration 0020's objects were present: the stage
  check of `processing_run` allows `embed`, and `embedding.vector` is `NOT NULL` with its five checks (as long as its dimension, no null element, finite, not all zero, one-dimensional).
- **`make integrity` exited 0** ("every check ran and found nothing"; it examined 30 recorded AI calls and no fact, and lists `concept_mappings`, `stored_bytes`, and `segment_text` as not covered). It was run
  after the migration and before the check of 12.5, and not run again after it.

### 12.4 The seed

- `make seed` printed `fixture set 'hand-authored-fixtures-v1' is already loaded; nothing changed`. Before and after: 16 subjects, 21 documents, 1 synthetic batch, 11 files in storage. **No seed data and no
  storage file was added.** The batch is `hand-authored-fixtures-v1`, source `hand_authored`, purpose `research` (the value migration 0018 gives it).
- **Caveat: the seed is not one atomic transaction.** `load_fixture_set` (`backend/src/medatlas/synthetic/service/fixture_service.py`) commits the batch row in a transaction of its own and then creates each
  subject and each document through services that open a transaction of their own, and it answers `already loaded` whenever the batch row exists. A load that failed partway therefore leaves the batch row, and a rerun would print the same line
  and finish nothing. **`already loaded` means that the batch row exists. This run did not count how many of the set's 3 subjects and 6 documents are in the database, and the line is not evidence that all of them are.**
  Nor does this say anything about recovery from a partial failure.

### 12.5 The worker, and one document taken through search

- **The worker.** `make worker` was started, and the log shows `worker started` at 2026-11-03 17:29:37 UTC for the stages `chunk`, `embed`, `extract`, `normalize`, and `parse`. It was still running (pid 18394) when
  this record was first written (checked with `ps`); what happened to it afterwards is in 12.7, item 6.
- **The document.** One synthetic document of the seed batch: `2f7d0520-5ed3-4cba-bf45-8e259a9e2f8b`, version `b04d82f4-d7da-4aed-b679-fcec06a8e089` (909 bytes), assigned to the subject
  `4fb75877-9b38-4b30-b59f-9d6f8bc3ebfa`.
- **Parse: not run again.** `POST .../parse` returned **HTTP 200** with the *existing* parse run `0f91632a-7ad3-49c3-824a-87b7d040fd19` (component `markdown` 1, succeeded, queued 2026-10-12 19:05:25 UTC). The
  backup taken before the migration already held one `processing_run` and 13 `segment` rows, and the worker's log of this run shows no parse. The 13 segments are from that earlier parse.
- **Chunk.** `POST .../chunk` returned HTTP 202 (run `3e313bad-8faa-427c-82d9-e5f4cd405c02`); the worker logged `chunking completed` (13 segments, 13 chunks) and `run succeeded`. 13 `text_chunk` rows.
- **Embed.** `POST .../embed` returned HTTP 202 (run `e43554d2-9f5a-4fb1-b3b3-405943aad179`); the worker logged `run succeeded`. **13 embeddings**, dimension **256** (minimum and maximum both 256), embedder
  `fake-embedding` / `fake-char-pattern@1`. **No `ai_invocation` row belongs to any embed run** (count 0), as designed: an embedding is not a model's answer to a prompt, so the stage records the run and the
  rows as its provenance and no `ai_invocation` (`docs/milestones/M12.md`).
- **Search**, `GET /api/v1/subjects/4fb75877-9b38-4b30-b59f-9d6f8bc3ebfa/search?q=asthma.&mode=<mode>`, one query (a word taken from the document's own text, with its trailing full stop), once per mode:

  | Mode | HTTP | Passages returned | Coverage | `test_only` |
  |---|---|---|---|---|
  | `keyword` | 200 | 2 | not reported | not reported |
  | `semantic` | 200 | 13 | 13 embedded, 0 not embedded | `true` |
  | `hybrid` | 200 | 13 | 13 embedded, 0 not embedded (13/13) | `true` |

**These are synthetic, test-only checks and nothing more.** They show that the worker runs the `chunk` and `embed` stages and that the three search modes answer on one invented document of one subject, with one
query. The embedder compares patterns of characters and does not understand words, languages, or medicine; semantic and hybrid returned all 13 passages, so the counts say nothing about relevance. **They are not
evidence of the quality of search, of any real embedding model (none was used), or of readiness for production or for any use beyond local development.** Extraction and term matching were not run, and the
database holds no fact.

### 12.6 The API and the web app

Both were started for the checks with `make api` and `make web`. `GET /api/v1/health` returned **HTTP 200** with `"status": "ok"` and the checks `database` and `migrations` both `ok`, so `schema_out_of_date` is no
longer reported. The web server at `127.0.0.1:5173` returned HTTP 200 for `/`, and `/api/v1/health` through its `/api` proxy returned HTTP 200. At the owner's request the API and the web server were stopped
afterwards (ports 8000 and 5173 no longer answered).

### 12.7 What was left, and what this record does not change

1. **One synthetic document (`2f7d0520…`) now has chunks and embeddings in the development database.** Its chunk and embedding rows are immutable by design (triggers; not proof against a superuser), and the
   document cannot be reassigned to another subject (`409 document_has_chunks`, `409 document_has_embeddings`; ADR-0024, ADR-0025 D12). **Do not try to change its subject or to delete or edit those rows.**
2. **The scratch database `medatlas_scratch_m12_20261104_002749` (oid `2766371`, owner `medatlas`, not a template, as recorded in `scratch.identity`) was kept (`--keep`) and has not been dropped.** Dropping it needs a
   separate, explicit instruction, and, as section 9 says, a check that its identity matches that record first.
3. **`make terminology` was not run.** The terminology tables (`terminology_system`, `concept`, `concept_term`, `concept_mapping`) are empty. Loading needs the owner's explicit approval and the owner's decision about
   the UCUM file (section 5; `docs/reviews/M7-ucum-licence.md`).
4. **The Git tree was not changed by the database operations**, and they changed no code, test, or document.
5. **Documents written before this run still say that the development database is at `0014` or that migration 0020 is not applied to it**: the milestone reports (`docs/milestones/M7.md` to `M12.md`), the ADRs and
   their index, the dated reviews (`docs/reviews/`), and the older entries and change-log rows of `docs/ROADMAP.md`. They describe the state on their dates and were left as written; this section is the later
   record. Where a current-state sentence said the same, or described the project's state out of date, it was corrected or given a dated note on 2026-11-04: `README.md` (its status line, its description of search, its
   list of migrations, and the sentence about this runbook), `docs/ROADMAP.md` (a status sentence, the hold record and a note in section 8, and two change-log rows), and `docs/PLAYBOOK.md` (a bullet in *Current limitations*). **This record reopens no milestone and changes no milestone status** (M12 stays closed, M13 has not started).
6. **The state of the services, as facts of 2026-11-04.** When this section was first written, the worker (pid 18394) and the project-local PostgreSQL cluster (port 54329) were running (checked with `ps` and
   the cluster's `postmaster.pid`; no database connection was made to write it). The API and the web server had been stopped at the owner's request. **The worker was later stopped by the system's memory
   management (the machine was critically low on memory); that was not a failure of the worker, and it has not been restarted.** The development hold recorded in `docs/ROADMAP.md`, section 8, stops the cluster
   last, with `make db-stop`, after this text is committed; whether the cluster is running at any moment is shown by `make db-status`, not by this sentence. Nothing restarts by itself: each service is
   started on purpose (`make db-start`, `make worker`, `make api`, `make web`).
