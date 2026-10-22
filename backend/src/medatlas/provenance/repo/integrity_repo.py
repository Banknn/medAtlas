"""SQL for the integrity checks. READ ONLY, and over tables other modules own.

ARCHITECTURE 3.3 lets a module run "a clearly named read-only query" over another module's tables
when it reports on them. This is that: every statement here is a SELECT (the service runs them in a
read-only transaction, so a mistake here cannot write), and the tables it reads belong to `fact`,
`document`, `processing`, `ai`, and `verification`. It also reads yoyo's ledger, which no domain
module owns, to know whether every migration is applied.

Each check is two statements, keyed by the code in `CHECKS` (a test checks the keys agree):

- `examined`: how many rows the check looks at (its `unit`).
- `violations`: the rows that break it, as `record_id` and `fact_id` (null when there is no fact).

The statements read and compare text inside the database and return only ids, so no quote or segment
text leaves it. What each check asserts is written in ADR-0022; a violation is a row that is wrong,
which the database's own triggers and keys normally prevent, so a violation means something got past
them (a restore made with triggers off, a superuser's edit, a defect), or a rule only code holds
(`state.payload`) was broken.
"""

from dataclasses import dataclass
from uuid import UUID

from medatlas.platform.db import Connection
from medatlas.provenance.type.integrity import RecordKind, Violation


@dataclass(frozen=True)
class CheckSql:
    examined: str  # one row, column `n`
    violations: str  # rows of (record_id, fact_id)


# Every typed content row of every fact kind, with its kind, so one statement can ask the same
# question of all five tables. A new kind adds a line here and in the completeness trigger.
_CONTENT = """(
    SELECT fact_id, revision_number, 'condition'::text AS fact_type FROM fact_condition
    UNION ALL SELECT fact_id, revision_number, 'observation' FROM fact_observation
    UNION ALL SELECT fact_id, revision_number, 'medication_statement' FROM fact_medication_statement
    UNION ALL SELECT fact_id, revision_number, 'procedure' FROM fact_procedure
    UNION ALL SELECT fact_id, revision_number, 'event' FROM fact_event
)"""

# The fact a span is cited for (the first link, if several), so a violation on a span can be opened.
_SPAN_FACT = """(
    SELECT e.fact_id FROM evidence_link e
     WHERE e.source_span_id = s.id ORDER BY e.created_at, e.id LIMIT 1
)"""

# Kinds of fact that are read for a time (a condition is not; ADR-0021 D1).
_TIMED_KINDS = "('observation', 'medication_statement', 'procedure', 'event')"

