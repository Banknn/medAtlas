"""What AI-ARCHITECTURE section 13 asks of an AI-originated item, as far as the entities answer it.

Section 13 lists ten questions the system must be able to answer about any AI-originated item. M4
built the entities behind the questions about a *call* (`ai_invocation`, `prompt_version`,
`ai_invocation_payload`). M5a adds the run link, the fact, and its evidence, which answer the
questions about a *fact*, and M6 adds `verification_decision`, which answers the last one: whether a
human verified or corrected it, and who. This file does two things:

1. it proves, with real calls and a real extraction, that every question that can be answered is
   answered, by following the stored links and not by reading one table; and
2. it holds the complete map of the ten questions, checked against the document itself, so a
   question cannot be added to section 13, or quietly forgotten here, without a test noticing.

Before M6 the tenth question was deferred and a test held that nothing could verify a fact. M6 moved
it into `ANSWERED` in the same change as the table that answers it: that is the point of the map.
"""

from datetime import timedelta
from pathlib import Path
from string import Template
from uuid import uuid4

import pytest

from medatlas.ai.client.fake_embedder import FakeEmbedder
from medatlas.ai.client.fake_provider import FakeProvider
from medatlas.ai.service import invocation_service, prompt_service, structured_output
from medatlas.ai.type.invocation import StructuredResult
from medatlas.document.client.blob_store import BlobStore
from medatlas.document.type.document import Document
from medatlas.extraction.service.prompt import EXTRACT_FACTS_V2
from medatlas.fact.type.fact import ConditionRevisionContent, Fact
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.processing.type.run import ProcessingRun
from medatlas.search.service import embed_stage
from medatlas.verification.service import verification_service
from medatlas.verification.type.verification import DecisionRequest
from tests import extraction_support as extraction
from tests.ai_support import ECHO, GOOD_JSON, MODEL, Answer, completion, key, rendered, sha256
from tests.db.extraction_helpers import (
    extract_runs,
    facts_of,
    parsed_document,
    queue_extraction,
    run_extract,
)
from tests.db.search_helpers import chunked_document, make_subject, run_worker

ARCHITECTURE_DOC = Path(__file__).resolve().parents[3] / "docs" / "AI-ARCHITECTURE.md"
EMBED_NOTE = b"# Visit\n\nChest pain on exertion.\n\nNo fever."

# Section 13 questions answered by stored links, and the test below that follows them.
ANSWERED = {
    "Which model and provider?",
    "Which prompt and version?",
    "What was provided as input?",
    "What did the model actually return?",
    "When? How long?",
    "Did it pass validation? Which layer rejected what?",
    "Which document, page/section, location?",
    "Which extraction method?",
    "What is its current state?",
    "Was it verified or corrected? By whom?",
}
# Answered by an entity a later milestone introduces. Since M6 there is none left; a question added
# to the document that no entity answers yet goes here, with the milestone that will answer it.
DEFERRED: dict[str, str] = {}

TOPIC = "pears"
INPUT_IDS = (uuid4(), uuid4())


def section_13_questions() -> list[str]:
    """The first column of the table under '## 13. AI Provenance'."""
    text = ARCHITECTURE_DOC.read_text(encoding="utf-8")
    section = text.split("## 13. AI Provenance", 1)[1].split("###", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("|")]
    questions = [row.split("|")[1].strip() for row in rows[2:]]  # skip the header and the rule
    return [q for q in questions if q]


@pytest.fixture
def retried_call(db: Database) -> StructuredResult[Answer]:
    """One question answered on the second try, with the rendered input captured."""
    provider = FakeProvider(
        {
            key(TOPIC): [completion("not json at all")],
            key(TOPIC, after=("json_invalid",)): [completion(GOOD_JSON)],
        }
    )
    return structured_output.generate(
        db, provider, ECHO, {"topic": TOPIC}, input_ids=INPUT_IDS, capture_input=True
    )


# --- the map itself -----------------------------------------------------------------------------


def test_every_section_13_question_is_accounted_for_exactly_once() -> None:
    in_the_document = section_13_questions()
    assert len(in_the_document) == 10
    mapped = [*ANSWERED, *DEFERRED]
    assert sorted(in_the_document) == sorted(mapped)
    assert len(set(mapped)) == len(mapped)


# --- the questions about a call -------------------------------------------------------------------


