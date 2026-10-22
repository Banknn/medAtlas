"""Types for extraction: what the model is asked to return, and what a run is called.

The output model describes **proposals**, not stored facts (AI-ARCHITECTURE 6.1): it holds what the
model should supply, and no ids, states, offsets, or provenance. Those are added by deterministic
code. The model names a segment by the label it was shown and quotes the words; it never gives
character offsets, which models get wrong, and it never resolves a date: it quotes the words a
document uses for a time and code resolves them (ADR-0017).

An optional value is `str | None` with no default, so the model must say `null` for "the note does
not give one" instead of leaving the key out (a missing key is a schema error, not an answer).
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# What a run records as its component. The prompt version it uses is recorded separately. M5b's
# prompt reads three kinds of statement in one reply, so it is a new component: a new extraction
# of a version that was extracted under `extract_conditions` is a new run beside the old one. M8's
# prompt (v2) reads five kinds, so it is version "2" of the component: a new extraction of a version
# that was extracted under version "1" is a new run beside the old one (the unique key of a run
# includes the component), and a run queued under "1" and not yet started fails
# `component_unavailable` and is asked for again.
COMPONENT_NAME = "extract_facts"
COMPONENT_VERSION = "2"

Polarity = Literal["affirmed", "negated"]
Experiencer = Literal["subject", "family_member", "other"]
Modality = Literal["actual", "planned", "hypothetical", "historical"]
Certainty = Literal["stated", "hedged", "unknown"]


class ConditionProposal(BaseModel):
    """One condition the model says a note mentions. Every field is checked before it is used.

    Only the *form* is checked here (the types and the allowed values): a reply with an unknown
    value is not trusted at all. What the proposal says (does the quote exist, is it unique, does
    it contain the condition) is checked per proposal afterwards, so one bad proposal does not
    discard the good ones.
    """

    model_config = ConfigDict(extra="forbid")

    segment: str = Field(min_length=1)
    quote: str = Field(min_length=1)
    condition: str = Field(min_length=1)
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    certainty: Certainty


class TimeProposal(BaseModel):
    """When the model says an observation, medication statement, procedure, or event is true or
    happened.

    `quote` is the words of the note that state the time (it may be in another entry than the
    statement it belongs to, such as a "Collected" line above a table); `expression` is the date
    words inside it, which code resolves. The model never gives a date.
    """

    model_config = ConfigDict(extra="forbid")

    segment: str = Field(min_length=1)
    quote: str = Field(min_length=1)
    expression: str = Field(min_length=1)
    certainty: Certainty


class ObservationProposal(BaseModel):
    """One measurement or finding with a value, in the note's own words. Nothing is converted."""

    model_config = ConfigDict(extra="forbid")

    segment: str = Field(min_length=1)
    quote: str = Field(min_length=1)
    name: str = Field(min_length=1)
    value: str = Field(min_length=1)
    unit: str | None
    reference_range: str | None
    flag: str | None
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    certainty: Certainty
    time: TimeProposal | None


class MedicationProposal(BaseModel):
    """One statement a note makes about a medicine: information, never an order.

    `status` is what the note says about the use of the medicine, and `status_words` are the words
    that say it; both are `null` when the note says nothing about its use.
    """

    model_config = ConfigDict(extra="forbid")

    segment: str = Field(min_length=1)
    quote: str = Field(min_length=1)
    substance: str = Field(min_length=1)
    dose: str | None
    route: str | None
    frequency: str | None
    status: Literal["taking", "stopped", "planned"] | None
    status_words: str | None
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    certainty: Certainty
    time: TimeProposal | None


class ProcedureProposal(BaseModel):
    """One procedure a note says was done, is planned, or was not done, in the note's own words.

    It reports what the note says. A planned procedure is information, never an order or a
    schedule; whether it was done or is planned is `modality`.
    """

    model_config = ConfigDict(extra="forbid")

    segment: str = Field(min_length=1)
    quote: str = Field(min_length=1)
    procedure: str = Field(min_length=1)
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    certainty: Certainty
    time: TimeProposal | None


class EventProposal(BaseModel):
    """One event a note states (an admission, a discharge, a visit), in the note's own words."""

    model_config = ConfigDict(extra="forbid")

    segment: str = Field(min_length=1)
    quote: str = Field(min_length=1)
    event: str = Field(min_length=1)
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    certainty: Certainty
    time: TimeProposal | None


class FactExtraction(BaseModel):
    """The model's whole reply for one group of segments: five lists, each possibly empty."""

    model_config = ConfigDict(extra="forbid")

    conditions: list[ConditionProposal] = Field(max_length=100)
    observations: list[ObservationProposal] = Field(max_length=100)
    medications: list[MedicationProposal] = Field(max_length=100)
    procedures: list[ProcedureProposal] = Field(max_length=100)
    events: list[EventProposal] = Field(max_length=100)