CHECK_SQL: dict[str, CheckSql] = {
    # --- quote: a span's quote is the source text at its offsets ---------------------------------
    "quote.span_text": CheckSql(
        examined="SELECT count(*) AS n FROM source_span s JOIN segment g ON g.id = s.segment_id",
        violations=f"""
            SELECT s.id AS record_id, {_SPAN_FACT} AS fact_id
              FROM source_span s
              JOIN segment g ON g.id = s.segment_id
             WHERE s.end_offset > length(g.text)
                OR substr(g.text, s.start_offset + 1, s.end_offset - s.start_offset)
                   IS DISTINCT FROM s.quote
        """,  # noqa: S608  (constants only, no input)
    ),
    # --- references: every pointer in the chain lands on a row ------------------------------------
    "references.evidence_targets": CheckSql(
        examined="SELECT count(*) AS n FROM evidence_link",
        violations="""
            SELECT e.id AS record_id, f.id AS fact_id
              FROM evidence_link e
              LEFT JOIN fact f ON f.id = e.fact_id
              LEFT JOIN source_span s ON s.id = e.source_span_id
              LEFT JOIN processing_run r ON r.id = e.processing_run_id AND r.stage = 'extract'
             WHERE f.id IS NULL OR s.id IS NULL OR r.id IS NULL
        """,
    ),
    "references.span_segment": CheckSql(
        examined="SELECT count(*) AS n FROM source_span",
        violations=f"""
            SELECT s.id AS record_id, {_SPAN_FACT} AS fact_id
              FROM source_span s
              LEFT JOIN segment g ON g.id = s.segment_id
             WHERE g.id IS NULL
        """,  # noqa: S608  (constants only, no input)
    ),
    "references.segment_source": CheckSql(
        examined="SELECT count(*) AS n FROM segment",
        violations="""
            SELECT g.id AS record_id, NULL::uuid AS fact_id
              FROM segment g
              LEFT JOIN document_version v ON v.id = g.document_version_id
              LEFT JOIN processing_run r
                     ON r.id = g.parse_run_id AND r.stage = 'parse'
                    AND r.document_version_id = g.document_version_id
             WHERE v.id IS NULL OR r.id IS NULL
        """,
    ),
    "references.run_inputs": CheckSql(
        examined="SELECT count(*) AS n FROM processing_run WHERE stage = 'extract'",
        violations="""
            SELECT r.id AS record_id, NULL::uuid AS fact_id
              FROM processing_run r
              LEFT JOIN processing_run p
                     ON p.id = r.parent_run_id AND p.stage = 'parse'
                    AND p.document_version_id = r.document_version_id
              LEFT JOIN prompt_version pv ON pv.id = r.prompt_version_id
             WHERE r.stage = 'extract' AND (p.id IS NULL OR pv.id IS NULL)
        """,
    ),
    "references.decision_targets": CheckSql(
        examined="SELECT count(*) AS n FROM verification_decision WHERE fact_id IS NOT NULL",
        violations="""
            SELECT d.id AS record_id, f.id AS fact_id
              FROM verification_decision d
              LEFT JOIN fact f ON f.id = d.fact_id
              LEFT JOIN fact_revision r
                     ON r.fact_id = d.fact_id AND r.revision_number = d.revision_number
             WHERE d.fact_id IS NOT NULL AND (f.id IS NULL OR r.fact_id IS NULL)
        """,
    ),
    "references.revision_content": CheckSql(
        examined="SELECT count(*) AS n FROM fact",
        violations=f"""
            SELECT f.id AS record_id, f.id AS fact_id
              FROM fact f
             WHERE EXISTS (
                    SELECT 1 FROM fact_revision r
                     WHERE r.fact_id = f.id
                       AND NOT EXISTS (
                            SELECT 1 FROM {_CONTENT} c
                             WHERE c.fact_id = r.fact_id
                               AND c.revision_number = r.revision_number
                               AND c.fact_type = r.fact_type))
        """,  # noqa: S608  (constants only, no input)
    ),
    "references.content_revision": CheckSql(
        examined=f"SELECT count(*) AS n FROM {_CONTENT} c",  # noqa: S608  (constants only)
        violations=f"""
            SELECT c.fact_id AS record_id, f.id AS fact_id
              FROM {_CONTENT} c
              LEFT JOIN fact_revision r
                     ON r.fact_id = c.fact_id AND r.revision_number = c.revision_number
                    AND r.fact_type = c.fact_type
              LEFT JOIN fact f ON f.id = c.fact_id
             WHERE r.fact_id IS NULL
        """,  # noqa: S608  (constants only, no input)
    ),
    "references.invocation_targets": CheckSql(
        examined="SELECT count(*) AS n FROM ai_invocation",
        violations="""
            SELECT i.id AS record_id, NULL::uuid AS fact_id
              FROM ai_invocation i
              LEFT JOIN prompt_version pv ON pv.id = i.prompt_version_id
              LEFT JOIN processing_run r ON r.id = i.processing_run_id
             WHERE pv.id IS NULL OR (i.processing_run_id IS NOT NULL AND r.id IS NULL)
        """,
    ),
    "references.unused_span": CheckSql(
        examined="SELECT count(*) AS n FROM source_span",
        violations="""
            SELECT s.id AS record_id, NULL::uuid AS fact_id
              FROM source_span s
             WHERE NOT EXISTS (SELECT 1 FROM evidence_link e WHERE e.source_span_id = s.id)
        """,
    ),
    # --- completeness: what the chain should hold is there ----------------------------------------
    "completeness.fact_producer": CheckSql(
        examined="SELECT count(*) AS n FROM fact",
        violations="""
            SELECT f.id AS record_id, f.id AS fact_id
              FROM fact f
              LEFT JOIN processing_run r ON r.id = f.processing_run_id
             WHERE r.id IS NULL OR r.stage <> 'extract' OR r.status <> 'succeeded'
                OR r.finished_at IS NULL OR r.component_name IS NULL
                OR r.component_version IS NULL OR r.prompt_version_id IS NULL
                OR r.provider IS NULL OR r.model IS NULL
        """,
    ),
    "completeness.first_revision": CheckSql(
        examined="SELECT count(*) AS n FROM fact",
        violations="""
            SELECT f.id AS record_id, f.id AS fact_id
              FROM fact f
              LEFT JOIN fact_revision r ON r.fact_id = f.id AND r.revision_number = 1
             WHERE r.fact_id IS NULL
                OR r.created_by_run_id IS DISTINCT FROM f.processing_run_id
                OR r.created_by_user_id IS NOT NULL
        """,
    ),
    "completeness.fact_support": CheckSql(
        examined="SELECT count(*) AS n FROM fact WHERE origin = 'ai_extracted'",
        violations="""
            SELECT f.id AS record_id, f.id AS fact_id
              FROM fact f
             WHERE f.origin = 'ai_extracted'
               AND NOT EXISTS (
                    SELECT 1 FROM evidence_link e
                     WHERE e.fact_id = f.id AND e.role = 'supports'
                       AND e.processing_run_id = f.processing_run_id)
        """,
    ),
    "completeness.evidence_scope": CheckSql(
        examined="""
            SELECT count(*) AS n
              FROM evidence_link e
              JOIN source_span s ON s.id = e.source_span_id
              JOIN segment g ON g.id = s.segment_id
              JOIN processing_run r ON r.id = e.processing_run_id
              JOIN fact f ON f.id = e.fact_id
        """,
        violations="""
            SELECT e.id AS record_id, f.id AS fact_id
              FROM evidence_link e
              JOIN source_span s ON s.id = e.source_span_id
              JOIN segment g ON g.id = s.segment_id
              JOIN processing_run r ON r.id = e.processing_run_id
              JOIN fact f ON f.id = e.fact_id
              LEFT JOIN document_version v ON v.id = g.document_version_id
              LEFT JOIN document d ON d.id = v.document_id
             WHERE g.parse_run_id IS DISTINCT FROM r.parent_run_id
                OR d.subject_id IS DISTINCT FROM f.subject_id
        """,
    ),
    "completeness.evidence_call": CheckSql(
        examined="""
            SELECT count(*) AS n
              FROM evidence_link e JOIN source_span s ON s.id = e.source_span_id
        """,
        violations="""
            SELECT e.id AS record_id, e.fact_id AS fact_id
              FROM evidence_link e
              JOIN source_span s ON s.id = e.source_span_id
             WHERE NOT EXISTS (
                    SELECT 1 FROM ai_invocation i
                     WHERE i.processing_run_id = e.processing_run_id
                       AND i.outcome IN ('ok', 'domain_invalid')
                       AND s.segment_id = ANY (i.input_ids))
        """,
    ),
    "completeness.time_context": CheckSql(
        examined=f"SELECT count(*) AS n FROM fact WHERE fact_type IN {_TIMED_KINDS}",  # noqa: S608  (constants only)
        violations=f"""
            SELECT f.id AS record_id, f.id AS fact_id
              FROM fact f
             WHERE f.fact_type IN {_TIMED_KINDS}
               AND (
                    NOT EXISTS (
                        SELECT 1 FROM fact_temporal t
                         WHERE t.fact_id = f.id AND t.revision_number = 1)
                    OR EXISTS (
                        SELECT 1
                          FROM fact_temporal t
                          JOIN fact_revision r
                            ON r.fact_id = t.fact_id AND r.revision_number = t.revision_number
                          LEFT JOIN evidence_link e ON e.id = t.phrase_evidence_id
                         WHERE t.fact_id = f.id AND t.phrase_evidence_id IS NOT NULL
                           AND (e.id IS NULL OR e.role <> 'context' OR e.fact_id <> f.id
                                OR e.processing_run_id IS DISTINCT FROM r.created_by_run_id)))
        """,  # noqa: S608  (constants only, no input)
    ),
    # --- state: a fact's state is what its decisions say -----------------------------------------
    "state.latest_decision": CheckSql(
        examined="SELECT count(*) AS n FROM fact",
        violations="""
            SELECT f.id AS record_id, f.id AS fact_id
              FROM fact f
              LEFT JOIN LATERAL (
                    SELECT d.decision_number, d.to_state
                      FROM verification_decision d
                     WHERE d.fact_id = f.id
                     ORDER BY d.decision_number DESC LIMIT 1) latest ON true
             WHERE (latest.decision_number IS NULL
                    AND (f.verification_state <> 'unverified'
                         OR f.last_decision_number IS NOT NULL))
                OR (latest.decision_number IS NOT NULL
                    AND (f.last_decision_number IS DISTINCT FROM latest.decision_number
                         OR f.verification_state <> latest.to_state))
        """,
    ),
    "state.decision_chain": CheckSql(
        examined="""
            SELECT count(DISTINCT fact_id) AS n
              FROM verification_decision WHERE fact_id IS NOT NULL
        """,
        violations="""
            SELECT d.fact_id AS record_id, f.id AS fact_id
              FROM (
                    SELECT x.fact_id, x.decision_number, x.from_state, x.decision,
                           x.revision_number, x.reviewer_id,
                           lag(x.to_state) OVER w AS previous_state,
                           lag(x.decision_number) OVER w AS previous_number
                      FROM verification_decision x
                     WHERE x.fact_id IS NOT NULL
                    WINDOW w AS (PARTITION BY x.fact_id ORDER BY x.decision_number)) d
              LEFT JOIN fact f ON f.id = d.fact_id
              LEFT JOIN fact_revision r
                     ON r.fact_id = d.fact_id AND r.revision_number = d.revision_number
             WHERE d.decision_number IS DISTINCT FROM coalesce(d.previous_number, 0) + 1
                OR d.from_state IS DISTINCT FROM coalesce(d.previous_state, 'unverified')
                OR (d.decision = 'correct'
                    AND (r.revision_number IS NULL OR r.revision_number = 1
                         OR r.created_by_user_id IS DISTINCT FROM d.reviewer_id))
             GROUP BY d.fact_id, f.id
        """,
    ),
    "state.revision_numbers": CheckSql(
        examined="SELECT count(DISTINCT fact_id) AS n FROM fact_revision",
        violations="""
            SELECT r.fact_id AS record_id, f.id AS fact_id
              FROM fact_revision r
              LEFT JOIN fact f ON f.id = r.fact_id
             GROUP BY r.fact_id, f.id
            HAVING min(r.revision_number) <> 1
                OR max(r.revision_number) <> count(*)
                OR bool_or(r.revision_number = 1
                           AND (r.created_by_run_id IS NULL OR r.created_by_user_id IS NOT NULL))
                OR bool_or(r.revision_number > 1
                           AND (r.created_by_user_id IS NULL OR r.created_by_run_id IS NOT NULL))
        """,
    ),
    "state.correction_decision": CheckSql(
        examined="""
            SELECT count(DISTINCT fact_id) AS n FROM fact_revision WHERE revision_number > 1
        """,
        violations="""
            SELECT r.fact_id AS record_id, f.id AS fact_id
              FROM fact_revision r
              LEFT JOIN fact f ON f.id = r.fact_id
             WHERE r.revision_number > 1
               AND NOT EXISTS (
                    SELECT 1 FROM verification_decision d
                     WHERE d.fact_id = r.fact_id AND d.revision_number = r.revision_number
                       AND d.decision = 'correct' AND d.reviewer_id = r.created_by_user_id)
             GROUP BY r.fact_id, f.id
        """,
    ),
    "state.payload": CheckSql(
        examined="SELECT count(*) AS n FROM ai_invocation",
        violations="""
            SELECT i.id AS record_id, NULL::uuid AS fact_id
              FROM ai_invocation i
              LEFT JOIN ai_invocation_payload p ON p.invocation_id = i.id
             WHERE NOT (
                    (i.payload_state = 'none' AND p.invocation_id IS NULL)
                 OR (i.payload_state = 'retained'
                     AND p.invocation_id IS NOT NULL AND p.purged_at IS NULL)
                 OR (i.payload_state = 'purged'
                     AND p.invocation_id IS NOT NULL AND p.purged_at IS NOT NULL))
        """,
    ),
}


