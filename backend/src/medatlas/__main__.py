"""Command line entry point: ``python -m medatlas COMMAND`` (``--help`` lists the commands)."""

import argparse
import signal
import sys
import threading
from datetime import timedelta
from pathlib import Path
from types import FrameType
from typing import Any
from uuid import UUID

import psycopg
import uvicorn
from psycopg_pool import PoolTimeout

from medatlas.ai.client.anthropic_provider import AnthropicConfigError, AnthropicProvider
from medatlas.ai.client.fake_embedder import FakeEmbedder
from medatlas.ai.client.replay_provider import RecordingFileError, ReplayProvider
from medatlas.ai.service import invocation_service
from medatlas.ai.type.prompt import PromptChangedError
from medatlas.ai.type.provider import Provider
from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import parse_service
from medatlas.evaluation.service import (
    comparison,
    dataset_service,
    eval_service,
    retrieval_eval,
    smoke_task,
)
from medatlas.evaluation.type.comparison import ComparisonError
from medatlas.evaluation.type.evaluation import DatasetChangedError, DatasetFileError
from medatlas.evaluation.type.retrieval import METHODS, Method, RetrievalEvalError
from medatlas.extraction.service import extract_stage, golden_eval, mapping_eval, normalize_stage
from medatlas.extraction.service.oracle_model import KeyOracle
from medatlas.extraction.type.golden import GoldenFileError
from medatlas.extraction.type.mapping_golden import MappingGoldenError
from medatlas.platform import migrations
from medatlas.platform.actor import get_actor
from medatlas.platform.config import (
    DEFAULT_NORMALIZATION_RECORDINGS_FILE,
    DEFAULT_RECORDINGS_FILE,
    ConfigError,
    Settings,
)
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.platform.logging import configure_logging
from medatlas.platform.terminal import escape_for_terminal
from medatlas.platform.write_guard import (
    CONFIRM_VARIABLE,
    EVALUATION_NAMESPACE,
    STORAGE_VARIABLE,
    WriteGuardError,
    require_confirmation,
    require_scratch_storage,
)
from medatlas.processing.service import worker_service
from medatlas.processing.type.run import Stage, StageHandler
from medatlas.provenance.service import integrity_service
from medatlas.provenance.type.integrity import DEFAULT_LIMIT, IntegrityReport
from medatlas.search.service import chunk_service, embed_stage, preparation
from medatlas.subject.service import subject_service
from medatlas.synthetic.service import batch_service, fixture_service
from medatlas.synthetic.type.generator import (
    MAX_DOCUMENTS_PER_SUBJECT,
    MAX_SUBJECTS,
    NOISE_LEVELS,
    GenerationParameters,
    parameters_of_dataset,
)
from medatlas.terminology.service import loader as terminology_loader
from medatlas.terminology.type.terminology import TerminologyChangedError, TerminologyFileError
from medatlas.verification.service import feedback_service


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="medatlas")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate", help="apply pending database migrations")
    commands.add_parser("seed", help="load the hand-authored synthetic fixtures (development)")
    commands.add_parser("worker", help="run the worker that executes queued processing runs")
    synthetic = commands.add_parser(
        "synthetic",
        help="generate synthetic subjects and documents with an answer key (development)",
    )
    synthetic_commands = synthetic.add_subparsers(dest="subcommand", required=True)
    for name, text in (
        ("generate", "make a batch of synthetic subjects and documents in the database"),
        ("dataset", "write the answer key of a batch to a new JSON file (no database needed)"),
    ):
        sub = synthetic_commands.add_parser(name, help=text)
        sub.add_argument("--seed", type=_non_negative_int, required=True)
        sub.add_argument(
            "--subjects", type=_positive_int, required=True, help=f"1 to {MAX_SUBJECTS}"
        )
        sub.add_argument(
            "--documents-per-subject",
            type=_positive_int,
            default=4,
            help=f"1 to {MAX_DOCUMENTS_PER_SUBJECT} (default 4)",
        )
        sub.add_argument(
            "--noise",
            type=int,
            choices=NOISE_LEVELS,
            default=1,
            help="0 is clean; 3 has the most abbreviations, negation, and layout noise (default 1)",
        )
        if name == "generate":
            sub.add_argument(
                "--purpose",
                choices=("research", "evaluation"),
                default="research",
                help="evaluation subjects are kept out of the usual lists (default research)",
            )
        else:
            sub.add_argument("--output", type=Path, required=True)
    terminology = commands.add_parser(
        "terminology", help="load coding systems and their concepts (development)"
    )
    terminology_commands = terminology.add_subparsers(dest="subcommand", required=True)
    terminology_load = terminology_commands.add_parser(
        "load",
        help="load terminology files (default: the sample concepts and the unit subset)",
    )
    terminology_load.add_argument(
        "--file",
        dest="files",
        type=Path,
        action="append",
        help="a terminology file to load (repeat for several); see docs/TERMINOLOGY.md",
    )
    ai = commands.add_parser("ai", help="inspect and purge records of AI calls (development)")
    ai_commands = ai.add_subparsers(dest="subcommand", required=True)
    show = ai_commands.add_parser("show", help="print one AI call record and its outcome")
    show.add_argument("invocation_id", type=UUID)
    show.add_argument(
        "--payload",
        action="store_true",
        help="also print the raw model output and any captured input (synthetic data only)",
    )
    purge = ai_commands.add_parser("purge", help="clear the stored text of old AI calls")
    purge.add_argument(
        "--older-than-days",
        type=_non_negative_int,
        help="purge calls older than this many days (0 purges all); default: the retention setting",
    )
    evaluation = commands.add_parser("eval", help="evaluate AI behavior on a dataset (development)")
    eval_commands = evaluation.add_subparsers(dest="subcommand", required=True)
    eval_run = eval_commands.add_parser(
        "run", help="run the smoke task over a dataset with recorded answers and score the output"
    )
    eval_run.add_argument("--dataset-file", type=Path, default=smoke_task.DATASET_FILE)
    eval_run.add_argument("--recordings-file", type=Path, default=smoke_task.RECORDINGS_FILE)
    eval_run.add_argument(
        "--capture-input",
        action="store_true",
        help="keep the rendered input of each call in its payload (off by default)",
    )
    eval_extraction = eval_commands.add_parser(
        "extraction",
        help="score condition extraction on the golden notes (replay, or the configured provider)",
    )
    eval_extraction.add_argument("--golden-file", type=Path, default=golden_eval.GOLDEN_FILE)
    eval_extraction.add_argument(
        "--recordings-file",
        type=Path,
        default=golden_eval.RECORDINGS_FILE,
        help="answers for the replay provider (ignored when MEDATLAS_AI_PROVIDER=anthropic)",
    )
    eval_extraction.add_argument(
        "--oracle",
        action="store_true",
        help=(
            "answer from the key itself, a perfect reader: it tests that the key and the pipeline "
            "agree, and measures no model"
        ),
    )
    eval_mapping = eval_commands.add_parser(
        "mapping",
        help="score normalization on the golden wordings (recorded replies, or a provider)",
    )
    eval_mapping.add_argument("--golden-file", type=Path, default=mapping_eval.GOLDEN_FILE)
    eval_retrieval = eval_commands.add_parser(
        "retrieval",
        help=(
            "score retrieval on the queries a generated dataset's answer key gives: keyword "
            "search by default, and semantic or hybrid search only if --methods names them "
            "(makes or finds the dataset's evaluation batch in the database, then parses and "
            "chunks it, and embeds the chunks with the fake, test-only embedder only for --methods "
            "semantic or hybrid); it writes, so it refuses unless MEDATLAS_DATABASE_URL names a "
            f"{EVALUATION_NAMESPACE}* database, MEDATLAS_CONFIRM_WRITE_TO_DATABASE is exactly "
            "that name, and MEDATLAS_STORAGE_DIR is an absolute path inside the temporary directory"
        ),
    )
    eval_retrieval.add_argument("--golden-file", type=Path, required=True)
    eval_retrieval.add_argument(
        "--methods",
        type=_methods,
        default=("keyword",),
        help=(
            "which methods answer, separated by commas: keyword, semantic, hybrid (default: "
            "keyword, which embeds nothing). Naming semantic or hybrid explicitly turns on the "
            "embed stage, with the fake, test-only embedder and no other (no model, provider, "
            "or network), in the same guarded database; those methods are asked in the words "
            "form only, and nothing falls back to keyword search"
        ),
    )
    eval_retrieval.add_argument(
        "--comparison",
        type=Path,
        default=None,
        help=(
            "also set the three methods against chance on the frozen comparison queries "
            "(m12-comparison-queries-v1.json, verified against its manifest); it needs "
            "--methods keyword,semantic,hybrid and uses the same fake, test-only embedder "
            "under the same guard"
        ),
    )
    review = commands.add_parser(
        "review", help="reviewer decisions as evaluation data (development)"
    )
    review_commands = review.add_subparsers(dest="subcommand", required=True)
    review_export = review_commands.add_parser(
        "export", help="write the facts a reviewer settled as labelled cases to a new JSON file"
    )
    review_export.add_argument("--output", type=Path, required=True)
    integrity = commands.add_parser(
        "integrity", help="check that the evidence and provenance records are intact (development)"
    )
    integrity_commands = integrity.add_subparsers(dest="subcommand", required=True)
    integrity_check = integrity_commands.add_parser(
        "check",
        help=(
            "run every integrity check and print the report; exit 0 when every check ran and found "
            "nothing, 1 when a check found a violation, 2 when something could not be checked"
        ),
    )
    integrity_check.add_argument(
        "--limit",
        type=_non_negative_int,
        default=DEFAULT_LIMIT,
        help="violations to list per check (the counts are always complete); default: 20",
    )
    serve = commands.add_parser("serve", help="run the HTTP API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument(
        "--reload", action="store_true", help="restart on code changes (development)"
    )
    args = parser.parse_args(argv)

    if args.command == "synthetic" and args.subcommand == "dataset":
        # Pure: it needs no database and no configuration.
        return _synthetic(None, args)

    try:
        settings = Settings.from_env()
    except ConfigError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return 2

    if args.command == "migrate":
        applied = migrations.apply_pending(settings.database_url)
        print(f"applied {len(applied)} migration(s): {', '.join(applied) or 'none pending'}")
        return 0

    if args.command == "seed":
        return _seed(settings)

    if args.command == "worker":
        return _worker(settings)

    if args.command == "terminology":
        return _terminology_load(settings, args)

    if args.command == "synthetic":
        return _synthetic(settings, args)

    if args.command in {"ai", "eval", "review", "integrity"}:
        # The same safe JSON logging as the worker: identifiers and codes, never exception messages.
        configure_logging(settings.log_level)

    if args.command == "ai":
        return _ai_show(settings, args) if args.subcommand == "show" else _ai_purge(settings, args)

    if args.command == "review":
        return _review_export(settings, args)

    if args.command == "integrity":
        return _integrity_check(settings, args)

    if args.command == "eval":
        if args.subcommand == "extraction":
            return _eval_extraction(settings, args)
        if args.subcommand == "mapping":
            return _eval_mapping(settings, args)
        if args.subcommand == "retrieval":
            return _eval_retrieval(settings, args)
        return _eval_run(settings, args)

    uvicorn.run(
        "medatlas.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_config=None,  # logging is configured by medatlas.platform.logging
        access_log=False,
    )
    return 0


