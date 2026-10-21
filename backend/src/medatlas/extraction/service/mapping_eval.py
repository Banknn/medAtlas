"""Scoring normalization against a golden file (docs/EVALUATION.md, docs/TERMINOLOGY.md).

It runs `run_pipeline`, the function the normalize stage runs, over each invented wording and
compares what survives validation with the golden answer key. So what is measured is what runs,
with one difference: nothing is stored. The key is read here and nowhere in the pipeline.

What the numbers mean depends on the provider. With the recorded provider the "model" is a file of
hand-authored replies, so the scores describe the deterministic layers (matching, validation,
scoring) given those replies; they say nothing about how well a real model chooses concepts. Run
it with a real provider to measure that.

The answer key is checked when it is evaluated: each concept it expects must be loaded and of the
right domain; a wording it expects the rules to map must be mapped by the rules, by the method it
says; and a wording it expects a model to be asked about must find no rule match and carry a
recorded reply. A key cannot disagree with the code it scores a model against.
"""

import json
import re
import uuid
from collections.abc import Mapping
from pathlib import Path

from pydantic import ValidationError

from medatlas.ai.type.provider import (
    Completion,
    GenerationRequest,
    Provider,
    ProviderCapabilities,
    ProviderResult,
)
from medatlas.extraction.service.normalize_pipeline import run_pipeline
from medatlas.extraction.type.mapping_golden import (
    CaseResult,
    ConceptRef,
    GoldenMappingCase,
    MappingGoldenError,
    MappingGoldenFile,
    MappingReport,
)
from medatlas.fact.type.fact import MappableText
from medatlas.platform.db import Database
from medatlas.terminology.service import terminology_service
from medatlas.terminology.service.terms import normalize_term
from medatlas.terminology.type.terminology import AI_DOMAINS, FIELD_DOMAIN, ConceptEntry

# backend/fixtures, found relative to this file (independent of the working directory).
FIXTURES_DIR = Path(__file__).resolve().parents[4] / "fixtures"
GOLDEN_FILE = FIXTURES_DIR / "evaluation" / "mapping-golden-v1.json"

_IDS = uuid.UUID("b1d6a4f2-5f3c-4b0e-8a39-3a2f6e1d9c77")
_WORDINGS_BLOCK = re.compile(r"<wordings>\n(.*?)\n</wordings>", re.DOTALL)
_WORDING_LINE = re.compile(r"^\[(w[0-9]+)\] (.*)$")


def read_golden_file(path: Path) -> MappingGoldenFile:
    try:
        golden = MappingGoldenFile.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, ValidationError) as error:
        # The message is dropped on purpose: it could quote the file.
        raise MappingGoldenError(f"cannot read golden file {path.name}") from error
    keys = [case.key for case in golden.cases]
    if len(set(keys)) != len(keys):
        raise MappingGoldenError("two cases have the same key")
    return golden


class RecordedModel:
    """A provider that answers from the golden file's recorded replies. It makes no network call.

    Asked about some wordings, it finds each in the prompt's `<wordings>` block, looks the wording
    up among the cases (by the form terms are compared in), and answers as the recording says. A
    wording it has no recording for is answered "no concept", so a case that should not have
    reached the model is visible as a mismatch, not as an error.
    """

    name = "recorded-golden"
    capabilities = ProviderCapabilities(structured_output=True, embeddings=False)

    def __init__(self, golden: MappingGoldenFile) -> None:
        self._replies: dict[tuple[str, str], tuple[str | None, str | None]] = {}
        for case in golden.cases:
            if case.model_reply is not None:
                domain = FIELD_DOMAIN[case.field]
                key = (domain, normalize_term(case.text, domain))
                self._replies[key] = (case.model_reply.system, case.model_reply.code)

    def generate_structured(self, request: GenerationRequest) -> ProviderResult:
        block = _WORDINGS_BLOCK.search(request.prompt)
        matches: list[dict[str, str | None]] = []
        if block is not None:
            for line in block.group(1).split("\n"):
                found = _WORDING_LINE.match(line)
                if found is None:
                    continue
                label, wording = found.groups()
                system, code = self._answer(wording)
                matches.append({"item": label, "system": system, "code": code})
        return Completion(text=json.dumps({"matches": matches}), model="recorded-golden-1")

    def _answer(self, wording: str) -> tuple[str | None, str | None]:
        # The prompt carries one wording per line with `<` and `>` removed. The key is by domain,
        # and a wording is looked up in every AI domain (it belongs to one in a real run).
        for domain in AI_DOMAINS:
            reply = self._replies.get((domain, normalize_term(wording, domain)))
            if reply is not None:
                return reply
        return None, None


def _item_of(case: GoldenMappingCase) -> MappableText:
    return MappableText(
        fact_id=uuid.uuid5(_IDS, case.key),
        revision_number=1,
        field=case.field,
        text=case.text,
    )


