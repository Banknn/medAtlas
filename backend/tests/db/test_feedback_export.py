"""Reviewer decisions exported as labelled cases (ROADMAP M6), and the command that writes them.

The export is data for evaluation. It must say what the model proposed and what the reviewer
decided and why, include only facts a person settled, come out the same every time, never
overwrite a file, and never leave a document's words anywhere but the file it was asked to write.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from medatlas.__main__ import main
from medatlas.document.client.blob_store import BlobStore
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.verification.service import feedback_service, verification_service
from medatlas.verification.type.verification import DecisionRequest
from tests.db.extraction_helpers import facts_of, parsed_document, queue_extraction, run_extract
from tests.db.test_verification_service import (
    ALL_KINDS,
    NOTE,
    Scene,
)
from tests.extraction_support import always


@pytest.fixture
def decided(db: Database, store: BlobStore) -> Scene:
    document = parsed_document(db, store, NOTE)
    queue_extraction(db, document)
    run_extract(db, always(ALL_KINDS))
    scene = Scene(db, document)
    actor = get_actor()

    def decide(fact_type: str, text: str | None, **request: Any) -> None:
        fact = scene.fact(fact_type, text=text)
        verification_service.decide(db, actor, fact.id, DecisionRequest(**request))

    decide("condition", "type 2 diabetes mellitus", decision="verify")
    decide("condition", "hypertension", decision="reject", reason="Only a possibility")
    decide(
        "observation",
        None,
        decision="correct",
        reason="Misread",
        correction={
            "fact_type": "observation",
            "name": "Haemoglobin",
            "value_text": "119",
            "unit": "g/L",
            "polarity": "affirmed",
            "experiencer": "subject",
            "modality": "actual",
            "certainty": "stated",
        },
    )
    return scene  # the medication statement is left unverified


def test_only_facts_a_person_settled_are_exported_each_with_its_label(decided: Scene) -> None:
    export = feedback_service.build(decided.db)
    assert export["case_count"] == 3 == len(export["cases"])
    labels = {c["fact_id"]: c["label"] for c in export["cases"]}
    by_type = {c["fact_type"]: c for c in export["cases"] if c["fact_type"] != "condition"}
    assert sorted(labels.values()) == ["corrected", "rejected", "verified"]
    assert "medication_statement" not in by_type  # unverified: no label yet


def test_a_correction_exports_the_original_and_the_final_side_by_side(decided: Scene) -> None:
    case = next(c for c in feedback_service.build(decided.db)["cases"] if c["label"] == "corrected")
    assert case["fact_type"] == "observation"
    assert case["original"]["value_text"] == "118"
    assert case["final"]["value_text"] == "119"
    assert case["original"]["name"] == case["final"]["name"] == "Haemoglobin"
    assert (case["time"]["basis"], case["time"]["start"]) == ("stated_date", "2024-03-04")
    assert case["evidence"]["quote"] == "Haemoglobin 118 g/L"
    assert case["evidence"]["segment_text"].startswith("Haemoglobin 118 g/L was measured")
    assert case["extracted_by"]["component"] == "extract_facts 2"
    assert case["extracted_by"]["prompt"] == {"name": "extract_facts", "version": 2}
    assert case["extracted_by"]["provider"]
    assert case["extracted_by"]["model"]
    assert [d["decision"] for d in case["decisions"]] == ["correct"]
    decision = case["decisions"][0]
    assert (decision["reviewer"], decision["reason"], decision["revision"]) == (
        "Local user",
        "Misread",
        2,
    )


def test_a_rejection_and_a_verification_keep_what_the_model_proposed(decided: Scene) -> None:
    cases = {c["label"]: c for c in feedback_service.build(decided.db)["cases"]}
    rejected = cases["rejected"]
    assert rejected["original"] == rejected["final"]
    assert rejected["original"]["condition_text"] == "hypertension"
    assert rejected["original"]["certainty"] == "hedged"
    assert rejected["decisions"][0]["reason"] == "Only a possibility"
    assert cases["verified"]["decisions"][0]["reason"] is None
    assert cases["rejected"]["time"] is None  # a condition has no time


def test_a_reopened_fact_has_lost_its_label_and_is_not_exported(decided: Scene) -> None:
    fact = decided.fact("condition", text="type 2 diabetes mellitus")
    verification_service.decide(
        decided.db,
        get_actor(),
        fact.id,
        DecisionRequest(decision="reopen", expected_decision_number=1),
    )
    labels = [c["label"] for c in feedback_service.build(decided.db)["cases"]]
    assert sorted(labels) == ["corrected", "rejected"]


def test_the_same_decisions_always_give_the_same_file(decided: Scene) -> None:
    first = json.dumps(feedback_service.build(decided.db), sort_keys=False)
    assert first == json.dumps(feedback_service.build(decided.db), sort_keys=False)


def test_the_export_says_it_is_synthetic_and_what_it_is(decided: Scene) -> None:
    export = feedback_service.build(decided.db)
    assert (export["synthetic"], export["format"], export["version"]) == (
        True,
        "reviewer-feedback",
        1,
    )
    assert {c["subject"] for c in export["cases"]} == {"SYN-0001"}  # a pseudonym, never a name


def test_nothing_settled_gives_an_empty_but_valid_export(db: Database, store: BlobStore) -> None:
    document = parsed_document(db, store, NOTE)
    queue_extraction(db, document)
    run_extract(db, always(ALL_KINDS))
    assert len(facts_of(db, document)) == 4
    export = feedback_service.build(db)
    assert (export["case_count"], export["cases"]) == (0, [])


# --- the command ---------------------------------------------------------------------------------


@pytest.fixture
def cli_env(monkeypatch: pytest.MonkeyPatch, writable_database_url: str) -> None:
    monkeypatch.setenv("MEDATLAS_DATABASE_URL", writable_database_url)


def test_the_command_writes_a_new_file_and_prints_only_a_count(
    decided: Scene, cli_env: None, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "feedback.json"
    assert main(["review", "export", "--output", str(target)]) == 0
    out = capsys.readouterr().out
    assert out.strip() == f"wrote 3 labelled case(s) to {target}"
    assert "Haemoglobin" not in out  # the words stay in the file
    assert "hypertension" not in out
    written = json.loads(target.read_text(encoding="utf-8"))
    assert (written["case_count"], written["synthetic"]) == (3, True)


def test_the_command_never_overwrites_a_file(
    decided: Scene, cli_env: None, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "feedback.json"
    target.write_text("keep me", encoding="utf-8")
    assert main(["review", "export", "--output", str(target)]) == 1
    assert target.read_text(encoding="utf-8") == "keep me"
    assert "already exists" in capsys.readouterr().err
