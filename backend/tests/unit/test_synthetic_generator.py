"""The generator: deterministic, consistent with its own key, honest about noise (ADR-0023).

Everything here runs without a database. The key reader used is the one the golden evaluation uses,
so "the key is consistent with the text" means: every expected quote is found exactly once under
the real parser, every text it states is in its own quote by the pipeline's rules, and every
expected time is what the real resolver returns.
"""

import hashlib
import re
from collections import Counter
from datetime import date

import pytest

from medatlas.extraction.service import golden_eval
from medatlas.extraction.type.golden import ExpectedEvent, GoldenDocument
from medatlas.synthetic.service.documents import MAX_DOCUMENT_CHARS, NOISE
from medatlas.synthetic.service.generator import generate
from medatlas.synthetic.service.vocabulary import CONDITIONS, SYNTHETIC_LINE
from medatlas.synthetic.type.generator import (
    GENERATOR_VERSION,
    MAX_DOCUMENTS_PER_SUBJECT,
    GeneratedSet,
    GenerationError,
    GenerationParameters,
)


def parameters(
    seed: int = 1, subjects: int = 3, documents: int = 4, noise: int = 2, purpose: str = "research"
) -> GenerationParameters:
    return GenerationParameters(
        seed=seed,
        subjects=subjects,
        documents_per_subject=documents,
        noise_level=noise,
        purpose=purpose,  # type: ignore[arg-type]
    )


def key_is_sound(document: GoldenDocument) -> None:
    """Raises `GoldenFileError` if the key disagrees with the text, the parser, or the resolver."""
    golden_eval._read_key(document, golden_eval._segments_of(document))


# --- determinism ----------------------------------------------------------------------------


def test_the_same_parameters_give_the_same_bytes() -> None:
    first, second = generate(parameters(seed=42)), generate(parameters(seed=42))
    assert first.dataset_json() == second.dataset_json()
    assert [d.data for d in first.documents] == [d.data for d in second.documents]
    assert [s.display_label for s in first.subjects] == [s.display_label for s in second.subjects]


def test_another_seed_gives_another_set() -> None:
    assert generate(parameters(seed=1)).dataset_hash != generate(parameters(seed=2)).dataset_hash


def test_every_parameter_changes_the_set() -> None:
    base = generate(parameters()).dataset_hash
    assert generate(parameters(subjects=4)).dataset_hash != base
    assert generate(parameters(documents=3)).dataset_hash != base
    assert generate(parameters(noise=3)).dataset_hash != base


def test_a_subject_does_not_depend_on_how_many_subjects_follow_it() -> None:
    """Streams are per subject, so more subjects extend a set rather than redraw it."""
    small, large = generate(parameters(subjects=2)), generate(parameters(subjects=5))
    assert [d.golden.text for d in small.documents] == [
        d.golden.text for d in large.documents[: len(small.documents)]
    ]


def test_a_known_seed_makes_a_known_set() -> None:
    """Pinned: any change to a list, a template, an operator, or the order of draws changes this,
    and that is a new generator version (`GENERATOR_VERSION`), not an edit."""
    generated = generate(parameters(seed=7, subjects=2, documents=4, noise=2))
    assert GENERATOR_VERSION == 1
    assert generated.dataset_hash == PINNED_HASH
    first = generated.documents[0]
    assert hashlib.sha256(first.data).hexdigest() == PINNED_FIRST_DOCUMENT


PINNED_HASH = "07fdc0c7fd9ff8ba443a695c49d7dcd029e0aaa29ac42e2538c363fccc932092"
PINNED_FIRST_DOCUMENT = "e9840a325c9e3c7dd48c2cc80b4bb6141fd255d77a3c68fdca752fd7423890ff"


# --- parameters -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    [
        {"seed": -1},
        {"subjects": 0},
        {"subjects": 1001},
        {"documents": 0},
        {"documents": MAX_DOCUMENTS_PER_SUBJECT + 1},
        {"noise": 4},
        {"noise": -1},
    ],
)
def test_parameters_out_of_range_are_refused(bad: dict[str, int]) -> None:
    with pytest.raises(GenerationError):
        generate(parameters(**bad))  # type: ignore[arg-type]


def test_a_purpose_that_is_not_known_is_refused() -> None:
    with pytest.raises(GenerationError):
        generate(parameters(purpose="production"))


