"""HTTP boundary for search: preparing a version for it, and searching a subject (ADR-0024).

Asking for a version to be chunked lives here rather than in `document` because chunking calls
the document services; a document endpoint that called `search` would make the two depend on each
other (docs/ARCHITECTURE.md section 4). The resource path is still the version's.
"""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from medatlas.ai.type.embedding import EmbeddingProvider
from medatlas.document.type.document import DocumentType
from medatlas.fact.controller.fact_controller import fact_response
from medatlas.fact.type.fact import VerificationState
from medatlas.platform.db import Database
from medatlas.platform.deps import get_database
from medatlas.platform.errors import problem_responses
from medatlas.processing.type.run import ProcessingRunResponse
from medatlas.search.service import (
    chunk_service,
    embed_stage,
    hybrid_service,
    search_service,
    semantic_service,
)
from medatlas.search.type.hybrid import HybridHit, HybridResults
from medatlas.search.type.search import (
    DEFAULT_LIMIT,
    DEFAULT_STATES,
    MAX_LIMIT,
    MAX_QUERY_CHARS,
    ContributionResponse,
    DocumentRef,
    EmbeddedCoverageResponse,
    EmbedderResponse,
    FactHit,
    FactHitResponse,
    FactResultsResponse,
    FieldMatchResponse,
    Highlight,
    HighlightResponse,
    HybridPassageHitResponse,
    HybridPassageResultsResponse,
    HybridSemanticOnlyPassageHitResponse,
    PassageHit,
    PassageHitResponse,
    PassageMethod,
    PassageResultsResponse,
    SearchDocumentResponse,
    SearchFilters,
    SearchMode,
    SearchResponse,
    SemanticPassageResultsResponse,
)
from medatlas.subject.type.subject import PartialDateModel

router = APIRouter(tags=["search"], responses=problem_responses(422))


@router.post(
    "/documents/{document_id}/versions/{version_id}/chunk",
    operation_id="startDocumentVersionChunking",
    summary="Prepare a parsed version for search (in the background)",
    description=(
        "Queues the chunking of the version's latest parse and returns the run with 202; the "
        "worker does it, so poll the run (`getProcessingRun`). Chunking splits the parsed text "
        "into passages that a search can find; it calls no model and changes nothing about the "
        "document. If the same chunking (same parse, same chunker) is already queued, running, or "
        "done, that run is returned instead: with 202 while unfinished and 200 once it has "
        "succeeded. Refused with 409 if the document has no subject (`subject_required`) or the "
        "version has not been parsed (`parse_required`)."
    ),
    status_code=202,
    response_model=ProcessingRunResponse,
    responses={
        **problem_responses(404, 409),
        200: {"model": ProcessingRunResponse, "description": "Already chunked"},
    },
)
def start_document_version_chunking(
    document_id: UUID,
    version_id: UUID,
    response: Response,
    db: Annotated[Database, Depends(get_database)],
) -> ProcessingRunResponse:
    started = chunk_service.start_chunk(db, document_id, version_id)
    if started.run.status == "succeeded":
        response.status_code = 200
    return ProcessingRunResponse.from_run(started.run)


def get_embedder(request: Request) -> EmbeddingProvider:
    """The embedder the application was built with (the entry point chooses it, not a service)."""
    embedder: EmbeddingProvider = request.app.state.embedder
    return embedder


@router.post(
    "/documents/{document_id}/versions/{version_id}/embed",
    operation_id="startDocumentVersionEmbedding",
    summary="Embed a chunked version (in the background)",
    description=(
        "Queues the embedding of the chunks of the version's latest successful chunk run and "
        "returns the run with 202; the worker does it, so poll the run (`getProcessingRun`). The "
        "only embedder is a deterministic fake that compares patterns of characters and is for "
        "tests: its vectors say nothing about words, languages, or medicine. If an embedding of "
        "the same chunks by the same model is already queued, running, or done, that run is "
        "returned instead, whatever the version of the stage's code: with 202 while unfinished and "
        "200 once it has succeeded. Refused with 409 if the document has no subject "
        "(`subject_required`) or the version has no successful chunk run (`chunk_required`)."
    ),
    status_code=202,
    response_model=ProcessingRunResponse,
    responses={
        **problem_responses(404, 409),
        200: {"model": ProcessingRunResponse, "description": "Already embedded"},
    },
)
def start_document_version_embedding(
    document_id: UUID,
    version_id: UUID,
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    embedder: Annotated[EmbeddingProvider, Depends(get_embedder)],
) -> ProcessingRunResponse:
    started = embed_stage.start_embed(db, document_id, version_id, embedder)
    if started.run.status == "succeeded":
        response.status_code = 200
    return ProcessingRunResponse.from_run(started.run)


def _highlights(ranges: tuple[Highlight, ...]) -> list[HighlightResponse]:
    return [HighlightResponse(start=r.start, end=r.end) for r in ranges]


