"""The `embed` stage of `processing_run` and its rules (DATA-MODEL 3.14, ADR-0025 D3, 0020).

An embed run reads one chunk run and names a provider and a model but no prompt. The rules that
were already there for the other stages must still hold.
"""

import re
from typing import Any, get_args
from uuid import UUID

import pytest
from psycopg import errors

from medatlas.platform.db import Connection
from medatlas.processing.type.run import RunStage
from tests.db.ai_helpers import new_prompt
from tests.db.helpers import (
    new_chunk_run,
    new_document,
    new_embed_run,
    new_extract_run,
    new_run,
    new_version,
)


def _runs(conn: Connection) -> tuple[UUID, UUID, UUID]:
    """A version with a succeeded parse and a succeeded chunk run: (version, parse, chunk run)."""
    version = new_version(conn, new_document(conn), content=b"Synthetic note.")
    parse = new_run(conn, version, status="succeeded")
    return version, parse, new_chunk_run(conn, version, parse, status="succeeded")


def _stage_of_parent(conn: Connection, run: UUID) -> str | None:
    row = conn.execute("SELECT parent_stage FROM processing_run WHERE id = %s", (run,)).fetchone()
    assert row is not None
    stage: str | None = row["parent_stage"]
    return stage


# --- the stage ----------------------------------------------------------------------------------


def test_an_embed_run_reads_a_chunk_run_and_names_a_provider_and_a_model(conn: Connection) -> None:
    version, _, chunk_run = _runs(conn)
    run = new_embed_run(conn, version, chunk_run)
    row = conn.execute(
        "SELECT stage, parent_run_id, parent_stage, prompt_version_id, provider, model"
        " FROM processing_run WHERE id = %s",
        (run,),
    ).fetchone()
    assert row == {
        "stage": "embed",
        "parent_run_id": chunk_run,
        "parent_stage": "chunk",
        "prompt_version_id": None,
        "provider": "fake-embedding",
        "model": "fake-char-pattern@1",
    }


def test_the_stages_the_code_names_are_the_stages_the_database_accepts(conn: Connection) -> None:
    # `RunStage` is the type of every run the API shows. If the database accepted a stage the type
    # lacks, listing runs would fail on that row; if the type had one the database refuses, nothing
    # could ever create it.
    row = conn.execute(
        "SELECT pg_get_constraintdef(oid) AS definition FROM pg_constraint"
        " WHERE conname = 'processing_run_stage_check'"
    ).fetchone()
    assert row is not None
    assert set(re.findall(r"'([a-z_]+)'::text", row["definition"])) == set(get_args(RunStage))


def test_the_stage_of_a_parent_follows_the_stage_of_the_run(conn: Connection) -> None:
    version, parse, chunk_run = _runs(conn)
    extract = new_extract_run(conn, version, parse, new_prompt(conn))
    embed = new_embed_run(conn, version, chunk_run)
    assert _stage_of_parent(conn, parse) is None  # a parse has no parent
    assert _stage_of_parent(conn, chunk_run) == "parse"
    assert _stage_of_parent(conn, extract) == "parse"
    assert _stage_of_parent(conn, embed) == "chunk"


def test_an_embed_run_needs_a_parent(conn: Connection) -> None:
    version, _, _ = _runs(conn)
    with pytest.raises(errors.CheckViolation):
        new_embed_run(conn, version, None)  # type: ignore[arg-type]


def test_the_parent_of_an_embed_run_must_be_a_chunk_run(conn: Connection) -> None:
    version, parse, chunk_run = _runs(conn)
    extract = new_extract_run(conn, version, parse, new_prompt(conn))
    embed = new_embed_run(conn, version, chunk_run)
    for parent in (parse, extract, embed):
        with pytest.raises(errors.ForeignKeyViolation):
            new_embed_run(conn, version, parent)


def test_the_parent_of_an_embed_run_must_be_of_the_same_version(conn: Connection) -> None:
    version, _, _ = _runs(conn)
    _, _, other_chunk_run = _runs(conn)
    with pytest.raises(errors.ForeignKeyViolation):
        new_embed_run(conn, version, other_chunk_run)


