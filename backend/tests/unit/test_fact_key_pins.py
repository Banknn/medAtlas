"""The identity of an observation, a medication statement, a procedure, and an event never changes.

The observation and medication hashes were computed by the M5b code, with the M8 code's output
compared against it, and are pasted here as literals; the procedure and event hashes were computed
when M8 introduced them. If one of these fails, a fact that is already stored would no longer be
found by a re-extraction: it would be duplicated instead of corroborated. Do not "fix" a failure by
updating a literal; change the code back. A new envelope is a new key version, which needs its own
decision (see also `test_condition_key_pins.py`).
"""

from datetime import date
from decimal import Decimal
from uuid import UUID

from medatlas.fact.service.proposal_key import (
    event_key,
    fact_key,
    medication_key,
    observation_key,
    procedure_key,
)
from medatlas.fact.type.fact import (
    EventToRecord,
    LocatedSpan,
    MedicationToRecord,
    ObservationToRecord,
    ProcedureToRecord,
    TemporalToRecord,
)

SUBJECT = UUID("11111111-1111-1111-1111-111111111111")
VERSION = UUID("22222222-2222-2222-2222-222222222222")
SEGMENT = UUID("33333333-3333-3333-3333-333333333333")


def _span(quote: str) -> LocatedSpan:
    return LocatedSpan(SEGMENT, 0, len(quote), quote)


def _time(phrase: str | None) -> TemporalToRecord:
    stated = phrase is not None
    return TemporalToRecord(
        basis="stated_date" if stated else "not_stated",
        certainty="stated" if stated else "unknown",
        phrase=phrase,
        phrase_span=None,
        start=date(2024, 3, 4) if stated else None,
        end=date(2024, 3, 4) if stated else None,
        precision="day" if stated else None,
        anchor_start=None,
        anchor_precision=None,
        resolver_version="1",
    )


OBSERVATION = ObservationToRecord(
    name="Haemoglobin",
    value_text="118",
    value_numeric=Decimal("118"),
    unit="g/L",
    reference_range="120 - 155",
    flag="Low",
    polarity="affirmed",
    experiencer="subject",
    modality="actual",
    certainty="stated",
    span=_span("Haemoglobin 118 g/L 120 - 155 Low"),
    temporal=_time("Collected: 2024-03-04"),
)
MEDICATION = MedicationToRecord(
    substance="Metformin",
    dose="500 mg",
    route="orally",
    frequency="twice daily",
    status="taking",
    status_text="resumed",
    polarity="affirmed",
    experiencer="subject",
    modality="actual",
    certainty="stated",
    span=_span("Metformin 500 mg orally twice daily (resumed)"),
    temporal=_time("two weeks ago"),
)
MEDICATION_WITHOUT_STATUS_OR_TIME = MedicationToRecord(
    substance="Ramipril",
    dose="5 mg",
    route=None,
    frequency="once daily",
    status=None,
    status_text=None,
    polarity="affirmed",
    experiencer="subject",
    modality="actual",
    certainty="stated",
    span=_span("Ramipril 5 mg once daily"),
    temporal=_time(None),
)
PROCEDURE = ProcedureToRecord(
    procedure_text="Appendectomy",
    polarity="affirmed",
    experiencer="subject",
    modality="historical",
    certainty="stated",
    span=_span("Appendectomy in 1989"),
    temporal=_time("in 1989"),
)
PROCEDURE_WITHOUT_TIME = ProcedureToRecord(
    procedure_text="repeat chest radiograph",
    polarity="affirmed",
    experiencer="subject",
    modality="planned",
    certainty="stated",
    span=_span("A repeat chest radiograph is planned"),
    temporal=_time(None),
)
EVENT = EventToRecord(
    event_text="Admitted",
    polarity="affirmed",
    experiencer="subject",
    modality="actual",
    certainty="stated",
    span=_span("Admitted: 2024-03-04"),
    temporal=_time("2024-03-04"),
)


def test_an_observation_keeps_its_identity() -> None:
    assert (
        observation_key(SUBJECT, VERSION, OBSERVATION)
        == "12003a443d6b8c5492de129395c8103d63ae8f908738b85e427a8a334c0709be"
    )


def test_a_medication_statement_keeps_its_identity() -> None:
    assert (
        medication_key(SUBJECT, VERSION, MEDICATION)
        == "5ec6d4cd48fab29c8614d846526046fd02aac5034b9c4a80db54e384abbee9cd"
    )
    assert (
        medication_key(SUBJECT, VERSION, MEDICATION_WITHOUT_STATUS_OR_TIME)
        == "4c370708f94a8141e6a12c193fcd3d0372c3ea2fed3ffc88bacf23fce3121a20"
    )


def test_a_procedure_keeps_its_identity() -> None:
    assert (
        procedure_key(SUBJECT, VERSION, PROCEDURE)
        == "0c35eab0e6632e1b8b08ca8bcdfd119531a036f2439c26069d7a3c9aaf99f581"
    )
    assert (
        procedure_key(SUBJECT, VERSION, PROCEDURE_WITHOUT_TIME)
        == "4278253fa2504ea6bcd2cbf38997055579759bc622948076d4ae8d9898f5b720"
    )


def test_an_event_keeps_its_identity() -> None:
    assert (
        event_key(SUBJECT, VERSION, EVENT)
        == "926f2e0bf21c1dd07dd330f7b39dfcff6ed9fd7aeeb5e8430904dfce24e27e85"
    )


def test_the_key_of_any_fact_is_the_key_of_its_own_kind() -> None:
    assert fact_key(SUBJECT, VERSION, OBSERVATION) == observation_key(SUBJECT, VERSION, OBSERVATION)
    assert fact_key(SUBJECT, VERSION, MEDICATION) == medication_key(SUBJECT, VERSION, MEDICATION)
    assert fact_key(SUBJECT, VERSION, PROCEDURE) == procedure_key(SUBJECT, VERSION, PROCEDURE)
    assert fact_key(SUBJECT, VERSION, EVENT) == event_key(SUBJECT, VERSION, EVENT)
