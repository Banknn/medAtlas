"""Keyword search through the real service, on a private database (ADR-0024).

The scene is one assigned document whose single paragraph holds the sentences the typed-fact
helpers quote, so a condition, an observation, a medication statement, a procedure, and an event
can all be written for it, and one chunk holds the whole paragraph.
"""

from datetime import UTC, date, datetime
from uuid import UUID

import pytest

from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from medatlas.search.repo import fact_search_repo
from medatlas.search.service import search_service
from medatlas.search.type.search import DEFAULT_STATES, SearchFilters, SearchResults
from tests.db.fact_helpers import (
    MED_TEXT,
    OBS_TEXT,
    PROC_TEXT,
    QUOTE,
    TEXT,
    Scene,
    make_scene,
    shared_span,
    write_event,
    write_fact,
    write_medication,
    write_observation,
    write_procedure,
)
from tests.db.helpers import new_chunk, new_chunk_run
from tests.db.verification_helpers import correct, decide

ALL_TEXT = " ".join([TEXT, OBS_TEXT, MED_TEXT, PROC_TEXT])
EVERYTHING = SearchFilters(states=("unverified", "verified", "corrected", "rejected"))


def _scene(conn: Connection, *, label: str = "SYN-0001", chunked: bool = True) -> Scene:
    scene = make_scene(conn, text=ALL_TEXT, label=label)
    if chunked:
        chunk_run = new_chunk_run(conn, scene.version, scene.parse_run, status="succeeded")
        new_chunk(conn, chunk_run, scene.version, scene.parse_run, scene.segment, text=ALL_TEXT)
    return scene


def _all_facts(scene: Scene) -> dict[str, UUID]:
    return {
        "condition": write_fact(scene),
        "observation": write_observation(scene),
        "medication": write_medication(scene),
        "procedure": write_procedure(scene),
        "event": write_event(scene),
    }


def _search(
    db: Database, scene: Scene, query: str, *, filters: SearchFilters | None = None, limit: int = 20
) -> SearchResults:
    return search_service.search_subject(
        db, scene.subject, query, filters=filters or SearchFilters(), limit=limit
    )


def _refusal(db: Database, scene: Scene, phrase: str) -> str | None:
    """The code of the error a phrase raises, or None if it was searched."""
    try:
        _search(db, scene, phrase)
    except AppError as error:
        return error.code
    return None


def _fact_ids(results: SearchResults) -> set[UUID]:
    return {hit.entry.fact.id for hit in results.facts.items}


# --- passages -----------------------------------------------------------------------------------


def test_a_passage_is_found_by_a_word_whatever_its_case(db: Database, conn: Connection) -> None:
    scene = _scene(conn)
    results = _search(db, scene, "CHEST Pain")
    assert results.passages.total == 1
    hit = results.passages.items[0]
    assert hit.text == ALL_TEXT
    assert (hit.segment_path, hit.segment_ordinal) == ("p1", 1)
    assert (hit.start_offset, hit.end_offset) == (0, len(ALL_TEXT))
    assert hit.document.document_id == scene.document
    assert hit.document.version_id == scene.version
    assert hit.document.version_number == 1
    assert hit.score > 0


def test_the_words_that_matched_are_given_as_ranges_of_the_text(
    db: Database, conn: Connection
) -> None:
    scene = _scene(conn)
    hit = _search(db, scene, "chest pain").passages.items[0]
    marked = [hit.text[h.start : h.end] for h in hit.highlights]
    assert marked == ["chest", "pain"]
    assert hit.matched_terms == ("chest", "pain")


def test_words_are_whole_words_with_no_stemming(db: Database, conn: Connection) -> None:
    scene = _scene(conn)
    assert _search(db, scene, "diabetes").passages.total == 1
    assert _search(db, scene, "diabet").passages.total == 0  # a part of a word is not a word
    assert _search(db, scene, "pains").passages.total == 0  # and a plural is another word


def test_quotes_ask_for_the_words_next_to_each_other(db: Database, conn: Connection) -> None:
    scene = _scene(conn)
    assert _search(db, scene, '"chest pain"').passages.total == 1
    assert _search(db, scene, '"pain chest"').passages.total == 0
    assert _search(db, scene, "pain chest").passages.total == 1  # both words, in any order


def test_or_allows_either_word_and_a_minus_excludes_a_word(db: Database, conn: Connection) -> None:
    scene = _scene(conn)
    assert _search(db, scene, "zzz or metformin").passages.total == 1
    assert _search(db, scene, "zzz metformin").passages.total == 0
    assert _search(db, scene, "metformin -appendectomy").passages.total == 0
    assert _search(db, scene, "metformin -zzz").passages.total == 1


