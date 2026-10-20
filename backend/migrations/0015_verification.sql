-- depends: 0014_fact_observation_medication_temporal
-- Owning modules: verification (verification_decision) and fact (the changes to fact, fact_revision and
-- fact_temporal). docs/DATA-MODEL.md sections 3.6, 3.7, 3.13 and 4; ADR-0002 and ADR-0018.
--
-- verification_decision   one human action on a fact: verify, correct, reject, or reopen. Append-only. Numbered
--                         per fact, so "the latest decision" never depends on a clock.
--
-- Rules enforced here rather than only in application code:
--   * a fact is `unverified` until a person decides, and it is `verified`, `corrected`, or `rejected` only
--     because its latest decision says so: the state is tied to that decision by a composite foreign key, so
--     there is no way to store a decided state without one (no code path may promote a fact silently);
--   * the transition is legal: only an `unverified` fact can be verified, corrected, or rejected, and only a
--     decided one can be reopened; a decision starts from the fact's current state and is the next number;
--   * a decision concerns the fact's current revision, and a correction is the revision its reviewer just wrote;
--   * a reason is stored for every correction and rejection;
--   * a `fact` may change only in `verification_state` and `last_decision_number`; nothing about what was
--     extracted, where it came from, or whose it is ever changes, and a fact is never deleted;
--   * a fact points at its latest decision (checked when the transaction commits);
--   * revisions are numbered one after another; revision 1 is the extraction run's, every later one is a
--     reviewer's and must be the result of a `correct` decision and have its typed content (checked at commit);
--   * a time is not corrected in M6: `fact_temporal` stays limited to revision 1, and a later revision keeps the
--     time of the one before (ADR-0018, deferring ADR-0017's "corrected times").
--
-- Existing facts are untouched: every one is `unverified` with no decision, as the new constraints require.

-- --- the decisions ------------------------------------------------------------------------------------------
CREATE TABLE verification_decision (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    fact_id         uuid NOT NULL REFERENCES fact (id),
    decision_number integer NOT NULL CHECK (decision_number >= 1),
    decision        text NOT NULL CHECK (decision IN ('verify', 'correct', 'reject', 'reopen')),
    from_state      text NOT NULL CHECK (from_state IN ('unverified', 'verified', 'corrected', 'rejected')),
    to_state        text NOT NULL CHECK (to_state IN ('unverified', 'verified', 'corrected', 'rejected')),
    -- The revision the decision is about: the current one, or for a correction the one it just created.
    revision_number integer NOT NULL,
    reviewer_id     uuid NOT NULL REFERENCES app_user (id),
    -- The reviewer's own words. Never logged, never put in an error.
    reason          text CHECK (length(btrim(reason)) BETWEEN 1 AND 1000),
    decided_at      timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT verification_decision_number_unique UNIQUE (fact_id, decision_number),
    -- Lets `fact` name its latest decision together with the state that decision produced.
    CONSTRAINT verification_decision_result_unique UNIQUE (fact_id, decision_number, to_state),
    CONSTRAINT verification_decision_revision_fk FOREIGN KEY (fact_id, revision_number)
        REFERENCES fact_revision (fact_id, revision_number),
    CONSTRAINT verification_decision_transition CHECK (
        (decision = 'verify' AND from_state = 'unverified' AND to_state = 'verified')
        OR (decision = 'correct' AND from_state = 'unverified' AND to_state = 'corrected')
        OR (decision = 'reject' AND from_state = 'unverified' AND to_state = 'rejected')
        OR (decision = 'reopen' AND from_state IN ('verified', 'corrected', 'rejected')
            AND to_state = 'unverified')
    ),
    CONSTRAINT verification_decision_reason_required
        CHECK (decision NOT IN ('correct', 'reject') OR reason IS NOT NULL)
);

-- A revision is the result of at most one correction.
CREATE UNIQUE INDEX verification_decision_one_correction_per_revision
    ON verification_decision (fact_id, revision_number) WHERE decision = 'correct';

CREATE FUNCTION verification_decision_check() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    fact_state     text;
    fact_last      integer;
    latest_revision integer;
    revision_author uuid;
BEGIN
    SELECT verification_state, last_decision_number INTO fact_state, fact_last
      FROM fact WHERE id = NEW.fact_id;
    IF NEW.from_state IS DISTINCT FROM fact_state THEN
        RAISE EXCEPTION 'a decision must start from the fact''s current state'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.decision_number IS DISTINCT FROM coalesce(fact_last, 0) + 1 THEN
        RAISE EXCEPTION 'decisions are numbered one after another'
            USING ERRCODE = 'integrity_constraint_violation';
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

CREATE TRIGGER verification_decision_check
    BEFORE INSERT ON verification_decision
    FOR EACH ROW EXECUTE FUNCTION verification_decision_check();

CREATE TRIGGER verification_decision_immutable
    BEFORE UPDATE OR DELETE ON verification_decision
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();

-- --- the fact: its state is its latest decision's -------------------------------------------------------------
ALTER TABLE fact DROP CONSTRAINT fact_verification_state_check;
ALTER TABLE fact
    ADD COLUMN last_decision_number integer,
    ADD CONSTRAINT fact_verification_state_check
        CHECK (verification_state IN ('unverified', 'verified', 'corrected', 'rejected')),
    -- Never decided means unverified; a decided state always has a decision behind it.
    ADD CONSTRAINT fact_state_has_decision
        CHECK (verification_state = 'unverified' OR last_decision_number IS NOT NULL),
    -- The state is exactly what the latest decision produced (skipped while no decision has been made).
    ADD CONSTRAINT fact_state_is_its_latest_decision FOREIGN KEY (id, last_decision_number, verification_state)
        REFERENCES verification_decision (fact_id, decision_number, to_state);

CREATE INDEX fact_state_idx ON fact (verification_state, created_at, id);

-- Replaces the trigger of migration 0012 that refused every update. Only the two columns a decision moves may
-- change; the comparison is of whole rows, so a column added later is protected until a migration says otherwise.
-- `run_stage` is a constant generated column, which PostgreSQL has not computed yet inside a BEFORE trigger.
DROP TRIGGER fact_immutable ON fact;

CREATE FUNCTION fact_reject_change_except_decision() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'fact rows are immutable: DELETE is not allowed'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF (to_jsonb(NEW) - 'verification_state' - 'last_decision_number' - 'run_stage')
        IS DISTINCT FROM (to_jsonb(OLD) - 'verification_state' - 'last_decision_number' - 'run_stage') THEN
        RAISE EXCEPTION 'fact rows are immutable: only the verification state may change'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER fact_guard
    BEFORE UPDATE OR DELETE ON fact
    FOR EACH ROW EXECUTE FUNCTION fact_reject_change_except_decision();

-- Checked at commit: a fact points at its latest decision, so a decision cannot be recorded without the fact
-- moving to its result, and the fact cannot be moved onto an old decision.
CREATE FUNCTION fact_check_latest_decision() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    target   uuid;
    recorded integer;
    latest   integer;
BEGIN
    IF TG_TABLE_NAME = 'fact' THEN
        target := NEW.id;
    ELSE
        target := NEW.fact_id;
    END IF;
    SELECT last_decision_number INTO recorded FROM fact WHERE id = target;
    SELECT max(decision_number) INTO latest FROM verification_decision WHERE fact_id = target;
    IF recorded IS DISTINCT FROM latest THEN
        RAISE EXCEPTION 'a fact must point at its latest decision'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER verification_decision_moves_the_fact
    AFTER INSERT ON verification_decision
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION fact_check_latest_decision();

CREATE CONSTRAINT TRIGGER fact_points_at_its_latest_decision
    AFTER UPDATE OF verification_state, last_decision_number ON fact
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION fact_check_latest_decision();

-- --- revisions: 1 is the extraction's, the rest are a reviewer's ----------------------------------------------
ALTER TABLE fact_revision DROP CONSTRAINT fact_revision_revision_number_check;
ALTER TABLE fact_revision ALTER COLUMN created_by_run_id DROP NOT NULL;
ALTER TABLE fact_revision
    ADD COLUMN created_by_user_id uuid REFERENCES app_user (id),
    ADD CONSTRAINT fact_revision_number_check CHECK (revision_number >= 1),
    -- Who wrote a revision: the extraction run (revision 1) or a reviewer (every later one), never both.
    ADD CONSTRAINT fact_revision_author CHECK (
        (revision_number = 1 AND created_by_run_id IS NOT NULL AND created_by_user_id IS NULL)
        OR (revision_number > 1 AND created_by_run_id IS NULL AND created_by_user_id IS NOT NULL)
    );

CREATE FUNCTION fact_revision_check_number() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.revision_number IS DISTINCT FROM
        coalesce((SELECT max(revision_number) FROM fact_revision WHERE fact_id = NEW.fact_id), 0) + 1 THEN
        RAISE EXCEPTION 'revisions are numbered one after another'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER fact_revision_check_number
    BEFORE INSERT ON fact_revision
    FOR EACH ROW EXECUTE FUNCTION fact_revision_check_number();

-- Checked at commit: a corrected revision has the typed content of its fact's type and was written by the
-- reviewer whose `correct` decision it is. (Revision 1 is checked by `fact_check_complete`, migration 0014.)
CREATE FUNCTION fact_revision_check_correction() RETURNS trigger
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

CREATE CONSTRAINT TRIGGER fact_revision_check_correction
    AFTER INSERT ON fact_revision
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW WHEN (NEW.revision_number > 1)
    EXECUTE FUNCTION fact_revision_check_correction();

-- --- a time is not corrected in M6 ---------------------------------------------------------------------------
-- A later revision has no time row of its own; readers take the time of the latest revision that has one.
ALTER TABLE fact_temporal
    ADD CONSTRAINT fact_temporal_revision_one CHECK (revision_number = 1);
