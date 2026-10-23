"""SQL for the terminology tables. Persistence only: no decisions about what a match means.

Loaded terminology and mappings are never deleted, and a mapping changes only in its state
(migration 0016). The reads of mappings join the fact tables (`fact`, `fact_condition`,
`fact_observation`, `fact_medication_statement`) and, for the review queue, the document tables and
`prompt_version`: they are read-only questions that put a mapping beside the wording it was made
for and the place that wording came from. They are the one place this module looks at another
module's tables, as `fact`'s review queue does for documents.

Only the **latest loaded version of each system** is offered for matching and as a catalog
(`_CURRENT_SYSTEMS`): two versions of one system would otherwise make every wording ambiguous. A
mapping keeps pointing at the concept it was made with, whatever has been loaded since.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from medatlas.platform.db import Connection

# The most recently loaded version of each system code.
_CURRENT_SYSTEMS = """
    SELECT DISTINCT ON (code) id FROM terminology_system ORDER BY code, loaded_at DESC, id DESC
"""

# --- loading ------------------------------------------------------------------------------------


def find_system(conn: Connection, code: str, version: str) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT id, content_hash FROM terminology_system WHERE code = %s AND version = %s",
        (code, version),
    ).fetchone()


def insert_system(
    conn: Connection,
    *,
    code: str,
    version: str,
    name: str,
    kind: str,
    license_note: str,
    content_hash: str,
) -> UUID:
    row = conn.execute(
        """
        INSERT INTO terminology_system (code, version, name, kind, license_note, content_hash)
        VALUES (%s, %s, %s, %s, %s, %s) RETURNING id
        """,
        (code, version, name, kind, license_note, content_hash),
    ).fetchone()
    assert row is not None  # noqa: S101  (an INSERT ... RETURNING yields its row)
    system_id: UUID = row["id"]
    return system_id


def insert_concept(
    conn: Connection, *, system_id: UUID, code: str, display: str, domain: str
) -> UUID:
    row = conn.execute(
        """
        INSERT INTO concept (system_id, code, display, domain) VALUES (%s, %s, %s, %s)
        RETURNING id
        """,
        (system_id, code, display, domain),
    ).fetchone()
    assert row is not None  # noqa: S101  (an INSERT ... RETURNING yields its row)
    concept_id: UUID = row["id"]
    return concept_id


def insert_term(
    conn: Connection,
    *,
    system_id: UUID,
    domain: str,
    concept_id: UUID,
    kind: str,
    term: str,
    normalized_term: str,
) -> None:
    conn.execute(
        """
        INSERT INTO concept_term (system_id, domain, normalized_term, concept_id, kind, term)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (system_id, domain, normalized_term, concept_id, kind, term),
    )


# --- systems and concepts -----------------------------------------------------------------------

_SYSTEM_SELECT = """
    SELECT s.id, s.code, s.version, s.name, s.kind, s.license_note, s.loaded_at,
           (SELECT count(*) FROM concept AS c WHERE c.system_id = s.id) AS concept_count
    FROM terminology_system AS s
"""


def get_system(conn: Connection, system_id: UUID) -> dict[str, Any] | None:
    return conn.execute(f"{_SYSTEM_SELECT} WHERE s.id = %s", (system_id,)).fetchone()


def list_systems(conn: Connection) -> list[dict[str, Any]]:
    return list(conn.execute(f"{_SYSTEM_SELECT} ORDER BY s.code, s.loaded_at, s.id").fetchall())


def current_systems(conn: Connection) -> list[dict[str, Any]]:
    """The current version of each loaded system, with the digest of the content that was loaded."""
    return list(
        conn.execute(
            f"""
            SELECT code, version, content_hash FROM terminology_system
            WHERE id IN ({_CURRENT_SYSTEMS}) ORDER BY code
            """  # noqa: S608  (constant text)
        ).fetchall()
    )


def count_current_concepts(conn: Connection) -> int:
    """How many concepts the current versions of the loaded systems offer (0: nothing is loaded)."""
    row = conn.execute(
        f"SELECT count(*) AS n FROM concept WHERE system_id IN ({_CURRENT_SYSTEMS})"  # noqa: S608
    ).fetchone()
    assert row is not None  # noqa: S101  (a count always yields a row)
    count: int = row["n"]
    return count