def test_numbers_and_units_are_words_too(db: Database, conn: Connection) -> None:
    scene = _scene(conn)
    hit = _search(db, scene, "118 g/L").passages.items[0]
    assert {hit.text[h.start : h.end] for h in hit.highlights} == {"118", "g/L"}


@pytest.mark.parametrize("phrase", ["", "   ", "\n\t"])
def test_a_blank_phrase_is_refused(db: Database, conn: Connection, phrase: str) -> None:
    scene = _scene(conn)
    with pytest.raises(AppError) as error:
        _search(db, scene, phrase)
    assert (error.value.code, error.value.status_code) == ("invalid_query", 422)


@pytest.mark.parametrize("phrase", ["!!!", "()", "-", "-fever", "pain or -fever", "-pain -fever"])
def test_a_phrase_that_asks_for_no_word_is_refused_and_never_searched(
    db: Database, conn: Connection, phrase: str
) -> None:
    scene = _scene(conn)
    with pytest.raises(AppError) as error:
        _search(db, scene, phrase)
    assert (error.value.code, error.value.status_code) == ("invalid_query", 422)


def test_a_phrase_that_is_too_long_or_has_control_characters_is_refused(
    db: Database, conn: Connection
) -> None:
    scene = _scene(conn)
    with pytest.raises(AppError) as error:
        _search(db, scene, "pain " * 50)
    assert error.value.code == "invalid_query"
    with pytest.raises(AppError) as error:
        _search(db, scene, "pain\x00")
    assert error.value.code == "invalid_query"


@pytest.mark.parametrize(
    "phrase",
    [
        "'; DROP TABLE text_chunk; --",
        "pain' OR '1'='1",
        'pain" OR "1"="1',
        "pain & ! | ( ) <-> :* '' \\",
        "%_ \\x",
        "ไทย ผู้ป่วย",
        "'" * 40,
        "chest <-> pain & (fever | !cough)",
    ],
)
def test_a_phrase_is_only_ever_data(db: Database, conn: Connection, phrase: str) -> None:
    """Whatever is typed is bound as a parameter and read by a parser that cannot fail on it."""
    scene = _scene(conn)
    assert _refusal(db, scene, phrase) in (None, "invalid_query")  # nothing else can go wrong
    assert conn.execute("SELECT count(*) AS n FROM text_chunk").fetchone() == {"n": 1}


def test_an_error_never_repeats_the_phrase(db: Database, conn: Connection) -> None:
    scene = _scene(conn)
    secret = "zzsecretzz " * 30
    with pytest.raises(AppError) as error:
        _search(db, scene, secret)
    assert "zzsecret" not in error.value.title


def test_an_unknown_subject_is_not_found(db: Database, conn: Connection) -> None:
    from uuid import uuid4

    _scene(conn)
    with pytest.raises(AppError) as error:
        search_service.search_subject(db, uuid4(), "pain", filters=SearchFilters(), limit=5)
    assert (error.value.code, error.value.status_code) == ("subject_not_found", 404)


def test_a_range_that_ends_before_it_starts_is_refused(db: Database, conn: Connection) -> None:
    scene = _scene(conn)
    with pytest.raises(AppError) as error:
        _search(
            db,
            scene,
            "pain",
            filters=SearchFilters(date_from=date(2024, 5, 1), date_to=date(2024, 4, 1)),
        )
    assert (error.value.code, error.value.status_code) == ("invalid_date_range", 422)


# --- what is searched ---------------------------------------------------------------------------


def test_only_the_chunks_of_the_latest_succeeded_chunk_run_are_searched(
    db: Database, conn: Connection
) -> None:
    scene = _scene(conn)  # its chunk run finished at the helpers' usual time, with ALL_TEXT
    later = new_chunk_run(
        conn,
        scene.version,
        scene.parse_run,
        status="succeeded",
        component_version="2",
        finished_at=datetime(2026, 10, 1, 9, 30, tzinfo=UTC),
    )
    # the later chunking cut the same paragraph differently: only its first sentence is a chunk
    new_chunk(conn, later, scene.version, scene.parse_run, scene.segment, text=TEXT)
    found = _search(db, scene, "diabetes")
    assert found.passages.total == 1, "the same words in two runs are one passage, not two"
    assert found.passages.items[0].text == TEXT, "and it is the later run's"
    assert _search(db, scene, "metformin").passages.total == 0, "the earlier run is not searched"


