"""SQL helpers for the fact tables. They write valid rows so each test can break one rule."""

import hashlib
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from medatlas.fact.type.fact import ConditionContent, Fact
from medatlas.platform.db import Connection
from tests.db.ai_helpers import new_prompt
from tests.db.helpers import (
    new_document,
    new_extract_run,
    new_run,
    new_segment,
    new_subject,
    new_version,
)


def condition_text(fact: Fact) -> str:
    """The condition of a condition fact (a read fact's content is typed by its fact type)."""
    assert isinstance(fact.content, ConditionContent)
    return fact.content.condition_text


TEXT = "The patient has type 2 diabetes mellitus and no chest pain."
QUOTE = "type 2 diabetes mellitus"


@dataclass
class Scene:
    """An assigned document, its parse with one paragraph, and an extract run that read it."""

    conn: Connection
    subject: UUID
    document: UUID
    version: UUID
    parse_run: UUID
    segment: UUID
    prompt: UUID
    run: UUID
    text: str


def make_scene(
    conn: Connection, *, text: str = TEXT, label: str = "SYN-0001", content: bytes | None = None
) -> Scene:
    subject = new_subject(conn, label=label)
    document = new_document(conn, subject_id=subject)
    version = new_version(conn, document, content=content or text.encode())
    parse_run = new_run(conn, version, status="succeeded")
    segment = new_segment(conn, version, parse_run, text=text)
    prompt = new_prompt(conn, name=f"extract_{label.lower().replace('-', '_')}")
    run = new_extract_run(conn, version, parse_run, prompt, status="running")
    return Scene(conn, subject, document, version, parse_run, segment, prompt, run, text)


def new_span(conn: Connection, segment: UUID, start: int, end: int, quote: str) -> UUID:
    row = conn.execute(
        "INSERT INTO source_span (segment_id, start_offset, end_offset, quote) "
        "VALUES (%s, %s, %s, %s) RETURNING id",
        (segment, start, end, quote),
    ).fetchone()
    assert row is not None
    span_id: UUID = row["id"]
    return span_id


def span_of(scene: Scene, quote: str = QUOTE) -> UUID:
    start = scene.text.index(quote)
    return new_span(scene.conn, scene.segment, start, start + len(quote), quote)


