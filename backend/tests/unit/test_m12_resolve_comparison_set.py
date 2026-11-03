"""The resolution of the M12 comparison set against a dataset (record 6.38; specification 11).

The rules are tested on two invented notes held in memory (the notes A and B of the scoring tests).
The committed datasets are read for one thing only: the number of passages the script counts offline
must be the number that the database test pins for the real pipeline (140 and 197). The script is
loaded by its path because `scripts/` is not a package. Nothing here opens a database.
"""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from medatlas.extraction.type.golden import GoldenFile
from tests.unit.test_retrieval_scoring import A, B

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
EVALUATION = Path(__file__).resolve().parents[2] / "fixtures" / "evaluation"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their own module up by name
    spec.loader.exec_module(module)
    return module


resolver = _load("m12_resolve_comparison_set")
t7 = _load("t7_key_vs_mentions")


def query(ident: str, text: str, term: str | None, cls: str = "morphology") -> dict[str, Any]:
    target = None if term is None else {"kind": "condition", "term": term}
    return {"id": ident, "class": cls, "text": text, "target": target}


def resolved(item: dict[str, Any]) -> dict[str, Any]:
    passages = resolver.passages_of([A, B])
    statements = resolver.statements_of([A, B])
    found: dict[str, Any] = resolver.resolve_query(item, passages, statements)
    return found


# --- the passages, the places, and the relevant passages -----------------------------------------


def test_the_passages_are_the_pieces_of_each_segment_as_the_pipeline_stores_them() -> None:
    passages = resolver.passages_of([A, B])
    assert sorted(place[0] for place in passages) == ["doc-a", "doc-a", "doc-b", "doc-b"]
    assert sum(len(pieces) for pieces in passages.values()) == 4  # four short paragraphs


def test_a_target_resolves_to_the_places_where_the_key_lists_it_whatever_its_case() -> None:
    for term in ("hypertension", "Hypertension", "HYPERTENSION"):
        found = resolved(query("q", "hypertensive", term))
        assert found["dropped"] is False
        assert (found["places"], found["relevant_passages"]) == (2, 2)  # P and M
        assert [row[2] for row in found["relevant_in_each_place"]] == [1, 1]  # m_p
        assert sorted(row[0] for row in found["relevant_in_each_place"]) == ["doc-a", "doc-b"]


def test_a_target_the_key_lists_in_one_note_has_one_place() -> None:
    found = resolved(query("q", "metformin", "metformin"))
    assert (found["places"], found["relevant_passages"]) == (1, 1)


def test_a_target_the_key_does_not_list_is_dropped_and_listed() -> None:
    found = resolved(query("q", "anything", "a concept no note states"))
    assert found["dropped"] is True
    assert (found["places"], found["relevant_passages"]) == (0, 0)
    assert found["relevant_in_each_place"] == []


def test_the_key_is_the_only_label_and_the_query_s_own_words_do_not_decide() -> None:
    """The query text is the variant being tested: a note that holds it is not relevant for that."""
    found = resolved(query("q", "metformin", "hypertension"))  # the text names another concept
    assert (found["places"], found["relevant_passages"]) == (2, 2)


def test_a_literal_mention_is_a_count_and_changes_neither_a_place_nor_a_passage() -> None:
    found = resolved(query("q", "hypertensive", "hypertension"))
    assert found["mentions"] == {"both": 2, "key_only": 0, "mention_only": 0}
    # a word the key lists nowhere: no relevant place, though its words are in a note
    none = resolved(query("q", "daily", "daily"))
    assert none["dropped"] is True
    assert none["mentions"]["mention_only"] == 1
    assert (none["places"], none["relevant_passages"]) == (0, 0)


def test_an_absent_concept_is_checked_by_whole_words_across_the_passages() -> None:
    absent = resolved(query("q", "glaucoma", None, cls="absent_concept"))
    assert absent == {"id": "q", "class": "absent_concept", "passages_holding_the_words": 0}
    present = resolved(query("q", "Metformin", None, cls="absent_concept"))  # the check can fail
    assert present["passages_holding_the_words"] == 1
    inside = resolved(query("q", "hyper", None, cls="absent_concept"))  # half a word is not a word
    assert inside["passages_holding_the_words"] == 0


