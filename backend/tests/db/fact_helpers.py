"""SQL helpers for the fact tables. They write valid rows so each test can break one rule."""

import hashlib
from dataclasses import dataclass
from typing import Any
from uuid import UUID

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
