-- depends: 0018_synthetic_generator
-- Owning module: search (docs/DATA-MODEL.md section 3.16; ADR-0024), with the stage it gives processing_run (processing, 3.14), one
-- additive uniqueness on segment (document, 3.4), and the full-text indexes it puts on the typed content of a fact (fact, 3.6).
--
-- text_chunk        a retrieval unit: a piece of one segment's text, with the segment and the offsets it covers, so any hit
--                   maps back to a place in a document version. Derived data: it can be rebuilt, and it is never changed.
-- processing_run    gains the stage `chunk`. A chunk run reads one parse (its parent run) and names no model.
-- full-text indexes on the five typed fact tables, so a fact's words can be found without a scan. They are indexes only:
--                   no column is added to a fact table, and nothing about a fact changes.
--
-- Rules enforced here rather than only in application code:
--   * a chunk belongs to a `chunk` run, to the version that run read, and to a segment of the parse that run read;
--   * a chunk's text is exactly the segment's text at its offsets, and it is short enough to index;
--   * a chunk is never updated or deleted, and one run never makes the same range twice.
--
-- Migrations 0001 to 0018 are not edited. No existing row is rewritten. The full-text configuration is `simple`
-- (words lower-cased, no stemming, no stop words, so no language is assumed); changing it is a new migration.

-- --- the stage ---------------------------------------------------------------------------------------------
-- A `chunk` run is deterministic: it names no prompt, provider, or model (the identity check of 0016 already requires
-- that for every stage but extract and normalize), and it reads one parse, exactly as an `extract` run does.
ALTER TABLE processing_run DROP CONSTRAINT processing_run_stage_check;
ALTER TABLE processing_run
    ADD CONSTRAINT processing_run_stage_check CHECK (stage IN ('parse', 'extract', 'normalize', 'chunk'));

ALTER TABLE processing_run DROP CONSTRAINT processing_run_parent_matches_stage;
ALTER TABLE processing_run
    ADD CONSTRAINT processing_run_parent_matches_stage
        CHECK ((stage IN ('extract', 'chunk')) = (parent_run_id IS NOT NULL));

-- Lets a chunk name its run together with the parse that run read, and a segment be named with the parse it is in.
-- (A foreign key does not compare a null, so a run with no parent is unaffected.)
ALTER TABLE processing_run ADD CONSTRAINT processing_run_id_parent_unique UNIQUE (id, parent_run_id);
ALTER TABLE segment ADD CONSTRAINT segment_id_parse_unique UNIQUE (id, parse_run_id);

-- --- the chunks --------------------------------------------------------------------------------------------
CREATE TABLE text_chunk (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    processing_run_id   uuid NOT NULL,
    -- Generated, so that the foreign key below can demand a chunk run.
    run_stage           text GENERATED ALWAYS AS ('chunk') STORED,
    document_version_id uuid NOT NULL,
    -- The parse the chunk run read, and so the parse the segment must be in.
    parse_run_id        uuid NOT NULL,
    segment_id          uuid NOT NULL,
    -- Characters (Unicode code points) of the segment's text, counted from 0; the end is exclusive.
    start_offset        integer NOT NULL CHECK (start_offset >= 0),
    end_offset          integer NOT NULL,
    -- At most 4,000 characters: far below what one full-text vector can hold (about a megabyte), so indexing cannot fail.
    text                text NOT NULL CHECK (char_length(text) BETWEEN 1 AND 4000),
    -- What the full-text index is built on. Words are lower-cased and kept as written (no stemming, no stop words).
    tsv                 tsvector GENERATED ALWAYS AS (to_tsvector('simple', text)) STORED,
    created_at          timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT text_chunk_not_empty CHECK (end_offset > start_offset),
    CONSTRAINT text_chunk_as_long_as_its_range CHECK (char_length(text) = end_offset - start_offset),
    CONSTRAINT text_chunk_unique_range UNIQUE (processing_run_id, segment_id, start_offset),
    CONSTRAINT text_chunk_run_fk FOREIGN KEY (processing_run_id, run_stage)
        REFERENCES processing_run (id, stage),
    CONSTRAINT text_chunk_run_version_fk FOREIGN KEY (processing_run_id, document_version_id)
        REFERENCES processing_run (id, document_version_id),
    CONSTRAINT text_chunk_run_parse_fk FOREIGN KEY (processing_run_id, parse_run_id)
        REFERENCES processing_run (id, parent_run_id),
    CONSTRAINT text_chunk_segment_fk FOREIGN KEY (segment_id, parse_run_id)
        REFERENCES segment (id, parse_run_id)
);

CREATE INDEX text_chunk_tsv_idx ON text_chunk USING gin (tsv);
CREATE INDEX text_chunk_version_idx ON text_chunk (document_version_id, processing_run_id);
CREATE INDEX text_chunk_segment_idx ON text_chunk (segment_id);

-- --- the text is the segment's text ------------------------------------------------------------------------
-- The same rule as a source span's quote (migration 0012): a chunk is a piece of a segment, never a rewording of it.
CREATE FUNCTION text_chunk_check_text() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    segment_text text;
BEGIN
    SELECT text INTO segment_text FROM segment WHERE id = NEW.segment_id;
    IF segment_text IS NULL
        OR NEW.end_offset > char_length(segment_text)
        OR substr(segment_text, NEW.start_offset + 1, NEW.end_offset - NEW.start_offset)
            IS DISTINCT FROM NEW.text THEN
        RAISE EXCEPTION 'a text_chunk must be exactly the segment text at its offsets'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER text_chunk_check_text
    BEFORE INSERT ON text_chunk
    FOR EACH ROW EXECUTE FUNCTION text_chunk_check_text();

CREATE TRIGGER text_chunk_immutable
    BEFORE UPDATE OR DELETE ON text_chunk
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();

-- --- the words of a fact ---------------------------------------------------------------------------------
-- One index per typed table, on exactly the words a search matches (ADR-0024, D4): the typed content of a revision, never a
-- quote, a time phrase, or a concept mapping. A query must use the same expression to use the index; the expressions are
-- written once in `search/repo/fact_search_repo.py`, and a test checks that each query uses its index. Typed rows are never
-- updated, so an index on them cannot go stale; which revision is the current one is decided when a query runs.
CREATE INDEX fact_condition_fts_idx ON fact_condition
    USING gin (to_tsvector('simple', condition_text));
CREATE INDEX fact_observation_fts_idx ON fact_observation
    USING gin (to_tsvector('simple',
        name || ' ' || value_text || ' ' || coalesce(unit, '') || ' ' || coalesce(reference_range, '')
        || ' ' || coalesce(flag, '')));
CREATE INDEX fact_medication_statement_fts_idx ON fact_medication_statement
    USING gin (to_tsvector('simple',
        substance || ' ' || coalesce(dose, '') || ' ' || coalesce(route, '') || ' ' || coalesce(frequency, '')
        || ' ' || coalesce(status_text, '')));
CREATE INDEX fact_procedure_fts_idx ON fact_procedure
    USING gin (to_tsvector('simple', procedure_text));
CREATE INDEX fact_event_fts_idx ON fact_event
    USING gin (to_tsvector('simple', event_text));
