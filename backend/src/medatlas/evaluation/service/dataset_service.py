"""Loading a dataset file into the database.

A dataset is versioned and immutable: the file for `name` v`n` always means the same cases. Loading
it again changes nothing. Loading a file whose content differs from what is stored under the same
name and version is an error, because changing cases in place would make old results unreproducible;
the file must get a new version number.
"""

import hashlib
import json
from pathlib import Path

from pydantic import ValidationError

from medatlas.evaluation.repo import eval_repo
from medatlas.evaluation.type.evaluation import (
    DatasetChangedError,
    DatasetFileError,
    DatasetFixture,
    EvalDataset,
)
from medatlas.platform.db import Database


def read_dataset_file(path: Path) -> DatasetFixture:
    try:
        return DatasetFixture.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, ValidationError) as error:
        # The message is dropped on purpose: it could quote the file.
        raise DatasetFileError(f"cannot read dataset file {path.name}") from error


def content_hash(fixture: DatasetFixture) -> str:
    """SHA-256 over everything that defines the dataset, independent of the order of its cases."""
    envelope = json.dumps(
        [
            fixture.name,
            fixture.version,
            fixture.description,
            sorted([case.key, case.input] for case in fixture.cases),
        ],
        ensure_ascii=True,
    )
    return hashlib.sha256(envelope.encode("utf-8")).hexdigest()


def load_dataset(db: Database, fixture: DatasetFixture) -> EvalDataset:
    """Store the dataset and its cases if they are new; return the stored dataset.

    Raises `DatasetChangedError` if this name and version are stored with different content.
    """
    wanted_hash = content_hash(fixture)
    if len({case.key for case in fixture.cases}) != len(fixture.cases):
        raise DatasetFileError("two cases have the same key")
    with db.transaction() as conn:
        existing = eval_repo.get_dataset(conn, fixture.name, fixture.version)
        if existing is not None:
            if existing.content_hash != wanted_hash:
                raise DatasetChangedError(fixture.name, fixture.version)
            return existing
        dataset = eval_repo.insert_dataset(
            conn,
            name=fixture.name,
            version=fixture.version,
            description=fixture.description,
            content_hash=wanted_hash,
        )
        for case in fixture.cases:
            eval_repo.insert_case(
                conn, dataset_id=dataset.id, case_key=case.key, input_text=case.input
            )
        return dataset