def begin_snapshot(conn: Connection, statement_timeout_ms: int | None) -> None:
    """Make the open transaction one read-only snapshot, so all the counts agree with each other.

    Must be the first statement of the transaction. `statement_timeout_ms` bounds each query
    (None: no bound).
    """
    conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    if statement_timeout_ms is not None:
        conn.execute(
            "SELECT set_config('statement_timeout', %s, true)", (str(statement_timeout_ms),)
        )


def applied_migration_ids(conn: Connection) -> set[str]:
    """Ids in yoyo's ledger table; empty if no migration has ever been applied."""
    present = conn.execute(
        "SELECT to_regclass('_yoyo_migration') IS NOT NULL AS present"
    ).fetchone()
    if present is None or not present["present"]:
        return set()
    rows = conn.execute("SELECT migration_id FROM _yoyo_migration").fetchall()
    return {row["migration_id"] for row in rows}


def count_examined(conn: Connection, code: str) -> int:
    row = conn.execute(CHECK_SQL[code].examined).fetchone()
    assert row is not None  # noqa: S101  (a count always returns a row)
    return int(row["n"])


def count_violations(conn: Connection, code: str) -> int:
    row = conn.execute(
        f"SELECT count(*) AS n FROM ({CHECK_SQL[code].violations}) v"  # noqa: S608  (constant SQL)
    ).fetchone()
    assert row is not None  # noqa: S101
    return int(row["n"])


def list_violations(
    conn: Connection, code: str, record_kind: RecordKind, limit: int
) -> list[Violation]:
    """At most `limit` violations, in a stable order (by record id)."""
    rows = conn.execute(
        f"SELECT record_id, fact_id FROM ({CHECK_SQL[code].violations}) v "  # noqa: S608  (constant SQL)
        "ORDER BY record_id LIMIT %s",
        (limit,),
    ).fetchall()
    return [
        Violation(
            record_kind=record_kind,
            record_id=UUID(str(row["record_id"])),
            fact_id=None if row["fact_id"] is None else UUID(str(row["fact_id"])),
        )
        for row in rows
    ]