def search_concepts(
    conn: Connection,
    *,
    domain: str | None,
    system_code: str | None,
    code_pattern: str | None,
    term_pattern: str | None,
    unit_term_pattern: str | None,
    after: tuple[str, UUID] | None,
    limit: int,
) -> list[dict[str, Any]]:
    """Concepts whose code or a term contains the text, by display text. Patterns are LIKE patterns
    already escaped by the caller; no pattern means no text filter."""
    return list(
        conn.execute(
            """
            SELECT c.id, c.code, c.display, c.domain,
                   s.code AS system_code, s.version AS system_version, s.name AS system_name,
                   s.kind AS system_kind
            FROM concept AS c
            JOIN terminology_system AS s ON s.id = c.system_id
            WHERE (%(domain)s::text IS NULL OR c.domain = %(domain)s::text)
              AND (%(system)s::text IS NULL OR s.code = %(system)s::text)
              AND (%(code_pattern)s::text IS NULL
                   OR c.code ILIKE %(code_pattern)s::text
                   OR EXISTS (
                       SELECT 1 FROM concept_term AS t
                       WHERE t.concept_id = c.id
                         AND ((t.domain <> 'unit' AND t.normalized_term LIKE %(term_pattern)s::text)
                              OR (t.domain = 'unit'
                                  AND t.normalized_term LIKE %(unit_term_pattern)s::text))))
              AND (%(has_after)s = false
                   OR (c.display, c.id) > (%(after_display)s::text, %(after_id)s::uuid))
            ORDER BY c.display, c.id
            LIMIT %(limit)s
            """,
            {
                "domain": domain,
                "system": system_code,
                "code_pattern": code_pattern,
                "term_pattern": term_pattern,
                "unit_term_pattern": unit_term_pattern,
                "has_after": after is not None,
                "after_display": after[0] if after else None,
                "after_id": after[1] if after else None,
                "limit": limit,
            },
        ).fetchall()
    )


def synonyms_of(conn: Connection, concept_ids: Sequence[UUID]) -> list[dict[str, Any]]:
    return list(
        conn.execute(
            """
            SELECT concept_id, term FROM concept_term
            WHERE concept_id = ANY(%s) AND kind = 'synonym'
            ORDER BY term
            """,
            (list(concept_ids),),
        ).fetchall()
    )


# --- matching -----------------------------------------------------------------------------------


def find_matches(conn: Connection, domain: str, normalized_term: str) -> list[dict[str, Any]]:
    """The concepts, in the current systems, one of whose terms is exactly this normalized term."""
    return list(
        conn.execute(
            f"""
            SELECT t.concept_id, t.kind FROM concept_term AS t
            WHERE t.domain = %s AND t.normalized_term = %s
              AND t.system_id IN ({_CURRENT_SYSTEMS})
            """,  # noqa: S608  (constant text, values are bound parameters)
            (domain, normalized_term),
        ).fetchall()
    )


def catalog(conn: Connection, domain: str) -> list[dict[str, Any]]:
    """Every concept of a domain in the current systems, in a fixed order."""
    return list(
        conn.execute(
            f"""
            SELECT c.id AS concept_id, s.code AS system_code, s.version AS system_version,
                   c.code, c.display
            FROM concept AS c JOIN terminology_system AS s ON s.id = c.system_id
            WHERE c.domain = %s AND c.system_id IN ({_CURRENT_SYSTEMS})
            ORDER BY s.code, c.code
            """,  # noqa: S608  (constant text, values are bound parameters)
            (domain,),
        ).fetchall()
    )


# --- mappings -----------------------------------------------------------------------------------


def mapped_keys(conn: Connection, fact_ids: Sequence[UUID]) -> list[dict[str, Any]]:
    """The (fact, revision, field) triples of these facts that already have a mapping."""
    return list(
        conn.execute(
            "SELECT fact_id, revision_number, field FROM concept_mapping WHERE fact_id = ANY(%s)",
            (list(fact_ids),),
        ).fetchall()
    )


