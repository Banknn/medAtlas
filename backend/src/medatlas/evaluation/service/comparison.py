"""The M12 comparison of keyword, semantic, and hybrid retrieval against chance (specification v1).

It asks the three methods the frozen comparison queries over one dataset's prepared and embedded
batch, scores them with the definitions of `retrieval_eval`, and sets each class's values beside the
exact chance baseline and the chance band of `chance.py`: a value is above, inside, or below its
band, and one method *beats* another only under the owner's rule (EV-03). A literal mention is a
count in the per-query table and nothing more; the strata are unavailable. The report holds counts,
rates, and identifiers, never the words of a note or of a query.

Nothing is trusted that the manifest does not vouch for: the queries, the specification, the
resolution, and the dataset must have the SHA-256 the manifest records, and the resolution of the
frozen set must be what the database says (the places, the relevant passages), or the run stops.
"""

import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any
from uuid import UUID

from medatlas.ai.type.embedding import EmbeddingProvider
from medatlas.evaluation.service import chance, retrieval_eval
from medatlas.evaluation.type.comparison import (
    METRICS,
    Absent,
    Band,
    Cell,
    ClassRow,
    ComparisonError,
    ComparisonReport,
    Exact,
    Method,
    PassageKey,
    QueryRow,
)
from medatlas.evaluation.type.retrieval import CUTOFFS
from medatlas.extraction.service import golden_eval
from medatlas.extraction.type.golden import GoldenFile
from medatlas.fact.service.proposal_key import normalise
from medatlas.platform.db import Database

METHODS: tuple[Method, ...] = ("keyword", "semantic", "hybrid")
PAIRS: tuple[tuple[Method, Method], ...] = (
    ("keyword", "semantic"),
    ("keyword", "hybrid"),
    ("semantic", "hybrid"),
)
Range = tuple[int, int]
Place = tuple[str, str]  # (the key of a note in the dataset, the path of one of its segments)
FROZEN_FILES = (
    "m12-comparison-queries-v1.json",
    "m12-comparison-specification-v1.md",
    "m12-comparison-resolution-v1.json",
)
MANIFEST = "m12-comparison-freeze-manifest.json"


# --- the frozen inputs ----------------------------------------------------------------------------


class Frozen:
    """The frozen query set, the resolution, and the manifest, verified against each other."""

    def __init__(self, queries_path: Path) -> None:
        self.directory = queries_path.parent
        try:
            self.manifest: dict[str, Any] = self._json(self.directory / MANIFEST)
            self.hashes = self._verified()
            queries = self._json(self.directory / FROZEN_FILES[0])
            self.queries: list[dict[str, Any]] = queries["queries"]
            self.classes: dict[str, str] = queries["classes"]
            self.resolution: dict[str, Any] = self._json(self.directory / FROZEN_FILES[2])
            self.parameters: dict[str, Any] = self.manifest["parameters"]
            different = (
                queries_path.name != FROZEN_FILES[0]
                or self.parameters["domain"].encode() != chance.DOMAIN
                or self.parameters["seed"].encode() != chance.SEED
            )
        except (KeyError, TypeError, AttributeError) as error:
            raise ComparisonError(
                "a frozen file is not in the form the comparison reads"
            ) from error
        if different:
            raise ComparisonError("the query set is not the frozen one, or the constants differ")

    @staticmethod
    def _json(path: Path) -> Any:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ComparisonError(f"cannot read {path.name}") from error

    def _verified(self) -> dict[str, str]:
        """The SHA-256 of each frozen file, checked against the manifest."""
        found: dict[str, str] = {}
        for entry in self.manifest["files"]:
            name = Path(entry["path"]).name
            try:
                digest = hashlib.sha256((self.directory / name).read_bytes()).hexdigest()
            except OSError as error:
                raise ComparisonError(f"cannot read {name}") from error
            if digest != entry["sha256"]:
                raise ComparisonError(f"{name} is not the frozen file: a frozen file is replaced")
            found[name] = digest
        if sorted(found) != sorted(FROZEN_FILES):
            raise ComparisonError("the manifest does not name the frozen files")
        return found

    def check_dataset(self, golden: GoldenFile, golden_path: Path) -> str:
        """The SHA-256 of the dataset file, which the manifest must list under its name."""
        digest = hashlib.sha256(golden_path.read_bytes()).hexdigest()
        for entry in self.manifest["inputs"]["datasets"]:
            if entry["name"] == golden.name and entry["sha256"] == digest:
                return digest
        raise ComparisonError("this dataset file is not one of the frozen inputs")

    def resolution_of(self, dataset: str) -> dict[str, dict[str, Any]]:
        for entry in self.resolution["datasets"]:
            if entry["dataset"] == dataset:
                return {q["id"]: q for q in entry["queries"]}
        raise ComparisonError("the frozen resolution has no entry for this dataset")


