"""The write guard of the retrieval evaluation (ADR-0025 D14, O-5; planning record 6.34 and 6.36).

No test here opens a connection or makes a storage directory: the URLs name a closed port or a host
that does not exist, and the tests that go through `main` replace every way the command could open
a pool, a connection, a blob store, or an evaluation batch with a function that fails the test, and
then check that none was called and that the storage path was not made. The operating system's
temporary directory is replaced by a directory under `tmp_path`, so the tests do not depend on
where pytest puts its files.
"""

import argparse
import ast
import inspect
import os
import re
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import psycopg
import pytest

from medatlas import __main__ as cli
from medatlas.ai.client.fake_embedder import FakeEmbedder
from medatlas.document.service import parse_service
from medatlas.evaluation.service import retrieval_eval
from medatlas.extraction.service import golden_eval
from medatlas.platform import write_guard
from medatlas.platform.config import DEFAULT_STORAGE_DIR, Settings
from medatlas.platform.write_guard import (
    CONFIRM_VARIABLE,
    DENIED_DATABASES,
    EVALUATION_NAMESPACE,
    STORAGE_VARIABLE,
    WriteGuardError,
    database_name_of,
    require_confirmation,
    require_scratch_storage,
)
from medatlas.processing.service import worker_service
from medatlas.search.service import chunk_service, embed_stage, preparation
from medatlas.synthetic.service import batch_service

PASSWORD = "pw-never-shown-9f3"
EVAL_DB = "medatlas_eval_m12"
URL = f"postgresql://someone:{PASSWORD}@127.0.0.1:1/{EVAL_DB}"
LONGEST = EVALUATION_NAMESPACE + "b" * (63 - len(EVALUATION_NAMESPACE))
REPO = Path(__file__).resolve().parents[3]


def _reason(url: str, confirmation: str | None) -> str:
    with pytest.raises(WriteGuardError) as refused:
        require_confirmation(url, confirmation)
    assert PASSWORD not in str(refused.value)
    assert "127.0.0.1" not in str(refused.value)
    return refused.value.reason


def test_the_variables_are_the_ones_the_owner_named() -> None:
    assert CONFIRM_VARIABLE == "MEDATLAS_CONFIRM_WRITE_TO_DATABASE"
    assert STORAGE_VARIABLE == "MEDATLAS_STORAGE_DIR"
    assert EVALUATION_NAMESPACE == "medatlas_eval_"  # OQ-2
    assert set(DENIED_DATABASES) == {  # OQ-1
        "medatlas",
        "medatlas_m11_run",
        "postgres",
        "template0",
        "template1",
    }


# --- what is accepted ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "confirmation"),
    [
        (URL, EVAL_DB),
        ("postgresql://u@h/medatlas_eval_0123456789ab", "medatlas_eval_0123456789ab"),
        ("postgres://u@h:5432/medatlas_eval_x", "medatlas_eval_x"),
        ("postgresql://u@h1:1,h2:2/medatlas_eval_x", "medatlas_eval_x"),
        ("postgresql://u@h/%6Dedatlas_eval_x", "medatlas_eval_x"),  # a percent-encoded name
        ("postgresql://u@h/other?dbname=medatlas_eval_x", "medatlas_eval_x"),  # libpq: it wins
        (f"postgresql://u@h/{LONGEST}", LONGEST),  # 63 characters, the longest kept
    ],
)
def test_a_confirmation_equal_to_the_name_the_url_gives_lets_the_command_go_on(
    url: str, confirmation: str
) -> None:
    assert len(confirmation) <= 63
    assert require_confirmation(url, confirmation) == confirmation


# --- the URL ------------------------------------------------------------------------------------


@pytest.mark.parametrize("url", ["", "   ", "\n"])
def test_no_url_is_refused(url: str) -> None:
    assert _reason(url, EVAL_DB) == "url_missing"


@pytest.mark.parametrize(
    "url",
    [
        "not a url",
        "postgresql://u@h/db?foo",  # a parameter with no value
        "postgresql://u@h/db?badkey=1",  # a parameter libpq does not know
        "postgresql://u@[::1/db",  # an unterminated address
        "postgresql://u@h/db%zz",  # a bad percent escape
        f"postgresql://u@h/{EVAL_DB}\x00x",  # libpq would stop at the NUL
    ],
)
def test_a_url_that_cannot_be_read_is_refused(url: str) -> None:
    assert _reason(url, EVAL_DB) == "url_malformed"


@pytest.mark.parametrize(
    "url",
    [
        f"postgresql://u@h/{EVAL_DB}%00x",  # a NUL written as an escape: libpq itself refuses it
        f"postgresql://u@h/%00{EVAL_DB}",
        f"postgresql://u:p%00w@h/{EVAL_DB}",
        f"postgresql://u@h/{EVAL_DB}?application_name=a%00b",
    ],
)
def test_a_url_with_an_escaped_nul_anywhere_is_refused(url: str) -> None:
    assert _reason(url, EVAL_DB) == "url_malformed"
    # nor does the name cut off at the NUL, which some other parser might read, open anything
    assert _reason(url, f"{EVAL_DB}x") == "url_malformed"


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://u@h",
        "postgresql://u@h/",
        "postgresql://u@h:5432",
        "postgresql://u@h/db?dbname=",  # libpq would then use the user's name
    ],
)
def test_a_url_that_names_no_database_is_refused_even_if_the_user_name_would_fit(url: str) -> None:
    """libpq falls back to the user's name or PGDATABASE; that is not a choice made in the URL."""
    assert _reason(url, "u") == "name_missing"


# --- the name: its shape, the names that are never written to, and the namespace ----------------


@pytest.mark.parametrize(
    "name",
    [
        "Medatlas",  # upper case
        "MEDATLAS_EVAL_M12",
        "Medatlas_eval_m12",
        "1scratch",  # starts with a digit
        "_scratch",
        "a%20b",  # a space
        "a-b",  # a hyphen
        "a.b",
        "a" + "b" * 63,  # 64 characters
        "medatlas_eval_" + "b" * 50,  # in the namespace and 64 characters
        "caf%C3%A9",  # not ASCII
    ],
)
def test_a_name_that_is_not_a_plain_lower_case_identifier_is_refused_even_if_confirmed(
    name: str,
) -> None:
    url = f"postgresql://u@h/{name}"
    decoded = database_name_of(url)
    assert _reason(url, decoded) == "name_unexpected"


