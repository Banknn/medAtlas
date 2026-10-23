# ADR-0024: Keyword search, text chunks, and the retrieval baseline

**Status:** **Accepted (2026-10-24)**; written as Proposed on 2026-10-24 in M11. The project owner answered the five open questions of the M11 plan on 2026-10-24 (the decisions in *Owner's answers* below), which
authorised the work and was not an acceptance. After M11 was built, documented, and checked, the owner **accepted the ADR as a whole** (D1 to D7) on 2026-10-24, on the basis of the M11 report, **with its documented limitations**:
the `simple` configuration (no stemming, no stop words, no synonyms), ASCII-only case folding under the database's current locale, no Thai word segmentation, token boundaries that depend on punctuation, and passage links that
open the latest successful parse without a parse-run identifier (*Consequences*). The owner's answers fixed the technology (PostgreSQL's built-in full-text search), the scope (one named subject), which words of a fact are
searched, the endpoint, and how the retrieval baseline is made; D3, D5, and D7 were engineering decisions made while building, and the acceptance covers them. The acceptance does **not** say that CI has passed (nothing is
committed or pushed), that migrations 0015 to 0019 are applied to the development database, or that any database operation is authorised; that M11 is closed; that the language limits are to be changed or are not; or that the
retrieval baseline measures a model or says anything about real clinical records. This ADR changes no accepted ADR. *Amendments* records what the check against the implementation found.

## Context
M11 asks to "find documents and facts by keyword, with explainable, location-preserving results", with deterministic chunking, full-text search, filters, and a measurable retrieval baseline, and nothing that
belongs to M12 (embeddings, vector indexes, semantic or hybrid ranking, rerankers, answer generation, query rewriting by AI). The facts that shape the answers:

1. **The text is already in the database, in segments** (M3), with a path and an ordinal, and the text of a `source_span`'s quote is already enforced to be the segment's text at its offsets (migration 0012). A chunk
   that is a piece of a segment can be held to the same rule, so any hit resolves to a place in a document version.
2. **A document without a subject has no place in subject-scoped retrieval** (ADR-0005, DATA-MODEL 3.2): chunks are subject-attributed derived data, so they must refuse the reassignment that would give them the wrong
   subject, as facts already do (M5a). There is no access control until M19, so a search that crossed subjects would have no one to ask.
3. **Evaluation subjects exist** (ADR-0023): invented subjects whose documents are never added to, moved, or given a new version, kept out of four lists by default and reachable by name.
4. **The roadmap's retrieval evaluation reads "M10 labeled queries", and M10 made none.** M10 made answer keys: for every document, each statement it makes with the exact quote it was made from (ADR-0023, D1).
5. **The database is created without a locale** (`scripts/db.sh` runs `initdb --no-locale`, so `C`), and a document may be in Thai, which is written without spaces between words. Both limit what a keyword search can do
   without extensions or a language-specific dictionary (see *Consequences*).
6. **Medical safety.** A match says that words occur. It does not say that the thing is present, true, or relevant, and a negated or family-history statement matches the words of an affirmed one. A search must not
   turn that into an answer.

## Owner's answers (2026-10-24; they authorised the work and are not an acceptance)
1. **The retrieval evaluation's labelled queries are derived from the M10 answer keys** and the roadmap records that as a refinement of its text ("M10 labeled queries"); nothing claims M10 delivered labelled queries. The
   metrics are a synthetic exact-keyword baseline and are not evidence about real clinical records.
2. **PostgreSQL's built-in full-text search.** No embeddings, vector index, hybrid or semantic ranking, reranker, answer generation, or query rewriting by AI.
3. **A search is of one explicitly selected subject.** An evaluation subject can be searched when selected; there is no public `purpose` parameter and no cross-subject leakage, with tests, consistent with ADR-0023.
4. **The words of a fact that are searched are those of its current revision only**: the condition's text; an observation's name, value, unit, reference range, and flag; a medication statement's substance, dose,
   route, frequency, and status text; a procedure's text; an event's text. Not evidence quotes, temporal expressions, concept mappings, or older revisions. A rejected fact only when the state filter names it. A hit
   always carries its state, certainty, and polarity. Revision history is preserved.