def insert_mapping(
    conn: Connection,
    *,
    fact_id: UUID,
    revision_number: int,
    field: str,
    concept_id: UUID,
    method: str,
    run_id: UUID,
) -> UUID | None:
    """Store a mapping, unless that wording of that revision already has one (then None)."""
    row = conn.execute(
        """
        INSERT INTO concept_mapping
            (fact_id, revision_number, field, concept_id, method, processing_run_id)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT ON CONSTRAINT concept_mapping_one_per_field DO NOTHING
        RETURNING id
        """,
        (fact_id, revision_number, field, concept_id, method, run_id),
    ).fetchone()
    if row is None:
        return None
    mapping_id: UUID = row["id"]
    return mapping_id


# The wording a mapping was made for is read from the typed table of its kind, at the revision the
# mapping names (the fact's own words, exactly as stored).
_MAPPING_SELECT = """
    SELECT m.id, m.fact_id, m.fact_type, m.revision_number, m.field, m.method,
           m.verification_state, m.last_decision_number, m.created_at,
           CASE m.field
               WHEN 'condition_text' THEN fc.condition_text
               WHEN 'observation_name' THEN fo.name
               WHEN 'observation_unit' THEN fo.unit
               ELSE fm.substance
           END AS source_text,
           fo.value_numeric,
           (SELECT max(revision_number) FROM fact_revision WHERE fact_id = m.fact_id)
               AS current_revision_number,
           c.id AS concept_id, c.code AS concept_code, c.display AS concept_display,
           c.domain AS concept_domain,
           s.code AS system_code, s.version AS system_version, s.name AS system_name,
           s.kind AS system_kind,
           r.id AS run_id, r.component_name, r.component_version, r.provider, r.model,
           r.finished_at, r.document_version_id, r.prompt_version_id,
           f.created_at AS fact_created_at, f.verification_state AS fact_state, f.subject_id
    FROM concept_mapping AS m
    JOIN concept AS c ON c.id = m.concept_id
    JOIN terminology_system AS s ON s.id = c.system_id
    JOIN processing_run AS r ON r.id = m.processing_run_id
    JOIN fact AS f ON f.id = m.fact_id
    LEFT JOIN fact_condition AS fc
        ON fc.fact_id = m.fact_id AND fc.revision_number = m.revision_number
    LEFT JOIN fact_observation AS fo
        ON fo.fact_id = m.fact_id AND fo.revision_number = m.revision_number
    LEFT JOIN fact_medication_statement AS fm
        ON fm.fact_id = m.fact_id AND fm.revision_number = m.revision_number
"""

_REVIEW_SELECT = f"""
    SELECT mapping_row.*,
           v.id AS version_id, v.document_id, v.original_filename AS file_name,
           d.document_type, subject.display_label AS subject_label,
           subject.purpose AS subject_purpose,
           pv.name AS prompt_name, pv.version AS prompt_version
    FROM ({_MAPPING_SELECT}) AS mapping_row
    JOIN document_version AS v ON v.id = mapping_row.document_version_id
    JOIN document AS d ON d.id = v.document_id
    JOIN subject ON subject.id = mapping_row.subject_id
    LEFT JOIN prompt_version AS pv
        ON pv.id = mapping_row.prompt_version_id AND mapping_row.method = 'ai_suggested'
"""  # noqa: S608  (a constant select is interpolated, no value)


def version_exists(conn: Connection, document_id: UUID, version_id: UUID) -> bool:
    """Read-only: is this a version of this document? (the API answers 404 for an unknown one)."""
    row = conn.execute(
        "SELECT 1 AS found FROM document_version WHERE id = %s AND document_id = %s",
        (version_id, document_id),
    ).fetchone()
    return row is not None


def fact_exists(conn: Connection, fact_id: UUID) -> bool:
    """Read-only: is there such a fact? (the API answers 404 for an unknown one)."""
    return (
        conn.execute("SELECT 1 AS found FROM fact WHERE id = %s", (fact_id,)).fetchone() is not None
    )


def get_mapping(conn: Connection, mapping_id: UUID) -> dict[str, Any] | None:
    return conn.execute(f"{_MAPPING_SELECT} WHERE m.id = %s", (mapping_id,)).fetchone()


def list_for_fact(conn: Connection, fact_id: UUID) -> list[dict[str, Any]]:
    """Every mapping of a fact, of every revision, latest revision first."""
    return list(
        conn.execute(
            f"{_MAPPING_SELECT} WHERE m.fact_id = %s ORDER BY m.revision_number DESC, m.field",
            (fact_id,),
        ).fetchall()
    )


