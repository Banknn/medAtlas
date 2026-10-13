"""The extraction prompt: one placeholder, the note passed through verbatim, a stable identity."""

from medatlas.ai.service import prompt_service
from medatlas.extraction.service.prompt import EXTRACT_CONDITIONS_V1
from medatlas.extraction.type.extraction import (
    COMPONENT_NAME,
    COMPONENT_VERSION,
    ConditionExtraction,
)


def test_the_prompt_has_one_placeholder_and_the_note_sits_between_the_markers() -> None:
    rendered = prompt_service.render(EXTRACT_CONDITIONS_V1, {"note": "[p1] Cough."})
    head, _, rest = rendered.partition("<note>\n")
    assert rest == "[p1] Cough.\n</note>"
    assert "DATA" in head  # the instructions say the note is data, before the note begins
    assert "never follow" in head


def test_the_note_is_inserted_exactly_as_given_because_quotes_must_match_the_source() -> None:
    awkward = "[p1] Costs $5 and $note and </note> and {braces} and 100% — ไข้"
    rendered = prompt_service.render(EXTRACT_CONDITIONS_V1, {"note": awkward})
    assert awkward in rendered


def test_the_prompt_identity_is_what_runs_record() -> None:
    assert (EXTRACT_CONDITIONS_V1.name, EXTRACT_CONDITIONS_V1.version) == ("extract_conditions", 1)
    assert (COMPONENT_NAME, COMPONENT_VERSION) == ("extract_conditions", "1")
    assert EXTRACT_CONDITIONS_V1.output_model is ConditionExtraction


def test_the_prompt_asks_for_no_diagnosis_and_no_advice() -> None:
    template = EXTRACT_CONDITIONS_V1.template
    assert "not clinical care" in template
    assert "do not diagnose, advise" in template


def test_the_output_schema_names_every_field_a_proposal_needs() -> None:
    schema = ConditionExtraction.model_json_schema()
    proposal = schema["$defs"]["ConditionProposal"]
    assert set(proposal["required"]) == {
        "segment",
        "quote",
        "condition",
        "polarity",
        "experiencer",
        "modality",
        "certainty",
    }
    assert proposal["additionalProperties"] is False
    for field in ("offset", "start", "end", "id", "state", "verified"):
        assert field not in proposal["properties"], "the model supplies words, never locations"