5. **`GET /api/v1/subjects/{subject_id}/search`**: no cross-subject endpoint, no global menu item, a Search entry on the subject page; the retrieval evaluation is an internal service over a batch's subjects, not a public API.

## Decision

### D1. PostgreSQL full-text search, the `simple` configuration, no extension (owner's answer 2)
Every index and every query uses `to_tsvector('simple', …)` / `websearch_to_tsquery('simple', …)` and ranks with `ts_rank_cd`. `simple` lower-cases words and keeps them as written: **no stemming, no stop words, no
synonyms**, so no language is assumed (PROJECT.md, assumption 4) and a match is exactly "these whole words occur". The configuration is a constant of the SQL text (`search/repo/query_repo.py`), not a parameter, because
an index serves only a query that names the same configuration; changing it is a new migration. No extension, dependency, or service is added: PostgreSQL is already the one database (ADR-0004, ADR-0011), and a GIN index over a generated
`tsvector` is inspectable with `EXPLAIN` and rebuildable.

### D2. A search is of one named subject (owner's answers 3 and 5)
`GET /api/v1/subjects/{subject_id}/search` takes the subject in the path. A research subject and an evaluation subject are searched the same way; **naming the subject is what scopes the search**, as it scopes a subject's
timeline (ADR-0023, D2: a request that names a subject is not filtered by purpose). There is no `purpose` parameter, no endpoint across subjects, and no search in the main menu; the entry is a button on the subject page and a
panel on a version's page. Every query bounds its rows by the subject (a document without a subject is never searched), and tests show that a word that occurs only in one subject's documents is not found in another's,
for research and for evaluation subjects, and that an evaluation subject is not in the default lists. The retrieval evaluation (D6) calls an internal function that takes a **set of subjects** (a batch's); nothing in
the API reaches it.

### D3. Chunks, and the `chunk` stage
A **chunk** is a piece of one segment's text: normally the whole segment, and, when a segment is longer than 2,000 characters, consecutive pieces cut at a line break, then a sentence end, then a space (the last found
in the final quarter of the window), else at the limit; a piece that is only white space is not made. Offsets count characters (Unicode code points) from 0, end exclusive. The pieces are the text in order with nothing
lost except white space between them, and the chunker is pure and deterministic; a test pins the pieces of fixed texts, and any change to the rules needs a new `CHUNK_VERSION`.

