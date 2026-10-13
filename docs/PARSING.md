# MedAtlas: Parsing

How a stored document version becomes **segments**: its sections and paragraphs, each with a stable
location. This is the contract later milestones build on (a passage of a document is cited by its segment).
Design context: [`DATA-MODEL.md`](DATA-MODEL.md) section 3.4, [`ARCHITECTURE.md`](ARCHITECTURE.md) section 6.2,
[ADR-0013](adr/0013-processing-runs-and-the-worker.md).

Parsing is **structural and deterministic**. It splits text at the boundaries the document itself declares.
It does not interpret, normalise, correct, summarise, or classify anything, uses no AI, and never changes the
stored original.

## What happens

1. A person asks for a version to be parsed (`POST .../versions/{id}/parse`). Nothing is parsed in the request:
   a `parse` run is queued with the parser for the version's media type, and the API answers `202`.
2. The worker (`make worker`) claims the run, reads the stored bytes (verified against their hash), runs
   exactly the parser the run recorded, and writes the version's segments, all in the same transaction in which
   the run becomes `succeeded`. If anything fails, no segment is written.
3. The segments are read with `GET .../versions/{id}/segments`.

A parse works for an unassigned document too: it does not depend on a subject (ADR-0005), and it does not block
reassigning the document, because its output is subject-independent.

## Segments

| Field | Meaning |
|---|---|
| `kind` | `section` (a heading) or `paragraph` (a block of text). No other kinds exist yet. |
| `ordinal` | Position in reading order, starting at 1, unique within a parse. |
| `path` | The segment's address (below), unique within a parse. |
| `parent_id` | The section that contains it, or none for a top-level segment. |
| `text` | The segment's text. Never empty. |

A segment belongs to the document version and to the parse run that wrote it. Segments are **immutable**: the
database refuses to update or delete them. A newer parser version does not edit them; it writes a **new set**
and the old set stays (existing evidence may point at it). The *current* parse of a version is its most
recently finished successful run, and an older parse can be read by naming its run.

### Paths

A path is a chain of steps separated by `/`. Each step is a letter and a number:

- `s` is a section, `p` is a paragraph.
- The number is the 1-based position among the siblings **of that kind** under the same parent.

So `p2` is the second top-level paragraph, `s2` the second top-level section, `s2/p3` the third paragraph of
the second section, and `s1/s2/p1` the first paragraph of the second subsection of the first section. A path
has no text in it, so it does not change if wording does, and it holds nothing sensitive. The database checks
its shape, that its last step matches the segment's kind, and that it has more than one step exactly when the
segment has a parent. A parent is always a section of the same parse.

## The text of a segment

Parsers start from the **normalised source**: the stored bytes decoded as UTF-8, with a leading byte order mark
removed and every line ending (`\r\n`, `\r`) turned into `\n`. A segment's text is an **exact piece of the
normalised source**, with leading and trailing whitespace trimmed. Nothing is reworded, joined, or inserted.
Segments are in the order they appear. A test checks this for every parser and every fixture, so a parser can
neither invent nor reorder text. Line breaks inside a paragraph are kept (a list or a table is still lines of
text), and a viewer must show them.

## Parsers

A parser is a function from bytes to segments with a **name** and a **version**, both recorded on every run
that uses it. The parser for a media type is chosen when the parse is requested.

### `plain_text` version 1 (`text/plain`)

Plain text declares no structure, so none is guessed.

- A paragraph is a run of lines between blank lines. A line of only whitespace is blank.
- Every segment is a top-level paragraph (`p1`, `p2`, ...). There are no sections.
- A heading-like line (all capitals, ending in a colon) is just part of its paragraph. In a document where a
  title line has no blank line after it, the title and the text under it are one paragraph.

### `markdown` version 1 (`text/markdown`)

Only the structure Markdown declares is used. Nothing is rendered, and HTML in a document is text.

