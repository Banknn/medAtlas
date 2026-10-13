"""SQL for the fact tables. Persistence only: no decisions about what a fact means.

Nothing here updates or deletes: the database refuses it (migration 0012). Reads that join the
document tables (`document_version`, `segment`) are read-only questions about where a fact's
evidence lies; they are the one place this module looks at another module's tables, because a
fact's evidence *is* a place in a document.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from medatlas.fact.type.fact import Fact, FactEvidence, FactProducer
from medatlas.platform.db import Connection

# --- writing -------------------------------------------------------------------------------------


def find_by_key(conn: Connection, subject_id: UUID, proposal_key: str) -> UUID | None:
    """The fact already stored for this proposal, in whatever state it is in."""
    row = conn.execute(
        "SELECT id FROM fact WHERE subject_id = %s AND proposal_key = %s",
        (subject_id, proposal_key),
    ).fetchone()
    return row["id"] if row else None


def insert_fact(
    conn: Connection, *, subject_id: UUID, run_id: UUID, proposal_key: str
) -> UUID | None:
    """Create a condition fact, or return None if an equivalent one was stored meanwhile."""
    row = conn.execute(
        """
        INSERT INTO fact (subject_id, fact_type, origin, processing_run_id, proposal_key)
        VALUES (%s, 'condition', 'ai_extracted', %s, %s)
        ON CONFLICT (subject_id, proposal_key) DO NOTHING
        RETURNING id
        """,
        (subject_id, run_id, proposal_key),
    ).fetchone()
    return row["id"] if row else None


def insert_condition_revision(
    conn: Connection,
    *,
    fact_id: UUID,
    run_id: UUID,
    polarity: str,
    experiencer: str,
    modality: str,
    certainty: str,
    condition_text: str,
) -> None:
    """Revision 1 of a condition: the original proposal as validated, with its typed content."""
    conn.execute(
        """
        INSERT INTO fact_revision
            (fact_id, revision_number, fact_type, polarity, experiencer, modality, certainty,
             created_by_run_id)
        VALUES (%s, 1, 'condition', %s, %s, %s, %s, %s)
        """,
        (fact_id, polarity, experiencer, modality, certainty, run_id),
    )
    conn.execute(
        "INSERT INTO fact_condition (fact_id, revision_number, condition_text) VALUES (%s, 1, %s)",
        (fact_id, condition_text),
    )


def get_or_create_span(
    conn: Connection, *, segment_id: UUID, start_offset: int, end_offset: int, quote: str
) -> UUID:
    """The span for this range of this segment: one row per range, shared by all that cite it."""
    row = conn.execute(
        """
        INSERT INTO source_span (segment_id, start_offset, end_offset, quote)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (segment_id, start_offset, end_offset) DO NOTHING
        RETURNING id
        """,
        (segment_id, start_offset, end_offset, quote),
    ).fetchone()
    if row is None:
        row = conn.execute(
            "SELECT id FROM source_span WHERE segment_id = %s AND start_offset = %s "
            "AND end_offset = %s",
            (segment_id, start_offset, end_offset),
        ).fetchone()
    assert row is not None  # noqa: S101  (it was just inserted, or it already existed)
    span_id: UUID = row["id"]
    return span_id


def insert_evidence(conn: Connection, *, fact_id: UUID, span_id: UUID, run_id: UUID) -> None:
    """Record that this run found this fact in this span (once per run, however often asked)."""
    conn.execute(
        """
        INSERT INTO evidence_link (fact_id, source_span_id, processing_run_id)
        VALUES (%s, %s, %s)
        ON CONFLICT (fact_id, source_span_id, processing_run_id) DO NOTHING
        """,
        (fact_id, span_id, run_id),
    )


# --- reading -------------------------------------------------------------------------------------

_FACT_COLUMNS = """
    f.id, f.subject_id, f.fact_type, f.origin, f.verification_state, f.created_at,
    r.revision_number, r.polarity, r.experiencer, r.modality, r.certainty, c.condition_text,
    run.id AS run_id, run.component_name, run.component_version, run.provider, run.model,
    run.finished_at
"""
_FACT_JOINS = """
    FROM fact AS f
    JOIN LATERAL (
        SELECT * FROM fact_revision WHERE fact_id = f.id ORDER BY revision_number DESC LIMIT 1
    ) AS r ON true
    JOIN fact_condition AS c ON c.fact_id = f.id AND c.revision_number = r.revision_number
    JOIN processing_run AS run ON run.id = f.processing_run_id