The **`chunk` stage** is a deterministic `processing_run` (component `chunk_text`, version `1`, no model, no prompt) that reads one parse (its parent run, as an `extract` run does) and writes the chunks of that parse in the
transaction in which the worker marks the run succeeded. It is **requested by a person** (`POST /documents/{d}/versions/{v}/chunk`: `202`, or `200` for one already done) and never automatic; it is refused with
`409 subject_required` or `409 parse_required` and queues nothing. The same chunking asked twice is the same run. **Search reads the chunks of each version's latest succeeded `chunk` run**, so a version chunked again is not found
twice. Because chunks are subject-attributed, **reassigning a document is refused with `409 document_has_chunks` once any of its versions has a succeeded chunk run** (DATA-MODEL 3.2's obligation, as for facts in M5a);
the chunk stage locks the document row, so a chunk can neither slip in between the check and the change nor be attributed to a subject the document no longer has. A chunk is **derived and immutable**: the database refuses
to update or delete it, and refuses one whose text is not exactly the segment's text at its offsets.

### D4. What of a fact is searched (owner's answer 4)
The typed words of a fact's **current (latest) revision**, and nothing else: `condition_text`; an observation's `name`, `value_text`, `unit`, `reference_range`, and `flag`; a medication statement's `substance`, `dose`,
`route`, `frequency`, and `status_text`; `procedure_text`; `event_text`. Not the evidence quote (it is a passage of the document, found as one), not the words of a time, not a concept mapping, and not an earlier revision:
a correction replaces the words that are searched, and the model's original stays in the fact's history. A rejected fact is listed only when the state filter names `rejected`; the default is `unverified`, `verified`, and
`corrected` (the default-view rule: DATA-MODEL 3.6's lifecycle, "hidden from default views", and the roadmap's M11 entry). A hit is the fact exactly as the fact endpoints return it, so it carries its state, certainty, polarity, experiencer, and modality; the words that matched are said field
by field and marked. One expression index per typed table serves the match (migration 0019), written once in `fact_search_repo.py`, with a test that each kind's query uses its index; the current revision is chosen when
the query runs, so no column is added to a fact table and nothing about a fact changes.

### D5. The query and the answer
**The phrase** is data: it is bound as a parameter, read by `websearch_to_tsquery` (which has no syntax that can fail or run code), never put into SQL text, never logged, and never repeated in an error. It supports
words (all must be present), `"a quoted phrase"`, `or`, and `-excluded`. A phrase of at most 200 characters, with no control characters, and with **at least one positive term** is searched; one that is empty, only
punctuation, or only exclusions would match nearly everything and is refused `422 invalid_query`. **The answer** has two lists, **passages** and **facts**, that are never merged, because their scores come from different texts
and cannot be compared. Each is ranked by `ts_rank_cd`, then by a natural key, so the same data gives the same order; `limit` is 20 by default and at most 100, and the list says `total` and `truncated` (no cursor: a
reader narrows the search). Every hit says its `method` (`keyword`), its `score`, the words that matched, and where it is: a passage gives its segment (id, path, ordinal), its offsets, and its document version; a fact
gives its document version. **Highlights are ranges of the text, in characters, never markup**: the database marks the words that matched (`ts_headline`) with single private-use characters chosen to occur in no text
being marked, and the marked text is read back into ranges of the original; if it cannot be read back exactly, the hit has no highlights rather than wrong ones, and the web draws `<mark>` elements from the ranges.
**Filters** (all narrow, none widens beyond the subject): document type, fact state, and a date range, which keeps a passage whose version's recorded document date overlaps it and a fact whose stated period overlaps
it, and **never removes what has no date** (the timeline's rule, including a period with no stated end continuing after its start). The response is `Cache-Control: private, no-store`, because it holds document text.
**A match is not an answer:** a negated, planned, or family-history statement matches the words of an affirmed one, which is why a fact hit carries its attributes and the page says so.

### D6. The retrieval evaluation (owner's answer 1)
`evaluation/service/retrieval_eval.py`, run by `python -m medatlas eval retrieval --golden-file …` (`make eval-retrieval`), measures keyword search on **queries made from an answer key**: for each statement a key lists
(a condition's text, an observation's name, a medication's substance, a procedure's or event's text), the words the key gives it, as a **phrase** and as **the same words unquoted**. **Relevant** is a place (a
document of the dataset and a segment path) where the key lists a statement with the same words after normalisation, and a passage counts there when it overlaps one of the key's quotes. It makes the dataset's batch of evaluation subjects (idempotent), parses and chunks its documents in
process, runs every query through the real search and the real index over the whole batch's subjects (D2), and reports recall@1, @5, and @10 (the share of relevant places found in the first *k*, over the lesser of *k* and the
number of relevant places), MRR, and how many queries found nothing, in all and by kind of statement. It calls no model. **What it is, and is not:** the queries are the key's own words, so the numbers are an
**exact-keyword baseline over invented text**; they say nothing about synonyms, abbreviations, misspellings, or real notes, and measure no model. The relevance rule is conservative: a query "Haemoglobin" is relevant to
places keyed "Haemoglobin" only, while search also finds "Haemoglobin A1c", which counts against recall@*k* without being a wrong hit. The recorded baseline on the two committed datasets (24 documents each) is in
EVALUATION.md and pinned by a test.

### D7. Schema (migration 0019)
`text_chunk` (id; processing run; version; parse run; segment; offsets; text of 1 to 4,000 characters; `tsv`, a generated `tsvector`; created time) with composite foreign keys that make a chunk belong to a `chunk` run, to
the version that run read, and to a segment of the parse that run read; a unique (run, segment, start); a trigger that rejects a text that is not the segment's text at its offsets; a trigger that rejects update and delete;
a GIN index on `tsv`; and indexes by version and by segment. `processing_run` gains the stage `chunk` (a chunk run has a parent run, as an extract run does). Two additive uniqueness constraints let a foreign key name
(run, parent) and (segment, parse). Five GIN expression indexes, one per typed fact table, on the words of D4. No existing row is rewritten, no migration is edited, and no column is added to a fact table.

## Consequences
- **A keyword search is not an understanding of the text.** "HTN" does not find "hypertension"; "pain" does not find "painful"; "ไข้" does not find "มีไข้". The search page says there is no stemming and no synonym.
  Semantic and hybrid retrieval are M12.
- **Case folding depends on the database's locale.** In the project-local cluster (created `--no-locale`, so `C`), only ASCII letters are folded: "CAFÉ" does not find "café". **Thai is not word-segmented**:
  PostgreSQL's parser splits on spaces and punctuation, so a Thai phrase is found only as the whole space-delimited run it was written as. **Punctuation decides the words**: "chest-pain" is indexed as "chest-pain",
  "chest" and "pain", but "chest/pain" is one word and "12-3-2024" is not read as a date. Fixing these (an ICU collation for the database, a Thai dictionary, an `unaccent`-style step) would be a decision about the
  database and is **not made here**; it is listed for the owner.
- **A version is searched for passages only after it has been prepared** (chunked), by a person, in the background. Facts are found without chunking, so the two lists can differ for a version that was extracted and not
  chunked; the page says "only prepared versions are searched" and the version page says where a version stands.
- **Reassignment is refused once a version is chunked.** The remedy is the one DATA-MODEL 3.2 already gives (ingest the bytes again under the correct subject), and a person is told before they prepare a version.
- **A link from a passage opens the latest successful parse.** The chunk records the parse it came from, but the passage's link does not carry it: with one parser version today the two are the same; when a second parser
  version exists, a link to a passage of an older parse may name a path the newer parse does not have, and the page then shows no mark. Carrying the parse run in the link is a small change listed as technical debt.
- **Rows.** A chunk repeats the segment's text, so the text of a parsed document is held twice, plus a GIN index; the M11 report records the measured sizes. A chunk run is rebuildable (a new chunker version queues new work and
  leaves the earlier chunks).
