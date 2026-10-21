"""`scripts/db-backup.sh`: backing up a database and checking that a backup restores.

Two kinds of test. The first kind needs only bash and sh, and no database: every refusal that
happens before the tool connects to anything (a bad name, a path that exists, a backup that was
changed) is tested with the tool pointed at a port where nothing listens, so a test that reached the
database would fail with a connection error instead of the refusal it expects; and the tests that
need the tool to get further (the password it is handed, what it prints when `pg_restore` fails) use
stand-ins for `psql`, `pg_dump`, and `pg_restore` that answer like PostgreSQL 18.4 and open no
connection. The second kind runs the real thing, with a real `pg_dump` and `pg_restore`, and needs
the client tools of the test server's major version. Where those are not installed these tests are
skipped, and the reason says what was found and what is needed. CI does not install them (the owner
deferred that decision on 2026-10-21), so there they are expected to be skipped (not observed), and
a skipped test has not passed.

The real runs create and drop only databases named `medatlas_scratch_...` that they made
themselves. They connect to `postgres` only as the maintenance database, to run `CREATE DATABASE`
and `DROP DATABASE` for those, and never read or write `medatlas` or a `medatlas_test_*` database.
Names such as `medatlas`, `postgres`, and `medatlas_test_abc123` are given to the tool as a database
to back up or a destination to restore into only in the offline refusal tests, which pass only if
the tool refuses before it connects; no test that has a database behind it names them.
"""

import glob
import hashlib
import os
import re
import shutil
import stat
import subprocess
import tarfile
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import psycopg
import pytest
from psycopg import sql

from tests.conftest import ADMIN_URL, _with_database

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "db-backup.sh"
DB_SH = REPO / "scripts" / "db.sh"
PARTS = urlsplit(ADMIN_URL)
BASH = shutil.which("bash") or "/bin/bash"
NOTHING_LISTENS = "9"  # the discard port: a tool that tries to connect there fails at once