@pytest.mark.parametrize("name", sorted(DENIED_DATABASES))
@pytest.mark.parametrize("confirmation", [None, "", "other", "match"])
def test_the_denied_databases_are_refused_whatever_the_confirmation_is(
    name: str, confirmation: str | None
) -> None:
    """OQ-1: no confirmation overrides the list, the right one included."""
    given = name if confirmation == "match" else confirmation
    assert _reason(f"postgresql://u@h/{name}", given) == "name_denied"


@pytest.mark.parametrize("name", sorted(DENIED_DATABASES))
def test_a_denied_name_is_refused_by_a_percent_encoded_url_and_by_a_dbname_parameter_too(
    name: str,
) -> None:
    encoded = "%" + format(ord(name[0]), "02X") + name[1:]
    assert _reason(f"postgresql://u@h/{encoded}", name) == "name_denied"
    assert _reason(f"postgresql://u@h/{EVAL_DB}?dbname={name}", name) == "name_denied"


@pytest.mark.parametrize(
    "name",
    [
        "scratch_1",
        "medatlas_test_0123456789ab",  # the name the test harness gives its databases
        "medatlas_evaluation",  # begins with the same letters, not with the namespace
        "medatlas_eval",  # the namespace without its last underscore
        "xmedatlas_eval_m12",
        "eval_medatlas_eval_m12",
        "medatlas_m12_eval_x",
        "medatlas_",
        "medatlas_eval_",  # the namespace and nothing after it
    ],
)
def test_a_name_outside_the_evaluation_namespace_is_refused_even_if_confirmed(name: str) -> None:
    assert _reason(f"postgresql://u@h/{name}", name) == "name_outside_namespace"


def test_a_prefix_match_alone_is_not_an_authorisation() -> None:
    """OQ-2: the name is in the namespace; without the exact confirmation the command refuses."""
    assert _reason(URL, None) == "confirmation_missing"
    assert _reason(URL, "") == "confirmation_missing"
    assert _reason(URL, EVALUATION_NAMESPACE) == "confirmation_mismatch"
    assert _reason(URL, EVAL_DB[:-1]) == "confirmation_mismatch"
    assert _reason(URL, EVAL_DB + "_2") == "confirmation_mismatch"
    assert _reason(URL, "medatlas_eval_other") == "confirmation_mismatch"


def test_the_namespace_is_read_when_the_check_runs_and_the_denied_list_does_not_depend_on_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The database tests name their own namespace (`medatlas_test_`); the list still holds."""
    monkeypatch.setattr(write_guard, "EVALUATION_NAMESPACE", "medatlas_test_")
    assert require_confirmation("postgresql://u@h/medatlas_test_ab", "medatlas_test_ab")
    assert _reason(URL, EVAL_DB) == "name_outside_namespace"
    for namespace in ("", "medatlas", "post", "template"):
        monkeypatch.setattr(write_guard, "EVALUATION_NAMESPACE", namespace)
        for name in DENIED_DATABASES:
            assert _reason(f"postgresql://u@h/{name}", name) == "name_denied"


def test_the_name_is_judged_before_the_confirmation_is_looked_at() -> None:
    assert _reason("postgresql://u@h/Medatlas", None) == "name_unexpected"
    assert _reason("postgresql://u@h/postgres", None) == "name_denied"
    assert _reason("postgresql://u@h/postgres", "other") == "name_denied"
    assert _reason("postgresql://u@h/scratch_1", None) == "name_outside_namespace"


# --- the confirmation ---------------------------------------------------------------------------


@pytest.mark.parametrize("confirmation", [None, ""])
def test_no_confirmation_is_refused(confirmation: str | None) -> None:
    assert _reason(URL, confirmation) == "confirmation_missing"


@pytest.mark.parametrize(
    "confirmation",
    [
        "other_database",
        "Medatlas_Eval_M12",  # case matters
        f" {EVAL_DB}",  # nothing is trimmed
        f"{EVAL_DB} ",
        f"{EVAL_DB}\n",
        EVAL_DB + "_x",  # a longer name
        EVAL_DB[:-1],  # a prefix
        "true",  # an assent is not a name
        "1",
        "yes",
        "*",
        "medatlas",  # the name of another database
    ],
)
def test_a_confirmation_that_is_not_exactly_the_name_is_refused(confirmation: str) -> None:
    assert _reason(URL, confirmation) == "confirmation_mismatch"


def test_the_name_libpq_reads_decides_not_the_text_before_the_parameter() -> None:
    url = f"postgresql://u@h/{EVAL_DB}?dbname=medatlas_eval_other"
    assert _reason(url, EVAL_DB) == "confirmation_mismatch"
    assert require_confirmation(url, "medatlas_eval_other") == "medatlas_eval_other"


def test_a_percent_encoded_development_name_is_not_a_way_around_the_list() -> None:
    assert _reason("postgresql://u@h/%6Dedatlas", EVAL_DB) == "name_denied"


def test_a_refusal_names_the_database_only_once_it_is_known_to_be_a_plain_one() -> None:
    with pytest.raises(WriteGuardError) as refused:
        require_confirmation(URL, "other_database")
    assert EVAL_DB in str(refused.value)
    with pytest.raises(WriteGuardError) as odd:
        require_confirmation("postgresql://u@h/Odd%0AName", "x")
    assert "Odd" not in str(odd.value)


# --- the storage (OQ-3) -------------------------------------------------------------------------


@pytest.fixture
def os_temp(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A directory standing in for the operating system's temporary directory."""
    root = tmp_path / "os-temp"
    root.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(root))
    return root


def _storage_reason(value: str | None) -> str:
    with pytest.raises(WriteGuardError) as refused:
        require_scratch_storage(value)
    return refused.value.reason


@pytest.mark.parametrize("value", [None, ""])
def test_storage_that_is_not_set_is_refused_and_there_is_no_default(
    os_temp: Path, value: str | None
) -> None:
    assert _storage_reason(value) == "storage_missing"


