-- depends: 0015_verification
-- Owning modules: terminology (terminology_system, concept, concept_term, concept_mapping), verification (the
-- decision's new target) and processing (the stage `normalize`). docs/DATA-MODEL.md sections 3.12, 3.13 and 3.14;
-- ADR-0002, ADR-0018 and ADR-0020.
--
-- terminology_system   one loaded version of a coding system. Reference data: loaded from a file by the owner of the
--                      database, immutable afterwards, and never created by a model.
-- concept              one code in a system, in one `domain` (what it names: a condition, an observation, a substance,
--                      or a unit). A mapping may only point at a concept of the domain its field is about.
-- concept_term         the words a concept is matched by: its display text, its code, and the synonyms the file
--                      lists, each with its normalized form. In one system and domain a normalized term names one
--                      concept, so a match is never a choice between two.
-- concept_mapping      a link from one field of one revision of a fact to a concept. The fact's own wording is never
--                      replaced: a mapping adds a meaning beside it. It starts `unverified` and moves only through
--                      `verification_decision` (the machinery of M6, now with a second kind of target).
--
-- Rules enforced here rather than only in application code:
--   * a mapping points at a concept of the right domain for its field, at a revision of a fact of the right type, and
--     at a `normalize` run of the version the fact comes from;
--   * one mapping per field per revision (so asking again is idempotent), and a mapping changes only in its state;
--   * a mapping is `verified` or `rejected` only because its latest decision says so (the same composite foreign key
--     and deferred checks as a fact), and a mapping decision starts from the mapping's state, is the next number, and
--     is never a correction (M7 does not correct a mapping);
--   * a decision has exactly one target, a fact (with the revision it concerns) or a mapping (with none);
--   * loaded terminology never changes or disappears.
--
-- Existing rows are untouched. Fact decisions behave exactly as before.

-- --- the reference data --------------------------------------------------------------------------------------
CREATE TABLE terminology_system (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    code         text NOT NULL CHECK (code ~ '^[a-z][a-z0-9_.-]{0,49}$'),
    version      text NOT NULL CHECK (version ~ '^[0-9A-Za-z._-]{1,32}$'),
    name         text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 200),
    -- `local_sample`: codes invented for MedAtlas, standing for no standard. `external_subset`: a subset of the
    -- codes of a standard maintained by someone else.
    kind         text NOT NULL CHECK (kind IN ('local_sample', 'external_subset')),
    license_note text NOT NULL CHECK (length(btrim(license_note)) BETWEEN 1 AND 1000),
    -- The SHA-256 of the file's canonical content, so loading the same version again is a no-op and loading
    -- different content under the same version is refused.
    content_hash text NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),
    loaded_at    timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT terminology_system_version_unique UNIQUE (code, version)
);

CREATE TABLE concept (
    id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    system_id uuid NOT NULL REFERENCES terminology_system (id),
    code      text NOT NULL CHECK (code ~ '^[!-~]{1,100}$'),
    display   text NOT NULL CHECK (length(btrim(display)) BETWEEN 1 AND 200),
    domain    text NOT NULL CHECK (domain IN ('condition', 'observation', 'substance', 'unit')),
    CONSTRAINT concept_code_unique UNIQUE (system_id, code),
    -- Let a mapping and a term name a concept together with the domain (and system) it must have.
    CONSTRAINT concept_id_domain_unique UNIQUE (id, domain),
    CONSTRAINT concept_id_system_domain_unique UNIQUE (id, system_id, domain)
);

CREATE INDEX concept_lookup_idx ON concept (domain, display, id);

CREATE TABLE concept_term (
    system_id       uuid NOT NULL,
    domain          text NOT NULL,
    normalized_term text NOT NULL CHECK (length(normalized_term) BETWEEN 1 AND 200),
    concept_id      uuid NOT NULL,
    kind            text NOT NULL CHECK (kind IN ('display', 'code', 'synonym')),
    term            text NOT NULL CHECK (length(btrim(term)) BETWEEN 1 AND 200),
    -- In one system and domain a normalized term names one concept.
    PRIMARY KEY (system_id, domain, normalized_term),
    CONSTRAINT concept_term_concept_fk FOREIGN KEY (concept_id, system_id, domain)
        REFERENCES concept (id, system_id, domain)
);

