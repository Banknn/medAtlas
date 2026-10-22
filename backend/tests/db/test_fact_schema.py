"""The database itself must keep facts whole, honest about their source, and never duplicated.

Migration 0012 (ADR-0015). Each test writes valid rows with the helpers and then breaks one rule.
"""

from uuid import uuid4

import pytest
from psycopg import errors

from medatlas.platform.db import Connection
from tests.db.fact_helpers import (
    QUOTE,
    TEXT,
    Scene,
    make_scene,
    new_span,
    span_of,
    write_fact,
)
from tests.db.helpers import new_document, new_run, new_segment, new_subject, new_version


@pytest.fixture
def scene(conn: Connection) -> Scene:
    return make_scene(conn)


# --- a fact is written whole --------------------------------------------------------------------


def test_a_whole_fact_can_be_written(scene: Scene) -> None:
    fact = write_fact(scene)
    row = scene.conn.execute(
        "SELECT origin, verification_state, run_stage FROM fact WHERE id = %s", (fact,)
    ).fetchone()
    assert row == {
        "origin": "ai_extracted",
        "verification_state": "unverified",
        "run_stage": "extract",
    }


def test_a_fact_without_evidence_is_refused_when_the_transaction_commits(scene: Scene) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="must have evidence"):
        write_fact(scene, evidence=False)
    assert scene.conn.execute("SELECT count(*) AS n FROM fact").fetchone() == {"n": 0}


def test_a_fact_without_a_revision_1_is_refused(scene: Scene) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="revision 1"):
        write_fact(scene, with_revision=False, evidence=False)


def test_a_condition_without_its_condition_content_is_refused(scene: Scene) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation, match="condition content"):
        write_fact(scene, with_condition=False)


# --- the three dimensions and their values ------------------------------------------------------


@pytest.mark.parametrize(
    ("table", "column", "bad"),
    [
        (
            "fact",
            "fact_type",
            "allergy",
        ),  # an allergy is not a medication statement, and not a fact yet
        ("fact", "fact_type", "encounter"),  # an event has no kind of its own (ADR-0021)
        ("fact", "origin", "human_entered"),  # not produced by any milestone yet
        ("fact", "origin", "inferred"),
        ("fact", "verification_state", "approved"),  # the four states are those of M6
        ("revision", "polarity", "maybe"),
        ("revision", "experiencer", "clinician"),
        ("revision", "modality", "past"),
        ("revision", "certainty", "high"),
    ],
)
def test_only_the_values_in_use_are_accepted(
    scene: Scene, table: str, column: str, bad: str
) -> None:
    kwargs = {"fact": {column: bad}} if table == "fact" else {"revision": {column: bad}}
    with pytest.raises(errors.CheckViolation):
        write_fact(scene, **kwargs)  # type: ignore[arg-type]


@pytest.mark.parametrize("certainty", ["stated", "hedged", "unknown"])
@pytest.mark.parametrize("polarity", ["affirmed", "negated"])
def test_every_value_in_use_is_accepted(scene: Scene, polarity: str, certainty: str) -> None:
    key = f"{polarity}-{certainty}"
    assert write_fact(
        scene,
        proposal=key,
        revision={"polarity": polarity, "certainty": certainty},
        span=span_of(scene),
    )


def test_a_fact_starts_at_revision_1(scene: Scene) -> None:
    """Revisions are numbered one after another (a later one is a reviewer's: M6 tests)."""
    with pytest.raises(errors.IntegrityConstraintViolation, match="one after another"):
        write_fact(scene, revision={"revision_number": 2}, condition={"revision_number": 2})


def test_a_condition_has_some_text_but_not_a_book(scene: Scene) -> None:
    for text in ("", "   ", "x" * 501):
        with pytest.raises(errors.CheckViolation):
            write_fact(scene, condition={"condition_text": text})
    assert write_fact(scene, condition={"condition_text": "x" * 500})


# --- one fact per proposal ----------------------------------------------------------------------


def test_the_same_proposal_is_not_stored_twice_for_a_subject(scene: Scene) -> None:
    write_fact(scene, proposal="diabetes")
    with pytest.raises(errors.UniqueViolation):
        write_fact(scene, proposal="diabetes")


def test_another_subject_can_have_the_same_proposal(conn: Connection) -> None:
    one, two = (
        make_scene(conn, label="SYN-0001"),
        make_scene(conn, label="SYN-0002", text=TEXT + " "),
    )
    assert write_fact(one, proposal="diabetes")
    assert write_fact(two, proposal="diabetes")