# --- the universe and the relevant passages --------------------------------------------------


def stored_passages(db: Database, key_of: Mapping[UUID, str]) -> list[PassageKey]:
    """Every passage in scope (each version's latest succeeded chunk run), by its stable key."""
    with db.transaction() as conn:
        rows = conn.execute(
            """
            WITH current_runs AS (
                SELECT DISTINCT ON (r.document_version_id) r.id
                FROM processing_run AS r
                WHERE r.stage = 'chunk' AND r.status = 'succeeded'
                  AND r.document_version_id = ANY(%s)
                ORDER BY r.document_version_id, r.finished_at DESC, r.id DESC
            )
            SELECT c.document_version_id, s.path, c.start_offset, c.end_offset
            FROM text_chunk AS c
            JOIN current_runs AS cr ON cr.id = c.processing_run_id
            JOIN segment AS s ON s.id = c.segment_id
            """,
            (list(key_of),),
        ).fetchall()
    return sorted(
        (key_of[row["document_version_id"]], row["path"], row["start_offset"], row["end_offset"])
        for row in rows
    )


def statements_of(golden: GoldenFile) -> dict[str, dict[Place, list[Range]]]:
    """The key's statements by their normalised words: the places, and the quote ranges in each."""
    found: dict[str, dict[Place, list[Range]]] = defaultdict(lambda: defaultdict(list))
    for document in sorted(golden.documents, key=lambda d: d.key):
        for item in golden_eval.keyed_items(document):
            found[normalise(item.words)][(document.key, item.segment_path)].append(
                (item.start, item.end)
            )
    return {words: dict(places) for words, places in found.items()}


def relevant_places(
    term: str,
    statements: Mapping[str, Mapping[Place, Sequence[Range]]],
    universe: Sequence[PassageKey],
) -> dict[Place, list[int]]:
    """The relevant places of a target and, in each, the indexes of its relevant passages: those
    that lie in the place and overlap a quote (the rule of `retrieval_eval.score_query`)."""
    quotes = statements.get(normalise(term), {})
    found: dict[Place, list[int]] = {}
    for place in sorted(quotes):
        indexes = [
            i
            for i, (document, path, start, end) in enumerate(universe)
            if (document, path) == place
            and any(start < q_end and q_start < end for q_start, q_end in quotes[place])
        ]
        if indexes:
            found[place] = indexes
    return found


# --- running ----------------------------------------------------------------------------------


def _mean(values: Sequence[Fraction]) -> Fraction:
    return sum(values, Fraction(0)) / len(values)


def _asked(
    db: Database,
    subject_ids: Sequence[UUID],
    text: str,
    method: Method,
    embedder: EmbeddingProvider,
    key_of: Mapping[UUID, str],
    index_of: Mapping[PassageKey, int],
) -> tuple[list[int], list[float]]:
    """The universe indexes of a method's first passages for a phrase, and their scores."""
    hits = retrieval_eval.ask(db, subject_ids, text, method, embedder)
    order = []
    for hit in hits:
        key = (key_of[hit.document.version_id], hit.segment_path, hit.start_offset, hit.end_offset)
        if key not in index_of:
            raise ComparisonError("a method returned a passage that is not in the universe")
        order.append(index_of[key])
    return order, [hit.score for hit in hits]


