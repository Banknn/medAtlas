"""Types for the generator: what is asked for, and what it makes (docs/ARCHITECTURE.md section 3.2).

A generated set is a pure function of its parameters and the generator version: the same
`GenerationParameters` give the same subjects, the same document bytes, and the same answer key,
down to the byte. The answer key is a golden file in the shape M5 to M8 already use, so the
evaluation that reads those reads this too (docs/EVALUATION.md).
"""

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Literal

from medatlas.extraction.type.golden import GoldenDocument, GoldenFile
from medatlas.subject.type.partial_date import Precision
from medatlas.subject.type.subject import RecordedSex

GENERATOR = "template"
# A change to anything that decides what a seed produces (a list, a template, an operator, the order
# of draws) is a new version; the stored version never changes.
GENERATOR_VERSION = 1

Purpose = Literal["research", "evaluation"]
DocumentKind = Literal["visit", "lab", "discharge", "referral"]

NOISE_LEVELS = (0, 1, 2, 3)
# The most one request may ask for. The command line may ask for more subjects than the API (an
# unauthenticated endpoint should not be able to fill the disk in one call).
MAX_SUBJECTS = 1000
MAX_DOCUMENTS_PER_SUBJECT = 50
API_MAX_SUBJECTS = 25
API_MAX_DOCUMENTS_PER_SUBJECT = 8
MAX_SEED = 2**63 - 1


class GenerationError(Exception):
    """The parameters are out of range, or a set could not be made consistent. No document text."""


@dataclass(frozen=True)
class GenerationParameters:
    seed: int
    subjects: int
    documents_per_subject: int
    noise_level: int
    purpose: Purpose

    def validate(self, *, max_subjects: int = MAX_SUBJECTS) -> None:
        if not 0 <= self.seed <= MAX_SEED:
            raise GenerationError("seed must be between 0 and 9223372036854775807")
        if not 1 <= self.subjects <= max_subjects:
            raise GenerationError(f"subjects must be between 1 and {max_subjects}")
        if not 1 <= self.documents_per_subject <= MAX_DOCUMENTS_PER_SUBJECT:
            raise GenerationError(
                f"documents per subject must be between 1 and {MAX_DOCUMENTS_PER_SUBJECT}"
            )
        if self.noise_level not in NOISE_LEVELS:
            raise GenerationError("noise level must be 0, 1, 2, or 3")
        if self.purpose not in ("research", "evaluation"):
            raise GenerationError("purpose must be research or evaluation")

    @property
    def label(self) -> str:
        """The batch's name: the same parameters always give the same label (so loading repeats)."""
        return (
            f"generated-{GENERATOR}-v{GENERATOR_VERSION}-seed{self.seed}-"
            f"{self.subjects}x{self.documents_per_subject}-noise{self.noise_level}-{self.purpose}"
        )

    @property
    def dataset_name(self) -> str:
        return (
            f"synthetic-seed{self.seed}-{self.subjects}x{self.documents_per_subject}"
            f"-noise{self.noise_level}"
        )


_DATASET_NAME = re.compile(r"synthetic-seed(\d+)-(\d+)x(\d+)-noise(\d)")


def parameters_of_dataset(name: str, *, purpose: Purpose) -> GenerationParameters | None:
    """The parameters a generated dataset's name says it was made with, or None if it is not one.

    The inverse of `GenerationParameters.dataset_name`: a dataset file is named after the batch it
    is the answer key of, so a tool that has the file can make (or find) that batch.
    """
    found = _DATASET_NAME.fullmatch(name)
    if found is None:
        return None
    seed, subjects, documents, noise = (int(group) for group in found.groups())
    return GenerationParameters(
        seed=seed,
        subjects=subjects,
        documents_per_subject=documents,
        noise_level=noise,
        purpose=purpose,
    )


@dataclass(frozen=True)
class GeneratedSubject:
    index: int  # 1-based, in the order made
    display_label: str
    recorded_sex: RecordedSex
    birth_date_text: str
    birth_date_precision: Precision


@dataclass(frozen=True)
class GeneratedDocument:
    subject_index: int
    document_type: str  # one of the document module's types
    file_name: str
    source_description: str
    golden: GoldenDocument  # the text, the recorded date, and the answer key for this document

    @property
    def data(self) -> bytes:
        return self.golden.text.encode("utf-8")


@dataclass(frozen=True)
class GeneratedSet:
    parameters: GenerationParameters
    subjects: tuple[GeneratedSubject, ...]
    documents: tuple[GeneratedDocument, ...]
    dataset: GoldenFile

    def dataset_json(self) -> str:
        """The answer key as the one canonical text its hash is taken of (and the file holds)."""
        return dataset_json(self.dataset)

    @property
    def dataset_hash(self) -> str:
        return hashlib.sha256(self.dataset_json().encode("utf-8")).hexdigest()


def dataset_json(dataset: GoldenFile) -> str:
    dumped = dataset.model_dump(mode="json", exclude_defaults=True)
    return json.dumps(dumped, indent=1, ensure_ascii=False) + "\n"