def test_which_model_and_provider(retried_call: StructuredResult[Answer]) -> None:
    for invocation in retried_call.invocations:
        assert invocation.provider == "fake"
        assert invocation.model == MODEL


def test_which_prompt_and_version(db: Database, retried_call: StructuredResult[Answer]) -> None:
    stored = prompt_service.register_prompt(db, ECHO)
    for invocation in retried_call.invocations:
        assert invocation.prompt_version_id == stored.id
    assert (stored.name, stored.version) == ("echo_test", 1)
    assert stored.template == ECHO.template
    assert stored.output_schema == prompt_service.output_schema_text(Answer)
    assert stored.content_hash == prompt_service.content_hash(ECHO)


def test_what_was_provided_as_input(db: Database, retried_call: StructuredResult[Answer]) -> None:
    first, second = retried_call.invocations
    stored = prompt_service.register_prompt(db, ECHO)

    assert first.input_ids == INPUT_IDS
    assert first.input_hash == sha256(rendered(TOPIC))

    # The input is not kept by default, but it can be reproduced from the stored prompt version, the
    # caller's variables, and (for a retry) the recorded reason codes. The hashes prove it.
    reproduced = Template(stored.template).substitute(topic=TOPIC)
    assert sha256(reproduced) == first.input_hash
    assert (
        sha256(structured_output.correction_input(reproduced, first.reason_codes))
        == second.input_hash
    )

    # Where capture was switched on, the input itself is kept, and it is the same text.
    payload = invocation_service.get_payload(db, first.id)
    assert payload is not None
    assert payload.captured_input == reproduced


def test_what_did_the_model_actually_return(
    db: Database, retried_call: StructuredResult[Answer]
) -> None:
    first, second = retried_call.invocations
    first_payload = invocation_service.get_payload(db, first.id)
    second_payload = invocation_service.get_payload(db, second.id)
    assert first_payload is not None
    assert second_payload is not None
    assert first_payload.raw_output == "not json at all"
    assert second_payload.raw_output == GOOD_JSON
    assert first.output_hash == sha256("not json at all")
    assert second.output_hash == sha256(GOOD_JSON)


def test_what_the_model_returned_can_still_be_identified_after_its_text_is_purged(
    db: Database, retried_call: StructuredResult[Answer]
) -> None:
    invocation_service.purge_payloads(db, older_than=timedelta(0))
    first, second = retried_call.invocations
    after = invocation_service.get_invocation(db, second.id)
    payload = invocation_service.get_payload(db, second.id)
    assert payload is not None
    assert payload.raw_output is None
    assert after.output_hash == sha256(GOOD_JSON)  # the hash survives, so the text can be checked
    assert after.output_chars == len(GOOD_JSON)
    assert invocation_service.get_invocation(db, first.id).output_hash == sha256("not json at all")


def test_when_and_how_long(retried_call: StructuredResult[Answer]) -> None:
    first, second = retried_call.invocations
    for invocation in (first, second):
        assert invocation.created_at.tzinfo is not None
        assert isinstance(invocation.latency_ms, int)
        assert invocation.latency_ms >= 0
    assert first.created_at <= second.created_at


# --- validation, per call ------------------------------------------------------------


def test_did_it_pass_validation_and_which_layer_rejected_what(
    db: Database, retried_call: StructuredResult[Answer]
) -> None:
    first, second = retried_call.invocations
    # The parse layer rejected the first answer; the second passed every layer.
    assert (first.outcome, first.reason_codes) == ("unparseable", ("json_invalid",))
    assert (second.outcome, second.reason_codes) == ("ok", ())

    # The schema layer is told apart from the parse layer, and says which kind of problem it found.
    wrong_type = completion('{"value": "three", "label": "three"}')
    schema_failure = structured_output.generate(
        db,
        FakeProvider({key("plums"): [wrong_type]}),
        ECHO,
        {"topic": "plums"},
        max_attempts=1,
    ).final
    assert (schema_failure.outcome, schema_failure.reason_codes) == (
        "schema_invalid",
        ("int_type",),
    )


# --- the questions about a fact: follow the links from a stored fact -----------------------------

Scene = tuple[Document, ProcessingRun, Fact]
NOTE = "SYNTHETIC NOTE. The patient has type 2 diabetes mellitus. No chest pain."
DIABETES = extraction.proposal("p1", "type 2 diabetes mellitus")
INVENTED = extraction.proposal("p1", "invented words")


