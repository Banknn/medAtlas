"""Types for normalization: what the model is asked to return, and what a run is called.

The output model describes **proposals**, not stored mappings (AI-ARCHITECTURE 6.1). The model is
shown a fixed list of concepts and a few wordings, and names the concept each wording means by its
system and code, or says it names none. It never invents a concept: a code that is not in the list
it was given is discarded and counted (ADR-0020), and a code is never taken on trust.

An optional value is `str | None` with no default, so the model must say `null` for "no concept" and
cannot leave the key out (a missing key is a schema error, not an answer).
"""

from pydantic import BaseModel, ConfigDict, Field

# What a run records as its component. The prompt version it uses is recorded separately.
COMPONENT_NAME = "normalize_terms"
COMPONENT_VERSION = "1"


def component_version(terminology_fingerprint: str, wordings_fingerprint: str) -> str:
    """The component version a run is queued under: the code's version, its terminology, and the
    wordings it would read.

    Work is "the same" only if both are the same. So asking again after a system has been loaded,
    or after a fact was corrected (or a rejected one reopened), queues a new run, which maps what is
    still unmapped, instead of returning the old one and doing nothing. Without the wordings, a
    corrected fact's new revision could never be mapped with the same model: the only way to a new
    mapping after a rejection (ADR-0020 D1) would be closed.
    """
    return f"{COMPONENT_VERSION}-{terminology_fingerprint[:12]}-{wordings_fingerprint[:12]}"


# How many wordings one call asks about, and the most concepts one call may be shown. A longer
# list does not fit a prompt and needs retrieval, which is not built (ADR-0020): the stage fails
# with `limit_exceeded` rather than show the model only some of the concepts.
MAX_WORDINGS_PER_CALL = 40
MAX_CATALOG_CONCEPTS = 300


class ConceptMatch(BaseModel):
    """The concept the model says one wording names. Both fields are `null` for "none"."""

    model_config = ConfigDict(extra="forbid")

    item: str = Field(min_length=1)
    system: str | None
    code: str | None


class ConceptMatches(BaseModel):
    """The model's whole reply for one batch of wordings."""

    model_config = ConfigDict(extra="forbid")

    matches: list[ConceptMatch] = Field(max_length=100)
