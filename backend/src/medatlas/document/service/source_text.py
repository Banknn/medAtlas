"""The text of a stored document, in the one form every parser starts from.

Normalising happens inside each parser, so the parser's version covers it: what a parser produces
from given bytes never depends on anything outside the parser.
"""

from medatlas.document.type.segment import SourceTextError

_BYTE_ORDER_MARK = "\ufeff"


def normalize_source(data: bytes) -> str:
    """Decode UTF-8, drop a leading byte order mark, and use `\\n` for every line ending.

    Upload validation already refuses anything that is not UTF-8, so a failure here means the stored
    bytes are not what was validated.
    """
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise SourceTextError from error
    text = text.removeprefix(_BYTE_ORDER_MARK)
    return text.replace("\r\n", "\n").replace("\r", "\n")
