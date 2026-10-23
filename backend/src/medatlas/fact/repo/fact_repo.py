"""SQL for the fact tables. Persistence only: no decisions about what a fact means.

Nothing here updates or deletes: the database refuses it (migration 0012). Reads that join the
document tables (`document_version`, `segment`) are read-only questions about where a fact's
evidence lies; they are the one place this module looks at another module's tables, because a
fact's evidence *is* a place in a document.
"""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from medatlas.fact.type.fact import (
    ConditionContent,
    ConditionRevisionContent,
    DecisionContext,
    EventContent,
    EventRevisionContent,
    Fact,
    FactEvidence,
    FactProducer,
    MedicationContent,
    MedicationRevisionContent,
    ObservationContent,
    ObservationRevisionContent,
    ProcedureContent,
    ProcedureRevisionContent,
    RevisionView,
    Temporal,
    TemporalToRecord,
)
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
    conn: Connection, *, subject_id: UUID, run_id: UUID, proposal_key: str, fact_type: str
) -> UUID | None:
    """Create a fact of this type, or return None if an equivalent one was stored meanwhile."""
    row = conn.execute(
        """
        INSERT INTO fact (subject_id, fact_type, origin, processing_run_id, proposal_key)
        VALUES (%s, %s, 'ai_extracted', %s, %s)
        ON CONFLICT (subject_id, proposal_key) DO NOTHING
        RETURNING id
        """,
        (subject_id, fact_type, run_id, proposal_key),
    ).fetchone()
    return row["id"] if row else None


def insert_revision(
    conn: Connection,
    *,
    fact_id: UUID,
    fact_type: str,
    run_id: UUID,
    polarity: str,
    experiencer: str,
    modality: str,
    certainty: str,
) -> None:
    """Revision 1 of a fact: the original proposal as validated, with its assertion attributes."""
    conn.execute(
        """
        INSERT INTO fact_revision
            (fact_id, revision_number, fact_type, polarity, experiencer, modality, certainty,
             created_by_run_id)
        VALUES (%s, 1, %s, %s, %s, %s, %s, %s)
        """,
        (fact_id, fact_type, polarity, experiencer, modality, certainty, run_id),
    )


def insert_condition_content(
    conn: Connection, *, fact_id: UUID, condition_text: str, revision_number: int = 1
) -> None:
    conn.execute(
        "INSERT INTO fact_condition (fact_id, revision_number, condition_text) VALUES (%s, %s, %s)",
        (fact_id, revision_number, condition_text),
    )


def insert_observation_content(
    conn: Connection,
    *,
    fact_id: UUID,
    name: str,
    value_text: str,
    value_numeric: Decimal | None,
    unit: str | None,
    reference_range: str | None,
    flag: str | None,
    revision_number: int = 1,
) -> None:
    conn.execute(
        """
        INSERT INTO fact_observation
            (fact_id, revision_number, name, value_text, value_numeric, unit, reference_range,
             flag)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (fact_id, revision_number, name, value_text, value_numeric, unit, reference_range, flag),
    )


def insert_medication_content(
    conn: Connection,
    *,
    fact_id: UUID,
    substance: str,
    dose: str | None,
    route: str | None,
    frequency: str | None,
    status: str | None,
    status_text: str | None,
    revision_number: int = 1,
) -> None:
    conn.execute(
        """
        INSERT INTO fact_medication_statement
            (fact_id, revision_number, substance, dose, route, frequency, status, status_text)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (fact_id, revision_number, substance, dose, route, frequency, status, status_text),
    )


def insert_procedure_content(
    conn: Connection, *, fact_id: UUID, procedure_text: str, revision_number: int = 1
) -> None:
    conn.execute(
        "INSERT INTO fact_procedure (fact_id, revision_number, procedure_text) VALUES (%s, %s, %s)",
        (fact_id, revision_number, procedure_text),
    )


def insert_event_content(
    conn: Connection, *, fact_id: UUID, event_text: str, revision_number: int = 1
) -> None:
    conn.execute(
        "INSERT INTO fact_event (fact_id, revision_number, event_text) VALUES (%s, %s, %s)",
        (fact_id, revision_number, event_text),
    )