def _positive_int(raw: str) -> int:
    value = int(raw)
    if value < 1:
        raise argparse.ArgumentTypeError("must be one or more")
    return value


def _non_negative_int(raw: str) -> int:
    value = int(raw)
    if value < 0:
        raise argparse.ArgumentTypeError("must be zero or more")
    return value


def _open_database(settings: Settings) -> Database:
    db = Database(
        settings.database_url,
        max_size=settings.db_pool_max_size,
        connect_timeout_seconds=settings.db_connect_timeout_seconds,
    )
    db.open()
    return db


def _dash(value: object) -> object:
    return "-" if value is None else value


def _integrity_lines(report: IntegrityReport) -> list[str]:
    """The report as text: codes, counts, and ids only, never a quote or a wording."""
    ran = [check for check in report.checks if check.status != "not_run"]
    failed = [check for check in report.checks if check.status == "failed"]
    not_run = [check for check in report.checks if check.status == "not_run"]
    lines = [
        f"integrity check: {report.status.replace('_', ' ').upper()}",
        f"  {len(report.checks)} checks: {len(ran) - len(failed)} passed, {len(failed)} failed, "
        f"{len(not_run)} not run; {sum(check.violations for check in report.checks)} violations",
    ]
    for check in report.checks:
        if check.status == "not_run":
            outcome = f"NOT RUN ({check.not_run_reason})"
            counts = ""
        else:
            outcome = "FAILED" if check.status == "failed" else "passed"
            counts = f"examined {check.examined} {check.unit}, violations {check.violations}"
        lines.append(f"  {check.code:<32} {outcome:<8} {counts}".rstrip())
        for violation in check.listed:
            fact = f" (fact {violation.fact_id})" if violation.fact_id else ""
            lines.append(f"      {violation.record_kind} {violation.record_id}{fact}")
        if check.violations > len(check.listed) and check.listed:
            lines.append(f"      ... and {check.violations - len(check.listed)} more")
    lines.append(f"not covered by these checks: {', '.join(report.not_covered)}")
    return lines


