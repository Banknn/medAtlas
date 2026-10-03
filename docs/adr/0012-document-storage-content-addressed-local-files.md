# ADR-0012: Document storage in a local, content-addressed directory

**Status:** Proposed (decision made in M2 as ARCHITECTURE section 13 required; awaiting confirmation by the project owner)

## Context
M2 must keep the original bytes of every ingested document. ARCHITECTURE sections 2 and 7 already describe
the intent: immutable blobs addressed by content hash, on the local filesystem, with all file access in one
place inside the `document` module and no storage interface until a second backend exists. Section 13
listed the concrete implementation as an open decision for the ingestion milestone. The rules that shape it:
sources are immutable and their integrity must be checkable (DATA-MODEL section 1), content is untrusted
input (ARCHITECTURE section 12), and re-ingesting identical bytes as a new document is the documented
remedy for a wrong subject assignment (ADR-0005).

## Decision
- **Where.** Files live under `MEDATLAS_STORAGE_DIR` (default `.local/storage`, git-ignored) at
  `sha256/<first two hex digits>/<full hash>`. The database stores that relative path as
  `document_version.storage_ref`, beside `content_hash`, `size_bytes`, `media_type`, and the sanitized
  original filename. The filename is display metadata only and is never part of a path.
- **Content addressing.** The same bytes are stored once, however many documents or versions refer to them.
  A file is written to a temporary name, made read-only, and hard-linked into place, so a reader never sees a
  partial file and an existing file is never overwritten.
- **Verification on every read.** The SHA-256 of what is read must equal `content_hash`. A missing or
  mismatching file is reported as an opaque `500` (`stored_content_unavailable`) and logged with identifiers
  only. Storing bytes whose existing file is corrupt fails; it does not silently repair the file.
- **One place for file access.** All of it is in `document/client/blob_store.py`. Services receive the store;
  controllers and repositories never touch files. There is no storage interface yet.
- **What is accepted.** `text/plain` and `text/markdown`. The declared type is used when it is one of those;
  for a missing or generic type the filename extension decides. The content must be UTF-8 without NUL bytes,
  whatever it claims to be. The size limit is `MEDATLAS_MAX_UPLOAD_BYTES` (default 10 MiB).
- **Identical bytes.** Uploaded to the *same document*, they are idempotent: the existing version is returned
  and nothing is stored. Uploaded as a *new document*, they create a new document (ADR-0005).

## Consequences
- Simple, inspectable, and hermetic for local development; no extra service to run.
- Storage is local to one machine. Backing it up, replicating it, and any retention policy are not
  addressed here; the storage directory must be backed up together with the database.
- If a database transaction fails after the file was written, an unreferenced file remains. It is harmless
  (the next upload of those bytes reuses it) but nothing cleans it up yet.
- The server receives and spools a whole request body before the size limit is checked, so an enormous upload
  still costs disk and time before it is refused. Acceptable while the system is local and single-user; a body
  limit belongs at the proxy or ASGI edge before any shared deployment (M19).
- Every read costs a full hash of the file, bounded by the upload limit.
- Hard links need a filesystem that supports them and a temporary file in the same directory (it is).

## Alternatives considered
- **Bytes in PostgreSQL (`bytea` or large objects):** one store, one transaction, one backup. But it bloats the
  database, complicates streaming, and mixes immutable sources with relational data.
- **Object storage (S3-compatible):** portable and scalable, but needs a service in every local setup and no
  second backend exists yet (ARCHITECTURE section 3.1 forbids the interface until one does).
- **Random or filename-based file names:** no deduplication, and the name cannot prove the content.
- **A storage interface now:** a dormant abstraction (ROADMAP section 3, rule 4).

## What would justify revisiting
A multi-host deployment, a backup or retention requirement, files too large to hold in memory, or a second
storage backend actually being needed.
