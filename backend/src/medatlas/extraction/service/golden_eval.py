"""Scoring extraction against a golden file (docs/EVALUATION.md, docs/EXTRACTION.md).

It runs `run_pipeline`, the function the stage runs, over each invented note and compares what
survives validation with the golden answer key. So what is measured is what runs, with one
difference: nothing is stored. The key is read here and nowhere in the pipeline.

What the numbers mean depends on the provider. With the replay provider the "model" is a file of
hand-authored answers, so the scores describe the deterministic layers (parsing, validation,
evidence checking, time resolution, scoring) given those answers; they say nothing about how well
a real model reads notes. Run it with a real provider to measure that.

The answer key is checked when it is read: each expected quote must be found exactly once, each
text it states must be in its own quote, and each expected time must be what the deterministic
resolver returns for its words and the note's recorded date. A key cannot disagree with the code it
scores a model against.
"""

import re
import uuid
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from medatlas.ai.service import structured_output
from medatlas.ai.type.provider import Provider
from medatlas.document.service.parsers import PARSERS
from medatlas.document.type.segment import ParsedSegment, Segment
from medatlas.extraction.service.pipeline import UnusableReplyError, run_pipeline
from medatlas.extraction.service.quote_locator import Located, locate_quote
from medatlas.extraction.service.selector import ExtractionLimitError
from medatlas.extraction.service.temporal_resolver import resolve
from medatlas.extraction.service.validation import in_quote, token_in_quote
from medatlas.extraction.type.golden import (
    ATTRIBUTES,
    KINDS,
    MEDICATION_FIELDS,
    OBSERVATION_FIELDS,
    DocumentScore,
    ExpectedCondition,
    ExpectedEvent,
    ExpectedMedication,
    ExpectedObservation,
    ExpectedProcedure,
    ExpectedTime,
    GoldenDocument,
    GoldenFile,
    GoldenFileError,
    GoldenReport,
    KeyedItem,
    Kind,
    KindScore,
    KindTotals,
)
from medatlas.extraction.type.temporal import Anchor
from medatlas.fact.service.proposal_key import normalise
from medatlas.fact.type.fact import (
    ConditionToRecord,
    EventToRecord,
    MedicationToRecord,
    ObservationToRecord,
    ProcedureToRecord,
    TemporalToRecord,
)
from medatlas.platform.db import Database

# backend/fixtures, found relative to this file (independent of the working directory).
FIXTURES_DIR = Path(__file__).resolve().parents[4] / "fixtures"
GOLDEN_FILE = FIXTURES_DIR / "evaluation" / "extraction-golden-v3.json"
RECORDINGS_FILE = FIXTURES_DIR / "ai" / "extraction-golden-recordings-v3.json"

# Evaluation notes belong to no stored subject; any fixed value does for the proposal keys.
_EVAL_SUBJECT = uuid.UUID(int=0)
_IDS = uuid.UUID("3c1f0f8e-6a52-4a39-9b0e-0f1d2a7a6c11")

_DATE_FORMATS = {"year": re.compile(r"[0-9]{4}"), "month": re.compile(r"[0-9]{4}-[0-9]{2}")}
_ISO_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


@dataclass(frozen=True)
class _Want[
    Item: (
        ExpectedCondition,
        ExpectedObservation,
        ExpectedMedication,
        ExpectedProcedure,
        ExpectedEvent,
    )
]:
    """One expected item and where in the note its quote is."""

    item: Item
    segment: Segment
    where: Located


@dataclass(frozen=True)
class _Key:
    conditions: list[_Want[ExpectedCondition]]
    observations: list[_Want[ExpectedObservation]]
    medications: list[_Want[ExpectedMedication]]
    procedures: list[_Want[ExpectedProcedure]]
    events: list[_Want[ExpectedEvent]]