def test_the_counting_of_tokens_is_the_counting_of_probe_t7() -> None:
    for text in ("Chest-pain, chest pain; it's O'Neil", "EDEMA oedema", "a_b c", ""):
        assert resolver.tokens(text) == t7.tokens(text)
    for wanted, words in (
        (["a"], ["a", "a", "b"]),
        (["a", "b"], ["a", "b", "a", "b"]),
        ([], ["a"]),
    ):
        assert resolver.count_sequence(wanted, words) == t7.count_sequence(wanted, words)


# --- the committed datasets: only the number of passages ------------------------------------------


@pytest.mark.parametrize(
    ("name", "passages", "documents"),
    [("synthetic-seed1-6x4-noise0", 140, 24), ("synthetic-seed1-6x4-noise3", 197, 24)],
)
def test_the_passages_counted_offline_are_the_passages_the_pipeline_stores(
    name: str, passages: int, documents: int
) -> None:
    """The database test of the baseline pins 140 and 197 for the real parser, chunker and store."""
    one = [query("q", "glaucoma", None, cls="absent_concept")]
    found = resolver.resolve_dataset(EVALUATION / f"{name}.json", one)
    assert (found["passages"], found["documents"]) == (passages, documents)
    assert found["dataset"] == name
    assert len(found["dataset_sha256"]) == 64


# --- the command ---------------------------------------------------------------------------------


def _files(tmp_path: Path) -> tuple[Path, Path]:
    golden = GoldenFile.model_validate(
        {
            "synthetic": True,
            "name": "small-test",
            "version": 1,
            "description": "two invented notes",
            "documents": [d.model_dump(mode="json") for d in (A, B)],
        }
    )
    dataset = tmp_path / "small-test.json"
    dataset.write_text(golden.model_dump_json(), encoding="utf-8")
    queries = tmp_path / "queries.json"
    queries.write_text(
        json.dumps(
            {
                "queries": [
                    query("q1", "hypertensive", "hypertension"),
                    query("q2", "glaucoma", None, cls="absent_concept"),
                ]
            }
        ),
        encoding="utf-8",
    )
    return dataset, queries


def test_the_output_holds_counts_and_identifiers_and_no_word_of_a_note(tmp_path: Path) -> None:
    dataset, queries = _files(tmp_path)
    out = tmp_path / "out.json"
    code = resolver.main(["--queries", str(queries), "--dataset", str(dataset), "--out", str(out)])
    assert code == 0
    text = out.read_text(encoding="utf-8")
    loaded = json.loads(text)
    (only,) = loaded["datasets"]
    assert (only["passages"], only["documents"]) == (4, 2)
    assert [q["id"] for q in only["queries"]] == ["q1", "q2"]
    assert loaded["resolution_version"] == 1
    assert loaded["queries_sha256"] == resolver.sha256_of(queries)
    words = {w for d in (A, B) for w in d.text.split() if len(w) > 6}
    assert words
    assert not {w for w in words if w.lower() in text.lower()}, "no word of a note may be printed"


def test_the_output_is_the_same_every_time(tmp_path: Path) -> None:
    dataset, queries = _files(tmp_path)
    first = resolver.resolve(queries, [dataset])
    assert resolver.resolve(queries, [dataset]) == first


def test_an_existing_output_file_is_never_overwritten(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dataset, queries = _files(tmp_path)
    out = tmp_path / "out.json"
    out.write_text("kept", encoding="utf-8")
    code = resolver.main(["--queries", str(queries), "--dataset", str(dataset), "--out", str(out)])
    assert code == 1
    assert out.read_text(encoding="utf-8") == "kept"
    assert "never overwritten" in capsys.readouterr().err


def test_an_input_that_cannot_be_read_is_an_error_with_no_content(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, queries = _files(tmp_path)
    missing = tmp_path / "missing.json"
    assert resolver.main(["--queries", str(queries), "--dataset", str(missing)]) == 1
    assert "cannot read missing.json" in capsys.readouterr().err
    empty = tmp_path / "empty.json"
    empty.write_text(json.dumps({"queries": []}), encoding="utf-8")
    dataset, _ = _files(tmp_path)
    assert resolver.main(["--queries", str(empty), "--dataset", str(dataset)]) == 1
