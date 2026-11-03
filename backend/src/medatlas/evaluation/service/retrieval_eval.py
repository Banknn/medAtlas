"""The retrieval evaluation: labelled queries from an answer key, scored over the real index.

For every statement a golden file's key lists, the words the key gives it are a query, and the
passages where the key lists a statement with those same words are the ones that should come back
(ADR-0024, D6). The queries are then run through the real search, over the real index, in a
database where the dataset's documents have been parsed and chunked, and scored with:

* **recall@k**: of the places that should be found, how many were, in the top k, divided by the
  smaller of k and the number of places (so a query with 30 places is not penalised for returning
  only 10 results);
* **MRR**: the mean of 1 / the rank of the first relevant passage (0 if there is none).

**What this measures, and what it does not.** The queries are the key's own words, so the numbers
are an *exact-keyword baseline over invented text*: they show that the index finds the passage that
contains the words and how the ranking orders passages that contain them. They cannot show recall
lost to an abbreviation or a synonym (the key labels a statement by the words it was written with),
and they say nothing about real notes. The text is generated, English, and from short lists.
M12's semantic retrieval is to be compared on the same queries.

By default the real keyword search answers, as in M11, and nothing is embedded. With `semantic` or
`hybrid` named in `methods` (the command's `--methods`, never a default) the chunks must also have
been embedded by the embedder given (in the command, the fake, test-only one and no other: ADR-0025,
sixth addendum), and those methods are asked the same queries in the words form only, because they
refuse the quoted phrase form. A method is never answered by another. The report says which method
each line is of, and how many of the passages it counts were embedded (all of them, or the run is
refused).
"""

from collections import defaultdict
from collections.abc import Sequence
from hashlib import sha256
from uuid import UUID

from medatlas.ai.type.embedding import EmbeddingProvider
from medatlas.evaluation.type.retrieval import (
    CUTOFFS,
    MODES,
    LabelledQuery,
    Method,
    Metrics,
    Mode,
    ModeReport,
    Place,
    QueryScore,
    RetrievalEvalError,
    RetrievalReport,
)
from medatlas.extraction.service import golden_eval
from medatlas.extraction.type.golden import GoldenDocument, GoldenFile, Kind
from medatlas.fact.service.proposal_key import normalise
from medatlas.platform.db import Database
from medatlas.search.service import multi_subject_search, preparation, search_service
from medatlas.search.type.search import PassageHit

DEPTH = max(CUTOFFS)


# --- the queries: pure ----------------------------------------------------------------------------


def labelled_queries(documents: Sequence[GoldenDocument]) -> list[LabelledQuery]:
    """One query for each distinct (kind, words) of the key, with every place that states them.

    Words that are the same once case and white space are ignored are the same words. A place is
    relevant to a query if the key lists, in that segment, a statement of any kind with those words;
    a query is answered by any of them.
    """
    stated: dict[str, dict[Place, list[tuple[int, int]]]] = defaultdict(lambda: defaultdict(list))
    first_form: dict[tuple[Kind, str], str] = {}
    for document in sorted(documents, key=lambda d: d.key):
        for item in golden_eval.keyed_items(document):
            words = normalise(item.words)
            place = Place(document.key, item.segment_path)
            stated[words][place].append((item.start, item.end))
            first_form.setdefault((item.kind, words), item.words)
    queries = [
        LabelledQuery(
            kind=kind,
            words=first_form[(kind, words)],
            relevant={place: tuple(ranges) for place, ranges in stated[words].items()},
        )
        for kind, words in sorted(first_form, key=lambda pair: (pair[0], pair[1]))
    ]
    return [q for q in queries if q.text("words").strip()]


# --- scoring: pure --------------------------------------------------------------------------------


def score_query(
    query: LabelledQuery,
    retrieved: Sequence[tuple[Place, int, int]],
) -> QueryScore:
    """Score one query's ranked answer: each item is the place and character range of a passage."""
    relevant_places = set(query.relevant)

    def relevant(place: Place, start: int, end: int) -> bool:
        return any(
            start < r_end and r_start < end for r_start, r_end in query.relevant.get(place, ())
        )

    first_rank: int | None = None
    found_at: dict[int, int] = {}
    for cutoff in CUTOFFS:
        found = {
            place
            for place, start, end in retrieved[:cutoff]
            if place in relevant_places and relevant(place, start, end)
        }
        found_at[cutoff] = len(found)
    for rank, (place, start, end) in enumerate(retrieved, start=1):
        if place in relevant_places and relevant(place, start, end):
            first_rank = rank
            break
    return QueryScore(
        query=query, first_rank=first_rank, found_at=found_at, retrieved=len(retrieved)
    )


