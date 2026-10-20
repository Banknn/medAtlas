"""The review queue: which facts come first, and why (ADR-0018).

The order is a rule a person can read: facts the document itself is unsure of, or whose time could
not be placed, come before the rest, and each group keeps the order the facts were extracted in.
Every item says why it is where it is, so the order is never a mystery.
"""

from uuid import UUID

import pytest

from medatlas.document.client.blob_store import BlobStore
from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import FactType, ReviewEntry, VerificationState
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.verification.service import verification_service
from medatlas.verification.type.verification import DecisionRequest
from tests.db.ai_helpers import new_prompt
from tests.db.extraction_helpers import parsed_document, queue_extraction, run_extract
from tests.db.fact_helpers import TEXT, Scene, write_fact
from tests.db.helpers import (
    new_document,
    new_extract_run,
    new_run,
    new_segment,
    new_subject,
    new_version,
)
from tests.extraction_support import (
    always,
    medication_proposal,
    observation_proposal,
    proposal,
    reply,
    time_proposal,
)

NOTE = (
    "The patient has type 2 diabetes mellitus.\n\n"
    "Haemoglobin 118 g/L was measured on 2024-03-04.\n\n"
    "Aspirin 81 mg daily was stopped last month.\n\n"
    "Creatinine 92 umol/L was measured around 2024-03-05.\n\n"
    "Possible hypertension was raised.\n\n"
    "The patient may have asthma."
)
DIABETES = proposal("p1", "type 2 diabetes mellitus")
HYPERTENSION = proposal("p5", "Possible hypertension", "hypertension", certainty="hedged")
ASTHMA = proposal("p6", "may have asthma", "asthma", certainty="unknown")
HAEMOGLOBIN = observation_proposal(
    "p2",
    "Haemoglobin 118 g/L",
    "Haemoglobin",
    "118",
    unit="g/L",
    time=time_proposal("p2", "2024-03-04"),
)
CREATININE = observation_proposal(
    "p4",
    "Creatinine 92 umol/L",
    "Creatinine",
    "92",
    unit="umol/L",
    time=time_proposal("p4", "around 2024-03-05", certainty="hedged"),
)
ASPIRIN = medication_proposal(
    "p3",
    "Aspirin 81 mg daily was stopped",
    "Aspirin",
    dose="81 mg",
    frequency="daily",
    status="stopped",
    status_words="stopped",
    time=time_proposal("p3", "last month"),  # no recorded document date: it cannot be placed
)
REPLY = reply(
    DIABETES, HYPERTENSION, ASTHMA, observations=(HAEMOGLOBIN, CREATININE), medications=(ASPIRIN,)
)


@pytest.fixture
def queue_db(db: Database, store: BlobStore) -> Database:
    document = parsed_document(db, store, NOTE, label="SYN-0777")
    queue_extraction(db, document)
    run_extract(db, always(REPLY))
    return db


def listing(
    db: Database,
    state: VerificationState = "unverified",
    *,
    fact_type: FactType | None = None,
    limit: int = 50,
    cursor: str | None = None,
) -> list[ReviewEntry]:
    return fact_service.list_for_review(
        db, state=state, fact_type=fact_type, limit=limit, cursor=cursor
    ).items


def name_of(entry: ReviewEntry) -> str:
    content = entry.fact.content
    for attribute in ("condition_text", "name", "substance"):
        if hasattr(content, attribute):
            return str(getattr(content, attribute))
    raise AssertionError(content)


def test_facts_the_document_is_unsure_of_come_first_in_extraction_order(queue_db: Database) -> None:
    # Extraction stores conditions, then observations, then medication statements. The four with a
    # reason keep that order, and the two with none follow in theirs.
    assert [name_of(e) for e in listing(queue_db)] == [
        "hypertension",
        "asthma",
        "Creatinine",
        "Aspirin",
        "type 2 diabetes mellitus",
        "Haemoglobin",
    ]


def test_every_item_says_why_it_is_where_it_is(queue_db: Database) -> None:
    reasons = {name_of(e): e.reasons for e in listing(queue_db)}
    assert reasons == {
        "hypertension": ("certainty_hedged",),
        "asthma": ("certainty_unknown",),
        "Creatinine": ("time_uncertain",),
        "Aspirin": ("time_unresolved",),
        "type 2 diabetes mellitus": (),
        "Haemoglobin": (),
    }


def test_the_order_is_the_same_every_time(queue_db: Database) -> None:
    first = [e.fact.id for e in listing(queue_db)]
    assert first == [e.fact.id for e in listing(queue_db)]
    assert len(set(first)) == 6


def test_each_item_says_which_document_it_is_from(queue_db: Database) -> None:
    for entry in listing(queue_db):
        context = entry.context
        assert context.subject_label == "SYN-0777"
        assert context.document_type == "note"
        assert context.file_name
        assert context.document_id
        assert context.version_id
        assert entry.fact.subject_id


def test_each_item_names_the_prompt_the_producing_run_gave_the_model(queue_db: Database) -> None:
    """Name and version of the run's own prompt, read here by a separate query, and nothing else."""
    with queue_db.transaction() as conn:
        stored = {
            row["id"]: (row["name"], row["version"])
            for row in conn.execute(
                "SELECT f.id, pv.name, pv.version FROM fact AS f "
                "JOIN processing_run AS r ON r.id = f.processing_run_id "
                "JOIN prompt_version AS pv ON pv.id = r.prompt_version_id"
            ).fetchall()
        }
    entries = listing(queue_db)
    assert len(entries) == len(stored) == 6
    for entry in entries:
        context = entry.context
        assert (context.prompt_name, context.prompt_version) == stored[entry.fact.id]
        assert (context.prompt_name, context.prompt_version) == ("extract_facts", 1)
        # A prompt is not the model, the provider, or the pipeline's version: they stay apart.
        producer = entry.fact.producer
        assert context.prompt_name not in {producer.provider, producer.model}