def _anchor_of(document: GoldenDocument) -> Anchor | None:
    """The note's recorded document date as the resolver takes it. Raises ValueError if unsound."""
    recorded = document.document_date
    if recorded is None:
        return None
    precision = recorded.precision
    if precision == "day":
        valid = _ISO_DAY.fullmatch(recorded.value)
        text = recorded.value
    else:
        valid = _DATE_FORMATS[precision].fullmatch(recorded.value)
        text = recorded.value + ("-01-01" if precision == "year" else "-01")
    if not valid:
        raise ValueError("the document date does not fit its precision")
    return Anchor(start=date.fromisoformat(text), precision=precision)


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
        _read_key(document, _segments_of(document))  # raises if the key is unsound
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


def _locate[
    Item: (
        ExpectedCondition,
        ExpectedObservation,
        ExpectedMedication,
        ExpectedProcedure,
        ExpectedEvent,
    )
](item: Item, segments: Sequence[Segment], key: str) -> _Want[Item]:
    """Where an expected quote is: exactly once in its segment, or once in the whole note."""
    named = [s for s in segments if s.path == item.segment] if item.segment else list(segments)
    if item.segment and not named:
        raise GoldenFileError(f"in {key}: an expected item names a segment that does not exist")
    verdicts = [(segment, locate_quote(item.quote, segment.text)) for segment in named]
    found = [(segment, v) for segment, v in verdicts if isinstance(v, Located)]
    if len(found) != 1 or any(v == "ambiguous" for _, v in verdicts):
        raise GoldenFileError(f"in {key}: an expected quote is not found exactly once")
    segment, located = found[0]
    return _Want(item, segment, located)


def _check(condition: bool, key: str, what: str) -> None:
    if not condition:
        raise GoldenFileError(f"in {key}: {what}")


def _text_ok(value: str | None, quote: str, *, token: bool = False) -> bool:
    if value is None:
        return True
    return token_in_quote(value, quote) if token else in_quote(value, quote)


def _check_time(time: ExpectedTime, document: GoldenDocument, anchor: Anchor | None) -> None:
    key = document.key
    if time.basis == "not_stated":
        _check(
            (time.expression, time.start, time.end, time.precision) == (None, None, None, None),
            key,
            "a time that is not stated has no words and no dates",
        )
        return
    _check(time.expression is not None, key, "an expected time needs its words")
    assert time.expression is not None  # noqa: S101  (checked on the line above)
    _check(
        in_quote(time.expression, document.text),
        key,
        "an expected time's words are not in the note",
    )
    got = resolve(time.expression, anchor)
    _check(
        (got.basis, got.start, got.end, got.precision)
        == (time.basis, time.start, time.end, time.precision),
        key,
        "an expected time is not what the resolver returns for its words",
    )


def _read_key(document: GoldenDocument, segments: list[Segment]) -> _Key:
    """Locate every expected item and check it is sound. Raises `GoldenFileError`."""
    key = document.key
    try:
        anchor = _anchor_of(document)
    except ValueError as error:
        raise GoldenFileError(f"in {key}: the document date does not fit its precision") from error

    conditions = [_locate(item, segments, key) for item in document.expected]
    for want in conditions:
        _check(
            normalise(want.item.condition) in normalise(want.item.quote),
            key,
            "an expected condition is not in its quote",
        )
    observations = [_locate(item, segments, key) for item in document.expected_observations]
    for obs in observations:
        o, quote = obs.item, obs.item.quote
        _check(in_quote(o.name, quote), key, "an expected name is not in its quote")
        _check(token_in_quote(o.value, quote), key, "an expected value is not in its quote")
        _check(_text_ok(o.unit, quote, token=True), key, "an expected unit is not in its quote")
        _check(_text_ok(o.reference_range, quote), key, "an expected range is not in its quote")
        _check(_text_ok(o.flag, quote, token=True), key, "an expected flag is not in its quote")
        _check_time(o.time, document, anchor)
    medications = [_locate(item, segments, key) for item in document.expected_medications]
    for med in medications:
        m, quote = med.item, med.item.quote
        _check(in_quote(m.substance, quote), key, "an expected substance is not in its quote")
        _check(_text_ok(m.dose, quote, token=True), key, "an expected dose is not in its quote")
        _check(_text_ok(m.route, quote), key, "an expected route is not in its quote")
        _check(_text_ok(m.frequency, quote), key, "an expected frequency is not in its quote")
        _check_time(m.time, document, anchor)
    procedures = [_locate(item, segments, key) for item in document.expected_procedures]
    for proc in procedures:
        _check(
            in_quote(proc.item.procedure, proc.item.quote),
            key,
            "an expected procedure is not in its quote",
        )
        _check_time(proc.item.time, document, anchor)
    events = [_locate(item, segments, key) for item in document.expected_events]
    for event in events:
        _check(
            in_quote(event.item.event, event.item.quote),
            key,
            "an expected event is not in its quote",
        )
        _check_time(event.item.time, document, anchor)
    return _Key(conditions, observations, medications, procedures, events)


