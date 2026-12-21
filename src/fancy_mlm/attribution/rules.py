"""The pure rules: which scan sponsors a signup, and which sponsor a member may have.

No storage and no clock.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime

from fancy_mlm._time import aware, seconds
from fancy_mlm.attribution.errors import SelfReferral, SponsorCycle, SponsorImmutable
from fancy_mlm.attribution.types import (
    ACTIVE,
    LAST_TOUCH,
    AttributionDecision,
    AttributionPolicy,
    ReferralCode,
    Scan,
)

SponsorLookup = Callable[[str], str | None]
"""A member id to its sponsor's id, or None."""


def code_usable_at(code: ReferralCode, at: datetime) -> bool:
    """Active, and either no expiry or `at` strictly before it."""
    aware(at, "at")
    return code.status == ACTIVE and (code.expires_at is None or at < aware(code.expires_at, "expiresAt"))


def would_cycle(member_id: str, sponsor_id: str, sponsor_of: SponsorLookup) -> bool:
    """True when `member_id` is `sponsor_id` or sits above it, so sponsoring would close a loop.

    Ends on a loop that was already in the data.
    """
    seen: set[str] = set()
    cursor: str | None = sponsor_id
    while cursor is not None and cursor not in seen:
        if cursor == member_id:
            return True
        seen.add(cursor)
        cursor = sponsor_of(cursor)
    return False


def assert_sponsor_assignable(member_id: str, sponsor_id: str, current: str | None, sponsor_of: SponsorLookup) -> bool:
    """Raise unless `sponsor_id` may become the member's sponsor. False when it already is."""
    if current is not None:
        if current == sponsor_id:
            return False
        raise SponsorImmutable.for_member(member_id, current, sponsor_id)
    if member_id == sponsor_id:
        raise SelfReferral.for_member(member_id)
    if would_cycle(member_id, sponsor_id, sponsor_of):
        raise SponsorCycle.for_member(member_id, sponsor_id)
    return True


def decide_attribution(
    candidates: Iterable[tuple[Scan, ReferralCode]],
    member_id: str,
    signup_at: datetime,
    policy: AttributionPolicy,
    sponsor_of: SponsorLookup,
) -> AttributionDecision:
    """Given a session's scans, who sponsors the member signing up?

    - A scan counts from `window_seconds` before the signup up to it, both ends
      included, in whole seconds.
    - Its code must be usable at SIGNUP. One revoked since the scan counts for nothing.
    - The first eligible scan in policy order wins. Scans in the same second keep
      store order, so last touch takes the later stored one.
    - With nothing eligible, the reason is the first scan's in policy order.
    """
    signup = seconds(aware(signup_at, "signupAt"))
    earliest = signup - policy.window_seconds

    in_window = [
        (when, scan, code)
        for scan, code in candidates
        if earliest <= (when := seconds(aware(scan.scanned_at, "scannedAt"))) <= signup
    ]
    in_window.sort(key=lambda entry: entry[0])
    if policy.model == LAST_TOUCH:
        in_window.reverse()

    first_rejection: str | None = None
    for _, scan, code in in_window:
        rejection = _rejection(code, member_id, signup_at, sponsor_of)
        if rejection is None:
            return AttributionDecision(True, "attributed", code.member_id, code.code, code.scope, scan.id)
        first_rejection = first_rejection or rejection
    return AttributionDecision(False, first_rejection or "no_scan")


def _rejection(code: ReferralCode, member_id: str, signup_at: datetime, sponsor_of: SponsorLookup) -> str | None:
    if not code_usable_at(code, signup_at):
        return "code_inactive"
    if code.member_id == member_id:
        return "self_referral"
    if would_cycle(member_id, code.member_id, sponsor_of):
        return "cycle"
    return None
