-- depends: 0007_segment
-- Owning module: ai (docs/DATA-MODEL.md section 3.15; ADR-0003 and its amendment; ADR-0014).
--
-- prompt_version         one immutable snapshot of a prompt template and the schema its output must have
-- ai_invocation          one call to a model provider (one attempt), with its outcome; no model text
-- ai_invocation_payload  the sensitive text of a call (raw model output, and the rendered input only
--                        when capture was switched on); purgeable, never a data source
--
-- Rules enforced here rather than only in application code:
--   * a prompt version never changes, and a name has one prompt per version number;
--   * an invocation never changes, except that its payload may be marked purged; a retry names the
--     invocation before it, for the same prompt version, and each invocation is retried at most once;
--   * reason codes are short codes (each one checked on its own), so no model or document text can be
--     stored beside the outcome;
--   * a successful call has no reason codes, a failed one has at least one;
--   * a purged payload holds no text, and a payload that is kept holds some;
--   * payloads are never deleted, only purged.
--
-- Invocations are not linked to a processing_run yet: nothing in M4 runs a pipeline stage. The
-- milestone that makes the first model call from a stage (M5a) adds that link by migration.
CREATE TABLE prompt_version (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name          text NOT NULL CHECK (name ~ '^[a-z][a-z0-9_]{0,49}$'),
    version       integer NOT NULL CHECK (version >= 1),
    content_hash  text NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),
    template      text NOT NULL CHECK (length(template) > 0),
    -- The canonical JSON text of the output schema. It is a snapshot that is hashed and compared,
    -- never queried, so it is stored as text rather than as JSONB.
    output_schema text NOT NULL CHECK (jsonb_typeof(output_schema::jsonb) = 'object'),
    created_at    timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT prompt_version_unique_name_version UNIQUE (name, version)
);

CREATE TRIGGER prompt_version_immutable
    BEFORE UPDATE OR DELETE ON prompt_version
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();

-- A reason code is a short code, never text. As a domain it is checked for every element of an array
-- on its own: a pattern over the joined array could not tell "a,b" from two codes.
CREATE DOMAIN ai_reason_code AS text CHECK (VALUE ~ '^[a-z][a-z0-9_.]{0,63}$');

CREATE TABLE ai_invocation (
    id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    prompt_version_id      uuid NOT NULL REFERENCES prompt_version (id),
    -- Provider and model names are checked so that nothing but a name can be stored in them.
    provider               text NOT NULL CHECK (provider ~ '^[a-z][a-z0-9_.-]{0,49}$'),
    model                  text NOT NULL CHECK (model ~ '^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,99}$'),
    temperature            double precision CHECK (temperature >= 0),
    max_output_tokens      integer CHECK (max_output_tokens >= 1),
    attempt                integer NOT NULL CHECK (attempt >= 1),
    retry_of_invocation_id uuid,
    -- Opaque ids the calling module supplied (for example the segments it put in the prompt). The ai
    -- module does not interpret them.
    input_ids              uuid[] NOT NULL DEFAULT '{}',
    input_hash             text NOT NULL CHECK (input_hash ~ '^[0-9a-f]{64}$'),
    output_hash            text CHECK (output_hash ~ '^[0-9a-f]{64}$'),
    output_chars           integer CHECK (output_chars >= 0),
    input_tokens           integer CHECK (input_tokens >= 0),
    output_tokens          integer CHECK (output_tokens >= 0),
    latency_ms             integer NOT NULL CHECK (latency_ms >= 0),
    outcome                text NOT NULL CHECK (outcome IN (
        'ok', 'unparseable', 'schema_invalid', 'refused', 'output_too_large', 'provider_error'
    )),
    reason_codes           ai_reason_code[] NOT NULL DEFAULT '{}',
    payload_state          text NOT NULL CHECK (payload_state IN ('retained', 'purged', 'none')),
    created_at             timestamptz NOT NULL DEFAULT now(),
    -- Let a retry, and an evaluation result, name an invocation together with what must agree.
    CONSTRAINT ai_invocation_id_prompt_unique UNIQUE (id, prompt_version_id),
    CONSTRAINT ai_invocation_id_outcome_attempt_unique UNIQUE (id, outcome, attempt),
    CONSTRAINT ai_invocation_retry_fk
        FOREIGN KEY (retry_of_invocation_id, prompt_version_id)
        REFERENCES ai_invocation (id, prompt_version_id),
    CONSTRAINT ai_invocation_retried_once UNIQUE (retry_of_invocation_id),
    CONSTRAINT ai_invocation_retry_matches_attempt
        CHECK ((attempt = 1) = (retry_of_invocation_id IS NULL)),
    CONSTRAINT ai_invocation_reason_codes_are_few_and_present
        CHECK (cardinality(reason_codes) <= 32 AND array_position(reason_codes, NULL) IS NULL),
    CONSTRAINT ai_invocation_input_ids_are_present
        CHECK (array_position(input_ids, NULL) IS NULL),
    CONSTRAINT ai_invocation_reasons_match_outcome
        CHECK ((outcome = 'ok') = (cardinality(reason_codes) = 0)),
    CONSTRAINT ai_invocation_output_present_when_parsed
        CHECK (outcome NOT IN ('ok', 'unparseable', 'schema_invalid')
               OR (output_hash IS NOT NULL AND output_chars IS NOT NULL)),
    CONSTRAINT ai_invocation_output_hash_matches_chars
        CHECK ((output_hash IS NULL) = (output_chars IS NULL))
);