def keyed_items(document: GoldenDocument) -> list[KeyedItem]:
    """Every statement the key of a note lists, with the words that name it and where its quote is.

    The key is read as the evaluation reads it (the real parser, the quote found exactly once), so
    an unsound key raises `GoldenFileError`. Only the kinds the note annotates have items.
    """
    key = _read_key(document, _segments_of(document))
    items: list[KeyedItem] = []

    def add(kind: Kind, wants: Sequence[_Want[Any]], words: Callable[[Any], str]) -> None:
        for want in wants:
            items.append(
                KeyedItem(
                    kind=kind,
                    words=words(want.item),
                    segment_path=want.segment.path,
                    start=want.where.start,
                    end=want.where.end,
                )
            )

    add("conditions", key.conditions, lambda item: item.condition)
    add("observations", key.observations, lambda item: item.name)
    add("medications", key.medications, lambda item: item.substance)
    add("procedures", key.procedures, lambda item: item.procedure)
    add("events", key.events, lambda item: item.event)
    return items


# --- matching and scoring -----------------------------------------------------------------------


def _overlaps(a: Located, start: int, end: int) -> bool:
    return a.start < end and start < a.end


def _pair[
    F: (
        ConditionToRecord,
        ObservationToRecord,
        MedicationToRecord,
        ProcedureToRecord,
        EventToRecord,
    )
](
    accepted: Sequence[F],
    wants: Sequence[_Want[Any]],
    same: Callable[[F, Any], bool],
) -> list[tuple[F, Any]]:
    """Pair each accepted fact with at most one expected one: same place, same subject matter."""
    pairs: list[tuple[F, Any]] = []
    taken: set[int] = set()
    for found in accepted:
        for index, want in enumerate(wants):
            if (
                index not in taken
                and found.span.segment_id == want.segment.id
                and _overlaps(want.where, found.span.start_offset, found.span.end_offset)
                and same(found, want.item)
            ):
                taken.add(index)
                pairs.append((found, want.item))
                break
    return pairs


def _same_text(found: str | None, wanted: str | None) -> bool:
    if found is None or wanted is None:
        return found is None and wanted is None
    return normalise(found) == normalise(wanted)


def _same_time(found: TemporalToRecord, wanted: ExpectedTime) -> bool:
    if (found.basis, found.start, found.end, found.precision) != (
        wanted.basis,
        wanted.start,
        wanted.end,
        wanted.precision,
    ):
        return False
    return _same_text(found.phrase, wanted.expression)


def _score_kind[
    F: (
        ConditionToRecord,
        ObservationToRecord,
        MedicationToRecord,
        ProcedureToRecord,
        EventToRecord,
    )
](
    accepted: Sequence[F],
    wants: Sequence[_Want[Any]],
    same: Callable[[F, Any], bool],
    content: Mapping[str, Callable[[Any, Any], bool]],
    time: Callable[[Any, Any], bool] | None,
    forbidden_accepted: int,
) -> KindScore:
    pairs = _pair(accepted, wants, same)
    correct: Counter[str] = Counter()
    assertion = content_all = time_ok = 0
    for found, want in pairs:
        attributes = [getattr(found, name) == getattr(want, name) for name in ATTRIBUTES]
        correct.update(n for n, hit in zip(ATTRIBUTES, attributes, strict=True) if hit)
        assertion += all(attributes)
        hits = {name: check(found, want) for name, check in content.items()}
        correct.update(name for name, hit in hits.items() if hit)
        content_all += all(hits.values())
        if time is not None:
            right = time(found, want)
            correct.update(["time"] if right else [])
            time_ok += right
    return KindScore(
        expected=len(wants),
        accepted=len(accepted),
        matched=len(pairs),
        field_correct=dict(correct),
        assertion_correct=assertion,
        content_correct=content_all,
        time_correct=time_ok,
        forbidden_accepted=forbidden_accepted,
    )