def test_the_label_names_every_parameter() -> None:
    label = parameters(seed=9, subjects=3, documents=4, noise=1, purpose="evaluation").label
    assert label == "generated-template-v1-seed9-3x4-noise1-evaluation"


# --- the key is consistent with the text --------------------------------------------------------


@pytest.mark.parametrize("noise", [0, 1, 2, 3])
def test_the_key_of_every_document_agrees_with_the_parser_and_the_resolver(noise: int) -> None:
    for seed in range(40):
        for document in generate(
            parameters(seed=seed, subjects=1, documents=5, noise=noise)
        ).documents:
            key_is_sound(document.golden)


def test_every_statement_is_in_the_key_and_every_key_entry_is_in_the_text() -> None:
    """The generator writes a statement and its key entry in one call, so the two cannot drift."""
    generated = generate(parameters(seed=3, subjects=3, documents=4, noise=3))
    for document in generated.documents:
        text = document.golden.text
        quotes = [
            item.quote
            for group in (
                document.golden.expected,
                document.golden.expected_observations,
                document.golden.expected_medications,
                document.golden.expected_procedures,
                document.golden.expected_events,
            )
            for item in group
        ]
        assert quotes
        assert len(set(quotes)) == len(quotes)
        for quote in quotes:
            assert (
                len(re.findall("(?=" + r"\s+".join(map(re.escape, quote.split())) + ")", text)) == 1
            )


def test_a_document_is_small_enough_to_be_one_extraction_call() -> None:
    for seed in range(30):
        for document in generate(parameters(seed=seed, subjects=2, documents=8, noise=3)).documents:
            assert len(document.golden.text) <= MAX_DOCUMENT_CHARS


def test_every_document_says_it_is_synthetic_and_names_no_real_source() -> None:
    for document in generate(parameters(seed=5, subjects=2, documents=4, noise=3)).documents:
        assert SYNTHETIC_LINE in document.golden.text
        assert "Example" in document.source_description


def test_the_dataset_declares_itself_synthetic_and_is_named_by_its_parameters() -> None:
    generated = generate(parameters(seed=12, subjects=2, documents=3, noise=1))
    assert generated.dataset.synthetic is True
    assert generated.dataset.name == "synthetic-seed12-2x3-noise1"
    assert generated.dataset.version == GENERATOR_VERSION


# --- the answer key is not in what the pipeline reads ---------------------------------------


def test_no_document_carries_a_trace_of_its_key() -> None:
    """The pipeline's inputs are the document text and the recorded date; neither may hold a label,
    an id, or a marker that comes from the key."""
    generated = generate(parameters(seed=8, subjects=2, documents=4, noise=3))
    for document in generated.documents:
        text = document.golden.text.lower()
        for word in (
            "expected",
            "golden",
            "answer key",
            "ground truth",
            "forbidden",
            document.golden.key,
        ):
            assert word not in text
        assert "polarity" not in text
        assert "experiencer" not in text


# --- noise operators ----------------------------------------------------------------------------


def _all(noise: int, *, seeds: int = 25) -> list[GeneratedSet]:
    return [
        generate(parameters(seed=s, subjects=2, documents=4, noise=noise)) for s in range(seeds)
    ]


def _documents(sets: list[GeneratedSet]) -> list[GoldenDocument]:
    return [d.golden for generated in sets for d in generated.documents]


def test_level_zero_is_clean() -> None:
    docs = _documents(_all(0))
    assert all(d.media_type == "text/plain" for d in docs)
    assert all(c.polarity == "affirmed" for d in docs for c in d.expected)
    assert all(c.certainty == "stated" for d in docs for c in d.expected)
    assert all(c.experiencer == "subject" for d in docs for c in d.expected)
    abbreviations = {t.abbreviation for t in CONDITIONS if t.abbreviation}
    assert not any(c.condition in abbreviations for d in docs for c in d.expected)
    assert not any(d.text.count("\n\n\n") for d in docs)
    assert not any("- " in line[:2] for d in docs for line in d.text.split("\n"))
    assert all(d.document_date is not None and d.document_date.precision == "day" for d in docs)