def test_the_default_storage_directory_is_not_a_fallback(os_temp: Path) -> None:
    assert _storage_reason(str(DEFAULT_STORAGE_DIR)) == "storage_outside_temp"
    # and it is the one Settings falls back to when the variable is not set
    settings = Settings.from_env({"MEDATLAS_DATABASE_URL": URL})
    assert settings.storage_dir == DEFAULT_STORAGE_DIR
    assert settings.storage_dir_given is None


def test_storage_with_a_nul_is_refused(os_temp: Path) -> None:
    assert _storage_reason(str(os_temp / "a") + "\x00/b") == "storage_malformed"


@pytest.mark.parametrize(
    "value", ["storage", "./storage", "../storage", ".local/storage", "~/storage", "~", "."]
)
def test_storage_that_is_not_an_absolute_path_is_refused(os_temp: Path, value: str) -> None:
    assert _storage_reason(value) == "storage_not_absolute"


def test_storage_outside_the_temporary_directory_is_refused(os_temp: Path) -> None:
    outside = os_temp.parent / "elsewhere"
    assert _storage_reason(str(outside)) == "storage_outside_temp"
    assert _storage_reason(str(outside / "storage")) == "storage_outside_temp"
    assert _storage_reason(str(os_temp.parent)) == "storage_outside_temp"
    assert _storage_reason("/") == "storage_outside_temp"
    assert _storage_reason(str(Path.home())) == "storage_outside_temp"


def test_the_temporary_directory_itself_is_not_a_storage_directory(os_temp: Path) -> None:
    for value in (str(os_temp), f"{os_temp}/", f"{os_temp}/.", f"{os_temp}/sub/.."):
        assert _storage_reason(value) == "storage_outside_temp", value


def test_a_sibling_whose_name_begins_like_the_temporary_directory_is_outside_it(
    os_temp: Path,
) -> None:
    sibling = Path(str(os_temp) + "-2") / "storage"
    assert _storage_reason(str(sibling)) == "storage_outside_temp"


def test_dot_dot_is_resolved_not_trusted(os_temp: Path) -> None:
    assert _storage_reason(f"{os_temp}/a/../../elsewhere/storage") == "storage_outside_temp"
    assert require_scratch_storage(f"{os_temp}/a/../storage") == os_temp.resolve() / "storage"


def test_a_symbolic_link_out_of_the_temporary_directory_is_followed_and_refused(
    os_temp: Path,
) -> None:
    outside = os_temp.parent / "outside"
    outside.mkdir()
    (os_temp / "link").symlink_to(outside, target_is_directory=True)
    assert _storage_reason(str(os_temp / "link")) == "storage_outside_temp"
    assert _storage_reason(str(os_temp / "link" / "storage")) == "storage_outside_temp"
    # a link that is not made yet to a place that is not there is followed as far as it goes
    (os_temp / "dangling").symlink_to(os_temp.parent / "not-yet", target_is_directory=True)
    assert _storage_reason(str(os_temp / "dangling" / "storage")) == "storage_outside_temp"
    assert list(outside.iterdir()) == []


def test_a_symbolic_link_inside_the_temporary_directory_gives_its_target(os_temp: Path) -> None:
    real = os_temp / "real"
    real.mkdir()
    (os_temp / "alias").symlink_to(real, target_is_directory=True)
    assert require_scratch_storage(str(os_temp / "alias" / "storage")) == real.resolve() / "storage"


def test_a_temporary_directory_that_is_itself_a_link_is_compared_resolved(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """On macOS `/var` is a link to `/private/var`: both sides are resolved before comparing."""
    real = tmp_path / "real-temp"
    real.mkdir()
    link = tmp_path / "linked-temp"
    link.symlink_to(real, target_is_directory=True)
    monkeypatch.setattr(tempfile, "tempdir", str(link))
    assert require_scratch_storage(str(link / "storage")) == real.resolve() / "storage"
    assert require_scratch_storage(str(real / "storage")) == real.resolve() / "storage"


def test_a_file_is_not_a_storage_directory(os_temp: Path) -> None:
    (os_temp / "file").write_text("x", encoding="utf-8")
    assert _storage_reason(str(os_temp / "file")) == "storage_not_directory"


def test_a_filesystem_root_as_the_temporary_directory_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tempfile, "tempdir", "/")
    assert _storage_reason("/storage") == "temp_root_unusable"


def test_a_path_inside_the_temporary_directory_is_accepted_and_nothing_is_made(
    os_temp: Path,
) -> None:
    wanted = os_temp / "a" / "b"
    assert require_scratch_storage(str(wanted)) == wanted.resolve()
    assert not (os_temp / "a").exists()
    assert list(os_temp.iterdir()) == []
    (os_temp / "existing").mkdir()
    assert require_scratch_storage(str(os_temp / "existing")) == (os_temp / "existing").resolve()


def test_the_real_temporary_directory_is_what_is_used_when_nothing_replaces_it() -> None:
    inside = os.path.join(tempfile.gettempdir(), f"medatlas-eval-never-made-{uuid4().hex}")
    assert require_scratch_storage(inside) == Path(inside).resolve()
    assert not Path(inside).exists()


def test_a_storage_refusal_never_shows_the_path(os_temp: Path) -> None:
    secret = "secret-directory-name-7c1"
    for value in (str(os_temp.parent / secret), f"{secret}/x", str(os_temp / secret) + "\x00"):
        with pytest.raises(WriteGuardError) as refused:
            require_scratch_storage(value)
        assert secret not in str(refused.value)
        assert str(os_temp.parent) not in str(refused.value)


# --- the settings -------------------------------------------------------------------------------


def test_the_settings_are_read_from_the_environment_and_are_unset_by_default() -> None:
    base = {"MEDATLAS_DATABASE_URL": URL}
    assert Settings.from_env(base).confirm_write_to_database is None
    assert Settings.from_env({**base, CONFIRM_VARIABLE: ""}).confirm_write_to_database is None
    given = Settings.from_env({**base, CONFIRM_VARIABLE: EVAL_DB})
    assert given.confirm_write_to_database == EVAL_DB
    assert Settings.from_env(base).storage_dir_given is None
    assert Settings.from_env({**base, STORAGE_VARIABLE: ""}).storage_dir_given is None
    text = "/some/dir/../x"
    from_text = Settings.from_env({**base, STORAGE_VARIABLE: text})
    assert from_text.storage_dir_given == text  # as written, not normalised
    assert from_text.storage_dir == Path(text)