@pytest.fixture
def extraction_scene(db: Database, store: BlobStore) -> Scene:
    """A note extracted once: one good proposal stored, one with invented words rejected."""
    document = parsed_document(db, store, NOTE)
    queue_extraction(db, document)
    run_extract(db, extraction.always(extraction.reply(DIABETES, INVENTED)))
    (run,) = extract_runs(db, document)
    (fact,) = facts_of(db, document)
    return document, run, fact


def test_which_document_page_section_and_location(db: Database, extraction_scene: Scene) -> None:
    document, _, fact = extraction_scene
    (evidence,) = fact.evidence
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT v.id AS version_id, v.document_id, g.path, g.text FROM segment AS g "
            "JOIN document_version AS v ON v.id = g.document_version_id WHERE g.id = %s",
            (evidence.segment_id,),
        ).fetchone()
    assert row is not None
    assert row["document_id"] == document.id
    assert row["version_id"] == document.latest_version.id
    assert row["path"] == evidence.segment_path == "p1"  # the section/paragraph
    assert row["text"][evidence.start_offset : evidence.end_offset] == evidence.quote  # the place
    assert evidence.quote == "type 2 diabetes mellitus"


def test_which_extraction_method(db: Database, extraction_scene: Scene) -> None:
    _, run, fact = extraction_scene
    assert fact.producer.run_id == run.id
    assert (fact.producer.component_name, fact.producer.component_version) == (
        "extract_facts",
        "2",
    )
    assert (fact.producer.provider, fact.producer.model) == ("fake", extraction.MODEL)
    assert fact.producer.finished_at is not None

    # The run names its prompt version and the parse it read; its calls name the run.
    prompt = prompt_service.register_prompt(db, EXTRACT_FACTS_V2)
    assert run.prompt_version_id == prompt.id
    with db.transaction() as conn:
        calls = conn.execute(
            "SELECT prompt_version_id, provider, model, outcome FROM ai_invocation "
            "WHERE processing_run_id = %s",
            (run.id,),
        ).fetchall()
    assert [(c["prompt_version_id"], c["provider"], c["model"]) for c in calls] == [
        (prompt.id, "fake", extraction.MODEL)
    ]


def test_did_it_pass_validation_at_the_run_level(db: Database, extraction_scene: Scene) -> None:
    _, run, _ = extraction_scene
    # The run summarises what validation did to the model's proposals ...
    assert (run.proposals_accepted, run.proposals_corroborated, run.proposals_rejected) == (1, 0, 1)
    # ... and the call says which layer rejected which proposal, by position and code.
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT i.outcome, r.proposal_index, r.layer, r.reason_code FROM ai_invocation AS i "
            "JOIN ai_invocation_rejection AS r ON r.invocation_id = i.id "
            "WHERE i.processing_run_id = %s",
            (run.id,),
        ).fetchall()
    assert [(r["outcome"], r["proposal_index"], r["layer"], r["reason_code"]) for r in rows] == [
        ("domain_invalid", 1, "evidence", "quote_not_found")
    ]


def test_what_is_its_current_state(extraction_scene: Scene) -> None:
    _, _, fact = extraction_scene
    assert fact.origin == "ai_extracted"  # where it came from
    assert fact.verification_state == "unverified"  # nobody has checked it
    assert fact.certainty == "stated"  # how sure the document itself is
    assert fact.revision_number == 1  # the original, as extracted