# --- running the tool ----------------------------------------------------------------------------
def tool_env(
    backups: Path,
    *,
    tools: Path | None = None,
    port: str | None = None,
    password: str | None = None,
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    """A clean environment for the tool: nothing from the developer's shell leaks in."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PG", "MEDATLAS_"))}
    env.update(
        MEDATLAS_DB_HOST=PARTS.hostname or "127.0.0.1",
        MEDATLAS_DB_PORT=port or str(PARTS.port),
        MEDATLAS_DB_USER=PARTS.username or "medatlas",
        MEDATLAS_DB_PASSWORD=password if password is not None else (PARTS.password or ""),
        MEDATLAS_BACKUP_ROOT=str(backups),
    )
    if tools is not None:
        env["MEDATLAS_PG_BIN"] = str(tools)
    env.update(extra or {})
    return env


def run_tool(
    env: dict[str, str], *args: str, script: Path = SCRIPT
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603  (a fixed script, with arguments written in the test)
        [BASH, str(script), *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def said(result: subprocess.CompletedProcess[str]) -> str:
    return result.stdout + result.stderr


# --- the PostgreSQL client tools the real runs need ----------------------------------------------
def _major(binary: Path) -> int | None:
    try:
        out = subprocess.run(  # noqa: S603  (a PostgreSQL client binary, asked its version)
            [str(binary), "--version"], capture_output=True, text=True, timeout=30, check=True
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    digits = out.rsplit(")", 1)[-1].strip().split(".")[0]
    return int(digits) if digits.isdigit() else None


def _candidate_dirs() -> list[Path]:
    dirs = [Path(os.environ["MEDATLAS_PG_BIN"])] if os.environ.get("MEDATLAS_PG_BIN") else []
    found = shutil.which("psql")
    if found:
        dirs.append(Path(found).parent)
    for pattern in (
        "/opt/homebrew/opt/postgresql@*/bin",
        "/usr/local/opt/postgresql@*/bin",
        "/Library/PostgreSQL/*/bin",
        "/usr/lib/postgresql/*/bin",
    ):
        dirs.extend(Path(p) for p in sorted(glob.glob(pattern)))
    return dirs


@pytest.fixture(scope="module")
def server_major() -> int:
    with psycopg.connect(ADMIN_URL) as admin:
        row = admin.execute("SHOW server_version_num").fetchone()
    assert row is not None
    return int(row[0]) // 10000


TOOLS = ("psql", "pg_dump", "pg_restore")


@pytest.fixture(scope="module")
def _tools_survey(server_major: int) -> tuple[Path | None, list[str]]:
    """The directory whose client tools are of the server's major version, and what was found."""
    found: list[str] = []
    for directory in _candidate_dirs():
        majors = {n: _major(directory / n) for n in TOOLS if (directory / n).exists()}
        if majors:
            found.append(f"{directory}: " + ", ".join(f"{n} {m}" for n, m in majors.items()))
        if all(majors.get(n) == server_major for n in TOOLS):
            return directory, found
    return None, found


@pytest.fixture
def tools(_tools_survey: tuple[Path | None, list[str]], server_major: int) -> Path:
    directory, found = _tools_survey
    if directory is None:
        pytest.skip(
            f"needs psql, pg_dump and pg_restore of PostgreSQL {server_major} (the test server's "
            "major version; a pg_dump older than its server refuses it), and has "
            f"{'; '.join(found) if found else 'no PostgreSQL client tools'}. Install the "
            f"PostgreSQL {server_major} client tools, or set MEDATLAS_PG_BIN to their directory. "
            "CI does not install them (that decision is deferred), so these tests are skipped "
            "there: a skipped test has not passed"
        )
    return directory


# --- scratch databases the tests make and drop ---------------------------------------------------
def _admin() -> psycopg.Connection[tuple[Any, ...]]:
    return psycopg.connect(ADMIN_URL, autocommit=True)


def database_names() -> set[str]:
    with _admin() as admin:
        return {r[0] for r in admin.execute("SELECT datname FROM pg_database").fetchall()}


def scratch_names() -> set[str]:
    """The scratch databases that exist: the only ones these tests may see change."""
    return {n for n in database_names() if n.startswith("medatlas_scratch_")}


def database_oid(name: str) -> int | None:
    with _admin() as admin:
        row = admin.execute("SELECT oid FROM pg_database WHERE datname = %s", (name,)).fetchone()
    return None if row is None else int(row[0])


def create_scratch(prefix: str) -> tuple[str, int]:
    name = f"medatlas_scratch_{prefix}_{uuid.uuid4().hex[:10]}"
    with _admin() as admin:
        admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
    oid = database_oid(name)
    assert oid is not None
    return name, oid


def drop_scratch(name: str, oid: int) -> None:
    """Drop a database this test made, but only if it is still the one that was made."""
    assert name.startswith("medatlas_scratch_")
    with _admin() as admin:
        row = admin.execute(
            "SELECT oid, datistemplate FROM pg_database WHERE datname = %s", (name,)
        ).fetchone()
        if row is not None and int(row[0]) == oid and not row[1]:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


SOURCE_SCHEMA = """
CREATE TABLE subject_demo (id serial PRIMARY KEY, name text NOT NULL UNIQUE, note text);
CREATE TABLE fact_demo (
  id serial PRIMARY KEY,
  subject_id integer NOT NULL REFERENCES subject_demo (id),
  body jsonb NOT NULL,
  written timestamptz NOT NULL DEFAULT '2026-01-01T00:00:00Z'
);
CREATE INDEX fact_demo_subject_idx ON fact_demo (subject_id);
CREATE FUNCTION fact_demo_no_delete() RETURNS trigger LANGUAGE plpgsql
  AS $$ BEGIN RAISE EXCEPTION 'facts are kept'; END $$;
CREATE TRIGGER fact_demo_no_delete BEFORE DELETE ON fact_demo
  FOR EACH ROW EXECUTE FUNCTION fact_demo_no_delete();
INSERT INTO subject_demo (name, note) VALUES ('Subject A', 'invented'), ('ผู้ป่วยสมมติ', NULL);
INSERT INTO fact_demo (subject_id, body) VALUES (1, '{"text": "synthetic"}'), (2, '{"n": [1, 2]}');
"""


@pytest.fixture
def source_db() -> Iterator[str]:
    """A scratch database with a small, invented schema and rows, dropped afterwards."""
    name, oid = create_scratch("src")
    try:
        with psycopg.connect(_with_database(ADMIN_URL, name), autocommit=True) as conn:
            conn.execute(SOURCE_SCHEMA)
        yield name
    finally:
        drop_scratch(name, oid)


def content_of(name: str) -> list[tuple[Any, ...]]:
    with psycopg.connect(_with_database(ADMIN_URL, name), autocommit=True) as conn:
        a = conn.execute("SELECT id, name, note FROM subject_demo ORDER BY id").fetchall()
        b = conn.execute("SELECT id, subject_id, body::text FROM fact_demo ORDER BY id").fetchall()
        t = conn.execute("SELECT count(*) FROM pg_tables WHERE schemaname = 'public'").fetchall()
    return [*a, *b, *t]


@pytest.fixture
def backups(tmp_path: Path) -> Path:
    root = tmp_path / "backups"
    root.mkdir()
    return root


def make_backup(env: dict[str, str], source: str, backups: Path, name: str = "b1") -> Path:
    out = backups / name
    result = run_tool(env, "backup", "--database", source, "--out", str(out), "--no-storage")
    assert result.returncode == 0, said(result)
    return out


def write_manifest(directory: Path) -> None:
    """Write the manifest of a (possibly edited) backup directory, as a finished backup has one."""
    lines = []
    for name in sorted(p.name for p in directory.iterdir() if p.name not in ("MANIFEST.sha256",)):
        lines.append(f"{hashlib.sha256((directory / name).read_bytes()).hexdigest()}  {name}")
    manifest = directory / "MANIFEST.sha256"
    if manifest.exists():
        manifest.chmod(0o644)
    manifest.write_text("\n".join(lines) + "\n")


def edit(path: Path, text: str) -> None:
    path.chmod(0o644)
    path.write_text(text)


def fake_backup(root: Path, name: str = "fake") -> Path:
    """A finished-looking backup made by hand: enough for the checks before any connection."""
    directory = root / name
    directory.mkdir()
    (directory / "database.dump").write_bytes(b"not a real dump")
    (directory / "digests.txt").write_text("subject_demo | 2 | abc\n")
    (directory / "schema.txt").write_text("column | subject_demo | 1 | id | integer | NO\n")
    (directory / "backup.info").write_text(
        "format_version=1\ndatabase=medatlas_scratch_fakesource\nserver_version=18.4\n"
        "server_version_num=180004\ntables=1\nstorage=not-included\nstorage_files=0\n"
    )
    write_manifest(directory)
    return directory


# --- refusals that come before any connection ----------------------------------------------------
@pytest.fixture
def offline(backups: Path) -> dict[str, str]:
    """An environment whose port has nothing behind it: reaching the database is a failure."""
    return tool_env(backups, port=NOTHING_LISTENS)


def assert_refused_before_connecting(
    result: subprocess.CompletedProcess[str], code: int, message: str
) -> None:
    text = said(result)
    assert result.returncode == code, text
    assert message in text, text
    assert "cannot connect" not in text, text  # it never got as far as the server


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ([], "--database is required"),
        (["--database", "medatlas_scratch_x"], "--out is required"),
        (["--database", "medatlas_scratch_x", "--out", "b"], "--storage-dir DIR"),
        (
            ["--database", "medatlas_scratch_x", "--out", "b", "--force"],
            "unknown argument: --force",
        ),
        (["--database"], "--database needs a value"),
        (
            ["--database", "x", "--out", "b", "--no-storage", "--storage-dir", "s"],
            "not both",
        ),
    ],
)
def test_a_backup_asks_for_what_it_needs_before_it_connects(
    offline: dict[str, str], backups: Path, args: list[str], message: str
) -> None:
    result = run_tool(offline, "backup", *args)
    assert_refused_before_connecting(result, 2, message)
    assert list(backups.iterdir()) == []


@pytest.mark.parametrize(
    "name",
    ["Medatlas", "1abc", "a b", "a;b", "a'b", "x" * 64, "medatlas-x", "../x", "a\nb", "", "--out"],
)
def test_a_backup_refuses_a_database_name_that_is_not_plain(
    offline: dict[str, str], backups: Path, name: str
) -> None:
    result = run_tool(offline, "backup", "--database", name, "--out", "b", "--no-storage")
    assert result.returncode == 2, said(result)
    assert "cannot connect" not in said(result)
    assert list(backups.iterdir()) == []


@pytest.mark.parametrize("name", ["postgres", "template0", "template1"])
def test_a_backup_refuses_the_system_databases(
    offline: dict[str, str], backups: Path, name: str
) -> None:
    result = run_tool(offline, "backup", "--database", name, "--out", "b", "--no-storage")
    assert_refused_before_connecting(result, 2, "system database")