# --- the command: nothing is opened until the guard has said yes --------------------------------


class _CalledError(AssertionError):
    pass


@pytest.fixture
def tripwires(monkeypatch: pytest.MonkeyPatch, os_temp: Path) -> list[str]:
    """Replace everything the command could open or write with a function that fails the test.

    The list is the names that were called; the tests also expect the exception not to be raised.
    """
    called: list[str] = []

    def trip(name: str) -> Any:
        def fail(*_args: Any, **_kwargs: Any) -> Any:
            called.append(name)
            raise _CalledError(name)

        return fail

    monkeypatch.setattr(psycopg.Connection, "connect", classmethod(trip("psycopg connect")))
    monkeypatch.setattr(cli, "_open_database", trip("_open_database"))
    monkeypatch.setattr(cli, "Database", trip("Database"))
    monkeypatch.setattr(cli, "BlobStore", trip("BlobStore"))
    monkeypatch.setattr(batch_service, "generate_batch", trip("generate_batch"))
    monkeypatch.setattr(preparation, "prepare", trip("prepare"))
    monkeypatch.setattr(retrieval_eval, "evaluate", trip("evaluate"))
    monkeypatch.setattr(worker_service, "run_next", trip("run_next"))
    monkeypatch.setattr(worker_service, "run_forever", trip("run_forever"))
    monkeypatch.setattr(Path, "mkdir", trip("Path.mkdir"))
    monkeypatch.setattr(os, "makedirs", trip("os.makedirs"))
    monkeypatch.setattr(os, "mkdir", trip("os.mkdir"))
    monkeypatch.setattr(tempfile, "mkdtemp", trip("tempfile.mkdtemp"))
    monkeypatch.setattr(embed_stage, "start_embed", trip("embed_stage.start_embed"))
    monkeypatch.setattr(embed_stage, "make_stage", trip("embed_stage.make_stage"))
    monkeypatch.setattr(cli, "FakeEmbedder", trip("FakeEmbedder"))
    monkeypatch.setattr(cli, "configure_logging", lambda *_args, **_kwargs: None)
    monkeypatch.setenv(STORAGE_VARIABLE, str(os_temp / "storage"))
    monkeypatch.delenv(CONFIRM_VARIABLE, raising=False)
    return called


def _run(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    url: str,
    confirmation: str | None,
    storage: str | None = None,
    methods: str | None = None,
) -> int:
    monkeypatch.setenv("MEDATLAS_DATABASE_URL", url)
    if confirmation is not None:
        monkeypatch.setenv(CONFIRM_VARIABLE, confirmation)
    if storage is not None:
        monkeypatch.setenv(STORAGE_VARIABLE, storage)
    # The file does not exist, so a command that went past the guard would stop at reading it.
    golden = ["--golden-file", str(tmp_path / "no-such-file.json")]
    return cli.main(["eval", "retrieval", *golden, *(["--methods", methods] if methods else [])])


@pytest.mark.parametrize(
    ("url", "confirmation", "said"),
    [
        (URL, None, "is not set"),
        (URL, "other_database", "does not equal"),
        (URL, EVAL_DB.upper(), "does not equal"),
        (URL, EVALUATION_NAMESPACE, "does not equal"),  # a prefix is not a name
        ("postgresql://u:pw@127.0.0.1:1/Medatlas", "Medatlas", "lower-case identifier"),
        ("postgresql://u:pw@127.0.0.1:1/postgres", "postgres", "never written to"),
        ("postgresql://u:pw@127.0.0.1:1/medatlas", "medatlas", "never written to"),
        ("postgresql://u:pw@127.0.0.1:1/medatlas_m11_run", "medatlas_m11_run", "never written to"),
        ("postgresql://u:pw@127.0.0.1:1/scratch_1", "scratch_1", "not an evaluation database"),
        ("postgresql://u:pw@127.0.0.1:1/medatlas_test_ab", "medatlas_test_ab", "not an evaluation"),
        ("postgresql://u:pw@127.0.0.1:1", "u", "names no database"),
        ("postgresql://u:pw@127.0.0.1:1/db?foo", "db", "cannot be read"),
    ],
)
def test_the_command_refuses_a_database_before_it_reads_opens_or_writes_anything(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    os_temp: Path,
    capsys: pytest.CaptureFixture[str],
    tripwires: list[str],
    url: str,
    confirmation: str | None,
    said: str,
) -> None:
    assert _run(monkeypatch, tmp_path, url, confirmation) == 2
    err = capsys.readouterr().err
    assert "refusing to write" in err
    assert said in err
    assert CONFIRM_VARIABLE in err
    assert EVALUATION_NAMESPACE in err  # the hint says what would be accepted
    assert "cannot read golden file" not in err  # the guard came first
    assert PASSWORD not in err
    assert ":pw@" not in err
    assert "127.0.0.1" not in err
    assert tripwires == []
    assert not (os_temp / "storage").exists()


def test_a_confirmed_development_database_is_refused_by_the_command(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    tripwires: list[str],
) -> None:
    """OQ-1 end to end: the value that would have opened `medatlas` before does not now."""
    url = "postgresql://u:pw@127.0.0.1:1/medatlas"
    assert _run(monkeypatch, tmp_path, url, "medatlas") == 2
    assert "refusing to write" in capsys.readouterr().err
    assert tripwires == []


def test_the_command_refuses_unset_storage_with_no_fallback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    os_temp: Path,
    capsys: pytest.CaptureFixture[str],
    tripwires: list[str],
) -> None:
    monkeypatch.delenv(STORAGE_VARIABLE)
    assert _run(monkeypatch, tmp_path, URL, EVAL_DB) == 2
    err = capsys.readouterr().err
    assert "refusing to write" in err
    assert f"{STORAGE_VARIABLE} is not set" in err
    assert "cannot read golden file" not in err
    assert tripwires == []


