"""The integrity checks (M9, ADR-0022): what they find, what they never claim, and what they refuse.

Three things must hold. (1) On records written by the real pipeline, every check passes and looks at
the rows it should. (2) For every check, a database broken in the way that check is for is reported,
by that check, with the record that is wrong; the breakage is made the way a restore with triggers
off or a superuser's edit could make it, since the database refuses it otherwise. (3) A check that
cannot run is "not run", never a pass; a database that is not fully migrated is refused outright;
and a report holds codes, counts, and ids, never a word of the document.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.rows import DictRow

from medatlas.document.client.blob_store import BlobStore
from medatlas.platform import migrations
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.provenance.repo import integrity_repo
from medatlas.provenance.repo.integrity_repo import CheckSql
from medatlas.provenance.service import integrity_service
from medatlas.provenance.type.integrity import (
    CHECKS,
    NOT_COVERED,
    CheckDefinition,
    CheckResult,
    IntegrityReport,
)
from medatlas.subject.service import subject_service
from medatlas.verification.service import mapping_decision_service, verification_service
from medatlas.verification.type.mapping_decision import MappingDecisionRequest
from medatlas.verification.type.verification import DecisionRequest
from tests.db.extraction_helpers import facts_of
from tests.db.normalize_helpers import (
    SAMPLE,
    document_with_facts,
    load_terminology,
    mappings_of,
    queue_normalization,
    run_normalize,
)
from tests.db.normalize_helpers import answering as answers
from tests.db.provenance_helpers import SENTINEL_WORDS, Populated, an_id, populate, tamper

ADR = (
    Path(__file__).resolve().parents[3]
    / "docs"
    / "adr"
    / "0022-provenance-explorer-and-integrity-checks.md"
)
WEB_CHECKS = ADR.parents[2] / "web" / "src" / "modules" / "provenance" / "checks.ts"
GROUPS = {"quote", "references", "completeness", "state"}


def _by_code(report: IntegrityReport) -> dict[str, CheckResult]:
    return {check.code: check for check in report.checks}


# --- the catalog ----------------------------------------------------------------------------------


def test_every_check_has_a_unique_code_that_starts_with_its_group() -> None:
    codes = [definition.code for definition in CHECKS]
    assert len(codes) == len(set(codes)) == 21
    for definition in CHECKS:
        assert definition.code.split(".", 1)[0] == definition.group
        assert definition.group in GROUPS
    assert {definition.group for definition in CHECKS} == GROUPS


def test_every_check_has_its_sql_and_nothing_else_has() -> None:
    assert set(integrity_repo.CHECK_SQL) == {definition.code for definition in CHECKS}


def test_the_sql_only_reads() -> None:
    writes = re.compile(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|GRANT|COPY)\b", re.I)
    for code, sql in integrity_repo.CHECK_SQL.items():
        for text in (sql.examined, sql.violations):
            assert text.strip().upper().startswith("SELECT"), code
            assert ";" not in text, code
            assert not writes.search(text), code


def test_the_adr_lists_exactly_the_checks_the_code_has() -> None:
    listed = set(
        re.findall(
            r"^\| `((?:quote|references|completeness|state)\.[a-z_]+)` \|", ADR.read_text(), re.M
        )
    )
    assert listed == {definition.code for definition in CHECKS}


def test_the_web_app_lists_the_same_checks_in_the_same_order() -> None:
    """The interface has a title and a description for each code (compiled against the locale
    files), so a check added here without them there would be shown as a bare code."""
    listed = re.findall(
        r'^\s+"((?:quote|references|completeness|state)\.[a-z_]+)",$', WEB_CHECKS.read_text(), re.M
    )
    assert listed == [definition.code for definition in CHECKS]


# --- on records the pipeline wrote ----------------------------------------------------------------


def test_an_empty_database_passes_having_examined_nothing(db: Database) -> None:
    report = integrity_service.run_checks(db)
    assert report.status == "passed"
    assert report.exit_code == 0
    assert [check.code for check in report.checks] == [d.code for d in CHECKS]
    assert all(check.status == "passed" for check in report.checks)
    assert all(check.examined == 0 and check.violations == 0 for check in report.checks)
    assert report.not_covered == NOT_COVERED


def test_every_check_passes_on_records_written_by_the_pipeline(
    db: Database, store: BlobStore, conn: psycopg.Connection[DictRow]
) -> None:
    populate(db, store)
    report = integrity_service.run_checks(db)
    failing = {c.code: (c.violations, c.listed) for c in report.checks if c.status != "passed"}
    assert not failing, failing
    assert (report.status, report.exit_code) == ("passed", 0)

    def count(sql: str) -> int:
        row = conn.execute(sql).fetchone()
        assert row is not None
        return int(row["n"])

    # The checks look at what is there: their counts are the tables' own.
    examined = {check.code: check.examined for check in report.checks}
    assert examined["quote.span_text"] == count("SELECT count(*) AS n FROM source_span") > 0
    assert examined["references.evidence_targets"] == count(
        "SELECT count(*) AS n FROM evidence_link"
    )
    assert examined["references.segment_source"] == count("SELECT count(*) AS n FROM segment") > 0
    assert examined["references.invocation_targets"] == count(
        "SELECT count(*) AS n FROM ai_invocation"
    )
    assert examined["completeness.fact_support"] == count("SELECT count(*) AS n FROM fact") == 5
    assert examined["completeness.time_context"] == 4  # a condition is not read for a time
    assert examined["completeness.evidence_call"] == examined["references.evidence_targets"] > 5
    assert examined["state.latest_decision"] == 5
    assert examined["state.decision_chain"] == 4  # the procedure has no decision
    assert examined["state.correction_decision"] == 1  # only the observation was corrected
    assert examined["references.content_revision"] == 6  # five kinds, and the correction's content
    assert (
        examined["references.run_inputs"] == 2
    )  # the first extraction and the one by another model


def test_a_database_where_nobody_decided_passes_too(db: Database, store: BlobStore) -> None:
    populate(db, store, decide=False, corroborate=False)
    report = integrity_service.run_checks(db)
    assert report.status == "passed"
    assert _by_code(report)["state.decision_chain"].examined == 0


def test_mappings_and_their_decisions_do_not_disturb_the_checks_on_facts(
    db: Database, store: BlobStore
) -> None:
    """M7's mappings are not covered (ADR-0022, D3), and a decision about one has no fact."""
    load_terminology(db)
    document = document_with_facts(db, store)
    queue_normalization(db, document)
    run_normalize(db, answers({"SOB": (SAMPLE, "COND-DYSPNOEA")}))
    mappings = mappings_of(db, document)
    assert len(mappings) >= 2
    actor = get_actor()
    mapping_decision_service.decide(
        db, actor, mappings[0].id, MappingDecisionRequest(decision="verify")
    )
    mapping_decision_service.decide(
        db, actor, mappings[1].id, MappingDecisionRequest(decision="reject", reason="not this")
    )
    verification_service.decide(
        db, actor, facts_of(db, document)[0].id, DecisionRequest(decision="verify")
    )

    report = integrity_service.run_checks(db)

    assert report.status == "passed", [c.code for c in report.checks if c.status != "passed"]
    chain = _by_code(report)["state.decision_chain"]
    assert chain.examined == 1  # the one fact decision; the mapping decisions are not facts'
    assert "concept_mappings" in report.not_covered