CREATE INDEX concept_term_lookup_idx ON concept_term (domain, normalized_term);
CREATE UNIQUE INDEX concept_term_one_display ON concept_term (concept_id) WHERE kind = 'display';

CREATE TRIGGER terminology_system_immutable
    BEFORE UPDATE OR DELETE ON terminology_system
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
CREATE TRIGGER concept_immutable
    BEFORE UPDATE OR DELETE ON concept
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
CREATE TRIGGER concept_term_immutable
    BEFORE UPDATE OR DELETE ON concept_term
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();

-- --- the stage -----------------------------------------------------------------------------------------------
-- `normalize` reads the facts of a version and asks a model for concept candidates, so it names a prompt version,
-- a provider, and a model exactly as `extract` does (one run uses one prompt and one model, DATA-MODEL 3.15). It
-- reads no parse, so it has no parent run. Its error codes and its validation summary are the ones `extract` has.
ALTER TABLE processing_run DROP CONSTRAINT processing_run_stage_check;
ALTER TABLE processing_run
    ADD CONSTRAINT processing_run_stage_check CHECK (stage IN ('parse', 'extract', 'normalize'));

ALTER TABLE processing_run DROP CONSTRAINT processing_run_model_identity_matches_stage;
ALTER TABLE processing_run
    ADD CONSTRAINT processing_run_model_identity_matches_stage CHECK (
        (stage IN ('extract', 'normalize'))
            = (prompt_version_id IS NOT NULL AND provider IS NOT NULL AND model IS NOT NULL)
        AND ((prompt_version_id IS NULL) = (provider IS NULL))
        AND ((provider IS NULL) = (model IS NULL))
    );

-- --- the mappings --------------------------------------------------------------------------------------------
CREATE TABLE concept_mapping (
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    fact_id              uuid NOT NULL,
    revision_number      integer NOT NULL,
    -- Which wording of the revision this maps: the condition's text, an observation's name or its unit, or a
    -- medication statement's substance.
    field                text NOT NULL CHECK (field IN (
        'condition_text', 'observation_name', 'observation_unit', 'medication_substance'
    )),
    -- Derived from the field, so that the foreign keys below can demand the right kind of fact and concept.
    fact_type            text GENERATED ALWAYS AS (CASE field
        WHEN 'condition_text' THEN 'condition'
        WHEN 'medication_substance' THEN 'medication_statement'
        ELSE 'observation' END) STORED,
    concept_domain       text GENERATED ALWAYS AS (CASE field
        WHEN 'condition_text' THEN 'condition'
        WHEN 'observation_name' THEN 'observation'
        WHEN 'observation_unit' THEN 'unit'
        ELSE 'substance' END) STORED,
    concept_id           uuid NOT NULL,
    -- `exact`: the wording is a concept's display text or its code. `rule`: it is one of the synonyms the file
    -- lists for it.
    -- `ai_suggested`: neither matched, and a model picked a concept from the list it was given.
    method               text NOT NULL CHECK (method IN ('exact', 'rule', 'ai_suggested')),
    processing_run_id    uuid NOT NULL,
    run_stage            text GENERATED ALWAYS AS ('normalize') STORED,
    verification_state   text NOT NULL DEFAULT 'unverified'
        CHECK (verification_state IN ('unverified', 'verified', 'rejected')),
    last_decision_number integer,
    created_at           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT concept_mapping_one_per_field UNIQUE (fact_id, revision_number, field),
    CONSTRAINT concept_mapping_revision_fk FOREIGN KEY (fact_id, revision_number, fact_type)
        REFERENCES fact_revision (fact_id, revision_number, fact_type),
    CONSTRAINT concept_mapping_concept_fk FOREIGN KEY (concept_id, concept_domain)
        REFERENCES concept (id, domain),
    CONSTRAINT concept_mapping_run_fk FOREIGN KEY (processing_run_id, run_stage)
        REFERENCES processing_run (id, stage),
    -- Never decided means unverified; a decided state always has a decision behind it.
    CONSTRAINT concept_mapping_state_has_decision
        CHECK (verification_state = 'unverified' OR last_decision_number IS NOT NULL)
);

