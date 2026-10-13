-- depends: 0008_ai
-- Owning module: evaluation (docs/DATA-MODEL.md section 3.18; docs/EVALUATION.md; ADR-0014).
--
-- eval_dataset  a versioned, synthetic set of cases; a changed set is a new version
-- eval_case     one input in a dataset, identified by a stable key
-- eval_run      one pass over a dataset with one prompt version and one provider
-- eval_result   what happened to one case in one run: the outcome of its final model call
--
-- Rules enforced here rather than only in application code:
--   * a dataset is marked synthetic, and datasets and cases never change;
--   * a run's result belongs to a case of the run's dataset, and its invocation used the run's prompt
--     version;
--   * a result's outcome and attempt count are those of the invocation it points to, so a result can
--     never say something the call record does not;
--   * a run is finished once, and its results are never edited.
--
-- Results hold identifiers, an outcome, and a count, never model or document text.
CREATE TABLE eval_dataset (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name         text NOT NULL CHECK (name ~ '^[a-z][a-z0-9_-]{0,63}$'),
    version      integer NOT NULL CHECK (version >= 1),
    description  text NOT NULL CHECK (length(btrim(description)) BETWEEN 1 AND 500),
    content_hash text NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),
    is_synthetic boolean NOT NULL CHECK (is_synthetic),
    created_at   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT eval_dataset_unique_name_version UNIQUE (name, version)
);

CREATE TRIGGER eval_dataset_immutable
    BEFORE UPDATE OR DELETE ON eval_dataset
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();

CREATE TABLE eval_case (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id uuid NOT NULL REFERENCES eval_dataset (id),
    case_key   text NOT NULL CHECK (case_key ~ '^[a-z0-9][a-z0-9_-]{0,63}$'),
    input_text text NOT NULL CHECK (length(btrim(input_text)) BETWEEN 1 AND 10000),
    CONSTRAINT eval_case_unique_key UNIQUE (dataset_id, case_key),
    -- Lets a result name a case together with the dataset it must belong to.
    CONSTRAINT eval_case_id_dataset_unique UNIQUE (id, dataset_id)
);

CREATE TRIGGER eval_case_immutable
    BEFORE UPDATE OR DELETE ON eval_case
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();

CREATE TABLE eval_run (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id        uuid NOT NULL REFERENCES eval_dataset (id),
    prompt_version_id uuid NOT NULL REFERENCES prompt_version (id),
    provider          text NOT NULL CHECK (provider ~ '^[a-z][a-z0-9_.-]{0,49}$'),
    started_at        timestamptz NOT NULL DEFAULT now(),
    -- Empty while the run is going, and left empty for ever if the process died: an unfinished run
    -- is visibly incomplete.
    finished_at       timestamptz,
    CONSTRAINT eval_run_times_in_order CHECK (finished_at >= started_at),
    CONSTRAINT eval_run_id_dataset_unique UNIQUE (id, dataset_id),
    CONSTRAINT eval_run_id_prompt_unique UNIQUE (id, prompt_version_id)
);

CREATE INDEX eval_run_dataset_idx ON eval_run (dataset_id, started_at DESC, id DESC);

-- A run can be finished, once. Nothing else about it changes, and runs are never deleted.
CREATE FUNCTION eval_run_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'eval_run rows are never deleted'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF (to_jsonb(NEW) - 'finished_at') IS DISTINCT FROM (to_jsonb(OLD) - 'finished_at')
        OR OLD.finished_at IS NOT NULL
        OR NEW.finished_at IS NULL THEN
        RAISE EXCEPTION 'an eval_run can only be finished, once'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER eval_run_guard
    BEFORE UPDATE OR DELETE ON eval_run
    FOR EACH ROW EXECUTE FUNCTION eval_run_guard();

CREATE TABLE eval_result (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    eval_run_id       uuid NOT NULL,
    eval_case_id      uuid NOT NULL,
    -- Repeated from the run and the invocation so that foreign keys can check they agree.
    dataset_id        uuid NOT NULL,
    prompt_version_id uuid NOT NULL,
    ai_invocation_id  uuid NOT NULL,
    outcome           text NOT NULL,
    attempts          integer NOT NULL CHECK (attempts >= 1),
    CONSTRAINT eval_result_unique_case UNIQUE (eval_run_id, eval_case_id),
    CONSTRAINT eval_result_unique_invocation UNIQUE (ai_invocation_id),
    CONSTRAINT eval_result_run_fk
        FOREIGN KEY (eval_run_id, dataset_id) REFERENCES eval_run (id, dataset_id),
    CONSTRAINT eval_result_run_prompt_fk
        FOREIGN KEY (eval_run_id, prompt_version_id) REFERENCES eval_run (id, prompt_version_id),
    CONSTRAINT eval_result_case_fk
        FOREIGN KEY (eval_case_id, dataset_id) REFERENCES eval_case (id, dataset_id),
    CONSTRAINT eval_result_invocation_prompt_fk
        FOREIGN KEY (ai_invocation_id, prompt_version_id)
        REFERENCES ai_invocation (id, prompt_version_id),
    CONSTRAINT eval_result_invocation_outcome_fk
        FOREIGN KEY (ai_invocation_id, outcome, attempts)
        REFERENCES ai_invocation (id, outcome, attempt)
);

CREATE TRIGGER eval_result_immutable
    BEFORE UPDATE OR DELETE ON eval_result
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