# --- for each check, a database broken the way that check is for ----------------------------------


@dataclass(frozen=True)
class Ctx:
    db: Database
    conn: psycopg.Connection[DictRow]
    p: Populated


def _support_span(ctx: Ctx, fact_type: str) -> UUID:
    return an_id(
        ctx.conn,
        "SELECT source_span_id AS id FROM evidence_link WHERE fact_id = %s AND role = 'supports' "
        "AND processing_run_id = %s ORDER BY created_at, id LIMIT 1",
        ctx.p.facts[fact_type].id,
        ctx.p.producer_run.id,
    )


def _support_link(ctx: Ctx, fact_type: str) -> UUID:
    return an_id(
        ctx.conn,
        "SELECT id FROM evidence_link WHERE fact_id = %s AND role = 'supports' "
        "AND processing_run_id = %s",
        ctx.p.facts[fact_type].id,
        ctx.p.producer_run.id,
    )


def _decision(ctx: Ctx, fact_type: str, decision: str) -> UUID:
    return an_id(
        ctx.conn,
        "SELECT id FROM verification_decision WHERE fact_id = %s AND decision = %s",
        ctx.p.facts[fact_type].id,
        decision,
    )


def _quote(ctx: Ctx) -> list[UUID]:
    span = _support_span(ctx, "condition")
    tamper(ctx.conn, "UPDATE source_span SET quote = 'altered' WHERE id = %s", span)
    return [span]