def test_a_backup_never_overwrites_and_stays_inside_the_backup_root(
    offline: dict[str, str], backups: Path, tmp_path: Path
) -> None:
    (backups / "a-directory").mkdir()
    (backups / "a-directory" / "keep.txt").write_text("keep")
    (backups / "a-file").write_text("keep")
    (backups / "a-link").symlink_to(backups / "a-directory")
    outside = tmp_path / "outside"
    outside.mkdir()
    (backups / "escape").symlink_to(outside)
    before = sorted(p.name for p in backups.iterdir())
    base = ["backup", "--database", "medatlas_scratch_x", "--no-storage", "--out"]
    cases = [
        (str(backups / "a-directory"), 1, "already exists"),
        (str(backups / "a-file"), 1, "already exists"),
        (str(backups / "a-link"), 1, "already exists"),
        (str(outside / "new"), 2, "inside the backup root"),
        (str(backups / "escape" / "new"), 2, "inside the backup root"),
        (f"{backups}/../new", 2, "'..' components"),
        (f"{backups}/./new", 2, "'..' components"),
        (str(backups / "missing" / "new"), 2, "does not exist"),
        (str(backups / "has space"), 2, "letters, digits"),
        (str(backups / "semi;colon"), 2, "letters, digits"),
        (str(backups / "-leading"), 2, "letters, digits"),
        ("", 2, "--out is required"),
    ]
    for out, code, message in cases:
        assert_refused_before_connecting(run_tool(offline, *base, out), code, message)
    assert sorted(p.name for p in backups.iterdir()) == before
    assert (backups / "a-directory" / "keep.txt").read_text() == "keep"
    assert list(outside.iterdir()) == []


def test_a_backup_needs_a_real_storage_directory_or_says_it_has_none(
    offline: dict[str, str], backups: Path, tmp_path: Path
) -> None:
    a_file = tmp_path / "file"
    a_file.write_text("x")
    link = tmp_path / "link"
    link.symlink_to(tmp_path)
    base = ["backup", "--database", "medatlas_scratch_x", "--out", str(backups / "b")]
    for storage, message in [
        (str(tmp_path / "missing"), "not a directory"),
        (str(a_file), "not a directory"),
        (str(link), "symbolic link"),
        (str(backups.parent), "must not contain the backup directory"),  # it holds the backup root
        (str(backups), "must not contain the backup directory"),
    ]:
        result = run_tool(offline, *base, "--storage-dir", storage)
        assert_refused_before_connecting(result, 2, message)
    assert list(backups.iterdir()) == []


@pytest.mark.parametrize(
    "name",
    [
        "medatlas",
        "postgres",
        "template0",
        "template1",
        "medatlas_test_abc123",
        "medatlas_scratch_",
        "medatlas_scratchx",
        "medatlas_scratch_A",
        "medatlas_scratch_a-b",
        "medatlas_scratch_a;b",
        "medatlas_scratch_a b",
        "medatlas_scratch_" + "a" * 41,
        "MEDATLAS_SCRATCH_X",
        "xmedatlas_scratch_x",
        "",
    ],
)
def test_a_restore_check_only_accepts_a_scratch_name(
    offline: dict[str, str], backups: Path, name: str
) -> None:
    backup = fake_backup(backups)
    result = run_tool(offline, "restore-check", str(backup), "--into", name)
    message = "--into must match medatlas_scratch_" if name else "--into is required"
    assert_refused_before_connecting(result, 2, message)


def test_a_restore_check_has_no_default_destination_and_no_force(
    offline: dict[str, str], backups: Path
) -> None:
    backup = fake_backup(backups)
    assert_refused_before_connecting(
        run_tool(offline, "restore-check", str(backup)), 2, "--into is required"
    )
    assert_refused_before_connecting(
        run_tool(offline, "restore-check", "--into", "medatlas_scratch_x"),
        2,
        "backup directory is required",
    )
    for option in ("--force", "--overwrite", "--drop-existing", "--database"):
        result = run_tool(
            offline,
            "restore-check",
            str(backup),
            "--into",
            "medatlas_scratch_x",
            option,
            "medatlas",
        )
        assert_refused_before_connecting(result, 2, f"unknown argument: {option}")
    assert "--force)" not in SCRIPT.read_text()  # no such option is parsed


def test_a_restore_check_refuses_a_directory_that_is_not_a_finished_backup(
    offline: dict[str, str], backups: Path, tmp_path: Path
) -> None:
    into = ["--into", "medatlas_scratch_x"]
    assert_refused_before_connecting(
        run_tool(offline, "restore-check", str(tmp_path / "missing"), *into), 1, "not a directory"
    )
    empty = backups / "empty"
    empty.mkdir()
    assert_refused_before_connecting(
        run_tool(offline, "restore-check", str(empty), *into), 1, "no MANIFEST.sha256"
    )
    unfinished = fake_backup(backups, "unfinished")
    (unfinished / "INCOMPLETE").write_text("")
    assert_refused_before_connecting(
        run_tool(offline, "restore-check", str(unfinished), *into), 1, "INCOMPLETE"
    )
    thin = fake_backup(backups, "thin")
    (thin / "schema.txt").unlink()
    write_manifest(thin)
    assert_refused_before_connecting(
        run_tool(offline, "restore-check", str(thin), *into), 1, "does not list schema.txt"
    )


def test_a_restore_check_refuses_a_backup_that_was_changed_or_damaged(
    offline: dict[str, str], backups: Path
) -> None:
    into = ["--into", "medatlas_scratch_x"]
    for victim in ("database.dump", "digests.txt", "schema.txt", "backup.info"):
        backup = fake_backup(backups, f"changed-{victim.replace('.', '-')}")
        with (backup / victim).open("ab") as handle:
            handle.write(b"x")
        result = run_tool(offline, "restore-check", str(backup), *into)
        assert_refused_before_connecting(result, 1, "checksum verification")
        assert f"{victim}: FAILED" in said(result)
    missing = fake_backup(backups, "missing-file")
    (missing / "database.dump").unlink()
    assert_refused_before_connecting(
        run_tool(offline, "restore-check", str(missing), *into), 1, "not a plain file"
    )
    linked = fake_backup(backups, "linked-file")
    (linked / "digests.txt").unlink()
    (linked / "digests.txt").symlink_to(linked / "schema.txt")
    assert_refused_before_connecting(
        run_tool(offline, "restore-check", str(linked), *into), 1, "not a plain file"
    )


def test_a_restore_check_will_not_restore_a_backup_over_its_own_source(
    offline: dict[str, str], backups: Path
) -> None:
    # fake_backup records medatlas_scratch_fakesource as its source; naming it is refused at once.
    backup = fake_backup(backups)
    result = run_tool(
        offline, "restore-check", str(backup), "--into", "medatlas_scratch_fakesource"
    )
    assert_refused_before_connecting(result, 1, "never restored over its source")