def test_was_it_verified_or_corrected_and_by_whom(db: Database, extraction_scene: Scene) -> None:
    """Follow the stored links from a fact to the person, the words, and the original."""
    _, _, fact = extraction_scene
    corrected = verification_service.decide(
        db,
        get_actor(),
        fact.id,
        DecisionRequest(
            decision="correct",
            reason="The note says it is newly diagnosed",
            correction=ConditionRevisionContent(
                fact_type="condition",
                condition_text="type 2 diabetes mellitus, newly diagnosed",
                polarity="affirmed",
                experiencer="subject",
                modality="actual",
                certainty="stated",
            ),
        ),
    )
    assert corrected.fact.verification_state == "corrected"  # the current state ...
    with db.transaction() as conn:
        # ... is the result of its latest decision, which names the person, the time, and the words
        row = conn.execute(
            "SELECT d.decision, d.reason, d.decided_at, d.revision_number, u.display_name, "
            "       f.verification_state, f.last_decision_number "
            "FROM fact AS f JOIN verification_decision AS d "
            "  ON d.fact_id = f.id AND d.decision_number = f.last_decision_number "
            "JOIN app_user AS u ON u.id = d.reviewer_id WHERE f.id = %s",
            (fact.id,),
        ).fetchone()
        # and the revision it made is the person's, while the original is still the model's.
        revisions = conn.execute(
            "SELECT revision_number, created_by_run_id, created_by_user_id, c.condition_text "
            "FROM fact_revision JOIN fact_condition AS c USING (fact_id, revision_number) "
            "WHERE fact_id = %s ORDER BY revision_number",
            (fact.id,),
        ).fetchall()
    assert row is not None
    assert (row["decision"], row["reason"], row["revision_number"]) == (
        "correct",
        "The note says it is newly diagnosed",
        2,
    )
    assert (row["display_name"], row["verification_state"]) == ("Local user", "corrected")
    assert row["decided_at"] is not None
    assert [(r["revision_number"], r["condition_text"]) for r in revisions] == [
        (1, "type 2 diabetes mellitus"),
        (2, "type 2 diabetes mellitus, newly diagnosed"),
    ]
    assert revisions[0]["created_by_run_id"] is not None  # the extraction's original ...
    assert revisions[0]["created_by_user_id"] is None
    assert revisions[1]["created_by_run_id"] is None  # ... and the reviewer's correction
    assert revisions[1]["created_by_user_id"] is not None


# --- a vector (ADR-0014 amendment, item 6) -------------------------------------------------------
# An embedding is not a model's answer to a prompt, so it leaves no `ai_invocation`. The ten
# questions are answered for it through its run and its row.


def test_a_vector_answers_the_questions_through_its_run_and_its_row(
    db: Database, store: BlobStore
) -> None:
    document, chunk_run = chunked_document(db, store, make_subject(db), EMBED_NOTE)
    invocations_before = _count(db, "ai_invocation")
    started = embed_stage.start_embed(db, document.id, document.latest_version.id, FakeEmbedder())
    run_worker(db, store)
    with db.transaction() as conn:
        rows = conn.execute(
            """
            SELECT e.created_at, e.model, e.dimension, e.vector,
                   r.id AS run_id, r.stage, r.component_name, r.component_version, r.provider,
                   r.model AS run_model, r.prompt_version_id, r.status, r.started_at, r.finished_at,
                   r.parent_run_id, r.error_code,
                   c.start_offset, c.end_offset, c.text, s.path, s.text AS segment_text,
                   v.id AS version_id, v.document_id
            FROM embedding AS e
            JOIN processing_run AS r ON r.id = e.processing_run_id
            JOIN text_chunk AS c ON c.id = e.text_chunk_id
            JOIN segment AS s ON s.id = c.segment_id
            JOIN document_version AS v ON v.id = c.document_version_id
            """
        ).fetchall()
    assert rows
    for row in rows:
        # which document, section, and location: chunk -> segment -> version -> document
        assert row["document_id"] == document.id
        assert row["version_id"] == document.latest_version.id
        assert row["segment_text"][row["start_offset"] : row["end_offset"]] == row["text"]
        assert row["path"]
        # which method; which model and provider (the run's, and the row says the same)
        assert (row["stage"], row["component_name"], row["component_version"]) == (
            "embed",
            "embed_chunks",
            "1",
        )
        assert (row["provider"], row["run_model"]) == ("fake-embedding", "fake-char-pattern@1")
        assert row["model"] == row["run_model"]
        # which prompt: none, because an embedding has none; which run it read: the chunk run
        assert row["prompt_version_id"] is None
        assert (row["run_id"], row["parent_run_id"]) == (started.run.id, chunk_run.id)
        # what was provided as input: the chunk's text, which is the segment's text at its offsets
        assert row["text"]
        # what came back: the vector itself, in the row (there is no payload to purge)
        assert len(row["vector"]) == row["dimension"] == 256
        # did it pass validation: the run succeeded (a run that failed a check left no row)
        assert (row["status"], row["error_code"]) == ("succeeded", None)
        # when
        assert row["started_at"] <= row["finished_at"]
        assert row["created_at"] is not None
    # a vector is derived data: nothing is verified or corrected, and no model call was recorded
    assert _count(db, "ai_invocation") == invocations_before


def _count(db: Database, table: str) -> int:
    with db.transaction() as conn:
        row = conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()  # noqa: S608  (constant)
    assert row is not None
    return int(row["n"])