def _integrity_check(settings: Settings, args: argparse.Namespace) -> int:
    """Run the integrity checks. Exit 0: all ran and found nothing; 1: a violation; 2: not run."""
    db = _open_database(settings)
    try:
        try:
            report = integrity_service.run_checks(db, limit=args.limit)
        except AppError as error:
            print(f"integrity check not run: {error.code}: {error.title}", file=sys.stderr)
            return 2
        except (psycopg.Error, PoolTimeout):
            # The class is enough: a driver's message can quote values, and this can be pasted.
            print("integrity check not run: the database could not be reached", file=sys.stderr)
            return 2
    finally:
        db.close()
    for line in _integrity_lines(report):
        print(line)
    return report.exit_code


def _ai_show(settings: Settings, args: argparse.Namespace) -> int:
    """Print one AI call record. Its model output is printed only on request (--payload)."""
    db = _open_database(settings)
    try:
        try:
            invocation = invocation_service.get_invocation(db, args.invocation_id)
        except AppError:
            print(f"no AI invocation {args.invocation_id}", file=sys.stderr)
            return 1
        print(f"invocation: {invocation.id}")
        for label, value in (
            ("prompt_version_id", invocation.prompt_version_id),
            ("provider", invocation.provider),
            ("model", invocation.model),
            ("attempt", invocation.attempt),
            ("retry_of", _dash(invocation.retry_of_invocation_id)),
            ("outcome", invocation.outcome),
            ("reason_codes", ", ".join(invocation.reason_codes) or "-"),
            ("latency_ms", invocation.latency_ms),
            ("input_ids", ", ".join(str(i) for i in invocation.input_ids) or "-"),
            ("input_hash", invocation.input_hash),
            ("output_hash", _dash(invocation.output_hash)),
            ("output_chars", _dash(invocation.output_chars)),
            ("input_tokens", _dash(invocation.input_tokens)),
            ("output_tokens", _dash(invocation.output_tokens)),
            ("payload_state", invocation.payload_state),
            ("created_at", invocation.created_at.isoformat()),
        ):
            print(f"{label}: {value}")
        if args.payload:
            payload = invocation_service.get_payload(db, invocation.id)
            if payload is None:
                print("payload: none was kept")
            elif payload.purged_at is not None:
                print(f"payload: purged at {payload.purged_at.isoformat()}")
            else:
                # Both are untrusted text (the input may quote a document), so control and
                # invisible characters are shown as escapes rather than sent to the terminal.
                print("--- raw model output (untrusted; control characters shown as escapes) ---")
                raw = payload.raw_output
                print(escape_for_terminal(raw) if raw is not None else "(none)")
                print("--- captured input ---")
                captured = payload.captured_input
                print(escape_for_terminal(captured) if captured is not None else "(not captured)")
    finally:
        db.close()
    return 0