def test_a_proposal_key_is_a_sha256_hash(scene: Scene) -> None:
    for bad in ("short", "A" * 64, "g" * 64):
        with pytest.raises(errors.CheckViolation):
            write_fact(scene, fact={"proposal_key": bad})


# --- where a fact comes from --------------------------------------------------------------------


def test_a_fact_must_come_from_an_extract_run(scene: Scene) -> None:
    with pytest.raises(errors.ForeignKeyViolation):
        write_fact(scene, fact={"processing_run_id": scene.parse_run})
    with pytest.raises(errors.IntegrityConstraintViolation):  # no such run: its subject check first
        write_fact(scene, fact={"processing_run_id": uuid4()})


def test_a_fact_must_belong_to_the_subject_of_the_document_its_run_read(conn: Connection) -> None:
    scene = make_scene(conn)
    other = new_subject(conn, label="SYN-0099")
    with pytest.raises(errors.IntegrityConstraintViolation, match="subject of the document"):
        write_fact(scene, fact={"subject_id": other})


def test_a_run_that_read_an_unassigned_document_cannot_produce_a_fact(conn: Connection) -> None:
    subject = new_subject(conn)
    document = new_document(conn)  # unassigned
    version = new_version(conn, document)
    parse = new_run(conn, version, status="succeeded")
    segment = new_segment(conn, version, parse, text=TEXT)
    from tests.db.ai_helpers import new_prompt
    from tests.db.helpers import new_extract_run

    run = new_extract_run(conn, version, parse, new_prompt(conn), status="running")
    scene = Scene(
        conn, subject, document, version, parse, segment, new_prompt(conn, name="p2"), run, TEXT
    )
    with pytest.raises(errors.IntegrityConstraintViolation):
        write_fact(scene)


def test_a_fact_must_name_a_subject_that_exists(scene: Scene) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation):  # the subject check, then the key
        write_fact(scene, fact={"subject_id": uuid4()})


# --- source spans -------------------------------------------------------------------------------


def test_a_span_is_an_exact_range_of_a_segment(scene: Scene) -> None:
    start = TEXT.index(QUOTE)
    assert new_span(scene.conn, scene.segment, start, start + len(QUOTE), QUOTE)


def test_a_span_whose_quote_is_not_the_text_at_its_offsets_is_refused(scene: Scene) -> None:
    start = TEXT.index(QUOTE)
    for quote in ("type 2 diabetes mellitis", QUOTE.upper(), QUOTE[:-1] + " ", "a" * len(QUOTE)):
        with pytest.raises(errors.IntegrityConstraintViolation):
            new_span(scene.conn, scene.segment, start, start + len(QUOTE), quote)


def test_a_span_must_lie_inside_the_segment(scene: Scene) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation):
        new_span(scene.conn, scene.segment, len(TEXT) - 3, len(TEXT) + 2, "ain.xx")
    with pytest.raises(errors.CheckViolation):
        new_span(scene.conn, scene.segment, -1, 3, "The")


def test_a_span_is_not_empty_and_its_range_is_as_long_as_its_quote(scene: Scene) -> None:
    with pytest.raises(errors.CheckViolation):
        new_span(scene.conn, scene.segment, 4, 4, "")
    with pytest.raises(errors.IntegrityConstraintViolation):
        new_span(scene.conn, scene.segment, 4, 9, "patient")  # 7 characters in a range of 5


def test_a_range_is_stored_once(scene: Scene) -> None:
    span_of(scene)
    with pytest.raises(errors.UniqueViolation):
        span_of(scene)


def test_a_span_names_a_segment_that_exists(scene: Scene) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation):
        new_span(scene.conn, uuid4(), 0, 3, "The")


def test_offsets_count_characters_not_bytes(conn: Connection) -> None:
    text = "ผู้ป่วยเป็นเบาหวาน ✓ and 😀 asthma"
    scene = make_scene(conn, text=text, content=b"thai note")
    quote = "asthma"
    start = text.index(quote)
    span = new_span(conn, scene.segment, start, start + len(quote), quote)
    assert write_fact(scene, span=span, condition={"condition_text": quote})


# --- evidence -----------------------------------------------------------------------------------