def compare(
    db: Database,
    subject_ids: Sequence[UUID],
    golden: GoldenFile,
    frozen: Frozen,
    *,
    dataset_sha256: str,
    embedder: EmbeddingProvider,
    draws: int | None = None,
    escalate: bool = True,
) -> ComparisonReport:
    """Ask the three methods the frozen queries over one dataset and set them against chance."""
    key_of = retrieval_eval.documents_by_key(db, subject_ids, golden)
    universe = stored_passages(db, key_of)
    index_of = {key: i for i, key in enumerate(universe)}
    resolved = frozen.resolution_of(golden.name)
    statements = statements_of(golden)

    kept: list[dict[str, Any]] = []
    dropped: list[str] = []
    relevance: dict[str, chance.Relevance] = {}
    exact = {}
    for query in frozen.queries:
        if query["class"] == "absent_concept":
            continue
        places = relevant_places(query["target"]["term"], statements, universe)
        counts = sorted((p[0], p[1], len(ix)) for p, ix in places.items())
        listed = sorted(tuple(row) for row in resolved[query["id"]]["relevant_in_each_place"])
        if counts != listed:
            raise ComparisonError("the frozen resolution is not what the database holds")
        if not places:
            dropped.append(query["id"])
            continue
        kept.append(query)
        place_of = {i: n for n, (_, ix) in enumerate(sorted(places.items())) for i in ix}
        relevance[query["id"]] = chance.Relevance(query["id"], place_of, len(places))
        exact[query["id"]] = chance.exact_of(len(universe), [len(ix) for ix in places.values()])

    # what each method returned for each kept query
    values: dict[str, dict[Method, dict[str, Fraction]]] = {}
    first: dict[str, dict[Method, int | None]] = {}
    for query in kept:
        values[query["id"]], first[query["id"]] = {}, {}
        for method in METHODS:
            order, _ = _asked(db, subject_ids, query["text"], method, embedder, key_of, index_of)
            values[query["id"]][method] = chance.metrics_of_order(order, relevance[query["id"]])
            first[query["id"]][method] = next(
                (r for r, i in enumerate(order, start=1) if i in relevance[query["id"]].place_of),
                None,
            )

    absent = []
    for query in frozen.queries:
        if query["class"] != "absent_concept":
            continue
        returned: dict[Method, int] = {}
        top: dict[Method, float | None] = {}
        for method in METHODS:
            order, scores = _asked(
                db, subject_ids, query["text"], method, embedder, key_of, index_of
            )
            returned[method], top[method] = len(order), (scores[0] if scores else None)
        absent.append(Absent(query["id"], returned, top))

    k_draws = draws if draws is not None else int(frozen.parameters["k_permutations"])
    escalated = False
    names = {q["class"] for q in kept}
    members = {c: [q["id"] for q in kept if q["class"] == c] for c in frozen.classes if c in names}
    ordered = [relevance[q["id"]] for q in kept]
    ke = chance.Universe(tuple(chance.key_bytes(k) for k in universe))
    while True:
        per_query = chance.draws_of(golden.name, ke, ordered, k_draws) if ordered else {}
        class_bands = {
            (cls, metric): chance.band_of(series, chance.UNIT * len(ids))
            for cls, ids in members.items()
            for metric, series in chance.class_draws(per_query, ids).items()
        }
        if escalate and not escalated and not all(b.halves_agree for b in class_bands.values()):
            k_draws, escalated = k_draws * 10, True  # the rule of section 6, fixed before the run
            continue
        break

    classes = []
    for cls in frozen.classes:
        if cls == "absent_concept":
            continue
        ids = members.get(cls, [])
        listed_dropped = tuple(
            q["id"] for q in frozen.queries if q["class"] == cls and q["id"] in dropped
        )
        cells = []
        for metric in METRICS if ids else ():
            chance_value = _mean([_exact_value(exact[q], metric) for q in ids])
            band = class_bands[(cls, metric)]
            got = {m: _mean([values[q][m][metric] for q in ids]) for m in METHODS}
            cells.append(
                Cell(
                    metric=metric,
                    chance=chance_value,
                    band=band,
                    values=got,
                    positions={m: chance.position(got[m], band) for m in METHODS},
                    beats=tuple(
                        (a, b)
                        for a in METHODS
                        for b in METHODS
                        if a != b and chance.beats(got[a], got[b], band)
                    ),
                )
            )
        classes.append(
            ClassRow(
                name=cls,
                queries=tuple(ids),
                dropped=listed_dropped,
                cells=tuple(cells),
                no_hit={m: sum(1 for q in ids if first[q][m] is None) for m in METHODS},
                expected_no_hit=math.fsum(float(exact[q].no_hit) for q in ids),
            )
        )

    rows = []
    for query in kept:
        ident = query["id"]
        info = resolved[ident]
        rows.append(
            QueryRow(
                ident=ident,
                cls=query["class"],
                passages=len(universe),
                places=info["places"],
                relevant_passages=info["relevant_passages"],
                exact=exact[ident],
                values=values[ident],
                first_rank=first[ident],
                mentions=info["mentions"],
                bands={m: chance.band_of(per_query[ident][m], chance.UNIT) for m in METRICS},
            )
        )
    return ComparisonReport(
        dataset=golden.name,
        version=golden.version,
        dataset_sha256=dataset_sha256,
        passages=len(universe),
        draws=k_draws,
        escalated=escalated,
        classes=tuple(classes),
        queries=tuple(rows),
        absent=tuple(absent),
        dropped=tuple(dropped),
        frozen=dict(frozen.hashes),
    )


def _exact_value(exact: Exact, metric: str) -> Fraction:
    if metric == "mrr":
        return exact.mrr
    return exact.recall[int(metric.split("@")[1])]


# --- the report -------------------------------------------------------------------------------


