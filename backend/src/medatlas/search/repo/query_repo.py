"""SQL that reads a search phrase the way the database will, before any search is made."""

from medatlas.platform.db import Connection
from medatlas.search.type.chunking import FTS_CONFIG

# The configuration is part of the SQL text, not a parameter: an index is used only by a query that
# names the same configuration as a constant (docs/adr/0024).
CONFIG = f"'{FTS_CONFIG}'"


def has_positive_term(conn: Connection, query: str) -> bool:
    """Whether the phrase asks for at least one word to be present.

    A phrase of only punctuation has no words, and a phrase made only of exclusions ("-fever") or
    an alternative with one ("pain or -fever") would match nearly every passage: such a phrase is
    not searched. `querytree` is the part of the query an index can serve, and is `T` when there
    is none.
    """
    row = conn.execute(
        f"SELECT querytree(websearch_to_tsquery({CONFIG}, %s))::text AS tree",
        (query,),
    ).fetchone()
    assert row is not None  # noqa: S101  (the statement always yields a row)
    return str(row["tree"]) not in ("", "T")