def _observation_content() -> dict[str, Callable[[Any, Any], bool]]:
    return {
        "value": lambda f, w: _same_text(f.value_text, w.value),
        "unit": lambda f, w: _same_text(f.unit, w.unit),
        "reference_range": lambda f, w: _same_text(f.reference_range, w.reference_range),
        "flag": lambda f, w: _same_text(f.flag, w.flag),
    }


def _medication_content() -> dict[str, Callable[[Any, Any], bool]]:
    return {
        "dose": lambda f, w: _same_text(f.dose, w.dose),
        "route": lambda f, w: _same_text(f.route, w.route),
        "frequency": lambda f, w: _same_text(f.frequency, w.frequency),
        "status": lambda f, w: f.status == w.status,
    }


def score_document(
    db: Database,
    provider: Provider,
    document: GoldenDocument,
    *,
    max_attempts: int = structured_output.DEFAULT_MAX_ATTEMPTS,
) -> DocumentScore:
    segments = _segments_of(document)
    key = _read_key(document, segments)
    annotated = set(document.annotated)
    try:
        result = run_pipeline(
            db,
            provider,
            subject_id=_EVAL_SUBJECT,
            segments=segments,
            run_id=None,
            anchor=_anchor_of(document),
            max_attempts=max_attempts,
        )
    except UnusableReplyError as failure:
        return _unusable(document, key, failure.outcome)
    except ExtractionLimitError:
        return _unusable(document, key, "limit_exceeded")

    forbidden_conditions = {normalise(text) for text in document.forbidden}
    forbidden_medicines = {normalise(text) for text in document.forbidden_medications}
    forbidden_procedures = {normalise(text) for text in document.forbidden_procedures}
    forbidden_events = {normalise(text) for text in document.forbidden_events}
    conditions = observations = medications = procedures = events = KindScore()
    if "conditions" in annotated:
        conditions = _score_kind(
            result.conditions,
            key.conditions,
            lambda f, w: normalise(f.condition_text) == normalise(w.condition),
            {},
            None,
            forbidden_accepted=sum(
                normalise(c.condition_text) in forbidden_conditions for c in result.conditions
            ),
        )
        # A condition is matched by its text, so every matched condition has its content right.
        conditions = KindScore(
            **{**conditions.__dict__, "content_correct": conditions.matched},
        )
    if "observations" in annotated:
        observations = _score_kind(
            result.observations,
            key.observations,
            lambda f, w: normalise(f.name) == normalise(w.name),
            _observation_content(),
            lambda f, w: _same_time(f.temporal, w.time),
            forbidden_accepted=0,
        )
    if "medications" in annotated:
        medications = _score_kind(
            result.medications,
            key.medications,
            lambda f, w: normalise(f.substance) == normalise(w.substance),
            _medication_content(),
            lambda f, w: _same_time(f.temporal, w.time),
            forbidden_accepted=sum(
                normalise(m.substance) in forbidden_medicines for m in result.medications
            ),
        )
    if "procedures" in annotated:
        procedures = _score_kind(
            result.procedures,
            key.procedures,
            lambda f, w: normalise(f.procedure_text) == normalise(w.procedure),
            {},
            lambda f, w: _same_time(f.temporal, w.time),
            forbidden_accepted=sum(
                normalise(p.procedure_text) in forbidden_procedures for p in result.procedures
            ),
        )
        # A procedure is matched by its text, so every matched procedure has its content right.
        procedures = KindScore(**{**procedures.__dict__, "content_correct": procedures.matched})
    if "events" in annotated:
        events = _score_kind(
            result.events,
            key.events,
            lambda f, w: normalise(f.event_text) == normalise(w.event),
            {},
            lambda f, w: _same_time(f.temporal, w.time),
            forbidden_accepted=sum(
                normalise(e.event_text) in forbidden_events for e in result.events
            ),
        )
        events = KindScore(**{**events.__dict__, "content_correct": events.matched})
    return DocumentScore(
        key=document.key,
        usable=True,
        failure=None,
        retried=any(invocation.attempt > 1 for invocation in result.invocations),
        proposals=result.proposals,
        rejection_counts=result.rejection_counts,
        conditions=conditions,
        observations=observations,
        medications=medications,
        procedures=procedures,
        events=events,
    )