def _band(band: Band) -> str:
    return (
        f"[{float(band.lower):.4f}, {float(band.upper):.4f}] "
        f"width {float(band.upper - band.lower):.4f}"
    )


def format_comparison(report: ComparisonReport) -> list[str]:
    """The comparison as lines for a terminal: counts, rates, and identifiers only."""
    lines = [
        f"comparison against chance: {report.dataset} v{report.version} "
        f"(dataset sha256 {report.dataset_sha256[:12]}, {report.passages} passages)",
        "frozen: " + ", ".join(f"{n} {h[:12]}" for n, h in sorted(report.frozen.items())),
        f"band: {report.draws} permutations (SHA-256, never a random generator), nearest rank 2.5 "
        "and "
        f"97.5"
        + (
            "; raised from the frozen count because the two halves did not agree"
            if report.escalated
            else ""
        ),
        f"queries dropped for this dataset (no relevant place), never scored as zero: "
        f"{', '.join(report.dropped) if report.dropped else 'none'}",
        "strata: unavailable (KeyedItem carries no polarity or experiencer; none is inferred)",
        "a literal mention is a descriptive count in the per-query table and is never relevance",
    ]
    for row in report.classes:
        lines.append("")
        lines.append(
            f"class {row.name}: {len(row.queries)} queries"
            + (f"; dropped {', '.join(row.dropped)}" if row.dropped else "")
        )
        if not row.queries:
            lines.append("  no query is left in this class for this dataset: nothing to compare")
            continue
        lines.append(
            f"  a class of {len(row.queries)} queries has a wide and coarse chance band; it is "
            "shown, "
            "not narrowed, and 'beats' may be impossible (specification, section 8)"
        )
        for cell in row.cells:
            lines.append(
                f"  {cell.metric:<9} chance {float(cell.chance):.4f}  band {_band(cell.band)}  "
                f"halves {'agree' if cell.band.halves_agree else 'DISAGREE'}  "
                f"mean of draws {float(cell.band.mean_of_draws):.4f}"
            )
            lines.append(
                "     "
                + "   ".join(
                    f"{m} {float(cell.values[m]):.4f} {cell.positions[m]}" for m in METHODS
                )
                + "   | a-b: "
                + ", ".join(
                    f"{a[:3]}-{b[:3]} {float(cell.values[a] - cell.values[b]):+.4f}"
                    for a, b in PAIRS
                )
                + f"; h {float(cell.band.half_width):.4f}"
                + (
                    "; BEATS: " + ", ".join(f"{a} beats {b}" for a, b in cell.beats)
                    if cell.beats
                    else ""
                )
            )
        lines.append(
            "  no hit (expected under chance "
            f"{row.expected_no_hit:.2f}): " + ", ".join(f"{m} {row.no_hit[m]}" for m in METHODS)
        )
    lines += [
        "",
        "per query (exact chance values; each method's r@1 r@5 r@10 MRR; first relevant rank)",
    ]
    for q in report.queries:
        lines.append(
            f"  {q.ident} {q.cls}: N {q.passages} P {q.places} M {q.relevant_passages}; chance "
            + " ".join(f"{float(q.exact.recall[k]):.4f}" for k in CUTOFFS)
            + f" {float(q.exact.mrr):.4f}, no hit {float(q.exact.no_hit):.4f}; mentions "
            f"both {q.mentions['both']} key-only {q.mentions['key_only']} "
            f"mention-only {q.mentions['mention_only']}"
        )
        for m in METHODS:
            lines.append(
                f"      {m:<8} "
                + " ".join(f"{float(q.values[m][metric]):.4f}" for metric in METRICS)
                + f"  rank {q.first_rank[m] if q.first_rank[m] is not None else '-'}"
            )
    lines += [
        "",
        "per-query bands from the same draws (shown, never used for a position or 'beats')",
    ]
    for q in report.queries:
        lines.append(f"  {q.ident}: " + "  ".join(f"{m} {_band(q.bands[m])}" for m in METRICS))
    lines += [
        "",
        "absent concepts: a property check (passages returned of 10 asked, top score), no metric",
    ]
    for a in report.absent:
        lines.append(
            f"  {a.ident}: "
            + ", ".join(
                f"{m} {a.returned[m]}"
                + (f" top {a.top_score[m]:.6f}" if a.top_score[m] is not None else "")
                for m in METHODS
            )
        )
    lines.append(
        "note: diagnostics of three methods on invented text with a test-only embedder that "
        "does not "
        "understand words; no statement about real semantic quality follows. 'beats' is used only "
        "under the owner's rule (both above the band and the difference above half its width)."
    )
    return lines
