"""The current actor: who a request is made on behalf of, resolved in one place.

Until authentication exists (M19) every request is made by the one seeded local user. Controllers
get the actor from `get_actor` and pass it to services; services never read the request. When
authentication arrives it changes how this one function decides, not every endpoint
(docs/ARCHITECTURE.md section 3.3).
"""

from dataclasses import dataclass
from uuid import UUID

# Must match the row seeded by migrations/0002_app_user.sql (tests check that they agree).
LOCAL_USER_ID = UUID("00000000-0000-4000-8000-000000000001")


@dataclass(frozen=True)
class Actor:
    user_id: UUID


def get_actor() -> Actor:
    """FastAPI dependency: the actor for the current request."""
    return Actor(user_id=LOCAL_USER_ID)