def test_the_tool_refuses_to_run_with_xtrace_so_the_password_cannot_be_printed(
    backups: Path,
) -> None:
    sentinel = "sentinel-password-4d7e91"
    env = tool_env(backups, port=NOTHING_LISTENS, password=sentinel)
    result = subprocess.run(  # noqa: S603  (the script under test, run with -x on purpose)
        [BASH, "-x", str(SCRIPT), "backup", "--database", "x", "--out", "b", "--no-storage"],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 2
    assert "refusing to run with xtrace" in result.stderr
    assert sentinel not in said(result)


@pytest.mark.parametrize("subcommand", ["backup", "restore-check"])
def test_help_lists_what_the_tool_checks_and_refuses_without_connecting(
    offline: dict[str, str], subcommand: str
) -> None:
    for option in ("--help", "-h"):
        result = run_tool(offline, subcommand, option)
        assert result.returncode == 0, said(result)
        assert "There is no --force, no default destination" in result.stdout
        assert "cannot connect" not in said(result)


def test_db_sh_hands_the_new_commands_to_the_script(backups: Path) -> None:
    env = tool_env(backups, port=NOTHING_LISTENS)
    result = run_tool(env, "backup", script=DB_SH)
    assert result.returncode == 2, said(result)
    assert "--database is required" in said(result)
    assert "backup | restore-check" in DB_SH.read_text()


def test_db_sh_hands_backup_over_before_it_looks_for_server_binaries_or_sets_a_password() -> None:
    """Why the order matters: `backup` needs only client tools (MEDATLAS_PG_BIN), and db.sh's own
    PGPASSWORD would override the one the caller exported. On a machine that has the server binaries
    the behaviour tests below cannot tell the two orders apart for the first reason, so the order is
    pinned here."""
    text = DB_SH.read_text()
    handover = text.index('exec "$ROOT/scripts/db-backup.sh"')
    assert handover < text.index('PG_BIN="$(find_pg_bin)"')
    assert handover < text.index("export PGPASSWORD=")


# --- stand-ins for the client tools: they answer like PostgreSQL 18.4 and open no connection ------
# Each stand-in notes the names (never the values) of the PG* variables it was started with.
STUB_LOG_ENV = """\
mode=run
case "$1" in --version) mode=version;; esac
if [ -n "$STUB_ENV_LOG" ]; then
  names="$(env | sed -n 's/^\\(PG[A-Za-z0-9_]*\\)=.*/\\1/p' | sort | tr '\\n' ' ')"
  echo "%(name)s $mode $names" >> "$STUB_ENV_LOG"
fi
"""
STUB_CHECK_PASSWORD = """\
if [ -n "$STUB_EXPECT_PASSWORD" ] && [ "$PGPASSWORD" != "$STUB_EXPECT_PASSWORD" ]; then
  echo "%(name)s: error: the stand-in was not handed the password it expects" >&2
  exit 2
fi
"""
STUB_PSQL = """\
case "$1" in --version) echo "psql (PostgreSQL) 18.4"; exit 0;; esac
sql=""
prev=""
for a in "$@"; do
  if [ "$prev" = "-c" ]; then sql="$a"; fi
  prev="$a"
done
if [ -z "$sql" ]; then sql="$(cat)"; fi
case "$sql" in
  *"SHOW server_version_num"*) echo 180004 ;;
  *"SHOW server_version"*) echo 18.4 ;;
  *"FROM pg_database"*) if [ -f "$STUB_STATE" ]; then echo "16401 | $STUB_USER | f"; fi ;;
  *"CREATE DATABASE"*) : > "$STUB_STATE" ;;
  *"DROP DATABASE"*) rm -f "$STUB_STATE" ;;
esac
exit 0
"""
STUB_PG_DUMP = """\
case "$1" in --version) echo "pg_dump (PostgreSQL) 18.4"; exit 0;; esac
exit 0
"""
STUB_PG_RESTORE = """\
case "$1" in --version) echo "pg_restore (PostgreSQL) 18.4"; exit 0;; esac
case " $* " in
  *" --dbname "*) ;;
  *) echo "pg_restore: error: the stand-in has no dump to list" >&2; exit 1 ;;
esac
[ -z "$STUB_RESTORE_STDERR" ] || cat "$STUB_RESTORE_STDERR" >&2
exit 1
"""


def stand_in_tools(directory: Path) -> Path:
    directory.mkdir()
    for name, body in (
        ("psql", STUB_PSQL),
        ("pg_dump", STUB_PG_DUMP),
        ("pg_restore", STUB_PG_RESTORE),
    ):
        check = STUB_CHECK_PASSWORD % {"name": name}
        if name == "pg_restore":
            # Only the call that names a database connects; `--list` reads a file.
            check = 'case " $* " in *" --dbname "*)\n' + check + "esac\n"
        head, _, rest = body.partition("\n")  # the first line answers --version
        script = STUB_LOG_ENV % {"name": name} + head + "\n" + check + rest
        (directory / name).write_text("#!/bin/sh\n" + script)
        (directory / name).chmod(0o755)
    return directory


@pytest.mark.parametrize(
    ("caller", "expected"),
    [
        ({"PGPASSWORD": "typed-by-the-caller-4f1c"}, "typed-by-the-caller-4f1c"),
        (
            {"PGPASSWORD": "typed-by-the-caller-4f1c", "MEDATLAS_DB_PASSWORD": "variable-8a22"},
            "variable-8a22",
        ),
        ({}, "medatlas"),
    ],
    ids=["PGPASSWORD-of-the-caller", "MEDATLAS_DB_PASSWORD-wins", "development-default"],
)
def test_db_sh_backup_uses_the_password_the_caller_chose_and_the_tool_path_override(
    tmp_path: Path, backups: Path, caller: dict[str, str], expected: str
) -> None:
    """db.sh and db-backup.sh as they are in the repository, with stand-ins for the client tools
    (reached through MEDATLAS_PG_BIN, on a port where nothing listens). The stand-in `psql` fails
    unless it is handed the expected password; a backup of a database that does not exist then
    ends at "does not exist", which is after the connection was accepted."""
    scripts = tmp_path / "tree" / "scripts"
    scripts.mkdir(parents=True)
    for script in (DB_SH, SCRIPT):
        shutil.copy(script, scripts / script.name)
    tools = stand_in_tools(tmp_path / "tools")
    env = tool_env(
        backups,
        tools=tools,
        port=NOTHING_LISTENS,
        extra={"STUB_EXPECT_PASSWORD": expected, "STUB_USER": PARTS.username or "medatlas"},
    )
    del env["MEDATLAS_DB_PASSWORD"]
    env.update(caller)

    result = run_tool(
        env,
        "backup",
        "--database",
        "medatlas_scratch_password_check",
        "--out",
        str(backups / "b"),
        "--no-storage",
        script=scripts / "db.sh",
    )

    text = said(result)
    assert result.returncode == 1, text
    assert "does not exist" in text, text
    assert "not handed the password" not in text, text
    for secret in {expected, *caller.values()} - {"medatlas"}:  # "medatlas" is also a role name
        assert secret not in text
    assert list(backups.iterdir()) == []


def test_the_tool_gives_each_command_only_the_connection_settings_it_chose(
    tmp_path: Path, backups: Path
) -> None:
    """Variables a developer's shell may hold (a PGHOSTADDR, a PGSERVICE, a PGSSLMODE...) could
    send a connection somewhere other than the host and port the tool reports, and the password
    needs to reach only the commands that connect. The stand-ins note the names of the PG*
    variables they were started with."""
    log = tmp_path / "env.log"
    secret = "environment-check-secret-3b90"
    tools = stand_in_tools(tmp_path / "tools")
    env = tool_env(
        backups,
        tools=tools,
        port=NOTHING_LISTENS,
        password=secret,
        extra={
            "STUB_ENV_LOG": str(log),
            "STUB_EXPECT_PASSWORD": secret,
            "STUB_USER": PARTS.username or "medatlas",
            "PGHOSTADDR": "203.0.113.9",
            "PGHOST": "203.0.113.9",
            "PGSERVICE": "elsewhere",
            "PGSSLMODE": "require",
            "PGPASSFILE": str(tmp_path / "no-such-file"),
            "PGDATABASE": "medatlas",
            "PGOPTIONS": "-c statement_timeout=1",
        },
    )

    result = run_tool(
        env,
        "backup",
        "--database",
        "medatlas_scratch_environment_check",
        "--out",
        str(backups / "b"),
        "--no-storage",
    )

    text = said(result)
    assert result.returncode == 1, text
    assert "does not exist" in text, text  # it got as far as asking the stand-in psql
    assert secret not in text
    seen = [line.split() for line in log.read_text().splitlines()]
    runs = [(tool, names) for tool, mode, *names in seen if mode == "run"]
    versions = [(tool, names) for tool, mode, *names in seen if mode == "version"]
    assert {tool for tool, _ in versions} == {"psql", "pg_dump", "pg_restore"}  # not vacuous
    assert runs
    assert all(tool == "psql" for tool, _ in runs)
    for tool, names in versions:
        assert names == [], (tool, names)  # a version query needs no password and no setting
    for tool, names in runs:
        assert sorted(names) == ["PGOPTIONS", "PGPASSWORD"], (tool, names)


def test_what_the_tool_writes_is_private_and_pg_dump_is_handed_the_password(
    tmp_path: Path, backups: Path
) -> None:
    """The stand-in `psql` knows every database and the stand-in `pg_dump` writes no dump, so
    the tool stops at its check of the dump's table of contents and leaves a marked directory:
    enough to see who may read what it wrote, and that `pg_dump` was given the password."""
    secret = "private-check-secret-52c8"
    state = tmp_path / "databases.exist"
    state.write_text("")
    tools = stand_in_tools(tmp_path / "tools")
    env = tool_env(
        backups,
        tools=tools,
        port=NOTHING_LISTENS,
        password=secret,
        extra={
            "STUB_EXPECT_PASSWORD": secret,
            "STUB_STATE": str(state),
            "STUB_USER": PARTS.username or "medatlas",
        },
    )
    out = backups / "b"

    result = run_tool(
        env,
        "backup",
        "--database",
        "medatlas_scratch_private_check",
        "--out",
        str(out),
        "--no-storage",
    )

    text = said(result)
    assert result.returncode == 1, text
    assert "backup INCOMPLETE" in text, text
    assert "was not handed the password" not in text, text  # psql and pg_dump both got it
    assert secret not in text
    assert (out / "INCOMPLETE").exists()
    assert (out / "digests.txt").exists()
    for path in (out, *out.iterdir()):
        assert not path.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO), path


