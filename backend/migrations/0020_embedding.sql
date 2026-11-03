-- depends: 0019_text_chunk
-- Owning module: search (docs/DATA-MODEL.md section 3.16; ADR-0025 D1), with the stage it gives processing_run (processing,
-- 3.14; ADR-0025 D3) and one additive uniqueness on text_chunk (search, 3.16).
--
-- embedding         one vector for one chunk, made by one model. Derived data: it can be rebuilt, and it is never changed.
--                   The vector is a plain array of double precision numbers: there is no vector type, no extension, and no
--                   vector index (an exact scan, ADR-0025 D6).
-- processing_run    gains the stage `embed`. An embed run reads one chunk run (its parent), names the provider and the model
--                   it used, and names no prompt: an embedding is not a model's answer to a prompt, so it leaves no
--                   ai_invocation (the foreign key of 0011 cannot link an invocation to a run that has no prompt).
--
-- Rules enforced here rather than only in application code:
--   * an embedding belongs to an `embed` run, to the chunk run that run read, and to a chunk of that chunk run;
--   * its model is the model of its run, and one chunk has at most one embedding per model;
--   * its vector is not NULL, is one-dimensional with lower bound 1, has as many elements as its dimension, has no NULL, NaN,
--     or infinite element, and is not all zero. Every expression is total: it gives true or false, never NULL (a CHECK is
--     satisfied by NULL) and never an error (array_position and array_remove refuse a multi-dimensional array), checked on
--     PostgreSQL 18.4 against NULL, empty, multi-dimensional, and shifted arrays, NaN, infinities, and negative zero;
--   * the database does no arithmetic on the vector, so no value can overflow here. The norm is checked by application code;
--   * an embedding is never updated or deleted.
--
-- Not enforced here, because the Owner has not accepted it: the bounds of the dimension (ADR-0025 P-08). A vector must still
-- have at least one element, since an empty array is not all non-zero. Adding a bound later is a new migration.
--
-- Migrations 0001 to 0019 are not edited. No existing row is rewritten, and no existing value of any column changes.

-- --- the stage ---------------------------------------------------------------------------------------------
-- An `embed` run reads one chunk run and names a provider and a model but no prompt. The identity check of 0016 required a
-- prompt, a provider, and a model together or none of them, so it cannot only be widened: it is replaced by one that states
-- the three shapes by stage.
ALTER TABLE processing_run DROP CONSTRAINT processing_run_stage_check;
ALTER TABLE processing_run
    ADD CONSTRAINT processing_run_stage_check
        CHECK (stage IN ('parse', 'extract', 'normalize', 'chunk', 'embed'));

ALTER TABLE processing_run DROP CONSTRAINT processing_run_parent_matches_stage;
ALTER TABLE processing_run
    ADD CONSTRAINT processing_run_parent_matches_stage
        CHECK ((stage IN ('extract', 'chunk', 'embed')) = (parent_run_id IS NOT NULL));

ALTER TABLE processing_run DROP CONSTRAINT processing_run_model_identity_matches_stage;
ALTER TABLE processing_run
    ADD CONSTRAINT processing_run_model_identity_matches_stage CHECK (
        CASE
            WHEN stage IN ('extract', 'normalize')
                THEN prompt_version_id IS NOT NULL AND provider IS NOT NULL AND model IS NOT NULL
            WHEN stage = 'embed'
                THEN prompt_version_id IS NULL AND provider IS NOT NULL AND model IS NOT NULL
            ELSE prompt_version_id IS NULL AND provider IS NULL AND model IS NULL
        END
    );

-- The stage of a run's parent. It was 'parse' whenever there was a parent, so that the foreign key could demand that the
-- parent be a parse; an embed run's parent is a chunk run. The expression of a stored generated column is replaced by
-- dropping the foreign key and the column and creating both again, in this one transaction (probe T2: every existing value
-- is unchanged, the table is rewritten, and ACCESS EXCLUSIVE is held on processing_run while it is). The column moves to the
-- end of the table, which nothing reads by position. The foreign key no longer says "a parse", so its name does not either.
ALTER TABLE processing_run DROP CONSTRAINT processing_run_parent_is_a_parse_fk;
ALTER TABLE processing_run DROP COLUMN parent_stage;
ALTER TABLE processing_run
    ADD COLUMN parent_stage text GENERATED ALWAYS AS (
        CASE
            WHEN parent_run_id IS NULL THEN NULL
            WHEN stage = 'embed' THEN 'chunk'
            ELSE 'parse'
        END
    ) STORED;
