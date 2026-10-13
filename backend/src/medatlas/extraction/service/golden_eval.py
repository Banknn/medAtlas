"""Scoring extraction against a golden file (docs/EVALUATION.md, docs/EXTRACTION.md).

It runs `run_pipeline`, the function the stage runs, over each invented note and compares what
survives validation with the golden answer key. So what is measured is what runs, with one
difference: nothing is stored. The key is read here and nowhere in the pipeline.

What the numbers mean depends on the provider. With the replay provider the "model" is a file of
hand-authored answers, so the scores describe the deterministic layers (parsing, validation,
evidence checking, scoring) given those answers; they say nothing about how well a real model
reads notes. Run it with a real provider to measure that.
"""

import uuid
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from pydantic import ValidationError

from medatlas.ai.service import structured_output
from medatlas.ai.type.provider import Provider
from medatlas.document.service.parsers import PARSERS
from medatlas.document.type.segment import ParsedSegment, Segment
from medatlas.extraction.service.pipeline import UnusableReplyError, run_pipeline
from medatlas.extraction.service.quote_locator import Located, locate_quote
from medatlas.extraction.service.selector import ExtractionLimitError
from medatlas.extraction.type.golden import (
    ATTRIBUTES,
    DocumentScore,
    ExpectedCondition,
    GoldenDocument,
    GoldenFile,
    GoldenFileError,
    GoldenReport,
)
from medatlas.fact.service.proposal_key import normalise
from medatlas.fact.type.fact import ConditionToRecord
from medatlas.platform.db import Database

# backend/fixtures, found relative to this file (independent of the working directory).
FIXTURES_DIR = Path(__file__).resolve().parents[4] / "fixtures"
GOLDEN_FILE = FIXTURES_DIR / "evaluation" / "extraction-golden-v1.json"
RECORDINGS_FILE = FIXTURES_DIR / "ai" / "extraction-golden-recordings.json"

# Evaluation notes belong to no stored subject; any fixed value does for the proposal keys.
_EVAL_SUBJECT = uuid.UUID(int=0)
_IDS = uuid.UUID("3c1f0f8e-6a52-4a39-9b0e-0f1d2a7a6c11")


def read_golden_file(path: Path) -> GoldenFile:
    try:
        golden = GoldenFile.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, ValidationError) as error:
        # The message is dropped on purpose: it could quote the file.
        raise GoldenFileError(f"cannot read golden file {path.name}") from error
    keys = [document.key for document in golden.documents]
    if len(set(keys)) != len(keys):
        raise GoldenFileError("two documents have the same key")
    for document in golden.documents:
        _locate_expected(document, _segments_of(document))  # raises if the key is unsound
    return golden


def _segments_of(document: GoldenDocument) -> list[Segment]:
    """Parse a note with the real parser and give its segments stable ids."""
    parsed: list[ParsedSegment] = PARSERS[document.media_type].parse(document.text.encode("utf-8"))
    ids = {p.ordinal: uuid.uuid5(_IDS, f"{document.key}/{p.path}") for p in parsed}
    version_id = uuid.uuid5(_IDS, document.key)
    return [
        Segment(
            id=ids[p.ordinal],
            document_version_id=version_id,
            parse_run_id=version_id,
            kind=p.kind,
            ordinal=p.ordinal,
            path=p.path,
            parent_id=ids[p.parent_ordinal] if p.parent_ordinal is not None else None,
            text=p.text,
        )
        for p in parsed
    ]


def _locate_expected(
    document: GoldenDocument, segments: list[Segment]
) -> list[tuple[ExpectedCondition, Segment, Located]]:
    """Where each expected quote lies. Each must occur exactly once in the whole note."""
    located: list[tuple[ExpectedCondition, Segment, Located]] = []
    for expected in document.expected:
        verdicts = [(segment, locate_quote(expected.quote, segment.text)) for segment in segments]
        found = [(segment, v) for segment, v in verdicts if isinstance(v, Located)]
        if len(found) != 1 or any(v == "ambiguous" for _, v in verdicts):
            raise GoldenFileError(f"in {document.key}: an expected quote is not found exactly once")
        if normalise(expected.condition) not in normalise(expected.quote):
            raise GoldenFileError(f"in {document.key}: an expected condition is not in its quote")
        located.append((expected, *found[0]))
    return located


def _overlaps(a: Located, start: int, end: int) -> bool:
    return a.start < end and start < a.end