- **Measurements are small.** At 11,075 chunks and 17,330 facts (a scratch database, one laptop) a search of one subject took 1.5 to 4.4 ms at the 95th percentile (M11 report); nothing is claimed about a database a
  hundred times larger, and the subject scope bounds what any query reads by one subject's rows only when the planner uses it.
- **The retrieval baseline is a ceiling for exact words, not a measure of search quality.** Its numbers are near 1 because the queries are the key's own words.
- Search reads text and facts and changes neither. It writes only `text_chunk`, and only through the `chunk` stage. The `search` module depends on `document`, `fact`, `subject`, `processing`, and `platform`, and only
  `evaluation` depends on `search` (tests check both). It adds no dependency to the project, calls no model, and logs identifiers, counts, and durations, never a phrase or a passage.

## Alternatives considered
- **A search service or engine (Elasticsearch, OpenSearch, Meilisearch, Typesense).** Better language handling and typo tolerance, at the cost of a second datastore to run, to keep in step with PostgreSQL, and to secure with
  medical text in it. Rejected by the owner's answer 2; replaceable later behind `search`'s service if the baseline shows a need.
- **`pg_trgm` or an `unaccent` extension.** Fuzzy and accent-insensitive matching would address misspellings and some of the locale limits, but it is a different kind of match that M11 does not need to define a baseline, and it
  is an extension to install and an index to size. Left for a later milestone with the measurements to justify it.
