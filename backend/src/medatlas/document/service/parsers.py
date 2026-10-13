"""Which parser reads which kind of document, and how to find the one a run recorded.

A run records the parser's name and version. When the worker executes it, it must find exactly that
parser: running a different version under the recorded label would make the provenance untrue.
"""

from collections.abc import Mapping

from medatlas.document.service import parser_markdown, parser_plain_text
from medatlas.document.type.document import MediaType
from medatlas.document.type.segment import Parser

PLAIN_TEXT = Parser(
    name=parser_plain_text.NAME, version=parser_plain_text.VERSION, parse=parser_plain_text.parse
)
MARKDOWN = Parser(
    name=parser_markdown.NAME, version=parser_markdown.VERSION, parse=parser_markdown.parse
)

# One parser per accepted media type. The current version of each is the one used for new parses.
PARSERS: Mapping[MediaType, Parser] = {"text/plain": PLAIN_TEXT, "text/markdown": MARKDOWN}


def parser_for(media_type: MediaType, parsers: Mapping[MediaType, Parser] = PARSERS) -> Parser:
    """The parser to use for new parses of a document of this media type."""
    return parsers[media_type]


def find_parser(
    name: str, version: str, parsers: Mapping[MediaType, Parser] = PARSERS
) -> Parser | None:
    """The parser with exactly this name and version, or None if it is no longer available."""
    for parser in parsers.values():
        if parser.name == name and parser.version == version:
            return parser
    return None
