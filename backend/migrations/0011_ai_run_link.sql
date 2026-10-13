-- depends: 0010_processing_ai_stages
-- Owning module: ai (docs/DATA-MODEL.md section 3.15; ADR-0014 and the ROADMAP clarification of 2026-10-13).
--
-- Links a model call to the run that made it, and lets the module that owns a domain say what was wrong
-- with the proposals in a reply that was valid in form:
--   * ai_invocation.processing_run_id: "which extraction method" for a call (AI-ARCHITECTURE section 13).
--     It is empty for a call made outside a run (the evaluation smoke task). A call that names a run must
--     use the run's prompt version (a composite foreign key) and the run's provider (a trigger): one run
--     uses one prompt version and one provider (DATA-MODEL 3.15);
--   * the outcome `domain_invalid`: the reply was valid JSON that matched the output schema, but at least one
--     proposal in it failed the owning module's own checks (evidence, domain). The other proposals of the
--     reply are still used; the rejected ones are listed, by index, in ai_invocation_rejection;
--   * ai_invocation_rejection: which proposal (by its position in the reply), which layer rejected it, and
--     a reason code. Never the proposal itself: its text stays in the payload only.
--
-- Rules enforced here rather than only in application code:
--   * rejection rows exist only for a `domain_invalid` call, and a `domain_invalid` call has at least one
--     (checked when the transaction commits, so the call and its rejections are written together);
--   * a rejection names one proposal once, a layer from a closed set, and a code, not text;
--   * rejections are never edited or deleted.
--
-- Migrations 0008 and 0009 are untouched; the constraints replaced below were created by 0008.
ALTER TABLE ai_invocation ADD COLUMN processing_run_id uuid REFERENCES processing_run (id);

ALTER TABLE ai_invocation
    ADD CONSTRAINT ai_invocation_run_uses_its_prompt_fk
        FOREIGN KEY (processing_run_id, prompt_version_id)
        REFERENCES processing_run (id, prompt_version_id),
    -- Lets a rejection name its invocation together with the outcome it must have.
    ADD CONSTRAINT ai_invocation_id_outcome_unique UNIQUE (id, outcome);

CREATE INDEX ai_invocation_run_idx ON ai_invocation (processing_run_id, created_at, id)
    WHERE processing_run_id IS NOT NULL;

ALTER TABLE ai_invocation DROP CONSTRAINT ai_invocation_outcome_check;
ALTER TABLE ai_invocation
    ADD CONSTRAINT ai_invocation_outcome_check CHECK (outcome IN (
        'ok', 'unparseable', 'schema_invalid', 'domain_invalid', 'refused', 'output_too_large',
        'provider_error'
    ));

-- A reply that was valid in form has an output, whether or not every proposal in it was accepted.
ALTER TABLE ai_invocation DROP CONSTRAINT ai_invocation_output_present_when_parsed;
ALTER TABLE ai_invocation
    ADD CONSTRAINT ai_invocation_output_present_when_parsed
        CHECK (outcome NOT IN ('ok', 'unparseable', 'schema_invalid', 'domain_invalid')
               OR (output_hash IS NOT NULL AND output_chars IS NOT NULL));

-- A call made for a run uses the provider the run was queued for.
CREATE FUNCTION ai_invocation_matches_run_provider() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.processing_run_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM processing_run
        WHERE id = NEW.processing_run_id AND provider IS NOT DISTINCT FROM NEW.provider
    ) THEN
        RAISE EXCEPTION 'an ai_invocation must use the provider of the run it was made for'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER ai_invocation_matches_run_provider
    BEFORE INSERT ON ai_invocation
    FOR EACH ROW EXECUTE FUNCTION ai_invocation_matches_run_provider();

CREATE TABLE ai_invocation_rejection (
    invocation_id      uuid NOT NULL,
    proposal_index     integer NOT NULL CHECK (proposal_index >= 0),
    layer              text NOT NULL CHECK (layer IN ('evidence', 'domain')),
    reason_code        ai_reason_code NOT NULL,
    -- Always `domain_invalid`; the foreign key below makes that the invocation's outcome.
    invocation_outcome text NOT NULL DEFAULT 'domain_invalid' CHECK (invocation_outcome = 'domain_invalid'),
    PRIMARY KEY (invocation_id, proposal_index),
    CONSTRAINT ai_invocation_rejection_invocation_fk
        FOREIGN KEY (invocation_id, invocation_outcome) REFERENCES ai_invocation (id, outcome)
);

CREATE TRIGGER ai_invocation_rejection_immutable
    BEFORE UPDATE OR DELETE ON ai_invocation_rejection
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();

-- Checked at commit: an invocation recorded as domain_invalid says which proposals were rejected.
CREATE FUNCTION ai_invocation_domain_invalid_has_rejections() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.outcome = 'domain_invalid' AND NOT EXISTS (
        SELECT 1 FROM ai_invocation_rejection WHERE invocation_id = NEW.id
    ) THEN
        RAISE EXCEPTION 'a domain_invalid ai_invocation must list the proposals it rejected'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER ai_invocation_domain_invalid_has_rejections
    AFTER INSERT ON ai_invocation
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION ai_invocation_domain_invalid_has_rejections();