def test_a_chunk_run_still_needs_a_parse_as_its_parent(conn: Connection) -> None:
    version, parse, chunk_run = _runs(conn)
    assert new_chunk_run(conn, version, parse, component_version="2")
    with pytest.raises(errors.ForeignKeyViolation):
        new_chunk_run(conn, version, chunk_run, component_version="3")


def test_an_extract_run_still_needs_a_parse_as_its_parent(conn: Connection) -> None:
    version, parse, chunk_run = _runs(conn)
    prompt = new_prompt(conn)
    assert new_extract_run(conn, version, parse, prompt)
    with pytest.raises(errors.ForeignKeyViolation):
        new_extract_run(conn, version, chunk_run, prompt, component_version="2")


# --- who names what: the three shapes -----------------------------------------------------------


def test_an_embed_run_names_no_prompt(conn: Connection) -> None:
    version, _, chunk_run = _runs(conn)
    with pytest.raises(errors.CheckViolation):
        new_embed_run(conn, version, chunk_run, prompt_version_id=new_prompt(conn))


@pytest.mark.parametrize(
    "missing",
    [{"provider": None}, {"model": None}, {"provider": None, "model": None}],
    ids=["no provider", "no model", "neither"],
)
def test_an_embed_run_names_both_a_provider_and_a_model(
    conn: Connection, missing: dict[str, Any]
) -> None:
    version, _, chunk_run = _runs(conn)
    with pytest.raises(errors.CheckViolation):
        new_embed_run(conn, version, chunk_run, **missing)


@pytest.mark.parametrize(
    "columns",
    [{"provider": "replay"}, {"model": "recorded-model-1"}, {"provider": "replay", "model": "m-1"}],
    ids=["a provider", "a model", "both"],
)
def test_a_stage_that_calls_no_model_still_names_none(
    conn: Connection, columns: dict[str, Any]
) -> None:
    version, parse, _ = _runs(conn)
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, component_version="9", **columns)  # a parse run
    with pytest.raises(errors.CheckViolation):
        new_chunk_run(conn, version, parse, component_version="9", **columns)


def test_an_extract_run_still_names_a_prompt_a_provider_and_a_model_together(
    conn: Connection,
) -> None:
    version, parse, _ = _runs(conn)
    prompt = new_prompt(conn)
    whole: dict[str, Any] = {
        "stage": "extract",
        "component_name": "extract_conditions",
        "parent_run_id": parse,
        "prompt_version_id": prompt,
        "provider": "replay",
        "model": "recorded-model-1",
    }
    assert new_run(conn, version, **whole)
    for missing in ("prompt_version_id", "provider", "model"):
        with pytest.raises(errors.CheckViolation):
            new_run(conn, version, **{**whole, "component_version": "2", missing: None})


# --- the model is unique with the run ------------------------------------------------------------


def test_a_run_can_be_named_together_with_its_model(conn: Connection) -> None:
    version, _, chunk_run = _runs(conn)
    run = new_embed_run(conn, version, chunk_run)
    row = conn.execute(
        "SELECT count(*) AS n FROM processing_run WHERE (id, model) = (%s, 'fake-char-pattern@1')",
        (run,),
    ).fetchone()
    assert row == {"n": 1}


# --- the rule that no live run is queued twice applies to embed runs ----------------------------


def test_the_same_embed_work_is_never_queued_twice_but_another_model_is_another_run(
    conn: Connection,
) -> None:
    version, _, chunk_run = _runs(conn)
    new_embed_run(conn, version, chunk_run)
    with pytest.raises(errors.UniqueViolation):
        new_embed_run(conn, version, chunk_run)
    assert new_embed_run(conn, version, chunk_run, model="fake-char-pattern@2")


def test_a_failed_embed_run_does_not_block_a_new_one(conn: Connection) -> None:
    version, _, chunk_run = _runs(conn)
    new_embed_run(conn, version, chunk_run, status="failed")
    assert new_embed_run(conn, version, chunk_run)  # the failed run is not live
