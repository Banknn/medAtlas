"""Judging each proposal of a reply: evidence first, then domain, one reason per proposal."""

from uuid import uuid4

import pytest

from medatlas.extraction.service.selector import InputGroup, select_groups
from medatlas.extraction.service.validation import CONDITION_MAX_CHARS, ProposalValidator, Seen
from medatlas.extraction.type.extraction import FactExtraction
from medatlas.fact.type.fact import ConditionToRecord
from tests.extraction_support import proposal, segment

NOTE = "The patient has type 2 diabetes mellitus and no chest pain. Cough. Cough again."
SEGMENT = segment("p1", NOTE)
OTHER = segment("p2", "Her mother had breast cancer.", ordinal=2)


def _group() -> InputGroup:
    return select_groups([SEGMENT, OTHER])[0]


def _reply(conditions: object = ()) -> FactExtraction:
    """A reply that lists conditions only (the other four kinds are empty)."""
    return FactExtraction.model_validate(
        {
            "conditions": conditions,
            "observations": [],
            "medications": [],
            "procedures": [],
            "events": [],
        }
    )


def _conditions(validator: ProposalValidator) -> list[ConditionToRecord]:
    """What was accepted, which in these tests can only be conditions."""
    accepted = validator.accepted
    assert all(isinstance(fact, ConditionToRecord) for fact in accepted)
    return [fact for fact in accepted if isinstance(fact, ConditionToRecord)]


def _check(*proposals: dict[str, str], seen: set[Seen] | None = None):  # type: ignore[no-untyped-def]
    validator = ProposalValidator(uuid4(), _group(), seen if seen is not None else set())
    rejections = validator.check(_reply(proposals))
    return validator, rejections


def test_a_good_proposal_is_accepted_with_a_span_of_the_source_words() -> None:
    validator, rejections = _check(proposal("p1", "type 2 diabetes mellitus"))
    assert rejections == []
    (accepted,) = _conditions(validator)
    assert accepted.condition_text == "type 2 diabetes mellitus"
    span = accepted.span
    assert span.segment_id == SEGMENT.id
    assert NOTE[span.start_offset : span.end_offset] == span.quote == "type 2 diabetes mellitus"


def test_the_condition_may_be_a_part_of_a_longer_quote() -> None:
    validator, rejections = _check(
        proposal("p1", "no chest pain", "chest pain", polarity="negated")
    )
    assert rejections == []
    assert _conditions(validator)[0].span.quote == "no chest pain"
    assert _conditions(validator)[0].condition_text == "chest pain"


def test_the_stored_quote_is_the_sources_wording_not_the_models_copy() -> None:
    wrapped = segment("p1", "type 2\n  diabetes   mellitus")
    group = select_groups([wrapped])[0]
    validator = ProposalValidator(uuid4(), group, set())
    validator.check(_reply([proposal("p1", "type 2 diabetes mellitus")]))
    assert _conditions(validator)[0].span.quote == "type 2\n  diabetes   mellitus"
    assert _conditions(validator)[0].condition_text == "type 2 diabetes mellitus"


@pytest.mark.parametrize(
    ("bad", "layer", "reason"),
    [
        (proposal("p9", "Cough"), "evidence", "unknown_segment"),
        (proposal("p1", "type 1 diabetes"), "evidence", "quote_not_found"),
        (proposal("p1", "Cough"), "evidence", "quote_ambiguous"),
        (proposal("p1", "chest pain", "angina"), "domain", "value_not_in_quote"),
        (proposal("p1", "chest pain", "   "), "domain", "empty_condition"),
        (
            proposal("p1", "chest pain", "chest pain " + "x" * CONDITION_MAX_CHARS),
            "domain",
            "condition_too_long",
        ),
    ],
)
def test_each_failure_has_one_reason_in_one_layer(
    bad: dict[str, str], layer: str, reason: str
) -> None:
    validator, rejections = _check(bad)
    assert validator.accepted == []
    (rejection,) = rejections
    assert (rejection.layer, rejection.reason_code, rejection.proposal_index) == (layer, reason, 0)


def test_a_segment_from_another_group_is_unknown_not_looked_up_elsewhere() -> None:
    other_group_label = segment("p7", "Asthma.")
    validator, rejections = _check(proposal(other_group_label.path, "Asthma"))
    assert [r.reason_code for r in rejections] == ["unknown_segment"]
    assert validator.accepted == []


def test_one_bad_proposal_does_not_discard_the_good_ones_and_indexes_are_positions() -> None:
    validator, rejections = _check(
        proposal("p1", "type 2 diabetes mellitus"),
        proposal("p1", "invented words"),
        proposal("p2", "breast cancer", experiencer="family_member"),
    )
    assert [c.condition_text for c in _conditions(validator)] == [
        "type 2 diabetes mellitus",
        "breast cancer",
    ]
    assert [(r.proposal_index, r.reason_code) for r in rejections] == [(1, "quote_not_found")]


def test_a_repeat_of_an_accepted_proposal_is_rejected_as_a_duplicate() -> None:
    validator, rejections = _check(
        proposal("p1", "type 2 diabetes mellitus"), proposal("p1", "type 2 diabetes mellitus")
    )
    assert len(validator.accepted) == 1
    assert [(r.layer, r.reason_code) for r in rejections] == [("domain", "duplicate_proposal")]


def test_the_same_words_at_another_place_are_the_same_fact_found_again_not_a_duplicate() -> None:
    both = select_groups(
        [segment("p1", "No chest pain at rest."), segment("p2", "Again: no chest pain today.")]
    )[0]
    validator = ProposalValidator(uuid4(), both, set())
    rejections = validator.check(
        _reply(
            [
                proposal("p1", "No chest pain", "chest pain", polarity="negated"),
                proposal("p2", "no chest pain", "chest pain", polarity="negated"),
            ]
        )
    )
    assert rejections == []
    assert [c.span.quote for c in _conditions(validator)] == ["No chest pain", "no chest pain"]


def test_the_same_words_with_a_different_meaning_are_not_duplicates() -> None:
    validator, rejections = _check(
        proposal("p1", "no chest pain", "chest pain", polarity="negated"),
        proposal("p1", "no chest pain", "chest pain", polarity="affirmed"),
    )
    assert rejections == []
    assert len(validator.accepted) == 2


def test_duplicates_are_found_across_replies_that_share_a_seen_set() -> None:
    seen: set[Seen] = set()
    subject = uuid4()
    first = ProposalValidator(subject, _group(), seen)
    first.check(_reply([proposal("p1", "chest pain")]))
    second = ProposalValidator(subject, _group(), seen)
    rejections = second.check(_reply([proposal("p1", "chest pain")]))
    assert [r.reason_code for r in rejections] == ["duplicate_proposal"]


def test_checking_again_starts_from_nothing_accepted() -> None:
    validator = ProposalValidator(uuid4(), _group(), set())
    validator.check(_reply([proposal("p1", "chest pain")]))
    validator.check(_reply([]))
    assert validator.accepted == []


def test_rejections_carry_codes_only_never_the_proposals_words() -> None:
    _, rejections = _check(proposal("p1", "SENTINEL-FABRICATED-QUOTE"))
    assert "SENTINEL" not in repr(rejections)