def test_the_command_refuses_storage_outside_the_temporary_directory(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    os_temp: Path,
    capsys: pytest.CaptureFixture[str],
    tripwires: list[str],
) -> None:
    outside = tmp_path / "elsewhere" / "storage"
    link = os_temp / "link"
    link.symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    cases = [
        (str(outside), "does not resolve to a place inside"),
        (str(os_temp), "does not resolve to a place inside"),
        (str(link / "storage"), "does not resolve to a place inside"),
        ("relative/storage", "not an absolute path"),
        (str(DEFAULT_STORAGE_DIR), "does not resolve to a place inside"),
    ]
    for value, said in cases:
        assert _run(monkeypatch, tmp_path, URL, EVAL_DB, storage=value) == 2, value
        err = capsys.readouterr().err
        assert "refusing to write" in err
        assert said in err, value
        assert STORAGE_VARIABLE in err
        assert "cannot read golden file" not in err
        assert str(tmp_path) not in err  # the path is not shown
    assert tripwires == []
    assert not outside.exists()
    assert not (tmp_path / "elsewhere").exists()


def test_the_database_is_judged_before_the_storage(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    tripwires: list[str],
) -> None:
    assert _run(monkeypatch, tmp_path, URL, None, storage="relative") == 2
    err = capsys.readouterr().err
    assert "is not set (database" in err
    assert "absolute" not in err.splitlines()[0]


def test_a_matching_confirmation_and_a_scratch_storage_let_the_command_go_on_one_step(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    os_temp: Path,
    capsys: pytest.CaptureFixture[str],
    tripwires: list[str],
) -> None:
    assert _run(monkeypatch, tmp_path, URL, EVAL_DB) == 1
    err = capsys.readouterr().err
    assert "refusing to write" not in err
    assert "cannot read golden file" in err  # the next step, which fails before any database
    assert tripwires == []
    assert not (os_temp / "storage").exists()


def test_the_guard_sits_before_the_first_thing_the_command_does() -> None:
    body = inspect.getsource(cli._eval_retrieval)
    for guard in ("require_confirmation(", "require_scratch_storage("):
        at = body.index(guard)
        for later in ("read_golden_file(", "_open_database(", "BlobStore(", "generate_batch("):
            assert at < body.index(later), (guard, later)
    assert body.index("require_confirmation(") < body.index("require_scratch_storage(")


def test_the_command_writes_blobs_where_the_guard_resolved_and_never_to_the_setting() -> None:
    """What was checked is what is written to; `settings.storage_dir` has the default fallback."""
    body = inspect.getsource(cli._eval_retrieval)
    assert "BlobStore(storage_dir)" in body
    assert re.search(r"settings\.storage_dir(?!_given)", body) is None


def test_only_the_retrieval_evaluation_asks_the_guard() -> None:
    """OQ-4: the scope stays `eval retrieval` for M12. The other commands are not guarded."""
    tree = ast.parse(inspect.getsource(cli))
    guarded = {
        function.name
        for function in ast.walk(tree)
        if isinstance(function, ast.FunctionDef)
        for call in ast.walk(function)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Name)
        and call.func.id in {"require_confirmation", "require_scratch_storage"}
    }
    assert guarded == {"_eval_retrieval"}


def test_the_help_of_the_command_says_what_it_needs(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["eval", "--help"])
    assert stopped.value.code == 0
    text = " ".join(capsys.readouterr().out.split())
    assert f"{EVALUATION_NAMESPACE}*" in text
    assert CONFIRM_VARIABLE in text
    assert STORAGE_VARIABLE in text
    assert "temporary directory" in text


@pytest.mark.parametrize("path", ["README.md", "Makefile", ".env.example", "docs/EVALUATION.md"])
def test_the_places_that_tell_a_person_how_to_run_the_command_say_the_same_things(
    path: str,
) -> None:
    """The documents are read as text: the rules must be named where the command is described."""
    text = " ".join((REPO / path).read_text(encoding="utf-8").split())
    for needed in (EVALUATION_NAMESPACE, CONFIRM_VARIABLE, STORAGE_VARIABLE):
        assert needed in text, (path, needed)


# --- the worker path: what the command reaches, so that a change to it is noticed ---------------


def test_the_command_reaches_the_embed_stage_only_for_a_method_that_searches_by_meaning() -> None:
    """EV-08, OQ-4: the worker is out of scope unless the command invokes it. It runs `run_next`
    (the function the `worker` command loops on) in its own process. By default `prepare` has the
    `parse` and `chunk` handlers and no other; the `embed` handler is added only when an embedder
    is passed, and the command passes one only for `--methods semantic` or `hybrid`. It never runs
    `run_forever`, the `worker` command, or the `extract` or `normalize` stage. If a later step
    adds another stage or another way in, this test fails and the Owner is told before the scope
    grows (planning record 6.36)."""
    prepare = inspect.getsource(preparation.prepare)
    assert '"parse": parse_service.stage_handler(store)' in prepare
    assert '"chunk": chunk_service.stage_handler()' in prepare
    assert prepare.count("stage_handler(") == 2
    before, found, after = prepare.partition("if embedder is not None:")
    assert found
    assert "embed_stage" not in before  # not reached unless an embedder is given
    assert after.count("embed_stage.make_stage(embedder)") == 1
    stages = set(re.findall(r'"(\w+)": \w+\.', before)) | set(
        re.findall(r'handlers\["(\w+)"\]', after)
    )
    assert stages == {"parse", "chunk", "embed"}  # the Owner's list of 2026-11-03, and no other
    for other in ("extract", "normalize", "run_forever"):
        assert other not in prepare
    command = inspect.getsource(cli._eval_retrieval)
    assert "run_forever" not in command
    assert "_worker(" not in command
    assert 'embedder = FakeEmbedder() if any(m != "keyword" for m in args.methods) else None' in (
        command
    )
    assert "preparation.prepare(db, store, subject_ids, embedder=embedder)" in command


@pytest.mark.parametrize("methods", ["keyword", "semantic", "hybrid", "keyword,semantic,hybrid"])
def test_a_methods_flag_does_not_change_what_the_guard_asks(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    tripwires: list[str],
    methods: str,
) -> None:
    monkeypatch.setenv("MEDATLAS_DATABASE_URL", URL)
    golden = ["--golden-file", str(tmp_path / "no-such-file.json"), "--methods", methods]
    assert cli.main(["eval", "retrieval", *golden]) == 2  # no confirmation: refused first
    assert "refusing to write" in capsys.readouterr().err
    monkeypatch.setenv(CONFIRM_VARIABLE, EVAL_DB)
    assert cli.main(["eval", "retrieval", *golden]) == 1  # one step further: the missing file
    assert "cannot read golden file" in capsys.readouterr().err
    assert tripwires == []  # no connection, no store, no batch, no embedding stage


