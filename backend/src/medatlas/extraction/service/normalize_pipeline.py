"""The normalization pipeline from a fact's wordings to validated mapping candidates (ADR-0020).

    wording -> exact or synonym match -> (no match) -> ask a model to choose from a listed catalog
            -> check the model's answer against the loaded terminology

It stops short of storing anything. Storing is the commit phase of the stage, which runs in the
transaction that also marks the run `succeeded`; this part may take minutes and runs with no
transaction open. The evaluation harness runs this same function over its golden wordings, so what
is measured is what runs.

The order is the point. **Rules come first and need no model**: a wording that equals a concept's
display text or code, or a synonym the loaded file lists for exactly one concept, is mapped, and a
wording that two concepts claim is left alone (a choice would be a guess). Only a wording that
found nothing is put to a model, and only for the domains where that helps (a unit is a small
closed set the rules cover). The model is shown **every concept of the domain** in the current
systems and may choose only one of those or none; whatever it says is checked against the same
list afterwards, so a code it made up is discarded and counted and nothing it says is believed
because it said it. If the list is too long to show, the run fails (`CatalogTooLargeError`) rather
than showing the model only some of the concepts.

All or nothing for a run: if any batch gets no usable reply, the whole run fails, so an incomplete
normalization is never mistaken for "nothing to map".
"""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from medatlas.ai.service import structured_output
from medatlas.ai.type.invocation import Invocation, StructuredResult
from medatlas.ai.type.provider import Provider
from medatlas.extraction.service.normalize_prompt import SUGGEST_CONCEPTS_V1
from medatlas.extraction.service.normalize_validation import MatchValidator
from medatlas.extraction.service.pipeline import UnusableReplyError
from medatlas.extraction.type.normalization import (
    MAX_CATALOG_CONCEPTS,
    MAX_WORDINGS_PER_CALL,
    ConceptMatches,
)
from medatlas.fact.type.fact import MappableText
from medatlas.platform.db import Database
from medatlas.terminology.service import terminology_service
from medatlas.terminology.service.terms import normalize_term
from medatlas.terminology.type.terminology import (
    AI_DOMAINS,
    FIELD_DOMAIN,
    ConceptDomain,
    MappingToRecord,
)

# What each wording is, said to the model in the prompt. There is deliberately no entry for a unit:
# a model is never asked about one (ADR-0020 D3), and an entry here would make it one line from
# being asked. `AI_DOMAINS` and this table are pinned to each other by a test.
_KINDS: dict[ConceptDomain, str] = {
    "condition": "a condition (a disease, symptom, or problem)",
    "observation": "something measured (a laboratory test, a vital sign, or a finding)",
    "substance": "a medicine",
}


class CatalogTooLargeError(Exception):
    """The concepts to choose from do not fit in one prompt (retrieval is not built)."""


@dataclass(frozen=True)
class NormalizeResult:
    """Everything that survived validation, and how much did not. Counts are of wordings (a fact
    can have two), and `rejection_counts` holds reason codes, never the model's words."""

    mappings: tuple[MappingToRecord, ...]
    exact: int  # matched a display text or a code
    rule: int  # matched a listed synonym
    suggested: int  # a model's choice that passed every check
    ambiguous: int  # more than one concept matched, so none was chosen
    unmapped: int  # found nothing: no match, and not asked or the model chose none
    asked: int  # distinct wordings put to the model
    rejected: int  # model matches discarded
    rejection_counts: Mapping[str, int]
    invocations: tuple[Invocation, ...]


def _line(text: str) -> str:
    """A wording on one line, with the characters that could close a data marker removed.

    Only the copy shown to the model is changed; the fact's own wording is never touched.
    """
    return " ".join(text.split()).replace("<", "").replace(">", "")


def _catalog_text(lines: Sequence[tuple[str, str, str]]) -> str:
    return "\n".join(f"{system} | {code} | {display}" for system, code, display in lines)


