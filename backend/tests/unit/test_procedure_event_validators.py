"""Judging procedures and events, and the time each carries (ADR-0021).

Like every other kind, a procedure or an event is the note's own words: its text must appear in its
own quote, nothing is renamed or expanded, and its time is located like any quote and resolved by
code against the recorded document date, never a default. Whether a procedure was done or is
planned is its `modality`, which the model proposes and a reviewer may correct; nothing here turns a
planned procedure into anything but a statement a note makes.
"""

from datetime import date
from typing import Any
from uuid import uuid4

import pytest

from medatlas.extraction.service.selector import InputGroup, select_groups
from medatlas.extraction.service.validation import ProposalValidator, Seen
from medatlas.extraction.type.extraction import FactExtraction
from medatlas.extraction.type.temporal import Anchor
from medatlas.fact.service.proposal_key import event_key, fact_key, procedure_key
from medatlas.fact.type.fact import EventToRecord, ProcedureToRecord
from tests.extraction_support import (
    event_proposal,
    medication_proposal,
    observation_proposal,
    procedure_proposal,
    proposal,
    segment,
    time_proposal,
)

COURSE = (
    "Admitted: 2024-03-04. Chest radiograph on admission showed consolidation. "
    "Appendectomy in 1989. Repeat chest radiograph planned in six weeks. "
    "Discharged: 2024-03-09. Biopsy declined."
)
HEADER = "Dates: seen two weeks ago, and again on 2024-03-18."
A = segment("p1", COURSE)
B = segment("p2", HEADER, ordinal=2)
DAY = Anchor(date(2024, 3, 18), "day")


def _group() -> InputGroup:
    return select_groups([A, B])[0]


def _check(
    *,
    procedures: tuple[dict[str, Any], ...] = (),
    events: tuple[dict[str, Any], ...] = (),
    conditions: tuple[dict[str, Any], ...] = (),
    observations: tuple[dict[str, Any], ...] = (),
    medications: tuple[dict[str, Any], ...] = (),
    anchor: Anchor | None = None,
    seen: set[Seen] | None = None,
) -> tuple[ProposalValidator, list[Any]]:
    validator = ProposalValidator(uuid4(), _group(), seen if seen is not None else set(), anchor)
    reply = FactExtraction.model_validate(
        {
            "conditions": list(conditions),
            "observations": list(observations),
            "medications": list(medications),
            "procedures": list(procedures),
            "events": list(events),
        }
    )
    return validator, validator.check(reply)


# --- procedures ---------------------------------------------------------------------------------


def test_a_procedure_is_accepted_in_the_notes_own_words_with_a_span_of_the_source() -> None:
    validator, rejections = _check(
        procedures=(
            procedure_proposal(
                "p1",
                "Appendectomy in 1989",
                "Appendectomy",
                modality="historical",
                time=time_proposal("p1", "in 1989"),
            ),
        )
    )
    assert rejections == []
    (accepted,) = validator.accepted
    assert isinstance(accepted, ProcedureToRecord)
    assert accepted.procedure_text == "Appendectomy"
    assert accepted.modality == "historical"
    assert accepted.span.quote == "Appendectomy in 1989"
    assert accepted.temporal.basis == "stated_date"
    assert (accepted.temporal.start, accepted.temporal.end) == (
        date(1989, 1, 1),
        date(1989, 12, 31),
    )
    assert accepted.temporal.precision == "year"


def test_a_planned_procedure_stays_a_statement_the_note_makes() -> None:
    """Planned is a modality the note's words carry; the pipeline neither schedules nor orders."""
    validator, rejections = _check(
        procedures=(
            procedure_proposal(
                "p1",
                "Repeat chest radiograph planned in six weeks",
                "Repeat chest radiograph",
                modality="planned",
                time=time_proposal("p1", "in six weeks"),
            ),
        ),
        anchor=DAY,
    )
    assert rejections == []
    (accepted,) = validator.accepted
    assert isinstance(accepted, ProcedureToRecord)
    assert accepted.modality == "planned"
    # "in six weeks" looks forward, which the closed grammar does not read: it stays unresolved.
    assert accepted.temporal.basis == "unresolved"
    assert accepted.temporal.phrase == "in six weeks"
    assert (accepted.temporal.start, accepted.temporal.end) == (None, None)


def test_a_declined_procedure_is_negated_not_dropped() -> None:
    validator, rejections = _check(
        procedures=(procedure_proposal("p1", "Biopsy declined", "Biopsy", polarity="negated"),)
    )
    assert rejections == []
    (accepted,) = validator.accepted
    assert isinstance(accepted, ProcedureToRecord)
    assert accepted.polarity == "negated"
    assert (
        accepted.temporal.basis == "not_stated"
    )  # the note gives it no time: nothing is filled in