def _document(ref: DocumentRef) -> SearchDocumentResponse:
    return SearchDocumentResponse(
        document_id=ref.document_id,
        version_id=ref.version_id,
        version_number=ref.version_number,
        file_name=ref.file_name,
        document_type=ref.document_type,
        document_date=(
            PartialDateModel(
                value=ref.document_date.to_text(), precision=ref.document_date.precision
            )
            if ref.document_date
            else None
        ),
    )


def _passage(hit: PassageHit, method: PassageMethod) -> PassageHitResponse:
    return PassageHitResponse(
        chunk_id=hit.chunk_id,
        method=method,
        score=hit.score,
        text=hit.text,
        highlights=_highlights(hit.highlights),
        matched_terms=list(hit.matched_terms),
        segment_id=hit.segment_id,
        segment_path=hit.segment_path,
        segment_ordinal=hit.segment_ordinal,
        start_offset=hit.start_offset,
        end_offset=hit.end_offset,
        document=_document(hit.document),
    )


def _hybrid_passage(
    hit: HybridHit,
) -> HybridPassageHitResponse | HybridSemanticOnlyPassageHitResponse:
    """A hit of a hybrid answer. The words that matched are part of the hit only when the keyword
    method placed the passage (S5 decision D-08); for a passage that only the semantic method placed
    the fields are not there at all, and are not empty lists."""
    passage = hit.passage
    common = {
        "chunk_id": passage.chunk_id,
        "method": "hybrid",
        "score": hit.score,
        "text": passage.text,
        "segment_id": passage.segment_id,
        "segment_path": passage.segment_path,
        "segment_ordinal": passage.segment_ordinal,
        "start_offset": passage.start_offset,
        "end_offset": passage.end_offset,
        "document": _document(passage.document),
        "contributions": [
            ContributionResponse(method=c.method, rank=c.rank, score=c.score)
            for c in hit.contributions
        ],
    }
    if any(c.method == "keyword" for c in hit.contributions):
        return HybridPassageHitResponse(
            **common,  # type: ignore[arg-type]
            highlights=_highlights(passage.highlights),
            matched_terms=list(passage.matched_terms),
        )
    return HybridSemanticOnlyPassageHitResponse(**common)  # type: ignore[arg-type]


def hybrid_search_response(
    subject_id: UUID, found: HybridResults, embedder: EmbeddingProvider
) -> SearchResponse:
    """The response to a search by both methods, from the answer the hybrid service gives."""
    return SearchResponse(
        subject_id=subject_id,
        passages=HybridPassageResultsResponse(
            items=[_hybrid_passage(hit) for hit in found.items],
            total=found.total,
            truncated=found.total > len(found.items),
            coverage=EmbeddedCoverageResponse(
                embedded=found.coverage.embedded, not_embedded=found.coverage.not_embedded
            ),
            embedder=EmbedderResponse(provider=embedder.name, model=embedder.model),
            test_only=embedder.test_only,
        ),
        facts=FactResultsResponse(
            items=[_fact(hit) for hit in found.facts.items],
            total=found.facts.total,
            truncated=found.facts.total > len(found.facts.items),
        ),
    )


def _fact(hit: FactHit) -> FactHitResponse:
    return FactHitResponse(
        method="keyword",
        score=hit.score,
        fact=fact_response(hit.entry.fact),
        matched_fields=[
            FieldMatchResponse(field=m.field, text=m.text, highlights=_highlights(m.highlights))
            for m in hit.matched_fields
        ],
        matched_terms=list(hit.matched_terms),
        document=_document(hit.document),
    )


