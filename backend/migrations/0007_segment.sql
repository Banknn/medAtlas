-- depends: 0006_processing_run
-- Owning module: document (docs/DATA-MODEL.md section 3.4; docs/PARSING.md).
--
-- segment   one addressable piece of a parsed document version: a section (a heading) or a
--           paragraph. A parse run writes the whole set at once; re-parsing writes a new set and
--           leaves the old one in place.
--
-- Rules enforced here rather than only in application code:
--   * a segment's version is the version its parse run parsed;
--   * a segment's parent is a *section* of the same parse run, and a segment has a parent exactly
--     when its path has more than one step;
--   * a parse run has one segment per ordinal and one per path, and the path says what kind of
--     segment it addresses (`s` for a section, `p` for a paragraph);
--   * segments are immutable: they are superseded by a new parse, never edited or deleted.
--
-- A segment's text is document content, so it is as sensitive as the document itself.
CREATE TABLE segment (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_version_id uuid NOT NULL REFERENCES document_version (id),
    parse_run_id        uuid NOT NULL,
    kind                text NOT NULL CHECK (kind IN ('section', 'paragraph')),
    ordinal             integer NOT NULL CHECK (ordinal >= 1),
    path                text NOT NULL CHECK (path ~ '^([sp][1-9][0-9]*/)*[sp][1-9][0-9]*$'),
    parent_id           uuid,
    -- Filled in by the database so that the parent foreign key below can demand a section.
    parent_kind         text GENERATED ALWAYS AS (CASE WHEN parent_id IS NULL THEN NULL ELSE 'section' END) STORED,
    text                text NOT NULL CHECK (length(text) > 0),
    CONSTRAINT segment_run_fk
        FOREIGN KEY (parse_run_id, document_version_id)
        REFERENCES processing_run (id, document_version_id),
    -- Lets a child name its parent together with the run they must share and the kind it must be.
    CONSTRAINT segment_id_run_kind_unique UNIQUE (id, parse_run_id, kind),
    CONSTRAINT segment_parent_fk
        FOREIGN KEY (parent_id, parse_run_id, parent_kind)
        REFERENCES segment (id, parse_run_id, kind),
    CONSTRAINT segment_unique_ordinal UNIQUE (parse_run_id, ordinal),
    CONSTRAINT segment_unique_path UNIQUE (parse_run_id, path),
    CONSTRAINT segment_path_matches_kind CHECK (
        (kind = 'section' AND path ~ '(^|/)s[1-9][0-9]*$')
        OR (kind = 'paragraph' AND path ~ '(^|/)p[1-9][0-9]*$')
    ),
    CONSTRAINT segment_parent_matches_path CHECK ((parent_id IS NULL) = (path !~ '/'))
);

CREATE TRIGGER segment_immutable
    BEFORE UPDATE OR DELETE ON segment
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
