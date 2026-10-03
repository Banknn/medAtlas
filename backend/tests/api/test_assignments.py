"""Subject assignment follows ADR-0005: explicit, recorded, and never inferred."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from medatlas.platform.actor import LOCAL_USER_ID
from tests.api.helpers import API, assign, create_subject, created_document, history


def _get(client: TestClient, document_id: str) -> dict[str, object]:
    document: dict[str, object] = client.get(f"{API}/documents/{document_id}").json()
    return document


def test_an_unassigned_document_can_be_assigned_and_it_is_recorded(app_client: TestClient) -> None:
    subject = create_subject(app_client, "SYN-0001")
    document = created_document(app_client)

    response = assign(app_client, document["id"], subject["id"], reason="  Header names SYN-0001 ")
    assert response.status_code == 201
    entry = response.json()
    assert entry["action"] == "assign"
    assert entry["previous_subject_id"] is None
    assert entry["subject_id"] == subject["id"]
    assert entry["subject_display_label"] == "SYN-0001"
    assert entry["previous_subject_display_label"] is None
    assert entry["assigned_by"] == str(LOCAL_USER_ID)
    assert entry["reason"] == "Header names SYN-0001"
    assert entry["assigned_at"].endswith("Z")

    updated = _get(app_client, document["id"])
    assert updated["subject_state"] == "assigned"
    assert updated["subject_id"] == subject["id"]
    assert updated["subject_display_label"] == "SYN-0001"
    assert history(app_client, document["id"]) == [entry]


def test_assigning_needs_no_reason(app_client: TestClient) -> None:
    subject = create_subject(app_client)
    document = created_document(app_client)
    response = assign(app_client, document["id"], subject["id"])
    assert response.status_code == 201
    assert response.json()["reason"] is None


def test_an_already_assigned_document_cannot_be_assigned_again(app_client: TestClient) -> None:
    first, second = create_subject(app_client, "SYN-A"), create_subject(app_client, "SYN-B")
    document = created_document(app_client)
    assert assign(app_client, document["id"], first["id"]).status_code == 201

    response = assign(app_client, document["id"], second["id"])
    assert response.status_code == 409
    assert response.json()["code"] == "document_already_assigned"
    assert _get(app_client, document["id"])["subject_id"] == first["id"]  # unchanged
    assert len(history(app_client, document["id"])) == 1  # and nothing was recorded


def test_assigning_to_a_subject_that_does_not_exist_is_refused(app_client: TestClient) -> None:
    document = created_document(app_client)
    response = assign(app_client, document["id"], str(uuid4()))
    assert response.status_code == 422
    assert response.json()["code"] == "subject_not_found"
    assert _get(app_client, document["id"])["subject_state"] == "unassigned"
    assert history(app_client, document["id"]) == []


def test_an_unknown_document_cannot_be_assigned(app_client: TestClient) -> None:
    subject = create_subject(app_client)
    response = assign(app_client, str(uuid4()), subject["id"])
    assert response.status_code == 404
    assert response.json()["code"] == "document_not_found"


@pytest.mark.parametrize("action", ["suggest", "unassign", ""])
def test_only_assign_and_reassign_exist(app_client: TestClient, action: str) -> None:
    subject = create_subject(app_client)
    document = created_document(app_client)
    response = assign(app_client, document["id"], subject["id"], action=action)
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_a_reassignment_changes_the_subject_and_keeps_the_whole_history(
    app_client: TestClient,
) -> None:
    wrong, right = create_subject(app_client, "SYN-WRONG"), create_subject(app_client, "SYN-RIGHT")
    document = created_document(app_client, subject_id=wrong["id"])  # assigned at upload

    response = assign(
        app_client,
        document["id"],
        right["id"],
        action="reassign",
        reason="Assigned to the wrong subject at upload",
    )
    assert response.status_code == 201
    entry = response.json()
    assert entry["action"] == "reassign"
    assert entry["previous_subject_id"] == wrong["id"]
    assert entry["previous_subject_display_label"] == "SYN-WRONG"
    assert entry["subject_id"] == right["id"]
    assert entry["subject_display_label"] == "SYN-RIGHT"
    assert entry["reason"] == "Assigned to the wrong subject at upload"

    updated = _get(app_client, document["id"])
    assert updated["subject_id"] == right["id"]
    assert updated["subject_display_label"] == "SYN-RIGHT"

    # Oldest first: who it was first assigned to is not lost.
    assert [(e["action"], e["subject_id"]) for e in history(app_client, document["id"])] == [
        ("assign", wrong["id"]),
        ("reassign", right["id"]),
    ]


@pytest.mark.parametrize("reason", [None, "", "   "])
def test_a_reassignment_without_a_reason_is_refused(
    app_client: TestClient, reason: str | None
) -> None:
    first, second = create_subject(app_client, "SYN-A"), create_subject(app_client, "SYN-B")
    document = created_document(app_client, subject_id=first["id"])
    response = assign(app_client, document["id"], second["id"], action="reassign", reason=reason)
    assert response.status_code == 422
    assert response.json()["code"] == "reason_required"
    assert _get(app_client, document["id"])["subject_id"] == first["id"]
    assert len(history(app_client, document["id"])) == 1


def test_an_unassigned_document_cannot_be_reassigned(app_client: TestClient) -> None:
    subject = create_subject(app_client)
    document = created_document(app_client)
    response = assign(app_client, document["id"], subject["id"], action="reassign", reason="why")
    assert response.status_code == 409
    assert response.json()["code"] == "document_not_assigned"


def test_reassigning_to_the_same_subject_is_refused(app_client: TestClient) -> None:
    subject = create_subject(app_client)
    document = created_document(app_client, subject_id=subject["id"])
    response = assign(app_client, document["id"], subject["id"], action="reassign", reason="why")
    assert response.status_code == 409
    assert response.json()["code"] == "subject_unchanged"


def test_there_is_no_way_to_return_a_document_to_unassigned(app_client: TestClient) -> None:
    """ADR-0005: returning to unassigned is unsupported. No endpoint or action allows it."""
    subject = create_subject(app_client)
    document = created_document(app_client, subject_id=subject["id"])
    for method in ("put", "patch", "delete"):
        response = getattr(app_client, method)(f"{API}/documents/{document['id']}")
        assert response.status_code == 405
    assert _get(app_client, document["id"])["subject_state"] == "assigned"


def test_a_new_version_does_not_change_who_the_document_belongs_to(app_client: TestClient) -> None:
    from tests.api.helpers import upload_version

    subject = create_subject(app_client)
    document = created_document(app_client, subject_id=subject["id"])
    upload_version(app_client, document["id"], b"a new version")
    assert _get(app_client, document["id"])["subject_id"] == subject["id"]
    assert len(history(app_client, document["id"])) == 1
