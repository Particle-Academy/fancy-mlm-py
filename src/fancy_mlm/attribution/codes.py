"""Referral code generation and validation."""

from __future__ import annotations

import secrets
from typing import Final

from fancy_mlm._php import lower, trim
from fancy_mlm.attribution.errors import InvalidInput

CODE_ALPHABET: Final = "0123456789abcdefghjkmnpqrstvwxyz"
"""Digits and lowercase letters without i, l, o and u, so a code can be read aloud."""

CODE_DEFAULT_LENGTH: Final = 16
CODE_MIN_LENGTH: Final = 12
CODE_MAX_LENGTH: Final = 64

_LETTERS = frozenset(CODE_ALPHABET)


def generate_code(length: int = CODE_DEFAULT_LENGTH) -> str:
    """A code from the system's secure random source. The default 16 characters is 80 bits."""
    if not CODE_MIN_LENGTH <= length <= CODE_MAX_LENGTH:
        raise InvalidInput(
            "length",
            f"Referral codes are {CODE_MIN_LENGTH} to {CODE_MAX_LENGTH} characters; {length} is outside that.",
        )
    # 32 letters divide 256 evenly, so `& 31` favours none of them.
    return "".join(CODE_ALPHABET[byte & 31] for byte in secrets.token_bytes(length))


def normalize_code(code: str) -> str | None:
    """Trim and lowercase a code as typed or scanned; None when it is not a well-formed code."""
    normalized = lower(trim(code))
    if not CODE_MIN_LENGTH <= len(normalized) <= CODE_MAX_LENGTH:
        return None
    return normalized if _LETTERS.issuperset(normalized) else None
