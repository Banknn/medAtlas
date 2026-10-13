-- depends: 0011_ai_run_link
-- Owning module: fact (docs/DATA-MODEL.md sections 3.5 to 3.9; ADR-0002, ADR-0003, ADR-0015).
--
-- fact             a statement a source makes about a subject: its identity, who produced it, and where it
--                  stands with a human. Never edited or deleted.
-- fact_revision    the content of a fact at one revision (assertion attributes and certainty). Revision 1 is
--                  the original AI proposal exactly as validated; corrections will be later revisions.
-- fact_condition   the type-specific content of a `condition` fact at one revision.
-- source_span      an exact character range inside one segment, with the quote at that range.
-- evidence_link    what supports a fact: a source span, found by a run.
--
-- Rules enforced here rather than only in application code:
--   * an ai_extracted fact names the `extract` run that produced it, has a revision 1 with its typed content, and
--     at least one piece of evidence (checked when the transaction commits, so a fact is written together
--     with all three);
--   * the same proposal is never stored twice for a subject: `proposal_key` is unique per subject, whatever
--     state the fact is in, so re-extraction cannot duplicate a fact or recreate one a person rejected;
--   * a span's quote is exactly the segment text at its offsets;
--   * evidence is found by an `extract` run, lies in the parse that run read, and belongs to a document of
--     the fact's subject, so a fact cannot cite another subject's document;
--   * nothing here is ever updated or deleted.
--
-- Only what M5a uses exists: one fact type (condition), one origin (ai_extracted), one verification state
-- (unverified), one evidence role (supports), and revision 1. Later milestones widen these by migration.
CREATE TABLE fact (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    subject_id         uuid NOT NULL REFERENCES subject (id),
    fact_type          text NOT NULL CHECK (fact_type IN ('condition')),
    origin             text NOT NULL CHECK (origin IN ('ai_extracted')),
    verification_state text NOT NULL DEFAULT 'unverified' CHECK (verification_state IN ('unverified')),
    processing_run_id  uuid NOT NULL,
    -- Constant, so that the foreign key below demands a run of stage `extract`.
    run_stage          text GENERATED ALWAYS AS ('extract') STORED,
    -- SHA-256 of the normalised content of the original proposal (docs/EXTRACTION.md); see the unique key.
    proposal_key       text NOT NULL CHECK (proposal_key ~ '^[0-9a-f]{64}$'),
    -- The real time, so facts written one after another by one run keep their order.
    created_at         timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT fact_run_fk FOREIGN KEY (processing_run_id, run_stage)
        REFERENCES processing_run (id, stage),
    CONSTRAINT fact_unique_proposal UNIQUE (subject_id, proposal_key),
    -- Lets a revision name its fact together with the type it must have.
    CONSTRAINT fact_id_type_unique UNIQUE (id, fact_type)
);

CREATE INDEX fact_run_idx ON fact (processing_run_id);
CREATE INDEX fact_subject_idx ON fact (subject_id, created_at, id);

CREATE TABLE fact_revision (
    fact_id           uuid NOT NULL,
    revision_number   integer NOT NULL CHECK (revision_number = 1),
    fact_type         text NOT NULL,
    polarity          text NOT NULL CHECK (polarity IN ('affirmed', 'negated')),
    experiencer       text NOT NULL CHECK (experiencer IN ('subject', 'family_member', 'other')),
    modality          text NOT NULL CHECK (modality IN ('actual', 'planned', 'hypothetical', 'historical')),
    certainty         text NOT NULL CHECK (certainty IN ('stated', 'hedged', 'unknown')),
    created_by_run_id uuid NOT NULL REFERENCES processing_run (id),
    created_at        timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (fact_id, revision_number),
    CONSTRAINT fact_revision_fact_fk FOREIGN KEY (fact_id, fact_type) REFERENCES fact (id, fact_type),
    -- Lets typed content name its revision together with the type it must have.
    CONSTRAINT fact_revision_type_unique UNIQUE (fact_id, revision_number, fact_type)
);

CREATE TABLE fact_condition (
    fact_id         uuid NOT NULL,
    revision_number integer NOT NULL,
    fact_type       text NOT NULL DEFAULT 'condition' CHECK (fact_type = 'condition'),
    -- The condition as the source words it, never replaced by a normalised form (AGENTS.md section 7).
    condition_text  text NOT NULL CHECK (length(btrim(condition_text)) BETWEEN 1 AND 500),
    PRIMARY KEY (fact_id, revision_number),
    CONSTRAINT fact_condition_revision_fk FOREIGN KEY (fact_id, revision_number, fact_type)
        REFERENCES fact_revision (fact_id, revision_number, fact_type)
);

CREATE TABLE source_span (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    segment_id   uuid NOT NULL REFERENCES segment (id),
    start_offset integer NOT NULL CHECK (start_offset >= 0),
    end_offset   integer NOT NULL,
    quote        text NOT NULL,
    CONSTRAINT source_span_not_empty CHECK (end_offset > start_offset),
    -- That the quote is the text at these offsets (so also as long as the range) is checked by the trigger below.
    CONSTRAINT source_span_unique_range UNIQUE (segment_id, start_offset, end_offset)
);