def insert_temporal(
    conn: Connection,
    *,
    fact_id: UUID,
    fact_type: str,
    temporal: TemporalToRecord,
    phrase_evidence_id: UUID | None,
) -> None:
    """The time of revision 1 of every kind but a condition."""
    conn.execute(
        """
        INSERT INTO fact_temporal
            (fact_id, revision_number, fact_type, basis, phrase, phrase_evidence_id,
             temporal_certainty, start_date, end_date, precision, anchor_date, anchor_precision,
             resolver_version)
        VALUES (%s, 1, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            fact_id,
            fact_type,
            temporal.basis,
            temporal.phrase,
            phrase_evidence_id,
            temporal.certainty,
            temporal.start,
            temporal.end,
            temporal.precision,
            temporal.anchor_start,
            temporal.anchor_precision,
            temporal.resolver_version,
        ),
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


def insert_evidence(
    conn: Connection, *, fact_id: UUID, span_id: UUID, run_id: UUID, role: str = "supports"
) -> UUID:
    """Record that this run found this fact in this span (once per run and role, however asked).

    Returns the link's id: the role `context` is the evidence of a time, which names the link.
    """
    row = conn.execute(
        """
        INSERT INTO evidence_link (fact_id, source_span_id, processing_run_id, role)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (fact_id, source_span_id, processing_run_id, role) DO NOTHING
        RETURNING id
        """,
        (fact_id, span_id, run_id, role),
    ).fetchone()
    if row is None:
        row = conn.execute(
            "SELECT id FROM evidence_link WHERE fact_id = %s AND source_span_id = %s "
            "AND processing_run_id = %s AND role = %s",
            (fact_id, span_id, run_id, role),
        ).fetchone()
    assert row is not None  # noqa: S101  (it was just inserted, or it already existed)
    link_id: UUID = row["id"]
    return link_id


# --- reading -------------------------------------------------------------------------------------

_FACT_COLUMNS = """
    f.id, f.subject_id, f.fact_type, f.origin, f.verification_state, f.last_decision_number,
    f.created_at,
    r.revision_number, r.polarity, r.experiencer, r.modality, r.certainty,
    c.fact_id AS has_condition, c.condition_text,
    o.fact_id AS has_observation, o.name AS o_name, o.value_text AS o_value_text,
    o.value_numeric AS o_value_numeric, o.unit AS o_unit,
    o.reference_range AS o_reference_range, o.flag AS o_flag,
    m.fact_id AS has_medication, m.substance AS m_substance, m.dose AS m_dose,
    m.route AS m_route, m.frequency AS m_frequency, m.status AS m_status,
    m.status_text AS m_status_text,
    pr.fact_id AS has_procedure, pr.procedure_text AS p_procedure_text,
    ev.fact_id AS has_event, ev.event_text AS ev_event_text,
    t.fact_id AS has_temporal, t.basis AS t_basis, t.temporal_certainty AS t_certainty,
    t.phrase AS t_phrase, t.phrase_evidence_id AS t_phrase_evidence_id,
    t.start_date AS t_start_date, t.end_date AS t_end_date, t.precision AS t_precision,
    t.anchor_date AS t_anchor_date, t.anchor_precision AS t_anchor_precision,
    t.resolver_version AS t_resolver_version,
    run.id AS run_id, run.component_name, run.component_version, run.provider, run.model,
    run.finished_at
"""
# The typed content of the current revision, and the time of the latest revision that has one: a
# correction keeps the time it was made on (ADR-0018), so a corrected fact has no time row of its
# own. Each is a left join, so no fact is ever left out of a list because of its type; `to_fact`
# refuses a fact whose content is missing instead.
_FACT_JOINS = """
    FROM fact AS f
    JOIN LATERAL (
        SELECT * FROM fact_revision WHERE fact_id = f.id ORDER BY revision_number DESC LIMIT 1
    ) AS r ON true
    LEFT JOIN fact_condition AS c ON c.fact_id = f.id AND c.revision_number = r.revision_number
    LEFT JOIN fact_observation AS o ON o.fact_id = f.id AND o.revision_number = r.revision_number
    LEFT JOIN fact_medication_statement AS m
        ON m.fact_id = f.id AND m.revision_number = r.revision_number
    LEFT JOIN fact_procedure AS pr ON pr.fact_id = f.id AND pr.revision_number = r.revision_number
    LEFT JOIN fact_event AS ev ON ev.fact_id = f.id AND ev.revision_number = r.revision_number
    LEFT JOIN LATERAL (
        SELECT * FROM fact_temporal
        WHERE fact_id = f.id AND revision_number <= r.revision_number
        ORDER BY revision_number DESC LIMIT 1
    ) AS t ON true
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
    conn: Connection,
    version_id: UUID,
    *,
    limit: int,
    offset: int,
    fact_type: str | None = None,
    include_rejected: bool = False,
) -> list[dict[str, Any]]:
    """Facts with evidence in this version, in the order they were extracted (one type if asked).

    A rejected fact is left out unless asked for: the default view shows what a reviewer has not
    thrown away (DATA-MODEL 4.4).
    """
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
            AND (%s::text IS NULL OR f.fact_type = %s::text)
            AND (%s OR f.verification_state <> 'rejected')
            ORDER BY f.created_at, f.id
            LIMIT %s OFFSET %s
            """,  # noqa: S608  (constant column and join lists, no user input)
            (version_id, fact_type, fact_type, include_rejected, limit, offset),
        ).fetchall()
    )


def version_has_facts(conn: Connection, version_id: UUID) -> bool:
    """Does the version have a fact that is not rejected (one a normalization could work on)?"""
    row = conn.execute(
        """
        SELECT 1 AS found FROM fact AS f
        JOIN processing_run AS run ON run.id = f.processing_run_id
        WHERE run.document_version_id = %s AND f.verification_state <> 'rejected'
        LIMIT 1
        """,
        (version_id,),
    ).fetchone()
    return row is not None


def list_mappable_texts(conn: Connection, version_id: UUID) -> list[dict[str, Any]]:
    """The wordings of the current revision of each fact of a version that is not rejected.

    A fact belongs to the version its producing run read (ADR-0015: one mention in one version).
    A condition has one wording, an observation its name and, if it states one, its unit, and a
    medication statement its substance. Read-only; the order is the order the facts were extracted.
    """
    return list(
        conn.execute(
            """
            WITH latest AS (
                SELECT fr.fact_id, max(fr.revision_number) AS revision_number
                FROM fact_revision AS fr
                JOIN fact AS f ON f.id = fr.fact_id
                JOIN processing_run AS run ON run.id = f.processing_run_id
                WHERE run.document_version_id = %s AND f.verification_state <> 'rejected'
                GROUP BY fr.fact_id
            ),
            wordings AS (
                SELECT l.fact_id, l.revision_number, 'condition_text' AS field,
                       c.condition_text AS text
                FROM latest AS l
                JOIN fact_condition AS c
                  ON c.fact_id = l.fact_id AND c.revision_number = l.revision_number
                UNION ALL
                SELECT l.fact_id, l.revision_number, 'observation_name', o.name
                FROM latest AS l
                JOIN fact_observation AS o
                  ON o.fact_id = l.fact_id AND o.revision_number = l.revision_number
                UNION ALL
                SELECT l.fact_id, l.revision_number, 'observation_unit', o.unit
                FROM latest AS l
                JOIN fact_observation AS o
                  ON o.fact_id = l.fact_id AND o.revision_number = l.revision_number
                WHERE o.unit IS NOT NULL
                UNION ALL
                SELECT l.fact_id, l.revision_number, 'medication_substance', m.substance
                FROM latest AS l
                JOIN fact_medication_statement AS m
                  ON m.fact_id = l.fact_id AND m.revision_number = l.revision_number
            )
            SELECT w.fact_id, w.revision_number, w.field, w.text
            FROM wordings AS w
            JOIN fact AS f ON f.id = w.fact_id
            ORDER BY f.created_at, f.id, w.field
            """,
            (version_id,),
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


def _content(
    row: dict[str, Any],
) -> ConditionContent | ObservationContent | MedicationContent | ProcedureContent | EventContent:
    """The typed content of a fact's current revision. A fact without it is a broken record: the
    database refuses to store one, so this raises rather than show a fact without its content."""
    fact_type = row["fact_type"]
    if fact_type == "condition" and row["has_condition"] is not None:
        return ConditionContent(condition_text=row["condition_text"])
    if fact_type == "observation" and row["has_observation"] is not None:
        return ObservationContent(
            name=row["o_name"],
            value_text=row["o_value_text"],
            value_numeric=row["o_value_numeric"],
            unit=row["o_unit"],
            reference_range=row["o_reference_range"],
            flag=row["o_flag"],
        )
    if fact_type == "medication_statement" and row["has_medication"] is not None:
        return MedicationContent(
            substance=row["m_substance"],
            dose=row["m_dose"],
            route=row["m_route"],
            frequency=row["m_frequency"],
            status=row["m_status"],
            status_text=row["m_status_text"],
        )
    if fact_type == "procedure" and row["has_procedure"] is not None:
        return ProcedureContent(procedure_text=row["p_procedure_text"])
    if fact_type == "event" and row["has_event"] is not None:
        return EventContent(event_text=row["ev_event_text"])
    raise ValueError(f"fact {row['id']} has no {fact_type} content at its current revision")


def _temporal(row: dict[str, Any]) -> Temporal | None:
    if row["has_temporal"] is None:
        return None
    return Temporal(
        basis=row["t_basis"],
        certainty=row["t_certainty"],
        phrase=row["t_phrase"],
        phrase_evidence_id=row["t_phrase_evidence_id"],
        start=row["t_start_date"],
        end=row["t_end_date"],
        precision=row["t_precision"],
        anchor_start=row["t_anchor_date"],
        anchor_precision=row["t_anchor_precision"],
        resolver_version=row["t_resolver_version"],
    )


def to_fact(row: dict[str, Any], evidence: Sequence[FactEvidence]) -> Fact:
    temporal = _temporal(row)
    if row["fact_type"] != "condition" and temporal is None:
        raise ValueError(f"fact {row['id']} has no temporal context at its current revision")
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
        content=_content(row),
        temporal=temporal,
        revision_number=row["revision_number"],
        decision_number=row["last_decision_number"],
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


# --- deciding (M6): the one place a fact's state is written --------------------------------------


def lock_for_decision(conn: Connection, fact_id: UUID) -> DecisionContext | None:
    """Lock the fact's row and read where it stands, so two decisions cannot interleave."""
    row = conn.execute(
        """
        SELECT f.id, f.fact_type, f.verification_state, f.last_decision_number,
               (SELECT max(revision_number) FROM fact_revision WHERE fact_id = f.id) AS revision
        FROM fact AS f WHERE f.id = %s FOR UPDATE
        """,
        (fact_id,),
    ).fetchone()
    if row is None:
        return None
    return DecisionContext(
        fact_id=row["id"],
        fact_type=row["fact_type"],
        state=row["verification_state"],
        revision_number=row["revision"],
        last_decision_number=row["last_decision_number"],
    )


