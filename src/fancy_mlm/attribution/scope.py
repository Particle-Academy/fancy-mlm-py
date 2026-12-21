"""Scope keys: what a referral code is for, in the host's own terms."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final
from urllib.parse import quote

from fancy_mlm.attribution.errors import InvalidInput

SCOPE_MAX_BYTES: Final = 191


def scope_key(scope: str | Sequence[str]) -> str:
    """The canonical key for a scope: an opaque string, or a tuple of strings.

    A tuple's parts are percent-encoded and joined with `:`, so a part holding a
    colon cannot collide with two parts. The string `"a:b"` and the tuple
    `("a", "b")` are the same key.
    """
    try:
        if isinstance(scope, str):
            key = scope
        else:
            if len(scope) == 0:
                raise InvalidInput("scope", "A scope tuple needs at least one part.")
            parts = []
            for part in scope:
                if not isinstance(part, str) or part == "":
                    raise InvalidInput("scope", "Every part of a scope tuple must be a non-empty string.")
                parts.append(quote(part, safe=""))
            key = ":".join(parts)
        size = len(key.encode())
    except UnicodeEncodeError:
        raise InvalidInput("scope", "A scope must be valid Unicode.") from None

    if key == "":
        raise InvalidInput("scope", "A scope cannot be empty.")
    if size > SCOPE_MAX_BYTES:
        raise InvalidInput("scope", f"A scope key is at most {SCOPE_MAX_BYTES} bytes.")
    return key