def key_for(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def write_fact(
    scene: Scene,
    *,
    proposal: str = "diabetes",
    fact: dict[str, Any] | None = None,
    revision: dict[str, Any] | None = None,
    condition: dict[str, Any] | None = None,
    evidence: bool = True,
    with_revision: bool = True,
    with_condition: bool = True,
    span: UUID | None = None,
    link_run: UUID | None = None,
) -> UUID:
    """Write one whole fact in one transaction (the database checks it is whole when it commits)."""
    conn = scene.conn
    fact_values: dict[str, Any] = {
        "subject_id": scene.subject,
        "fact_type": "condition",
        "origin": "ai_extracted",
        "processing_run_id": scene.run,
        "proposal_key": key_for(proposal),
        **(fact or {}),
    }
    revision_values: dict[str, Any] = {
        "revision_number": 1,
        "fact_type": "condition",
        "polarity": "affirmed",
        "experiencer": "subject",
        "modality": "actual",
        "certainty": "stated",
        "created_by_run_id": scene.run,
        **(revision or {}),
    }
    condition_values: dict[str, Any] = {
        "revision_number": 1,
        "condition_text": "type 2 diabetes mellitus",
        **(condition or {}),
    }
    with conn.transaction():
        fact_id = _insert(conn, "fact", fact_values, returning="id")
        if with_revision:
            _insert(conn, "fact_revision", {"fact_id": fact_id, **revision_values})
            if with_condition:
                _insert(conn, "fact_condition", {"fact_id": fact_id, **condition_values})
        if evidence:
            _insert(
                conn,
                "evidence_link",
                {
                    "fact_id": fact_id,
                    "source_span_id": span or span_of(scene),
                    "processing_run_id": link_run or scene.run,
                },
            )
    assert isinstance(fact_id, UUID)
    return fact_id


def _insert(
    conn: Connection, table: str, values: dict[str, Any], returning: str | None = None
) -> Any:
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    tail = f" RETURNING {returning}" if returning else ""
    result = conn.execute(
        f"INSERT INTO {table} ({names}) VALUES ({marks}){tail}",  # noqa: S608  (constant names)
        list(values.values()),
    )
    if returning is None:
        return None
    row = result.fetchone()
    assert row is not None
    return row[returning]


# --- observations, medication statements, and their time (M5b) -------------------------------

OBS_TEXT = (
    "Haemoglobin 118 g/L was measured on 2024-03-04. Creatinine 92 umol/L was measured later."
)
OBS_QUOTE = "Haemoglobin 118 g/L"
MED_TEXT = "Metformin 500 mg orally twice daily was restarted on 2024-03-07."
MED_QUOTE = "Metformin 500 mg orally twice daily"
PHRASE = "2024-03-04"


def default_temporal(phrase: str | None = PHRASE) -> dict[str, Any]:
    """A valid `stated_date` time, as the resolver returns it for `2024-03-04`."""
    return {
        "basis": "stated_date",
        "phrase": phrase,
        "temporal_certainty": "stated",
        "start_date": date(2024, 3, 4),
        "end_date": date(2024, 3, 4),
        "precision": "day",
        "resolver_version": "1",
    }


def shared_span(scene: Scene, quote: str) -> UUID:
    """The span for this quote, shared by everything that cites it (one row per range)."""
    start = scene.text.index(quote)
    row = scene.conn.execute(
        "SELECT id FROM source_span WHERE segment_id = %s AND start_offset = %s "
        "AND end_offset = %s",
        (scene.segment, start, start + len(quote)),
    ).fetchone()
    if row is not None:
        existing: UUID = row["id"]
        return existing
    return new_span(scene.conn, scene.segment, start, start + len(quote), quote)


def write_typed_fact(
    scene: Scene,
    *,
    fact_type: str,
    content_table: str,
    content: dict[str, Any],
    quote: str,
    proposal: str,
    revision: dict[str, Any] | None = None,
    temporal: dict[str, Any] | None = None,
    phrase_quote: str | None = PHRASE,
    with_content: bool = True,
    with_temporal: bool = True,
    supports: bool = True,
    context_run: UUID | None = None,
    stray_context_quote: str | None = None,
    phrase_on_support_link: bool = False,
) -> UUID:
    """Write one whole observation or medication statement (and its time) in one transaction.

    `temporal` overrides columns of the time row; `phrase_quote` is the words of the time's own
    evidence (None writes no evidence and no phrase link). `phrase_on_support_link` names the
    fact's `supports` link as the time's evidence, which the database must refuse. The database
    checks the fact is whole at commit.
    """
    conn = scene.conn
    revision_values: dict[str, Any] = {
        "revision_number": 1,
        "fact_type": fact_type,
        "polarity": "affirmed",
        "experiencer": "subject",
        "modality": "actual",
        "certainty": "stated",
        "created_by_run_id": scene.run,
        **(revision or {}),
    }
    with conn.transaction():
        fact_id = _insert(
            conn,
            "fact",
            {
                "subject_id": scene.subject,
                "fact_type": fact_type,
                "origin": "ai_extracted",
                "processing_run_id": scene.run,
                "proposal_key": key_for(proposal),
            },
            returning="id",
        )
        _insert(conn, "fact_revision", {"fact_id": fact_id, **revision_values})
        if with_content:
            _insert(conn, content_table, {"fact_id": fact_id, "revision_number": 1, **content})
        support_link: UUID | None = None
        if supports:
            support_link = _insert(
                conn,
                "evidence_link",
                {
                    "fact_id": fact_id,
                    "source_span_id": shared_span(scene, quote),
                    "processing_run_id": scene.run,
                },
                returning="id",
            )
        phrase_link: UUID | None = support_link if phrase_on_support_link else None
        if phrase_quote is not None and not phrase_on_support_link:
            phrase_link = _insert(
                conn,
                "evidence_link",
                {
                    "fact_id": fact_id,
                    "source_span_id": shared_span(scene, phrase_quote),
                    "processing_run_id": context_run or scene.run,
                    "role": "context",
                },
                returning="id",
            )
        if stray_context_quote is not None:  # a context link that no time names
            _insert(
                conn,
                "evidence_link",
                {
                    "fact_id": fact_id,
                    "source_span_id": shared_span(scene, stray_context_quote),
                    "processing_run_id": scene.run,
                    "role": "context",
                },
            )
        if with_temporal:
            _insert(
                conn,
                "fact_temporal",
                {
                    "fact_id": fact_id,
                    "revision_number": 1,
                    "fact_type": fact_type,
                    "phrase_evidence_id": phrase_link,
                    **{**default_temporal(phrase_quote), **(temporal or {})},
                },
            )
    assert isinstance(fact_id, UUID)
    return fact_id


def write_observation(
    scene: Scene,
    *,
    observation: dict[str, Any] | None = None,
    quote: str = OBS_QUOTE,
    proposal: str = "haemoglobin",
    **options: Any,
) -> UUID:
    return write_typed_fact(
        scene,
        fact_type="observation",
        content_table="fact_observation",
        content={
            "name": "Haemoglobin",
            "value_text": "118",
            "value_numeric": Decimal("118"),
            "unit": "g/L",
            **(observation or {}),
        },
        quote=quote,
        proposal=proposal,
        **options,
    )


def write_medication(
    scene: Scene,
    *,
    medication: dict[str, Any] | None = None,
    quote: str = MED_QUOTE,
    proposal: str = "metformin",
    phrase_quote: str | None = "2024-03-07",
    temporal: dict[str, Any] | None = None,
    **options: Any,
) -> UUID:
    return write_typed_fact(
        scene,
        fact_type="medication_statement",
        content_table="fact_medication_statement",
        content={
            "substance": "Metformin",
            "dose": "500 mg",
            "route": "orally",
            "frequency": "twice daily",
            "status": "taking",
            "status_text": "restarted",
            **(medication or {}),
        },
        quote=quote,
        proposal=proposal,
        phrase_quote=phrase_quote,
        temporal={
            "start_date": date(2024, 3, 7),
            "end_date": date(2024, 3, 7),
            **(temporal or {}),
        },
        **options,
    )


# --- procedures and events (M8) ------------------------------------------------------------------

PROC_TEXT = (
    "Appendectomy was performed on 2024-03-05. Admitted on 2024-03-04 and discharged on 2024-03-09."
)
PROC_QUOTE = "Appendectomy was performed"
PROC_PHRASE = "2024-03-05"
EVENT_QUOTE = "Admitted on 2024-03-04"
EVENT_PHRASE = "2024-03-04"


def write_procedure(
    scene: Scene,
    *,
    procedure: dict[str, Any] | None = None,
    quote: str = PROC_QUOTE,
    proposal: str = "appendectomy",
    phrase_quote: str | None = PROC_PHRASE,
    temporal: dict[str, Any] | None = None,
    **options: Any,
) -> UUID:
    return write_typed_fact(
        scene,
        fact_type="procedure",
        content_table="fact_procedure",
        content={"procedure_text": "Appendectomy", **(procedure or {})},
        quote=quote,
        proposal=proposal,
        phrase_quote=phrase_quote,
        temporal={
            "start_date": date(2024, 3, 5),
            "end_date": date(2024, 3, 5),
            **(temporal or {}),
        },
        **options,
    )


def write_event(
    scene: Scene,
    *,
    event: dict[str, Any] | None = None,
    quote: str = EVENT_QUOTE,
    proposal: str = "admission",
    phrase_quote: str | None = EVENT_PHRASE,
    temporal: dict[str, Any] | None = None,
    **options: Any,
) -> UUID:
    return write_typed_fact(
        scene,
        fact_type="event",
        content_table="fact_event",
        content={"event_text": "Admitted", **(event or {})},
        quote=quote,
        proposal=proposal,
        phrase_quote=phrase_quote,
        temporal=temporal,
        **options,
    )
