import re
from typing import get_args

from medatlas.document.service import parsers
from medatlas.document.type.document import MediaType


def test_every_accepted_media_type_has_a_parser() -> None:
    assert set(parsers.PARSERS) == set(get_args(MediaType))


def test_the_parser_for_a_media_type_is_the_current_one() -> None:
    assert parsers.parser_for("text/plain").name == "plain_text"
    assert parsers.parser_for("text/markdown").name == "markdown"


def test_names_and_versions_fit_what_a_run_may_record() -> None:
    """The database restricts the component name and version of a processing run."""
    for parser in parsers.PARSERS.values():
        assert re.fullmatch(r"[a-z][a-z0-9_]{0,49}", parser.name)
        assert re.fullmatch(r"[0-9A-Za-z._-]{1,32}", parser.version)


def test_a_parser_is_found_by_exactly_its_name_and_version() -> None:
    assert parsers.find_parser("markdown", "1") is parsers.MARKDOWN
    assert parsers.find_parser("plain_text", "1") is parsers.PLAIN_TEXT
    assert parsers.find_parser("markdown", "99") is None  # a version this code no longer has
    assert parsers.find_parser("pdf", "1") is None