def _ai_purge(settings: Settings, args: argparse.Namespace) -> int:
    days = (
        args.older_than_days
        if args.older_than_days is not None
        else settings.ai_payload_retention_days
    )
    if days is None:
        print(
            "no retention window: set MEDATLAS_AI_PAYLOAD_RETENTION_DAYS or pass --older-than-days",
            file=sys.stderr,
        )
        return 2
    db = _open_database(settings)
    try:
        purged = invocation_service.purge_payloads(db, older_than=timedelta(days=days))
    finally:
        db.close()
    print(f"purged the stored text of {purged} AI call(s) older than {days} day(s)")
    return 0


def _review_export(settings: Settings, args: argparse.Namespace) -> int:
    """Write what reviewers settled as labelled cases (counts are printed, never text)."""
    db = _open_database(settings)
    try:
        try:
            count = feedback_service.write(db, args.output)
        except feedback_service.ExportFileExistsError:
            print(
                "error: that file already exists; an export never overwrites one", file=sys.stderr
            )
            return 1
    finally:
        db.close()
    print(f"wrote {count} labelled case(s) to {args.output}")
    return 0


def _synthetic(settings: Settings | None, args: argparse.Namespace) -> int:
    """Generate a batch into the database, or write a batch's answer key to a new file.

    Output is labels, counts, and hashes, never a document's words.
    """
    parameters = GenerationParameters(
        seed=args.seed,
        subjects=args.subjects,
        documents_per_subject=args.documents_per_subject,
        noise_level=args.noise,
        purpose=getattr(args, "purpose", "research"),
    )
    try:
        if args.subcommand == "dataset":
            return _synthetic_dataset(parameters, args.output)
        assert settings is not None  # noqa: S101  (only the dataset command runs without them)
        db = _open_database(settings)
        try:
            result = batch_service.generate_batch(
                db,
                BlobStore(settings.storage_dir),
                get_actor(),
                parameters,
                max_bytes=settings.max_upload_bytes,
            )
            summary = batch_service.get_batch(db, result.batch.id)
        finally:
            db.close()
    except AppError as error:
        print(f"error: {error.code}: {error.title}", file=sys.stderr)
        return 1
    state = "made" if result.loaded else "already complete; nothing changed"
    print(
        f"batch {result.batch.label!r} ({parameters.purpose}): {state}; this call made "
        f"{result.subjects} subject(s) and {result.documents} document(s)"
    )
    print(
        f"  now {summary.subjects} subject(s) and {summary.documents} document(s)"
        f"{'' if summary.complete else ' (INCOMPLETE: run the same command again)'}; "
        f"answer key hash {result.batch.dataset_hash}"
    )
    return 0 if summary.complete else 1