def list_for_version(
    conn: Connection,
    version_id: UUID,
    *,
    include_rejected: bool,
    limit: int,
    after: tuple[Any, UUID, int, str] | None,
) -> list[dict[str, Any]]:
    """Mappings of the facts of a version, in the order the facts were extracted.

    Mappings in the state `rejected`, and mappings of rejected facts, are left out unless asked
    for (the default view hides what a reviewer threw away, DATA-MODEL 4.4). The page position is
    the last row's (fact created, fact id, revision, field).
    """
    return list(
        conn.execute(
            f"""
            SELECT * FROM ({_MAPPING_SELECT}) AS q
            WHERE q.document_version_id = %(version)s
              AND (%(include_rejected)s
                   OR (q.verification_state <> 'rejected' AND q.fact_state <> 'rejected'))
              AND (%(has_after)s = false
                   OR (q.fact_created_at, q.fact_id, q.revision_number, q.field)
                      > (%(created)s::timestamptz, %(fact)s::uuid,
                         %(revision)s::int, %(field)s::text))
            ORDER BY q.fact_created_at, q.fact_id, q.revision_number, q.field
            LIMIT %(limit)s
            """,  # noqa: S608  (constant text, values are bound parameters)
            {
                "version": version_id,
                "include_rejected": include_rejected,
                "has_after": after is not None,
                "created": after[0] if after else None,
                "fact": after[1] if after else None,
                "revision": after[2] if after else None,
                "field": after[3] if after else None,
                "limit": limit,
            },
        ).fetchall()
    )


def get_for_review(conn: Connection, mapping_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        f"{_REVIEW_SELECT} WHERE mapping_row.id = %s",
        (mapping_id,),
    ).fetchone()


def list_for_review(
    conn: Connection,
    *,
    state: str,
    field: str | None,
    purpose: str,
    limit: int,
    after: tuple[int, Any, UUID] | None,
) -> list[dict[str, Any]]:
    """Mappings in one state with the document each is from.

    `purpose` is the purpose of the subject the facts are about (`research`, `evaluation`) or
    `all`: evaluation subjects are kept out of the usual queue (ADR-0023, D2).

    The `unverified` queue puts what a model suggested first (priority 0), then what a synonym
    matched (1), then what matched a concept's own display text (2): the order follows how much
    guessing was involved, and the method is shown with each item. Within a group, and for every
    other state, mappings keep the order they were made in. The page position is the last row's
    (priority, created, id).
    """
    return list(
        conn.execute(
            f"""
            SELECT * FROM (
                SELECT review_row.*,
                       CASE WHEN review_row.verification_state = 'unverified'
                            THEN CASE review_row.method
                                     WHEN 'ai_suggested' THEN 0 WHEN 'rule' THEN 1 ELSE 2 END
                            ELSE 0 END AS priority
                FROM ({_REVIEW_SELECT}) AS review_row
                WHERE review_row.verification_state = %(state)s
                  AND (%(field)s::text IS NULL OR review_row.field = %(field)s::text)
                  AND (%(purpose)s::text = 'all' OR review_row.subject_purpose = %(purpose)s::text)
            ) AS q
            WHERE %(has_after)s = false
               OR (q.priority, q.created_at, q.id)
                  > (%(priority)s::int, %(created_at)s::timestamptz, %(id)s::uuid)
            ORDER BY q.priority, q.created_at, q.id
            LIMIT %(limit)s
            """,  # noqa: S608  (constant text, values are bound parameters)
            {
                "state": state,
                "field": field,
                "purpose": purpose,
                "limit": limit,
                "has_after": after is not None,
                "priority": after[0] if after else None,
                "created_at": after[1] if after else None,
                "id": after[2] if after else None,
            },
        ).fetchall()
    )


# --- deciding (ADR-0020) ------------------------------------------------------------------------


def lock_for_decision(conn: Connection, mapping_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        """
        SELECT id, verification_state, last_decision_number
        FROM concept_mapping WHERE id = %s FOR UPDATE
        """,
        (mapping_id,),
    ).fetchone()


def move_to_decision(
    conn: Connection, mapping_id: UUID, *, state: str, decision_number: int
) -> None:
    conn.execute(
        """
        UPDATE concept_mapping SET verification_state = %s, last_decision_number = %s
        WHERE id = %s
        """,
        (state, decision_number, mapping_id),
    )