CREATE TABLE evidence_link (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    fact_id           uuid NOT NULL REFERENCES fact (id),
    source_span_id    uuid NOT NULL REFERENCES source_span (id),
    role              text NOT NULL DEFAULT 'supports' CHECK (role IN ('supports')),
    processing_run_id uuid NOT NULL,
    run_stage         text GENERATED ALWAYS AS ('extract') STORED,
    created_at        timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT evidence_link_run_fk FOREIGN KEY (processing_run_id, run_stage)
        REFERENCES processing_run (id, stage),
    -- A later run that finds the same proposal in the same span is recorded as another link: that is
    -- how a second run corroborates a fact without duplicating it.
    CONSTRAINT evidence_link_unique UNIQUE (fact_id, source_span_id, processing_run_id)
);

CREATE INDEX evidence_link_span_idx ON evidence_link (source_span_id);
CREATE INDEX source_span_segment_idx ON source_span (segment_id);

-- --- the quote is the text -----------------------------------------------------------------------------
CREATE FUNCTION source_span_check_quote() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    segment_text text;
BEGIN
    SELECT text INTO segment_text FROM segment WHERE id = NEW.segment_id;
    IF segment_text IS NULL
        OR NEW.end_offset > length(segment_text)
        OR substr(segment_text, NEW.start_offset + 1, NEW.end_offset - NEW.start_offset)
            IS DISTINCT FROM NEW.quote THEN
        RAISE EXCEPTION 'a source_span quote must be exactly the segment text at its offsets'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER source_span_check_quote
    BEFORE INSERT ON source_span
    FOR EACH ROW EXECUTE FUNCTION source_span_check_quote();

-- --- evidence is in the parse the run read, and about the fact's own subject ---------------------------
CREATE FUNCTION evidence_link_check_scope() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    span_parse_run uuid;
    span_version   uuid;
    span_subject   uuid;
    fact_subject   uuid;
    run_parent     uuid;
BEGIN
    SELECT g.parse_run_id, g.document_version_id, d.subject_id
      INTO span_parse_run, span_version, span_subject
      FROM source_span AS s
      JOIN segment AS g ON g.id = s.segment_id
      JOIN document_version AS v ON v.id = g.document_version_id
      JOIN document AS d ON d.id = v.document_id
     WHERE s.id = NEW.source_span_id;
    SELECT subject_id INTO fact_subject FROM fact WHERE id = NEW.fact_id;
    SELECT parent_run_id INTO run_parent FROM processing_run WHERE id = NEW.processing_run_id;

    IF span_parse_run IS DISTINCT FROM run_parent THEN
        RAISE EXCEPTION 'evidence must lie in the parse that the extraction run read'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF span_subject IS NULL OR span_subject IS DISTINCT FROM fact_subject THEN
        RAISE EXCEPTION 'evidence must come from a document of the fact''s own subject'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER evidence_link_check_scope
    BEFORE INSERT ON evidence_link
    FOR EACH ROW EXECUTE FUNCTION evidence_link_check_scope();

-- --- a fact is written whole -----------------------------------------------------------------------------
-- A fact's run must belong to the same subject the fact does (the document the run read is assigned to it).
CREATE FUNCTION fact_check_subject() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    run_subject uuid;
BEGIN
    SELECT d.subject_id INTO run_subject
      FROM processing_run AS r
      JOIN document_version AS v ON v.id = r.document_version_id
      JOIN document AS d ON d.id = v.document_id
     WHERE r.id = NEW.processing_run_id;
    IF run_subject IS NULL OR run_subject IS DISTINCT FROM NEW.subject_id THEN
        RAISE EXCEPTION 'a fact must belong to the subject of the document its run read'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER fact_check_subject
    BEFORE INSERT ON fact
    FOR EACH ROW EXECUTE FUNCTION fact_check_subject();

-- Checked at commit: an ai_extracted fact has revision 1, its typed content, and evidence.
CREATE FUNCTION fact_check_complete() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM fact_revision WHERE fact_id = NEW.id AND revision_number = 1) THEN
        RAISE EXCEPTION 'a fact must have a revision 1'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.fact_type = 'condition' AND NOT EXISTS (
        SELECT 1 FROM fact_condition WHERE fact_id = NEW.id AND revision_number = 1
    ) THEN
        RAISE EXCEPTION 'a condition fact must have its condition content'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.origin = 'ai_extracted' AND NOT EXISTS (
        SELECT 1 FROM evidence_link WHERE fact_id = NEW.id
    ) THEN
        RAISE EXCEPTION 'an ai_extracted fact must have evidence'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER fact_check_complete
    AFTER INSERT ON fact
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION fact_check_complete();

-- --- nothing is edited or deleted (M6 relaxes this for the verification state, by migration) -------------
CREATE TRIGGER fact_immutable
    BEFORE UPDATE OR DELETE ON fact
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
CREATE TRIGGER fact_revision_immutable
    BEFORE UPDATE OR DELETE ON fact_revision
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
CREATE TRIGGER fact_condition_immutable
    BEFORE UPDATE OR DELETE ON fact_condition
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
CREATE TRIGGER source_span_immutable
    BEFORE UPDATE OR DELETE ON source_span
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
CREATE TRIGGER evidence_link_immutable
    BEFORE UPDATE OR DELETE ON evidence_link
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