@router.get(
    "/subjects/{subject_id}/search",
    operation_id="searchSubject",
    summary="Search one subject's documents and facts for words",
    description=(
        "Finds, inside the named subject only, the **passages** of its chunked documents and the "
        "**facts** of its documents whose words contain the words of `q` (a plain phrase: words "
        "must all be present, `or` between words allows either, a minus before a word excludes "
        "it, and quotes ask for the words next to each other). Matching is by whole words, "
        "lower-cased, with no stemming and no synonyms. The two lists are ranked separately and "
        "never merged. Each hit says it was found by `keyword`, gives a score, and says where: a "
        "passage is a place in a document version (its segment and offsets), and a fact is "
        "returned exactly as the fact endpoints return it, with its state, certainty, and whether "
        "it is affirmed or negated. The matched words are given as ranges of the text, never as "
        "markup. A fact is matched on the words of its current revision only (a condition, an "
        "observation's name, value, unit, range and flag, a medication statement's substance, "
        "dose, route, frequency and the words of its status, a procedure, an event), never on the "
        "evidence quote, a time, or a concept. Facts a reviewer rejected are left out unless "
        "`verification_state` names `rejected`. A date range keeps the passages of versions "
        "whose recorded document date overlaps it and the facts whose stated period overlaps it "
        "(a period with no stated end is treated as continuing after its start), and never "
        "removes a version with no document date or a fact with no date. Passages are found only "
        "in versions that have been prepared for search (`startDocumentVersionChunking`). Refused "
        "with 422 if `q` has no word to look for. "
        "`mode=semantic` instead ranks the subject's embedded passages by how much their "
        "character patterns look like the phrase's, as the test-only fake embedder sees them: it "
        "understands no word, language, or medicine, and a similarity (a cosine, rounded to 6 "
        "decimals) is not a probability, a clinical measurement, or evidence of relevance. In that "
        "mode a passage hit has `method` `semantic` and marks no words, `passages` also carries "
        "`coverage` (how many passages in scope are embedded and how many are not), `embedder`, "
        "and `test_only`, and `passages.total` is the number of embedded passages in scope (there "
        "is no threshold). The facts list is the keyword list in every mode. A phrase with a "
        "search operator (a quotation mark, `or`, or a minus sign before a word) is refused with "
        "422 `operators_not_supported`; a phrase whose vector is all zero with 422 "
        "`phrase_not_embeddable`; an embedder that cannot answer, or whose answer fails a check, "
        "with 503 `embedder_unavailable`. A request is answered in its mode or refused, never "
        "answered in another. `mode=hybrid` fuses the two: the keyword list (the same words, the "
        "same order) and the semantic list, by reciprocal rank fusion over the first 100 of each, "
        "with the exact fused score (the sum of 1 / (60 + rank) over the methods that placed the "
        "passage) as the hit's `score` and `contributions` giving each method's own rank and own "
        "score. `passages.total` is then the number of distinct passages that either list placed. "
        "A hit that only the semantic list placed has no `highlights` and no `matched_terms`. "
        "Hybrid mode is answered in hybrid mode even when one list is empty; `coverage` says what "
        "was embedded."
    ),
    response_model=SearchResponse,
    responses=problem_responses(404, 503),
)
def search_subject(
    subject_id: UUID,
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    embedder: Annotated[EmbeddingProvider, Depends(get_embedder)],
    q: Annotated[
        str,
        Query(
            min_length=1,
            max_length=MAX_QUERY_CHARS,
            description="The words to look for, as a plain phrase",
        ),
    ],
    document_type: Annotated[
        list[DocumentType] | None,
        Query(description="Only documents of these types (repeat the parameter); all by default"),
    ] = None,
    verification_state: Annotated[
        list[VerificationState] | None,
        Query(
            description="Only facts in these states (repeat the parameter); "
            "everything but rejected by default"
        ),
    ] = None,
    date_from: Annotated[
        date | None, Query(description="Keep what is dated on or after this day")
    ] = None,
    date_to: Annotated[
        date | None, Query(description="Keep what is dated on or before this day")
    ] = None,
    limit: Annotated[
        int, Query(ge=1, le=MAX_LIMIT, description="At most this many of each list")
    ] = DEFAULT_LIMIT,
    mode: Annotated[
        SearchMode,
        Query(
            description="How passages are found: `keyword` (the default), `semantic`, or `hybrid`"
        ),
    ] = "keyword",
) -> SearchResponse:
    filters = SearchFilters(
        document_types=tuple(dict.fromkeys(document_type)) if document_type else None,
        states=tuple(dict.fromkeys(verification_state)) if verification_state else DEFAULT_STATES,
        date_from=date_from,
        date_to=date_to,
    )
    response.headers["Cache-Control"] = "private, no-store"
    if mode == "hybrid":
        return hybrid_search_response(
            subject_id,
            hybrid_service.search_subject_hybrid(
                db, subject_id, q, filters=filters, limit=limit, embedder=embedder
            ),
            embedder,
        )
    if mode == "semantic":
        found = semantic_service.search_subject_by_meaning(
            db, subject_id, q, filters=filters, limit=limit, embedder=embedder
        )
        return SearchResponse(
            subject_id=subject_id,
            passages=SemanticPassageResultsResponse(
                items=[_passage(hit, "semantic") for hit in found.passages.items],
                total=found.passages.total,
                truncated=found.passages.total > len(found.passages.items),
                coverage=EmbeddedCoverageResponse(
                    embedded=found.coverage.embedded, not_embedded=found.coverage.not_embedded
                ),
                embedder=EmbedderResponse(provider=embedder.name, model=embedder.model),
                test_only=embedder.test_only,
            ),
            facts=FactResultsResponse(
                items=[_fact(hit) for hit in found.facts.items],
                total=found.facts.total,
                truncated=found.facts.total > len(found.facts.items),
            ),
        )
    results = search_service.search_subject(db, subject_id, q, filters=filters, limit=limit)
    return SearchResponse(
        subject_id=subject_id,
        passages=PassageResultsResponse(
            items=[_passage(hit, "keyword") for hit in results.passages.items],
            total=results.passages.total,
            truncated=results.passages.total > len(results.passages.items),
        ),
        facts=FactResultsResponse(
            items=[_fact(hit) for hit in results.facts.items],
            total=results.facts.total,
            truncated=results.facts.total > len(results.facts.items),
        ),
    )
