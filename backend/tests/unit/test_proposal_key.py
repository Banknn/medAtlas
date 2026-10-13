"""When two extractions have found the same fact (docs/EXTRACTION.md, ADR-0015)."""

from dataclasses import replace
from uuid import UUID, uuid4

import pytest

from medatlas.fact.service.proposal_key import normalise, proposal_key
from medatlas.fact.type.fact import ConditionToRecord, LocatedSpan

SUBJECT = UUID("00000000-0000-4000-8000-0000000000aa")
SEGMENT = uuid4()
VERSION = UUID("00000000-0000-4000-8000-0000000000bb")


def condition(**changes: object) -> ConditionToRecord:
    base = ConditionToRecord(
        condition_text="type 2 diabetes mellitus",
        polarity="affirmed",
        experiencer="subject",
        modality="actual",
        certainty="stated",
        span=LocatedSpan(
            segment_id=SEGMENT, start_offset=17, end_offset=41, quote="type 2 diabetes mellitus"
        ),
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def test_the_key_is_a_sha256_hash_and_is_stable() -> None:
    key = proposal_key(SUBJECT, VERSION, condition())
    assert len(key) == 64
    assert key == proposal_key(SUBJECT, VERSION, condition())


def test_letter_case_and_whitespace_do_not_make_a_different_proposal() -> None:
    same = condition(
        condition_text="  Type 2   DIABETES\nmellitus ",
        span=LocatedSpan(SEGMENT, 17, 41, "Type 2\ndiabetes  mellitus"),
    )
    assert proposal_key(SUBJECT, VERSION, same) == proposal_key(SUBJECT, VERSION, condition())


def test_the_position_does_not_make_a_different_proposal_so_a_new_parse_finds_the_same_fact() -> (
    None
):
    moved = condition(span=LocatedSpan(uuid4(), 301, 325, "type 2 diabetes mellitus"))
    assert proposal_key(SUBJECT, VERSION, moved) == proposal_key(SUBJECT, VERSION, condition())


@pytest.mark.parametrize(
    "change",
    [
        {"condition_text": "type 1 diabetes mellitus"},
        {"polarity": "negated"},
        {"experiencer": "family_member"},
        {"modality": "historical"},
        {"certainty": "hedged"},
        {"span": LocatedSpan(SEGMENT, 17, 41, "type 2 diabetes mellitus, poorly controlled")},
    ],
)
def test_a_different_assertion_content_or_quote_is_a_different_proposal(
    change: dict[str, object],
) -> None:
    assert proposal_key(SUBJECT, VERSION, condition(**change)) != proposal_key(
        SUBJECT, VERSION, condition()
    )


def test_another_subject_never_shares_a_key() -> None:
    assert proposal_key(uuid4(), VERSION, condition()) != proposal_key(
        SUBJECT, VERSION, condition()
    )


def test_unicode_compatibility_forms_are_the_same_text() -> None:
    fullwidth = "\uff24\uff2d\uff12"  # full-width D, M, 2
    assert normalise(fullwidth) == normalise("dm2")
    assert normalise("ﬁbrosis") == normalise("fibrosis")  # a ligature


def test_thai_text_is_kept_as_it_is_apart_from_whitespace() -> None:
    assert normalise("  เบาหวาน   ชนิดที่ 2 ") == "เบาหวาน ชนิดที่ 2"


def test_the_key_does_not_confuse_fields_that_run_together() -> None:
    one = condition(condition_text="a b", span=LocatedSpan(SEGMENT, 0, 4, "c d e"))
    two = condition(condition_text="a", span=LocatedSpan(SEGMENT, 0, 6, "b c d e"))
    assert proposal_key(SUBJECT, VERSION, one) != proposal_key(SUBJECT, VERSION, two)


def test_the_same_wording_in_another_document_version_is_a_different_proposal() -> None:
    """Another visit's note, or a later version, is another mention (ADR-0015, 2026-10-14)."""
    assert proposal_key(SUBJECT, uuid4(), condition()) != proposal_key(
        SUBJECT, VERSION, condition()
    )


def test_the_same_wording_at_another_place_in_the_same_version_is_the_same_proposal() -> None:
    elsewhere = condition(span=LocatedSpan(uuid4(), 900, 924, "type 2 diabetes mellitus"))
    assert proposal_key(SUBJECT, VERSION, elsewhere) == proposal_key(SUBJECT, VERSION, condition())
