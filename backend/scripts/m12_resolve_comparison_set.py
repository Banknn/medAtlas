"""Resolve the M12 comparison query set against the committed datasets: read-only, no database.

Step 3 of the freeze procedure of `m12-comparison-specification-v1.md` (section 11). For every query
of the set and for each dataset it reads, it gives what the evaluation will need to compute the
chance baseline of a query: the candidate universe N (every passage of the dataset: each segment of
each note, cut by the real parser and the real chunker, as the pipeline stores them), the relevant
places of the query's target (the places where the answer key lists a statement with the target's
words, of any kind), their number P, the relevant passages M (a passage is relevant if it lies in a
relevant place and overlaps the character range of one of the key's quotes there: the rule of
`retrieval_eval.score_query`), and the number m_p of relevant passages in each place. A query whose
target has no relevant place in a dataset is dropped for that dataset and listed.

Descriptive counts, and nothing computed from them: for each target, how many places hold both a key
statement and a literal mention of the target's words, only a key statement, and only a mention (the
counting rules of probe T7, version 1). A literal mention is not relevance and no metric is derived
from it (ADR-0025, sixth addendum). For each `absent_concept` query it checks, by whole words, that
no passage of the dataset holds the query's words, which is the property the class assumes.

Polarity and experiencer strata are not resolved: they are unavailable in M12 S6 (`KeyedItem` does
not carry them; ADR-0025, sixth addendum, A(4)). The output holds counts, the identifiers of the
queries, and the identifiers of the notes and segments of a dataset (`doc-017`, `p3`); it holds no
word of a note. It reads only the files it is given, never a database, a model, or the network.

    cd backend && UV_OFFLINE=1 uv run python -I scripts/m12_resolve_comparison_set.py \\
        --queries <queries file> --dataset <dataset file> [--dataset <another>] [--out <file>]

Each dataset is resolved on its own and nothing is added across datasets.
"""

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from medatlas.document.service.parsers import parser_for
from medatlas.extraction.service import golden_eval
from medatlas.extraction.type.golden import GoldenDocument, GoldenFileError
from medatlas.fact.service.proposal_key import normalise
from medatlas.search.service import chunker

RESOLUTION_VERSION = 1

# The tokens of probe T7, version 1 (rule 4): a run of letters and digits, "_" a separator.
_TOKEN = re.compile(r"[^\W_]+")

Place = tuple[str, str]  # (the key of a note in the dataset, the path of one of its segments)
Range = tuple[int, int]


class ResolveError(Exception):
    """An input cannot be resolved. Carries no file content."""


# --- pure: the passages, the key, the literal mentions -------------------------------------------


def tokens(text: str) -> list[str]:
    """The tokens of a text (T7 rules 1 and 4)."""
    return _TOKEN.findall(normalise(text))


def count_sequence(wanted: Sequence[str], text: Sequence[str]) -> int:
    """Occurrences of `wanted` as consecutive items of `text`, left to right, without overlap."""
    if not wanted:
        return 0
    found = at = 0
    while at + len(wanted) <= len(text):
        if list(text[at : at + len(wanted)]) == list(wanted):
            found += 1
            at += len(wanted)
        else:
            at += 1
    return found


def passages_of(documents: Sequence[GoldenDocument]) -> dict[Place, list[tuple[Range, list[str]]]]:
    """Every passage of every segment, as the pipeline stores them: its range and its tokens."""
    found: dict[Place, list[tuple[Range, list[str]]]] = {}
    for document in documents:
        for segment in parser_for(document.media_type).parse(document.text.encode("utf-8")):
            place = (document.key, segment.path)
            if place in found:
                raise ResolveError("two segments of one note have the same path")
            found[place] = [
                ((piece.start, piece.end), tokens(segment.text[piece.start : piece.end]))
                for piece in chunker.split(segment.text)
            ]
    return found


