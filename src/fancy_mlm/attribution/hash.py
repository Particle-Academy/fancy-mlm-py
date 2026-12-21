"""The only form a session id is ever stored in."""

from __future__ import annotations

import hashlib
import hmac

from fancy_mlm.attribution.errors import InvalidInput


class SessionHasher:
    """HMAC-SHA256 of a session id under a secret key, as lowercase hex.

    Keyed, so a leaked scans table cannot be reversed by hashing candidate ids.
    There is no unkeyed mode. The key never shows in `repr()`.
    """

    __slots__ = ("__key",)

    def __init__(self, key: str | bytes) -> None:
        secret = key.encode() if isinstance(key, str) else bytes(key)
        if secret == b"":
            raise InvalidInput(
                "key", "The session hash key cannot be empty: an unkeyed hash is reversible by dictionary."
            )
        self.__key = secret

    def hash(self, session_id: str) -> str:
        if session_id == "":
            raise InvalidInput("sessionId", "A session id cannot be empty.")
        try:
            # surrogateescape: a cookie value Python could not decode still hashes its original bytes
            message = session_id.encode("utf-8", "surrogateescape")
        except UnicodeEncodeError:
            raise InvalidInput("sessionId", "The session id must be valid Unicode.") from None
        return hmac.new(self.__key, message, hashlib.sha256).hexdigest()

    def __repr__(self) -> str:
        return "SessionHasher(key='[redacted]')"
