-- depends: 0012_fact
-- Owning module: document (docs/DATA-MODEL.md section 3.3; ADR-0017).
--
-- document_version.document_date  the date a person recorded for a version when they uploaded it
--                                  ("as recorded", like a subject's birth date; nothing verifies it).
--                                  It is the only anchor for resolving a phrase such as "two weeks ago".
--
-- Rules enforced here rather than only in application code:
--   * a date and its precision are set together or not at all;
--   * a date is the first day of the period its precision names, so a year-only date is never
--     mistaken for January 1st (the same rule as a subject's birth date);
--   * a version is still immutable (migration 0005): the date is set when the version is inserted and
--     cannot be added or changed afterwards, so a version that has none keeps none.
--
-- Existing versions have no document date, and a version uploaded without one has none. Nothing
-- fills it in: not the upload time, and not a date found in the text.
ALTER TABLE document_version
    ADD COLUMN document_date           date,
    ADD COLUMN document_date_precision text
        CONSTRAINT document_version_date_precision_check
        CHECK (document_date_precision IN ('year', 'month', 'day')),
    ADD CONSTRAINT document_version_date_has_precision
        CHECK ((document_date IS NULL) = (document_date_precision IS NULL)),
    ADD CONSTRAINT document_version_date_is_start_of_period
        CHECK (
            document_date_precision IS NULL
            OR document_date_precision = 'day'
            OR (document_date_precision = 'month' AND extract(day FROM document_date) = 1)
            OR (document_date_precision = 'year'
                AND extract(day FROM document_date) = 1 AND extract(month FROM document_date) = 1)
        );