def test_a_second_run_that_finds_the_same_proposal_adds_a_link_not_a_fact(conn: Connection) -> None:
    scene = make_scene(conn)
    fact = write_fact(scene)
    from tests.db.helpers import new_extract_run

    second_run = new_extract_run(
        conn,
        scene.version,
        scene.parse_run,
        scene.prompt,
        status="running",
        model="another-model-1",
    )
    conn.execute(
        "INSERT INTO evidence_link (fact_id, source_span_id, processing_run_id) "
        "SELECT fact_id, source_span_id, %s FROM evidence_link WHERE fact_id = %s",
        (second_run, fact),
    )
    rows = conn.execute(
        "SELECT count(*) AS n FROM evidence_link WHERE fact_id = %s", (fact,)
    ).fetchone()
    assert rows == {"n": 2}


def test_the_same_link_by_the_same_run_is_stored_once(scene: Scene) -> None:
    fact = write_fact(scene)
    with pytest.raises(errors.UniqueViolation):
        scene.conn.execute(
            "INSERT INTO evidence_link (fact_id, source_span_id, processing_run_id) "
            "SELECT fact_id, source_span_id, processing_run_id FROM evidence_link "
            "WHERE fact_id = %s",
            (fact,),
        )


def test_evidence_must_lie_in_the_parse_the_run_read(conn: Connection) -> None:
    scene = make_scene(conn)
    other_parse = new_run(conn, scene.version, status="succeeded", component_version="2")
    other_segment = new_segment(conn, scene.version, other_parse, text=TEXT)
    start = TEXT.index(QUOTE)
    elsewhere = new_span(conn, other_segment, start, start + len(QUOTE), QUOTE)
    with pytest.raises(
        errors.IntegrityConstraintViolation, match="parse that the extraction run read"
    ):
        write_fact(scene, span=elsewhere)


def test_evidence_must_be_found_by_an_extract_run(scene: Scene) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation):  # a parse has no parent parse to match
        write_fact(scene, link_run=scene.parse_run)


def test_evidence_must_name_a_fact_and_a_span_that_exist(scene: Scene) -> None:
    with pytest.raises(errors.IntegrityConstraintViolation):
        scene.conn.execute(
            "INSERT INTO evidence_link (fact_id, source_span_id, processing_run_id) "
            "VALUES (%s, %s, %s)",
            (uuid4(), span_of(scene), scene.run),
        )


def test_the_only_evidence_role_yet_is_supports(scene: Scene) -> None:
    fact = write_fact(scene)
    span = span_of(scene, "chest pain")
    with pytest.raises(errors.CheckViolation):
        scene.conn.execute(
            "INSERT INTO evidence_link (fact_id, source_span_id, role, processing_run_id) "
            "VALUES (%s, %s, 'contradicts', %s)",
            (fact, span, scene.run),
        )


def test_evidence_about_another_subject_is_refused_even_if_the_fact_check_were_bypassed(
    conn: Connection,
) -> None:
    """Two layers guard the subject: the fact's own check and the evidence's. The second, alone."""
    scene = make_scene(conn)
    other = new_subject(conn, label="SYN-0099")
    conn.execute("ALTER TABLE fact DISABLE TRIGGER fact_check_subject")
    try:
        with pytest.raises(errors.IntegrityConstraintViolation, match="fact's own subject"):
            write_fact(scene, fact={"subject_id": other})
    finally:
        conn.execute("ALTER TABLE fact ENABLE TRIGGER fact_check_subject")


# --- nothing changes ----------------------------------------------------------------------------
# A fact may change in exactly two columns, its verification state and the decision behind it (M6);
# test_verification_schema.py covers that. Everything else about it, and every other table, is
# fixed.


@pytest.mark.parametrize(
    ("table", "assignment"),
    [
        ("fact", "created_at = created_at + interval '1 second'"),
        ("fact_revision", "polarity = 'negated'"),
        ("fact_condition", "condition_text = 'something else'"),
        ("source_span", "quote = quote"),
        ("evidence_link", "role = 'supports'"),
    ],
)
def test_no_fact_table_is_ever_updated_or_deleted(
    scene: Scene, table: str, assignment: str
) -> None:
    write_fact(scene)
    with pytest.raises(errors.IntegrityConstraintViolation):
        scene.conn.execute(f"UPDATE {table} SET {assignment}")  # noqa: S608  (constant names)
    with pytest.raises(errors.IntegrityConstraintViolation):
        scene.conn.execute(f"DELETE FROM {table}")  # noqa: S608  (constant names)
