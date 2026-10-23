-- depends: 0017_procedure_event
-- Owning module: synthetic (docs/DATA-MODEL.md section 3.17; ADR-0023), and subject for its second purpose (3.1).
--
-- synthetic_batch   gains what the generator needs to be reproducible: which generator and version, the seed, the
--                   parameters, the purpose of the subjects it makes, and the hash of the answer key it produced.
-- subject.purpose   now accepts `evaluation`: a subject that exists so a pipeline can be measured against a key.
--
-- Rules enforced here rather than only in application code:
--   * a batch is either hand-authored (none of the generator's columns) or generated (all of them, in range), and a
--     hand-authored batch is for research;
--   * the same generator, version, seed, and parameters never make two batches;
--   * a batch is never updated or deleted (it is provenance);
--   * a subject that belongs to a batch has the batch's purpose, and an evaluation subject belongs to a batch.
--
-- The answer key itself is not stored: it is a dataset file, and the batch holds only its hash (ADR-0023, D1).
-- Migrations 0001 to 0017 are not edited. No existing row is rewritten: every batch and subject that exists now is
-- for research and stays so.

-- --- synthetic_batch ----------------------------------------------------------------------------------------
ALTER TABLE synthetic_batch DROP CONSTRAINT synthetic_batch_source_check;
ALTER TABLE synthetic_batch
    ADD CONSTRAINT synthetic_batch_source_check CHECK (source IN ('hand_authored', 'generated'));

ALTER TABLE synthetic_batch
    ADD COLUMN purpose               text NOT NULL DEFAULT 'research',
    ADD COLUMN generator             text,
    ADD COLUMN generator_version     integer,
    ADD COLUMN seed                  bigint,
    ADD COLUMN subject_count         integer,
    ADD COLUMN documents_per_subject integer,
    ADD COLUMN noise_level           integer,
    ADD COLUMN dataset_hash          text;

ALTER TABLE synthetic_batch
    ADD CONSTRAINT synthetic_batch_purpose_check CHECK (purpose IN ('research', 'evaluation')),
    ADD CONSTRAINT synthetic_batch_provenance_check CHECK (
        (source = 'hand_authored'
            AND purpose = 'research'
            AND generator IS NULL AND generator_version IS NULL AND seed IS NULL
            AND subject_count IS NULL AND documents_per_subject IS NULL AND noise_level IS NULL
            AND dataset_hash IS NULL)
        OR
        -- A comparison with NULL is not false, so a check on a missing column would pass: each is named.
        (source = 'generated'
            AND generator IS NOT NULL AND generator ~ '^[a-z][a-z0-9_-]{0,49}$'
            AND generator_version IS NOT NULL AND generator_version >= 1
            AND seed IS NOT NULL AND seed >= 0
            AND subject_count IS NOT NULL AND subject_count BETWEEN 1 AND 10000
            AND documents_per_subject IS NOT NULL AND documents_per_subject BETWEEN 1 AND 50
            AND noise_level IS NOT NULL AND noise_level BETWEEN 0 AND 3
            AND dataset_hash IS NOT NULL AND dataset_hash ~ '^[0-9a-f]{64}$')
    ),
    -- Lets a subject name a batch together with the purpose it must have.
    ADD CONSTRAINT synthetic_batch_id_purpose_unique UNIQUE (id, purpose),
    -- NULLs are distinct, so this constrains generated batches only.
    ADD CONSTRAINT synthetic_batch_parameters_unique
        UNIQUE (generator, generator_version, seed, subject_count, documents_per_subject, noise_level, purpose);

CREATE TRIGGER synthetic_batch_immutable
    BEFORE UPDATE OR DELETE ON synthetic_batch
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();

-- --- subject ------------------------------------------------------------------------------------------------
ALTER TABLE subject DROP CONSTRAINT subject_purpose_check;
ALTER TABLE subject
    ADD CONSTRAINT subject_purpose_check CHECK (purpose IN ('research', 'evaluation')),
    ADD CONSTRAINT subject_evaluation_has_batch
        CHECK (purpose = 'research' OR synthetic_batch_id IS NOT NULL),
    -- With no batch the columns are not compared (MATCH SIMPLE), so a research subject needs none.
    ADD CONSTRAINT subject_batch_purpose_fk
        FOREIGN KEY (synthetic_batch_id, purpose) REFERENCES synthetic_batch (id, purpose);

-- The Subjects list shows research subjects only unless asked (ADR-0023, D2); this keeps that read from
-- walking past thousands of evaluation subjects.
CREATE INDEX subject_research_page_idx ON subject (created_at DESC, id DESC) WHERE purpose = 'research';