CREATE INDEX concept_mapping_state_idx ON concept_mapping (verification_state, created_at, id);
CREATE INDEX concept_mapping_run_idx ON concept_mapping (processing_run_id);

-- A mapping comes from a normalization of the version its fact was extracted from. (A `normalize` run always names
-- the prompt, provider, and model it used, by the constraint above, so a mapping a model suggested always has them.)
CREATE FUNCTION concept_mapping_check_insert() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    fact_version uuid;
    run_version  uuid;
BEGIN
    SELECT r.document_version_id INTO fact_version
      FROM fact AS f JOIN processing_run AS r ON r.id = f.processing_run_id
     WHERE f.id = NEW.fact_id;
    SELECT document_version_id INTO run_version FROM processing_run WHERE id = NEW.processing_run_id;
    IF fact_version IS DISTINCT FROM run_version THEN
        RAISE EXCEPTION 'a mapping must come from a normalization of its fact''s document version'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER concept_mapping_check_insert
    BEFORE INSERT ON concept_mapping
    FOR EACH ROW EXECUTE FUNCTION concept_mapping_check_insert();

-- A mapping may change only in its state and the number of the decision behind it, and is never deleted. The
-- comparison is of whole rows, so a column added later stays protected until a migration says otherwise; the
-- generated columns are left out because PostgreSQL has not computed them yet inside a BEFORE trigger (they follow
-- from columns that are compared).
CREATE FUNCTION concept_mapping_reject_change_except_decision() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'concept_mapping rows are immutable: DELETE is not allowed'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF (to_jsonb(NEW) - 'verification_state' - 'last_decision_number'
            - 'fact_type' - 'concept_domain' - 'run_stage')
        IS DISTINCT FROM
       (to_jsonb(OLD) - 'verification_state' - 'last_decision_number'
            - 'fact_type' - 'concept_domain' - 'run_stage') THEN
        RAISE EXCEPTION 'concept_mapping rows are immutable: only the verification state may change'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER concept_mapping_guard
    BEFORE UPDATE OR DELETE ON concept_mapping
    FOR EACH ROW EXECUTE FUNCTION concept_mapping_reject_change_except_decision();

-- --- decisions about mappings (the target of a decision is now a fact or a mapping) ----------------------------
ALTER TABLE verification_decision
    ALTER COLUMN fact_id DROP NOT NULL,
    ALTER COLUMN revision_number DROP NOT NULL,
    ADD COLUMN concept_mapping_id uuid REFERENCES concept_mapping (id);

ALTER TABLE verification_decision
    -- Exactly one target.
    ADD CONSTRAINT verification_decision_one_target
        CHECK ((fact_id IS NOT NULL) <> (concept_mapping_id IS NOT NULL)),
    -- A decision about a fact concerns one of its revisions; a mapping has none.
    ADD CONSTRAINT verification_decision_revision_for_facts
        CHECK ((fact_id IS NOT NULL) = (revision_number IS NOT NULL)),
    -- A mapping is verified, rejected, or reopened; choosing another concept is not built (ADR-0020).
    ADD CONSTRAINT verification_decision_mapping_not_corrected
        CHECK (concept_mapping_id IS NULL OR decision <> 'correct'),
    ADD CONSTRAINT verification_decision_mapping_number_unique
        UNIQUE (concept_mapping_id, decision_number),
    -- Lets a mapping name its latest decision together with the state that decision produced.
    ADD CONSTRAINT verification_decision_mapping_result_unique
        UNIQUE (concept_mapping_id, decision_number, to_state);

