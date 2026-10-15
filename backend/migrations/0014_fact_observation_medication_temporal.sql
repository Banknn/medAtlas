-- depends: 0013_document_date
-- Owning module: fact (docs/DATA-MODEL.md sections 3.6 to 3.9; ADR-0015 and its amendment of 2026-10-14; ADR-0017).
--
-- fact_observation           the type-specific content of an `observation` fact at one revision: what was
--                            measured, the value, unit, reference range, and flag, all as the document states them.
-- fact_medication_statement  the type-specific content of a `medication_statement` fact at one revision: the
--                            substance, dose, route, frequency, and status, as stated. A statement in a
--                            document, never an order.
-- fact_temporal              when an observation or a medication statement is said to be true or to have
--                            happened, per revision: how the time was obtained, the original phrase and its
--                            own evidence, the resolved bounds and precision, the anchor used, and the
--                            resolver that produced them. Conditions have none (M5b adds no time to them).
--
-- Rules enforced here rather than only in application code:
--   * a fact's typed content and (for the two new types) its temporal row exist, checked when the transaction
--     commits, so a fact is written whole; a condition can have no temporal row (the composite key carries the type);
--   * a numeric value is exactly the parse of the stated value text, and only a plain decimal has one;
--   * a medication status is stored together with the words that state it, or not at all;
--   * a time of each basis has the shape that basis requires: `not_stated` has nothing, `unresolved` has its
--     phrase and no dates, the two resolved bases have bounds, a precision, and (when relative) the anchor;
--   * bounds are period edges that agree with their precision, and start is not after end;
--   * the phrase's evidence is a `context` link of the same fact, found by the run that created the revision,
--     and a `context` link exists only as a temporal phrase's evidence;
--   * nothing here is ever updated or deleted.
--
-- Migration 0012 is not edited. The shipped condition rows are untouched: no existing row is rewritten.

-- --- the two new fact types, and the evidence role used for a time ---------------------------------------
ALTER TABLE fact DROP CONSTRAINT fact_fact_type_check;
ALTER TABLE fact
    ADD CONSTRAINT fact_fact_type_check
    CHECK (fact_type IN ('condition', 'observation', 'medication_statement'));

ALTER TABLE evidence_link DROP CONSTRAINT evidence_link_role_check;
ALTER TABLE evidence_link
    ADD CONSTRAINT evidence_link_role_check CHECK (role IN ('supports', 'context'));

-- One span can both support a fact and be its time, so the role is part of what is unique.
ALTER TABLE evidence_link DROP CONSTRAINT evidence_link_unique;
ALTER TABLE evidence_link
    ADD CONSTRAINT evidence_link_unique
    UNIQUE (fact_id, source_span_id, processing_run_id, role);

-- Lets a temporal row name its phrase's evidence together with the fact and the role it must have.
ALTER TABLE evidence_link
    ADD CONSTRAINT evidence_link_id_fact_role_unique UNIQUE (id, fact_id, role);

-- --- observation -------------------------------------------------------------------------------------
CREATE TABLE fact_observation (
    fact_id         uuid NOT NULL,
    revision_number integer NOT NULL,
    fact_type       text NOT NULL DEFAULT 'observation' CHECK (fact_type = 'observation'),
    -- All of these are the document's own words, never replaced by a normalised form (AGENTS.md section 7).
    name            text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 200),
    value_text      text NOT NULL CHECK (length(btrim(value_text)) BETWEEN 1 AND 100),
    -- Exactly the parse of value_text when that is a plain decimal; null otherwise (checked below).
    value_numeric   numeric,
    unit            text CHECK (length(btrim(unit)) BETWEEN 1 AND 50),
    reference_range text CHECK (length(btrim(reference_range)) BETWEEN 1 AND 100),
    flag            text CHECK (length(btrim(flag)) BETWEEN 1 AND 50),
    PRIMARY KEY (fact_id, revision_number),
    CONSTRAINT fact_observation_revision_fk FOREIGN KEY (fact_id, revision_number, fact_type)
        REFERENCES fact_revision (fact_id, revision_number, fact_type),
    -- A plain decimal has exactly one numeric (never null: a CHECK passes on null), anything else has none.
    CONSTRAINT fact_observation_numeric_is_the_parse CHECK (
        CASE
            WHEN value_text ~ '^[+-]?[0-9]+([.][0-9]+)?$'
                THEN value_numeric IS NOT NULL AND value_numeric = value_text::numeric
            ELSE value_numeric IS NULL
        END
    )
);

