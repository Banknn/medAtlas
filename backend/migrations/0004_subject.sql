-- depends: 0003_synthetic_batch
-- Owning module: subject (docs/DATA-MODEL.md section 3.1).
-- The (always synthetic) person that medical information is about. The database refuses a subject that
-- is not marked synthetic. Recorded demographics are not facts and carry no clinical weight.
-- Birth date is stored as the first day of the period it was recorded for, together with its precision,
-- so a year-only date is never mistaken for a precise day.
CREATE TABLE subject (
    id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    display_label        text NOT NULL CHECK (length(btrim(display_label)) BETWEEN 1 AND 120),
    is_synthetic         boolean NOT NULL CHECK (is_synthetic),
    purpose              text NOT NULL DEFAULT 'research' CHECK (purpose IN ('research')),
    recorded_sex         text CHECK (recorded_sex IN ('female', 'male', 'other', 'unknown')),
    birth_date           date,
    birth_date_precision text CHECK (birth_date_precision IN ('year', 'month', 'day')),
    synthetic_batch_id   uuid REFERENCES synthetic_batch (id),
    created_at           timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT subject_birth_date_has_precision
        CHECK ((birth_date IS NULL) = (birth_date_precision IS NULL)),
    CONSTRAINT subject_birth_date_is_start_of_period
        CHECK (
            birth_date_precision IS NULL
            OR birth_date_precision = 'day'
            OR (birth_date_precision = 'month' AND extract(day FROM birth_date) = 1)
            OR (birth_date_precision = 'year'
                AND extract(day FROM birth_date) = 1 AND extract(month FROM birth_date) = 1)
        )
);

CREATE INDEX subject_page_idx ON subject (created_at DESC, id DESC);
CREATE INDEX subject_synthetic_batch_idx ON subject (synthetic_batch_id);