def test_the_chunks_of_a_run_that_has_not_succeeded_are_not_searched(
    db: Database, conn: Connection
) -> None:
    scene = _scene(conn, chunked=False)
    queued = new_chunk_run(conn, scene.version, scene.parse_run, status="queued")
    new_chunk(conn, queued, scene.version, scene.parse_run, scene.segment, text=ALL_TEXT)
    assert _search(db, scene, "chest pain").passages.total == 0


def test_a_search_never_returns_another_subjects_records(db: Database, conn: Connection) -> None:
    mine = _scene(conn, label="SYN-MINE")
    other = _scene(conn, label="SYN-OTHER")
    _all_facts(mine)
    _all_facts(other)
    results = _search(db, mine, "chest pain metformin")
    assert {hit.document.document_id for hit in results.passages.items} == {mine.document}
    assert results.facts.total == 0  # the words are in the facts' own words only for some kinds
    results = _search(db, mine, "metformin")
    assert {hit.entry.fact.subject_id for hit in results.facts.items} == {mine.subject}
    assert {hit.entry.context.document_id for hit in results.facts.items} == {mine.document}


def test_a_document_with_no_subject_is_in_no_search(db: Database, conn: Connection) -> None:
    from tests.db.helpers import new_document, new_run, new_segment, new_version

    scene = _scene(conn)
    document = new_document(conn)  # unassigned
    version = new_version(conn, document, content=b"chest pain unassigned")
    parse = new_run(conn, version, status="succeeded")
    segment = new_segment(conn, version, parse, text="chest pain unassigned")
    run = new_chunk_run(conn, version, parse, status="succeeded")
    new_chunk(conn, run, version, parse, segment, text="chest pain unassigned")
    found = _search(db, scene, "unassigned")
    assert found.passages.total == 0
    assert search_service.search_passages(db, [scene.subject], "unassigned", limit=5).total == 0


def test_the_evaluation_search_spans_the_subjects_it_names(db: Database, conn: Connection) -> None:
    first = _scene(conn, label="SYN-ONE")
    second = _scene(conn, label="SYN-TWO")
    both = search_service.search_passages(db, [first.subject, second.subject], "pain", limit=10)
    assert both.total == 2
    one = search_service.search_passages(db, [first.subject], "pain", limit=10)
    assert one.total == 1
    assert one.items[0].document.document_id == first.document
    assert one.items[0].highlights == (), "the evaluation does not mark words"


# --- facts: which words are searched ------------------------------------------------------------


def test_a_fact_is_found_by_the_words_of_its_kind(db: Database, conn: Connection) -> None:
    scene = _scene(conn)
    facts = _all_facts(scene)
    expected = {
        "diabetes": facts["condition"],
        "haemoglobin": facts["observation"],
        "118": facts["observation"],
        "umol": None,
        "metformin": facts["medication"],
        "500": facts["medication"],
        "orally": facts["medication"],
        "twice": facts["medication"],
        "restarted": facts["medication"],
        "appendectomy": facts["procedure"],
        "admitted": facts["event"],
    }
    for word, fact_id in expected.items():
        found = _fact_ids(_search(db, scene, word))
        assert found == ({fact_id} if fact_id else set()), word


def test_a_fact_hit_is_the_fact_as_the_fact_endpoints_return_it(
    db: Database, conn: Connection
) -> None:
    scene = _scene(conn)
    write_fact(scene)
    hit = _search(db, scene, "diabetes").facts.items[0]
    fact = hit.entry.fact
    assert (fact.verification_state, fact.certainty, fact.polarity) == (
        "unverified",
        "stated",
        "affirmed",
    )
    assert fact.origin == "ai_extracted"
    assert fact.evidence
    assert hit.entry.context.document_id == scene.document
    assert hit.document.version_id == scene.version


def test_the_words_that_matched_in_a_fact_are_given_by_field(
    db: Database, conn: Connection
) -> None:
    scene = _scene(conn)
    write_observation(scene)
    hit = _search(db, scene, "haemoglobin g/l").facts.items[0]
    by_field = {m.field: m for m in hit.matched_fields}
    assert set(by_field) == {"name", "unit"}
    name = by_field["name"]
    assert name.text[name.highlights[0].start : name.highlights[0].end] == "Haemoglobin"
    assert hit.matched_terms == ("haemoglobin", "g/l")


def test_the_evidence_quote_the_time_and_mappings_are_not_searched(
    db: Database, conn: Connection
) -> None:
    scene = _scene(conn)
    write_medication(scene)  # its time is "2024-03-07", in the document but not in the fact's words
    assert _fact_ids(_search(db, scene, "2024-03-07")) == set()
    assert _search(db, scene, "2024-03-07").passages.total == 1  # but the document has it