def _unusable(document: GoldenDocument, key: _Key, outcome: str) -> DocumentScore:
    annotated = set(document.annotated)
    return DocumentScore(
        key=document.key,
        usable=False,
        failure=outcome,
        retried=False,
        proposals=0,
        rejection_counts={},
        conditions=KindScore(expected=len(key.conditions) if "conditions" in annotated else 0),
        observations=KindScore(
            expected=len(key.observations) if "observations" in annotated else 0
        ),
        medications=KindScore(expected=len(key.medications) if "medications" in annotated else 0),
        procedures=KindScore(expected=len(key.procedures) if "procedures" in annotated else 0),
        events=KindScore(expected=len(key.events) if "events" in annotated else 0),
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


# --- the report ---------------------------------------------------------------------------------


def _fraction(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def _counts(counts: Mapping[str, int]) -> str:
    return " ".join(f"{reason}={count}" for reason, count in sorted(counts.items())) or "none"


def _kind_lines(label: str, totals: KindTotals, fields: Sequence[str]) -> list[str]:
    by_field = "  ".join(f"{name} {_fraction(totals.field_accuracy(name))}" for name in fields)
    return [
        f"{label}: expected {totals.expected}, accepted {totals.accepted}, "
        f"matched {totals.matched}",
        f"  precision {_fraction(totals.precision)}  recall {_fraction(totals.recall)}  "
        f"f1 {_fraction(totals.f1)}",
        f"  assertion accuracy {_fraction(totals.assertion_accuracy)}  "
        f"content accuracy {_fraction(totals.content_accuracy)}  "
        f"time accuracy {_fraction(totals.time_accuracy)}",
        f"  by field: {by_field}",
    ]


def format_report(report: GoldenReport) -> list[str]:
    """The report as lines of text: counts, rates, and reason codes, never a note's words."""
    attributes = "  ".join(f"{a} {_fraction(report.attribute_accuracy(a))}" for a in ATTRIBUTES)
    observations = report.totals("observations")
    medications = report.totals("medications")
    procedures = report.totals("procedures")
    events = report.totals("events")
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
        *_kind_lines("observations", observations, (*OBSERVATION_FIELDS, "time")),
        *_kind_lines("medication statements", medications, (*MEDICATION_FIELDS, "time")),
        f"forbidden medicines that became statements: {medications.forbidden_accepted}",
        *_kind_lines("procedures", procedures, ("time",)),
        f"forbidden procedures that became facts: {procedures.forbidden_accepted}",
        *_kind_lines("events", events, ("time",)),
        f"forbidden events that became facts: {events.forbidden_accepted}",
    ]
    for d in report.documents:
        state = "ok" if d.usable else f"NO USABLE REPLY ({d.failure})"
        kinds = "".join(
            f"; {kind} {d.kind(kind).expected}/{d.kind(kind).accepted}/{d.kind(kind).matched}"
            for kind in KINDS[1:]
            if d.kind(kind).expected or d.kind(kind).accepted
        )
        lines.append(
            f"  {d.key}: {state}; expected {d.conditions.expected}, "
            f"accepted {d.conditions.accepted}, matched {d.conditions.matched}{kinds}; "
            f"rejected: {_counts(d.rejection_counts)}"
        )
    return lines
