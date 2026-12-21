"""The records the attribution half works with. All frozen: a store hands them out safely."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final, TypedDict

from fancy_mlm._php import pick, to_int, to_string
from fancy_mlm.attribution.errors import InvalidInput

FIRST_TOUCH: Final = "first_touch"
LAST_TOUCH: Final = "last_touch"

ACTIVE: Final = "active"
REVOKED: Final = "revoked"


@dataclass(frozen=True, slots=True)
class AttributionPolicy:
    """How a signup is matched to a scan.

    First touch by default: the sponsor is permanent, so the first introduction
    wins and a later link cannot take a member someone else brought in.
    """

    model: str = FIRST_TOUCH
    window_seconds: int = 30 * 86400
    dedupe_seconds: int = 1800

    def __post_init__(self) -> None:
        if self.model not in (FIRST_TOUCH, LAST_TOUCH):
            raise InvalidInput("model", f"Attribution model must be first_touch or last_touch, not {self.model}.")
        if self.window_seconds <= 0:
            raise InvalidInput("windowSeconds", "The attribution window must be positive.")
        if self.dedupe_seconds < 0:
            raise InvalidInput("dedupeSeconds", "The dedupe window cannot be negative.")

    @classmethod
    def from_array(cls, data: Mapping[str, Any]) -> AttributionPolicy:
        """From a config with the shared keys: `model`, `windowSeconds`, `dedupeSeconds`."""
        return cls(
            to_string(pick(data, "model", FIRST_TOUCH)),
            to_int(pick(data, "windowSeconds", 30 * 86400)),
            to_int(pick(data, "dedupeSeconds", 1800)),
        )


@dataclass(frozen=True, slots=True)
class ReferralCode:
    """A code owned by one member, in one scope. The URL it travels in is yours."""

    code: str
    member_id: str
    scope: str
    status: str = ACTIVE
    expires_at: datetime | None = None
    created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Scan:
    """One recorded scan or click.

    Holds the keyed hash of the session, never the session id, and never an IP
    or a user agent. `context` is only what the host passed.
    """

    id: str | None
    code: str
    member_id: str
    scope: str
    session_hash: str
    scanned_at: datetime
    context: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ScanResult:
    """`status` is recorded, duplicate, code_inactive or unknown_code.

    `scan` is the stored scan or, for a duplicate, the earlier one.
    """

    status: str
    scan: Scan | None = None


@dataclass(frozen=True, slots=True)
class Attribution:
    """Which scan made a member's sponsor. One per member, ever."""

    member_id: str
    sponsor_member_id: str
    code: str
    scope: str
    scan_id: str | None
    model: str
    attributed_at: datetime


@dataclass(frozen=True, slots=True)
class AttributionDecision:
    """The outcome of matching a signup to a scan.

    `reason` is attributed, already_attributed, already_sponsored, no_scan,
    code_inactive, self_referral or cycle.
    """

    attributed: bool
    reason: str
    sponsor_member_id: str | None = None
    code: str | None = None
    scope: str | None = None
    scan_id: str | None = None

    def to_array(self) -> dict[str, Any]:
        """The camelCase shape the PHP and Node packages use."""
        return {
            "attributed": self.attributed,
            "reason": self.reason,
            "sponsorMemberId": self.sponsor_member_id,
            "code": self.code,
            "scope": self.scope,
            "scanId": self.scan_id,
        }


class StatsFilter(TypedDict, total=False):
    code: str
    scope: str
    member: str


class ScanAggregate(TypedDict):
    """Scans and distinct sessions for one key: what a database store counts for `merge_stats`."""

    scans: int
    sessions: int


@dataclass(frozen=True, slots=True)
class StatRow:
    """Referral stats for one key over a range."""

    key: str
    scans: int
    unique_sessions: int
    signups: int

    @property
    def conversion_rate(self) -> float:
        """Signups per unique session, 0.0 with no sessions.

        It can exceed 1: a signup in the range may come from a scan before it.
        """
        return self.signups / self.unique_sessions if self.unique_sessions > 0 else 0.0

    def to_array(self) -> dict[str, Any]:
        """The camelCase shape the PHP and Node packages use."""
        return {
            "key": self.key,
            "scans": self.scans,
            "uniqueSessions": self.unique_sessions,
            "signups": self.signups,
            "conversionRate": self.conversion_rate,
        }


@dataclass(frozen=True, slots=True)
class SponsorCorrection:
    """One audited correction: whose sponsor, from what, to what, who, when and why. Append-only."""

    id: str | None
    member_id: str
    from_sponsor_id: str
    to_sponsor_id: str
    reason: str
    actor_id: str
    corrected_at: datetime


@dataclass(frozen=True, slots=True)
class SponsorCorrectionRequest:
    """What your authorizer is asked. The reason is trimmed and checked; nothing says the members exist."""

    member_id: str
    to_sponsor_id: str
    reason: str
    actor_id: str


SponsorCorrectionAuthorizer = Callable[[SponsorCorrectionRequest], bool]
"""Decides a correction. Only exactly `True` authorizes."""