RESTORE_FAILURES = {
    "copy-error": (
        'pg_restore: error: COPY failed for table "fact_demo": ERROR:  invalid input syntax for '
        'type integer: "SENTINEL-IN-THE-ERROR-LINE"\n'
        'CONTEXT:  COPY fact_demo, line 2, column subject_id: "SENTINEL-IN-CONTEXT"\n'
        "DETAIL:  Failing row contains (2, SENTINEL-IN-DETAIL, null).\n"
        "Command was: COPY public.fact_demo (id, subject_id) FROM stdin;\n",
        'COPY failed for table "fact_demo"',
    ),
    "error-after-toc-lines": (
        "pg_restore: while PROCESSING TOC:\n"
        "pg_restore: from TOC entry 217; 0 16411 TABLE DATA fact_demo medatlas\n"
        "pg_restore: error: could not execute query: ERROR:  invalid input syntax for type "
        'integer: "SENTINEL-IN-THE-MESSAGE"\n'
        "DETAIL:  Key (id)=(SENTINEL-KEY-IN-DETAIL) already exists.\n"
        "Command was: INSERT INTO public.fact_demo VALUES ('SENTINEL-IN-COMMAND');\n",
        "could not execute query",
    ),
    "no-error-line": (
        'CONTEXT:  COPY fact_demo, line 1: "SENTINEL-ONLY-IN-CONTEXT"\n'
        "DETAIL:  Key (name)=(SENTINEL-ONLY-IN-DETAIL) already exists.\n",
        "withheld",
    ),
}


@pytest.mark.parametrize("case", sorted(RESTORE_FAILURES))
def test_a_failed_restore_still_fails_and_prints_no_row_contents_from_pg_restore(
    tmp_path: Path, backups: Path, case: str
) -> None:
    """pg_restore's DETAIL and CONTEXT lines, and the server's message after `ERROR:`, can quote
    the rows of a table (AGENTS.md section 10). The stand-in `pg_restore` fails with such lines
    holding sentinels; none may reach the output, the failure must still be reported and leave
    the scratch database it stands for in place, and the part that names the failing step stays."""
    stderr_text, kept = RESTORE_FAILURES[case]
    sentinels = re.findall(r"SENTINEL-[A-Z-]+", stderr_text)
    assert sentinels  # the case has something to leak
    stderr_file = tmp_path / "pg_restore.stderr"
    stderr_file.write_text(stderr_text)
    state = tmp_path / "scratch.exists"
    tools = stand_in_tools(tmp_path / "tools")
    secret = "redaction-check-secret-7d3e"  # the stand-ins fail unless they are handed this
    env = tool_env(
        backups,
        tools=tools,
        port=NOTHING_LISTENS,
        password=secret,
        extra={
            "STUB_EXPECT_PASSWORD": secret,
            "STUB_STATE": str(state),
            "STUB_USER": PARTS.username or "medatlas",
            "STUB_RESTORE_STDERR": str(stderr_file),
        },
    )
    backup = fake_backup(backups)
    into = "medatlas_scratch_redaction_check"

    result = run_tool(env, "restore-check", str(backup), "--into", into)

    text = said(result)
    assert secret not in text
    assert "was not handed the password" not in text, text  # psql and pg_restore both got it
    assert result.returncode == 1, text
    assert "RESULT: FAIL" in text, text
    assert "pg_restore failed with exit status 1" in text, text
    assert "RESULT: PASS" not in text
    assert "LEFT IN PLACE" in text, text
    assert state.exists()  # the stand-in database was created and, as promised, not dropped
    assert kept in text, text
    for sentinel in sentinels:
        assert sentinel not in text, text
    for label in ("CONTEXT", "DETAIL", "Command was"):
        assert label not in text, text