-- --- medication statement ----------------------------------------------------------------------------
CREATE TABLE fact_medication_statement (
    fact_id         uuid NOT NULL,
    revision_number integer NOT NULL,
    fact_type       text NOT NULL DEFAULT 'medication_statement'
        CHECK (fact_type = 'medication_statement'),
    substance       text NOT NULL CHECK (length(btrim(substance)) BETWEEN 1 AND 200),
    dose            text CHECK (length(btrim(dose)) BETWEEN 1 AND 100),
    route           text CHECK (length(btrim(route)) BETWEEN 1 AND 50),
    frequency       text CHECK (length(btrim(frequency)) BETWEEN 1 AND 100),
    -- What the document says about the use of the medicine, and the words that say it. A status without
    -- those words is never stored: an unstated status is null, not inferred (ADR-0017).
    status          text CHECK (status IN ('taking', 'stopped', 'planned')),
    status_text     text CHECK (length(btrim(status_text)) BETWEEN 1 AND 100),
    PRIMARY KEY (fact_id, revision_number),
    CONSTRAINT fact_medication_statement_revision_fk
        FOREIGN KEY (fact_id, revision_number, fact_type)
        REFERENCES fact_revision (fact_id, revision_number, fact_type),
    CONSTRAINT fact_medication_status_has_its_words CHECK ((status IS NULL) = (status_text IS NULL))
);

-- --- temporal context --------------------------------------------------------------------------------
CREATE TABLE fact_temporal (
    fact_id             uuid NOT NULL,
    revision_number     integer NOT NULL,
    fact_type           text NOT NULL CHECK (fact_type IN ('observation', 'medication_statement')),
    -- How the time was obtained. `not_stated`: the document gives none. `unresolved`: it states one that code
    -- cannot place (no anchor, an anchor too coarse, an ambiguous or unsupported form, another event as the
    -- reference). A fact that was never assessed for time has no row at all.
    basis               text NOT NULL
        CHECK (basis IN ('stated_date', 'relative_to_document_date', 'unresolved', 'not_stated')),
    -- The words the document uses for the time, and where they are (a `context` evidence link).
    phrase              text CHECK (length(btrim(phrase)) BETWEEN 1 AND 200),
    phrase_evidence_id  uuid,
    -- Constant, so that the foreign key below demands a link with role `context`.
    evidence_role       text GENERATED ALWAYS AS ('context') STORED,
    temporal_certainty  text NOT NULL CHECK (temporal_certainty IN ('stated', 'hedged', 'unknown')),
    -- Inclusive period edges, either may be absent (`since 2019` has no end), and how fine they are.
    start_date          date,
    end_date            date,
    precision           text CHECK (precision IN ('year', 'month', 'day')),
    -- The recorded document date a relative phrase was resolved against, and its precision.
    anchor_date         date,
    anchor_precision    text CHECK (anchor_precision IN ('year', 'month', 'day')),
    resolver_version    text NOT NULL CHECK (resolver_version ~ '^[A-Za-z0-9._-]{1,20}$'),
    PRIMARY KEY (fact_id, revision_number),
    CONSTRAINT fact_temporal_revision_fk FOREIGN KEY (fact_id, revision_number, fact_type)
        REFERENCES fact_revision (fact_id, revision_number, fact_type),
    CONSTRAINT fact_temporal_evidence_fk FOREIGN KEY (phrase_evidence_id, fact_id, evidence_role)
        REFERENCES evidence_link (id, fact_id, role),
    -- One link is the evidence of one temporal row.
    CONSTRAINT fact_temporal_evidence_unique UNIQUE (phrase_evidence_id),
    CONSTRAINT fact_temporal_basis_shape CHECK (
        (basis = 'not_stated'
            AND phrase IS NULL AND phrase_evidence_id IS NULL
            AND start_date IS NULL AND end_date IS NULL AND precision IS NULL
            AND anchor_date IS NULL AND anchor_precision IS NULL
            AND temporal_certainty = 'unknown')
        OR (basis = 'unresolved'
            AND phrase IS NOT NULL AND phrase_evidence_id IS NOT NULL
            AND start_date IS NULL AND end_date IS NULL AND precision IS NULL
            AND anchor_date IS NULL AND anchor_precision IS NULL)
        OR (basis = 'stated_date'
            AND phrase IS NOT NULL AND phrase_evidence_id IS NOT NULL
            AND (start_date IS NOT NULL OR end_date IS NOT NULL) AND precision IS NOT NULL
            AND anchor_date IS NULL AND anchor_precision IS NULL)
        OR (basis = 'relative_to_document_date'
            AND phrase IS NOT NULL AND phrase_evidence_id IS NOT NULL
            AND (start_date IS NOT NULL OR end_date IS NOT NULL) AND precision IS NOT NULL
            AND anchor_date IS NOT NULL AND anchor_precision IS NOT NULL)
    ),
    CONSTRAINT fact_temporal_start_not_after_end
        CHECK (start_date IS NULL OR end_date IS NULL OR start_date <= end_date),
    -- Period edges: a year starts on January 1st and ends on December 31st, a month on its first and last
    -- day. A day-precision edge is any day. (`end_date + 1` is the first day of a month exactly when
    -- `end_date` is the last day of the previous one.)
    CONSTRAINT fact_temporal_start_is_a_period_start CHECK (
        start_date IS NULL OR precision = 'day'
        OR (precision = 'month' AND extract(day FROM start_date) = 1)
        OR (precision = 'year' AND extract(day FROM start_date) = 1
            AND extract(month FROM start_date) = 1)
    ),
    CONSTRAINT fact_temporal_end_is_a_period_end CHECK (
        end_date IS NULL OR precision = 'day'
        OR (precision = 'month' AND extract(day FROM end_date + 1) = 1)
        OR (precision = 'year' AND extract(month FROM end_date) = 12
            AND extract(day FROM end_date) = 31)
    ),
    CONSTRAINT fact_temporal_anchor_has_precision
        CHECK ((anchor_date IS NULL) = (anchor_precision IS NULL)),
    CONSTRAINT fact_temporal_anchor_is_a_period_start CHECK (
        anchor_precision IS NULL OR anchor_precision = 'day'
        OR (anchor_precision = 'month' AND extract(day FROM anchor_date) = 1)
        OR (anchor_precision = 'year' AND extract(day FROM anchor_date) = 1
            AND extract(month FROM anchor_date) = 1)
    )
);