def _match(
    accepted: tuple[ConditionToRecord, ...],
    expected: list[tuple[ExpectedCondition, Segment, Located]],
) -> list[tuple[ConditionToRecord, ExpectedCondition]]:
    """Pair each accepted condition with at most one expected one: same place, same condition."""
    pairs: list[tuple[ConditionToRecord, ExpectedCondition]] = []
    taken: set[int] = set()
    for found in accepted:
        for index, (want, segment, where) in enumerate(expected):
            if (
                index not in taken
                and found.span.segment_id == segment.id
                and _overlaps(where, found.span.start_offset, found.span.end_offset)
                and normalise(found.condition_text) == normalise(want.condition)
            ):
                taken.add(index)
                pairs.append((found, want))
                break
    return pairs


def score_document(
    db: Database,
    provider: Provider,
    document: GoldenDocument,
    *,
    max_attempts: int = structured_output.DEFAULT_MAX_ATTEMPTS,
) -> DocumentScore:
    segments = _segments_of(document)
    expected = _locate_expected(document, segments)
    try:
        result = run_pipeline(
            db,
            provider,
            subject_id=_EVAL_SUBJECT,
            segments=segments,
            run_id=None,
            max_attempts=max_attempts,
        )
    except UnusableReplyError as failure:
        return _unusable(document, len(expected), failure.outcome)
    except ExtractionLimitError:
        return _unusable(document, len(expected), "limit_exceeded")

    pairs = _match(result.conditions, expected)
    correct: Counter[str] = Counter()
    all_correct = 0
    for found, want in pairs:
        hits = [getattr(found, name) == getattr(want, name) for name in ATTRIBUTES]
        correct.update(name for name, hit in zip(ATTRIBUTES, hits, strict=True) if hit)
        all_correct += all(hits)
    forbidden = {normalise(text) for text in document.forbidden}
    return DocumentScore(
        key=document.key,
        usable=True,
        failure=None,
        retried=any(invocation.attempt > 1 for invocation in result.invocations),
        expected=len(expected),
        proposals=result.proposals,
        accepted=len(result.conditions),
        matched=len(pairs),
        attribute_correct=dict(correct),
        all_attributes_correct=all_correct,
        rejection_counts=result.rejection_counts,
        forbidden_accepted=sum(normalise(c.condition_text) in forbidden for c in result.conditions),
    )


def _unusable(document: GoldenDocument, expected: int, outcome: str) -> DocumentScore:
    return DocumentScore(
        key=document.key,
        usable=False,
        failure=outcome,
        retried=False,
        expected=expected,
        proposals=0,
        accepted=0,
        matched=0,
        attribute_correct={},
        all_attributes_correct=0,
        rejection_counts={},
        forbidden_accepted=0,
    )


def evaluate(
    db: Database,
    provider: Provider,
    golden: GoldenFile,
    *,
    max_attempts: int = structured_output.DEFAULT_MAX_ATTEMPTS,
) -> GoldenReport:
    """Score every note of the golden file, in key order, and return the totals."""
    scores = tuple(
        score_document(db, provider, document, max_attempts=max_attempts)
        for document in sorted(golden.documents, key=lambda d: d.key)
    )
    return GoldenReport(
        name=golden.name, version=golden.version, provider=provider.name, documents=scores
    )


def _fraction(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def _counts(counts: Mapping[str, int]) -> str:
    return " ".join(f"{reason}={count}" for reason, count in sorted(counts.items())) or "none"


def format_report(report: GoldenReport) -> list[str]:
    """The report as lines of text: counts, rates, and reason codes, never a note's words."""
    attributes = "  ".join(f"{a} {_fraction(report.attribute_accuracy(a))}" for a in ATTRIBUTES)
    lines = [
        f"golden set: {report.name} v{report.version} ({len(report.documents)} notes)",
        f"provider: {report.provider}",
        f"notes with no usable reply: {report.unusable}   "
        f"notes that needed a retry: {report.retried}",
        f"conditions: expected {report.expected}, accepted {report.accepted}, "
        f"matched {report.matched}",
        f"precision {_fraction(report.precision)}  recall {_fraction(report.recall)}  "
        f"f1 {_fraction(report.f1)}",
        f"assertion accuracy (all four attributes right, of those found): "
        f"{_fraction(report.assertion_accuracy)}",
        f"  by attribute: {attributes}",
        f"proposals: {report.proposals}  quote-found rate {_fraction(report.quote_found_rate)}  "
        f"fabricated-citation rate {_fraction(report.fabricated_citation_rate)}",
        f"rejected: {_counts(report.rejection_totals)}",
        f"forbidden conditions that became facts: {report.forbidden_accepted}",
    ]
    for d in report.documents:
        state = "ok" if d.usable else f"NO USABLE REPLY ({d.failure})"
        lines.append(
            f"  {d.key}: {state}; expected {d.expected}, accepted {d.accepted}, "
            f"matched {d.matched}; rejected: {_counts(d.rejection_counts)}"
        )
    return lines
