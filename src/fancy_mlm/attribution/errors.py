"""What a refusal looks like.

`InvalidInput` is a bad argument; everything under `AttributionError` is a
sponsor assignment the rules do not allow.
"""

from __future__ import annotations


class InvalidInput(ValueError):
    """A refused input. `field` names what was wrong, with the same names in Python, PHP and Node."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(field, message)
        self.field = field
        self.message = message

    def __str__(self) -> str:
        return self.message


class AttributionError(RuntimeError):
    """Base for every refused sponsor assignment."""


class SponsorImmutable(AttributionError):
    """A sponsor is set once, then never changed or cleared (except by an audited correction)."""

    @classmethod
    def for_member(cls, member_id: str, current: str | None, attempted: str | None) -> SponsorImmutable:
        return cls(
            f"fancy-mlm: sponsor_id is permanent. Member {member_id} is sponsored by "
            f"{'null' if current is None else current}; refusing to change it to "
            f"{'null' if attempted is None else attempted}."
        )


class SelfReferral(AttributionError):
    @classmethod
    def for_member(cls, member_id: str) -> SelfReferral:
        return cls(f"fancy-mlm: member {member_id} cannot sponsor themselves.")


class SponsorCycle(AttributionError):
    @classmethod
    def for_member(cls, member_id: str, sponsor_id: str) -> SponsorCycle:
        return cls(f"fancy-mlm: {sponsor_id} is already in {member_id}'s downline; sponsoring would create a cycle.")


class UnknownMember(AttributionError):
    @classmethod
    def for_member(cls, member_id: str) -> UnknownMember:
        return cls(f"fancy-mlm: no member {member_id}.")


class CorrectionUnauthorized(AttributionError):
    """No authorizer is configured (the default), or it returned anything other than True."""

    @classmethod
    def for_member(cls, member_id: str) -> CorrectionUnauthorized:
        return cls(f"fancy-mlm: not authorized to correct the sponsor of member {member_id}.")