"""


def version_exists(conn: Connection, document_id: UUID, version_id: UUID) -> bool:
    """Read-only: is this a version of this document? (the API answers 404 for an unknown one)."""
    row = conn.execute(
        "SELECT 1 AS found FROM document_version WHERE id = %s AND document_id = %s",
        (version_id, document_id),
    ).fetchone()
    return row is not None


def list_for_version(
    conn: Connection, version_id: UUID, *, limit: int, offset: int
) -> list[dict[str, Any]]:
    """Facts with evidence in this version, in the order they were extracted."""
    return list(
        conn.execute(
            f"""
            SELECT {_FACT_COLUMNS} {_FACT_JOINS}
            WHERE EXISTS (
                SELECT 1 FROM evidence_link AS e
                JOIN source_span AS s ON s.id = e.source_span_id
                JOIN segment AS g ON g.id = s.segment_id
                WHERE e.fact_id = f.id AND g.document_version_id = %s
            )
            ORDER BY f.created_at, f.id
            LIMIT %s OFFSET %s
            """,  # noqa: S608  (constant column and join lists, no user input)
            (version_id, limit, offset),
        ).fetchall()
    )


def get_row(conn: Connection, fact_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        f"SELECT {_FACT_COLUMNS} {_FACT_JOINS} WHERE f.id = %s",
        (fact_id,),
    ).fetchone()


def evidence_rows(
    conn: Connection, fact_ids: Sequence[UUID], *, version_id: UUID | None
) -> list[dict[str, Any]]:
    """The evidence of some facts, oldest first; only one version's segments if one is given."""
    return list(
        conn.execute(
            """
            SELECT e.id, e.fact_id, e.role, e.processing_run_id, s.id AS span_id,
                   s.segment_id, s.start_offset, s.end_offset, s.quote,
                   g.path AS segment_path, g.parse_run_id, g.text AS segment_text
            FROM evidence_link AS e
            JOIN source_span AS s ON s.id = e.source_span_id
            JOIN segment AS g ON g.id = s.segment_id
            WHERE e.fact_id = ANY(%s::uuid[])
              AND (%s::uuid IS NULL OR g.document_version_id = %s::uuid)
            ORDER BY e.created_at, e.id
            """,
            (list(fact_ids), version_id, version_id),
        ).fetchall()
    )


def has_facts_for_document(conn: Connection, document_id: UUID) -> bool:
    """Does any fact come from, or cite, this document? (reassignment is refused: ADR-0005)."""
    row = conn.execute(
        """
        SELECT EXISTS (
            SELECT 1 FROM fact AS f
            JOIN processing_run AS run ON run.id = f.processing_run_id
            JOIN document_version AS v ON v.id = run.document_version_id
            WHERE v.document_id = %(document)s
        ) OR EXISTS (
            SELECT 1 FROM evidence_link AS e
            JOIN source_span AS s ON s.id = e.source_span_id
            JOIN segment AS g ON g.id = s.segment_id
            JOIN document_version AS v ON v.id = g.document_version_id
            WHERE v.document_id = %(document)s
        ) AS found
        """,
        {"document": document_id},
    ).fetchone()
    assert row is not None  # noqa: S101  (the statement always yields a row)
    found: bool = row["found"]
    return found


def to_fact(row: dict[str, Any], evidence: Sequence[FactEvidence]) -> Fact:
    return Fact(
        id=row["id"],
        subject_id=row["subject_id"],
        fact_type=row["fact_type"],
        origin=row["origin"],
        verification_state=row["verification_state"],
        certainty=row["certainty"],
        polarity=row["polarity"],
        experiencer=row["experiencer"],
        modality=row["modality"],
        condition_text=row["condition_text"],
        revision_number=row["revision_number"],
        created_at=row["created_at"],
        producer=FactProducer(
            run_id=row["run_id"],
            component_name=row["component_name"],
            component_version=row["component_version"],
            provider=row["provider"],
            model=row["model"],
            finished_at=row["finished_at"],
        ),
        evidence=tuple(evidence),
    )


def to_evidence(row: dict[str, Any]) -> FactEvidence:
    return FactEvidence(
        id=row["id"],
        role=row["role"],
        processing_run_id=row["processing_run_id"],
        span_id=row["span_id"],
        segment_id=row["segment_id"],
        segment_path=row["segment_path"],
        parse_run_id=row["parse_run_id"],
        start_offset=row["start_offset"],
        end_offset=row["end_offset"],
        quote=row["quote"],
        segment_text=row["segment_text"],
    )