@pytest.mark.parametrize(
    ("name", "reason"),
    [("Hysterectomy", "procedure_not_in_quote"), ("   ", "empty_procedure")],
)
def test_a_procedure_that_the_quote_does_not_state_is_rejected(name: str, reason: str) -> None:
    validator, rejections = _check(
        procedures=(procedure_proposal("p1", "Appendectomy in 1989", name),)
    )
    assert validator.accepted == []
    assert [r.reason_code for r in rejections] == [reason]


def test_an_over_long_procedure_is_rejected_for_its_length() -> None:
    long_text = "Appendectomy " * 60
    group = select_groups([segment("p1", long_text)])[0]
    validator = ProposalValidator(uuid4(), group, set())
    rejections = validator.check(
        FactExtraction.model_validate(
            {
                "conditions": [],
                "observations": [],
                "medications": [],
                "procedures": [procedure_proposal("p1", long_text.strip(), long_text.strip())],
                "events": [],
            }
        )
    )
    assert [r.reason_code for r in rejections] == ["procedure_too_long"]


def test_a_procedure_with_a_quote_the_note_does_not_contain_is_a_fabricated_citation() -> None:
    validator, rejections = _check(
        procedures=(procedure_proposal("p1", "Appendectomy in 1990", "Appendectomy"),)
    )
    assert validator.accepted == []
    assert [(r.layer, r.reason_code) for r in rejections] == [("evidence", "quote_not_found")]


def test_a_procedure_naming_a_segment_the_model_was_not_shown_is_rejected() -> None:
    validator, rejections = _check(
        procedures=(procedure_proposal("p9", "Appendectomy in 1989", "Appendectomy"),)
    )
    assert validator.accepted == []
    assert [r.reason_code for r in rejections] == ["unknown_segment"]


# --- events -------------------------------------------------------------------------------------


def test_an_event_is_accepted_with_the_time_the_note_gives_it() -> None:
    validator, rejections = _check(
        events=(
            event_proposal(
                "p1", "Admitted: 2024-03-04", "Admitted", time=time_proposal("p1", "2024-03-04")
            ),
            event_proposal(
                "p1", "Discharged: 2024-03-09", "Discharged", time=time_proposal("p1", "2024-03-09")
            ),
        )
    )
    assert rejections == []
    admitted, discharged = validator.accepted
    assert isinstance(admitted, EventToRecord)
    assert isinstance(discharged, EventToRecord)
    assert (admitted.event_text, admitted.temporal.start) == ("Admitted", date(2024, 3, 4))
    assert (discharged.event_text, discharged.temporal.start) == ("Discharged", date(2024, 3, 9))
    assert admitted.temporal.precision == discharged.temporal.precision == "day"


def test_an_event_time_may_be_stated_in_another_segment() -> None:
    """A date in a header applies to the event below it: located like any other quote."""
    validator, rejections = _check(
        events=(
            event_proposal(
                "p1",
                "Discharged: 2024-03-09",
                "Discharged",
                time=time_proposal("p2", "on 2024-03-18", "on 2024-03-18"),
            ),
        )
    )
    assert rejections == []
    (accepted,) = validator.accepted
    assert isinstance(accepted, EventToRecord)
    assert accepted.temporal.phrase_span is not None
    assert accepted.temporal.phrase_span.segment_id == B.id


def test_an_event_time_relative_to_the_document_date_names_its_anchor() -> None:
    validator, rejections = _check(
        events=(
            event_proposal(
                "p2", "seen two weeks ago", "seen", time=time_proposal("p2", "two weeks ago")
            ),
        ),
        anchor=DAY,
    )
    assert rejections == []
    (accepted,) = validator.accepted
    assert isinstance(accepted, EventToRecord)
    assert accepted.temporal.basis == "relative_to_document_date"
    assert accepted.temporal.anchor_start == date(2024, 3, 18)
    assert accepted.temporal.anchor_precision == "day"


def test_without_a_document_date_a_relative_event_time_stays_unresolved() -> None:
    validator, rejections = _check(
        events=(
            event_proposal(
                "p2", "seen two weeks ago", "seen", time=time_proposal("p2", "two weeks ago")
            ),
        )
    )
    assert rejections == []
    (accepted,) = validator.accepted
    assert isinstance(accepted, EventToRecord)
    assert accepted.temporal.basis == "unresolved"
    assert accepted.temporal.phrase == "two weeks ago"


@pytest.mark.parametrize(
    ("event", "reason"),
    [("Transferred", "event_not_in_quote"), ("  ", "empty_event")],
)
def test_an_event_that_its_quote_does_not_state_is_rejected(event: str, reason: str) -> None:
    validator, rejections = _check(events=(event_proposal("p1", "Admitted: 2024-03-04", event),))
    assert validator.accepted == []
    assert [r.reason_code for r in rejections] == [reason]


