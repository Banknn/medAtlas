"""The database itself must refuse embeddings that break the rules (DATA-MODEL 3.16, ADR-0025 D1).

Each test inserts valid rows with the helpers and then breaks exactly one rule. The database does
no arithmetic on a vector, so a vector whose norm would overflow is accepted here; the norm is the
application's check (ADR-0025 D1, D4).
"""

from dataclasses import dataclass
from uuid import UUID

import pytest
from psycopg import errors

from medatlas.platform.db import Connection
from tests.db.ai_helpers import new_invocation, new_prompt
from tests.db.helpers import (
    new_chunk,
    new_chunk_run,
    new_document,
    new_embed_run,
    new_embedding,
    new_extract_run,
    new_run,
    new_segment,
    new_version,
)

TEXT = "Synthetic note about chest pain and hypertension."


@dataclass(frozen=True)
class Scene:
    """A version with a parse, one chunk of it, and an embed run that read that chunk run."""

    version: UUID
    parse: UUID
    segment: UUID
    chunk_run: UUID
    chunk: UUID
    embed_run: UUID


def _scene(conn: Connection, text: str = TEXT) -> Scene:
    version = new_version(conn, new_document(conn), content=text.encode())
    parse = new_run(conn, version, status="succeeded")
    segment = new_segment(conn, version, parse, text=text)
    chunk_run = new_chunk_run(conn, version, parse, status="succeeded")
    chunk = new_chunk(conn, chunk_run, version, parse, segment, text=text)
    embed_run = new_embed_run(conn, version, chunk_run, status="succeeded")
    return Scene(version, parse, segment, chunk_run, chunk, embed_run)


def _embed(conn: Connection, scene: Scene, **kwargs: object) -> UUID:
    return new_embedding(conn, scene.embed_run, scene.chunk, scene.chunk_run, **kwargs)  # type: ignore[arg-type]


# --- what an embedding is -----------------------------------------------------------------------


def test_an_embedding_can_be_recorded_and_reads_back_exactly(conn: Connection) -> None:
    scene = _scene(conn)
    embedding = _embed(conn, scene, vector=[0.5, -2.0, 3.25])
    row = conn.execute(
        "SELECT run_stage, model, dimension, vector FROM embedding WHERE id = %s", (embedding,)
    ).fetchone()
    assert row == {
        "run_stage": "embed",
        "model": "fake-char-pattern@1",
        "dimension": 3,
        "vector": [0.5, -2.0, 3.25],
    }


@pytest.mark.parametrize(
    "vector",
    [
        [1.0, 2.0, 3.0],
        [-1.0, 1.0],
        [-0.0, 0.0, 1.0],  # a negative zero beside a non-zero element
        [5e-324],  # the smallest subnormal number is not zero
        [1e308, 1e308],  # a norm that would overflow: the database does no arithmetic
    ],
)
def test_a_vector_that_follows_the_rules_is_accepted(
    conn: Connection, vector: list[float | None]
) -> None:
    assert _embed(conn, _scene(conn), vector=vector)


# --- the shape of the vector --------------------------------------------------------------------

BROKEN_VECTORS = [
    pytest.param("{}", 0, id="empty"),
    pytest.param("{}", 3, id="empty, dimension 3"),
    pytest.param("{1,2,3}", 0, id="dimension 0"),
    pytest.param("{NULL}", 1, id="a NULL element alone"),
    pytest.param("{NULL,NaN}", 2, id="a NULL element with NaN"),
    pytest.param("{1,NULL,3}", 3, id="a NULL element among valid ones"),
    pytest.param("{NaN}", 1, id="NaN alone"),
    pytest.param("{1,NaN,3}", 3, id="NaN among valid ones"),
    pytest.param("{1,Infinity}", 2, id="positive infinity"),
    pytest.param("{1,-Infinity}", 2, id="negative infinity"),
    pytest.param("[0:2]={1,2,3}", 3, id="lower bound 0"),
    pytest.param("[2:3]={1,2}", 2, id="lower bound 2"),
    pytest.param("{{1,2},{3,4}}", 4, id="two-dimensional with the right count"),
    pytest.param("{{1},{2}}", 2, id="two-dimensional, 2 x 1"),
    pytest.param("{0,0,0}", 3, id="all zero"),
    pytest.param("{-0,-0}", 2, id="all negative zero"),
    pytest.param("{0,-0}", 2, id="zero and negative zero"),
    pytest.param("{1,2}", 3, id="fewer elements than the dimension"),
    pytest.param("{1,2,3}", 2, id="more elements than the dimension"),
]


@pytest.mark.parametrize(("literal", "dimension"), BROKEN_VECTORS)
def test_a_vector_that_breaks_a_rule_is_refused_by_a_check_never_by_an_error(
    conn: Connection, literal: str, dimension: int
) -> None:
    # CheckViolation, not another error: every expression is total, so none of them fails by
    # raising (array_position refuses a multi-dimensional array) and none lets a NULL through.
    with pytest.raises(errors.CheckViolation):
        _embed(conn, _scene(conn), vector=literal, dimension=dimension)


