"""Probe T7: the counting rules, on invented notes held in memory (planning record 6.34, EV-06).

Nothing here reads a committed dataset, a database, a model, or the network: every note is written
in the test, and the tests that go through `main` write their own small files under `tmp_path`. The
script is loaded by its path because `scripts/` is not a package.
"""

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from medatlas.extraction.type.golden import (
    ExpectedCondition,
    ExpectedMedication,
    ExpectedTime,
    GoldenDocument,
)

# Written with code points because an editor may fold a fullwidth letter or a capital sharp s.
FULLWIDTH_EDEMA = "".join(chr(code) for code in (0xFF25, 0xFF24, 0xFF25, 0xFF2D, 0xFF21))
CAPITAL_SHARP_S = "STRA" + chr(0x1E9E) + "E"

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "t7_key_vs_mentions.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("t7_key_vs_mentions", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their own module up by name
    spec.loader.exec_module(module)
    return module


t7 = _load()


def _condition(quote: str, words: str, segment: str | None = None) -> ExpectedCondition:
    return ExpectedCondition(
        quote=quote,
        condition=words,
        polarity="affirmed",
        experiencer="subject",
        modality="actual",
        certainty="stated",
        segment=segment,
    )


def _note(
    key: str,
    text: str,
    *,
    conditions: tuple[ExpectedCondition, ...] = (),
    medications: tuple[tuple[str, str], ...] = (),
    media_type: str = "text/plain",
) -> GoldenDocument:
    return GoldenDocument.model_validate(
        {
            "key": key,
            "purpose": "test",
            "media_type": media_type,
            "text": text,
            "annotated": ["conditions", "medications"],
            "expected": [c.model_dump() for c in conditions],
            "expected_medications": [
                ExpectedMedication(
                    quote=quote, substance=words, time=ExpectedTime(basis="not_stated")
                ).model_dump()
                for quote, words in medications
            ],
        }
    )


def _only(documents: list[GoldenDocument], words: str) -> Any:
    counts = [c for c in t7.count_concepts(documents) if c.words == words]
    assert len(counts) == 1, words
    return counts[0]


# --- tokens and the count of a sequence ---------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Edema.", ["edema"]),
        ("EDEMA  of the\tankle", ["edema", "of", "the", "ankle"]),
        ("type-2 diabetes", ["type", "2", "diabetes"]),
        ("Crohn's disease", ["crohn", "s", "disease"]),
        ("a_b", ["a", "b"]),
        (FULLWIDTH_EDEMA, ["edema"]),  # fullwidth letters, NFKC
        (CAPITAL_SHARP_S, ["strasse"]),  # case folding, not lower-casing
        ("--  ,, ", []),
        ("", []),
    ],
)
def test_tokens_are_runs_of_letters_and_digits_after_normalisation(
    text: str, expected: list[str]
) -> None:
    assert t7.tokens(text) == expected


@pytest.mark.parametrize(
    ("wanted", "text", "expected"),
    [
        (["pain"], ["pain"], 1),
        (["pain"], ["chest", "pain", "and", "pain"], 2),
        (["chest", "pain"], ["chest", "pain"], 1),
        (["chest", "pain"], ["pain", "chest"], 0),  # order matters
        (["a", "a"], ["a", "a", "a"], 1),  # left to right, no overlap
        (["a", "a"], ["a", "a", "a", "a"], 2),
        (["pain"], ["painful"], 0),  # a token is whole
        ([], ["pain"], 0),  # nothing to look for
        (["pain"], [], 0),
        (["a", "b", "c"], ["a", "b"], 0),  # longer than the text
    ],
)
def test_a_sequence_is_counted_left_to_right_without_overlap(
    wanted: list[str], text: list[str], expected: int
) -> None:
    assert t7.count_sequence(wanted, text) == expected


# --- the counts of a dataset --------------------------------------------------------------------


def test_a_statement_with_a_mention_in_its_place_is_a_both_place() -> None:
    note = _note(
        "n-one",
        "The patient reports edema of the ankle.",
        conditions=(_condition("reports edema of the ankle", "edema"),),
    )
    count = _only([note], "edema")
    assert (count.statements, count.key_places, count.mentions) == (1, 1, 1)
    assert (count.both, count.key_only, count.mention_only) == (1, 0, 0)


