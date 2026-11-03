"""Keyword search inside one subject (ADR-0024). Search by meaning is `semantic_service`.

A search finds the **passages** of a subject's chunked documents and the **facts** of its documents
whose words contain the words asked for, and says where each is and why it matched. It chooses
nothing for the reader: no passage or fact is hidden because it seems unimportant, and a match is
not an answer. A fact that matches may say the thing is absent (`polarity` is on the fact).

The scope is always a subject. `search_subject` is what the API calls. `search_passages` takes
several subjects and exists for the retrieval evaluation, which measures a named batch of
generated subjects (ADR-0024, D5); nothing in the API reaches it.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from medatlas.fact.service import fact_service
from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from medatlas.search.repo import fact_search_repo, passage_search_repo, query_repo
from medatlas.search.service import highlighting
from medatlas.search.type.search import (
    MAX_QUERY_CHARS,
    DocumentRef,
    FactHit,
    FactResults,
    FieldMatch,
    PassageHit,
    PassageResults,
    SearchFilters,
    SearchResults,
)
from medatlas.subject.service import subject_service
from medatlas.subject.type.partial_date import PartialDate


def clean_query(raw: str) -> str:
    """The phrase with its white space folded to single spaces, or a 422 that says what is wrong.

    The phrase is data: it is bound as a parameter, read by `websearch_to_tsquery` (which has no
    syntax that can fail or run code), never put into SQL text, and never logged. An error names
    the rule that was broken and never repeats the phrase.
    """
    text = " ".join(raw.split())
    if not text:
        raise AppError("invalid_query", "Enter a word to search for", status_code=422)
    if len(text) > MAX_QUERY_CHARS:
        raise AppError(
            "invalid_query",
            f"A search phrase is at most {MAX_QUERY_CHARS} characters",
            status_code=422,
        )
    if any(ord(char) < 32 or ord(char) == 127 for char in text):
        raise AppError(
            "invalid_query", "A search phrase cannot contain control characters", status_code=422
        )
    return text


def check_date_range(filters: SearchFilters) -> None:
    """Raise `invalid_date_range` (422) for a range that ends before it starts. Every mode checks it
    before it looks the subject up."""
    if filters.date_from and filters.date_to and filters.date_from > filters.date_to:
        raise AppError(
            "invalid_date_range", "The date range ends before it starts", status_code=422
        )


def search_subject(
    db: Database,
    subject_id: UUID,
    query: str,
    *,
    filters: SearchFilters,
    limit: int,
) -> SearchResults:
    """The passages and the facts of one subject that contain the words of `query`.

    Raises `invalid_query` (422) for a phrase that is empty, too long, has control characters, or
    asks for no word to be present; `invalid_date_range` (422) for a range that ends before it
    starts; and `subject_not_found` (404). The subject may be a research or an evaluation subject:
    naming it is what scopes the search, as it scopes a subject's timeline (ADR-0023, D2).
    """
    phrase = clean_query(query)
    check_date_range(filters)
    subject_service.get_subject(db, subject_id)
    with db.transaction() as conn:
        require_a_word(conn, phrase)
        passages = passage_hits(
            conn,
            passage_search_repo.search(
                conn,
                subject_ids=[subject_id],
                query=phrase,
                document_types=filters.document_types,
                date_from=filters.date_from,
                date_to=filters.date_to,
                limit=limit,
            ),
            phrase,
            highlight=True,
        )
        facts = facts_of(
            conn,
            fact_search_repo.search(
                conn,
                subject_ids=[subject_id],
                query=phrase,
                states=filters.states,
                document_types=filters.document_types,
                date_from=filters.date_from,
                date_to=filters.date_to,
                limit=limit,
            ),
            phrase,
        )
    return SearchResults(passages=passages, facts=facts)


def search_passages(
    db: Database, subject_ids: Sequence[UUID], query: str, *, limit: int
) -> PassageResults:
    """The passages of several subjects, ranked, without marking the words (the evaluation's use).

    The caller names the subjects, so this is an explicit scope; it is called by the retrieval
    evaluation over a batch it made, and by tests, never by a request.
    """
    phrase = clean_query(query)
    with db.transaction() as conn:
        require_a_word(conn, phrase)
        return passage_hits(
            conn,
            passage_search_repo.search(
                conn,
                subject_ids=subject_ids,
                query=phrase,
                document_types=None,
                date_from=None,
                date_to=None,
                limit=limit,
            ),
            phrase,
            highlight=False,
        )


def require_a_word(conn: Connection, phrase: str) -> None:
    if not query_repo.has_positive_term(conn, phrase):
        raise AppError("invalid_query", "Include at least one word to look for", status_code=422)


def document_ref(row: dict[str, Any]) -> DocumentRef:
    recorded = row["document_date"]
    return DocumentRef(
        document_id=row["document_id"],
        version_id=row["version_id"],
        version_number=row["version_number"],
        file_name=row["file_name"],
        document_type=row["document_type"],
        document_date=(
            PartialDate(start=recorded, precision=row["document_date_precision"])
            if recorded is not None
            else None
        ),
    )


def passage_hits(
    conn: Connection, rows: list[dict[str, Any]], phrase: str, *, highlight: bool
) -> PassageResults:
    marked: dict[UUID, str] = {}
    marks: tuple[str, str] | None = None
    if highlight and rows:
        texts = {row["chunk_id"]: row["text"] for row in rows}
        ids = list(texts)
        found, marks = highlighting.marks_for(
            lambda start, stop: list(
                passage_search_repo.headlines(conn, ids, phrase, start=start, stop=stop).items()
            ),
            lambda pairs: [texts[chunk_id] for chunk_id, _ in pairs],
        )
        marked = dict(found)
    hits: list[PassageHit] = []
    for row in rows:
        ranges = (
            highlighting.highlights_of(row["text"], marked.get(row["chunk_id"]), marks[0], marks[1])
            if marks is not None
            else None
        ) or ()
        hits.append(
            PassageHit(
                chunk_id=row["chunk_id"],
                score=float(row["score"]),
                text=row["text"],
                highlights=ranges,
                matched_terms=highlighting.terms_of(row["text"], ranges),
                segment_id=row["segment_id"],
                segment_path=row["segment_path"],
                segment_ordinal=row["segment_ordinal"],
                start_offset=row["start_offset"],
                end_offset=row["end_offset"],
                document=document_ref(row),
            )
        )
    return PassageResults(items=hits, total=rows[0]["total_count"] if rows else 0)


def facts_of(conn: Connection, rows: list[dict[str, Any]], phrase: str) -> FactResults:
    if not rows:
        return FactResults(items=[], total=0)
    entries = {
        entry.fact.id: entry
        for entry in fact_service.entries_for_ids(conn, [row["fact_id"] for row in rows])
    }
    pairs = [(row["fact_id"], row["fact_type"]) for row in rows]
    found, marks = highlighting.marks_for(
        lambda start, stop: [
            fact_search_repo.field_headlines(conn, pairs, phrase, start=start, stop=stop)
        ],
        lambda maps: [raw for fields in maps[0].values() for raw, _ in fields.values()],
    )
    fields_of = found[0] if found else {}
    hits: list[FactHit] = []
    for row in rows:
        entry = entries.get(row["fact_id"])
        if entry is None:  # a fact is never deleted; this would be a record that vanished
            continue
        matches: list[FieldMatch] = []
        terms: dict[str, None] = {}
        kind = fact_search_repo.KIND_OF[row["fact_type"]]
        for field, _ in kind.fields:
            texts = fields_of.get(row["fact_id"], {}).get(field)
            if texts is None or marks is None:
                continue
            ranges = highlighting.highlights_of(texts[0], texts[1], marks[0], marks[1])
            if not ranges:
                continue
            matches.append(FieldMatch(field=field, text=texts[0], highlights=ranges))
            for term in highlighting.terms_of(texts[0], ranges):
                terms.setdefault(term, None)
        hits.append(
            FactHit(
                score=float(row["score"]),
                entry=entry,
                matched_fields=tuple(matches),
                matched_terms=tuple(terms),
                document=document_ref(row),
            )
        )
    return FactResults(items=hits, total=rows[0]["total_count"])
