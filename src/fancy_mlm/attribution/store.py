"""Where codes, scans, attributions and corrections live."""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime
from typing import Any, Protocol, TypeVar, runtime_checkable

from fancy_mlm._php import to_string
from fancy_mlm.attribution.errors import InvalidInput, SponsorImmutable
from fancy_mlm.attribution.types import (
    REVOKED,
    Attribution,
    ReferralCode,
    Scan,
    ScanAggregate,
    SponsorCorrection,
    StatRow,
    StatsFilter,
)

T = TypeVar("T")


class AttributionStore(Protocol):
    """The port to implement on your database.

    Store exactly what you are given. Never add an IP, a user agent or a raw
    session id.
    """

    def member_exists(self, member_id: str) -> bool: ...

    def sponsor_of(self, member_id: str) -> str | None: ...

    def assign_sponsor(self, member_id: str, sponsor_id: str) -> None:
        """Set the sponsor only while it is unset, atomically (`UPDATE ... WHERE sponsor_id IS NULL`).

        Otherwise raise `SponsorImmutable`, so two racing writers cannot both win.
        """
        ...

    def find_code(self, code: str) -> ReferralCode | None: ...

    def save_code(self, code: ReferralCode) -> ReferralCode: ...

    def revoke_code(self, code: str, at: datetime) -> bool: ...

    def latest_scan(self, code: str, session_hash: str) -> Scan | None:
        """The most recent recorded scan of this code by this session hash."""
        ...

    def save_scan(self, scan: Scan) -> Scan: ...

    def candidates_for_session(
        self, session_hash: str, start: datetime, end: datetime
    ) -> list[tuple[Scan, ReferralCode]]:
        """This session's scans in [start, end], each with its code, by `scanned_at` then insertion order."""
        ...

    def attribution_for(self, member_id: str) -> Attribution | None: ...

    def save_attribution_record(self, attribution: Attribution) -> None: ...

    def transaction(self, fn: Callable[[], T]) -> T: ...

    def stats(self, group_by: str, start: datetime, end: datetime, filter: StatsFilter | None = None) -> list[StatRow]:
        """Stats over [start, end), grouped by `code`, `scope` or `member`."""
        ...

    def prune_scans(self, before: datetime) -> int:
        """Delete scans older than `before`; return how many."""
        ...


@runtime_checkable
class SponsorCorrectionStore(Protocol):
    """Optional companion to `AttributionStore`, for stores that record audited corrections.

    There is no update or delete here, on purpose: audit rows are append-only.
    """

    def apply_sponsor_correction(self, correction: SponsorCorrection) -> SponsorCorrection:
        """Append the audit row and move the sponsor, atomically.

        If the sponsor is no longer `from_sponsor_id`, raise `SponsorImmutable`
        and write nothing.
        """
        ...

    def sponsor_corrections(self, member_id: str) -> list[SponsorCorrection]:
        """Every correction of this member, oldest first."""
        ...


def assert_group_by(group_by: str) -> None:
    if group_by not in ("code", "scope", "member"):
        raise InvalidInput("groupBy", f"Stats group by code, scope or member, not {group_by}.")


def merge_stats(scans: Mapping[str, ScanAggregate], signups: Mapping[str, int]) -> list[StatRow]:
    """Per-key scan counts and signup counts, as one list of rows sorted by key."""
    empty: ScanAggregate = {"scans": 0, "sessions": 0}
    rows = []
    # Python orders text by code point, which is also UTF-8 byte order.
    for key in sorted({*scans, *signups}):
        found = scans.get(key, empty)
        rows.append(StatRow(key, found["scans"], found["sessions"], signups.get(key, 0)))
    return rows


