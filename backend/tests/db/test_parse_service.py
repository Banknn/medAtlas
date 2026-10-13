"""Parsing a version through the real services: queue it, run the worker, read the result."""

from collections.abc import Mapping
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import assignment_service, parse_service, segment_service
from medatlas.document.service.parsers import MARKDOWN, PARSERS, PLAIN_TEXT
from medatlas.document.type.document import Document, MediaType
from medatlas.document.type.segment import ParsedSegment, Parser, SegmentLimitError
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.processing.service import run_service, worker_service
from medatlas.subject.service import subject_service
from tests.db.processing_helpers import (
    parse_handlers,
    queue_parse,
    runs_of,
    segment_paths,
    upload,
)
from tests.unit.parse_helpers import assert_faithful


def _registry(plain_text: Parser) -> dict[MediaType, Parser]:
    """The parsers as they are, except for the plain-text one."""
    return {"text/plain": plain_text, "text/markdown": MARKDOWN}


def _run_worker(
    db: Database, store: BlobStore, parsers: Mapping[MediaType, Parser] = PARSERS
) -> None:
    while worker_service.run_next(db, parse_handlers(store, parsers)):
        pass


def _parsed(db: Database, store: BlobStore, document: Document) -> UUID:
    run = queue_parse(db, document)
    _run_worker(db, store)
    assert run_service.get_run(db, run.id).status == "succeeded"
    return run.id


# --- asking for a parse -------------------------------------------------------------------------


def test_a_parse_is_queued_with_the_parser_for_the_media_type(
    db: Database, store: BlobStore
) -> None:
    text = queue_parse(db, upload(db, store, filename="note.txt"))
    markdown = queue_parse(db, upload(db, store, b"# Title", filename="note.md"))
    assert (text.stage, text.status, text.attempt) == ("parse", "queued", 1)
    assert (text.component_name, text.component_version) == ("plain_text", "1")
    assert (markdown.component_name, markdown.component_version) == ("markdown", "1")


def test_nothing_is_parsed_until_a_parse_is_asked_for(db: Database, store: BlobStore) -> None:
    document = upload(db, store)
    assert runs_of(db, document.latest_version.id) == []


def test_asking_again_while_it_is_queued_gives_the_same_run(db: Database, store: BlobStore) -> None:
    document = upload(db, store)
    first = parse_service.start_parse(db, document.id, document.latest_version.id)
    again = parse_service.start_parse(db, document.id, document.latest_version.id)
    assert first.created is True
    assert again.created is False
    assert again.run.id == first.run.id
    assert len(runs_of(db, document.latest_version.id)) == 1


def test_asking_for_a_parse_that_is_done_gives_that_run_and_queues_nothing(
    db: Database, store: BlobStore
) -> None:
    document = upload(db, store)
    done = _parsed(db, store, document)
    again = parse_service.start_parse(db, document.id, document.latest_version.id)
    assert (again.created, again.run.id, again.run.status) == (False, done, "succeeded")
    assert len(runs_of(db, document.latest_version.id)) == 1


def test_asking_after_a_failure_queues_a_fresh_parse(
    db: Database, store: BlobStore, storage_dir: Path
) -> None:
    document = upload(db, store)
    queue_parse(db, document)
    for stored in storage_dir.rglob("*"):
        if stored.is_file():
            stored.chmod(0o644)
            stored.write_bytes(b"tampered")
    _run_worker(db, store)
    assert [r.error_code for r in runs_of(db, document.latest_version.id)] == ["source_unavailable"]

    again = parse_service.start_parse(db, document.id, document.latest_version.id)
    assert again.created is True
    assert again.run.attempt == 1  # a new request is a new task, not a retry of the failed one


def test_a_version_that_does_not_exist_cannot_be_parsed(db: Database, store: BlobStore) -> None:
    document = upload(db, store)
    other = upload(db, store, b"another document")
    with pytest.raises(AppError) as unknown_document:
        parse_service.start_parse(db, uuid4(), document.latest_version.id)
    assert unknown_document.value.code == "document_not_found"
    with pytest.raises(AppError) as unknown_version:
        parse_service.start_parse(db, document.id, uuid4())
    assert unknown_version.value.code == "document_version_not_found"
    with pytest.raises(AppError) as wrong_document:  # a real version, but of another document
        parse_service.start_parse(db, document.id, other.latest_version.id)
    assert wrong_document.value.code == "document_version_not_found"