def statements_of(documents: Sequence[GoldenDocument]) -> dict[str, dict[Place, list[Range]]]:
    """The key's statements by their normalised words: the places, and the quote ranges in each."""
    found: dict[str, dict[Place, list[Range]]] = defaultdict(lambda: defaultdict(list))
    for document in sorted(documents, key=lambda d: d.key):
        for item in golden_eval.keyed_items(document):
            found[normalise(item.words)][(document.key, item.segment_path)].append(
                (item.start, item.end)
            )
    return {words: dict(places) for words, places in found.items()}


def resolve_query(
    query: dict[str, Any],
    passages: dict[Place, list[tuple[Range, list[str]]]],
    statements: dict[str, dict[Place, list[Range]]],
) -> dict[str, Any]:
    """What one query resolves to in one dataset."""
    if query["class"] == "absent_concept":
        wanted = tokens(query["text"])
        holding = sum(
            1
            for pieces in passages.values()
            for _, words in pieces
            if count_sequence(wanted, words) > 0
        )
        return {"id": query["id"], "class": query["class"], "passages_holding_the_words": holding}
    words = normalise(query["target"]["term"])
    quotes = statements.get(words, {})
    per_place: list[list[Any]] = []
    for place in sorted(quotes):
        relevant = sum(
            1
            for (start, end), _ in passages.get(place, [])
            if any(start < r_end and r_start < end for r_start, r_end in quotes[place])
        )
        per_place.append([place[0], place[1], relevant])
    wanted = tokens(words)
    mention_places = {
        place
        for place, pieces in passages.items()
        if any(count_sequence(wanted, text) > 0 for _, text in pieces)
    }
    key_places = set(quotes)
    return {
        "id": query["id"],
        "class": query["class"],
        "dropped": not per_place,  # no relevant place: dropped for this dataset, and listed
        "places": len(per_place),  # P
        "relevant_passages": sum(count for _, _, count in per_place),  # M
        "relevant_in_each_place": per_place,  # m_p
        "mentions": {  # descriptive counts only (T7 rules); nothing is computed from them
            "both": len(key_places & mention_places),
            "key_only": len(key_places - mention_places),
            "mention_only": len(mention_places - key_places),
        },
    }


# --- reading and reporting ------------------------------------------------------------------------


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_dataset(path: Path, queries: list[dict[str, Any]]) -> dict[str, Any]:
    """Resolve the queries against one dataset file. The hash is of the bytes read."""
    try:
        before = sha256_of(path)
        golden = golden_eval.read_golden_file(path)
        after = sha256_of(path)
    except (OSError, GoldenFileError) as error:
        raise ResolveError(f"cannot read {path.name}") from error
    if before != after:
        raise ResolveError(f"{path.name} changed while it was read")
    passages = passages_of(golden.documents)
    statements = statements_of(golden.documents)
    return {
        "dataset": golden.name,
        "dataset_version": golden.version,
        "dataset_sha256": before,
        "documents": len(golden.documents),
        "passages": sum(len(pieces) for pieces in passages.values()),  # N
        "queries": [resolve_query(query, passages, statements) for query in queries],
    }


def resolve(queries_path: Path, dataset_paths: Sequence[Path]) -> dict[str, Any]:
    try:
        loaded = json.loads(queries_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ResolveError(f"cannot read {queries_path.name}") from error
    queries = loaded.get("queries")
    if not isinstance(queries, list) or not queries:
        raise ResolveError("the query set has no queries")
    return {
        "resolution_version": RESOLUTION_VERSION,
        "queries_file": queries_path.name,
        "queries_sha256": sha256_of(queries_path),
        "note": (
            "counts only; each dataset is resolved on its own and never added to another; "
            "strata are unavailable in M12 S6; mentions are descriptive counts, not relevance"
        ),
        "datasets": [resolve_dataset(path, queries) for path in dataset_paths],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, default=None, help="write here and not to the terminal")
    args = parser.parse_args(argv)
    try:
        text = json.dumps(resolve(args.queries, args.dataset), indent=2, sort_keys=True) + "\n"
    except ResolveError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if args.out is not None:
        if args.out.exists():
            print("error: the output file exists and is never overwritten", file=sys.stderr)
            return 1
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