ALTER TABLE processing_run
    ADD CONSTRAINT processing_run_parent_stage_fk
        FOREIGN KEY (parent_run_id, parent_stage) REFERENCES processing_run (id, stage);

-- Lets an embedding name its run together with the model the run used. (A foreign key does not compare a null, and a model
-- is null on every run that is not model-backed, so those runs are never matched by an embedding.)
ALTER TABLE processing_run ADD CONSTRAINT processing_run_id_model_unique UNIQUE (id, model);

-- Lets an embedding name its chunk together with the chunk run the chunk belongs to.
ALTER TABLE text_chunk ADD CONSTRAINT text_chunk_id_run_unique UNIQUE (id, processing_run_id);

-- --- the embeddings ----------------------------------------------------------------------------------------
CREATE TABLE embedding (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    text_chunk_id     uuid NOT NULL,
    -- The chunk run the chunk belongs to, repeated so that a foreign key can name it.
    chunk_run_id      uuid NOT NULL,
    -- The embed run that made this row.
    processing_run_id uuid NOT NULL,
    -- Generated, so that the foreign key below can demand an embed run.
    run_stage         text GENERATED ALWAYS AS ('embed') STORED,
    -- The versioned identifier of the model, for example `fake-char-pattern@1`: one string, as on the run (ADR-0025 P-20).
    model             text NOT NULL,
    dimension         integer NOT NULL,
    vector            double precision[] NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT embedding_unique_per_chunk_and_model UNIQUE (text_chunk_id, model),
    CONSTRAINT embedding_vector_is_one_dimensional
        CHECK (coalesce(array_ndims(vector) = 1 AND array_lower(vector, 1) = 1, false)),
    CONSTRAINT embedding_vector_as_long_as_its_dimension
        CHECK (coalesce(cardinality(vector) = dimension, false)),
    CONSTRAINT embedding_vector_has_no_null_element CHECK (
        CASE WHEN array_ndims(vector) = 1 THEN array_position(vector, NULL) IS NULL ELSE false END
    ),
    CONSTRAINT embedding_vector_is_finite CHECK (
        CASE WHEN array_ndims(vector) = 1 THEN
            array_position(vector, 'NaN'::double precision) IS NULL
            AND array_position(vector, 'Infinity'::double precision) IS NULL
            AND array_position(vector, '-Infinity'::double precision) IS NULL
        ELSE false END
    ),
    -- array_remove compares with =, so a negative zero is removed with the zeros; a subnormal number is not.
    CONSTRAINT embedding_vector_is_not_all_zero CHECK (
        CASE WHEN array_ndims(vector) = 1 THEN cardinality(array_remove(vector, 0::double precision)) > 0
        ELSE false END
    ),
    -- the run is an embed run
    CONSTRAINT embedding_run_fk FOREIGN KEY (processing_run_id, run_stage)
        REFERENCES processing_run (id, stage),
    -- the model is the run's
    CONSTRAINT embedding_run_model_fk FOREIGN KEY (processing_run_id, model)
        REFERENCES processing_run (id, model),
    -- the chunk run is the run's parent (and the parent of an embed run is a chunk run, by processing_run_parent_stage_fk)
    CONSTRAINT embedding_run_parent_fk FOREIGN KEY (processing_run_id, chunk_run_id)
        REFERENCES processing_run (id, parent_run_id),
    -- the chunk belongs to that chunk run, which is of the same document version as the embed run (processing_run_parent_fk)
    CONSTRAINT embedding_chunk_fk FOREIGN KEY (text_chunk_id, chunk_run_id)
        REFERENCES text_chunk (id, processing_run_id)
);

-- Rows are derived and never changed, as text_chunk rows are. This is not proof against a superuser, a session in the replica
-- role, or TRUNCATE (ADR-0025 D1).
CREATE TRIGGER embedding_immutable
    BEFORE UPDATE OR DELETE ON embedding
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
