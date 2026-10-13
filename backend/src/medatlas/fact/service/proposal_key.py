"""The identity of a proposal: when two extractions have found the same fact.

Re-extraction must be idempotent and must never undo a human decision (DATA-MODEL 3.6). So before
a fact is created, the system asks whether an equivalent one already exists **in any state**.
Equivalent means the same subject, the same document version, and the same type, content, and quote
once the incidental differences are removed: letter case, runs of whitespace, and Unicode
compatibility forms. It deliberately does not mean the same span: a newer parse of the same version
has new spans, and the same sentence there is the same proposal. It also means the same wording
anywhere in one version is one fact (each place is evidence for it), while the same wording in
another document, or in a later version of the same document, is a different fact: it is a
different mention, possibly of a different time (ADR-0015, decided 2026-10-14).

The key is stored on the fact and is unique per subject, so the database refuses a duplicate even if
two runs race. It identifies the *original proposal*: a later correction does not change it, so a
fact a person corrected or rejected is still found, and is not created again.
"""

import hashlib
import json
import re
import unicodedata
from uuid import UUID

from medatlas.fact.type.fact import ConditionToRecord

_WHITESPACE = re.compile(r"\s+")


def normalise(text: str) -> str:
    """Compatibility-normalise, case-fold, collapse whitespace. For comparing, never storing."""
    return _WHITESPACE.sub(" ", unicodedata.normalize("NFKC", text).casefold()).strip()


def proposal_key(subject_id: UUID, document_version_id: UUID, condition: ConditionToRecord) -> str:
    """SHA-256 over the subject, the document version, and the normalised content of a proposal."""
    envelope = json.dumps(
        [
            str(subject_id),
            str(document_version_id),
            "condition",
            normalise(condition.condition_text),
            condition.polarity,
            condition.experiencer,
            condition.modality,
            condition.certainty,
            normalise(condition.span.quote),
        ],
        ensure_ascii=True,
    )
    return hashlib.sha256(envelope.encode("utf-8")).hexdigest()
