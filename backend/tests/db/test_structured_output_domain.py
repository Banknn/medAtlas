"""A call made for a run, and a reply whose proposals the calling module checks itself.

`domain_check` is how a module that owns domain rules (extraction) says which proposals of a valid
reply it rejects, without the `ai` module knowing any domain (ADR-0014; ROADMAP clarification of
2026-10-13).
"""

import pytest

from medatlas.ai.client.fake_provider import FakeProvider
from medatlas.ai.service import invocation_service, structured_output
from medatlas.ai.type.invocation import ProposalRejection
from medatlas.document.client.blob_store import BlobStore
from medatlas.platform.db import Database
from medatlas.processing.type.run import ProcessingRun, RunAbandonedError
from tests.ai_support import ECHO, GOOD_JSON, Answer, completion, key
from tests.db.processing_helpers import queue_extract

# The extract run these tests make calls for was queued for provider "replay".
PROVIDER = "replay"
BAD_THEN_GOOD = {
    key("pears"): [completion("not json at all")],
    key("pears", after=("json_invalid",)): [completion(GOOD_JSON)],
}


def run_for(db: Database, store: BlobStore) -> ProcessingRun:
    return queue_extract(db, store)


def reject_everything(value: Answer) -> list[ProposalRejection]:
    return [
        ProposalRejection(0, "evidence", "quote_not_found"),
        ProposalRejection(2, "domain", "value_not_in_quote"),
        ProposalRejection(3, "evidence", "quote_not_found"),
    ]


# --- the run link -------------------------------------------------------------------------------


def test_a_call_made_for_a_run_records_which_run(db: Database, store: BlobStore) -> None:
    run = run_for(db, store)
    result = structured_output.generate(
        db,
        FakeProvider({key("pears"): [completion()]}, name=PROVIDER),
        ECHO,
        {"topic": "pears"},
        processing_run_id=run.id,
    )
    assert result.final.processing_run_id == run.id
    assert invocation_service.get_invocation(db, result.final.id).processing_run_id == run.id


def test_every_attempt_of_a_retried_call_is_recorded_against_the_run(
    db: Database, store: BlobStore
) -> None:
    run = run_for(db, store)
    result = structured_output.generate(
        db,
        FakeProvider(BAD_THEN_GOOD, name=PROVIDER),
        ECHO,
        {"topic": "pears"},
        processing_run_id=run.id,
    )
    assert [i.processing_run_id for i in result.invocations] == [run.id, run.id]


def test_a_call_for_a_run_that_uses_another_provider_is_refused_by_the_database(
    db: Database, store: BlobStore
) -> None:
    run = run_for(db, store)
    with pytest.raises(Exception, match="provider of the run"):
        structured_output.generate(
            db,
            FakeProvider({key("pears"): [completion()]}, name="fake"),
            ECHO,
            {"topic": "pears"},
            processing_run_id=run.id,
        )


def test_a_call_made_outside_a_run_has_no_run(db: Database) -> None:
    result = structured_output.generate(
        db, FakeProvider({key("pears"): [completion()]}), ECHO, {"topic": "pears"}
    )
    assert result.final.processing_run_id is None


# --- the calling module's own checks ------------------------------------------------------------


def test_a_reply_with_rejected_proposals_is_domain_invalid_and_says_which(
    db: Database, store: BlobStore
) -> None:
    run = run_for(db, store)
    provider = FakeProvider({key("pears"): [completion()]}, name=PROVIDER)
    result = structured_output.generate(
        db,
        provider,
        ECHO,
        {"topic": "pears"},
        processing_run_id=run.id,
        domain_check=reject_everything,
    )
    assert result.outcome == "domain_invalid"
    assert result.final.reason_codes == (
        "quote_not_found",
        "value_not_in_quote",
    )  # distinct, sorted
    assert result.value == Answer(value=3, label="three")  # the validated reply is still returned
    assert result.rejections == tuple(reject_everything(result.value))
    assert invocation_service.list_rejections(db, result.final.id) == list(result.rejections)
    assert len(provider.requests) == 1  # a rejected proposal would be rejected again: no retry


