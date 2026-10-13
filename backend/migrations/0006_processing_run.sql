-- depends: 0005_document
-- Owning module: processing (docs/DATA-MODEL.md section 3.14; ADR-0004, ADR-0013).
--
-- processing_run   one execution (one attempt) of one pipeline stage. A queued row is the job that
--                  the worker claims; the same row is the audit record of how data was produced.
--
-- Rules enforced here rather than only in application code:
--   * the timestamps and the error code agree with the status (a queued run has not started, a
--     failed run says why, a finished run has finished);
--   * attempt 1 has no predecessor and every later attempt points at the failed attempt before it,
--     for the same document version;
--   * at most one queued, running, or succeeded run exists for the same stage, version, and
--     component version, so the same parse is never queued or stored twice. Failed runs are history;
--   * a run only moves queued -> running -> succeeded or failed; a finished run never changes and no
--     run is ever deleted.
--
-- The error code is the whole sanitized error: a closed set, so no document text can be stored in it.
CREATE TABLE processing_run (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    stage               text NOT NULL CHECK (stage IN ('parse')),
    document_version_id uuid NOT NULL REFERENCES document_version (id),
    status              text NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
    attempt             integer NOT NULL CHECK (attempt >= 1),
    retry_of_run_id     uuid,
    component_name      text NOT NULL CHECK (component_name ~ '^[a-z][a-z0-9_]{0,49}$'),
    component_version   text NOT NULL CHECK (component_version ~ '^[0-9A-Za-z._-]{1,32}$'),
    queued_at           timestamptz NOT NULL DEFAULT now(),
    started_at          timestamptz,
    finished_at         timestamptz,
    error_code          text CHECK (error_code IN (
        'source_unavailable', 'limit_exceeded', 'component_unavailable', 'worker_lost',
        'internal_error'
    )),
    -- Lets segment and retry rows name a run and its version together (composite foreign keys).
    CONSTRAINT processing_run_id_version_unique UNIQUE (id, document_version_id),
    CONSTRAINT processing_run_retry_of_fk
        FOREIGN KEY (retry_of_run_id, document_version_id)
        REFERENCES processing_run (id, document_version_id),
    CONSTRAINT processing_run_retry_matches_attempt
        CHECK ((attempt = 1) = (retry_of_run_id IS NULL)),
    CONSTRAINT processing_run_timestamps_match_status CHECK (
        (status = 'queued' AND started_at IS NULL AND finished_at IS NULL)
        OR (status = 'running' AND started_at IS NOT NULL AND finished_at IS NULL)
        OR (status IN ('succeeded', 'failed') AND started_at IS NOT NULL AND finished_at IS NOT NULL)
    ),
    CONSTRAINT processing_run_times_in_order
        CHECK (started_at >= queued_at AND finished_at >= started_at),
    CONSTRAINT processing_run_error_matches_status
        CHECK ((status = 'failed') = (error_code IS NOT NULL))
);

-- The worker claims the oldest queued run; only queued rows are in this index.
CREATE INDEX processing_run_queue_idx ON processing_run (queued_at, id) WHERE status = 'queued';

-- A version's runs, newest first (parse history, and paging).
CREATE INDEX processing_run_version_idx ON processing_run (document_version_id, queued_at DESC, id DESC);

CREATE UNIQUE INDEX processing_run_one_live_per_component
    ON processing_run (stage, document_version_id, component_name, component_version)
    WHERE status IN ('queued', 'running', 'succeeded');

CREATE FUNCTION processing_run_guard() RETURNS trigger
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
        OR NEW.queued_at IS DISTINCT FROM OLD.queued_at THEN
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
    RETURN NEW;
END;
$$;

CREATE TRIGGER processing_run_guard
    BEFORE UPDATE OR DELETE ON processing_run
    FOR EACH ROW EXECUTE FUNCTION processing_run_guard();
