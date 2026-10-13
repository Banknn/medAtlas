"""Types for extraction: what the model is asked to return, and what a run is called.

The output model describes **proposals**, not stored facts (AI-ARCHITECTURE 6.1): it holds what the
model should supply, and no ids, states, offsets, or provenance. Those are added by deterministic
code. The model names a segment by the label it was shown and quotes the words; it never gives
character offsets, which models get wrong.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# What a run records as its component. The prompt version it uses is recorded separately.
COMPONENT_NAME = "extract_conditions"
COMPONENT_VERSION = "1"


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
    polarity: Literal["affirmed", "negated"]
    experiencer: Literal["subject", "family_member", "other"]
    modality: Literal["actual", "planned", "hypothetical", "historical"]
    certainty: Literal["stated", "hedged", "unknown"]


class ConditionExtraction(BaseModel):
    """The model's whole reply for one group of segments."""

    model_config = ConfigDict(extra="forbid")

    conditions: list[ConditionProposal] = Field(max_length=100)
