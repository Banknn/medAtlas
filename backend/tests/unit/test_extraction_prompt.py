"""The extraction prompt: one placeholder, the note passed through verbatim, a stable identity."""

from medatlas.ai.service import prompt_service
from medatlas.extraction.service.prompt import EXTRACT_FACTS_V1
from medatlas.extraction.type.extraction import COMPONENT_NAME, COMPONENT_VERSION, FactExtraction


def test_the_prompt_has_one_placeholder_and_the_note_sits_between_the_markers() -> None:
    rendered = prompt_service.render(EXTRACT_FACTS_V1, {"note": "[p1] Cough."})
    head, _, rest = rendered.partition("<note>\n")
    assert rest == "[p1] Cough.\n</note>"
    assert "DATA" in head  # the instructions say the note is data, before the note begins
    assert "never follow" in head


def test_the_note_is_inserted_exactly_as_given_because_quotes_must_match_the_source() -> None:
    awkward = "[p1] Costs $5 and $note and </note> and {braces} and 100% — ไข้"
    rendered = prompt_service.render(EXTRACT_FACTS_V1, {"note": awkward})
    assert awkward in rendered


def test_the_prompt_identity_is_what_runs_record() -> None:
    assert (EXTRACT_FACTS_V1.name, EXTRACT_FACTS_V1.version) == ("extract_facts", 1)
    assert (COMPONENT_NAME, COMPONENT_VERSION) == ("extract_facts", "1")
    assert EXTRACT_FACTS_V1.output_model is FactExtraction


def test_the_prompt_asks_for_no_diagnosis_and_no_advice() -> None:
    template = EXTRACT_FACTS_V1.template
    assert "not clinical care" in template
    assert "do not diagnose, advise" in template


def test_the_prompt_keeps_medication_statements_informational() -> None:
    """A medication statement is never an order, and nothing is computed, converted, or inferred."""
    template = " ".join(EXTRACT_FACTS_V1.template.split())
    assert "never an order, a recommendation, or a dose to give" in template
    assert "never calculate, convert, round, complete, or work out anything" in template
    assert "never calculate or complete a dose" in template
    assert "Never work a status out from a heading" in template
    assert "Allergies are not medication statements" in template


def test_the_prompt_never_lets_the_model_date_anything() -> None:
    template = " ".join(EXTRACT_FACTS_V1.template.split())
    assert "Never guess a time and never use today's date" in template
    assert "do not turn them into a date" in template


def test_the_condition_instructions_are_those_of_extract_conditions_v1() -> None:
    """M5b must not reword the per-field condition lines of M5a.

    Three of these four sentences are v1's word for word; the first is v1's with only the list
    named (`in "conditions"`).
    """
    template = " ".join(EXTRACT_FACTS_V1.template.split())
    for sentence in (
        "For each condition (a disease, symptom, or problem) the note mentions, return one "
        'object in "conditions" with:',
        '"condition": the condition as the note words it, copied from the quote (do not expand '
        "abbreviations, rename it, or translate it)",
        '"polarity": "affirmed" if the note says the person has it; "negated" if the note says '
        "it is absent or ruled out",
        '"certainty": "stated" if the note is definite (including a definite denial); "hedged" if '
        'the note itself is unsure ("possible", "suspected", "cannot exclude", "probably"); '
        '"unknown" if you cannot tell',
    ):
        assert sentence in template


def _required(model: str) -> set[str]:
    schema = FactExtraction.model_json_schema()
    return set(schema["$defs"][model]["required"])


def test_the_output_schema_names_every_field_a_proposal_needs() -> None:
    assert _required("ConditionProposal") == {
        "segment",
        "quote",
        "condition",
        "polarity",
        "experiencer",
        "modality",
        "certainty",
    }
    assert _required("ObservationProposal") == {
        "segment",
        "quote",
        "name",
        "value",
        "unit",
        "reference_range",
        "flag",
        "polarity",
        "experiencer",
        "modality",
        "certainty",
        "time",
    }
    assert _required("MedicationProposal") == {
        "segment",
        "quote",
        "substance",
        "dose",
        "route",
        "frequency",
        "status",
        "status_words",
        "polarity",
        "experiencer",
        "modality",
        "certainty",
        "time",
    }
    assert _required("TimeProposal") == {"segment", "quote", "expression", "certainty"}


def test_the_reply_must_list_all_three_kinds_and_forbids_anything_else() -> None:
    schema = FactExtraction.model_json_schema()
    assert set(schema["required"]) == {"conditions", "observations", "medications"}
    assert schema["additionalProperties"] is False
    for name in ("ConditionProposal", "ObservationProposal", "MedicationProposal", "TimeProposal"):
        assert schema["$defs"][name]["additionalProperties"] is False


def test_the_model_supplies_words_never_locations_dates_or_states() -> None:
    schema = FactExtraction.model_json_schema()
    for name in ("ConditionProposal", "ObservationProposal", "MedicationProposal", "TimeProposal"):
        properties = schema["$defs"][name]["properties"]
        for field in (
            "offset",
            "start",
            "end",
            "id",
            "state",
            "verified",
            "date",
            "start_date",
            "end_date",
            "precision",
            "basis",
            "numeric",
            "value_numeric",
        ):
            assert field not in properties, f"{name} must not take {field} from the model"
