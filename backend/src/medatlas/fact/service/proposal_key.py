"""The identity of a proposal: when two extractions have found the same fact.

Re-extraction must be idempotent and must never undo a human decision (DATA-MODEL 3.6). So before
a fact is created, the system asks whether an equivalent one already exists **in any state**.
Equivalent means the same subject, the same document version, and the same type, content, and quote
once the incidental differences are removed: letter case, runs of whitespace, and Unicode
compatibility forms. It deliberately does not mean the same span: a newer parse of the same version
has new spans, and the same sentence there is the same proposal. It also means the same wording
anywhere in one version is one fact (each place is evidence for it), while the same wording in
another document, or in a later version of the same document, is a different fact: it is a
different mention, possibly of a different time (ADR-0015, decided 2026-10-14).

The key is stored on the fact and is unique per subject, so the database refuses a duplicate even if
two runs race. It identifies the *original proposal*: a later correction does not change it, so a
fact a person corrected or rejected is still found, and is not created again.

A condition's key is the one M5a computed, byte for byte (`test_condition_key_pins.py` holds
literal hashes): adding a fact type must never change the identity of a fact that already exists.
An observation and a medication statement each have an envelope of their own, tagged with their
type, and each includes the normalised **time expression**, so the same words under two different
collection dates are two facts, and the same words under the same time at two places are one
(ADR-0015 amendment, ADR-0017). The expression is the words the document uses, never the resolved
dates and never the resolver version, so a better resolver does not change the identity of a fact
that already exists. A procedure and an event are keyed the same way, each with an envelope tagged
with its own type (ADR-0021).
"""

import hashlib
import json
import re
import unicodedata
from uuid import UUID

from medatlas.fact.type.fact import (
    ConditionToRecord,
    EventToRecord,
    FactToRecord,
    MedicationToRecord,
    ObservationToRecord,
    ProcedureToRecord,
    TemporalToRecord,
)

_WHITESPACE = re.compile(r"\s+")


def normalise(text: str) -> str:
    """Compatibility-normalise, case-fold, collapse whitespace. For comparing, never storing."""
    return _WHITESPACE.sub(" ", unicodedata.normalize("NFKC", text).casefold()).strip()


def proposal_key(subject_id: UUID, document_version_id: UUID, condition: ConditionToRecord) -> str:
    """SHA-256 over the subject, the document version, and the normalised content of a proposal."""
    envelope = json.dumps(
        [
            str(subject_id),
            str(document_version_id),
            "condition",
            normalise(condition.condition_text),
            condition.polarity,
            condition.experiencer,
            condition.modality,
            condition.certainty,
            normalise(condition.span.quote),
        ],
        ensure_ascii=True,
    )
    return hashlib.sha256(envelope.encode("utf-8")).hexdigest()


def _time_expression(temporal: TemporalToRecord) -> str:
    """The words the document uses for the time, normalised; empty when it states none."""
    return normalise(temporal.phrase) if temporal.phrase else ""


def _optional(text: str | None) -> str:
    """A normalised optional text. Absent is the empty string: no stored text is ever empty."""
    return normalise(text) if text else ""


def observation_key(
    subject_id: UUID, document_version_id: UUID, observation: ObservationToRecord
) -> str:
    """SHA-256 over the subject, the version, and the normalised content and time of a finding."""
    envelope = json.dumps(
        [
            str(subject_id),
            str(document_version_id),
            "observation",
            normalise(observation.name),
            normalise(observation.value_text),
            _optional(observation.unit),
            _optional(observation.reference_range),
            _optional(observation.flag),
            observation.polarity,
            observation.experiencer,
            observation.modality,
            observation.certainty,
            normalise(observation.span.quote),
            _time_expression(observation.temporal),
        ],
        ensure_ascii=True,
    )
    return hashlib.sha256(envelope.encode("utf-8")).hexdigest()


def medication_key(
    subject_id: UUID, document_version_id: UUID, medication: MedicationToRecord
) -> str:
    """SHA-256 over the subject, the version, and the normalised content and time of a statement."""
    envelope = json.dumps(
        [
            str(subject_id),
            str(document_version_id),
            "medication_statement",
            normalise(medication.substance),
            _optional(medication.dose),
            _optional(medication.route),
            _optional(medication.frequency),
            medication.status or "",
            _optional(medication.status_text),
            medication.polarity,
            medication.experiencer,
            medication.modality,
            medication.certainty,
            normalise(medication.span.quote),
            _time_expression(medication.temporal),
        ],
        ensure_ascii=True,
    )
    return hashlib.sha256(envelope.encode("utf-8")).hexdigest()


def procedure_key(subject_id: UUID, document_version_id: UUID, procedure: ProcedureToRecord) -> str:
    """SHA-256 over the subject, the version, and the normalised content and time of a procedure."""
    envelope = json.dumps(
        [
            str(subject_id),
            str(document_version_id),
            "procedure",
            normalise(procedure.procedure_text),
            procedure.polarity,
            procedure.experiencer,
            procedure.modality,
            procedure.certainty,
            normalise(procedure.span.quote),
            _time_expression(procedure.temporal),
        ],
        ensure_ascii=True,
    )
    return hashlib.sha256(envelope.encode("utf-8")).hexdigest()


def event_key(subject_id: UUID, document_version_id: UUID, event: EventToRecord) -> str:
    """SHA-256 over the subject, the version, and the normalised content and time of an event."""
    envelope = json.dumps(
        [
            str(subject_id),
            str(document_version_id),
            "event",
            normalise(event.event_text),
            event.polarity,
            event.experiencer,
            event.modality,
            event.certainty,
            normalise(event.span.quote),
            _time_expression(event.temporal),
        ],
        ensure_ascii=True,
    )
    return hashlib.sha256(envelope.encode("utf-8")).hexdigest()


def fact_key(subject_id: UUID, document_version_id: UUID, fact: FactToRecord) -> str:
    """The identity of any validated proposal: each type has its own envelope."""
    if isinstance(fact, ConditionToRecord):
        return proposal_key(subject_id, document_version_id, fact)
    if isinstance(fact, ObservationToRecord):
        return observation_key(subject_id, document_version_id, fact)
    if isinstance(fact, ProcedureToRecord):
        return procedure_key(subject_id, document_version_id, fact)
    if isinstance(fact, EventToRecord):
        return event_key(subject_id, document_version_id, fact)
    return medication_key(subject_id, document_version_id, fact)
