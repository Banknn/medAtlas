"""Loading a coding system from a file (docs/TERMINOLOGY.md).

A file is the whole definition of one version of one system. Loading it is **idempotent and
append-only**: the same file again changes nothing; a file with the same system code and version but
different content is refused, because a mapping may already point at a concept of that version (a
change is a new version, loaded beside the old one). Reference data is loaded from a file by a
person; nothing a model says can add a system, a concept, or a term.

A file is refused whole, before anything is written, if it contradicts itself: two concepts with
one code, or two concepts of one domain sharing a normalized term (then matching would be a
choice between them). The error names a concept code and never a document: a terminology file is
reference data, not medical text.
"""

import hashlib
import json
from collections import Counter
from pathlib import Path

from pydantic import ValidationError

from medatlas.platform.db import Database
from medatlas.terminology.repo import terminology_repo
from medatlas.terminology.service.terminology_service import system_view
from medatlas.terminology.service.terms import MAX_TERM_LENGTH, normalize_term
from medatlas.terminology.type.terminology import (
    ConceptFileEntry,
    LoadResult,
    TerminologyChangedError,
    TerminologyFile,
    TerminologyFileError,
)

# backend/fixtures/terminology, found relative to this file (independent of the working directory):
# the sample concepts and the unit subset that `make terminology` loads.
FIXTURES_DIR = Path(__file__).resolve().parents[4] / "fixtures" / "terminology"
DEFAULT_FILES = (FIXTURES_DIR / "medatlas-sample-1.json", FIXTURES_DIR / "ucum-2.2-s1.json")


def read_terminology_file(path: Path) -> TerminologyFile:
    """Read and check a terminology file. Raises `TerminologyFileError`."""
    try:
        definition = TerminologyFile.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, ValidationError) as error:
        # The message is dropped on purpose: it could quote the file.
        raise TerminologyFileError(f"cannot read terminology file {path.name}") from error
    check_definition(definition)
    return definition


def _terms_of(entry: ConceptFileEntry) -> list[tuple[str, str]]:
    """The (kind, wording) pairs a concept is matched by: display text, code, then synonyms."""
    return [
        ("display", entry.display),
        ("code", entry.code),
        *(("synonym", synonym) for synonym in entry.synonyms),
    ]


def check_definition(definition: TerminologyFile) -> None:
    """Refuse a file that contradicts itself. Raises `TerminologyFileError`."""
    codes = Counter(entry.code for entry in definition.concepts)
    repeated = sorted(code for code, count in codes.items() if count > 1)
    if repeated:
        raise TerminologyFileError(f"two concepts have the code {repeated[0]!r}")
    owner: dict[tuple[str, str], str] = {}
    for entry in definition.concepts:
        own: set[str] = set()
        for kind, wording in _terms_of(entry):
            normalized = normalize_term(wording, entry.domain)
            if not normalized or len(normalized) > MAX_TERM_LENGTH:
                raise TerminologyFileError(f"a term of {entry.code!r} is empty or too long")
            if normalized in own:
                # A code that reads the same as the display text is one term, not a repeat.
                if kind == "code":
                    continue
                raise TerminologyFileError(f"{entry.code!r} lists the same term twice")
            own.add(normalized)
            holder = owner.setdefault((entry.domain, normalized), entry.code)
            if holder != entry.code:
                raise TerminologyFileError(
                    f"{entry.code!r} and {holder!r} share a term, so a match would be a choice"
                )


def content_hash(definition: TerminologyFile) -> str:
    """The SHA-256 of the definition's canonical form (sorted keys, no layout)."""
    canonical = json.dumps(
        definition.model_dump(mode="json"),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_system(db: Database, definition: TerminologyFile) -> LoadResult:
    """Load one version of one system, once. Raises `TerminologyChangedError` if different content
    is already loaded under that code and version."""
    check_definition(definition)
    digest = content_hash(definition)
    header = definition.system
    with db.transaction() as conn:
        existing = terminology_repo.find_system(conn, header.code, header.version)
        if existing is not None:
            if existing["content_hash"] != digest:
                raise TerminologyChangedError(
                    f"{header.code} version {header.version} is loaded with different content; "
                    "a change is a new version"
                )
            return LoadResult(system=system_view(conn, existing["id"]), created=False)
        system_id = terminology_repo.insert_system(
            conn,
            code=header.code,
            version=header.version,
            name=header.name,
            kind=header.kind,
            license_note=header.license_note,
            content_hash=digest,
        )
        for entry in definition.concepts:
            concept_id = terminology_repo.insert_concept(
                conn,
                system_id=system_id,
                code=entry.code,
                display=entry.display,
                domain=entry.domain,
            )
            stored: set[str] = set()
            for kind, wording in _terms_of(entry):
                normalized = normalize_term(wording, entry.domain)
                if normalized in stored:
                    continue  # a code that reads as the display text is stored once
                stored.add(normalized)
                terminology_repo.insert_term(
                    conn,
                    system_id=system_id,
                    domain=entry.domain,
                    concept_id=concept_id,
                    kind=kind,
                    term=wording,
                    normalized_term=normalized,
                )
        return LoadResult(system=system_view(conn, system_id), created=True)
