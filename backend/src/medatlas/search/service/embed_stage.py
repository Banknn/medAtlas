"""Embedding a document version's chunks: asking for it, and doing it when the worker runs it.

Asking is an API action and only queues a `processing_run` (nothing is embedded in the request).
The worker later runs the two-phase stage built here (ADR-0013 amendment, ADR-0014 amendment item
5, ADR-0025 D3). `prepare` runs with no transaction open: it reads the chunks of the run's parent
chunk run, asks the embedder for their vectors in batches (calling the heartbeat before each), and
checks every reply (ADR-0014 amendment, item 3). `commit` runs in the worker's transaction: it
locks the document, checks that its subject is the one `prepare` saw, and stores one embedding per
chunk, in the transaction in which the worker marks the run succeeded. A failure leaves no row.

An embedding is not a model's answer to a prompt, so the stage records no `ai_invocation`
(ADR-0014 amendment, item 6): the run and the rows are the provenance. Nothing about the text of a
chunk is logged.
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from uuid import UUID

from medatlas.ai.service.embedding_check import check_reply
from medatlas.ai.type.embedding import EmbeddingProvider, EmbeddingRequest
from medatlas.ai.type.provider import ProviderFailure
from medatlas.document.service import version_source_service
from medatlas.platform.db import Connection, Database, assert_no_transaction_open
from medatlas.platform.errors import AppError
from medatlas.processing.service import run_service
from medatlas.processing.type.run import (
    EnqueuedRun,
    ProcessingRun,
    Stage,
    StageContext,
    StageError,
    StageOutcome,
)
from medatlas.search.repo import chunk_repo, embedding_repo
from medatlas.search.type.embedding import (
    EMBED_BATCH_SIZE,
    EMBED_COMPONENT,
    EMBED_VERSION,
    EmbeddingRow,
)

STAGE = "embed"
logger = logging.getLogger(__name__)


def start_embed(
    db: Database, document_id: UUID, version_id: UUID, embedder: EmbeddingProvider
) -> EnqueuedRun:
    """Queue the embedding of the chunks of a version's latest successful chunk run.

    Refused, with nothing queued, if the document has no subject (embeddings are subject-attributed
    through their chunks, ADR-0005) or the version has no successful chunk run. If a run is queued,
    running, or done for the same version, chunk run, and model, **whatever its component version**,
    that run is returned instead (ADR-0025 P-21b): a change of the stage's code alone is not new
    work. A newer chunk run, or another model, is new work, and leaves the earlier embeddings in
    place. A run that failed does not count, so asking again after a failure queues a new one.
    """
    with db.transaction() as conn:
        # Locking the document serialises concurrent requests, so two cannot both queue a run.
        source = version_source_service.lock_version_source(conn, document_id, version_id)
        if source.subject_id is None:
            raise AppError(
                "subject_required",
                "Embedding needs a document that is assigned to a subject",
                status_code=409,
            )
        chunk_run = run_service.latest_succeeded(
            conn, stage="chunk", document_version_id=version_id
        )
        if chunk_run is None:
            raise AppError(
                "chunk_required",
                "The version must be prepared for search (chunked) before it is embedded",
                status_code=409,
            )
        return run_service.enqueue_once_per_parent_and_model(
            conn,
            stage=STAGE,
            document_version_id=version_id,
            component_name=EMBED_COMPONENT,
            component_version=EMBED_VERSION,
            parent_run_id=chunk_run.id,
            provider=embedder.name,
            model=embedder.model,
        )


def failure_to_stage_error(failure: ProviderFailure) -> StageError:
    """Map a failed call to the run's error code, and whether trying again could help
    (ADR-0014 amendment, item 4). The code is the whole stored error."""
    if failure.code == "no_recorded_response":
        return StageError("no_recorded_response", retryable=False)
    refused_for_good = failure.code in {"unauthorized", "rejected_request"}
    return StageError("provider_unavailable", retryable=not refused_for_good)


def embed_texts(
    texts: Sequence[str],
    embedder: EmbeddingProvider,
    *,
    model: str,
    heartbeat: Callable[[], None],
    run_id: UUID,
    batch_size: int = EMBED_BATCH_SIZE,
) -> list[tuple[float, ...]]:
    """The vectors of the texts, in order, asked for in batches and checked reply by reply.

    The heartbeat is called before each batch, and a batch is never sent inside a transaction.
    A call that failed, or a reply that fails an accepted check, raises a `StageError` and
    nothing is kept. No texts means no call.
    """
    vectors: list[tuple[float, ...]] = []
    dimension: int | None = None
    for start in range(0, len(texts), batch_size):
        heartbeat()
        assert_no_transaction_open("an embedding call")
        request = EmbeddingRequest(texts=tuple(texts[start : start + batch_size]))
        reply = embedder.embed(request)
        if isinstance(reply, ProviderFailure):
            raise failure_to_stage_error(reply)
        failed = check_reply(request, reply, model=model, dimension=dimension)
        if failed is not None:
            # The name of the check, never a value of the reply or a text.
            logger.warning(
                "embedding reply failed a check",
                extra={"fields": {"run_id": str(run_id), "stage": STAGE, "check": failed}},
            )
            raise StageError("model_output_invalid", retryable=True)
        dimension = reply.dimension
        vectors.extend(reply.vectors)
    return vectors


@dataclass(frozen=True)
class Prepared:
    """What `prepare` hands to `commit`: the subject it saw, and the vectors, one per chunk."""

    subject_id: UUID
    rows: tuple[EmbeddingRow, ...]


def make_stage(embedder: EmbeddingProvider) -> Stage[Prepared]:
    """The stage a worker runs for `embed`, using this embedder."""

    def prepare(run: ProcessingRun, context: StageContext) -> Prepared:
        if (run.component_name, run.component_version, run.provider, run.model) != (
            EMBED_COMPONENT,
            EMBED_VERSION,
            embedder.name,
            embedder.model,
        ) or run.parent_run_id is None:
            # The code no longer has the stage this run was queued for. Running another one under
            # its name would make the provenance untrue.
            raise StageError("component_unavailable", retryable=False)
        context.heartbeat()
        source = version_source_service.get_version_source(context.db, run.document_version_id)
        if source.subject_id is None:
            raise StageError("source_unavailable", retryable=False)
        with context.db.transaction() as conn:
            chunks = chunk_repo.list_texts(conn, run.parent_run_id)
        # A chunk run with no chunks gives a succeeded run with no rows (ADR-0025 P-21a).
        vectors = embed_texts(
            [chunk.text for chunk in chunks],
            embedder,
            model=embedder.model,
            heartbeat=context.heartbeat,
            run_id=run.id,
        )
        rows = tuple(
            EmbeddingRow(text_chunk_id=chunk.id, vector=vector)
            for chunk, vector in zip(chunks, vectors, strict=True)
        )
        return Prepared(source.subject_id, rows)

    def commit(conn: Connection, run: ProcessingRun, prepared: Prepared) -> StageOutcome | None:
        # The document row is locked until this transaction ends, and a reassignment takes the same
        # lock (and is refused once a chunk or an embed run has succeeded).
        subject_id = version_source_service.lock_version_subject(conn, run.document_version_id)
        if subject_id is None or subject_id != prepared.subject_id:
            raise StageError("source_unavailable", retryable=False)
        assert run.parent_run_id is not None  # noqa: S101  (checked in prepare)
        assert run.model is not None  # noqa: S101  (checked in prepare)
        embedding_repo.insert_all(
            conn,
            run_id=run.id,
            chunk_run_id=run.parent_run_id,
            model=run.model,
            rows=prepared.rows,
        )
        return None  # an embedding has no proposals to count

    return Stage(prepare=prepare, commit=commit)