def metrics_of(scores: Sequence[QueryScore]) -> Metrics:
    count = len(scores)
    if count == 0:
        return Metrics(queries=0, recall=dict.fromkeys(CUTOFFS, 0.0), mrr=0.0, no_hit=0)
    recall = {
        cutoff: sum(s.found_at[cutoff] / min(len(s.query.relevant), cutoff) for s in scores) / count
        for cutoff in CUTOFFS
    }
    mrr = sum(1 / s.first_rank for s in scores if s.first_rank) / count
    return Metrics(
        queries=count,
        recall=recall,
        mrr=mrr,
        no_hit=sum(1 for s in scores if s.first_rank is None),
    )


def mode_report(mode: Mode, scores: Sequence[QueryScore], method: Method = "keyword") -> ModeReport:
    by_kind: dict[Kind, Metrics] = {}
    for kind in sorted({s.query.kind for s in scores}):
        by_kind[kind] = metrics_of([s for s in scores if s.query.kind == kind])
    return ModeReport(mode=mode, overall=metrics_of(scores), by_kind=by_kind, method=method)


# --- the database: preparing and asking -----------------------------------------------------------


def documents_by_key(
    db: Database, subject_ids: Sequence[UUID], golden: GoldenFile
) -> dict[UUID, str]:
    """Which golden document each stored version is, by the bytes: the dataset's key for a version.

    Raises `RetrievalEvalError` if a document of the file is not among these subjects' documents,
    so a dataset is never scored against a database that holds another one.
    """
    by_hash = {sha256(d.text.encode("utf-8")).hexdigest(): d.key for d in golden.documents}
    found: dict[UUID, str] = {}
    for stored in preparation.stored_versions(db, subject_ids):
        key = by_hash.get(stored.content_hash)
        if key is not None:
            found[stored.version_id] = key
    if sorted(found.values()) != sorted(by_hash.values()):
        raise RetrievalEvalError("the database does not hold the documents of this dataset")
    return found


def _asked(methods: Sequence[Method], modes: Sequence[Mode]) -> list[tuple[Method, Mode]]:
    """Which (method, form) pairs are asked, in order. Semantic and hybrid search refuse the quoted
    phrase form, so they are asked in the words form only."""
    return [
        (method, mode)
        for method in methods
        for mode in modes
        if method == "keyword" or mode == "words"
    ]


def _require_complete_embeddings(
    db: Database, subject_ids: Sequence[UUID], embedder: EmbeddingProvider | None, passages: int
) -> int:
    """How many passages are embedded, or `RetrievalEvalError` unless they are exactly `passages`.

    Semantic and hybrid search rank only embedded passages, so a partial embedding would measure
    the coverage and not the method. `passages` is the number the report prints as the candidate
    universe; the embedded passages (the latest chunk run of each version) must be exactly those,
    so that every method is asked about one population and the report says which.

    The coverage is read in a transaction of its own, before the queries, and each query then reads
    its own snapshot. Nothing writes between them in this process once `prepare` has returned, and
    nothing in the code enforces that.
    """
    if embedder is None:
        raise RetrievalEvalError("semantic and hybrid search need an embedder")
    coverage = multi_subject_search.coverage_of(db, subject_ids, embedder)
    if coverage.embedded == 0 or coverage.not_embedded != 0:
        raise RetrievalEvalError("the passages are not all embedded by the embedder's model")
    if coverage.embedded != passages:
        raise RetrievalEvalError("the embedded passages are not the passages the report counts")
    return coverage.embedded


def _passages(
    db: Database,
    subject_ids: Sequence[UUID],
    text: str,
    method: Method,
    embedder: EmbeddingProvider | None,
) -> list[PassageHit]:
    """The method's best `DEPTH` passages for the phrase, in its order."""
    if method == "keyword":
        return search_service.search_passages(db, subject_ids, text, limit=DEPTH).items
    if embedder is None:
        raise RetrievalEvalError("semantic and hybrid search need an embedder")
    if method == "semantic":
        return multi_subject_search.search_subjects_by_meaning(
            db, subject_ids, text, limit=DEPTH, embedder=embedder
        ).items
    return [
        hit.passage
        for hit in multi_subject_search.search_subjects_hybrid(
            db, subject_ids, text, limit=DEPTH, embedder=embedder
        ).items
    ]