def _evidence_targets(ctx: Ctx) -> list[UUID]:
    link = _support_link(ctx, "condition")
    tamper(
        ctx.conn, "UPDATE evidence_link SET source_span_id = gen_random_uuid() WHERE id = %s", link
    )
    return [link]


def _span_segment(ctx: Ctx) -> list[UUID]:
    span = _support_span(ctx, "event")
    tamper(ctx.conn, "UPDATE source_span SET segment_id = gen_random_uuid() WHERE id = %s", span)
    return [span]


def _segment_source(ctx: Ctx) -> list[UUID]:
    segment = an_id(
        ctx.conn,
        "SELECT s.segment_id AS id FROM source_span s WHERE s.id = %s",
        _support_span(ctx, "procedure"),
    )
    tamper(
        ctx.conn,
        "UPDATE segment SET document_version_id = gen_random_uuid() WHERE id = %s",
        segment,
    )
    return [segment]


def _run_inputs(ctx: Ctx) -> list[UUID]:
    run = ctx.p.producer_run.id
    tamper(
        ctx.conn, "UPDATE processing_run SET parent_run_id = gen_random_uuid() WHERE id = %s", run
    )
    return [run]


def _decision_targets(ctx: Ctx) -> list[UUID]:
    decision = _decision(ctx, "condition", "verify")
    tamper(
        ctx.conn, "UPDATE verification_decision SET revision_number = 99 WHERE id = %s", decision
    )
    return [decision]


def _revision_content(ctx: Ctx) -> list[UUID]:
    fact = ctx.p.facts["procedure"].id
    tamper(ctx.conn, "DELETE FROM fact_procedure WHERE fact_id = %s", fact)
    return [fact]


def _content_revision(ctx: Ctx) -> list[UUID]:
    fact = ctx.p.facts["procedure"].id
    tamper(ctx.conn, "DELETE FROM fact_revision WHERE fact_id = %s AND revision_number = 1", fact)
    return [fact]


def _invocation_targets(ctx: Ctx) -> list[UUID]:
    call = an_id(
        ctx.conn,
        "SELECT id FROM ai_invocation WHERE processing_run_id = %s ORDER BY created_at, id LIMIT 1",
        ctx.p.producer_run.id,
    )
    tamper(
        ctx.conn,
        "UPDATE ai_invocation SET prompt_version_id = gen_random_uuid() WHERE id = %s",
        call,
    )
    return [call]


def _unused_span(ctx: Ctx) -> list[UUID]:
    new = uuid4()
    tamper(
        ctx.conn,
        "INSERT INTO source_span (id, segment_id, start_offset, end_offset, quote) "
        "SELECT %s, g.id, 0, 1, substr(g.text, 1, 1) FROM segment g "
        "WHERE NOT EXISTS (SELECT 1 FROM source_span s WHERE s.segment_id = g.id "
        "AND s.start_offset = 0 AND s.end_offset = 1) ORDER BY g.id LIMIT 1",
        new,
    )
    return [new]