# --- doing the parse ----------------------------------------------------------------------------


def test_the_worker_stores_the_segments_of_a_plain_text_document(
    db: Database, store: BlobStore
) -> None:
    document = upload(db, store, b"First.\n\nSecond.\nStill second.")
    _parsed(db, store, document)
    page = segment_service.list_segments(
        db, document.id, document.latest_version.id, parse_run_id=None, limit=50, cursor=None
    )
    assert [(s.kind, s.path, s.text, s.parent_id) for s in page.items] == [
        ("paragraph", "p1", "First.", None),
        ("paragraph", "p2", "Second.\nStill second.", None),
    ]


def test_the_worker_stores_a_markdown_documents_sections_with_their_parents(
    db: Database, store: BlobStore
) -> None:
    source = b"# Visit\n\nBody.\n\n## Plan\n\nReview."
    document = upload(db, store, source, filename="note.md")
    run_id = _parsed(db, store, document)
    page = segment_service.list_segments(
        db, document.id, document.latest_version.id, parse_run_id=None, limit=50, cursor=None
    )
    by_path = {s.path: s for s in page.items}
    assert list(by_path) == ["s1", "s1/p1", "s1/s1", "s1/s1/p1"]
    assert by_path["s1"].parent_id is None
    assert by_path["s1/p1"].parent_id == by_path["s1"].id
    assert by_path["s1/s1"].parent_id == by_path["s1"].id
    assert by_path["s1/s1/p1"].parent_id == by_path["s1/s1"].id
    assert all(s.parse_run_id == run_id for s in page.items)
    assert all(s.document_version_id == document.latest_version.id for s in page.items)
    assert page.run.component_name == "markdown"


def test_what_is_stored_is_exactly_what_the_parser_produces_for_the_stored_bytes(
    db: Database, store: BlobStore
) -> None:
    source = b"# A\n\ntext\n\n```\n# code\n```\n\n## B\n\nmore"
    document = upload(db, store, source, filename="note.md")
    _parsed(db, store, document)
    page = segment_service.list_segments(
        db, document.id, document.latest_version.id, parse_run_id=None, limit=50, cursor=None
    )
    expected = MARKDOWN.parse(source)
    assert_faithful(source, expected)
    assert [(s.kind, s.ordinal, s.path, s.text) for s in page.items] == [
        (s.kind, s.ordinal, s.path, s.text) for s in expected
    ]


def test_a_document_with_no_text_parses_to_no_segments(db: Database, store: BlobStore) -> None:
    document = upload(db, store, b"   \n\n  \n")
    run_id = _parsed(db, store, document)
    assert segment_paths(db, run_id) == []


# --- when a parse cannot be done ----------------------------------------------------------------


def test_a_stored_file_that_no_longer_matches_its_hash_fails_the_run_for_good(
    db: Database, store: BlobStore, storage_dir: Path
) -> None:
    document = upload(db, store)
    run = queue_parse(db, document)
    stored = next(p for p in storage_dir.rglob("*") if p.is_file())
    stored.chmod(0o644)
    stored.write_bytes(b"tampered")

    _run_worker(db, store)

    runs = runs_of(db, document.latest_version.id)
    assert [(r.id, r.status, r.error_code) for r in runs] == [
        (run.id, "failed", "source_unavailable")
    ]
    assert segment_paths(db, run.id) == []


def test_a_missing_stored_file_fails_the_run_for_good(
    db: Database, store: BlobStore, storage_dir: Path
) -> None:
    document = upload(db, store)
    queue_parse(db, document)
    for stored in storage_dir.rglob("*"):
        if stored.is_file():
            stored.unlink()
    _run_worker(db, store)
    assert [r.error_code for r in runs_of(db, document.latest_version.id)] == ["source_unavailable"]


