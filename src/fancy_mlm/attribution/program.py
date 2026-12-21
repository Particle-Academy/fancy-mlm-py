"""Referral codes, scan logging, attribution, corrections and stats, over a store."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from fancy_mlm._time import aware, from_seconds, seconds
from fancy_mlm.attribution.codes import CODE_DEFAULT_LENGTH, generate_code, normalize_code
from fancy_mlm.attribution.correction import assert_correction_actor, normalize_correction_reason
from fancy_mlm.attribution.errors import (
    CorrectionUnauthorized,
    InvalidInput,
    SelfReferral,
    SponsorCycle,
    UnknownMember,
)
from fancy_mlm.attribution.hash import SessionHasher
from fancy_mlm.attribution.rules import assert_sponsor_assignable, code_usable_at, decide_attribution, would_cycle
from fancy_mlm.attribution.scope import scope_key
from fancy_mlm.attribution.store import AttributionStore, SponsorCorrectionStore, assert_group_by
from fancy_mlm.attribution.types import (
    ACTIVE,
    Attribution,
    AttributionDecision,
    AttributionPolicy,
    ReferralCode,
    Scan,
    ScanResult,
    SponsorCorrection,
    SponsorCorrectionAuthorizer,
    SponsorCorrectionRequest,
    StatRow,
    StatsFilter,
)

_ISSUE_ATTEMPTS = 5
_JSON_MAX_DEPTH = 512  # json_encode()'s default


class ReferralProgram:
    """Who introduced whom.

    A scan stores the code, its owner and scope, a keyed hash of the session id,
    the time, and the context you pass. Nothing else: this package never reads an
    IP or a user agent. Put either in `context` and your store holds personal
    data, with the retention that implies.

    Every `at`, `start` and `end` needs a time zone.
    """

    def __init__(
        self,
        store: AttributionStore,
        hasher: SessionHasher,
        policy: AttributionPolicy | None = None,
        clock: Callable[[], datetime] | None = None,
        code_length: int = CODE_DEFAULT_LENGTH,
        authorize_correction: SponsorCorrectionAuthorizer | None = None,
    ) -> None:
        self._store = store
        self._hasher = hasher
        self.policy = policy or AttributionPolicy()
        self._clock = clock or (lambda: datetime.now(UTC))
        self._code_length = code_length
        self._authorize_correction = authorize_correction

    def issue_code(
        self, member_id: str, scope: str | Sequence[str], expires_at: datetime | None = None
    ) -> ReferralCode:
        """A new code for a member, in a scope of your own: a string, or a tuple of strings."""
        if not self._store.member_exists(member_id):
            raise UnknownMember.for_member(member_id)
        key = scope_key(scope)
        if expires_at is not None:
            aware(expires_at, "expiresAt")
        for _ in range(_ISSUE_ATTEMPTS):
            code = generate_code(self._code_length)
            if self._store.find_code(code) is None:
                return self._store.save_code(ReferralCode(code, member_id, key, ACTIVE, expires_at, self._clock()))
        # 80 bits colliding five times running means the random source is broken.
        raise InvalidInput("code", "Could not generate an unused referral code.")

    def revoke_code(self, code: str) -> bool:
        """False when there is no such code."""
        normalized = normalize_code(code)
        return normalized is not None and self._store.revoke_code(normalized, self._clock())

    def record_scan(
        self, code: str, session_id: str, context: Mapping[str, Any] | None = None, at: datetime | None = None
    ) -> ScanResult:
        """Log a scan or click. A repeat inside the dedupe window is `duplicate` and is not stored."""
        when = self._clock() if at is None else aware(at, "at")
        stored_context = _json_copy(context or {})

        normalized = normalize_code(code)
        found = None if normalized is None else self._store.find_code(normalized)
        if found is None:
            return ScanResult("unknown_code")
        if not code_usable_at(found, when):
            return ScanResult("code_inactive")

        session_hash = self._hasher.hash(session_id)
        last = self._store.latest_scan(found.code, session_hash)
        if last is not None and seconds(last.scanned_at) > seconds(when) - self.policy.dedupe_seconds:
            return ScanResult("duplicate", last)

        scan = Scan(None, found.code, found.member_id, found.scope, session_hash, when, stored_context)
        return ScanResult("recorded", self._store.save_scan(scan))

    def attribute_signup(self, member_id: str, session_id: str, at: datetime | None = None) -> AttributionDecision:
        """Match a signup to the session's scans and, if one is eligible, set the sponsor for good.

        Safe to repeat: a second call returns the first result and changes nothing.
        """
        when = self._clock() if at is None else aware(at, "at")
        if not self._store.member_exists(member_id):
            raise UnknownMember.for_member(member_id)

        existing = self._store.attribution_for(member_id)
        if existing is not None:
            return AttributionDecision(
                True,
                "already_attributed",
                existing.sponsor_member_id,
                existing.code,
                existing.scope,
                existing.scan_id,
            )
        current = self._store.sponsor_of(member_id)
        if current is not None:
            return AttributionDecision(False, "already_sponsored", current)

        session_hash = self._hasher.hash(session_id)
        start = from_seconds(seconds(when) - self.policy.window_seconds)
        decision = decide_attribution(
            self._store.candidates_for_session(session_hash, start, when),
            member_id,
            when,
            self.policy,
            self._store.sponsor_of,
        )
        if decision.attributed:
            record = Attribution(
                member_id,
                str(decision.sponsor_member_id),
                str(decision.code),
                str(decision.scope),
                decision.scan_id,
                self.policy.model,
                when,
            )

            def write() -> None:
                self._store.assign_sponsor(member_id, record.sponsor_member_id)
                self._store.save_attribution_record(record)

            self._store.transaction(write)
        return decision

    def assign_sponsor(self, member_id: str, sponsor_id: str) -> None:
        """Set a sponsor directly, once. The same sponsor again is a no-op; any other is refused."""
        for one in (member_id, sponsor_id):
            if not self._store.member_exists(one):
                raise UnknownMember.for_member(one)
        current = self._store.sponsor_of(member_id)
        if assert_sponsor_assignable(member_id, sponsor_id, current, self._store.sponsor_of):
            self._store.assign_sponsor(member_id, sponsor_id)

    def correct_sponsor(self, member_id: str, to_sponsor_id: str, reason: str, actor_id: str) -> SponsorCorrection:
        """The audited override, and the only way to change a sponsor that is already set.

        Checks, in this order in every language: the reason, the actor,
        authorization (denied unless your authorizer returns exactly True), that
        both members exist, that there is a sponsor to correct, that the target
        differs, self-referral, and cycles. An unauthorized caller therefore
        learns nothing about which members exist.
        """
        store = self._store
        corrections = self._store
        if not isinstance(corrections, SponsorCorrectionStore):
            raise TypeError(
                "fancy-mlm: this AttributionStore cannot record sponsor corrections; implement SponsorCorrectionStore."
            )

        reason = normalize_correction_reason(reason)
        assert_correction_actor(actor_id)

        request = SponsorCorrectionRequest(member_id, to_sponsor_id, reason, actor_id)
        if self._authorize_correction is None or self._authorize_correction(request) is not True:
            raise CorrectionUnauthorized.for_member(member_id)

        def correct() -> SponsorCorrection:
            for one in (member_id, to_sponsor_id):
                if not store.member_exists(one):
                    raise UnknownMember.for_member(one)
            current = store.sponsor_of(member_id)
            if current is None:
                raise InvalidInput(
                    "memberId", f"Member {member_id} has no sponsor to correct; set one with assign_sponsor()."
                )
            if current == to_sponsor_id:
                raise InvalidInput("toSponsorId", f"Member {member_id} is already sponsored by {to_sponsor_id}.")
            if member_id == to_sponsor_id:
                raise SelfReferral.for_member(member_id)
            if would_cycle(member_id, to_sponsor_id, store.sponsor_of):
                raise SponsorCycle.for_member(member_id, to_sponsor_id)
            return corrections.apply_sponsor_correction(
                SponsorCorrection(None, member_id, current, to_sponsor_id, reason, actor_id, self._clock())
            )

        return store.transaction(correct)

    def sponsor_corrections(self, member_id: str) -> list[SponsorCorrection]:
        """Every audited correction of a member, oldest first."""
        store = self._store
        return store.sponsor_corrections(member_id) if isinstance(store, SponsorCorrectionStore) else []

    def stats(self, group_by: str, start: datetime, end: datetime, filter: StatsFilter | None = None) -> list[StatRow]:
        """Scans, unique sessions, signups and conversion over [start, end), by code, scope or member."""
        assert_group_by(group_by)
        return self._store.stats(group_by, aware(start, "start"), aware(end, "end"), filter)

    def prune_scans(self, retention_seconds: int, now: datetime | None = None) -> int:
        """Delete scans older than the retention; return how many.

        Refuses a retention shorter than the attribution window, which would
        quietly shorten the window instead.
        """
        if retention_seconds < self.policy.window_seconds:
            raise InvalidInput(
                "retention",
                f"Scan retention ({retention_seconds} s) is shorter than the attribution window "
                f"({self.policy.window_seconds} s); shorten the window first.",
            )
        when = self._clock() if now is None else aware(now, "now")
        return self._store.prune_scans(from_seconds(seconds(when) - retention_seconds))


def _json_copy(context: Mapping[str, Any]) -> dict[str, Any]:
    """The context as JSON holds it: checked, and detached from the caller's object."""
    try:
        text = json.dumps(dict(context), allow_nan=False, ensure_ascii=False)
        text.encode()
        copied: dict[str, Any] = json.loads(text)
    except (TypeError, ValueError, RecursionError) as error:
        raise InvalidInput("context", f"Scan context must be JSON-encodable: {error}") from None
    level: list[Any] = [copied]
    for _ in range(_JSON_MAX_DEPTH):
        level = [
            child
            for node in level
            for child in (node.values() if isinstance(node, dict) else node)
            if isinstance(child, (dict, list))
        ]
        if not level:
            return copied
    raise InvalidInput("context", "Scan context must be JSON-encodable: Maximum stack depth exceeded")