def _synthetic_dataset(parameters: GenerationParameters, output: Path) -> int:
    """Write the answer key of a batch as a golden file, and read it back with the strict reader."""
    generated = batch_service.make_set(parameters)
    try:
        with output.open("x", encoding="utf-8") as handle:  # never overwrites a file
            handle.write(generated.dataset_json())
    except FileExistsError:
        print("error: that file already exists; this never overwrites one", file=sys.stderr)
        return 1
    try:
        golden_eval.read_golden_file(output)
    except GoldenFileError as error:
        print(
            f"error: the file written does not read back as a golden file: {error}", file=sys.stderr
        )
        return 1
    items = sum(
        len(d.golden.expected)
        + len(d.golden.expected_observations)
        + len(d.golden.expected_medications)
        + len(d.golden.expected_procedures)
        + len(d.golden.expected_events)
        for d in generated.documents
    )
    print(
        f"wrote {generated.dataset.name} v{generated.dataset.version} to {output}: "
        f"{len(generated.documents)} document(s), {items} expected item(s); "
        f"answer key hash {generated.dataset_hash}"
    )
    return 0


def _terminology_load(settings: Settings, args: argparse.Namespace) -> int:
    """Load coding systems from files. A system version that is already loaded is left alone."""
    files = args.files or list(terminology_loader.DEFAULT_FILES)
    db = _open_database(settings)
    try:
        for path in files:
            try:
                definition = terminology_loader.read_terminology_file(path)
                result = terminology_loader.load_system(db, definition)
            except (TerminologyFileError, TerminologyChangedError) as error:
                print(f"error: {error}", file=sys.stderr)
                return 1
            system = result.system
            state = "loaded" if result.created else "already loaded"
            print(
                f"{state}: {system.code} {system.version} ({system.kind}), "
                f"{system.concept_count} concept(s)"
            )
    finally:
        db.close()
    return 0