def _fact_producer(ctx: Ctx) -> list[UUID]:
    tamper(
        ctx.conn,
        "UPDATE processing_run SET status = 'failed', error_code = 'internal_error', "
        "proposals_accepted = NULL, proposals_corroborated = NULL, proposals_rejected = NULL "
        "WHERE id = %s",
        ctx.p.producer_run.id,
    )
    return [fact.id for fact in ctx.p.facts.values()]


def _first_revision(ctx: Ctx) -> list[UUID]:
    fact = ctx.p.facts["condition"].id
    tamper(
        ctx.conn,
        "UPDATE fact_revision SET created_by_run_id = %s "
        "WHERE fact_id = %s AND revision_number = 1",
        ctx.p.corroborating_run.id,
        fact,
    )
    return [fact]


def _fact_support(ctx: Ctx) -> list[UUID]:
    fact = ctx.p.facts["condition"].id
    tamper(
        ctx.conn,
        "DELETE FROM evidence_link WHERE fact_id = %s AND role = 'supports' "
        "AND processing_run_id = %s",
        fact,
        ctx.p.producer_run.id,
    )
    return [fact]


def _evidence_scope(ctx: Ctx) -> list[UUID]:
    other = subject_service.create_subject(ctx.db, display_label="SYN-0002").id
    fact = ctx.p.facts["event"].id
    tamper(ctx.conn, "UPDATE fact SET subject_id = %s WHERE id = %s", other, fact)
    links = ctx.conn.execute("SELECT id FROM evidence_link WHERE fact_id = %s", (fact,)).fetchall()
    return [UUID(str(link["id"])) for link in links]


def _evidence_call(ctx: Ctx) -> list[UUID]:
    tamper(
        ctx.conn,
        "UPDATE ai_invocation SET input_ids = '{}' WHERE processing_run_id = %s",
        ctx.p.producer_run.id,
    )
    return [_support_link(ctx, "condition")]


def _time_context(ctx: Ctx) -> list[UUID]:
    fact = ctx.p.facts["observation"].id
    tamper(ctx.conn, "DELETE FROM fact_temporal WHERE fact_id = %s", fact)
    return [fact]


def _latest_decision(ctx: Ctx) -> list[UUID]:
    fact = ctx.p.facts["condition"].id
    tamper(ctx.conn, "UPDATE fact SET verification_state = 'rejected' WHERE id = %s", fact)
    return [fact]


def _decision_chain(ctx: Ctx) -> list[UUID]:
    fact = ctx.p.facts["event"].id
    tamper(
        ctx.conn,
        "UPDATE verification_decision SET from_state = 'rejected' "
        "WHERE fact_id = %s AND decision = 'reopen'",
        fact,
    )
    return [fact]


def _revision_numbers(ctx: Ctx) -> list[UUID]:
    fact = ctx.p.facts["observation"].id
    tamper(
        ctx.conn,
        "UPDATE fact_revision SET revision_number = 3 WHERE fact_id = %s AND revision_number = 2",
        fact,
    )
    return [fact]


def _correction_decision(ctx: Ctx) -> list[UUID]:
    fact = ctx.p.facts["observation"].id
    tamper(
        ctx.conn,
        "DELETE FROM verification_decision WHERE fact_id = %s AND decision = 'correct'",
        fact,
    )
    return [fact]


def _payload(ctx: Ctx) -> list[UUID]:
    call = an_id(
        ctx.conn,
        "SELECT i.id FROM ai_invocation i JOIN ai_invocation_payload p ON p.invocation_id = i.id "
        "WHERE i.processing_run_id = %s AND i.payload_state = 'retained' "
        "ORDER BY i.created_at, i.id LIMIT 1",
        ctx.p.producer_run.id,
    )
    tamper(ctx.conn, "DELETE FROM ai_invocation_payload WHERE invocation_id = %s", call)
    return [call]