def test_a_fact_is_searched_by_its_current_revision_only(db: Database, conn: Connection) -> None:
    scene = _scene(conn)
    fact_id = write_fact(scene)
    assert _fact_ids(_search(db, scene, "diabetes")) == {fact_id}
    correct(conn, fact_id)  # revision 2: "type 2 diabetes mellitus, as the reviewer reads it"
    assert _fact_ids(_search(db, scene, "reviewer")) == {fact_id}
    hit = _search(db, scene, "reviewer").facts.items[0]
    assert (hit.entry.fact.revision_number, hit.entry.fact.verification_state) == (2, "corrected")
    assert hit.entry.fact.polarity == "negated"  # the correction's attributes, shown with the hit


def test_the_words_of_an_earlier_revision_no_longer_match(db: Database, conn: Connection) -> None:
    from tests.db.verification_helpers import write_correction_revision

    scene = _scene(conn)
    fact_id = write_fact(scene)
    with conn.transaction():
        write_correction_revision(
            conn, fact_id, content={"condition_text": "hypertension, as the reviewer reads it"}
        )
        from tests.db.verification_helpers import insert_decision, move_fact

        insert_decision(
            conn,
            fact_id,
            decision="correct",
            number=1,
            from_state="unverified",
            revision=2,
        )
        move_fact(conn, fact_id, state="corrected", number=1)
    assert _fact_ids(_search(db, scene, "diabetes")) == set()  # the original words are history
    assert _fact_ids(_search(db, scene, "hypertension")) == {fact_id}
    # the document still has the original words, as a passage
    assert _search(db, scene, "diabetes").passages.total == 1


# --- facts: states ------------------------------------------------------------------------------


def test_a_rejected_fact_is_found_only_when_the_search_names_rejected(
    db: Database, conn: Connection
) -> None:
    scene = _scene(conn)
    fact_id = write_fact(scene)
    decide(conn, fact_id, "reject")
    assert _fact_ids(_search(db, scene, "diabetes")) == set()
    assert _fact_ids(_search(db, scene, "diabetes", filters=EVERYTHING)) == {fact_id}
    only_rejected = SearchFilters(states=("rejected",))
    hit = _search(db, scene, "diabetes", filters=only_rejected).facts.items[0]
    assert hit.entry.fact.verification_state == "rejected"


def test_the_default_states_are_everything_but_rejected(db: Database, conn: Connection) -> None:
    assert DEFAULT_STATES == ("unverified", "verified", "corrected")
    scene = _scene(conn)
    kept = write_fact(scene, proposal="kept", span=shared_span(scene, QUOTE))
    verified = write_fact(scene, proposal="verified", span=shared_span(scene, QUOTE))
    decide(conn, verified, "verify")
    assert _fact_ids(_search(db, scene, "diabetes")) == {kept, verified}
    assert _fact_ids(
        _search(db, scene, "diabetes", filters=SearchFilters(states=("verified",)))
    ) == {verified}


# --- facts: filters -----------------------------------------------------------------------------


def test_a_date_range_keeps_dated_facts_that_overlap_it_and_never_removes_an_undated_one(
    db: Database, conn: Connection
) -> None:
    scene = _scene(conn)
    condition = write_fact(scene)  # a condition has no time
    observation = write_observation(scene)  # 2024-03-04
    medication = write_medication(scene)  # 2024-03-07
    query = "diabetes or haemoglobin or metformin"
    both = _fact_ids(
        _search(
            db,
            scene,
            query,
            filters=SearchFilters(date_from=date(2024, 3, 1), date_to=date(2024, 3, 31)),
        )
    )
    assert both == {condition, observation, medication}
    later = _fact_ids(_search(db, scene, query, filters=SearchFilters(date_from=date(2024, 3, 5))))
    assert later == {condition, medication}
    earlier = _fact_ids(_search(db, scene, query, filters=SearchFilters(date_to=date(2024, 3, 5))))
    assert earlier == {condition, observation}
    outside = _fact_ids(
        _search(db, scene, query, filters=SearchFilters(date_from=date(2025, 1, 1)))
    )
    assert outside == {condition}


def test_the_document_type_narrows_passages_and_facts(db: Database, conn: Connection) -> None:
    scene = _scene(conn)
    fact_id = write_fact(scene)
    kind = conn.execute(
        "SELECT document_type FROM document WHERE id = %s", (scene.document,)
    ).fetchone()
    assert kind is not None
    own = SearchFilters(document_types=(kind["document_type"],))
    other = SearchFilters(
        document_types=("letter" if kind["document_type"] != "letter" else "note",)
    )
    found = _search(db, scene, "diabetes", filters=own)
    assert found.passages.total == 1
    assert _fact_ids(found) == {fact_id}
    missed = _search(db, scene, "diabetes", filters=other)
    assert missed.passages.total == 0
    assert _fact_ids(missed) == set()


