"""Probe T7: what the answer key states against what the text literally says, per concept.

ADR-0025 D13; planning record 6.34 (EV-04, EV-06). For every concept that the answer key of a
dataset lists, it counts the key's statements and the literal mentions of the same words in the
text, and the places where the two disagree, so that the Owner can review the counting rules before
any comparison uses them. It reads only the dataset files it is given, needs no database, no
model, and no network, prints counts (never a note's words), and measures nothing about retrieval.

There is no default input, so that running it with no arguments reads nothing. Usage, after the
Owner has reviewed this script and said which datasets to read (6.34, AR-2):

    cd backend && UV_OFFLINE=1 uv run python -I scripts/t7_key_vs_mentions.py \\
        --dataset <dataset file> [--dataset <another>] [--show-words]

Each dataset is counted on its own and the figures are never added across datasets (D13).

Counting rules (version 1). A change to any of them is a new version, printed in the output.

1. A **concept** is a distinct string of words, once case, compatibility forms (NFKC), and runs of
   white space are ignored (`normalise`, the rule the retrieval queries use). The same words listed
   under two kinds are one concept, as in the retrieval evaluation, where a place is relevant if the
   key lists a statement of any kind with those words.
2. A **place** is a document of the dataset and one segment of it (the real parser's segments).
3. A **key statement** is one item the key lists (`keyed_items`). Several statements of one concept
   in one place count as several statements and one key place.
4. A **token** is a maximal run of letters and digits after the normalisation of rule 1. Any other
   character, a hyphen, an apostrophe, a comma, or an underscore, separates tokens.
5. A **literal mention** of a concept is an occurrence of its tokens as consecutive tokens of one
   segment, counted left to right without overlap. Inflections ("oedema" for "edema",
   "painful" for "pain"), abbreviations, and synonyms are not mentions; a word inside a longer
   concept is ("pain" in "chest pain"); a negated or hypothetical mention is (the count looks at
   words only, not at polarity, experiencer, or modality); punctuation inside the words does not
   break them ("chest, pain" is "chest pain"); and a mention does not run across two segments.
6. A concept with no token (its words are only punctuation) cannot be matched and has no mention.
7. The disagreement is by place: a **key-only** place has a key statement and no mention, a
   **mention-only** place has a mention and no key statement, and a **both** place has both.

The count differs from the database's tokenizer in places (a hyphenated word, a number, an
apostrophe), because it is the same idea written in Python and was not compared with the database.
"""

import argparse
import hashlib
import re
import sys
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from medatlas.document.service.parsers import parser_for
from medatlas.extraction.service import golden_eval
from medatlas.extraction.type.golden import GoldenDocument, GoldenFile, GoldenFileError, Kind
from medatlas.fact.service.proposal_key import normalise

T7_VERSION = 1

# A run of letters and digits; "_" is excluded so that it separates tokens like other punctuation.
_TOKEN = re.compile(r"[^\W_]+")

Place = tuple[str, str]  # (the key of a document in the dataset, the path of one of its segments)


class T7Error(Exception):
    """An input cannot be counted. Carries no file content."""


@dataclass(frozen=True)
class Concept:
    words: str  # normalised
    kinds: tuple[Kind, ...]
    statements_by_place: dict[Place, int]  # the key's places, and its statements in each

    @property
    def statements(self) -> int:
        return sum(self.statements_by_place.values())


@dataclass(frozen=True)
class ConceptCount:
    ident: str
    words: str
    kinds: tuple[Kind, ...]
    tokens: int  # 0: the words hold no token and cannot be matched
    statements: int
    key_places: int
    mentions: int
    mention_places: int
    both: int
    key_only: int
    mention_only: int
    statements_in_key_only: int  # key statements that the literal count cannot see


@dataclass(frozen=True)
class DatasetCount:
    name: str
    version: int
    sha256: str
    documents: int
    statements: int
    concepts: tuple[ConceptCount, ...]


# --- counting: pure -------------------------------------------------------------------------------


def tokens(text: str) -> list[str]:
    """The tokens of a text under rules 1 and 4."""
    return _TOKEN.findall(normalise(text))


def count_sequence(wanted: Sequence[str], text: Sequence[str]) -> int:
    """Occurrences of `wanted` as consecutive items of `text`, left to right, without overlap."""
    if not wanted:
        return 0
    width = len(wanted)
    found = 0
    at = 0
    while at + width <= len(text):
        if list(text[at : at + width]) == list(wanted):
            found += 1
            at += width
        else:
            at += 1
    return found


def concepts_of(documents: Sequence[GoldenDocument]) -> list[Concept]:
    """Every concept the key of these documents lists, ordered by kinds and then words."""
    kinds: dict[str, set[Kind]] = defaultdict(set)
    places: dict[str, dict[Place, int]] = defaultdict(lambda: defaultdict(int))
    for document in sorted(documents, key=lambda d: d.key):
        for item in golden_eval.keyed_items(document):
            words = normalise(item.words)
            kinds[words].add(item.kind)
            places[words][(document.key, item.segment_path)] += 1
    found = [Concept(words, tuple(sorted(kinds[words])), dict(places[words])) for words in places]
    return sorted(found, key=lambda c: (c.kinds, c.words))