def test_the_prompt_is_the_runs_prompt_not_its_component_provider_or_model(db: Database) -> None:
    """In the real pipeline the prompt and the component are spelled alike, so a mix-up would pass.

    Here the run's prompt is `the_prompt` version 7, and its component is `extract_conditions` 1:
    the review item must report the first, taken from the stored prompt the run names.
    """
    with db.transaction() as conn:
        subject = new_subject(conn, label="SYN-0888")
        document = new_document(conn, subject_id=subject)
        version = new_version(conn, document, content=TEXT.encode())
        parse = new_run(conn, version, status="succeeded")
        segment = new_segment(conn, version, parse, text=TEXT)
        prompt = new_prompt(conn, name="the_prompt", version=7)
        run = new_extract_run(
            conn,
            version,
            parse,
            prompt,
            status="running",
            component_name="extract_conditions",
            component_version="1",
            provider="replay",
            model="recorded-model-1",
        )
        scene = Scene(conn, subject, document, version, parse, segment, prompt, run, TEXT)
        fact_id = write_fact(scene)
    entry = fact_service.get_for_review(db, fact_id)
    assert (entry.context.prompt_name, entry.context.prompt_version) == ("the_prompt", 7)
    producer = entry.fact.producer
    assert (producer.component_name, producer.component_version) == ("extract_conditions", "1")
    assert (producer.provider, producer.model) == ("replay", "recorded-model-1")


def test_a_fact_read_by_id_in_any_state_carries_its_prompt_too(queue_db: Database) -> None:
    entry = listing(queue_db)[0]
    verification_service.decide(
        queue_db, get_actor(), entry.fact.id, DecisionRequest(decision="verify")
    )
    again = fact_service.get_for_review(queue_db, entry.fact.id)
    assert again.fact.verification_state == "verified"
    assert (again.context.prompt_name, again.context.prompt_version) == ("extract_facts", 1)


def test_the_queue_can_be_limited_to_one_kind(queue_db: Database) -> None:
    assert {name_of(e) for e in listing(queue_db, fact_type="observation")} == {
        "Haemoglobin",
        "Creatinine",
    }
    assert [name_of(e) for e in listing(queue_db, fact_type="medication_statement")] == ["Aspirin"]


def test_only_unverified_facts_are_in_the_queue_and_each_state_has_its_own_list(
    queue_db: Database,
) -> None:
    entries = {name_of(e): e for e in listing(queue_db)}
    actor = get_actor()
    verification_service.decide(
        queue_db, actor, entries["hypertension"].fact.id, DecisionRequest(decision="verify")
    )
    verification_service.decide(
        queue_db,
        actor,
        entries["asthma"].fact.id,
        DecisionRequest(decision="reject", reason="Only a possibility"),
    )
    assert "hypertension" not in [name_of(e) for e in listing(queue_db)]
    assert [name_of(e) for e in listing(queue_db, "verified")] == ["hypertension"]
    assert [name_of(e) for e in listing(queue_db, "rejected")] == ["asthma"]
    assert listing(queue_db, "corrected") == []
    decided = listing(queue_db, "verified")[0]
    assert (decided.fact.verification_state, decided.fact.decision_number) == ("verified", 1)


def test_paging_never_skips_or_repeats_a_fact_even_when_one_is_decided_between_pages(
    queue_db: Database,
) -> None:
    actor = get_actor()
    seen: list[UUID] = []
    page = fact_service.list_for_review(
        queue_db, state="unverified", fact_type=None, limit=2, cursor=None
    )
    while True:
        seen.extend(e.fact.id for e in page.items)
        if page.next_cursor is None:
            break
        # A reviewer decides the fact just shown while the next page is being asked for.
        verification_service.decide(
            queue_db, actor, page.items[0].fact.id, DecisionRequest(decision="verify")
        )
        page = fact_service.list_for_review(
            queue_db, state="unverified", fact_type=None, limit=2, cursor=page.next_cursor
        )
    assert len(seen) == 6
    assert len(set(seen)) == 6


@pytest.mark.parametrize(
    "cursor", ["not-a-cursor", "e30", "eyJwIjogNSwgInQiOiAiMjAyNC0wMS0wMSIsICJpIjogIngifQ"]
)
def test_a_cursor_that_is_not_ours_is_refused(queue_db: Database, cursor: str) -> None:
    with pytest.raises(AppError) as raised:
        listing(queue_db, cursor=cursor)
    assert (raised.value.code, raised.value.status_code) == ("invalid_cursor", 422)


def test_the_list_carries_the_whole_fact_with_its_evidence(queue_db: Database) -> None:
    entry = next(e for e in listing(queue_db) if name_of(e) == "Aspirin")
    assert entry.fact.temporal is not None
    assert entry.fact.temporal.basis == "unresolved"
    supporting = [e for e in entry.fact.evidence if e.role == "supports"]
    assert supporting
    assert supporting[0].quote == "Aspirin 81 mg daily was stopped"