def test_a_comparison_flag_does_not_change_what_the_guard_asks(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    tripwires: list[str],
) -> None:
    monkeypatch.setenv("MEDATLAS_DATABASE_URL", URL)
    queries = Path(__file__).resolve().parents[2] / "fixtures" / "evaluation"
    golden = [
        "--golden-file",
        str(tmp_path / "no-such-file.json"),
        "--methods",
        "keyword,semantic,hybrid",
        "--comparison",
        str(queries / "m12-comparison-queries-v1.json"),
    ]
    assert cli.main(["eval", "retrieval", *golden]) == 2  # no confirmation: refused first
    assert "refusing to write" in capsys.readouterr().err
    monkeypatch.setenv(CONFIRM_VARIABLE, EVAL_DB)
    assert cli.main(["eval", "retrieval", *golden]) == 1  # one step further: the missing file
    assert "cannot read golden file" in capsys.readouterr().err
    assert tripwires == []


def test_a_comparison_needs_all_three_methods_and_stops_before_any_database(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tripwires: list[str],
) -> None:
    evaluation = Path(__file__).resolve().parents[2] / "fixtures" / "evaluation"
    monkeypatch.setenv("MEDATLAS_DATABASE_URL", URL)
    monkeypatch.setenv(CONFIRM_VARIABLE, EVAL_DB)
    base = [
        "eval",
        "retrieval",
        "--golden-file",
        str(evaluation / "synthetic-seed1-6x4-noise0.json"),
        "--comparison",
        str(evaluation / "m12-comparison-queries-v1.json"),
    ]
    for methods in ("keyword", "keyword,semantic", "semantic,hybrid"):
        assert cli.main([*base, "--methods", methods]) == 1, methods
        assert "--comparison needs --methods keyword,semantic,hybrid" in capsys.readouterr().err
    assert tripwires == []  # no connection, no store, no batch, no embedder


def test_the_frozen_inputs_are_checked_after_the_guard_and_before_the_database() -> None:
    body = inspect.getsource(cli._eval_retrieval)
    for guard in ("require_confirmation(", "require_scratch_storage("):
        for later in ("comparison.Frozen(", "frozen.check_dataset(", "comparison.compare("):
            assert body.index(guard) < body.index(later), (guard, later)
    assert body.index("comparison.Frozen(") < body.index("_open_database(")
    assert body.index("frozen.check_dataset(") < body.index("_open_database(")
    assert body.index("retrieval_eval.evaluate(") < body.index("comparison.compare(")
    assert "run_forever" not in body
    assert "escalate" not in body  # the rule of escalation is the frozen one and is not a flag


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("keyword", ("keyword",)),
        ("semantic,keyword", ("keyword", "semantic")),  # always in one order
        ("hybrid,semantic,keyword", ("keyword", "semantic", "hybrid")),
    ],
)
def test_the_methods_flag_names_each_method_once_in_a_fixed_order(
    text: str, expected: tuple[str, ...]
) -> None:
    assert cli._methods(text) == expected