def tokens_by_place(documents: Sequence[GoldenDocument]) -> dict[Place, list[str]]:
    """The tokens of every segment of every document, parsed as the pipeline parses them."""
    found: dict[Place, list[str]] = {}
    for document in documents:
        parsed = parser_for(document.media_type).parse(document.text.encode("utf-8"))
        for segment in parsed:
            place = (document.key, segment.path)
            if place in found:
                raise T7Error("two segments of one note have the same path")
            found[place] = tokens(segment.text)
    return found


def count_concepts(documents: Sequence[GoldenDocument]) -> tuple[ConceptCount, ...]:
    text = tokens_by_place(documents)
    counts: list[ConceptCount] = []
    for number, concept in enumerate(concepts_of(documents), start=1):
        wanted = tokens(concept.words)
        per_place = {place: count_sequence(wanted, words) for place, words in text.items()}
        mention_places = {place for place, n in per_place.items() if n > 0}
        key_places = set(concept.statements_by_place)
        key_only = key_places - mention_places
        counts.append(
            ConceptCount(
                ident=f"c{number:03d}",
                words=concept.words,
                kinds=concept.kinds,
                tokens=len(wanted),
                statements=concept.statements,
                key_places=len(key_places),
                mentions=sum(per_place.values()),
                mention_places=len(mention_places),
                both=len(key_places & mention_places),
                key_only=len(key_only),
                mention_only=len(mention_places - key_places),
                statements_in_key_only=sum(concept.statements_by_place[p] for p in key_only),
            )
        )
    return tuple(counts)


# --- reading and reporting ------------------------------------------------------------------------


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def count_dataset(path: Path) -> DatasetCount:
    """Count one dataset file. The hash is of the bytes read, and the file must not change."""
    try:
        before = sha256_of(path)
        golden: GoldenFile = golden_eval.read_golden_file(path)
        after = sha256_of(path)
    except (OSError, GoldenFileError) as error:
        raise T7Error(f"cannot read {path.name}") from error
    if before != after:
        raise T7Error(f"{path.name} changed while it was read")
    concepts = count_concepts(golden.documents)
    return DatasetCount(
        name=golden.name,
        version=golden.version,
        sha256=before,
        documents=len(golden.documents),
        statements=sum(c.statements for c in concepts),
        concepts=concepts,
    )


RULES = (
    "a concept is the key's words once case, NFKC forms, and white space are ignored; the same "
    "words under two kinds are one concept",
    "a place is one segment of one document",
    "a key statement is one item the key lists; several in one place are several statements and "
    "one key place",
    "a token is a run of letters and digits; any other character, hyphen and apostrophe included, "
    "separates tokens",
    "a literal mention is the concept's tokens as consecutive tokens of one segment, counted "
    "without overlap; inflections, abbreviations, and synonyms are not mentions; a word inside a "
    "longer concept is; polarity, experiencer, and modality are ignored",
    "a concept with no token cannot be matched",
    "key-only: a place with a statement and no mention; mention-only: a place with a mention and "
    "no statement",
)


def format_report(counts: Sequence[DatasetCount], *, show_words: bool) -> list[str]:
    """The counts as lines for a terminal: no note's text, and the key's words only on request."""
    lines = [f"T7 version {T7_VERSION}: key statements against literal mentions, per concept"]
    lines.extend(f"rule {number}: {rule}" for number, rule in enumerate(RULES, start=1))
    for dataset in counts:
        lines.append("")
        lines.append(
            f"input: {dataset.name} v{dataset.version} sha256 {dataset.sha256} "
            f"({dataset.documents} documents, {dataset.statements} key statements, "
            f"{len(dataset.concepts)} concepts)"
        )
        for c in dataset.concepts:
            row = (
                f"  {c.ident} {'+'.join(c.kinds):<14} tokens {c.tokens:>2}  "
                f"statements {c.statements:>3}  key places {c.key_places:>3}  "
                f"mentions {c.mentions:>3}  mention places {c.mention_places:>3}  "
                f"both {c.both:>3}  key-only {c.key_only:>3}  mention-only {c.mention_only:>3}  "
                f"statements in key-only {c.statements_in_key_only:>3}"
            )
            lines.append(row + (f"  words {c.words!r}" if show_words else ""))
        lines.append(
            f"  totals for this dataset only: statements {dataset.statements}, "
            f"mentions {sum(c.mentions for c in dataset.concepts)}, "
            f"key-only places {sum(c.key_only for c in dataset.concepts)}, "
            f"mention-only places {sum(c.mention_only for c in dataset.concepts)}, "
            f"concepts with a disagreement "
            f"{sum(1 for c in dataset.concepts if c.key_only or c.mention_only)}"
        )
    if len(counts) > 1:
        lines.append("")
        lines.append("note: the datasets are different draws of one generator and are never added")
    lines.append("note: these are counts of words, not relevance, and say nothing about retrieval")
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    parser.add_argument(
        "--dataset",
        type=Path,
        action="append",
        required=True,
        help="a dataset file to count (repeat for more); there is no default",
    )
    parser.add_argument(
        "--show-words",
        action="store_true",
        help="print each concept's words (the key's wording, never a note's text)",
    )
    args = parser.parse_args(argv)
    try:
        counts = [count_dataset(path) for path in args.dataset]
    except T7Error as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print("\n".join(format_report(counts, show_words=args.show_words)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
