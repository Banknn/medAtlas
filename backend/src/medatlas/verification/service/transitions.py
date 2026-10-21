"""Which decisions are legal from which state (ADR-0018). Pure: no database, no clock.

Only an unverified fact can be verified, corrected, or rejected; only a decided fact can be
reopened, which returns it to unverified. A verified fact is reopened before it is corrected. The
database holds the same table (`verification_decision_transition`), so the two cannot drift apart
without a test failing.
"""

from medatlas.fact.type.fact import VerificationState
from medatlas.terminology.type.terminology import MappingState
from medatlas.verification.type.mapping_decision import MappingDecisionKind
from medatlas.verification.type.verification import DecisionKind

TRANSITIONS: dict[tuple[DecisionKind, VerificationState], VerificationState] = {
    ("verify", "unverified"): "verified",
    ("correct", "unverified"): "corrected",
    ("reject", "unverified"): "rejected",
    ("reopen", "verified"): "unverified",
    ("reopen", "corrected"): "unverified",
    ("reopen", "rejected"): "unverified",
}


def next_state(decision: DecisionKind, state: VerificationState) -> VerificationState | None:
    """The state a decision leads to from `state`, or None if it is not allowed there."""
    return TRANSITIONS.get((decision, state))


# --- mappings (ADR-0020) ------------------------------------------------------------------------
# The same moves without `correct`: choosing another concept is not built, so a mapping that is
# wrong is rejected. The database holds the same table (`verification_decision_transition` and
# `verification_decision_mapping_not_corrected`).

MAPPING_TRANSITIONS: dict[tuple[MappingDecisionKind, MappingState], MappingState] = {
    ("verify", "unverified"): "verified",
    ("reject", "unverified"): "rejected",
    ("reopen", "verified"): "unverified",
    ("reopen", "rejected"): "unverified",
}


def next_mapping_state(decision: MappingDecisionKind, state: MappingState) -> MappingState | None:
    """The state a decision about a mapping leads to from `state`, or None if it is not allowed."""
    return MAPPING_TRANSITIONS.get((decision, state))