def test_a_mention_where_the_key_states_nothing_is_a_mention_only_place() -> None:
    note = _note(
        "n-two",
        "Reports edema of the ankle.\n\nEdema was not seen in the other leg.",
        conditions=(_condition("Reports edema of the ankle", "edema"),),
    )
    count = _only([note], "edema")
    assert (count.statements, count.key_places) == (1, 1)
    assert (count.mentions, count.mention_places) == (2, 2)
    assert (count.both, count.key_only, count.mention_only) == (1, 0, 1)


def test_the_polarity_of_a_mention_is_not_looked_at() -> None:
    note = _note(
        "n-neg",
        "No edema.\n\nHer mother had edema.",
        conditions=(_condition("No edema", "edema", segment="p1"),),
    )
    count = _only([note], "edema")
    assert count.mentions == 2  # the negated one and the family history one are both words


def test_a_key_statement_whose_words_are_inside_a_longer_word_is_key_only() -> None:
    """The key's own check is a substring ("edema" is in "oedema"), the count is by whole token."""
    spelling = _note(
        "n-sub",
        "Noted oedema of the ankle.",
        conditions=(_condition("Noted oedema of the ankle", "edema"),),
    )
    plural = _note(
        "n-sub2",
        "She has edemas of both legs.",
        conditions=(_condition("has edemas of both legs", "edema"),),
    )
    count = _only([spelling, plural], "edema")
    assert (count.statements, count.key_places) == (2, 2)
    assert (count.mentions, count.mention_places) == (0, 0)
    assert (count.both, count.key_only, count.mention_only) == (0, 2, 0)
    assert count.statements_in_key_only == 2


def test_several_statements_in_one_place_are_several_statements_and_one_key_place() -> None:
    note = _note(
        "n-twice",
        "Edema today, and edema again in the evening.",
        conditions=(
            _condition("Edema today", "edema"),
            _condition("edema again in the evening", "edema"),
        ),
    )
    count = _only([note], "edema")
    assert (count.statements, count.key_places) == (2, 1)
    assert (count.mentions, count.mention_places) == (2, 1)


def test_a_mention_does_not_run_across_two_segments() -> None:
    note = _note(
        "n-seg",
        "Reports chest\n\npain at night.\n\nchest pain noted.",
        conditions=(_condition("chest pain noted", "chest pain"),),
    )
    count = _only([note], "chest pain")
    # "chest" ends one segment and "pain" starts the next: that is not a mention
    assert (count.mentions, count.mention_places, count.both) == (1, 1, 1)


def test_punctuation_inside_the_words_does_not_break_them() -> None:
    note = _note(
        "n-punct",
        "She has chest pain.\n\nLater: chest, pain again.",
        conditions=(_condition("has chest pain", "chest pain", segment="p1"),),
    )
    count = _only([note], "chest pain")
    assert (count.mentions, count.mention_places) == (2, 2)
    assert (count.both, count.mention_only) == (1, 1)


def test_a_word_inside_a_longer_concept_is_a_mention_of_the_shorter_one() -> None:
    note = _note(
        "n-nest",
        "She has chest pain.",
        conditions=(
            _condition("has chest pain", "chest pain"),
            _condition("chest pain", "pain"),
        ),
    )
    shorter = _only([note], "pain")
    longer = _only([note], "chest pain")
    assert (shorter.mentions, longer.mentions) == (1, 1)  # the same words are counted for both


def test_inflections_and_variants_are_not_mentions() -> None:
    note = _note(
        "n-variant",
        "Painful swelling and oedema; no pain.",
        conditions=(_condition("no pain", "pain"),),
    )
    count = _only([note], "pain")
    assert count.mentions == 1  # "Painful" is not "pain"


def test_the_same_words_under_two_kinds_are_one_concept() -> None:
    note = _note(
        "n-kinds",
        "She takes insulin.\n\nHistory of insulin reaction.",
        conditions=(_condition("History of insulin reaction", "insulin"),),
        medications=(("takes insulin", "insulin"),),
    )
    concepts = t7.count_concepts([note])
    assert [c.words for c in concepts] == ["insulin"]
    only = concepts[0]
    assert only.kinds == ("conditions", "medications")
    assert (only.statements, only.key_places, only.mentions) == (2, 2, 2)


def test_words_that_differ_only_in_case_or_spacing_are_one_concept() -> None:
    note = _note(
        "n-case",
        "Chest  Pain on exertion.\n\nCHEST PAIN at rest.",
        conditions=(
            _condition("Chest  Pain on exertion", "Chest  Pain", segment="p1"),
            _condition("CHEST PAIN at rest", "chest pain", segment="p2"),
        ),
    )
    concepts = t7.count_concepts([note])
    assert [c.words for c in concepts] == ["chest pain"]
    assert (concepts[0].statements, concepts[0].mentions, concepts[0].both) == (2, 2, 2)