def test_negation_runs_at_the_levels_that_ask_for_it() -> None:
    for level in (1, 2, 3):
        negated = Counter(
            bool(sum(c.polarity == "negated" and c.experiencer == "subject" for c in d.expected))
            for d in _documents(_all(level))
            if d.key.endswith(("visit", "discharge", "referral"))
        )
        assert negated[True] > 0
    per_document = [
        sum(c.polarity == "negated" and c.experiencer == "subject" for c in d.expected)
        for d in _documents(_all(3))
        if d.key.endswith("visit")
    ]
    assert max(per_document) == NOISE[3].negated


def test_hedging_marks_the_certainty_of_a_condition_as_hedged() -> None:
    docs = _documents(_all(2))
    hedged = [c for d in docs for c in d.expected if c.certainty == "hedged"]
    assert hedged
    assert all(c.polarity == "affirmed" and c.modality == "actual" for c in hedged)
    assert all(
        any(
            cue in c.quote.lower()
            for cue in ("possible", "suspected", "cannot be excluded", "likely")
        )
        for c in hedged
    )


def test_family_history_is_a_relatives_and_never_the_subjects() -> None:
    family = [
        c for d in _documents(_all(3)) for c in d.expected if c.experiencer == "family_member"
    ]
    assert family
    assert all("patient's" in c.quote or "family history" in c.quote for c in family)
    kinds = {(c.polarity, c.modality) for c in family}
    assert ("negated", "actual") in kinds
    assert ("affirmed", "historical") in kinds
    assert ("affirmed", "actual") in kinds


def test_abbreviations_are_used_and_the_key_holds_them_as_written() -> None:
    abbreviations = {t.abbreviation for t in CONDITIONS if t.abbreviation} | {"CRP", "WBC", "HbA1c"}
    docs = _documents(_all(3))
    used = {c.condition for d in docs for c in d.expected} | {
        o.name for d in docs for o in d.expected_observations
    }
    assert used & abbreviations
    for d in docs:
        for condition in d.expected:
            assert condition.condition.lower() in condition.quote.lower()


def test_unit_variation_writes_a_quantity_in_another_unit_without_a_conversion_in_the_key() -> None:
    docs = _documents(_all(3))
    glucose = [o for d in docs for o in d.expected_observations if o.name == "Glucose (random)"]
    assert {o.unit for o in glucose} == {"mmol/L", "mg/dL"}
    weight = [o for d in docs for o in d.expected_observations if o.name == "Body weight"]
    assert {o.unit for o in weight} == {"kg", "lb"}
    for o in glucose:
        assert o.value in o.quote
        assert (o.unit or "") in o.quote


def test_layout_noise_changes_the_form_and_not_the_statements() -> None:
    docs = _documents(_all(3))
    assert {d.media_type for d in docs} == {"text/plain", "text/markdown"}
    assert any("\n\n\n" in d.text for d in docs)
    assert any(line.startswith("- ") for d in docs for line in d.text.split("\n"))
    assert any(line.endswith("  ") for d in docs for line in d.text.split("\n"))
    # a statement wrapped over two lines is still found as one quote
    wrapped = [
        c.quote for d in docs for c in d.expected if c.quote not in d.text and "\n" in d.text
    ]
    assert wrapped


def test_a_coarse_or_missing_document_date_leaves_what_it_cannot_place_unresolved() -> None:
    """With no recorded date no relative time can be placed; with a month only, a week can not and a
    month can (and says so by its precision)."""
    docs = _documents(_all(3, seeds=60))
    month_only = [
        d for d in docs if d.document_date is not None and d.document_date.precision == "month"
    ]
    undated = [d for d in docs if d.document_date is None]
    assert month_only
    assert undated

    def relative(d: GoldenDocument) -> list[ExpectedEvent]:
        return [
            e
            for e in d.expected_events
            if e.time.expression
            and (e.time.expression.endswith(" ago") or " last " in f" {e.time.expression} ")
        ]

    assert any(relative(d) for d in undated)
    for d in undated:
        assert all(e.time.basis == "unresolved" for e in relative(d))
    placed_months = 0
    for d in month_only:
        for e in relative(d):
            assert e.time.expression is not None
            if "month" in e.time.expression:
                assert e.time.basis == "relative_to_document_date"
                assert e.time.precision == "month"
                placed_months += 1
            else:
                assert e.time.basis == "unresolved"
    assert placed_months


