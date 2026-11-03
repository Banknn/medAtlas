"""An explicit opt-in before a command writes to a database by itself (ADR-0025 D14, O-5).

A command that makes and fills data in a database without a request from a person (the retrieval
evaluation, which makes subjects and documents and writes blobs) asks this module before anything
is opened: no connection pool, no directory, no file. The default is to refuse. Two things must be
true, and both are checked first:

- The database. Its name, as libpq reads it from the URL, is in the evaluation namespace
  (`medatlas_eval_` and at least one more character), is not one of the names that are always
  refused, and `MEDATLAS_CONFIRM_WRITE_TO_DATABASE` equals it exactly. A prefix match alone is not
  an authorisation: the confirmation is what names the one database, so that a value left in a
  shell for one database does not open another.
- The storage. `MEDATLAS_STORAGE_DIR` is set, is an absolute path, and resolves (symbolic links
  followed) to a place inside the operating system's temporary directory. There is no fallback to
  the default `.local/storage`.

The name is the one libpq reads from the URL (`psycopg.conninfo.conninfo_to_dict` calls libpq's own
parser and connects to nothing), so a percent-encoded name or a `?dbname=` parameter is judged as
the connection would use it. The URL is never shown, and neither is the storage path: an error
names a reason, and the database name only once it is known to be a plain one.

Planning record 6.34 (EV-08) has the Owner's decision on the scope, and 6.36 the Owner's rules for
the names (OQ-1, OQ-2) and the storage (OQ-3).

There is **no override**. D14 spoke of refusing `medatlas` "unless an explicit override is set";
the Owner's rules (OQ-1, ADR-0025 sixth addendum) refuse the names in `DENIED_DATABASES` whatever
is set, and the confirmation only names the one evaluation database that may be written to. The
guard is asked by `eval retrieval` and by no other command (OQ-4), before anything is opened.
"""

import os
import re
import tempfile
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict

CONFIRM_VARIABLE = "MEDATLAS_CONFIRM_WRITE_TO_DATABASE"
STORAGE_VARIABLE = "MEDATLAS_STORAGE_DIR"

# Refused whatever the confirmation says (OQ-1): the development database, the database of the
# M11 run, and PostgreSQL's own. The namespace below excludes them already; this list stays so
# that the rule does not depend on the namespace being what it is today.
DENIED_DATABASES = frozenset({"medatlas", "medatlas_m11_run", "postgres", "template0", "template1"})

# The only names that may be written to (OQ-2). A module constant read when the check runs, so
# that the database tests, whose scratch databases are `medatlas_test_<hex>` (S-7: a namespace of
# its own, which this command never accepts), can name theirs for the length of one test.
EVALUATION_NAMESPACE = "medatlas_eval_"

# Lower-case letters, digits, and underscores, starting with a letter, 63 bytes at most (the
# length PostgreSQL keeps).
_PLAIN_NAME = re.compile(r"[a-z][a-z0-9_]{0,62}")


class WriteGuardError(Exception):
    """The command may not write. `reason` is a fixed code; the message is fixed text."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


def database_name_of(database_url: str) -> str:
    """The database a connection with this URL would open, as libpq reads the URL.

    Raises `WriteGuardError` if there is no URL, libpq cannot read it, or it names no database
    (libpq would then fall back to the user's name or to `PGDATABASE`, which is not a choice made
    in the URL).
    """
    if not database_url.strip():
        raise WriteGuardError("url_missing", "no database URL is set")
    if "\x00" in database_url:
        # libpq reads a C string and would stop at the NUL: the name it saw would not be the text's.
        raise WriteGuardError("url_malformed", "the database URL cannot be read")
    try:
        parts = conninfo_to_dict(database_url)
    except (psycopg.ProgrammingError, ValueError) as error:
        raise WriteGuardError("url_malformed", "the database URL cannot be read") from error
    name = parts.get("dbname")
    if not isinstance(name, str) or not name:
        raise WriteGuardError("name_missing", "the database URL names no database")
    return name


def require_confirmation(database_url: str, confirmation: str | None) -> str:
    """Return the database name if the command may write to it; raise `WriteGuardError` if not.

    The checks run in this order and the first failure ends it: the URL is present and readable,
    it names a database, the name is a plain one, the name is not on the list that is always
    refused, the name is in the evaluation namespace, a confirmation is set, and it equals the
    name exactly (case, spaces, and everything else).
    """
    name = database_name_of(database_url)
    if not _PLAIN_NAME.fullmatch(name):
        raise WriteGuardError(
            "name_unexpected",
            "the database name is not a lower-case identifier of letters, digits, and "
            "underscores (63 at most)",
        )
    if name in DENIED_DATABASES:
        raise WriteGuardError("name_denied", f'"{name}" is never written to by this command')
    if not name.startswith(EVALUATION_NAMESPACE) or name == EVALUATION_NAMESPACE:
        raise WriteGuardError(
            "name_outside_namespace",
            f'"{name}" is not an evaluation database (its name must start with '
            f'"{EVALUATION_NAMESPACE}" and go on)',
        )
    if confirmation is None or confirmation == "":
        raise WriteGuardError(
            "confirmation_missing", f'{CONFIRM_VARIABLE} is not set (database "{name}")'
        )
    if confirmation != name:
        raise WriteGuardError(
            "confirmation_mismatch",
            f'{CONFIRM_VARIABLE} does not equal the name of the database "{name}"',
        )
    return name


def require_scratch_storage(storage_dir: str | None) -> Path:
    """Return the resolved directory the command may write blobs to; raise `WriteGuardError` if not.

    `storage_dir` is the text of `MEDATLAS_STORAGE_DIR` as it was given (`None` or empty when it was
    not set: the default `.local/storage` is not a fallback here). It must be an absolute path,
    which is not expanded (`~` is a relative name), and once symbolic links and `..` are resolved
    it must lie inside the operating system's temporary directory, also resolved, and not be that
    directory itself. It need not exist, and nothing is created: an existing path must be a
    directory. The caller uses the returned path, not the text, so that what was checked is what
    is written to (a link changed after the check is not guarded against).
    """
    if storage_dir is None or storage_dir == "":
        raise WriteGuardError(
            "storage_missing", f"{STORAGE_VARIABLE} is not set (there is no default for this)"
        )
    if "\x00" in storage_dir:
        raise WriteGuardError("storage_malformed", f"{STORAGE_VARIABLE} cannot be read as a path")
    if not os.path.isabs(storage_dir):
        raise WriteGuardError("storage_not_absolute", f"{STORAGE_VARIABLE} is not an absolute path")
    try:
        root = Path(tempfile.gettempdir()).resolve()
        resolved = Path(storage_dir).resolve()
    except (OSError, RuntimeError, ValueError) as error:
        raise WriteGuardError(
            "storage_malformed", f"{STORAGE_VARIABLE} or the temporary directory cannot be resolved"
        ) from error
    if len(root.parts) < 2:
        raise WriteGuardError(
            "temp_root_unusable",
            "the operating system's temporary directory is the filesystem root",
        )
    if resolved == root or not resolved.is_relative_to(root):
        raise WriteGuardError(
            "storage_outside_temp",
            f"{STORAGE_VARIABLE} does not resolve to a place inside the operating system's "
            "temporary directory",
        )
    try:
        if resolved.exists() and not resolved.is_dir():
            raise WriteGuardError(
                "storage_not_directory",
                f"{STORAGE_VARIABLE} names something that is not a directory",
            )
    except OSError as error:
        raise WriteGuardError(
            "storage_malformed", f"{STORAGE_VARIABLE} cannot be examined"
        ) from error
    return resolved
