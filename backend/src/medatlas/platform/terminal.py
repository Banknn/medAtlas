"""Printing untrusted text to a terminal safely.

Model output is untrusted. Printed raw, it could carry terminal escape sequences (which can move the
cursor, clear the screen, or change the window title), a carriage return that overwrites the line
above, or invisible characters that make text read differently from what it is.
"""

import unicodedata

# Newlines and tabs are ordinary layout; every other control or invisible character is shown, not
# acted on.
_KEPT = {"\n", "\t"}
# Cc: controls (ESC, CR, the C1 range). Cf: invisible formatting (zero-width, bidirectional
# overrides). Zl, Zp: Unicode line and paragraph separators.
_ESCAPED_CATEGORIES = {"Cc", "Cf", "Zl", "Zp"}


def escape_for_terminal(text: str) -> str:
    """Replace control and invisible characters with visible escapes such as ``\\x1b``.

    Everything else, including non-Latin scripts and emoji, is unchanged. A backslash sequence that
    was already in the text is not distinguished from one added here: this is for reading, not for
    round-tripping.
    """
    shown: list[str] = []
    for char in text:
        if char in _KEPT or unicodedata.category(char) not in _ESCAPED_CATEGORIES:
            shown.append(char)
            continue
        code = ord(char)
        if code <= 0xFF:
            shown.append(f"\\x{code:02x}")
        elif code <= 0xFFFF:
            shown.append(f"\\u{code:04x}")
        else:
            shown.append(f"\\U{code:08x}")
    return "".join(shown)
