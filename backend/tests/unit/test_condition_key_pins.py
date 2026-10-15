"""The identity of an M5a condition must never change (ADR-0015, and its amendment of 2026-10-14).

These hashes were computed by the M5a code, before M5b changed anything, and are pasted here as
literals. If one of these tests fails, a condition that is already stored would no longer be found
by a re-extraction: it would be duplicated instead of corroborated. Do not "fix" a failure by
updating a literal; change the code back. A new envelope is a new key version, which needs its own
decision.
"""

from uuid import UUID

import pytest

from medatlas.fact.service.proposal_key import proposal_key
from medatlas.fact.type.fact import ConditionToRecord, LocatedSpan

SUBJECT = UUID("11111111-1111-1111-1111-111111111111")
VERSION = UUID("22222222-2222-2222-2222-222222222222")
SEGMENT = UUID("33333333-3333-3333-3333-333333333333")


def _condition(
    text: str, polarity: str, experiencer: str, modality: str, certainty: str, quote: str
) -> ConditionToRecord:
    return ConditionToRecord(
        condition_text=text,
        polarity=polarity,  # type: ignore[arg-type]
        experiencer=experiencer,  # type: ignore[arg-type]
        modality=modality,  # type: ignore[arg-type]
        certainty=certainty,  # type: ignore[arg-type]
        span=LocatedSpan(SEGMENT, 0, len(quote), quote),
    )


PINNED = {
    "affirmed-current": (
        _condition(
            "Type 2 diabetes mellitus",
            "affirmed",
            "subject",
            "actual",
            "stated",
            "Type 2 diabetes mellitus (known, diagnosed 2016).",
        ),
        "0c4a12861068be8cc1af3ab6daec789c2c26df8cfe3009ecabf363ab39421623",
    ),
    "negated": (
        _condition(
            "chest pain",
            "negated",
            "subject",
            "actual",
            "stated",
            "No chest pain, no palpitations",
        ),
        "c306f7617ed29acd6bcc3ac1816481c4fa6987477cc6de3de65885246da36952",
    ),
    "family-hedged-historical": (
        _condition(
            "Hypertension",
            "affirmed",
            "family_member",
            "historical",
            "hedged",
            "Her father possibly had hypertension",
        ),
        "f9325e6666525b25c083765a88b3f69f0cbf37111e2b99012c7a768b71358d89",
    ),
    "whitespace-and-case": (
        _condition(
            "  CKD ",
            "affirmed",
            "subject",
            "actual",
            "hedged",
            "Possible   mild\nchronic kidney disease (CKD)",
        ),
        "921bd261c37bd371396a3647a34c3625a2ff8497aa030e187d55d3ee720514b4",
    ),
    "thai": (
        _condition("เบาหวาน", "affirmed", "subject", "actual", "stated", "ผู้ป่วยเป็นเบาหวาน"),
        "c07fab32558dc1e7e2ee88ce7b2e989649b039d2e8973abbb93144b9805c94ff",
    ),
}


@pytest.mark.parametrize("name", sorted(PINNED))
def test_a_condition_key_is_byte_for_byte_what_m5a_computed(name: str) -> None:
    condition, expected = PINNED[name]
    assert proposal_key(SUBJECT, VERSION, condition) == expected
