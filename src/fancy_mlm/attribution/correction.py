"""What an audited sponsor correction must say: why, and who."""

from __future__ import annotations

from typing import Final

from fancy_mlm._php import trim
from fancy_mlm.attribution.errors import InvalidInput

CORRECTION_REASON_MAX_BYTES: Final = 1000
"""Counted in UTF-8 bytes, after trimming."""

CORRECTION_ACTOR_MAX_BYTES: Final = 191
"""Counted in UTF-8 bytes."""


def normalize_correction_reason(reason: str) -> str:
    """The reason as stored: trimmed of ASCII whitespace and NUL (not Unicode spaces) and checked."""
    trimmed = trim(reason)
    if trimmed == "":
        raise InvalidInput("reason", "A sponsor correction needs a reason.")
    if _size(trimmed, "reason", "The reason must be valid UTF-8.") > CORRECTION_REASON_MAX_BYTES:
        raise InvalidInput("reason", f"The reason is at most {CORRECTION_REASON_MAX_BYTES} bytes.")
    return trimmed


def assert_correction_actor(actor_id: str) -> None:
    """The actor id is stored as given; it must not be blank or too long."""
    if trim(actor_id) == "":
        raise InvalidInput("actorId", "A sponsor correction names the actor who made it.")
    if _size(actor_id, "actorId", "The actor id must be valid UTF-8.") > CORRECTION_ACTOR_MAX_BYTES:
        raise InvalidInput("actorId", f"The actor id is at most {CORRECTION_ACTOR_MAX_BYTES} bytes.")


def _size(value: str, field: str, message: str) -> int:
    try:
        return len(value.encode())
    except UnicodeEncodeError:
        raise InvalidInput(field, message) from None