def test_an_event_time_the_note_does_not_contain_rejects_the_whole_event() -> None:
    validator, rejections = _check(
        events=(
            event_proposal(
                "p1", "Admitted: 2024-03-04", "Admitted", time=time_proposal("p1", "2024-04-04")
            ),
        )
    )
    assert validator.accepted == []
    assert [r.reason_code for r in rejections] == ["time_quote_not_found"]


# --- identity and the order of rejections -------------------------------------------------------


def test_indexes_count_the_older_kinds_first_so_they_keep_the_indexes_they_had() -> None:
    """A condition, observation, medication keep indexes 0, 1, 2; procedures follow, then events."""
    _, rejections = _check(
        conditions=(proposal("p1", "no such words"),),
        observations=(observation_proposal("p1", "no such words", "x", "1"),),
        medications=(medication_proposal("p1", "no such words", "x"),),
        procedures=(procedure_proposal("p1", "no such words"),),
        events=(event_proposal("p1", "no such words"),),
    )
    assert [r.proposal_index for r in rejections] == [0, 1, 2, 3, 4]


def test_a_bad_event_does_not_discard_a_good_procedure() -> None:
    validator, rejections = _check(
        procedures=(procedure_proposal("p1", "Appendectomy in 1989", "Appendectomy"),),
        events=(event_proposal("p1", "no such words"),),
    )
    assert [r.reason_code for r in rejections] == ["quote_not_found"]
    assert len(validator.accepted) == 1


def test_the_same_procedure_listed_twice_at_the_same_place_is_a_duplicate() -> None:
    twice = procedure_proposal("p1", "Appendectomy in 1989", "Appendectomy")
    validator, rejections = _check(procedures=(twice, twice))
    assert len(validator.accepted) == 1
    assert [r.reason_code for r in rejections] == ["duplicate_proposal"]


def test_the_same_words_under_different_times_are_different_facts() -> None:
    subject, version = uuid4(), uuid4()
    first = _check(
        procedures=(
            procedure_proposal(
                "p1", "Appendectomy in 1989", "Appendectomy", time=time_proposal("p1", "in 1989")
            ),
        )
    )[0].accepted[0]
    second = _check(procedures=(procedure_proposal("p1", "Appendectomy in 1989", "Appendectomy"),))[
        0
    ].accepted[0]
    assert isinstance(first, ProcedureToRecord)
    assert isinstance(second, ProcedureToRecord)
    assert procedure_key(subject, version, first) != procedure_key(subject, version, second)


def test_a_procedure_and_an_event_with_the_same_words_never_share_an_identity() -> None:
    subject, version = uuid4(), uuid4()
    as_procedure = _check(procedures=(procedure_proposal("p1", "Biopsy declined", "Biopsy"),))[
        0
    ].accepted[0]
    as_event = _check(events=(event_proposal("p1", "Biopsy declined", "Biopsy"),))[0].accepted[0]
    assert isinstance(as_procedure, ProcedureToRecord)
    assert isinstance(as_event, EventToRecord)
    assert procedure_key(subject, version, as_procedure) != event_key(subject, version, as_event)
    assert fact_key(subject, version, as_procedure) == procedure_key(subject, version, as_procedure)
    assert fact_key(subject, version, as_event) == event_key(subject, version, as_event)


def test_a_resolver_change_does_not_change_the_identity_of_a_procedure() -> None:
    """The key holds the time's words, never its resolved dates or the resolver's version."""
    subject, version = uuid4(), uuid4()
    with_anchor = _check(
        procedures=(
            procedure_proposal(
                "p2", "seen two weeks ago", "seen", time=time_proposal("p2", "two weeks ago")
            ),
        ),
        anchor=DAY,
    )[0].accepted[0]
    without_anchor = _check(
        procedures=(
            procedure_proposal(
                "p2", "seen two weeks ago", "seen", time=time_proposal("p2", "two weeks ago")
            ),
        )
    )[0].accepted[0]
    assert isinstance(with_anchor, ProcedureToRecord)
    assert isinstance(without_anchor, ProcedureToRecord)
    assert with_anchor.temporal.basis != without_anchor.temporal.basis
    assert procedure_key(subject, version, with_anchor) == procedure_key(
        subject, version, without_anchor
    )


def test_rejections_carry_codes_only_never_the_procedures_words() -> None:
    _, rejections = _check(
        procedures=(procedure_proposal("p1", "secret surgery words", "secret surgery words"),)
    )
    for rejection in rejections:
        assert "secret" not in repr(rejection)
