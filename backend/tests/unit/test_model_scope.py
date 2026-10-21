"""What a model is, and is not, asked to decide when terms are matched (ADR-0020 D3).

A model may choose a concept for a condition, a measurement, or a medicine, from a list it is
shown. It is never asked about a unit, and there is no place in what it may answer for a unit or a
converted number: unit matching is rules only, and conversion is the table in `unit_conversion`,
computed on reading. These tests pin that from four sides (the domains asked about, the shape of
the reply, the prompt, and the recordings that stand in for a model), so a change that lets a model
near a unit fails here and not in front of a reviewer.
"""

import json
from pathlib import Path

from medatlas.extraction.service import normalize_pipeline
from medatlas.extraction.service.normalize_prompt import SUGGEST_CONCEPTS_V1
from medatlas.extraction.type.normalization import ConceptMatch, ConceptMatches
from medatlas.platform.config import DEFAULT_NORMALIZATION_RECORDINGS_FILE
from medatlas.terminology.type.terminology import AI_DOMAINS, FIELD_DOMAIN


def test_a_unit_is_not_a_domain_a_model_is_asked_about() -> None:
    assert "unit" not in AI_DOMAINS
    assert set(AI_DOMAINS) == {"condition", "observation", "substance"}
    # The sentence that tells the model what the wordings are exists for exactly those domains.
    assert set(normalize_pipeline._KINDS) == set(AI_DOMAINS)
    # And the only field whose concepts are units is the only one left to the rules.
    assert [field for field, domain in FIELD_DOMAIN.items() if domain not in AI_DOMAINS] == [
        "observation_unit"
    ]


def test_the_reply_a_model_may_give_has_no_place_for_a_unit_or_a_number() -> None:
    assert set(ConceptMatches.model_fields) == {"matches"}
    assert set(ConceptMatch.model_fields) == {"item", "system", "code"}
    # Anything else is refused rather than ignored, so a reply cannot smuggle a value in.
    for extra in ({"unit": "g/L"}, {"value": "0.9"}, {"converted": "0.9 g/L"}):
        reply = {"matches": [{"item": "w1", "system": None, "code": None, **extra}]}
        try:
            ConceptMatches.model_validate(reply)
        except ValueError:
            continue
        raise AssertionError(f"a reply with {extra} was accepted")


def test_the_prompt_the_model_is_given_says_nothing_about_units_or_conversion() -> None:
    template = SUGGEST_CONCEPTS_V1.template.lower()
    for word in ("unit", "convert", "ucum", "mg/dl", "mmol"):
        assert word not in template, word


def test_no_recorded_reply_was_made_for_a_unit() -> None:
    """The recordings stand in for a model; none was ever shown a unit or the UCUM concepts."""
    recordings = json.loads(Path(DEFAULT_NORMALIZATION_RECORDINGS_FILE).read_text("utf-8"))
    assert recordings["interactions"]
    for interaction in recordings["interactions"]:
        shown = interaction["input"]
        assert "ucum |" not in shown  # the list holds no unit concept
        assert "medatlas-sample |" in shown  # it holds the sample's, of one kind
        answered = json.loads(interaction["output"])
        assert {m["system"] for m in answered["matches"]} <= {"medatlas-sample", None}
