"""The frozen inputs of the M12 comparison are what the manifest says, or the run stops.

The comparison is only worth reading if the queries, the specification, the resolution, and the
dataset are the files that were frozen before any method was asked. These tests copy the frozen
files into a temporary directory, damage one thing at a time, and require a refusal that names the
problem and carries no file content. No database is opened.
"""

import shutil
from pathlib import Path

import pytest

from medatlas.evaluation.service import comparison
from medatlas.evaluation.service.comparison import FROZEN_FILES, MANIFEST, Frozen
from medatlas.evaluation.type.comparison import ComparisonError
from medatlas.extraction.service import golden_eval

EVALUATION_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "evaluation"
DATASET = EVALUATION_DIR / "synthetic-seed1-6x4-noise0.json"


def copy_frozen(into: Path) -> Path:
    for name in (MANIFEST, *FROZEN_FILES):
        shutil.copy(EVALUATION_DIR / name, into / name)
    return into / FROZEN_FILES[0]


def test_the_committed_files_verify_and_carry_the_constants_of_the_code() -> None:
    frozen = Frozen(EVALUATION_DIR / FROZEN_FILES[0])
    assert sorted(frozen.hashes) == sorted(FROZEN_FILES)
    assert len(frozen.queries) == 24
    assert frozen.parameters["k_permutations"] == 10_000
    assert set(frozen.classes) == {q["class"] for q in frozen.queries}


@pytest.mark.parametrize("name", FROZEN_FILES)
def test_a_changed_frozen_file_is_refused_by_name(name: str, tmp_path: Path) -> None:
    queries = copy_frozen(tmp_path)
    with (tmp_path / name).open("ab") as damaged:
        damaged.write(b" ")
    with pytest.raises(ComparisonError, match=f"{name} is not the frozen file"):
        Frozen(queries)


@pytest.mark.parametrize("name", [MANIFEST, *FROZEN_FILES])
def test_a_missing_file_is_a_refusal_and_not_a_traceback(name: str, tmp_path: Path) -> None:
    queries = copy_frozen(tmp_path)
    (tmp_path / name).unlink()
    with pytest.raises(ComparisonError, match="cannot read"):
        Frozen(queries)


@pytest.mark.parametrize("text", ["{}", "[]", "not json", '{"files": [{"path": 1}]}'])
def test_a_manifest_that_is_not_the_expected_form_is_a_refusal(text: str, tmp_path: Path) -> None:
    queries = copy_frozen(tmp_path)
    (tmp_path / MANIFEST).write_text(text, encoding="utf-8")
    with pytest.raises(ComparisonError):
        Frozen(queries)


def test_a_manifest_with_other_constants_is_refused(tmp_path: Path) -> None:
    queries = copy_frozen(tmp_path)
    manifest = (tmp_path / MANIFEST).read_text(encoding="utf-8")
    assert '"m12-comparison-1"' in manifest
    (tmp_path / MANIFEST).write_text(
        manifest.replace('"m12-comparison-1"', '"another-seed"'), encoding="utf-8"
    )
    with pytest.raises(ComparisonError, match="constants differ"):
        Frozen(queries)


def test_a_copy_of_the_queries_under_another_name_is_not_the_frozen_set(tmp_path: Path) -> None:
    copy_frozen(tmp_path)
    other = tmp_path / "my-queries.json"
    shutil.copy(tmp_path / FROZEN_FILES[0], other)
    with pytest.raises(ComparisonError, match="not the frozen one"):
        Frozen(other)


def test_the_dataset_must_be_one_of_the_frozen_inputs_byte_for_byte(tmp_path: Path) -> None:
    frozen = Frozen(copy_frozen(tmp_path))
    golden = golden_eval.read_golden_file(DATASET)
    assert frozen.check_dataset(golden, DATASET) == (
        "ae07d426ab94868b38b3d429805dccf77b5a7a182ef6846c464deb2fa142f489"
    )
    changed = tmp_path / DATASET.name
    changed.write_bytes(DATASET.read_bytes() + b"\n")
    with pytest.raises(ComparisonError, match="not one of the frozen inputs"):
        frozen.check_dataset(golden, changed)


def test_the_resolution_is_asked_for_a_dataset_it_has_and_refuses_another() -> None:
    frozen = Frozen(EVALUATION_DIR / FROZEN_FILES[0])
    assert len(frozen.resolution_of("synthetic-seed1-6x4-noise0")) == 24
    with pytest.raises(ComparisonError, match="no entry for this dataset"):
        frozen.resolution_of("synthetic-seed9-1x1-noise0")


# --- the relevant passages ------------------------------------------------------------------------


UNIVERSE = [
    ("note-a", "p1", 0, 10),
    ("note-a", "p1", 10, 20),
    ("note-a", "p2", 0, 10),
    ("note-b", "p1", 5, 15),
]


def test_a_passage_is_relevant_when_it_lies_in_the_place_and_overlaps_a_quote() -> None:
    statements = {"edema": {("note-a", "p1"): [(8, 12)], ("note-b", "p1"): [(100, 110)]}}
    found = comparison.relevant_places("Edema", statements, UNIVERSE)
    # both pieces of note-a/p1 overlap (8, 12); note-b/p1 holds a quote no passage overlaps, so
    # the place has no relevant passage and is not a place of this query
    assert found == {("note-a", "p1"): [0, 1]}


def test_a_quote_that_only_touches_a_passage_does_not_overlap_it() -> None:
    statements = {"edema": {("note-a", "p1"): [(10, 12)]}}
    assert comparison.relevant_places("edema", statements, UNIVERSE) == {("note-a", "p1"): [1]}


def test_a_term_the_key_does_not_hold_has_no_relevant_place() -> None:
    assert (
        comparison.relevant_places("edema", {"fever": {("note-a", "p1"): [(0, 5)]}}, UNIVERSE) == {}
    )
