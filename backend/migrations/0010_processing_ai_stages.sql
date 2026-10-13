-- depends: 0009_evaluation
-- Owning module: processing (ADR-0013 and its amendment; docs/DATA-MODEL.md section 3.14; ADR-0014).
--
-- Makes room for the first stage that calls a model (`extract`):
--   * the stage itself, and the closed set of error codes a model-backed stage can fail with;
--   * what a run was asked to work on and with: `parent_run_id` (the parse whose segments are its input)
--     and the prompt version, provider, and model it will use. One run uses one prompt version and one
--     configured model (DATA-MODEL 3.15), so a different model or prompt is a different run;
--   * `heartbeat_at`: a stage that makes slow calls says it is alive between them, so the lease measures
--     silence rather than total time (the amendment to ADR-0013);
--   * the run-level validation summary: how many proposals were accepted, how many of those matched a fact
--     that already existed (corroborated), and how many were rejected. Counts, never text.
--
-- Rules enforced here rather than only in application code:
--   * an `extract` run names its input parse (a `parse` run of the same version) and its prompt version,
--     provider, and model; a `parse` run names none of them;
--   * the summary is complete or absent, only a succeeded run has one, and corroborated is part of accepted;
--   * a heartbeat is never earlier than the start and never goes backwards;
--   * the same work is never queued or stored twice: the "one live run" rule now also distinguishes the
--     parse used and the model, so asking again with the same configuration returns the existing run.
--
-- Migrations 0006 to 0009 are untouched; the constraints replaced below were created by 0006.
ALTER TABLE processing_run DROP CONSTRAINT processing_run_stage_check;
ALTER TABLE processing_run
    ADD CONSTRAINT processing_run_stage_check CHECK (stage IN ('parse', 'extract'));

ALTER TABLE processing_run DROP CONSTRAINT processing_run_error_code_check;
ALTER TABLE processing_run
    ADD CONSTRAINT processing_run_error_code_check CHECK (error_code IN (
        'source_unavailable', 'limit_exceeded', 'component_unavailable', 'worker_lost',
        'internal_error', 'provider_unavailable', 'no_recorded_response', 'model_refused',
        'model_output_invalid'
    ));

ALTER TABLE processing_run
    ADD COLUMN parent_run_id          uuid,
    -- Generated, so that the foreign key below can demand a parent that is a parse.
    ADD COLUMN parent_stage           text GENERATED ALWAYS AS
        (CASE WHEN parent_run_id IS NULL THEN NULL ELSE 'parse' END) STORED,
    ADD COLUMN prompt_version_id      uuid REFERENCES prompt_version (id),
    ADD COLUMN provider               text CHECK (provider ~ '^[a-z][a-z0-9_.-]{0,49}$'),
    ADD COLUMN model                  text CHECK (model ~ '^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,99}$'),
    ADD COLUMN heartbeat_at           timestamptz,
    ADD COLUMN proposals_accepted     integer CHECK (proposals_accepted >= 0),
    ADD COLUMN proposals_corroborated integer CHECK (proposals_corroborated >= 0),
    ADD COLUMN proposals_rejected     integer CHECK (proposals_rejected >= 0);

ALTER TABLE processing_run
    -- Lets a fact name the run that created it together with the stage it must be.
    ADD CONSTRAINT processing_run_id_stage_unique UNIQUE (id, stage),
    -- Lets an invocation name its run together with the prompt version the run uses.
    ADD CONSTRAINT processing_run_id_prompt_unique UNIQUE (id, prompt_version_id),
    ADD CONSTRAINT processing_run_parent_fk
        FOREIGN KEY (parent_run_id, document_version_id)
        REFERENCES processing_run (id, document_version_id),
    ADD CONSTRAINT processing_run_parent_is_a_parse_fk
        FOREIGN KEY (parent_run_id, parent_stage) REFERENCES processing_run (id, stage),
    ADD CONSTRAINT processing_run_parent_matches_stage
        CHECK ((stage = 'extract') = (parent_run_id IS NOT NULL)),
    ADD CONSTRAINT processing_run_model_identity_matches_stage CHECK (
        (stage = 'extract') = (prompt_version_id IS NOT NULL AND provider IS NOT NULL AND model IS NOT NULL)
        AND ((prompt_version_id IS NULL) = (provider IS NULL))
        AND ((provider IS NULL) = (model IS NULL))
    ),
    ADD CONSTRAINT processing_run_heartbeat_after_start
        CHECK (heartbeat_at IS NULL OR (started_at IS NOT NULL AND heartbeat_at >= started_at)),
    ADD CONSTRAINT processing_run_summary_is_complete CHECK (
        (proposals_accepted IS NULL) = (proposals_corroborated IS NULL)
        AND (proposals_accepted IS NULL) = (proposals_rejected IS NULL)
    ),
    ADD CONSTRAINT processing_run_summary_only_when_succeeded
        CHECK (proposals_accepted IS NULL OR status = 'succeeded'),
    ADD CONSTRAINT processing_run_corroborated_within_accepted
        CHECK (proposals_corroborated IS NULL OR proposals_corroborated <= proposals_accepted);

DROP INDEX processing_run_one_live_per_component;
-- NULLS NOT DISTINCT: a parse run has no parent, provider, or model, and two of those are still the same work.
CREATE UNIQUE INDEX processing_run_one_live_per_component
    ON processing_run (
        stage, document_version_id, component_name, component_version, parent_run_id, provider, model
    ) NULLS NOT DISTINCT
    WHERE status IN ('queued', 'running', 'succeeded');

-- The same guard as before, with the new identity columns protected and the heartbeat allowed to move.
CREATE OR REPLACE FUNCTION processing_run_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'processing_run rows are never deleted'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
        OR NEW.stage IS DISTINCT FROM OLD.stage
        OR NEW.document_version_id IS DISTINCT FROM OLD.document_version_id
        OR NEW.attempt IS DISTINCT FROM OLD.attempt
        OR NEW.retry_of_run_id IS DISTINCT FROM OLD.retry_of_run_id
        OR NEW.component_name IS DISTINCT FROM OLD.component_name
        OR NEW.component_version IS DISTINCT FROM OLD.component_version
        OR NEW.queued_at IS DISTINCT FROM OLD.queued_at
        OR NEW.parent_run_id IS DISTINCT FROM OLD.parent_run_id
        OR NEW.prompt_version_id IS DISTINCT FROM OLD.prompt_version_id
        OR NEW.provider IS DISTINCT FROM OLD.provider
        OR NEW.model IS DISTINCT FROM OLD.model THEN
        RAISE EXCEPTION 'processing_run identity columns are immutable'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF OLD.status IN ('succeeded', 'failed') THEN
        RAISE EXCEPTION 'a finished processing_run is immutable'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NOT (
        (OLD.status = 'queued' AND NEW.status IN ('queued', 'running'))
        OR (OLD.status = 'running' AND NEW.status IN ('running', 'succeeded', 'failed'))
    ) THEN
        RAISE EXCEPTION 'processing_run cannot move from % to %', OLD.status, NEW.status
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF OLD.heartbeat_at IS NOT NULL
        AND (NEW.heartbeat_at IS NULL OR NEW.heartbeat_at < OLD.heartbeat_at) THEN
        RAISE EXCEPTION 'a processing_run heartbeat never goes backwards'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;