def test_a_null_vector_is_refused(conn: Connection) -> None:
    scene = _scene(conn)
    with pytest.raises(errors.NotNullViolation):
        conn.execute(
            "INSERT INTO embedding (text_chunk_id, chunk_run_id, processing_run_id, model,"
            " dimension, vector) VALUES (%s, %s, %s, 'fake-char-pattern@1', 3, NULL)",
            (scene.chunk, scene.chunk_run, scene.embed_run),
        )


# --- where an embedding comes from --------------------------------------------------------------


def test_an_embedding_must_belong_to_an_embed_run(conn: Connection) -> None:
    scene = _scene(conn)
    # the chunk run is a run of this version, but it is not an `embed` run
    with pytest.raises(errors.ForeignKeyViolation):
        new_embedding(conn, scene.chunk_run, scene.chunk, scene.chunk_run)


def test_an_embedding_must_name_the_model_of_its_run(conn: Connection) -> None:
    scene = _scene(conn)
    with pytest.raises(errors.ForeignKeyViolation):
        _embed(conn, scene, model="fake-char-pattern@2")


def test_an_embedding_must_name_the_chunk_run_its_run_read(conn: Connection) -> None:
    scene = _scene(conn)
    other_run = new_chunk_run(
        conn, scene.version, scene.parse, status="succeeded", component_version="2"
    )
    other_chunk = new_chunk(conn, other_run, scene.version, scene.parse, scene.segment, text=TEXT)
    # the chunk is in `other_run`, but the embed run read `chunk_run`
    with pytest.raises(errors.ForeignKeyViolation):
        new_embedding(conn, scene.embed_run, other_chunk, scene.chunk_run)
    # the chunk is named with its own run, but that is not the run the embed run read
    with pytest.raises(errors.ForeignKeyViolation):
        new_embedding(conn, scene.embed_run, other_chunk, other_run)


def test_an_embedding_cannot_cross_to_another_version(conn: Connection) -> None:
    scene = _scene(conn)
    other = _scene(conn, "Another synthetic document.")
    with pytest.raises(errors.ForeignKeyViolation):
        new_embedding(conn, scene.embed_run, other.chunk, other.chunk_run)
    with pytest.raises(errors.ForeignKeyViolation):
        new_embedding(conn, scene.embed_run, other.chunk, scene.chunk_run)


# --- one embedding per chunk and model ----------------------------------------------------------


def test_a_chunk_has_at_most_one_embedding_per_model(conn: Connection) -> None:
    scene = _scene(conn)
    _embed(conn, scene)
    with pytest.raises(errors.UniqueViolation):
        _embed(conn, scene)


def test_a_second_run_of_the_same_model_cannot_embed_the_same_chunk_again(
    conn: Connection,
) -> None:
    # The database cannot stop two live embed runs that differ only in their component version
    # (the live-run index includes it), but it makes the second writer fail rather than duplicate.
    scene = _scene(conn)
    _embed(conn, scene)
    later = new_embed_run(
        conn, scene.version, scene.chunk_run, status="succeeded", component_version="2"
    )
    with pytest.raises(errors.UniqueViolation):
        new_embedding(conn, later, scene.chunk, scene.chunk_run)


def test_a_new_model_is_a_new_run_and_new_rows_beside_the_old(conn: Connection) -> None:
    scene = _scene(conn)
    first = _embed(conn, scene)
    second_run = new_embed_run(
        conn, scene.version, scene.chunk_run, status="succeeded", model="fake-char-pattern@2"
    )
    second = new_embedding(
        conn, second_run, scene.chunk, scene.chunk_run, model="fake-char-pattern@2"
    )
    rows = conn.execute(
        "SELECT id, model FROM embedding WHERE text_chunk_id = %s ORDER BY model", (scene.chunk,)
    ).fetchall()
    assert [r["id"] for r in rows] == [first, second]


# --- an embedding is never changed --------------------------------------------------------------


def test_an_embedding_is_never_updated_or_deleted(conn: Connection) -> None:
    scene = _scene(conn)
    embedding = _embed(conn, scene)
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("UPDATE embedding SET vector = '{9,9,9}' WHERE id = %s", (embedding,))
    with pytest.raises(errors.IntegrityConstraintViolation):
        conn.execute("DELETE FROM embedding WHERE id = %s", (embedding,))
    row = conn.execute("SELECT vector FROM embedding WHERE id = %s", (embedding,)).fetchone()
    assert row == {"vector": [1.0, 0.0, -1.0]}


# --- an embedding leaves no invocation (ADR-0014 amendment, item 6) -----------------------------


def test_an_invocation_cannot_be_linked_to_an_embed_run(conn: Connection) -> None:
    scene = _scene(conn)
    prompt = new_prompt(conn)
    # The provider and model are those of the run in both calls, so the trigger that compares them
    # passes and the foreign key to the run and its prompt is what decides.
    # The call is accepted for an extract run that uses the prompt ...
    extract = new_extract_run(conn, scene.version, scene.parse, prompt, status="succeeded")
    assert new_invocation(
        conn, prompt, processing_run_id=extract, provider="replay", model="recorded-model-1"
    )
    # ... and refused for an embed run, which names no prompt
    with pytest.raises(errors.ForeignKeyViolation):
        new_invocation(
            conn,
            prompt,
            processing_run_id=scene.embed_run,
            provider="fake-embedding",
            model="fake-char-pattern@1",
        )
