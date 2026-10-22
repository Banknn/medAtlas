-- depends: 0016_terminology
-- Owning module: fact (docs/DATA-MODEL.md sections 3.6 to 3.9; ADR-0017; ADR-0021).
--
-- fact_procedure  the type-specific content of a `procedure` fact at one revision: the procedure as the document
--                 words it. Whether it was done or is planned is the revision's `modality`, not a column here.
-- fact_event      the type-specific content of an `event` fact at one revision: the event (an admission, a
--                 discharge, a visit, ...) as the document words it. No kind is stored: a category chosen by a
--                 model would be an interpretation, and nothing in M8 reads one.
--
-- Both kinds carry a time like an observation or a medication statement does (`fact_temporal`, migration 0014):
-- a procedure or an event is read for the time the document gives it, and a document that gives none has a
-- `not_stated` row. A condition still has no time.
--
-- Rules enforced here rather than only in application code:
--   * a fact of either new kind has its typed content and its temporal row, checked when the transaction commits
--     (the function of migration 0014 is replaced, not edited);
--   * a corrected revision of either kind has its typed content (the function of migration 0015 is replaced);
--   * a temporal row may belong to the four kinds that are read for a time and to no condition;
--   * the two new tables are never updated or deleted.
--
-- Migrations 0012 to 0016 are not edited. No existing row is rewritten: a fact that exists now keeps its kind,
-- revisions, content, time, evidence, and decisions exactly.

-- --- the two new fact types -------------------------------------------------------------------------------
ALTER TABLE fact DROP CONSTRAINT fact_fact_type_check;
ALTER TABLE fact
    ADD CONSTRAINT fact_fact_type_check
    CHECK (fact_type IN ('condition', 'observation', 'medication_statement', 'procedure', 'event'));

-- A temporal row may now belong to a procedure or an event. A condition is still refused, by the same check.
ALTER TABLE fact_temporal DROP CONSTRAINT fact_temporal_fact_type_check;
ALTER TABLE fact_temporal
    ADD CONSTRAINT fact_temporal_fact_type_check
    CHECK (fact_type IN ('observation', 'medication_statement', 'procedure', 'event'));

-- --- procedure ---------------------------------------------------------------------------------------------
CREATE TABLE fact_procedure (
    fact_id         uuid NOT NULL,
    revision_number integer NOT NULL,
    fact_type       text NOT NULL DEFAULT 'procedure' CHECK (fact_type = 'procedure'),
    -- The procedure as the source words it, never replaced by a normalised form (AGENTS.md section 7).
    procedure_text  text NOT NULL CHECK (length(btrim(procedure_text)) BETWEEN 1 AND 500),
    PRIMARY KEY (fact_id, revision_number),
    CONSTRAINT fact_procedure_revision_fk FOREIGN KEY (fact_id, revision_number, fact_type)
        REFERENCES fact_revision (fact_id, revision_number, fact_type)
);

-- --- event -------------------------------------------------------------------------------------------------
CREATE TABLE fact_event (
    fact_id         uuid NOT NULL,
    revision_number integer NOT NULL,
    fact_type       text NOT NULL DEFAULT 'event' CHECK (fact_type = 'event'),
    -- The event as the source words it, never replaced by a normalised form (AGENTS.md section 7).
    event_text      text NOT NULL CHECK (length(btrim(event_text)) BETWEEN 1 AND 500),
    PRIMARY KEY (fact_id, revision_number),
    CONSTRAINT fact_event_revision_fk FOREIGN KEY (fact_id, revision_number, fact_type)
        REFERENCES fact_revision (fact_id, revision_number, fact_type)
);

-- --- a fact is written whole -------------------------------------------------------------------------------
-- Replaces the function of migration 0014 (the deferred trigger that calls it is unchanged): every fact has
-- revision 1, the typed content of its type, and, for every type but a condition, its time. An ai_extracted
-- fact needs at least one `supports` link; a `context` link is not support.
CREATE OR REPLACE FUNCTION fact_check_complete() RETURNS trigger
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
    IF NEW.fact_type = 'observation' AND NOT EXISTS (
        SELECT 1 FROM fact_observation WHERE fact_id = NEW.id AND revision_number = 1
    ) THEN
        RAISE EXCEPTION 'an observation fact must have its observation content'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.fact_type = 'medication_statement' AND NOT EXISTS (
        SELECT 1 FROM fact_medication_statement WHERE fact_id = NEW.id AND revision_number = 1
    ) THEN
        RAISE EXCEPTION 'a medication statement fact must have its medication content'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.fact_type = 'procedure' AND NOT EXISTS (
        SELECT 1 FROM fact_procedure WHERE fact_id = NEW.id AND revision_number = 1
    ) THEN
        RAISE EXCEPTION 'a procedure fact must have its procedure content'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.fact_type = 'event' AND NOT EXISTS (
        SELECT 1 FROM fact_event WHERE fact_id = NEW.id AND revision_number = 1
    ) THEN
        RAISE EXCEPTION 'an event fact must have its event content'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.fact_type IN ('observation', 'medication_statement', 'procedure', 'event') AND NOT EXISTS (
        SELECT 1 FROM fact_temporal WHERE fact_id = NEW.id AND revision_number = 1
    ) THEN
        RAISE EXCEPTION 'an observation, medication statement, procedure, or event must have its temporal context'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.origin = 'ai_extracted' AND NOT EXISTS (
        SELECT 1 FROM evidence_link WHERE fact_id = NEW.id AND role = 'supports'
    ) THEN
        RAISE EXCEPTION 'an ai_extracted fact must have evidence'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NULL;
END;
$$;

-- --- a corrected revision has the content of its kind -------------------------------------------------------
-- Replaces the function of migration 0015 (the deferred trigger that calls it is unchanged).
CREATE OR REPLACE FUNCTION fact_revision_check_correction() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    has_content boolean;
BEGIN
    has_content := CASE NEW.fact_type
        WHEN 'condition' THEN EXISTS (
            SELECT 1 FROM fact_condition
             WHERE fact_id = NEW.fact_id AND revision_number = NEW.revision_number)
        WHEN 'observation' THEN EXISTS (
            SELECT 1 FROM fact_observation
             WHERE fact_id = NEW.fact_id AND revision_number = NEW.revision_number)
        WHEN 'medication_statement' THEN EXISTS (
            SELECT 1 FROM fact_medication_statement
             WHERE fact_id = NEW.fact_id AND revision_number = NEW.revision_number)
        WHEN 'procedure' THEN EXISTS (
            SELECT 1 FROM fact_procedure
             WHERE fact_id = NEW.fact_id AND revision_number = NEW.revision_number)
        WHEN 'event' THEN EXISTS (
            SELECT 1 FROM fact_event
             WHERE fact_id = NEW.fact_id AND revision_number = NEW.revision_number)
        ELSE false
    END;
    IF NOT has_content THEN
        RAISE EXCEPTION 'a corrected revision must have its content'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM verification_decision
         WHERE fact_id = NEW.fact_id AND revision_number = NEW.revision_number
           AND decision = 'correct' AND reviewer_id = NEW.created_by_user_id
    ) THEN
        RAISE EXCEPTION 'a corrected revision must be the result of a correct decision'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NULL;
END;
$$;

-- --- nothing is edited or deleted -------------------------------------------------------------------------
CREATE TRIGGER fact_procedure_immutable
    BEFORE UPDATE OR DELETE ON fact_procedure
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
CREATE TRIGGER fact_event_immutable
    BEFORE UPDATE OR DELETE ON fact_event
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