def test_a_concept_of_only_punctuation_cannot_be_matched() -> None:
    note = _note(
        "n-punct-only",
        "Reading: -- noted.",
        conditions=(_condition("--", "--"),),
    )
    count = _only([note], "--")
    assert count.tokens == 0
    assert (count.mentions, count.mention_places) == (0, 0)
    assert (count.statements, count.key_only) == (1, 1)


def test_headings_of_a_markdown_note_are_places_with_their_own_path() -> None:
    note = _note(
        "n-md",
        "# Edema\n\nShe has edema.\n",
        conditions=(_condition("She has edema", "edema"),),
        media_type="text/markdown",
    )
    count = _only([note], "edema")
    assert (count.mentions, count.mention_places) == (2, 2)  # the heading and the paragraph
    assert (count.both, count.mention_only) == (1, 1)


def test_the_count_is_the_same_whatever_the_order_of_the_documents() -> None:
    one = _note("n-a", "Edema here.", conditions=(_condition("Edema here", "edema"),))
    two = _note("n-b", "More edema here.", conditions=(_condition("More edema here", "edema"),))
    assert t7.count_concepts([one, two]) == t7.count_concepts([two, one])


# --- the report and the command -----------------------------------------------------------------


def _counted_file(tmp_path: Path) -> Path:
    note = _note(
        "n-file",
        "She has edema of the ankle.\n\nNo edema on the left.",
        conditions=(_condition("has edema of the ankle", "edema", segment="p1"),),
    )
    path = tmp_path / "invented-dataset.json"
    path.write_text(
        json.dumps(
            {
                "synthetic": True,
                "name": "invented-for-the-t7-test",
                "version": 3,
                "description": "one invented note",
                "documents": [note.model_dump(mode="json")],
            }
        ),
        encoding="utf-8",
    )
    return path


def test_the_command_prints_the_hash_of_the_input_the_version_and_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _counted_file(tmp_path)
    assert t7.main(["--dataset", str(path)]) == 0
    out = capsys.readouterr().out
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert "T7 version 1" in out
    assert (
        f"input: invented-for-the-t7-test v3 sha256 {digest} (1 documents, 1 key statements" in out
    )
    assert "c001 conditions" in out
    assert "statements   1" in out
    assert "mentions   2" in out
    assert "both   1" in out
    assert "mention-only   1" in out


def test_the_command_prints_the_key_words_only_when_asked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _counted_file(tmp_path)
    t7.main(["--dataset", str(path)])
    quiet = capsys.readouterr().out
    t7.main(["--dataset", str(path), "--show-words"])
    shown = capsys.readouterr().out
    assert "'edema'" not in quiet
    assert "'edema'" in shown
    assert "ankle" not in quiet + shown  # no note text, ever


def test_the_command_is_deterministic(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _counted_file(tmp_path)
    t7.main(["--dataset", str(path)])
    first = capsys.readouterr().out
    t7.main(["--dataset", str(path)])
    assert capsys.readouterr().out == first


def test_two_datasets_are_counted_apart_and_never_added(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _counted_file(tmp_path)
    other = tmp_path / "other.json"
    other.write_text(
        path.read_text(encoding="utf-8").replace("n-file", "n-other"), encoding="utf-8"
    )
    assert t7.main(["--dataset", str(path), "--dataset", str(other)]) == 0
    out = capsys.readouterr().out
    assert out.count("input: ") == 2
    assert out.count("totals for this dataset only") == 2
    assert "never added" in out


def test_the_command_refuses_a_file_it_cannot_read_and_says_nothing_of_its_content(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text('{"synthetic": true, "secret": "do not echo"', encoding="utf-8")
    assert t7.main(["--dataset", str(broken)]) == 1
    err = capsys.readouterr().err
    assert "cannot read broken.json" in err
    assert "do not echo" not in err
    assert t7.main(["--dataset", str(tmp_path / "missing.json")]) == 1


def test_there_is_no_default_input() -> None:
    with pytest.raises(SystemExit) as stopped:
        t7.main([])
    assert stopped.value.code == 2


def test_the_script_does_not_name_a_committed_dataset() -> None:
    """It reads what it is given and nothing else (6.34, AR-2: no run on the committed datasets)."""
    source = SCRIPT.read_text(encoding="utf-8")
    assert not re.search(r"synthetic-seed|fixtures/evaluation|FIXTURES_DIR|GOLDEN_FILE", source)