# --- the real thing ------------------------------------------------------------------------------
def test_a_backup_is_a_verified_read_only_copy_with_a_manifest(
    source_db: str, backups: Path, tools: Path, tmp_path: Path, server_major: int
) -> None:
    env = tool_env(backups, tools=tools)
    storage = tmp_path / "storage"
    (storage / "ab").mkdir(parents=True)
    (storage / "ab" / "file-one").write_text("synthetic one")
    (storage / "file-two").write_text("synthetic two")
    before = content_of(source_db)
    names_before = scratch_names()
    out = backups / "full"

    result = run_tool(
        env, "backup", "--database", source_db, "--out", str(out), "--storage-dir", str(storage)
    )

    text = said(result)
    assert result.returncode == 0, text
    assert sorted(p.name for p in out.iterdir()) == [
        "MANIFEST.sha256",
        "backup.info",
        "database.dump",
        "digests.txt",
        "schema.txt",
        "storage.tgz",
    ]
    manifest = {
        line.split()[1]: line.split()[0]
        for line in (out / "MANIFEST.sha256").read_text().splitlines()
    }
    assert set(manifest) == {
        "database.dump",
        "backup.info",
        "digests.txt",
        "schema.txt",
        "storage.tgz",
    }
    for name, digest in manifest.items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
        assert not (out / name).stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)
    assert (out / "database.dump").read_bytes()[:5] == b"PGDMP"  # PostgreSQL custom format
    info = dict(line.split("=", 1) for line in (out / "backup.info").read_text().splitlines())
    assert info["database"] == source_db
    assert info["tables"] == "2"
    assert info["storage"] == "included"
    assert info["storage_files"] == "2"
    assert int(info["server_version_num"]) // 10000 == server_major
    assert "subject_demo | 2 | " in (out / "digests.txt").read_text()
    assert "trigger | fact_demo | fact_demo_no_delete" in (out / "schema.txt").read_text()
    # What the report says: the versions, and nothing secret.
    assert f"server {info['server_version']}" in text
    assert "postgresql://" not in text
    assert "PGPASSWORD" not in text
    with tarfile.open(out / "storage.tgz") as archive:
        names = archive.getnames()
    assert sorted(n for n in names if n.endswith(("file-one", "file-two"))) == [
        "storage/ab/file-one",
        "storage/file-two",
    ]
    # The source was only read.
    assert content_of(source_db) == before
    assert scratch_names() == names_before


def test_a_backup_says_plainly_when_it_leaves_the_files_out(
    source_db: str, backups: Path, tools: Path
) -> None:
    env = tool_env(backups, tools=tools)
    result = run_tool(
        env, "backup", "--database", source_db, "--out", str(backups / "b"), "--no-storage"
    )
    assert result.returncode == 0, said(result)
    assert "NOT included" in said(result)
    assert "storage=not-included" in (backups / "b" / "backup.info").read_text()
    assert not (backups / "b" / "storage.tgz").exists()


def test_every_session_the_tool_opens_on_the_source_is_read_only(
    source_db: str, backups: Path, tools: Path, tmp_path: Path
) -> None:
    log = tmp_path / "sessions.log"
    spy = tmp_path / "spy"
    spy.mkdir()
    (spy / "pg_restore").symlink_to(tools / "pg_restore")
    # Each spy notes the PGOPTIONS it was started with (not for --version), then runs the real tool.
    for name in ("psql", "pg_dump"):
        (spy / name).write_text(
            f'#!/bin/sh\ncase "$1" in --version) exec {tools / name} "$@";; esac\n'
            f'echo "{name}|$PGOPTIONS" >> {log}\nexec {tools / name} "$@"\n'
        )
        (spy / name).chmod(0o755)
    env = tool_env(backups, tools=spy)
    result = run_tool(
        env, "backup", "--database", source_db, "--out", str(backups / "b"), "--no-storage"
    )
    assert result.returncode == 0, said(result)
    lines = [line for line in log.read_text().splitlines() if line]
    assert len([line for line in lines if line.startswith("psql|")]) >= 5
    assert len([line for line in lines if line.startswith("pg_dump|")]) == 1
    assert all("default_transaction_read_only=on" in line for line in lines), lines


def test_a_backup_is_never_overwritten(source_db: str, backups: Path, tools: Path) -> None:
    env = tool_env(backups, tools=tools)
    out = make_backup(env, source_db, backups)
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir()}
    result = run_tool(env, "backup", "--database", source_db, "--out", str(out), "--no-storage")
    assert result.returncode == 1
    assert "already exists" in said(result)
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir()} == before


def test_a_backup_of_a_database_that_is_not_there_creates_nothing(
    backups: Path, tools: Path
) -> None:
    env = tool_env(backups, tools=tools)
    result = run_tool(
        env,
        "backup",
        "--database",
        "medatlas_scratch_does_not_exist_" + uuid.uuid4().hex[:8],
        "--out",
        str(backups / "b"),
        "--no-storage",
    )
    assert result.returncode == 1
    assert "does not exist" in said(result)
    assert list(backups.iterdir()) == []


def test_a_wrong_password_fails_without_printing_it(backups: Path, tools: Path) -> None:
    sentinel = "wrong-password-sentinel-9c2f"
    env = tool_env(backups, tools=tools, password=sentinel)
    result = run_tool(
        env,
        "backup",
        "--database",
        "medatlas_scratch_x",
        "--out",
        str(backups / "b"),
        "--no-storage",
    )
    assert result.returncode == 1
    assert "cannot connect" in said(result)
    assert sentinel not in said(result)
    assert list(backups.iterdir()) == []