def test_the_raw_reply_of_a_domain_invalid_call_is_kept_like_any_other(
    db: Database, store: BlobStore
) -> None:
    run = run_for(db, store)
    result = structured_output.generate(
        db,
        FakeProvider({key("pears"): [completion()]}, name=PROVIDER),
        ECHO,
        {"topic": "pears"},
        processing_run_id=run.id,
        domain_check=reject_everything,
    )
    payload = invocation_service.get_payload(db, result.final.id)
    assert payload is not None
    assert payload.raw_output == GOOD_JSON
    assert result.final.output_hash is not None


def test_a_reply_nothing_in_which_is_rejected_is_ok(db: Database) -> None:
    result = structured_output.generate(
        db,
        FakeProvider({key("pears"): [completion()]}),
        ECHO,
        {"topic": "pears"},
        domain_check=lambda value: [],
    )
    assert (result.outcome, result.rejections) == ("ok", ())
    assert result.final.reason_codes == ()


def test_the_check_is_given_the_validated_value_and_only_that(db: Database) -> None:
    seen: list[Answer] = []

    def check(value: Answer) -> list[ProposalRejection]:
        seen.append(value)
        return []

    structured_output.generate(
        db,
        FakeProvider({key("pears"): [completion()]}),
        ECHO,
        {"topic": "pears"},
        domain_check=check,
    )
    assert seen == [Answer(value=3, label="three")]


def test_the_check_is_not_run_on_a_reply_that_failed_earlier_checks(db: Database) -> None:
    called: list[str] = []

    def check(value: Answer) -> list[ProposalRejection]:
        called.append("called")
        return []

    structured_output.generate(
        db,
        FakeProvider(
            {
                key("pears"): [completion("nope")],
                key("pears", after=("json_invalid",)): [completion("nope")],
            }
        ),
        ECHO,
        {"topic": "pears"},
        domain_check=check,
    )
    assert called == []


def test_the_check_runs_with_no_transaction_open(db: Database) -> None:
    from medatlas.platform.db import assert_no_transaction_open

    def check(value: Answer) -> list[ProposalRejection]:
        assert_no_transaction_open("a domain check")
        return []

    structured_output.generate(
        db,
        FakeProvider({key("pears"): [completion()]}),
        ECHO,
        {"topic": "pears"},
        domain_check=check,
    )


def test_a_rejection_reason_that_is_not_a_code_is_refused_before_anything_is_recorded(
    db: Database,
) -> None:
    def check(value: Answer) -> list[ProposalRejection]:
        return [ProposalRejection(0, "domain", "the quote said SENTINEL-TEXT")]

    with pytest.raises(ValueError, match="short lowercase code"):
        structured_output.generate(
            db,
            FakeProvider({key("pears"): [completion()]}),
            ECHO,
            {"topic": "pears"},
            domain_check=check,
        )
    with db.transaction() as conn:
        row = conn.execute("SELECT count(*) AS n FROM ai_invocation").fetchone()
    assert row == {"n": 0}


# --- the hook that lets a stage say it is alive -------------------------------------------------


def test_before_call_runs_before_every_model_call_including_a_retry(db: Database) -> None:
    order: list[str] = []
    provider = FakeProvider(BAD_THEN_GOOD)
    original = provider.generate_structured

    def traced(request):  # type: ignore[no-untyped-def]
        order.append("call")
        return original(request)

    provider.generate_structured = traced  # type: ignore[method-assign]
    structured_output.generate(
        db, provider, ECHO, {"topic": "pears"}, before_call=lambda: order.append("before")
    )
    assert order == ["before", "call", "before", "call"]


def test_a_before_call_that_raises_stops_the_call_from_being_made(db: Database) -> None:
    provider = FakeProvider({key("pears"): [completion()]})

    def abandoned() -> None:
        raise RunAbandonedError

    with pytest.raises(RunAbandonedError):
        structured_output.generate(db, provider, ECHO, {"topic": "pears"}, before_call=abandoned)
    assert provider.requests == []
