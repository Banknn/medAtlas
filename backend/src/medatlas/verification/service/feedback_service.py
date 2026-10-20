"""Reviewer decisions as labelled cases for evaluation (ROADMAP M6, AI-ARCHITECTURE section 12).

A person who verifies, corrects, or rejects a fact has labelled what a model proposed. This turns
those labels into a file a developer can keep, diff, and later score against (the scorer and any
regression gate are M17; nothing here reads the file back). Each case holds the original proposal,
the reviewer's final content, the document words it points to, who decided and why, and which
prompt and model produced it.

Only facts a person has settled (verified, corrected, rejected) are exported: an unverified one has
no label, and a reopened one has lost its. The cases are in a fixed order, so the same decisions
always give the same file. Everything in it comes from synthetic documents (the database refuses a
subject that is not), and the file says so; it is a local developer export and is not served by the
API.
"""

import json
from pathlib import Path
from typing import Any

from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import ReviewEntry, VerificationState
from medatlas.platform.db import Database
from medatlas.verification.service import verification_service

FORMAT = "reviewer-feedback"
FORMAT_VERSION = 1
SETTLED_STATES: tuple[VerificationState, ...] = ("verified", "corrected", "rejected")
_PAGE_SIZE = 100


class ExportFileExistsError(Exception):
    """The target file is already there; an export never overwrites one."""


def _case(db: Database, entry: ReviewEntry) -> dict[str, Any]:
    fact = entry.fact
    history = verification_service.history(db, fact.id)
    supporting = [e for e in fact.evidence if e.role == "supports"]
    first = supporting[0] if supporting else None
    temporal = fact.temporal
    producer = fact.producer
    return {
        "fact_id": str(fact.id),
        "fact_type": fact.fact_type,
        "label": fact.verification_state,
        "subject": entry.context.subject_label,
        "document": {
            "file_name": entry.context.file_name,
            "document_type": entry.context.document_type,
        },
        "original": history.revisions[0].content.model_dump(mode="json"),
        "final": history.revisions[-1].content.model_dump(mode="json"),
        "time": (
            None
            if temporal is None
            else {
                "basis": temporal.basis,
                "phrase": temporal.phrase,
                "start": temporal.start.isoformat() if temporal.start else None,
                "end": temporal.end.isoformat() if temporal.end else None,
                "precision": temporal.precision,
                "certainty": temporal.certainty,
            }
        ),
        "evidence": (
            None
            if first is None
            else {
                "segment_path": first.segment_path,
                "quote": first.quote,
                "segment_text": first.segment_text,
            }
        ),
        "extracted_by": {
            "component": f"{producer.component_name} {producer.component_version}",
            "prompt": {
                "name": entry.context.prompt_name,
                "version": entry.context.prompt_version,
            },
            "provider": producer.provider,
            "model": producer.model,
        },
        "decisions": [
            {
                "number": d.decision_number,
                "decision": d.decision,
                "from_state": d.from_state,
                "to_state": d.to_state,
                "revision": d.revision_number,
                "reviewer_id": str(d.reviewer_id),
                "reviewer": d.reviewer_label,
                "reason": d.reason,
                "decided_at": d.decided_at.isoformat(),
            }
            for d in history.decisions
        ],
    }


def build(db: Database) -> dict[str, Any]:
    """The labelled cases for every fact a person has settled, in a fixed order."""
    entries: list[ReviewEntry] = []
    for state in SETTLED_STATES:
        cursor: str | None = None
        while True:
            page = fact_service.list_for_review(
                db, state=state, fact_type=None, limit=_PAGE_SIZE, cursor=cursor
            )
            entries.extend(page.items)
            if page.next_cursor is None:
                break
            cursor = page.next_cursor
    entries.sort(key=lambda e: (e.fact.created_at, str(e.fact.id)))
    cases = [_case(db, entry) for entry in entries]
    return {
        "synthetic": True,
        "format": FORMAT,
        "version": FORMAT_VERSION,
        "description": (
            "Facts a reviewer settled, as labelled cases: what the model proposed, what the "
            "reviewer decided and why. Synthetic documents only."
        ),
        "case_count": len(cases),
        "cases": cases,
    }


def write(db: Database, path: Path) -> int:
    """Write the export to a new file and return how many cases it holds."""
    if path.exists():
        raise ExportFileExistsError(path.name)
    document = build(db)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return int(document["case_count"])
