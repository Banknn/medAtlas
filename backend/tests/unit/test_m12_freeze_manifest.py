"""The freeze of the M12 comparison set: the files are the ones the manifest names (record 6.40).

A frozen file is never edited. This test recomputes the SHA-256 of every file the manifest lists,
and fails on a difference, so a change to a frozen query, to the specification, to the resolution,
to a dataset, or to a script it names is noticed and has to be made as a new version. It also checks
that the frozen queries are those of the draft, that the resolution can be made again from the
frozen inputs and comes out the same, and that the manifest says what the freeze did not do. It
reads the two committed datasets and nothing else; no database, model, or network is used.
"""

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[3]
EVALUATION = REPO / "backend" / "fixtures" / "evaluation"
MANIFEST = EVALUATION / "m12-comparison-freeze-manifest.json"
manifest: dict[str, Any] = json.loads(MANIFEST.read_text(encoding="utf-8"))


def sha256_of(path: str) -> str:
    return hashlib.sha256((REPO / path).read_bytes()).hexdigest()


def _resolver() -> ModuleType:
    script = REPO / "backend" / "scripts" / "m12_resolve_comparison_set.py"
    spec = importlib.util.spec_from_file_location("m12_resolve_comparison_set", script)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their own module up by name
    spec.loader.exec_module(module)
    return module


def listed() -> list[tuple[str, str]]:
    """Every (path, SHA-256) the manifest records, whatever its kind."""
    found = [(entry["path"], entry["sha256"]) for entry in manifest["files"]]
    found += [(entry["path"], entry["sha256"]) for entry in manifest["inputs"]["datasets"]]
    found += [(entry["path"], entry["sha256"]) for entry in manifest["tools"].values()]
    reports = manifest["evidence"]["evaluation_of_2026-11-03"]["reports_file"]
    return [*found, (reports["path"], reports["sha256"])]


@pytest.mark.parametrize(("path", "recorded"), listed())
def test_every_file_of_the_freeze_has_the_hash_the_manifest_records(
    path: str, recorded: str
) -> None:
    assert len(recorded) == 64
    assert sha256_of(path) == recorded, f"{path} changed: a frozen file is replaced, not edited"


def test_the_manifest_does_not_list_itself_and_says_the_comparison_was_not_run() -> None:
    assert all("freeze-manifest" not in path for path, _ in listed())
    assert manifest["comparison_run"] is False
    assert any("no code" in line for line in manifest["not_done"])
    assert manifest["tools"]["t7_script"]["output_recorded_in_the_repository"] is False


def test_the_frozen_queries_are_the_queries_of_the_draft() -> None:
    draft = json.loads((EVALUATION / "m12-comparison-queries-v0-draft.json").read_text("utf-8"))
    frozen = json.loads((EVALUATION / "m12-comparison-queries-v1.json").read_text("utf-8"))
    assert frozen["queries"] == draft["queries"]
    assert frozen["classes"] == draft["classes"]
    assert (frozen["version"], draft["version"]) == (1, 0)
    assert len(frozen["queries"]) == 24
    assert frozen["specification"] == "m12-comparison-specification-v1.md"


def test_the_parameters_are_the_ones_the_frozen_specification_states() -> None:
    spec = (EVALUATION / "m12-comparison-specification-v1.md").read_text(encoding="utf-8")
    parameters = manifest["parameters"]
    assert f"`{parameters['domain']}`" in spec
    assert f"`{parameters['seed']}`" in spec
    assert f"*K* = {parameters['k_permutations']:,}" in spec
    assert parameters["percentiles"] == [2.5, 97.5]
    assert parameters["cutoffs"] == [1, 5, 10]
    assert (parameters["fusion_constant"], parameters["fusion_depth"]) == (60, 100)
    assert "FROZEN" in spec.splitlines()[0]


def test_the_resolution_was_made_from_these_queries_and_these_datasets() -> None:
    resolution = json.loads((EVALUATION / "m12-comparison-resolution-v1.json").read_text("utf-8"))
    by_path = dict(listed())
    queries = "backend/fixtures/evaluation/m12-comparison-queries-v1.json"
    assert resolution["queries_sha256"] == by_path[queries]
    assert [d["dataset_sha256"] for d in resolution["datasets"]] == [
        d["sha256"] for d in manifest["inputs"]["datasets"]
    ]
    assert [(d["dataset"], d["passages"]) for d in resolution["datasets"]] == [
        (d["name"], d["passages"]) for d in manifest["inputs"]["datasets"]
    ]


def test_the_resolution_can_be_made_again_from_the_frozen_inputs_and_is_the_same() -> None:
    resolver = _resolver()
    again = resolver.resolve(
        EVALUATION / "m12-comparison-queries-v1.json",
        [REPO / d["path"] for d in manifest["inputs"]["datasets"]],
    )
    stored = json.loads((EVALUATION / "m12-comparison-resolution-v1.json").read_text("utf-8"))
    assert json.loads(json.dumps(again)) == stored


def test_the_resolution_drops_nothing_silently_and_the_absent_concepts_are_absent() -> None:
    resolution = json.loads((EVALUATION / "m12-comparison-resolution-v1.json").read_text("utf-8"))
    for dataset in resolution["datasets"]:
        assert len(dataset["queries"]) == 24
        for item in dataset["queries"]:
            if item["class"] == "absent_concept":
                assert item["passages_holding_the_words"] == 0, (dataset["dataset"], item["id"])
            else:
                assert item["dropped"] == (item["places"] == 0)  # dropped means no relevant place
                assert item["relevant_passages"] >= item["places"]