def test_a_run_for_a_parser_version_the_code_no_longer_has_fails_instead_of_using_another(
    db: Database, store: BlobStore
) -> None:
    document = upload(db, store)
    queue_parse(db, document)  # queued for plain_text 1
    newer = Parser(name="plain_text", version="2", parse=PLAIN_TEXT.parse)
    _run_worker(db, store, parsers=_registry(newer))

    runs = runs_of(db, document.latest_version.id)
    assert [(r.status, r.error_code) for r in runs] == [("failed", "component_unavailable")]
    assert runs[0].component_version == "1"  # the record still says what was asked for


def test_a_parse_that_would_be_too_large_fails_for_good(db: Database, store: BlobStore) -> None:
    def too_many(_: bytes) -> list[ParsedSegment]:
        raise SegmentLimitError

    document = upload(db, store)
    limited = Parser(name="plain_text", version="1", parse=too_many)
    run = queue_parse(db, document, _registry(limited))
    _run_worker(db, store, parsers=_registry(limited))
    assert [(r.id, r.status, r.error_code) for r in runs_of(db, document.latest_version.id)] == [
        (run.id, "failed", "limit_exceeded")
    ]


# --- parsing again with a newer parser ----------------------------------------------------------


def _newer_plain_text() -> Parser:
    """A stand-in for a future parser version that splits on every line."""

    def parse(data: bytes) -> list[ParsedSegment]:
        lines = [line for line in data.decode().splitlines() if line.strip()]
        return [
            ParsedSegment("paragraph", n, f"p{n}", None, line) for n, line in enumerate(lines, 1)
        ]

    return Parser(name="plain_text", version="2", parse=parse)


def test_a_newer_parser_adds_a_second_set_of_segments_and_keeps_the_first(
    db: Database, store: BlobStore
) -> None:
    document = upload(db, store, b"Line one\nline two\n\nLine three")
    first = _parsed(db, store, document)
    newer = _registry(_newer_plain_text())

    second_run = queue_parse(db, document, newer)
    assert second_run.id != first
    _run_worker(db, store, parsers=newer)

    assert segment_paths(db, first) == ["p1", "p2"]  # the old parse is untouched
    assert segment_paths(db, second_run.id) == ["p1", "p2", "p3"]
    version = document.latest_version.id
    assert [r.component_version for r in runs_of(db, version)] == ["1", "2"]


def test_the_current_parse_is_the_latest_success_and_an_older_one_can_be_asked_for(
    db: Database, store: BlobStore
) -> None:
    document = upload(db, store, b"Line one\nline two\n\nLine three")
    first = _parsed(db, store, document)
    newer = _registry(_newer_plain_text())
    second = queue_parse(db, document, newer).id
    _run_worker(db, store, parsers=newer)

    ids = (db, document.id, document.latest_version.id)
    current = segment_service.list_segments(*ids, parse_run_id=None, limit=50, cursor=None)
    older = segment_service.list_segments(*ids, parse_run_id=first, limit=50, cursor=None)
    assert current.run.id == second
    assert [s.path for s in current.items] == ["p1", "p2", "p3"]
    assert older.run.id == first
    assert [s.path for s in older.items] == ["p1", "p2"]


def test_a_failed_newer_parse_does_not_replace_the_current_one(
    db: Database, store: BlobStore
) -> None:
    document = upload(db, store)
    first = _parsed(db, store, document)

    def broken(_: bytes) -> list[ParsedSegment]:
        raise SegmentLimitError

    newer = _registry(Parser("plain_text", "2", broken))
    queue_parse(db, document, newer)
    _run_worker(db, store, parsers=newer)

    page = segment_service.list_segments(
        db, document.id, document.latest_version.id, parse_run_id=None, limit=50, cursor=None
    )
    assert page.run.id == first


# --- parsing does not depend on, or block, the subject ------------------------------------------


def test_an_unassigned_document_can_be_parsed(db: Database, store: BlobStore) -> None:
    document = upload(db, store)
    assert document.subject_state == "unassigned"  # ADR-0005: parsing is subject-independent
    run_id = _parsed(db, store, document)
    assert segment_paths(db, run_id) == ["p1", "p2"]