# A way to break each check, returning the records that must be reported.
BREAKAGES: dict[str, Callable[[Ctx], list[UUID]]] = {
    "quote.span_text": _quote,
    "references.evidence_targets": _evidence_targets,
    "references.span_segment": _span_segment,
    "references.segment_source": _segment_source,
    "references.run_inputs": _run_inputs,
    "references.decision_targets": _decision_targets,
    "references.revision_content": _revision_content,
    "references.content_revision": _content_revision,
    "references.invocation_targets": _invocation_targets,
    "references.unused_span": _unused_span,
    "completeness.fact_producer": _fact_producer,
    "completeness.first_revision": _first_revision,
    "completeness.fact_support": _fact_support,
    "completeness.evidence_scope": _evidence_scope,
    "completeness.evidence_call": _evidence_call,
    "completeness.time_context": _time_context,
    "state.latest_decision": _latest_decision,
    "state.decision_chain": _decision_chain,
    "state.revision_numbers": _revision_numbers,
    "state.correction_decision": _correction_decision,
    "state.payload": _payload,
}


def test_every_check_has_a_breakage_that_proves_it() -> None:
    assert set(BREAKAGES) == {definition.code for definition in CHECKS}


@pytest.mark.parametrize("definition", CHECKS, ids=lambda d: d.code)
def test_a_check_reports_the_record_it_is_for(
    definition: CheckDefinition,
    db: Database,
    store: BlobStore,
    conn: psycopg.Connection[DictRow],
) -> None:
    populated = populate(db, store)
    assert integrity_service.run_checks(db).status == "passed"
    expected = BREAKAGES[definition.code](Ctx(db, conn, populated))

    report = integrity_service.run_checks(db)

    result = _by_code(report)[definition.code]
    assert result.status == "failed"
    assert result.violations >= len(expected)
    assert set(expected) <= {violation.record_id for violation in result.listed}
    assert {violation.record_kind for violation in result.listed} == {definition.record_kind}
    assert (report.status, report.exit_code) == ("failed", 1)


def test_the_count_is_complete_and_only_the_listing_is_capped(
    db: Database, store: BlobStore, conn: psycopg.Connection[DictRow]
) -> None:
    populated = populate(db, store)
    _evidence_call(Ctx(db, conn, populated))  # every link of the first run now has no call
    everything = _by_code(integrity_service.run_checks(db, limit=100))["completeness.evidence_call"]
    assert everything.violations > 2
    assert len(everything.listed) == everything.violations

    capped = _by_code(integrity_service.run_checks(db, limit=2))["completeness.evidence_call"]
    assert capped.violations == everything.violations
    assert len(capped.listed) == 2

    none_listed = _by_code(integrity_service.run_checks(db, limit=0))["completeness.evidence_call"]
    assert (none_listed.violations, none_listed.listed) == (everything.violations, ())
    # The cap is stable: the same records come first each time.
    assert (
        capped.listed
        == _by_code(integrity_service.run_checks(db, limit=2))["completeness.evidence_call"].listed
    )


# --- a report holds no words from the document ----------------------------------------------------


def test_a_report_about_a_broken_database_holds_no_words_of_the_document(
    db: Database, store: BlobStore, conn: psycopg.Connection[DictRow]
) -> None:
    populated = populate(db, store)
    _quote(Ctx(db, conn, populated))
    _evidence_call(Ctx(db, conn, populated))
    _decision_chain(Ctx(db, conn, populated))
    report = integrity_service.run_checks(db, limit=100)
    assert report.status == "failed"
    text = repr(report)
    for word in (*SENTINEL_WORDS, "altered", "Hb", "Not this subject"):
        assert word not in text


# --- a check that cannot run is not a pass --------------------------------------------------------