def test_client_tools_of_another_major_version_are_refused(
    source_db: str, backups: Path, tools: Path, tmp_path: Path
) -> None:
    old = tmp_path / "old"
    old.mkdir()
    (old / "psql").symlink_to(tools / "psql")
    for name in ("pg_dump", "pg_restore"):
        (old / name).write_text('#!/bin/sh\necho "x (PostgreSQL) 12.4"\n')
        (old / name).chmod(0o755)
    env = tool_env(backups, tools=old)
    result = run_tool(
        env, "backup", "--database", source_db, "--out", str(backups / "b"), "--no-storage"
    )
    assert result.returncode == 1
    assert "no PostgreSQL client tools of the server's major version" in said(result)
    assert "pg_dump 12" in said(result)
    assert list(backups.iterdir()) == []


def test_a_backup_of_a_database_that_changes_while_it_runs_is_marked_incomplete(
    source_db: str, backups: Path, tools: Path, tmp_path: Path
) -> None:
    writer = tmp_path / "writer"
    writer.mkdir()
    (writer / "psql").symlink_to(tools / "psql")
    (writer / "pg_restore").symlink_to(tools / "pg_restore")
    (writer / "pg_dump").write_text(
        "#!/bin/sh\n"
        'case "$1" in --version) exec "$STUB_REAL/pg_dump" --version;; esac\n'
        'PGOPTIONS= "$STUB_REAL/psql" -X -q -h "$STUB_HOST" -p "$STUB_PORT" -U "$STUB_USER" '
        '--no-password -d "$STUB_DB" '
        "-c \"INSERT INTO subject_demo (name) VALUES ('written during the backup')\" "
        ">/dev/null\n"
        'exec "$STUB_REAL/pg_dump" "$@"\n'
    )
    (writer / "pg_dump").chmod(0o755)
    stub = {
        "STUB_REAL": str(tools),
        "STUB_HOST": PARTS.hostname or "127.0.0.1",
        "STUB_PORT": str(PARTS.port),
        "STUB_USER": PARTS.username or "medatlas",
        "STUB_DB": source_db,
    }
    env = tool_env(backups, tools=writer, extra=stub)
    out = backups / "b"
    result = run_tool(env, "backup", "--database", source_db, "--out", str(out), "--no-storage")
    assert result.returncode == 1, said(result)
    assert "changed while the backup ran" in said(result)
    assert (out / "INCOMPLETE").exists()
    assert not (out / "MANIFEST.sha256").exists()
    assert "backup INCOMPLETE" in said(result)
    # and restore-check will not use it
    check = run_tool(env, "restore-check", str(out), "--into", "medatlas_scratch_never_made")
    assert check.returncode == 1
    assert "INCOMPLETE" in said(check)


def test_a_restore_check_restores_into_a_new_database_proves_it_and_removes_it(
    source_db: str, backups: Path, tools: Path
) -> None:
    env = tool_env(backups, tools=tools)
    out = make_backup(env, source_db, backups)
    before = content_of(source_db)
    into = "medatlas_scratch_check_" + uuid.uuid4().hex[:8]
    names_before = scratch_names()

    result = run_tool(env, "restore-check", str(out), "--into", into)

    text = said(result)
    assert result.returncode == 0, text
    assert "RESULT: PASS" in text
    assert "ok: 2 tables" in text
    assert "schema items" in text
    assert "was dropped after its identity" in text
    assert scratch_names() == names_before  # the scratch database is gone, and no other changed
    assert content_of(source_db) == before
    for secret in ("postgresql://", "PGPASSWORD"):
        assert secret not in text


def test_restore_check_can_keep_what_it_made_and_says_which_database_it_is(
    source_db: str, backups: Path, tools: Path
) -> None:
    env = tool_env(backups, tools=tools)
    out = make_backup(env, source_db, backups)
    into = "medatlas_scratch_keep_" + uuid.uuid4().hex[:8]
    try:
        result = run_tool(env, "restore-check", str(out), "--into", into, "--keep")
        assert result.returncode == 0, said(result)
        oid = database_oid(into)
        assert oid is not None
        assert f"{into} (oid {oid}) was kept" in said(result)
        assert content_of(into) == content_of(source_db)
    finally:
        oid = database_oid(into)
        if oid is not None:
            drop_scratch(into, oid)


def test_a_restore_check_never_uses_a_database_that_already_exists(
    source_db: str, backups: Path, tools: Path
) -> None:
    env = tool_env(backups, tools=tools)
    out = make_backup(env, source_db, backups)
    existing, oid = create_scratch("exists")
    try:
        with psycopg.connect(_with_database(ADMIN_URL, existing), autocommit=True) as conn:
            conn.execute("CREATE TABLE mine (x integer); INSERT INTO mine VALUES (42)")
        result = run_tool(env, "restore-check", str(out), "--into", existing)
        assert result.returncode == 1, said(result)
        assert "restore-check never uses or overwrites an existing database" in said(result)
        assert database_oid(existing) == oid
        with psycopg.connect(_with_database(ADMIN_URL, existing), autocommit=True) as conn:
            assert conn.execute("SELECT x FROM mine").fetchall() == [(42,)]
            assert conn.execute(
                "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'"
            ).fetchall() == [(1,)]
    finally:
        drop_scratch(existing, oid)