-- Purging looks for payloads that are still kept, oldest first.
CREATE INDEX ai_invocation_retained_idx ON ai_invocation (created_at) WHERE payload_state = 'retained';
CREATE INDEX ai_invocation_prompt_idx ON ai_invocation (prompt_version_id, created_at DESC, id DESC);

-- An invocation never changes. The one exception is the flag that its payload was purged.
CREATE FUNCTION ai_invocation_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'ai_invocation rows are never deleted'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF (to_jsonb(NEW) - 'payload_state') IS DISTINCT FROM (to_jsonb(OLD) - 'payload_state') THEN
        RAISE EXCEPTION 'ai_invocation rows are immutable except for payload_state'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NOT (OLD.payload_state = NEW.payload_state
            OR (OLD.payload_state = 'retained' AND NEW.payload_state = 'purged')) THEN
        RAISE EXCEPTION 'payload_state cannot move from % to %', OLD.payload_state, NEW.payload_state
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER ai_invocation_guard
    BEFORE UPDATE OR DELETE ON ai_invocation
    FOR EACH ROW EXECUTE FUNCTION ai_invocation_guard();

-- The sensitive text. The raw output is untrusted and internal-only; it appears in no API response.
-- No other table points here, so a payload can be purged without invalidating anything.
CREATE TABLE ai_invocation_payload (
    invocation_id  uuid PRIMARY KEY REFERENCES ai_invocation (id),
    raw_output     text,
    captured_input text,
    purged_at      timestamptz,
    CONSTRAINT ai_invocation_payload_purge_clears_text CHECK (
        (purged_at IS NULL AND (raw_output IS NOT NULL OR captured_input IS NOT NULL))
        OR (purged_at IS NOT NULL AND raw_output IS NULL AND captured_input IS NULL)
    )
);

-- A payload is only ever purged: its text is cleared and purged_at is set, once.
CREATE FUNCTION ai_invocation_payload_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'ai_invocation_payload rows are never deleted, only purged'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.invocation_id IS DISTINCT FROM OLD.invocation_id
        OR OLD.purged_at IS NOT NULL
        OR NEW.purged_at IS NULL THEN
        RAISE EXCEPTION 'ai_invocation_payload can only be purged, once'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER ai_invocation_payload_guard
    BEFORE UPDATE OR DELETE ON ai_invocation_payload
    FOR EACH ROW EXECUTE FUNCTION ai_invocation_payload_guard();