- **An `english` configuration (stemming).** "pain" would find "painful", and the project would claim a language it does not have a requirement for. Rejected: the configuration is part of what a match means (D1).
- **Searching every revision of a fact.** Would find the model's original wording of a corrected fact and list the fact for words it no longer says. Rejected by the owner's answer 4: the history is preserved, not searched.
- **Chunks of a fixed size across segments.** Would cut across sections and lose the one-to-one mapping to a segment's path. Rejected: a chunk is a piece of one segment, so a hit names a place a reader can open.
- **One merged ranking of passages and facts.** The scores come from different texts and are not comparable, and a merged list would hide whether a hit is the document's words or a model's. Rejected (D5).
- **Hiding evaluation subjects from search, or a `purpose` parameter.** Rejected by the owner's answer 3: naming the subject scopes the search, as ADR-0023 D2 does for its other by-name reads.
- **Chunking automatically after each parse.** It would make every upload do work the person has not asked for and make reassignment impossible without saying so. Rejected: preparing is a person's choice, as extraction is.

## Open decisions for the owner
1. **Accept, amend, or reject this ADR** (D1 to D7). D3, D5, and D7 were decided while building; the owner's answers cover D1, D2, D4, D6, and the endpoint of D5.
2. **Applying migrations 0015 to 0019 to the development database** is not authorised by anything in M11: the development database is recorded at `0014`, and `make migrate` waits for a separate approval after a fresh
   backup (the 2026-10-23 decision).
3. **The language limits in *Consequences*** (the `C` locale's ASCII-only folding, Thai without word segmentation, punctuation tokenization): leave as documented, or open a decision about the database's locale and a
   dictionary, probably with M12.

## Amendments
### 2026-10-24: accepted; what the check against the implementation found
The project owner accepted this ADR as a whole on 2026-10-24 (see *Status*). Before the status changed, the ADR was read in full and checked against the implementation (the code, the migration, the tests, and the scratch run
recorded in the M11 report) and against the owner's five answers. **No discrepancy changes a decision, and no decision or design statement above was rewritten.** The check found three statements of detail that are not exact; they
are left as written and clarified here:

1. **D5** says a phrase that is empty or too long is refused `422 invalid_query`. Through the API, `q` is validated as 1 to 200 characters before the service runs, so an empty or over-long `q` is refused `422 validation_error`
   (the controller's bounds; seen in the scratch run and tested). `422 invalid_query` is the refusal of a phrase that passes those bounds and has no positive term, and the service's own refusal of an empty, over-long, or
   control-character phrase when it is called directly. Every such phrase is refused and none is searched; only the code differs.
2. **D4**, and the comment of migration 0019, say a test shows that each kind's query uses its index. The test (`test_the_words_each_query_matches_are_the_words_each_index_holds`) shows that, with sequential scans off, a
   lookup by the repository's own expression for each kind of fact, and for chunks, is planned on its index. It does not plan the complete production query, which also joins the current revision.
3. **Consequences**, *Measurements are small*, says a search took "1.5 to 4.4 ms at the 95th percentile". In the M11 report's run (eight phrases, 12 subjects, 15 runs each) the medians were 1.5 to 4.1 ms and the 95th
   percentiles 1.6 to 4.4 ms.

**The limitations above are accepted as documented:** the `simple` configuration; ASCII-only case folding under the current `C` locale; no Thai word segmentation; punctuation-dependent token boundaries; and passage links that open
the latest successful parse without a parse-run identifier. **The open decisions above:** number 1 is resolved by this acceptance; number 2 is unchanged, and **this acceptance authorises no database operation** (the
development database is recorded at `0014`, and the 2026-10-23 decision stands); number 3 stays open as to any change, because the accepted design is the one documented here, and a different database locale, a Thai dictionary, or an
accent-folding step would be a new decision (an amendment or a superseding ADR).