- An **ATX heading** (`#` to `######`, up to three spaces of indentation, then a space or tab and text) starts a
  section. Its text is what follows the marker, without the optional closing `#`s. A heading nests inside the
  nearest earlier heading with fewer `#`, whatever the numbers skipped, and closes every section of the same or
  a deeper level. A heading ends the paragraph above it even without a blank line.
- Any other run of lines between blank lines is a **paragraph**, left exactly as written: lists, tables,
  quotations, and inline markers such as `**bold**` or `[a](b)` stay in the text.
- A **fenced code block** (three or more backticks or tildes) is one paragraph. Blank lines and `#` lines in it
  do not split it or start sections. A fence that is never closed runs to the end of the document.
- Text before the first heading is at the top level.
- **Not recognised**, and so ordinary paragraph text: underlined (setext) headings, indented code, HTML, and a
  `#` line with no text. A `#` not followed by a space (`#hashtag`) is text, and so is `C# language`.

## Limits and failures

- A parse writes at most **50,000 segments**. A document that would produce more fails with `limit_exceeded`
  and writes nothing (a small file can hold millions of one-character paragraphs).
- A stored file that is missing, no longer matches its recorded hash, or is not UTF-8 fails with
  `source_unavailable`. This is not retried: trying again would give the same answer.
- A run queued for a parser version the code no longer has fails with `component_unavailable`. It never runs
  another version under that label.
- An empty document is refused at upload; a document of only blank lines parses to no segments.
- Only UTF-8 text and Markdown are parsed. PDF, scanned documents, and OCR are not (see the roadmap's deferred
  ideas).

A failed run stores only its code (ADR-0013); document text is never in an error, a log line, or a run.

## Changing or adding a parser

A parser's output is what everything after it relies on, so **a change to what a parser produces is a new
version**, never an edit to an old one's behaviour.

1. Add the new behaviour as a new `VERSION` in the parser module (a new name for a new parser, such as `pdf_text`).
2. Register it in `document/service/parsers.py`. The registry's current entry is used for new parses; a run
   already queued for the old version fails with `component_unavailable` rather than silently using the new one.
3. Review the new output for every fixture against its source, then update the golden files in
   `backend/tests/golden/parse/` together with the version. The golden test fails if the parser version and the
   golden file disagree, or if any output changes.
4. Add unit tests for the new rules, and keep the invariant check (`tests/unit/parse_helpers.py`) passing.
5. Record the change in this document. Segments written by the old version are kept and remain readable.

To regenerate a golden file for review (it must be read against its source before it is committed):

```bash
cd backend && uv run python - <<'EOF'
import json
from pathlib import Path
from medatlas.document.service.parsers import parser_for
from medatlas.synthetic.service import fixture_service

directory = fixture_service.DEFAULT_FIXTURES_DIR
for doc in fixture_service.load_manifest(directory).documents:
    path = directory / doc.file
    parser = parser_for("text/markdown" if path.suffix == ".md" else "text/plain")
    segments = parser.parse(path.read_bytes())
    paths = {s.ordinal: s.path for s in segments}
    payload = {
        "parser": {"name": parser.name, "version": parser.version},
        "source": path.name,
        "segments": [
            {"kind": s.kind, "path": s.path,
             "parent_path": paths[s.parent_ordinal] if s.parent_ordinal else None, "text": s.text}
            for s in segments
        ],
    }
    Path("tests/golden/parse", f"{path.name}.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
EOF
```

## Where the code is

| Piece | File (under `backend/src/medatlas/`) |
|---|---|
| Source normalisation | `document/service/source_text.py` |
| Paths, ordinals, parents, the limit | `document/service/segment_builder.py` |
| The parsers | `document/service/parser_plain_text.py`, `parser_markdown.py` |
| Registry | `document/service/parsers.py` |
| Requesting and running a parse | `document/service/parse_service.py` |
| Reading segments | `document/service/segment_service.py` |
| The worker and runs | `processing/` |
| Tables | `backend/migrations/0006_processing_run.sql`, `0007_segment.sql` |