-- The state is exactly what the latest decision produced (skipped while no decision has been made).
ALTER TABLE concept_mapping
    ADD CONSTRAINT concept_mapping_state_is_its_latest_decision
        FOREIGN KEY (id, last_decision_number, verification_state)
        REFERENCES verification_decision (concept_mapping_id, decision_number, to_state);

-- The check made before a decision is stored now covers both kinds of target. The fact branch is the one of
-- migration 0015, word for word.
CREATE OR REPLACE FUNCTION verification_decision_check() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    target_state    text;
    target_last     integer;
    latest_revision integer;
    revision_author uuid;
BEGIN
    IF (NEW.fact_id IS NULL) = (NEW.concept_mapping_id IS NULL) THEN
        RAISE EXCEPTION 'a decision has exactly one target'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.concept_mapping_id IS NOT NULL THEN
        SELECT verification_state, last_decision_number INTO target_state, target_last
          FROM concept_mapping WHERE id = NEW.concept_mapping_id;
    ELSE
        SELECT verification_state, last_decision_number INTO target_state, target_last
          FROM fact WHERE id = NEW.fact_id;
    END IF;
    IF NEW.from_state IS DISTINCT FROM target_state THEN
        RAISE EXCEPTION 'a decision must start from the fact''s current state'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.decision_number IS DISTINCT FROM coalesce(target_last, 0) + 1 THEN
        RAISE EXCEPTION 'decisions are numbered one after another'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.concept_mapping_id IS NOT NULL THEN
        RETURN NEW;
    END IF;
    SELECT max(revision_number) INTO latest_revision FROM fact_revision WHERE fact_id = NEW.fact_id;
    IF NEW.revision_number IS DISTINCT FROM latest_revision THEN
        RAISE EXCEPTION 'a decision concerns the fact''s current revision'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.decision = 'correct' THEN
        SELECT created_by_user_id INTO revision_author
          FROM fact_revision WHERE fact_id = NEW.fact_id AND revision_number = NEW.revision_number;
        IF NEW.revision_number = 1 OR revision_author IS DISTINCT FROM NEW.reviewer_id THEN
            RAISE EXCEPTION 'a correction must be the new revision its reviewer wrote'
                USING ERRCODE = 'integrity_constraint_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

-- Checked at commit: a mapping points at its latest decision, so a decision cannot be recorded without the mapping
-- moving to its result, and the mapping cannot be moved onto an old decision.
CREATE FUNCTION concept_mapping_check_latest_decision() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    target   uuid;
    recorded integer;
    latest   integer;
BEGIN
    IF TG_TABLE_NAME = 'concept_mapping' THEN
        target := NEW.id;
    ELSE
        target := NEW.concept_mapping_id;
    END IF;
    SELECT last_decision_number INTO recorded FROM concept_mapping WHERE id = target;
    SELECT max(decision_number) INTO latest FROM verification_decision WHERE concept_mapping_id = target;
    IF recorded IS DISTINCT FROM latest THEN
        RAISE EXCEPTION 'a mapping must point at its latest decision'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NULL;
END;
$$;

-- The trigger of migration 0015 fired for every decision; a mapping decision has no fact to check.
DROP TRIGGER verification_decision_moves_the_fact ON verification_decision;
CREATE CONSTRAINT TRIGGER verification_decision_moves_the_fact
    AFTER INSERT ON verification_decision
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW WHEN (NEW.fact_id IS NOT NULL)
    EXECUTE FUNCTION fact_check_latest_decision();

CREATE CONSTRAINT TRIGGER verification_decision_moves_the_mapping
    AFTER INSERT ON verification_decision
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW WHEN (NEW.concept_mapping_id IS NOT NULL)
    EXECUTE FUNCTION concept_mapping_check_latest_decision();

CREATE CONSTRAINT TRIGGER concept_mapping_points_at_its_latest_decision
    AFTER UPDATE OF verification_state, last_decision_number ON concept_mapping
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION concept_mapping_check_latest_decision();
