"""SQL for finding facts: those whose current words contain the words asked for (ADR-0024, D4).

**What is matched.** The typed content of a fact's **current (latest) revision**, and nothing else:
the words of a condition, an observation (its name, value, unit, reference range, and flag), a
medication statement (its substance, dose, route, frequency, and the words that state its status), a
procedure, or an event. Not the evidence quote (it is a passage of the document, found as one), not
the words of a time, not a concept mapping, and not an earlier revision (a correction replaces the
words that are searched; the model's original stays in the fact's history).

**The indexes.** `to_tsvector(...)` below is written exactly as the indexes of migration 0019 are,
because an index serves only a query that uses the same expression; a test checks that each kind's
query uses its index.

Read-only: it joins `fact` and its typed tables, which `fact` owns, as ARCHITECTURE section 3.3
allows a clearly named read-only query to do. The facts themselves are then read through the `fact`
service, so a fact is assembled in one place.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from medatlas.platform.db import Connection
from medatlas.search.repo.query_repo import CONFIG
from medatlas.search.type.search import FactField


@dataclass(frozen=True)
class FactKind:
    fact_type: str
    table: str
    # The searched words of the kind: the name the API gives each, and its column.
    fields: tuple[tuple[FactField, str], ...]
    # What the index is built on, written with the typed table's alias `t`.
    words: str


KINDS: tuple[FactKind, ...] = (
    FactKind(
        "condition",
        "fact_condition",
        (("condition_text", "condition_text"),),
        "t.condition_text",
    ),
    FactKind(
        "observation",
        "fact_observation",
        (
            ("name", "name"),
            ("value_text", "value_text"),
            ("unit", "unit"),
            ("reference_range", "reference_range"),
            ("flag", "flag"),
        ),
        "t.name || ' ' || t.value_text || ' ' || coalesce(t.unit, '')"
        " || ' ' || coalesce(t.reference_range, '') || ' ' || coalesce(t.flag, '')",
    ),
    FactKind(
        "medication_statement",
        "fact_medication_statement",
        (
            ("substance", "substance"),
            ("dose", "dose"),
            ("route", "route"),
            ("frequency", "frequency"),
            ("status_text", "status_text"),
        ),
        "t.substance || ' ' || coalesce(t.dose, '') || ' ' || coalesce(t.route, '')"
        " || ' ' || coalesce(t.frequency, '') || ' ' || coalesce(t.status_text, '')",
    ),
    FactKind(
        "procedure", "fact_procedure", (("procedure_text", "procedure_text"),), "t.procedure_text"
    ),
    FactKind("event", "fact_event", (("event_text", "event_text"),), "t.event_text"),
)
KIND_OF = {kind.fact_type: kind for kind in KINDS}


def _branch(kind: FactKind) -> str:
    """The hits of one kind: its typed row at the fact's latest revision, and its document."""
    vector = f"to_tsvector({CONFIG}, {kind.words})"
    tsq = f"websearch_to_tsquery({CONFIG}, %(query)s)"
    return f"""
        SELECT f.id AS fact_id, f.fact_type, f.created_at, f.proposal_key,
               ts_rank_cd({vector}, {tsq}) AS score,
               v.id AS version_id, v.version_number, v.original_filename AS file_name,
               v.document_date, v.document_date_precision, d.id AS document_id, d.document_type
        FROM fact AS f
        JOIN LATERAL (
            SELECT revision_number FROM fact_revision
            WHERE fact_id = f.id ORDER BY revision_number DESC LIMIT 1
        ) AS r ON true
        JOIN {kind.table} AS t ON t.fact_id = f.id AND t.revision_number = r.revision_number
        JOIN processing_run AS run ON run.id = f.processing_run_id
        JOIN document_version AS v ON v.id = run.document_version_id
        JOIN document AS d ON d.id = v.document_id
        LEFT JOIN LATERAL (
            SELECT basis, start_date, end_date FROM fact_temporal
            WHERE fact_id = f.id AND revision_number <= r.revision_number
            ORDER BY revision_number DESC LIMIT 1
        ) AS tt ON true
        WHERE {vector} @@ {tsq}
          AND f.subject_id = ANY(%(subjects)s)
          AND f.verification_state = ANY(%(states)s::text[])
          AND (%(types)s::text[] IS NULL OR d.document_type = ANY(%(types)s::text[]))
          AND (NOT coalesce(tt.basis IN ('stated_date', 'relative_to_document_date')
                            AND (tt.start_date IS NOT NULL OR tt.end_date IS NOT NULL), false)
               OR ((%(date_from)s::date IS NULL OR tt.end_date IS NULL
                    OR tt.end_date >= %(date_from)s::date)
                   AND (%(date_to)s::date IS NULL OR tt.start_date IS NULL
                        OR tt.start_date <= %(date_to)s::date)))
    """  # noqa: S608  (constant kind spec; the phrase and the values are bound parameters)