-- --- the phrase's evidence comes from the run that created the revision --------------------------------
CREATE FUNCTION fact_temporal_check_evidence() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    link_run     uuid;
    revision_run uuid;
BEGIN
    IF NEW.phrase_evidence_id IS NULL THEN
        RETURN NEW;
    END IF;
    SELECT processing_run_id INTO link_run FROM evidence_link WHERE id = NEW.phrase_evidence_id;
    SELECT created_by_run_id INTO revision_run
      FROM fact_revision WHERE fact_id = NEW.fact_id AND revision_number = NEW.revision_number;
    IF link_run IS DISTINCT FROM revision_run THEN
        RAISE EXCEPTION 'the evidence of a time must be found by the run that created the revision'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER fact_temporal_check_evidence
    BEFORE INSERT ON fact_temporal
    FOR EACH ROW EXECUTE FUNCTION fact_temporal_check_evidence();

-- A `context` link exists only as a temporal phrase's evidence (checked at commit, because the link is
-- written before the row that names it).
CREATE FUNCTION evidence_link_check_context_is_used() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.role = 'context' AND NOT EXISTS (
        SELECT 1 FROM fact_temporal WHERE phrase_evidence_id = NEW.id
    ) THEN
        RAISE EXCEPTION 'a context link must be the evidence of a temporal phrase'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER evidence_link_check_context_is_used
    AFTER INSERT ON evidence_link
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION evidence_link_check_context_is_used();

-- --- a fact is written whole -------------------------------------------------------------------------------
-- Replaces the function of migration 0012 (the deferred trigger that calls it is unchanged): every fact has
-- revision 1, the typed content of its type, and, for an observation or a medication statement, its time. An
-- ai_extracted fact needs at least one `supports` link; a `context` link is not support.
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
    IF NEW.fact_type IN ('observation', 'medication_statement') AND NOT EXISTS (
        SELECT 1 FROM fact_temporal WHERE fact_id = NEW.id AND revision_number = 1
    ) THEN
        RAISE EXCEPTION 'an observation or medication statement must have its temporal context'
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

-- --- nothing is edited or deleted -------------------------------------------------------------------------
CREATE TRIGGER fact_observation_immutable
    BEFORE UPDATE OR DELETE ON fact_observation
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
CREATE TRIGGER fact_medication_statement_immutable
    BEFORE UPDATE OR DELETE ON fact_medication_statement
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
CREATE TRIGGER fact_temporal_immutable
    BEFORE UPDATE OR DELETE ON fact_temporal
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