class ArrayAttributionStore:
    """In memory, for tests and small hosts. Implements both store protocols.

    A lock makes each write, and each `transaction`, safe from other threads.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._members: dict[str, str | None] = {}
        self._codes: dict[str, ReferralCode] = {}
        self._scans: list[Scan] = []
        self._attributions: dict[str, Attribution] = {}
        self._corrections: list[SponsorCorrection] = []
        self._next_scan_id = 1

    def add_member(self, member_id: str, sponsor_id: str | None = None) -> ArrayAttributionStore:
        with self._lock:
            self._members[member_id] = sponsor_id
        return self

    def scan_count(self) -> int:
        return len(self._scans)

    def member_exists(self, member_id: str) -> bool:
        return member_id in self._members

    def sponsor_of(self, member_id: str) -> str | None:
        return self._members.get(member_id)

    def assign_sponsor(self, member_id: str, sponsor_id: str) -> None:
        with self._lock:
            current = self._members.get(member_id)
            if current is not None and current != sponsor_id:
                raise SponsorImmutable.for_member(member_id, current, sponsor_id)
            self._members[member_id] = sponsor_id

    def find_code(self, code: str) -> ReferralCode | None:
        return self._codes.get(code)

    def save_code(self, code: ReferralCode) -> ReferralCode:
        with self._lock:
            if code.code in self._codes:
                raise InvalidInput("code", "That code already exists.")
            self._codes[code.code] = code
        return code

    def revoke_code(self, code: str, at: datetime) -> bool:
        with self._lock:
            existing = self._codes.get(code)
            if existing is None:
                return False
            self._codes[code] = replace(existing, status=REVOKED)
        return True

    def latest_scan(self, code: str, session_hash: str) -> Scan | None:
        latest: Scan | None = None
        for scan in list(self._scans):
            if (
                scan.code == code
                and scan.session_hash == session_hash
                and (latest is None or scan.scanned_at >= latest.scanned_at)
            ):
                latest = scan
        return latest

    def save_scan(self, scan: Scan) -> Scan:
        with self._lock:
            saved = replace(scan, id=str(self._next_scan_id))
            self._next_scan_id += 1
            self._scans.append(saved)
        return saved

    def candidates_for_session(
        self, session_hash: str, start: datetime, end: datetime
    ) -> list[tuple[Scan, ReferralCode]]:
        found = [
            (scan, self._codes[scan.code])
            for scan in list(self._scans)
            if scan.session_hash == session_hash and start <= scan.scanned_at <= end and scan.code in self._codes
        ]
        return sorted(found, key=lambda pair: pair[0].scanned_at)

    def attribution_for(self, member_id: str) -> Attribution | None:
        return self._attributions.get(member_id)

    def save_attribution_record(self, attribution: Attribution) -> None:
        with self._lock:
            existing = self._attributions.get(attribution.member_id)
            if existing is not None:
                raise SponsorImmutable.for_member(
                    attribution.member_id, existing.sponsor_member_id, attribution.sponsor_member_id
                )
            self._attributions[attribution.member_id] = attribution

    def apply_sponsor_correction(self, correction: SponsorCorrection) -> SponsorCorrection:
        with self._lock:
            current = self._members.get(correction.member_id)
            if current != correction.from_sponsor_id:
                raise SponsorImmutable.for_member(correction.member_id, current, correction.to_sponsor_id)
            saved = replace(correction, id=str(len(self._corrections) + 1))
            self._corrections.append(saved)
            self._members[correction.member_id] = correction.to_sponsor_id
        return saved

    def sponsor_corrections(self, member_id: str) -> list[SponsorCorrection]:
        return [c for c in list(self._corrections) if c.member_id == member_id]

    def transaction(self, fn: Callable[[], T]) -> T:
        """Run `fn`; if it raises, put members, attributions and corrections back as they were."""
        with self._lock:
            before = (dict(self._members), dict(self._attributions), list(self._corrections))
            try:
                return fn()
            except BaseException:
                self._members, self._attributions, self._corrections = before
                raise

    def stats(self, group_by: str, start: datetime, end: datetime, filter: StatsFilter | None = None) -> list[StatRow]:
        assert_group_by(group_by)
        wanted: Mapping[str, Any] = filter or {}

        def key_of(when: datetime, code: str, scope: str, member: str) -> str | None:
            """The row this record counts under, or None when it is outside the question."""
            if not start <= when < end:
                return None
            if wanted.get("code") is not None and wanted["code"] != code:
                return None
            if wanted.get("scope") is not None and wanted["scope"] != scope:
                return None
            if wanted.get("member") is not None and to_string(wanted["member"]) != member:
                return None
            return {"code": code, "scope": scope, "member": member}[group_by]

        scans: dict[str, ScanAggregate] = {}
        seen: set[tuple[str, str]] = set()
        for scan in list(self._scans):
            key = key_of(scan.scanned_at, scan.code, scan.scope, scan.member_id)
            if key is None:
                continue
            aggregate = scans.setdefault(key, {"scans": 0, "sessions": 0})
            aggregate["scans"] += 1
            if (key, scan.session_hash) not in seen:
                seen.add((key, scan.session_hash))
                aggregate["sessions"] += 1

        signups: dict[str, int] = {}
        for a in list(self._attributions.values()):
            key = key_of(a.attributed_at, a.code, a.scope, a.sponsor_member_id)
            if key is not None:
                signups[key] = signups.get(key, 0) + 1

        return merge_stats(scans, signups)

    def prune_scans(self, before: datetime) -> int:
        with self._lock:
            kept = [scan for scan in self._scans if scan.scanned_at >= before]
            deleted = len(self._scans) - len(kept)
            self._scans = kept
        return deleted
