"""What AI-ARCHITECTURE section 13 asks of an AI call, as far as M4's entities can answer it.

Section 13 lists ten questions the system must be able to answer about any AI-originated item. M4
owns the entities behind some of them (`ai_invocation`, `prompt_version`, `ai_invocation_payload`);
the others are answered through entities that later milestones introduce, and the roadmap says so
(ROADMAP section 6, the 2026-10-13 clarification of M4's test line). This file does two things:

1. it proves, with one real call, that every question M4 can answer is answered; and
2. it holds the complete map of the ten questions, checked against the document itself, so a
   question cannot be added to section 13, or quietly forgotten here, without a test noticing.

When M5a adds the run link, `DEFERRED` and the "do not exist yet" test below must change in the same
commit: that is the point of them.
"""

from datetime import timedelta
from pathlib import Path
from string import Template
from uuid import uuid4

import pytest

from medatlas.ai.client.fake_provider import FakeProvider
from medatlas.ai.service import invocation_service, prompt_service, structured_output
from medatlas.ai.type.invocation import StructuredResult
from medatlas.platform.db import Database
from tests.ai_support import ECHO, GOOD_JSON, MODEL, Answer, completion, key, rendered, sha256

ARCHITECTURE_DOC = Path(__file__).resolve().parents[3] / "docs" / "AI-ARCHITECTURE.md"

# Section 13 questions that M4's entities answer, and the milestone check below that proves each.
ANSWERED = {
    "Which model and provider?",
    "Which prompt and version?",
    "What was provided as input?",
    "What did the model actually return?",
    "When? How long?",
}
# Answered per call, but the other half lives on a later entity.
PARTLY = {
    "Did it pass validation? Which layer rejected what?": (
        "per call: outcome and reason codes on ai_invocation (here). "
        "Run level: a validation summary on processing_run (M5a)."
    ),
}
# Answered through entities M4 does not have; the milestone that introduces them adds the link.
DEFERRED = {
    "Which document, page/section, location?": "M5a: fact, source_span, evidence_link",
    "Which extraction method?": "M5a: ai_invocation.processing_run_id -> processing_run",
    "Was it verified or corrected? By whom?": "M6: verification_decision; M5a: fact_revision",
    "What is its current state?": "M5a: fact.origin, verification_state, certainty",
}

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
    mapped = [*ANSWERED, *PARTLY, *DEFERRED]
    assert sorted(in_the_document) == sorted(mapped)
    assert len(set(mapped)) == len(mapped)


def test_the_links_that_belong_to_later_milestones_do_not_exist_yet(db: Database) -> None:
    """M4 neither links an invocation to a run nor builds the entities behind the other links.

    If this fails because M5a added `processing_run_id`, update `DEFERRED` and this test with it.
    """
    with db.transaction() as conn:
        columns = {
            row["column_name"]
            for row in conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'ai_invocation'"
            ).fetchall()
        }
        tables = {
            row["table_name"]
            for row in conn.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
            ).fetchall()
        }
    assert "processing_run_id" not in columns
    for later in ("fact", "source_span", "evidence_link", "fact_revision", "verification_decision"):
        assert later not in tables


# --- the questions M4 answers -------------------------------------------------------------------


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


# --- the question M4 answers in part ------------------------------------------------------------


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
