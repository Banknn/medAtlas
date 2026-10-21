"""Checking each match of a model's reply, one by one (AI-ARCHITECTURE 7, ADR-0020).

By the time a reply gets here it has been parsed and has passed the schema. What it says is still
untrusted. Each match is judged on its own, so one bad match does not discard the good ones, and
the first check a match fails is its reason:

* evidence layer: the label it names was one the model was shown (a closed world, so a made-up
  label is a fabricated reference: `unknown_item`);
* domain layer: the label is not answered twice (`duplicate_item`); a system and a code are given
  together or not at all (`incomplete_concept`); and the pair is a concept in the list the model
  was given (`concept_not_found`). A code the model remembered or made up is not in that list and
  is **discarded and counted**; it is never stored, shown, or looked up elsewhere.

"No concept" (both `null`) is an answer, not a rejection: the wording stays unmapped. A wording the
model said nothing about is also unmapped. Reasons are codes, never the model's words.
"""

from dataclasses import dataclass, field
from uuid import UUID

from medatlas.ai.type.invocation import ProposalRejection
from medatlas.extraction.type.normalization import ConceptMatches
from medatlas.terminology.type.terminology import CatalogEntry


@dataclass(frozen=True)
class Accepted:
    """A match that survived every check: this label means this concept."""

    label: str
    concept_id: UUID


@dataclass
class MatchValidator:
    """Judges the matches of one reply. `labels` are the labels the model was shown and
    `catalog` the concepts it was shown, by (system code, concept code)."""

    labels: frozenset[str]
    catalog: dict[tuple[str, str], CatalogEntry]
    accepted: list[Accepted] = field(default_factory=list)
    abstained: int = 0

    def check(self, reply: ConceptMatches) -> list[ProposalRejection]:
        """Reject the matches that fail a check; keep the rest in `accepted`.

        Called for every attempt at the same question, so it starts from nothing each time.
        """
        self.accepted = []
        self.abstained = 0
        rejections: list[ProposalRejection] = []
        answered: set[str] = set()
        for index, match in enumerate(reply.matches):
            if match.item not in self.labels:
                rejections.append(ProposalRejection(index, "evidence", "unknown_item"))
                continue
            if match.item in answered:
                rejections.append(ProposalRejection(index, "domain", "duplicate_item"))
                continue
            answered.add(match.item)
            if match.system is None and match.code is None:
                self.abstained += 1
                continue
            if match.system is None or match.code is None:
                rejections.append(ProposalRejection(index, "domain", "incomplete_concept"))
                continue
            entry = self.catalog.get((match.system, match.code))
            if entry is None:
                rejections.append(ProposalRejection(index, "domain", "concept_not_found"))
                continue
            self.accepted.append(Accepted(label=match.item, concept_id=entry.concept_id))
        return rejections