def search(
    conn: Connection,
    *,
    subject_ids: Sequence[UUID],
    query: str,
    states: Sequence[str],
    document_types: Sequence[str] | None,
    date_from: date | None,
    date_to: date | None,
    limit: int,
) -> list[dict[str, Any]]:
    """The best `limit` facts for a phrase, best first, with how many matched in all.

    A date range keeps a **dated** fact whose stated period overlaps it, and never removes an
    undated one (a condition is never read for a time, and a document may state none): exactly the
    timeline's rule, including that a period with no stated end is treated as continuing after its
    start. Only facts in one of `states` are read, so a caller that does not name `rejected` never
    sees a fact a reviewer threw away. The order is by score, then by when the fact was extracted
    (and its key, which is the same on every machine), so the same data always gives the same order.
    """
    union = " UNION ALL ".join(_branch(kind) for kind in KINDS)
    return list(
        conn.execute(
            f"""
            SELECT hits.*, count(*) OVER () AS total_count FROM ({union}) AS hits
            ORDER BY score DESC, created_at, proposal_key
            LIMIT %(limit)s
            """,  # noqa: S608  (constant configuration, columns, and expressions; values are bound parameters)
            {
                "query": query,
                "subjects": list(subject_ids),
                "states": list(states),
                "types": list(document_types) if document_types is not None else None,
                "date_from": date_from,
                "date_to": date_to,
                "limit": limit,
            },
        ).fetchall()
    )


def field_headlines(
    conn: Connection,
    facts: Sequence[tuple[UUID, str]],
    query: str,
    *,
    start: str,
    stop: str,
) -> dict[UUID, dict[str, tuple[str, str]]]:
    """For each fact, each of its searched words that is set: `(text, text with matches marked)`.

    `facts` are `(fact id, fact type)` pairs. `start` and `stop` are single characters the caller
    has checked do not occur in these texts (`highlighting.py`). The fields are those of the
    fact's current revision, the same words the search matched.
    """
    options = f"StartSel={start}, StopSel={stop}, HighlightAll=TRUE"
    result: dict[UUID, dict[str, tuple[str, str]]] = {}
    for kind in KINDS:
        ids = [fact_id for fact_id, fact_type in facts if fact_type == kind.fact_type]
        if not ids:
            continue
        columns = ", ".join(
            f"t.{column} AS raw_{field}, ts_headline({CONFIG}, t.{column},"
            f" websearch_to_tsquery({CONFIG}, %(query)s), %(options)s) AS marked_{field}"
            for field, column in kind.fields
        )
        rows = conn.execute(
            f"""
            SELECT t.fact_id, {columns}
            FROM {kind.table} AS t
            WHERE t.fact_id = ANY(%(ids)s)
              AND t.revision_number = (
                  SELECT max(revision_number) FROM fact_revision WHERE fact_id = t.fact_id)
            """,  # noqa: S608  (constant table, column, and field names; values are bound parameters)
            {"query": query, "options": options, "ids": ids},
        ).fetchall()
        for row in rows:
            result[row["fact_id"]] = {
                field: (row[f"raw_{field}"], row[f"marked_{field}"])
                for field, _ in kind.fields
                if row[f"raw_{field}"] is not None
            }
    return result