def test_the_documents_date_narrows_passages_and_a_document_with_no_date_is_never_removed(
    db: Database, conn: Connection
) -> None:
    from tests.db.helpers import new_run, new_segment, new_version

    scene = _scene(conn)  # its version has no recorded document date
    far = SearchFilters(date_from=date(2030, 1, 1))
    assert _search(db, scene, "pain", filters=far).passages.total == 1
    dated = new_version(
        conn,
        scene.document,
        content=b"dated pain",
        number=2,
        document_date=date(2024, 3, 1),
        document_date_precision="month",
    )
    parse = new_run(conn, dated, status="succeeded")
    segment = new_segment(conn, dated, parse, text="dated pain")
    run = new_chunk_run(conn, dated, parse, status="succeeded")
    new_chunk(conn, run, dated, parse, segment, text="dated pain")
    overlapping = SearchFilters(date_from=date(2024, 3, 31), date_to=date(2024, 4, 5))
    assert _search(db, scene, "dated", filters=overlapping).passages.total == 1, (
        "March 2024 is the whole month, so it overlaps 31 March"
    )
    assert (
        _search(
            db, scene, "dated", filters=SearchFilters(date_from=date(2024, 4, 1))
        ).passages.total
        == 0
    )
    hit = _search(db, scene, "dated").passages.items[0]
    assert (hit.document.version_number, hit.document.document_date.to_text()) == (2, "2024-03")  # type: ignore[union-attr]


# --- order, size, and the indexes ---------------------------------------------------------------


def test_the_list_is_cut_at_the_limit_and_says_how_many_matched(
    db: Database, conn: Connection
) -> None:
    scene = _scene(conn)
    for n in range(5):
        write_fact(scene, proposal=f"d{n}", span=shared_span(scene, QUOTE))
    results = _search(db, scene, "diabetes", limit=2)
    assert (len(results.facts.items), results.facts.total) == (2, 5)


def test_the_same_data_gives_the_same_order(db: Database, conn: Connection) -> None:
    scene = _scene(conn)
    for n in range(6):
        write_fact(scene, proposal=f"d{n}", span=shared_span(scene, QUOTE))
    first = [hit.entry.fact.id for hit in _search(db, scene, "diabetes").facts.items]
    again = [hit.entry.fact.id for hit in _search(db, scene, "diabetes").facts.items]
    assert first == again
    assert len(set(first)) == 6


def test_the_words_each_query_matches_are_the_words_each_index_holds(conn: Connection) -> None:
    """The expression the queries use is the one migration 0019 indexed, so no search scans.

    The planner may still start a join elsewhere on a table this small, so this asks the narrower
    question that matters: with scans off, a lookup by the repo's own expression finds its index.
    """
    scene = _scene(conn)
    _all_facts(scene)
    conn.execute("SET enable_seqscan = off")  # the database is private to this test
    indexes = {
        "condition": "fact_condition_fts_idx",
        "observation": "fact_observation_fts_idx",
        "medication_statement": "fact_medication_statement_fts_idx",
        "procedure": "fact_procedure_fts_idx",
        "event": "fact_event_fts_idx",
    }
    assert {kind.fact_type for kind in fact_search_repo.KINDS} == set(indexes)
    for kind in fact_search_repo.KINDS:
        plan = "\n".join(
            str(row)
            for row in conn.execute(
                f"EXPLAIN SELECT 1 FROM {kind.table} AS t"  # noqa: S608  (constant names)
                f" WHERE to_tsvector('simple', {kind.words})"
                " @@ websearch_to_tsquery('simple', %s)",
                ("pain",),
            ).fetchall()
        )
        assert indexes[kind.fact_type] in plan, kind.fact_type
    passage_plan = "\n".join(
        str(row)
        for row in conn.execute(
            "EXPLAIN SELECT id FROM text_chunk WHERE tsv @@ websearch_to_tsquery('simple', %s)",
            ("pain",),
        ).fetchall()
    )
    assert "text_chunk_tsv_idx" in passage_plan


def test_the_configuration_in_the_migration_is_the_one_in_the_code() -> None:
    from pathlib import Path

    from medatlas.platform import migrations
    from medatlas.search.type.chunking import FTS_CONFIG

    sql = (Path(migrations.MIGRATIONS_DIR) / "0019_text_chunk.sql").read_text()
    assert sql.count(f"to_tsvector('{FTS_CONFIG}'") == 6  # the chunks' column and five indexes
    assert "to_tsvector('english'" not in sql