def test_a_restore_check_refuses_a_backup_that_was_changed_before_it_creates_anything(
    source_db: str, backups: Path, tools: Path
) -> None:
    env = tool_env(backups, tools=tools)
    out = make_backup(env, source_db, backups)
    dump = out / "database.dump"
    dump.chmod(0o644)
    data = bytearray(dump.read_bytes())
    data[len(data) // 2] ^= 0xFF
    dump.write_bytes(bytes(data))
    names_before = scratch_names()
    result = run_tool(env, "restore-check", str(out), "--into", "medatlas_scratch_never_made")
    assert result.returncode == 1
    assert "checksum verification" in said(result)
    assert scratch_names() == names_before


def test_a_restore_that_does_not_match_the_backup_fails_and_leaves_the_database_to_inspect(
    source_db: str, backups: Path, tools: Path
) -> None:
    env = tool_env(backups, tools=tools)
    out = make_backup(env, source_db, backups)
    # Pretend the source had held something else: the digests are changed, the manifest remade,
    # so the backup is intact as a file set but the restored data cannot match what it recorded.
    edit(
        out / "digests.txt",
        (out / "digests.txt").read_text().replace("subject_demo | 2 | ", "subject_demo | 3 | "),
    )
    write_manifest(out)
    into = "medatlas_scratch_mismatch_" + uuid.uuid4().hex[:8]
    try:
        result = run_tool(env, "restore-check", str(out), "--into", into)
        text = said(result)
        assert result.returncode == 1, text
        assert "RESULT: FAIL" in text
        assert "the restored data differs" in text
        oid = database_oid(into)
        assert oid is not None  # left in place, not dropped
        assert f"{into} (oid {oid}) was LEFT IN PLACE" in text
        assert "dropdb" in text
    finally:
        oid = database_oid(into)
        if oid is not None:
            drop_scratch(into, oid)


def test_a_restore_check_refuses_a_backup_from_another_major_version(
    source_db: str, backups: Path, tools: Path
) -> None:
    env = tool_env(backups, tools=tools)
    out = make_backup(env, source_db, backups)
    info = (out / "backup.info").read_text()
    edit(
        out / "backup.info",
        "\n".join(
            "server_version_num=140010" if line.startswith("server_version_num=") else line
            for line in info.splitlines()
        )
        + "\n",
    )
    write_manifest(out)
    names_before = scratch_names()
    result = run_tool(env, "restore-check", str(out), "--into", "medatlas_scratch_never_made")
    assert result.returncode == 1
    assert "made on PostgreSQL major version 14" in said(result)
    assert scratch_names() == names_before


def test_it_will_not_drop_a_database_that_is_no_longer_the_one_it_made(
    source_db: str, backups: Path, tools: Path, tmp_path: Path
) -> None:
    """If the name now points at another database, the tool says so and drops nothing."""
    env_plain = tool_env(backups, tools=tools)
    out = make_backup(env_plain, source_db, backups)
    swapper = tmp_path / "swapper"
    swapper.mkdir()
    (swapper / "psql").symlink_to(tools / "psql")
    (swapper / "pg_dump").symlink_to(tools / "pg_dump")
    (swapper / "pg_restore").write_text(
        "#!/bin/sh\n"
        'case "$1" in --version) exec "$STUB_REAL/pg_restore" --version;; esac\n'
        'prev=""; name=""\n'
        'for a in "$@"; do if [ "$prev" = "--dbname" ]; then name="$a"; fi; prev="$a"; done\n'
        '"$STUB_REAL/psql" -X -q -h "$STUB_HOST" -p "$STUB_PORT" -U "$STUB_USER" --no-password '
        '-d postgres -c "DROP DATABASE \\"$name\\"" '
        '-c "CREATE DATABASE \\"$name\\" TEMPLATE template0" >/dev/null\n'
        'exec "$STUB_REAL/pg_restore" "$@"\n'
    )
    (swapper / "pg_restore").chmod(0o755)
    stub = {
        "STUB_REAL": str(tools),
        "STUB_HOST": PARTS.hostname or "127.0.0.1",
        "STUB_PORT": str(PARTS.port),
        "STUB_USER": PARTS.username or "medatlas",
    }
    env = tool_env(backups, tools=swapper, extra=stub)
    into = "medatlas_scratch_swapped_" + uuid.uuid4().hex[:8]
    try:
        result = run_tool(env, "restore-check", str(out), "--into", into)
        text = said(result)
        assert result.returncode == 1, text
        assert "NOT DROPPED" in text
        assert "is not the one this run created" in text
        assert "dropped after its identity" not in text
        assert database_oid(into) is not None
    finally:
        oid = database_oid(into)
        if oid is not None:
            drop_scratch(into, oid)


def test_restore_check_opens_a_writing_session_only_on_the_maintenance_database(
    source_db: str, backups: Path, tools: Path, tmp_path: Path
) -> None:
    env = tool_env(backups, tools=tools)
    out = make_backup(env, source_db, backups)
    log = tmp_path / "psql.log"
    spy = tmp_path / "spy"
    spy.mkdir()
    for name in ("pg_dump", "pg_restore"):
        (spy / name).symlink_to(tools / name)
    (spy / "psql").write_text(
        f'#!/bin/sh\ncase "$1" in --version) exec {tools / "psql"} "$@";; esac\n'
        f'echo "$PGOPTIONS|$*" >> {log}\nexec {tools / "psql"} "$@"\n'
    )
    (spy / "psql").chmod(0o755)
    into = "medatlas_scratch_spy_" + uuid.uuid4().hex[:8]
    result = run_tool(tool_env(backups, tools=spy), "restore-check", str(out), "--into", into)
    assert result.returncode == 0, said(result)
    writers = [
        line
        for line in log.read_text().splitlines()
        if "default_transaction_read_only=on" not in line
    ]
    assert len(writers) == 2  # CREATE DATABASE and DROP DATABASE
    assert all(" -d postgres " in line for line in writers), writers


def test_a_database_error_is_reported_as_status_1_and_leaves_a_marked_directory(
    source_db: str, backups: Path, tools: Path, tmp_path: Path
) -> None:
    failing = tmp_path / "failing"
    failing.mkdir()
    for name in ("pg_dump", "pg_restore"):
        (failing / name).symlink_to(tools / name)
    # psql works for the maintenance database and fails (status 3, as psql does) on the source.
    (failing / "psql").write_text(
        "#!/bin/sh\n"
        'prev=""\n'
        'for a in "$@"; do\n'
        '  if [ "$prev" = "-d" ] && [ "$a" = "$STUB_FAIL_ON" ]; then echo "boom" >&2; exit 3; fi\n'
        '  prev="$a"\n'
        "done\n"
        f'exec {tools / "psql"} "$@"\n'
    )
    (failing / "psql").chmod(0o755)
    env = tool_env(backups, tools=failing, extra={"STUB_FAIL_ON": source_db})
    out = backups / "b"
    result = run_tool(env, "backup", "--database", source_db, "--out", str(out), "--no-storage")
    assert result.returncode == 1, said(result)  # not psql's 3
    assert "boom" in said(result)
    assert "backup INCOMPLETE" in said(result)
    assert (out / "INCOMPLETE").exists()


def test_a_restored_schema_that_differs_fails_even_when_the_data_agrees(
    source_db: str, backups: Path, tools: Path
) -> None:
    env = tool_env(backups, tools=tools)
    out = make_backup(env, source_db, backups)
    schema = (out / "schema.txt").read_text()
    assert "index | fact_demo | fact_demo_subject_idx" in schema
    edit(
        out / "schema.txt", schema.replace("fact_demo_subject_idx", "an_index_that_was_never_there")
    )
    write_manifest(out)
    into = "medatlas_scratch_schema_" + uuid.uuid4().hex[:8]
    try:
        result = run_tool(env, "restore-check", str(out), "--into", into)
        text = said(result)
        assert result.returncode == 1, text
        assert "the restored schema differs" in text
        assert "the restored data differs" not in text  # the data did match
        assert database_oid(into) is not None
    finally:
        oid = database_oid(into)
        if oid is not None:
            drop_scratch(into, oid)