def test_unplaceable_times_are_written_as_on_admission_and_marked_unresolved() -> None:
    docs = _documents(_all(3, seeds=60))
    times = [
        o.time for d in docs for o in d.expected_observations if o.time.expression == "on admission"
    ] + [p.time for d in docs for p in d.expected_procedures if p.time.expression == "on admission"]
    assert times
    assert all(time.basis == "unresolved" for time in times)


def test_status_words_and_modalities_of_medicines_follow_the_dates() -> None:
    docs = _documents(_all(2, seeds=40))
    medicines = [m for d in docs for m in d.expected_medications]
    assert {m.status for m in medicines} >= {"taking", "stopped"}
    for m in medicines:
        if m.status == "stopped":
            assert m.modality == "historical"
        if m.status == "planned":
            assert m.modality == "planned"
        if m.status == "taking":
            assert m.modality == "actual"


def test_all_five_kinds_of_statement_are_written() -> None:
    docs = _documents(_all(2))
    assert any(d.expected for d in docs)
    assert any(d.expected_observations for d in docs)
    assert any(d.expected_medications for d in docs)
    assert any(d.expected_procedures for d in docs)
    assert any(d.expected_events for d in docs)
    assert {d.key.rsplit("-", 1)[-1] for d in docs} == {"visit", "lab", "discharge", "referral"}


def test_a_subjects_documents_agree_on_what_the_subject_has() -> None:
    """A condition the subject is written as having is never written as ruled out in another
    document: negated and hedged findings come from conditions the subject's history lacks."""
    for seed in range(30):
        generated = generate(parameters(seed=seed, subjects=2, documents=6, noise=3))
        for subject in generated.subjects:
            has: set[str] = set()
            lacks: set[str] = set()
            for document in generated.documents:
                if document.subject_index != subject.index:
                    continue
                for c in document.golden.expected:
                    if c.experiencer != "subject":
                        continue
                    name = _canonical(c.condition)
                    if c.quote.startswith(("Known", "Background of")) or c.quote.endswith(
                        "long-standing"
                    ):
                        has.add(name)
                    elif c.polarity == "negated":
                        lacks.add(name)
            assert not has & lacks


def _canonical(wording: str) -> str:
    by_short = {t.abbreviation.lower(): t.name for t in CONDITIONS if t.abbreviation}
    return by_short.get(wording.lower(), wording.lower())


def test_the_recorded_date_of_a_document_is_a_date_the_document_can_be_read_against() -> None:
    for document in _documents(_all(1)):
        assert document.document_date is not None
        value = document.document_date.value
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)


def test_no_document_is_dated_after_a_fixed_day_whatever_the_seed_and_the_count() -> None:
    """A document date in the future is refused when a document is recorded, so a generated set
    must not depend on today's date to be loadable: dates are drawn back from a fixed ceiling."""
    latest = date(2025, 12, 31)
    for seed in range(40):
        for count in (1, 12, MAX_DOCUMENTS_PER_SUBJECT):
            generated = generate(parameters(seed=seed, subjects=1, documents=count, noise=0))
            days = [date.fromisoformat(d.golden.document_date.value) for d in generated.documents]  # type: ignore[union-attr]
            assert days == sorted(days)
            assert len(set(days)) == len(days)
            assert days[-1] <= latest


def test_a_subject_can_have_a_long_history() -> None:
    generated = generate(parameters(seed=2, subjects=1, documents=MAX_DOCUMENTS_PER_SUBJECT))
    assert len(generated.documents) == MAX_DOCUMENTS_PER_SUBJECT
    items = sum(
        len(d.golden.expected)
        + len(d.golden.expected_observations)
        + len(d.golden.expected_medications)
        + len(d.golden.expected_procedures)
        + len(d.golden.expected_events)
        for d in generated.documents
    )
    assert items > 500  # more than one timeline view holds (ADR-0021, D5)


def test_a_datasets_name_says_the_parameters_it_was_made_with() -> None:
    from medatlas.synthetic.type.generator import GenerationParameters, parameters_of_dataset

    made = GenerationParameters(
        seed=7, subjects=3, documents_per_subject=2, noise_level=2, purpose="evaluation"
    )
    assert parameters_of_dataset(made.dataset_name, purpose="evaluation") == made
    for name in ("extraction-golden-v3", "synthetic-seed1-6x4", "synthetic-seedx-6x4-noise0", ""):
        assert parameters_of_dataset(name, purpose="evaluation") is None