@pytest.mark.parametrize(
    "text", ["", "vector", "keyword,", "keyword,keyword", "Keyword", " semantic"]
)
def test_the_methods_flag_refuses_anything_else(text: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        cli._methods(text)


# --- the stages: parse and chunk, and embed only for a method that searches by meaning -----------

REJECTED = [
    (URL, None, None),  # no confirmation
    (URL, "other_database", None),  # a confirmation that is not the name
    (URL, f"{EVAL_DB} ", None),  # nothing is trimmed
    (URL, EVAL_DB.upper(), None),  # no case is folded
    ("postgresql://u:pw@127.0.0.1:1/medatlas", "medatlas", None),  # a confirmed denied name
    ("postgresql://u:pw@127.0.0.1:1/medatlas_m11_run", "medatlas_m11_run", None),
    ("postgresql://u:pw@127.0.0.1:1/postgres", "postgres", None),
    ("postgresql://u:pw@127.0.0.1:1/template0", "template0", None),
    ("postgresql://u:pw@127.0.0.1:1/template1", "template1", None),
    ("postgresql://u:pw@127.0.0.1:1/medatlas_test_ab", "medatlas_test_ab", None),
    ("postgresql://u:pw@127.0.0.1:1/medatlas_eval_", "medatlas_eval_", None),  # no suffix
    ("postgresql://u:pw@127.0.0.1:1/Medatlas_Eval_X", "Medatlas_Eval_X", None),
    (f"postgresql://u:pw@127.0.0.1:1/{EVAL_DB}%00x", EVAL_DB, None),  # an escaped NUL
    (URL, EVAL_DB, "unset"),  # no storage, and no fallback
    (URL, EVAL_DB, "outside"),  # a place outside the temporary directory
    (URL, EVAL_DB, "relative/storage"),
]


@pytest.mark.parametrize("methods", ["keyword", "semantic", "hybrid", "keyword,semantic,hybrid"])
@pytest.mark.parametrize(("url", "confirmation", "storage"), REJECTED)
def test_a_rejected_invocation_reaches_no_side_effect_whatever_methods_it_asks_for(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    os_temp: Path,
    capsys: pytest.CaptureFixture[str],
    tripwires: list[str],
    url: str,
    confirmation: str | None,
    storage: str | None,
    methods: str,
) -> None:
    """No connection, database, blob store, batch, `prepare`, worker loop, `start_embed`, embed
    stage, embedder, or directory-making call: the tripwires fail the test if one is reached."""
    value = storage
    if storage == "unset":
        monkeypatch.delenv(STORAGE_VARIABLE)
        value = None
    elif storage == "outside":
        value = str(tmp_path / "elsewhere" / "storage")
    assert _run(monkeypatch, tmp_path, url, confirmation, storage=value, methods=methods) == 2
    err = capsys.readouterr().err
    assert "refusing to write" in err
    assert "cannot read golden file" not in err  # the guard came first
    assert PASSWORD not in err
    assert tripwires == []
    assert not (os_temp / "storage").exists()
    assert not (tmp_path / "elsewhere").exists()


class _Recorded:
    """What the command did after the guard said yes, in order, and what it handed on."""

    def __init__(self) -> None:
        self.events: list[str] = []
        self.store_at: list[Path] = []
        self.embedders: list[FakeEmbedder] = []
        self.prepared_with: list[object] = []
        self.evaluated_with: list[tuple[object, object]] = []


@pytest.fixture
def recorded(monkeypatch: pytest.MonkeyPatch, os_temp: Path) -> _Recorded:
    """Everything the command does after the guard, replaced by a recorder.

    The path that the guard lets through can then be followed with no database, no directory, and
    no embedding, and anything that should not be reached fails the test.
    """
    world = _Recorded()
    events = world.events

    def noting(name: str, result: Any = None) -> Any:
        def call(*_args: Any, **_kwargs: Any) -> Any:
            events.append(name)
            return result

        return call

    def forbidden(name: str) -> Any:
        def fail(*_args: Any, **_kwargs: Any) -> Any:
            events.append(f"FORBIDDEN {name}")
            raise _CalledError(name)

        return fail

    def watching(name: str, original: Any) -> Any:
        def call(*args: Any, **kwargs: Any) -> Any:
            events.append(name)
            return original(*args, **kwargs)

        return call

    def blob_store(path: Path) -> object:
        events.append("BlobStore")
        world.store_at.append(path)
        return object()

    def fake_embedder() -> FakeEmbedder:
        events.append("FakeEmbedder")
        made = FakeEmbedder()
        world.embedders.append(made)
        return made

    def prepare(_db: Any, _store: Any, _subjects: Any, *, embedder: object = None) -> int:
        events.append("prepare")
        world.prepared_with.append(embedder)
        return 1

    def evaluate(
        _db: Any, _subjects: Any, _golden: Any, *, methods: object, embedder: object = None
    ) -> str:
        events.append("evaluate")
        world.evaluated_with.append((methods, embedder))
        return "report"

    patch = monkeypatch.setattr
    patch(cli, "require_confirmation", watching("require_confirmation", require_confirmation))
    patch(
        cli, "require_scratch_storage", watching("require_scratch_storage", require_scratch_storage)
    )
    patch(golden_eval, "read_golden_file", noting("read_golden_file", SimpleNamespace(name="g")))
    patch(cli, "parameters_of_dataset", noting("parameters_of_dataset", object()))
    patch(
        cli, "_open_database", noting("_open_database", SimpleNamespace(close=noting("db.close")))
    )
    patch(cli, "BlobStore", blob_store)
    made = SimpleNamespace(batch=SimpleNamespace(id=uuid4()))
    patch(batch_service, "generate_batch", noting("generate_batch", made))
    patch(cli, "_subjects_of", noting("_subjects_of", [uuid4()]))
    patch(cli, "FakeEmbedder", fake_embedder)
    patch(preparation, "prepare", prepare)
    patch(retrieval_eval, "evaluate", evaluate)
    patch(retrieval_eval, "format_report", lambda _report: ["the report"])
    # Nothing that follows may be reached: the recorders above stand in for all of it.
    patch(psycopg.Connection, "connect", classmethod(forbidden("psycopg connect")))
    patch(cli, "Database", forbidden("Database"))
    patch(worker_service, "run_next", forbidden("run_next"))
    patch(worker_service, "run_forever", forbidden("run_forever"))
    patch(embed_stage, "start_embed", forbidden("embed_stage.start_embed"))
    patch(embed_stage, "make_stage", forbidden("embed_stage.make_stage"))
    patch(Path, "mkdir", forbidden("Path.mkdir"))
    patch(os, "makedirs", forbidden("os.makedirs"))
    patch(os, "mkdir", forbidden("os.mkdir"))
    patch(tempfile, "mkdtemp", forbidden("tempfile.mkdtemp"))
    patch(cli, "configure_logging", lambda *_args, **_kwargs: None)
    return world


@pytest.mark.parametrize(
    ("args", "methods", "embeds"),
    [
        ([], ("keyword",), False),
        (["--methods", "keyword"], ("keyword",), False),
        (["--methods", "semantic"], ("semantic",), True),
        (["--methods", "hybrid"], ("hybrid",), True),
        (["--methods", "hybrid,keyword,semantic"], ("keyword", "semantic", "hybrid"), True),
    ],
)
def test_the_path_the_guard_lets_through_embeds_with_the_fake_embedder_and_only_when_asked(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    os_temp: Path,
    recorded: _Recorded,
    args: list[str],
    methods: tuple[str, ...],
    embeds: bool,
) -> None:
    monkeypatch.setenv("MEDATLAS_DATABASE_URL", URL)
    monkeypatch.setenv(CONFIRM_VARIABLE, EVAL_DB)
    monkeypatch.setenv(STORAGE_VARIABLE, str(os_temp / "storage"))
    golden = ["--golden-file", str(tmp_path / "golden.json")]
    assert cli.main(["eval", "retrieval", *golden, *args]) == 0
    expected = [
        "require_confirmation",  # the guard, before anything else
        "require_scratch_storage",
        "read_golden_file",
        "parameters_of_dataset",
        "_open_database",
        "BlobStore",
        "generate_batch",
        "_subjects_of",
        *(["FakeEmbedder"] if embeds else []),  # made after the database and the store are open
        "prepare",
        "evaluate",
        "db.close",
    ]
    assert recorded.events == expected
    assert recorded.store_at == [(os_temp / "storage").resolve()]  # where the guard resolved
    if embeds:
        (made,) = recorded.embedders
        assert type(made) is FakeEmbedder  # the fake one, not a subclass and not another
        assert made.test_only is True
        assert recorded.prepared_with == [made]
        assert recorded.evaluated_with == [(methods, made)]
    else:
        assert recorded.embedders == []
        assert recorded.prepared_with == [None]  # keyword search alone embeds nothing
        assert recorded.evaluated_with == [(methods, None)]


def test_the_command_names_no_embedder_but_the_fake_one() -> None:
    """No real model, provider, or embedding service can be reached from the command's own body."""
    tree = ast.parse(inspect.getsource(cli._eval_retrieval))
    named = {
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and node.id.endswith(("Embedder", "Embedding", "Provider"))
    }
    assert named == {"FakeEmbedder"}


def test_the_help_of_the_command_and_of_its_methods_flag_says_that_embedding_is_opt_in(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("COLUMNS", "10000")  # no line is broken, so no hyphenated word is cut
    with pytest.raises(SystemExit) as listed:
        cli.main(["eval", "--help"])
    assert listed.value.code == 0
    listing = " ".join(capsys.readouterr().out.split())
    for needed in ("keyword search by default", "fake, test-only embedder", "--methods"):
        assert needed in listing, needed
    with pytest.raises(SystemExit) as flag:
        cli.main(["eval", "retrieval", "--help"])
    assert flag.value.code == 0
    text = " ".join(capsys.readouterr().out.split())
    for needed in (
        "--methods",
        "default: keyword",
        "embeds nothing",
        "embed stage",
        "words form only",
        "nothing falls back to keyword search",
    ):
        assert needed in text, needed


@pytest.mark.parametrize("path", ["README.md", "Makefile", ".env.example", "docs/EVALUATION.md"])
def test_the_places_that_describe_the_command_say_what_it_does_now(path: str) -> None:
    """Keyword-only is the default, `--methods` turns embedding on, and the embedder is the fake
    one; no place still says that the command never embeds or stops at chunking."""
    text = " ".join((REPO / path).read_text(encoding="utf-8").split())
    for needed in ("--methods", "test-only embedder"):
        assert needed in text, (path, needed)
    for stale in (
        "it does not embed the documents",
        "reaches only the `parse` and `chunk` stages",
        "still measures keyword search only",
    ):
        assert stale not in text, (path, stale)


# --- the namespace of the test databases (S-7) ---------------------------------------------------

TEST_NAMESPACE = "medatlas_test_"  # the prefix of the databases that the test harness makes


def test_the_test_databases_have_a_namespace_of_their_own() -> None:
    """S-7 (the Owner, 2026-11-03): `medatlas_test_`, separate from `medatlas_eval_`."""
    assert not TEST_NAMESPACE.startswith(EVALUATION_NAMESPACE)
    assert not EVALUATION_NAMESPACE.startswith(TEST_NAMESPACE)
    harness = (REPO / "backend" / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert f'f"{TEST_NAMESPACE}{{' in harness  # the harness names its databases this way
    fixture = REPO / "backend" / "tests" / "db" / "test_retrieval_eval.py"
    assert f'"EVALUATION_NAMESPACE", "{TEST_NAMESPACE}"' in fixture.read_text(encoding="utf-8")


def test_the_command_does_not_accept_a_test_database_even_when_confirmed() -> None:
    name = f"{TEST_NAMESPACE}0123456789ab"
    assert _reason(f"postgresql://u@h/{name}", name) == "name_outside_namespace"


def test_the_namespace_that_a_database_test_names_for_itself_changes_nothing_else(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """What `cli_env` of the database tests does: the constant is replaced for one test only."""
    monkeypatch.setattr(write_guard, "EVALUATION_NAMESPACE", TEST_NAMESPACE)
    name = f"{TEST_NAMESPACE}0123456789ab"
    url = f"postgresql://u@h/{name}"
    assert require_confirmation(url, name) == name
    assert _reason(url, f"{name} ") == "confirmation_mismatch"  # still exact
    assert _reason(url, None) == "confirmation_missing"
    # one namespace at a time, and a bare namespace is no name
    assert _reason(f"postgresql://u@h/{EVAL_DB}", EVAL_DB) == "name_outside_namespace"
    assert _reason(f"postgresql://u@h/{TEST_NAMESPACE}", TEST_NAMESPACE) == "name_outside_namespace"
    for denied in sorted(DENIED_DATABASES):
        assert _reason(f"postgresql://u@h/{denied}", denied) == "name_denied"


# --- the drains of `prepare` (planning record 6.38) ----------------------------------------------


@pytest.mark.parametrize("embeds", [False, True])
def test_prepare_gives_the_embed_handler_only_to_the_drain_that_follows_start_embed(
    monkeypatch: pytest.MonkeyPatch, embeds: bool
) -> None:
    """A drain with no `embed` handler marks a queued `embed` run failed (`component_unavailable`):
    the worker's behaviour, which is kept. So the handler must be absent from every drain before
    the one that follows `start_embed`, and the worker's own `run_next` is the function called."""
    calls: list[tuple[str, tuple[str, ...]]] = []
    document = SimpleNamespace(id=uuid4(), latest_version=SimpleNamespace(id=uuid4()))

    def note(name: str) -> Any:
        def call(*_args: Any, **_kwargs: Any) -> None:
            calls.append((name, ()))

        return call

    def run_next(_db: Any, handlers: Any) -> bool:
        calls.append(("run_next", tuple(sorted(handlers))))
        return False  # nothing left to run: one call per drain

    monkeypatch.setattr(preparation, "_documents_of", lambda _db, _subject: [document])
    monkeypatch.setattr(parse_service, "stage_handler", lambda _store: "parse handler")
    monkeypatch.setattr(chunk_service, "stage_handler", lambda: "chunk handler")
    monkeypatch.setattr(embed_stage, "make_stage", lambda _embedder: "embed handler")
    monkeypatch.setattr(parse_service, "start_parse", note("start_parse"))
    monkeypatch.setattr(chunk_service, "start_chunk", note("start_chunk"))
    monkeypatch.setattr(embed_stage, "start_embed", note("start_embed"))
    monkeypatch.setattr(worker_service, "run_next", run_next)
    database: Any = object()
    store: Any = object()
    embedder = FakeEmbedder() if embeds else None
    assert preparation.prepare(database, store, [uuid4()], embedder=embedder) == 1
    expected: list[tuple[str, tuple[str, ...]]] = [
        ("start_parse", ()),
        ("run_next", ("chunk", "parse")),
        ("start_chunk", ()),
        ("run_next", ("chunk", "parse")),
    ]
    if embeds:
        expected += [("start_embed", ()), ("run_next", ("chunk", "embed", "parse"))]
    assert calls == expected
