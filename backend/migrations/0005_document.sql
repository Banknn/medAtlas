-- depends: 0004_subject
-- Owning module: document (docs/DATA-MODEL.md sections 3.2, 3.2a, 3.3; ADR-0005).
--
-- document                     the logical identity of a source artifact; a subject is optional
-- document_version             one immutable set of bytes for a document
-- document_subject_assignment  append-only history of who a document was assigned to, and why
--
-- Rules enforced here rather than only in application code:
--   * a document is `assigned` exactly when it has a subject (ADR-0005);
--   * everything stored is marked synthetic;
--   * a version is unique per (document, content hash), which makes upload idempotent;
--   * versions and assignment history can never be updated or deleted (sources are immutable;
--     history is append-only).
CREATE TABLE document (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    subject_id         uuid REFERENCES subject (id),
    subject_state      text NOT NULL CHECK (subject_state IN ('unassigned', 'assigned')),
    document_type      text NOT NULL
        CHECK (document_type IN ('discharge_summary', 'lab_report', 'note', 'letter', 'other')),
    source_description text CHECK (length(btrim(source_description)) BETWEEN 1 AND 500),
    is_synthetic       boolean NOT NULL CHECK (is_synthetic),
    synthetic_batch_id uuid REFERENCES synthetic_batch (id),
    created_at         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT document_state_matches_subject
        CHECK ((subject_state = 'assigned') = (subject_id IS NOT NULL))
);

CREATE INDEX document_page_idx ON document (created_at DESC, id DESC);
CREATE INDEX document_state_page_idx ON document (subject_state, created_at DESC, id DESC);
CREATE INDEX document_subject_idx ON document (subject_id);
CREATE INDEX document_synthetic_batch_idx ON document (synthetic_batch_id);

CREATE TABLE document_version (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id       uuid NOT NULL REFERENCES document (id),
    version_number    integer NOT NULL CHECK (version_number >= 1),
    content_hash      text NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),
    storage_ref       text NOT NULL CHECK (length(storage_ref) > 0),
    media_type        text NOT NULL CHECK (media_type IN ('text/plain', 'text/markdown')),
    size_bytes        bigint NOT NULL CHECK (size_bytes > 0),
    original_filename text NOT NULL CHECK (length(original_filename) BETWEEN 1 AND 255),
    ingested_at       timestamptz NOT NULL DEFAULT now(),
    ingested_by       uuid NOT NULL REFERENCES app_user (id),
    CONSTRAINT document_version_unique_number UNIQUE (document_id, version_number),
    CONSTRAINT document_version_unique_content UNIQUE (document_id, content_hash)
);

CREATE TABLE document_subject_assignment (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id         uuid NOT NULL REFERENCES document (id),
    action              text NOT NULL CHECK (action IN ('assign', 'reassign')),
    previous_subject_id uuid REFERENCES subject (id),
    subject_id          uuid NOT NULL REFERENCES subject (id),
    assigned_by         uuid NOT NULL REFERENCES app_user (id),
    assigned_at         timestamptz NOT NULL DEFAULT now(),
    reason              text CHECK (length(btrim(reason)) BETWEEN 1 AND 1000),
    CONSTRAINT assignment_previous_subject_matches_action
        CHECK ((action = 'assign') = (previous_subject_id IS NULL)),
    CONSTRAINT assignment_reassign_changes_subject
        CHECK (previous_subject_id IS NULL OR previous_subject_id <> subject_id),
    CONSTRAINT assignment_reassign_has_reason
        CHECK (action = 'assign' OR reason IS NOT NULL)
);

CREATE INDEX document_subject_assignment_history_idx
    ON document_subject_assignment (document_id, assigned_at, id);

CREATE FUNCTION document_reject_row_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% rows are immutable: % is not allowed', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$;

CREATE TRIGGER document_version_immutable
    BEFORE UPDATE OR DELETE ON document_version
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();

CREATE TRIGGER document_subject_assignment_append_only
    BEFORE UPDATE OR DELETE ON document_subject_assignment
    FOR EACH ROW EXECUTE FUNCTION document_reject_row_change();