def insert_reviewed_revision(
    conn: Connection,
    *,
    fact_id: UUID,
    fact_type: str,
    revision_number: int,
    user_id: UUID,
    polarity: str,
    experiencer: str,
    modality: str,
    certainty: str,
) -> None:
    """A reviewer's revision: written by a person, not by a run (the database checks which)."""
    conn.execute(
        """
        INSERT INTO fact_revision
            (fact_id, revision_number, fact_type, polarity, experiencer, modality, certainty,
             created_by_user_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (fact_id, revision_number, fact_type, polarity, experiencer, modality, certainty, user_id),
    )


def move_to_decision(conn: Connection, fact_id: UUID, *, state: str, decision_number: int) -> None:
    """Point the fact at the decision just recorded. The database refuses any other combination."""
    conn.execute(
        "UPDATE fact SET verification_state = %s, last_decision_number = %s WHERE id = %s",
        (state, decision_number, fact_id),
    )


def list_revisions(conn: Connection, fact_id: UUID) -> list[RevisionView]:
    """Every revision of a fact, oldest first, each with its own typed content."""
    rows = conn.execute(
        """
        SELECT r.revision_number, r.fact_type, r.created_at, r.created_by_run_id,
               r.created_by_user_id, r.polarity, r.experiencer, r.modality, r.certainty,
               c.condition_text,
               o.name AS o_name, o.value_text AS o_value_text, o.unit AS o_unit,
               o.reference_range AS o_reference_range, o.flag AS o_flag,
               m.substance AS m_substance, m.dose AS m_dose, m.route AS m_route,
               m.frequency AS m_frequency, m.status AS m_status, m.status_text AS m_status_text,
               pr.procedure_text AS p_procedure_text, ev.event_text AS ev_event_text
        FROM fact_revision AS r
        LEFT JOIN fact_condition AS c USING (fact_id, revision_number)
        LEFT JOIN fact_observation AS o USING (fact_id, revision_number)
        LEFT JOIN fact_medication_statement AS m USING (fact_id, revision_number)
        LEFT JOIN fact_procedure AS pr USING (fact_id, revision_number)
        LEFT JOIN fact_event AS ev USING (fact_id, revision_number)
        WHERE r.fact_id = %s ORDER BY r.revision_number
        """,
        (fact_id,),
    ).fetchall()
    return [_revision_view(row) for row in rows]


def _revision_view(row: dict[str, Any]) -> RevisionView:
    attributes = {
        "polarity": row["polarity"],
        "experiencer": row["experiencer"],
        "modality": row["modality"],
        "certainty": row["certainty"],
    }
    content: (
        ConditionRevisionContent
        | ObservationRevisionContent
        | MedicationRevisionContent
        | ProcedureRevisionContent
        | EventRevisionContent
    )
    if row["fact_type"] == "condition":
        content = ConditionRevisionContent(
            fact_type="condition", condition_text=row["condition_text"], **attributes
        )
    elif row["fact_type"] == "observation":
        content = ObservationRevisionContent(
            fact_type="observation",
            name=row["o_name"],
            value_text=row["o_value_text"],
            unit=row["o_unit"],
            reference_range=row["o_reference_range"],
            flag=row["o_flag"],
            **attributes,
        )
    elif row["fact_type"] == "procedure":
        content = ProcedureRevisionContent(
            fact_type="procedure", procedure_text=row["p_procedure_text"], **attributes
        )
    elif row["fact_type"] == "event":
        content = EventRevisionContent(
            fact_type="event", event_text=row["ev_event_text"], **attributes
        )
    else:
        content = MedicationRevisionContent(
            fact_type="medication_statement",
            substance=row["m_substance"],
            dose=row["m_dose"],
            route=row["m_route"],
            frequency=row["m_frequency"],
            status=row["m_status"],
            status_text=row["m_status_text"],
            **attributes,
        )
    return RevisionView(
        revision_number=row["revision_number"],
        created_at=row["created_at"],
        created_by_run_id=row["created_by_run_id"],
        created_by_user_id=row["created_by_user_id"],
        content=content,
    )


# --- the review queue (M6) -----------------------------------------------------------------------
# A read-only question about facts that also looks at the document tables, to say which document a
# fact is from (the same exception as `evidence_rows`: a fact's evidence is a place in a document),
# and at `prompt_version`, to say which prompt the producing run gave the model (its name and
# version only; the run names it because the database requires an extract run to, migration 0010).

# Why a fact deserves a closer look. Each is a column of the stored record, so the order can be
# explained.
_REASONS = """
    (r.certainty = 'hedged') AS reason_hedged,
    (r.certainty = 'unknown') AS reason_unknown,
    coalesce(t.basis = 'unresolved', false) AS reason_time_unresolved,
    coalesce(t.basis IN ('stated_date', 'relative_to_document_date')
             AND t.temporal_certainty <> 'stated', false) AS reason_time_uncertain
"""


_REVIEW_SELECT = f"""
    SELECT {_FACT_COLUMNS},
           {_REASONS},
           v.id AS version_id, v.document_id, v.original_filename AS file_name,
           d.document_type, s.display_label AS subject_label,
           pv.name AS prompt_name, pv.version AS prompt_version
    {_FACT_JOINS}
    JOIN document_version AS v ON v.id = run.document_version_id
    JOIN document AS d ON d.id = v.document_id
    JOIN subject AS s ON s.id = f.subject_id
    JOIN prompt_version AS pv ON pv.id = run.prompt_version_id
"""


def list_chronologically(
    conn: Connection,
    *,
    subject_id: UUID,
    states: Sequence[str],
    fact_types: Sequence[str] | None,
    date_from: date | None,
    date_to: date | None,
    limit: int,
) -> list[dict[str, Any]]:
    """A subject's facts in the order of the time each says it happened, with the total matched.

    A fact is **dated** when its time (the latest revision's that has one) was placed by a stated
    date or by the recorded document date and has at least one bound. Dated facts come first, by
    their start (or by their end when only that is known), then by their end (an unknown end
    last), then by the order they were extracted. Every other fact is **undated** and follows, in
    extraction order: it has no place on the line, and the reader is told why (a condition is not
    read for a time; a document may state none; it may state words that could not be placed).

    A date range keeps a dated fact when its known period overlaps the range; a bound the fact
    does not have is open on that side (so "since 2019" matches any range from 2019 on). It never
    removes an undated fact: such a fact is neither inside nor outside a range, and hiding it
    without saying so would be a silent loss. `total` is the count before `limit` cut the list.
    """
    return list(
        conn.execute(
            f"""
            SELECT q.*, k.dated, count(*) OVER () AS total_count FROM (
                {_REVIEW_SELECT}
                WHERE f.subject_id = %(subject)s
                  AND f.verification_state = ANY(%(states)s::text[])
                  AND (%(types)s::text[] IS NULL OR f.fact_type = ANY(%(types)s::text[]))
            ) AS q
            CROSS JOIN LATERAL (
                SELECT coalesce(
                    q.t_basis IN ('stated_date', 'relative_to_document_date')
                    AND (q.t_start_date IS NOT NULL OR q.t_end_date IS NOT NULL),
                    false
                ) AS dated
            ) AS k
            WHERE NOT k.dated
               OR ((%(date_from)s::date IS NULL OR q.t_end_date IS NULL
                    OR q.t_end_date >= %(date_from)s::date)
                   AND (%(date_to)s::date IS NULL OR q.t_start_date IS NULL
                        OR q.t_start_date <= %(date_to)s::date))
            ORDER BY k.dated DESC,
                     coalesce(q.t_start_date, q.t_end_date),
                     q.t_end_date NULLS LAST,
                     q.created_at, q.id
            LIMIT %(limit)s
            """,  # noqa: S608  (constant column and join lists, no user input)
            {
                "subject": subject_id,
                "states": list(states),
                "types": list(fact_types) if fact_types is not None else None,
                "date_from": date_from,
                "date_to": date_to,
                "limit": limit,
            },
        ).fetchall()
    )


def get_for_review(conn: Connection, fact_id: UUID) -> dict[str, Any] | None:
    """One fact in any state, with the document it is from and why it may need a closer look."""
    return conn.execute(f"{_REVIEW_SELECT} WHERE f.id = %s", (fact_id,)).fetchone()


def list_by_ids(conn: Connection, fact_ids: Sequence[UUID]) -> list[dict[str, Any]]:
    """The facts with these ids, in any state, each with its document, in no particular order."""
    return list(
        conn.execute(
            f"{_REVIEW_SELECT} WHERE f.id = ANY(%s)",
            (list(fact_ids),),
        ).fetchall()
    )


def list_for_review(
    conn: Connection,
    *,
    state: str,
    fact_type: str | None,
    purpose: str,
    limit: int,
    after: tuple[int, Any, UUID] | None,
) -> list[dict[str, Any]]:
    """Facts in one state, with the document each is from and why it may need a closer look.

    `purpose` is the purpose of the subject the facts are about (`research`, `evaluation`) or
    `all`: evaluation subjects are kept out of the usual queue (ADR-0023, D2).

    The `unverified` queue puts facts with a reason first (priority 0) and the rest after (priority
    1); within a group, and for every other state, facts keep the order they were extracted in. The
    page position is the last row's (priority, created_at, id), so a fact decided meanwhile cannot
    make a page skip or repeat another.
    """
    position = (after[0], after[1], after[2]) if after else (-1, None, None)
    return list(
        conn.execute(
            f"""
            SELECT * FROM (
                {_REVIEW_SELECT}
                WHERE f.verification_state = %(state)s
                  AND (%(fact_type)s::text IS NULL OR f.fact_type = %(fact_type)s::text)
                  AND (%(purpose)s::text = 'all' OR s.purpose = %(purpose)s::text)
            ) AS q
            CROSS JOIN LATERAL (
                SELECT CASE WHEN q.verification_state = 'unverified'
                             AND NOT (q.reason_hedged OR q.reason_unknown
                                      OR q.reason_time_unresolved OR q.reason_time_uncertain)
                            THEN 1 ELSE 0 END AS priority
            ) AS p
            WHERE %(has_after)s = false
               OR (p.priority, q.created_at, q.id)
                  > (%(priority)s::int, %(created_at)s::timestamptz, %(id)s::uuid)
            ORDER BY p.priority, q.created_at, q.id
            LIMIT %(limit)s
            """,  # noqa: S608  (constant column and join lists, no user input)
            {
                "state": state,
                "fact_type": fact_type,
                "purpose": purpose,
                "limit": limit,
                "has_after": after is not None,
                "priority": position[0],
                "created_at": position[1],
                "id": position[2],
            },
        ).fetchall()
    )