def ask(
    db: Database,
    subject_ids: Sequence[UUID],
    text: str,
    method: Method,
    embedder: EmbeddingProvider | None,
) -> list[PassageHit]:
    """The method's best `DEPTH` passages for the phrase, in its order (the comparison asks)."""
    return _passages(db, subject_ids, text, method, embedder)


def evaluate(
    db: Database,
    subject_ids: Sequence[UUID],
    golden: GoldenFile,
    *,
    modes: Sequence[Mode] = MODES,
    methods: Sequence[Method] = ("keyword",),
    embedder: EmbeddingProvider | None = None,
) -> RetrievalReport:
    """Run every labelled query of the file over the subjects' chunked documents and score them.

    By default only keyword search is asked, as in M11. With `semantic` or `hybrid` in `methods`
    the passages must all be embedded by `embedder` first (`RetrievalEvalError` otherwise), and a
    method is never answered by another: nothing falls back to keyword search.
    """
    key_of = documents_by_key(db, subject_ids, golden)
    passages = _passage_count(db, list(key_of))
    embedded = (
        _require_complete_embeddings(db, subject_ids, embedder, passages)
        if any(method != "keyword" for method in methods)
        else None
    )
    queries = labelled_queries(golden.documents)
    asked = _asked(methods, modes)
    scores: dict[tuple[Method, Mode], list[QueryScore]] = {pair: [] for pair in asked}
    for query in queries:
        for method, mode in asked:
            hits = _passages(db, subject_ids, query.text(mode), method, embedder)
            scores[(method, mode)].append(
                score_query(
                    query,
                    [
                        (
                            Place(key_of[hit.document.version_id], hit.segment_path),
                            hit.start_offset,
                            hit.end_offset,
                        )
                        for hit in hits
                        if hit.document.version_id in key_of
                    ],
                )
            )
    return RetrievalReport(
        dataset=golden.name,
        version=golden.version,
        documents=len(key_of),
        passages=passages,
        queries=len(queries),
        modes=tuple(mode_report(mode, scores[(method, mode)], method) for method, mode in asked),
        embedded_passages=embedded,
        embedder_model=embedder.model if embedded is not None and embedder is not None else None,
    )


def _passage_count(db: Database, version_ids: Sequence[UUID]) -> int:
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT count(*) AS n FROM text_chunk WHERE document_version_id = ANY(%s)",
            (list(version_ids),),
        ).fetchone()
    assert row is not None  # noqa: S101  (count always yields a row)
    return int(row["n"])


# --- the report -----------------------------------------------------------------------------------


def _line(label: str, metrics: Metrics) -> str:
    recalls = "  ".join(f"recall@{k} {metrics.recall[k]:.3f}" for k in CUTOFFS)
    return (
        f"  {label:<14} {metrics.queries:>4} queries  {recalls}"
        f"  MRR {metrics.mrr:.3f}  no hit {metrics.no_hit}"
    )


def format_report(report: RetrievalReport) -> list[str]:
    """The numbers, as lines for a terminal. Counts and rates only: no document or query text."""
    lines = [
        f"retrieval baseline: {report.dataset} v{report.version} "
        f"({report.documents} documents, {report.passages} passages, {report.queries} queries)"
    ]
    if report.embedded_passages is not None:
        lines.append(f"embedded: {report.embedded_passages} of {report.passages} passages")
    for mode in report.modes:
        lines.append(
            f"mode {mode.mode}" if mode.method == "keyword" else f"mode {mode.mode}, {mode.method}"
        )
        lines.append(_line("all", mode.overall))
        lines.extend(_line(kind, metrics) for kind, metrics in mode.by_kind.items())
    if any(mode.method != "keyword" for mode in report.modes):
        lines.append(
            "note: the queries are the answer key's own words, so every method is asked for words "
            "the passages contain; semantic and hybrid search use the test-only embedder, and "
            "these numbers say nothing about real semantic quality, synonyms, or real notes"
        )
    else:
        lines.append(
            "note: the queries are the answer key's own words, so these numbers are an "
            "exact-keyword baseline over invented text, and say nothing about synonyms, "
            "abbreviations, or real notes"
        )
    return lines
