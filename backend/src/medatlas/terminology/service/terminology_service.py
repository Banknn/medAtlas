"""Reading the loaded coding systems and concepts, and matching a wording to them.

Matching is deterministic (docs/TERMINOLOGY.md): a wording is compared, in the form `terms.py`
describes, with the display text and the listed synonyms of the concepts of the right domain in the
current version of each loaded system. One concept that matches is a match; none is no match; more
than one is **ambiguous** and maps nothing, because choosing between them would be a guess. The
display text wins over a synonym only when it is the same concept (the method is then `exact`).
"""

import base64
import binascii
import hashlib
import json
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from medatlas.terminology.repo import terminology_repo
from medatlas.terminology.service.terms import MAX_TERM_LENGTH, normalize_term
from medatlas.terminology.type.terminology import (
    CatalogEntry,
    ConceptDomain,
    ConceptEntry,
    ConceptPage,
    ConceptView,
    Match,
    SystemRef,
    SystemView,
)


def system_ref(row: dict[str, Any]) -> SystemRef:
    return SystemRef(
        code=row["system_code"],
        version=row["system_version"],
        name=row["system_name"],
        kind=row["system_kind"],
    )


def concept_view(row: dict[str, Any]) -> ConceptView:
    """A concept from a row with the columns of the concept (`id`, `code`, `display`, `domain`) and
    of its system (`system_code`, `system_version`, `system_name`, `system_kind`)."""
    return ConceptView(
        id=row["id"],
        system=system_ref(row),
        code=row["code"],
        display=row["display"],
        domain=row["domain"],
    )


def _to_system(row: dict[str, Any]) -> SystemView:
    return SystemView(
        id=row["id"],
        code=row["code"],
        version=row["version"],
        name=row["name"],
        kind=row["kind"],
        license_note=row["license_note"],
        loaded_at=row["loaded_at"],
        concept_count=row["concept_count"],
    )


def system_view(conn: Connection, system_id: UUID) -> SystemView:
    row = terminology_repo.get_system(conn, system_id)
    assert row is not None  # noqa: S101  (the caller has just read or written this system)
    return _to_system(row)


def list_systems(db: Database) -> list[SystemView]:
    """Every loaded version of every coding system, with how many concepts it holds."""
    with db.transaction() as conn:
        return [_to_system(row) for row in terminology_repo.list_systems(conn)]


def fingerprint(db: Database) -> str:
    """A digest of exactly which terminology matching uses now: each current system, its version,
    and the content that was loaded. It changes when a system is loaded or a new version of one is,
    and not otherwise, so work done with one terminology is not mistaken for work with another."""
    with db.transaction() as conn:
        rows = terminology_repo.current_systems(conn)
    text = "\n".join(f"{r['code']}\t{r['version']}\t{r['content_hash']}" for r in rows)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def has_terminology(db: Database) -> bool:
    """Is any concept loaded (in the current version of any system)?"""
    with db.transaction() as conn:
        return terminology_repo.count_current_concepts(conn) > 0


# --- looking concepts up (the page a person searches) -------------------------------------------


def _like(text: str) -> str:
    """A LIKE pattern for 'contains this text', with LIKE's special characters escaped."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _encode_cursor(display: str, concept_id: UUID) -> str:
    raw = json.dumps({"d": display, "i": str(concept_id)})
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_cursor(token: str) -> tuple[str, UUID]:
    try:
        padded = token + "=" * (-len(token) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode()))
        if not isinstance(data["d"], str):
            raise ValueError("not a cursor this service wrote")
        return data["d"], UUID(data["i"])
    except (binascii.Error, ValueError, KeyError, TypeError) as error:
        raise AppError("invalid_cursor", "Invalid page cursor", status_code=422) from error


def search_concepts(
    db: Database,
    *,
    text: str | None,
    domain: ConceptDomain | None,
    system_code: str | None,
    limit: int,
    cursor: str | None,
) -> ConceptPage:
    """Concepts whose code or any term contains `text`, by display text; all of them without text.

    The text is looked for in the form terms are compared in (case and spacing aside), and in the
    code as written. This lists what is loaded; it chooses nothing and maps nothing.
    """
    wanted = text.strip() if text else ""
    code_pattern = term_pattern = unit_term_pattern = None
    if wanted:
        code_pattern = _like(wanted)
        term_pattern = _like(normalize_term(wanted, "condition"))
        unit_term_pattern = _like(normalize_term(wanted, "unit"))
    after = _decode_cursor(cursor) if cursor else None
    with db.transaction() as conn:
        rows = terminology_repo.search_concepts(
            conn,
            domain=domain,
            system_code=system_code,
            code_pattern=code_pattern,
            term_pattern=term_pattern,
            unit_term_pattern=unit_term_pattern,
            after=after,
            limit=limit + 1,
        )
        page_rows = rows[:limit]
        synonyms: dict[UUID, list[str]] = {row["id"]: [] for row in page_rows}
        for synonym in terminology_repo.synonyms_of(conn, [row["id"] for row in page_rows]):
            synonyms[synonym["concept_id"]].append(synonym["term"])
    items = [
        ConceptEntry(concept=concept_view(row), synonyms=tuple(synonyms[row["id"]]))
        for row in page_rows
    ]
    next_cursor = (
        _encode_cursor(page_rows[-1]["display"], page_rows[-1]["id"])
        if len(rows) > limit and page_rows
        else None
    )
    return ConceptPage(items=items, next_cursor=next_cursor)


# --- matching a wording -------------------------------------------------------------------------


def match_wording(conn: Connection, domain: ConceptDomain, text: str) -> Match:
    """What the loaded terminology says a wording means, by exact or synonym match only."""
    normalized = normalize_term(text, domain)
    if not normalized or len(normalized) > MAX_TERM_LENGTH:
        return Match(concept_id=None, method=None)
    rows = terminology_repo.find_matches(conn, domain, normalized)
    concepts = {row["concept_id"] for row in rows}
    if not concepts:
        return Match(concept_id=None, method=None)
    if len(concepts) > 1:
        return Match(concept_id=None, method=None, ambiguous=True)
    (concept_id,) = concepts
    if any(row["kind"] in ("display", "code") for row in rows):
        return Match(concept_id=concept_id, method="exact")
    return Match(concept_id=concept_id, method="rule")


def match_wordings(db: Database, wordings: Sequence[tuple[ConceptDomain, str]]) -> list[Match]:
    """`match_wording` for several wordings, in one transaction and in the same order."""
    with db.transaction() as conn:
        return [match_wording(conn, domain, text) for domain, text in wordings]


def catalog(db: Database, domain: ConceptDomain) -> list[CatalogEntry]:
    """The concepts of a domain a model may choose from: the current version of every system."""
    with db.transaction() as conn:
        rows = terminology_repo.catalog(conn, domain)
    return [
        CatalogEntry(
            concept_id=row["concept_id"],
            system_code=row["system_code"],
            system_version=row["system_version"],
            code=row["code"],
            display=row["display"],
        )
        for row in rows
    ]