def _eval_run(settings: Settings, args: argparse.Namespace) -> int:
    """Load the dataset, replay recorded answers through the smoke task, and print the scores."""
    try:
        fixture = dataset_service.read_dataset_file(args.dataset_file)
        provider = ReplayProvider.from_file(args.recordings_file)
    except (DatasetFileError, RecordingFileError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    db = _open_database(settings)
    try:
        try:
            dataset = dataset_service.load_dataset(db, fixture)
            summary = eval_service.run_dataset(
                db, provider, dataset, capture_input=args.capture_input
            )
        except (DatasetChangedError, DatasetFileError, PromptChangedError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
    finally:
        db.close()
    print(f"evaluation run: {summary.run.id}")
    print(f"dataset: {dataset.name} v{dataset.version} ({summary.total} cases)")
    print(f"provider: {summary.run.provider}")
    print("outcomes: " + " ".join(f"{k}={v}" for k, v in sorted(summary.outcome_counts.items())))
    print(f"retried: {summary.retried}")
    print(f"parse rate: {_format_rate(summary.parse_rate)}")
    print(f"schema-valid rate: {_format_rate(summary.schema_valid_rate)}")
    for case in summary.cases:
        print(f"  {case.case_key}: {case.outcome} ({case.attempts} attempt(s))")
    if provider.unused_recordings:
        print(f"note: {provider.unused_recordings} recording(s) were not used by this dataset")
    return 0


def _eval_extraction(settings: Settings, args: argparse.Namespace) -> int:
    """Score extraction on the golden notes and print the report (counts, never note text)."""
    try:
        golden = golden_eval.read_golden_file(args.golden_file)
        if args.oracle:
            if settings.ai_provider != "replay":
                print("error: --oracle cannot be used with a live provider", file=sys.stderr)
                return 1
            provider: Provider = KeyOracle(golden)
        elif settings.ai_provider == "replay":
            provider = ReplayProvider.from_file(args.recordings_file)
        else:
            provider, _ = _build_provider(settings)
    except (GoldenFileError, RecordingFileError, AnthropicConfigError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    db = _open_database(settings)
    try:
        report = golden_eval.evaluate(db, provider, golden)
    except PromptChangedError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    finally:
        db.close()
    print("\n".join(golden_eval.format_report(report)))
    if isinstance(provider, KeyOracle):
        print(
            "note: the provider read the answer key itself, so these scores show that the key and "
            "the pipeline agree, and measure no model"
        )
    elif isinstance(provider, ReplayProvider):
        print(
            "note: these scores describe the pipeline on hand-authored answers, "
            "not the quality of any model"
        )
        if provider.unused_recordings:
            print(f"note: {provider.unused_recordings} recording(s) were not used")
    return 0


def _methods(text: str) -> tuple[Method, ...]:
    """The methods named in `--methods`, once each, in the order of `METHODS`."""
    named = text.split(",")
    if any(name not in METHODS for name in named) or len(set(named)) != len(named):
        raise argparse.ArgumentTypeError(
            f"choose from {', '.join(METHODS)}, separated by commas, each at most once"
        )
    return tuple(method for method in METHODS if method in named)


def _eval_retrieval(settings: Settings, args: argparse.Namespace) -> int:
    """Score retrieval on the queries an answer key gives, and print the report.

    The dataset must be a generated one: its name says the parameters of the batch it is the key
    of (`synthetic-seed1-6x4-noise0`). That batch is made as an evaluation batch, or found if it
    exists, its documents are parsed and chunked here, and every query the key gives is run through
    the real keyword search over the batch's subjects. Only if `--methods` names `semantic` or
    `hybrid` (never the default) are the chunks also embedded here, by the fake, test-only embedder
    and no other, and those methods asked too; nothing falls back to keyword search. Output is
    counts and rates, never a query or a document's words.

    It writes (the batch, its documents, their blobs, and, for those methods, `embed` runs and
    embeddings), so it first asks the write guard (ADR-0025 D14): nothing is read, opened, created,
    or written until the database is an evaluation database that the confirmation names, and the
    storage is a directory inside the temporary directory that was set on purpose.
    """
    try:
        require_confirmation(settings.database_url, settings.confirm_write_to_database)
        storage_dir = require_scratch_storage(settings.storage_dir_given)
    except WriteGuardError as error:
        print(f"error: refusing to write: {error}", file=sys.stderr)
        print(
            f"to allow it: name a database that starts with {EVALUATION_NAMESPACE} in "
            f"MEDATLAS_DATABASE_URL, set {CONFIRM_VARIABLE} to exactly that name, and set "
            f"{STORAGE_VARIABLE} to an absolute path inside the operating system's temporary "
            "directory",
            file=sys.stderr,
        )
        return 2
    try:
        golden = golden_eval.read_golden_file(args.golden_file)
    except GoldenFileError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    parameters = parameters_of_dataset(golden.name, purpose="evaluation")
    if parameters is None:
        print(
            "error: this dataset is not a generated one, so there is no batch it is the key of",
            file=sys.stderr,
        )
        return 1
    frozen = None
    if args.comparison is not None:
        try:
            if set(args.methods) != set(METHODS):
                raise ComparisonError("--comparison needs --methods keyword,semantic,hybrid")
            frozen = comparison.Frozen(args.comparison)
            dataset_sha256 = frozen.check_dataset(golden, args.golden_file)
        except ComparisonError as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
    db = _open_database(settings)
    try:
        store = BlobStore(storage_dir)
        made = batch_service.generate_batch(
            db, store, get_actor(), parameters, max_bytes=settings.max_upload_bytes
        )
        subject_ids = _subjects_of(db, made.batch.id)
        # The fake, test-only embedder, and only when a method that searches by meaning is asked
        # for: without one, `prepare` runs the `parse` and `chunk` stages and no other.
        embedder = FakeEmbedder() if any(m != "keyword" for m in args.methods) else None
        preparation.prepare(db, store, subject_ids, embedder=embedder)
        report = retrieval_eval.evaluate(
            db, subject_ids, golden, methods=args.methods, embedder=embedder
        )
        compared = None
        if frozen is not None and embedder is not None:
            compared = comparison.compare(
                db, subject_ids, golden, frozen, dataset_sha256=dataset_sha256, embedder=embedder
            )
    except (AppError, RetrievalEvalError, ComparisonError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    finally:
        db.close()
    print("\n".join(retrieval_eval.format_report(report)))
    if compared is not None:
        print("\n" + "\n".join(comparison.format_comparison(compared)))
    return 0


def _subjects_of(db: Database, batch_id: UUID) -> list[UUID]:
    """The subjects a batch made, whatever their purpose."""
    found: list[UUID] = []
    cursor: str | None = None
    while True:
        page = subject_service.list_subjects(
            db, 100, cursor, purpose="all", synthetic_batch_id=batch_id
        )
        found.extend(subject.id for subject in page.items)
        if page.next_cursor is None:
            return found
        cursor = page.next_cursor


def _eval_mapping(settings: Settings, args: argparse.Namespace) -> int:
    """Score normalization on the golden wordings and print the report (counts, never wordings).

    The terminology the key assumes is loaded first (a system version already loaded is left
    alone), because the key is scored against the loaded concepts.
    """
    try:
        golden = mapping_eval.read_golden_file(args.golden_file)
        provider: Provider
        if settings.ai_provider == "replay":
            provider = mapping_eval.RecordedModel(golden)
        else:
            provider, _ = _build_provider(settings)
    except (MappingGoldenError, RecordingFileError, AnthropicConfigError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    db = _open_database(settings)
    try:
        for path in terminology_loader.DEFAULT_FILES:
            terminology_loader.load_system(db, terminology_loader.read_terminology_file(path))
        report = mapping_eval.evaluate(db, provider, golden)
    except (MappingGoldenError, TerminologyFileError, TerminologyChangedError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except PromptChangedError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    finally:
        db.close()
    print("\n".join(mapping_eval.format_report(report)))
    if isinstance(provider, mapping_eval.RecordedModel):
        print(
            "note: these scores describe the pipeline on hand-authored replies, "
            "not the quality of any model"
        )
    return 0


def _format_rate(rate: float | None) -> str:
    return "n/a" if rate is None else f"{rate:.3f}"


def _build_provider(settings: Settings) -> tuple[Provider, str]:
    """The configured model provider and the model name runs are recorded with (ADR-0016).

    `replay` answers from a recordings file and never touches the network (the default, and what
    CI uses); `anthropic` calls the Anthropic API and needs an explicit model and a key.
    """
    model = settings.ai_run_model
    if settings.ai_provider == "replay":
        assert model is not None  # noqa: S101  (replay always has a default model name)
        files = [settings.ai_recordings_file]
        if settings.ai_recordings_file == DEFAULT_RECORDINGS_FILE:
            # The default is the demonstration: it also matches the seeded documents' wordings.
            files.append(DEFAULT_NORMALIZATION_RECORDINGS_FILE)
        return ReplayProvider.from_files(files), model
    if model is None or settings.anthropic_api_key is None:
        raise AnthropicConfigError(
            "the anthropic provider needs MEDATLAS_AI_MODEL and MEDATLAS_ANTHROPIC_API_KEY"
        )
    provider = AnthropicProvider(
        api_key=settings.anthropic_api_key, model=model, base_url=settings.anthropic_base_url
    )
    return provider, model


def _worker(settings: Settings) -> int:
    """Run queued processing runs until interrupted (Ctrl-C or SIGTERM).

    This is the one place that knows which module does the work of which stage: the worker itself
    is generic (docs/adr/0013-processing-runs-and-the-worker.md). A run in progress is finished
    before the worker stops.
    """
    configure_logging(settings.log_level)
    try:
        provider, model = _build_provider(settings)
    except (AnthropicConfigError, RecordingFileError) as error:
        # Refuse to start rather than run without the extract stage: queued extractions would
        # otherwise sit failing with `component_unavailable` and the cause would be hard to find.
        print(f"error: {error}", file=sys.stderr)
        return 2
    db = Database(
        settings.database_url,
        max_size=settings.db_pool_max_size,
        connect_timeout_seconds=settings.db_connect_timeout_seconds,
    )
    handlers: dict[str, Stage[Any] | StageHandler] = {
        "parse": parse_service.stage_handler(BlobStore(settings.storage_dir)),
        "extract": extract_stage.make_stage(provider, model=model),
        "normalize": normalize_stage.make_stage(provider, model=model),
        "chunk": chunk_service.stage_handler(),
        "embed": embed_stage.make_stage(FakeEmbedder()),
    }
    stop = threading.Event()

    def request_stop(_signal: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    db.open()
    try:
        worker_service.run_forever(db, handlers, stop)
    finally:
        db.close()
    return 0


def _seed(settings: Settings) -> int:
    db = Database(
        settings.database_url,
        max_size=settings.db_pool_max_size,
        connect_timeout_seconds=settings.db_connect_timeout_seconds,
    )
    db.open()
    try:
        result = fixture_service.load_fixture_set(
            db,
            BlobStore(settings.storage_dir),
            get_actor(),
            max_bytes=settings.max_upload_bytes,
        )
    finally:
        db.close()
    if result.loaded:
        print(
            f"loaded fixture set {result.batch.label!r}: "
            f"{result.subjects} subject(s), {result.documents} document(s)"
        )
    else:
        print(f"fixture set {result.batch.label!r} is already loaded; nothing changed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
