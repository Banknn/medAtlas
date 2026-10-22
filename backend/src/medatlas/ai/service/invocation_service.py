"""Recording model calls, reading them back, and purging their payloads.

Recording opens a transaction of its own. A call is evidence of what happened even if the work that
asked for it later fails and rolls back, so its record must not depend on the caller's transaction
(docs/AI-ARCHITECTURE.md section 13.1).

Nothing here puts model or document text anywhere but the payload table, and nothing logs it.
"""

import logging
from datetime import timedelta
from uuid import UUID

from medatlas.ai.repo import invocation_repo
from medatlas.ai.type.invocation import (
    Invocation,
    InvocationPayload,
    NewInvocation,
    PayloadState,
    ProposalRejection,
)
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError

logger = logging.getLogger("medatlas.ai")


def record(
    db: Database,
    new: NewInvocation,
    *,
    raw_output: str | None,
    captured_input: str | None,
    rejections: tuple[ProposalRejection, ...] = (),
) -> Invocation:
    """Store one call and, if there is any text to keep, its payload, together.

    A `domain_invalid` call is stored with the proposals that were rejected (the database checks
    that it has some), in the same transaction.

    `raw_output` is what the model returned (when it is kept); `captured_input` is the rendered
    input, given only when the caller switched capture on. With neither, there is no payload row and
    the invocation says so (`payload_state = 'none'`).
    """
    payload_state: PayloadState = (
        "retained" if raw_output is not None or captured_input is not None else "none"
    )
    with db.transaction() as conn:
        invocation = invocation_repo.insert(conn, new, payload_state)
        if payload_state == "retained":
            invocation_repo.insert_payload(
                conn, invocation.id, raw_output=raw_output, captured_input=captured_input
            )
        if rejections:
            invocation_repo.insert_rejections(conn, invocation.id, rejections)
    return invocation


def get_invocation(db: Database, invocation_id: UUID) -> Invocation:
    with db.transaction() as conn:
        invocation = invocation_repo.get(conn, invocation_id)
    if invocation is None:
        raise AppError("invocation_not_found", "AI invocation not found", status_code=404)
    return invocation


def list_for_run(db: Database, run_id: UUID) -> list[Invocation]:
    """The calls recorded for a run, oldest first. Records only: no payload text is read."""
    with db.transaction() as conn:
        return invocation_repo.list_for_run(conn, run_id)


def list_rejections(db: Database, invocation_id: UUID) -> list[ProposalRejection]:
    """The proposals of a `domain_invalid` call that were rejected, by position, with a code."""
    with db.transaction() as conn:
        return invocation_repo.list_rejections(conn, invocation_id)


def get_payload(db: Database, invocation_id: UUID) -> InvocationPayload | None:
    """The sensitive text of a call, or None if none was kept. For developers; no API serves it."""
    with db.transaction() as conn:
        return invocation_repo.get_payload(conn, invocation_id)


def purge_payloads(db: Database, *, older_than: timedelta) -> int:
    """Clear the raw output and any captured input of calls older than `older_than`.

    Invocation records stay, with their hashes, counts, and outcomes. Returns how many payloads were
    purged. Purging twice changes nothing the second time.
    """
    with db.transaction() as conn:
        purged = invocation_repo.purge_payloads_older_than(conn, older_than)
    logger.info("ai payloads purged", extra={"fields": {"purged": purged}})
    return purged
