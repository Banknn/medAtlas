"""Golden tests: the parsers' output for the synthetic fixtures, reviewed by hand and checked in.

A golden file is the expected segments for one fixture document, plus the parser (name and version)
it is for. Changing what a parser produces is a new parser version (docs/PARSING.md), so these tests
fail on any change until the new output has been reviewed against the source and the golden file and
the version are updated together.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from medatlas.document.service.parsers import parser_for
from medatlas.document.service.upload_validation import resolve_media_type
from medatlas.synthetic.service import fixture_service
from tests.unit.parse_helpers import assert_faithful

FIXTURES = fixture_service.DEFAULT_FIXTURES_DIR
GOLDEN = Path(__file__).resolve().parents[1] / "golden" / "parse"
DOCUMENTS = [Path(d.file).name for d in fixture_service.load_manifest(FIXTURES).documents]


def test_every_fixture_document_has_a_golden_file_and_every_golden_file_a_fixture() -> None:
    assert sorted(path.name for path in GOLDEN.glob("*.json")) == sorted(
        f"{name}.json" for name in DOCUMENTS
    )


@pytest.mark.parametrize("name", DOCUMENTS)
def test_the_parser_gives_the_reviewed_segments_for_a_fixture(name: str) -> None:
    source = (FIXTURES / "documents" / name).read_bytes()
    golden: dict[str, Any] = json.loads((GOLDEN / f"{name}.json").read_text("utf-8"))
    media_type = resolve_media_type(None, name)
    assert media_type is not None
    parser = parser_for(media_type)
    assert golden["parser"] == {"name": parser.name, "version": parser.version}, (
        "the parser changed: review its output and update the golden file with the version"
    )

    segments = parser.parse(source)
    assert_faithful(source, segments)
    paths = {segment.ordinal: segment.path for segment in segments}
    actual = [
        {
            "kind": segment.kind,
            "path": segment.path,
            "parent_path": paths[segment.parent_ordinal] if segment.parent_ordinal else None,
            "text": segment.text,
        }
        for segment in segments
    ]
    assert actual == golden["segments"]