def test_a_check_that_fails_is_not_run_and_the_others_still_run(
    db: Database, store: BlobStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    populate(db, store)
    broken = CheckSql(
        examined="SELECT count(*) AS n FROM a_table_that_is_not_there",
        violations="SELECT NULL::uuid AS record_id, NULL::uuid AS fact_id",
    )
    monkeypatch.setitem(integrity_repo.CHECK_SQL, "state.payload", broken)
    report = integrity_service.run_checks(db)
    results = _by_code(report)
    assert results["state.payload"].status == "not_run"
    assert results["state.payload"].not_run_reason == "check_failed"
    assert (results["state.payload"].examined, results["state.payload"].violations) == (0, 0)
    assert all(r.status == "passed" for code, r in results.items() if code != "state.payload")
    assert report.status == "not_run"  # nothing was found, and something was not checked
    assert report.exit_code == 2


def test_a_check_that_times_out_is_not_run(
    db: Database, store: BlobStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    populate(db, store)
    slow = CheckSql(
        examined="SELECT pg_sleep(5), 1 AS n",
        violations="SELECT NULL::uuid AS record_id, NULL::uuid AS fact_id",
    )
    monkeypatch.setitem(integrity_repo.CHECK_SQL, "quote.span_text", slow)
    report = integrity_service.run_checks(db, statement_timeout_ms=200)
    results = _by_code(report)
    assert results["quote.span_text"].status == "not_run"
    assert results["quote.span_text"].not_run_reason == "timed_out"
    assert results["references.span_segment"].status == "passed"  # the next check still ran
    assert (report.status, report.exit_code) == ("not_run", 2)


def test_a_violation_outranks_a_check_that_did_not_run(
    db: Database,
    store: BlobStore,
    conn: psycopg.Connection[DictRow],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    populated = populate(db, store)
    _quote(Ctx(db, conn, populated))
    broken = CheckSql(
        examined="SELECT count(*) AS n FROM a_table_that_is_not_there",
        violations="SELECT NULL::uuid AS record_id, NULL::uuid AS fact_id",
    )
    monkeypatch.setitem(integrity_repo.CHECK_SQL, "state.payload", broken)
    report = integrity_service.run_checks(db)
    assert (report.status, report.exit_code) == ("failed", 1)
    assert _by_code(report)["state.payload"].status == "not_run"


# --- a schema that is not ready is refused, and the checks cannot write ---------------------------


def test_nothing_runs_when_a_migration_is_not_applied(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    def must_not_run(*_: object, **__: object) -> int:
        raise AssertionError("a check ran against a schema that is not up to date")

    monkeypatch.setattr(integrity_repo, "count_examined", must_not_run)
    with pytest.raises(AppError) as refused:
        integrity_service.run_checks(
            db, expected_migrations=[*migrations.available_ids(), "9999_x"]
        )
    assert (refused.value.code, refused.value.status_code) == ("schema_out_of_date", 503)


def test_nothing_runs_on_a_database_with_no_migrations(empty_database_url: str) -> None:
    empty = Database(empty_database_url, max_size=2)
    empty.open()
    try:
        with pytest.raises(AppError) as refused:
            integrity_service.run_checks(empty)
    finally:
        empty.close()
    assert refused.value.code == "schema_out_of_date"


def test_the_checks_run_in_one_read_only_snapshot(db: Database) -> None:
    with db.transaction() as conn:
        integrity_repo.begin_snapshot(conn, statement_timeout_ms=1000)
        assert conn.execute("SHOW transaction_read_only").fetchone() == {
            "transaction_read_only": "on"
        }
        assert conn.execute("SHOW transaction_isolation").fetchone() == {
            "transaction_isolation": "repeatable read"
        }
        assert conn.execute("SHOW statement_timeout").fetchone() == {"statement_timeout": "1s"}
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            conn.execute("CREATE TABLE should_not_exist (id integer)")