def run_pipeline(
    db: Database,
    provider: Provider,
    *,
    items: Sequence[MappableText],
    run_id: UUID | None,
    before_call: Callable[[], None] | None = None,
    max_attempts: int = structured_output.DEFAULT_MAX_ATTEMPTS,
) -> NormalizeResult:
    """Map the wordings of facts. Raises `UnusableReplyError` or `CatalogTooLargeError`."""
    domains = [FIELD_DOMAIN[item.field] for item in items]
    matches = terminology_service.match_wordings(
        db, [(domain, item.text) for domain, item in zip(domains, items, strict=True)]
    )
    mappings: list[MappingToRecord] = []
    exact = rule = ambiguous = unmapped = suggested = rejected = asked = 0
    # Wordings to ask about, by domain, once per distinct wording (case and spacing aside).
    pending: dict[ConceptDomain, dict[str, list[MappableText]]] = {d: {} for d in AI_DOMAINS}
    for item, domain, match in zip(items, domains, matches, strict=True):
        if match.concept_id is not None and match.method is not None:
            mappings.append(
                MappingToRecord(
                    fact_id=item.fact_id,
                    revision_number=item.revision_number,
                    field=item.field,
                    concept_id=match.concept_id,
                    method=match.method,
                )
            )
            if match.method == "exact":
                exact += 1
            else:
                rule += 1
        elif match.ambiguous:
            ambiguous += 1
        elif domain in AI_DOMAINS:
            pending[domain].setdefault(normalize_term(item.text, domain), []).append(item)
        else:
            unmapped += 1

    invocations: list[Invocation] = []
    reasons: Counter[str] = Counter()
    for domain in AI_DOMAINS:
        groups = list(pending[domain].values())
        if not groups:
            continue
        catalog = terminology_service.catalog(db, domain)
        if not catalog:  # nothing loaded for this domain to choose from
            unmapped += sum(len(group) for group in groups)
            continue
        if len(catalog) > MAX_CATALOG_CONCEPTS:
            raise CatalogTooLargeError
        lookup = {(entry.system_code, entry.code): entry for entry in catalog}
        catalog_text = _catalog_text([(e.system_code, e.code, e.display) for e in catalog])
        for start in range(0, len(groups), MAX_WORDINGS_PER_CALL):
            batch = {
                f"w{number}": group
                for number, group in enumerate(groups[start : start + MAX_WORDINGS_PER_CALL], 1)
            }
            validator = MatchValidator(frozenset(batch), lookup)
            wordings = "\n".join(
                f"[{label}] {_line(group[0].text)}" for label, group in batch.items()
            )
            fact_ids = list(
                dict.fromkeys(item.fact_id for group in batch.values() for item in group)
            )
            result: StructuredResult[ConceptMatches] = structured_output.generate(
                db,
                provider,
                SUGGEST_CONCEPTS_V1,
                {"catalog": catalog_text, "kind": _KINDS[domain], "wordings": wordings},
                input_ids=fact_ids,
                max_attempts=max_attempts,
                processing_run_id=run_id,
                domain_check=validator.check,
                before_call=before_call,
            )
            invocations.extend(result.invocations)
            if result.outcome not in {"ok", "domain_invalid"} or result.value is None:
                raise UnusableReplyError(result.outcome, result.final.reason_codes)
            asked += len(batch)
            rejected += len(result.rejections)
            reasons.update(r.reason_code for r in result.rejections)
            chosen = {accepted.label: accepted.concept_id for accepted in validator.accepted}
            for label, group in batch.items():
                concept_id = chosen.get(label)
                if concept_id is None:
                    unmapped += len(group)
                    continue
                for item in group:
                    mappings.append(
                        MappingToRecord(
                            fact_id=item.fact_id,
                            revision_number=item.revision_number,
                            field=item.field,
                            concept_id=concept_id,
                            method="ai_suggested",
                        )
                    )
                    suggested += 1
    return NormalizeResult(
        mappings=tuple(mappings),
        exact=exact,
        rule=rule,
        suggested=suggested,
        ambiguous=ambiguous,
        unmapped=unmapped,
        asked=asked,
        rejected=rejected,
        rejection_counts=dict(sorted(reasons.items())),
        invocations=tuple(invocations),
    )