def test_a_parsed_document_can_still_be_assigned_and_reassigned(
    db: Database, store: BlobStore
) -> None:
    """Parse output is subject-independent, so it does not block reassignment (DATA-MODEL 3.2a)."""
    first = subject_service.create_subject(db, display_label="SYN-A")
    second = subject_service.create_subject(db, display_label="SYN-B")
    document = upload(db, store)
    _parsed(db, store, document)

    actor = get_actor()
    assignment_service.create_assignment(
        db, actor, document.id, action="assign", subject_id=first.id, reason=None
    )
    reassigned = assignment_service.create_assignment(
        db, actor, document.id, action="reassign", subject_id=second.id, reason="Wrong subject"
    )
    assert reassigned.subject_id == second.id


# --- reading segments ---------------------------------------------------------------------------


def test_segments_are_paged_in_reading_order(db: Database, store: BlobStore) -> None:
    document = upload(db, store, "\n\n".join(f"Paragraph {n}." for n in range(1, 8)).encode())
    _parsed(db, store, document)
    ids = (db, document.id, document.latest_version.id)

    seen: list[str] = []
    cursor = None
    pages = 0
    while True:
        page = segment_service.list_segments(*ids, parse_run_id=None, limit=3, cursor=cursor)
        seen.extend(s.path for s in page.items)
        pages += 1
        cursor = page.next_cursor
        if cursor is None:
            break
    assert seen == [f"p{n}" for n in range(1, 8)]
    assert pages == 3


def test_a_page_that_ends_exactly_at_the_last_segment_has_no_next_page(
    db: Database, store: BlobStore
) -> None:
    document = upload(db, store, b"One.\n\nTwo.\n\nThree.")
    _parsed(db, store, document)
    page = segment_service.list_segments(
        db, document.id, document.latest_version.id, parse_run_id=None, limit=3, cursor=None
    )
    assert len(page.items) == 3
    assert page.next_cursor is None


@pytest.mark.parametrize("cursor", ["abc", "-1", "1.5", "", "٣"])
def test_a_malformed_cursor_is_refused(db: Database, store: BlobStore, cursor: str) -> None:
    document = upload(db, store)
    _parsed(db, store, document)
    with pytest.raises(AppError) as refused:
        segment_service.list_segments(
            db, document.id, document.latest_version.id, parse_run_id=None, limit=3, cursor=cursor
        )
    assert refused.value.code == "invalid_cursor"


def test_a_version_with_no_successful_parse_has_no_segments_to_read(
    db: Database, store: BlobStore
) -> None:
    document = upload(db, store)
    ids = (db, document.id, document.latest_version.id)
    with pytest.raises(AppError) as never_parsed:
        segment_service.list_segments(*ids, parse_run_id=None, limit=5, cursor=None)
    assert never_parsed.value.code == "parse_not_found"

    queued = queue_parse(db, document)  # queued is not parsed yet
    with pytest.raises(AppError) as not_done:
        segment_service.list_segments(*ids, parse_run_id=queued.id, limit=5, cursor=None)
    assert not_done.value.code == "parse_not_found"


def test_a_run_of_another_version_or_that_does_not_exist_is_not_a_parse_of_this_one(
    db: Database, store: BlobStore
) -> None:
    mine = upload(db, store, b"mine")
    theirs = upload(db, store, b"theirs")
    _parsed(db, store, mine)
    their_run = _parsed(db, store, theirs)
    ids = (db, mine.id, mine.latest_version.id)
    for run_id in (their_run, uuid4()):
        with pytest.raises(AppError) as refused:
            segment_service.list_segments(*ids, parse_run_id=run_id, limit=5, cursor=None)
        assert refused.value.code == "parse_not_found"


def test_segments_of_a_version_that_does_not_exist_or_is_not_the_documents(
    db: Database, store: BlobStore
) -> None:
    document = upload(db, store)
    other = upload(db, store, b"other")
    for document_id, version_id in (
        (document.id, uuid4()),
        (uuid4(), document.latest_version.id),
        (document.id, other.latest_version.id),
    ):
        with pytest.raises(AppError) as refused:
            segment_service.list_segments(
                db, document_id, version_id, parse_run_id=None, limit=5, cursor=None
            )
        assert refused.value.code == "document_version_not_found"