def _check_key(db: Database, golden: MappingGoldenFile) -> None:
    """Refuse a key that disagrees with the code or the loaded terminology. Carries no wording."""
    loaded = {system.code for system in terminology_service.list_systems(db)}
    missing = [code for code in golden.systems if code not in loaded]
    if missing:
        raise MappingGoldenError(f"the key assumes system {missing[0]!r}, which is not loaded")
    for case in golden.cases:
        domain = FIELD_DOMAIN[case.field]
        if case.expected is not None:
            page = terminology_service.search_concepts(
                db,
                text=case.expected.code,
                domain=domain,
                system_code=case.expected.system,
                limit=100,
                cursor=None,
            )
            if not any(
                entry.concept.code == case.expected.code
                and entry.concept.system.code == case.expected.system
                for entry in page.items
            ):
                raise MappingGoldenError(f"case {case.key!r} expects a concept that is not loaded")
        if (case.expected is None) != (case.expected_method is None):
            raise MappingGoldenError(f"case {case.key!r}: a concept and a method come together")
        match = terminology_service.match_wordings(db, [(domain, case.text)])[0]
        by_rules = case.expected_method in ("exact", "rule")
        if by_rules and match.method != case.expected_method:
            raise MappingGoldenError(f"case {case.key!r}: the rules do not give its method")
        if not by_rules and match.method is not None:
            raise MappingGoldenError(
                f"case {case.key!r}: the rules map a wording it leaves to a model"
            )
        asked = not by_rules and not match.ambiguous and domain in AI_DOMAINS
        if asked != (case.model_reply is not None):
            raise MappingGoldenError(
                f"case {case.key!r}: a reply is recorded exactly for a wording the model is asked"
            )


def evaluate(db: Database, provider: Provider, golden: MappingGoldenFile) -> MappingReport:
    """Run the pipeline over the key's wordings and score it. Raises `MappingGoldenError`."""
    _check_key(db, golden)
    items = [_item_of(case) for case in golden.cases]
    result = run_pipeline(db, provider, items=items, run_id=None)
    produced = {mapping.fact_id: mapping for mapping in result.mappings}
    concepts = {
        entry.concept.id: ConceptRef(system=entry.concept.system.code, code=entry.concept.code)
        for system in golden.systems
        for entry in _all_concepts(db, system)
    }
    results: list[CaseResult] = []
    for case, item in zip(golden.cases, items, strict=True):
        mapping = produced.get(item.fact_id)
        results.append(
            CaseResult(
                key=case.key,
                field=case.field,
                expected=case.expected,
                expected_method=case.expected_method,
                produced=concepts[mapping.concept_id] if mapping else None,
                produced_method=mapping.method if mapping else None,
            )
        )
    return MappingReport(
        name=golden.name,
        version=golden.version,
        provider=provider.name,
        cases=tuple(results),
        exact=result.exact,
        rule=result.rule,
        suggested=result.suggested,
        ambiguous=result.ambiguous,
        unmapped=result.unmapped,
        asked=result.asked,
        rejected=result.rejected,
        rejection_counts=result.rejection_counts,
    )


def _all_concepts(db: Database, system_code: str) -> list[ConceptEntry]:
    """Every concept of a system's current version (the key's systems are small)."""
    entries: list[ConceptEntry] = []
    cursor: str | None = None
    while True:
        page = terminology_service.search_concepts(
            db, text=None, domain=None, system_code=system_code, limit=100, cursor=cursor
        )
        entries.extend(page.items)
        if page.next_cursor is None:
            return entries
        cursor = page.next_cursor


def _fraction(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def _counts(counts: Mapping[str, int]) -> str:
    return "none" if not counts else " ".join(f"{k}={v}" for k, v in sorted(counts.items()))


def format_report(report: MappingReport) -> list[str]:
    """The report as lines of text: counts, rates, and reason codes, never a wording."""
    lines = [
        f"golden set: {report.name} v{report.version} ({len(report.cases)} wordings)",
        f"provider: {report.provider}",
        f"mapped by rules: exact {report.exact}, synonym {report.rule}; "
        f"left alone as ambiguous {report.ambiguous}",
        f"put to the model: {report.asked} distinct wordings; "
        f"accepted {report.suggested}, discarded {report.rejected} "
        f"({_counts(report.rejection_counts)})",
        f"wanted mapped {report.positives}, wanted unmapped {report.negatives}; "
        f"mappings produced {report.produced}",
        f"mapping accuracy {_fraction(report.accuracy)}  recall {_fraction(report.recall)}  "
        f"wrong {report.wrong}  missed {report.missed}  "
        f"mapped although the key wants none {report.false_mappings}",
        f"invalid-code rate {_fraction(report.invalid_code_rate)}  "
        f"reached by another method than the key expects {report.method_mismatches}",
    ]
    for case in report.cases:
        state = "ok" if case.correct else ("WRONG" if case.wrong else "MISSED")
        method = case.produced_method or "-"
        lines.append(f"  {case.key}: {state} ({method})")
    return lines
