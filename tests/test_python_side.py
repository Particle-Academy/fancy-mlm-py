"""What the fixtures cannot say: randomness, time zones, threads and Python's own traps."""

from __future__ import annotations

import json
import math
import threading
from collections import Counter
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

import fancy_mlm
from fancy_mlm import (
    CODE_ALPHABET,
    ArrayAttributionStore,
    ArrayMemberRepository,
    Attribution,
    AttributionPolicy,
    CollectingRewardSink,
    CompensationPlan,
    CorrectionUnauthorized,
    InvalidInput,
    Member,
    MemberRepository,
    ReferralCode,
    ReferralEngine,
    ReferralProgram,
    RewardSink,
    Scan,
    SessionHasher,
    SponsorCorrection,
    SponsorCorrectionRequest,
    SponsorCorrectionStore,
    SponsorImmutable,
    Tier,
    UnknownMember,
    generate_code,
    normalize_code,
    scope_key,
)

AT = datetime(2026, 11, 4, 12, tzinfo=UTC)
NAIVE = datetime(2026, 11, 4, 12)


def build(*members: str, **options: Any) -> tuple[ArrayAttributionStore, ReferralProgram]:
    store = ArrayAttributionStore()
    for member in members:
        store.add_member(member)
    return store, ReferralProgram(store, SessionHasher("test-key"), clock=lambda: AT, **options)


# --- codes ---


def test_codes_use_the_whole_alphabet_and_do_not_repeat() -> None:
    codes = [generate_code() for _ in range(2000)]
    assert len(set(codes)) == 2000
    assert all(len(code) == 16 and normalize_code(code) == code for code in codes)
    seen = Counter("".join(codes))
    assert set(seen) == set(CODE_ALPHABET)
    # 32000 letters over 32 is 1000 each; an uneven mapping would double or empty some
    assert all(700 < count < 1300 for count in seen.values())


def test_issue_code() -> None:
    store, program = build("1")
    expires = datetime(2027, 1, 1, tzinfo=UTC)
    first = program.issue_code("1", "x")
    second = program.issue_code("1", ("team", "north"), expires)
    assert first != second
    assert (second.scope, second.expires_at, second.created_at, second.status) == ("team:north", expires, AT, "active")
    assert store.find_code(second.code) == second
    with pytest.raises(UnknownMember, match="no member 9"):
        program.issue_code("9", "x")


def test_issue_code_gives_up_when_every_code_is_taken() -> None:
    class Taken(ArrayAttributionStore):
        asked = 0

        def find_code(self, code: str) -> ReferralCode | None:
            self.asked += 1
            return ReferralCode(code, "1", "x")

    store = Taken()
    store.add_member("1")
    with pytest.raises(InvalidInput, match="unused referral code"):
        ReferralProgram(store, SessionHasher("k")).issue_code("1", "x")
    assert store.asked == 5


def test_a_code_cannot_be_saved_twice() -> None:
    store = ArrayAttributionStore()
    store.save_code(ReferralCode("a" * 12, "1", "x"))
    with pytest.raises(InvalidInput, match="already exists"):
        store.save_code(ReferralCode("a" * 12, "2", "x"))
    found = store.find_code("a" * 12)
    assert found is not None and found.member_id == "1"


# --- time ---


@pytest.mark.parametrize(
    ("field", "call"),
    [
        ("at", lambda p: p.record_scan("a" * 12, "s", at=NAIVE)),
        ("at", lambda p: p.attribute_signup("1", "s", NAIVE)),
        ("expiresAt", lambda p: p.issue_code("1", "x", NAIVE)),
        ("start", lambda p: p.stats("code", NAIVE, AT)),
        ("end", lambda p: p.stats("code", AT, NAIVE)),
        ("now", lambda p: p.prune_scans(10**9, NAIVE)),
    ],
)
def test_a_datetime_without_a_time_zone_is_refused(field: str, call: Any) -> None:
    _, program = build("1")
    with pytest.raises(InvalidInput, match="needs a time zone") as refused:
        call(program)
    assert refused.value.field == field


def test_time_zones_are_the_same_instant() -> None:
    store, program = build("a", "new")
    code = program.issue_code("a", "x").code
    india = timezone(timedelta(hours=5, minutes=30))
    program.record_scan(code, "s", at=(AT - timedelta(seconds=1)).astimezone(india))
    assert program.attribute_signup("new", "s", AT).sponsor_member_id == "a"
    assert store.sponsor_of("new") == "a"


def test_windows_and_retentions_longer_than_the_calendar() -> None:
    store, program = build("a", "new", policy=AttributionPolicy(window_seconds=10**15))
    program.record_scan(program.issue_code("a", "x").code, "s")
    assert program.attribute_signup("new", "s").attributed
    assert program.prune_scans(10**15) == 0
    assert store.scan_count() == 1


def test_the_default_clock_is_aware() -> None:
    store = ArrayAttributionStore().add_member("1")
    created = ReferralProgram(store, SessionHasher("k")).issue_code("1", "x").created_at
    assert created is not None and created.utcoffset() == timedelta(0)


# --- privacy ---


def test_a_scan_never_holds_the_session_id() -> None:
    _, program = build("1")
    scan = program.record_scan(program.issue_code("1", "x").code, "raw-session-id", {"campaign": "spring"}).scan
    assert scan is not None and scan.context == {"campaign": "spring"}
    assert "raw-session-id" not in repr(scan)


def test_the_key_never_shows() -> None:
    hasher = SessionHasher("super-secret")
    assert "super-secret" not in repr(hasher) + str(hasher)
    assert not hasattr(hasher, "__dict__")


def test_a_key_can_be_bytes_and_an_undecodable_session_hashes_its_bytes() -> None:
    assert SessionHasher(b"k").hash("s") == SessionHasher("k").hash("s")
    with pytest.raises(InvalidInput):
        SessionHasher(b"")
    undecodable = b"\xff\xfe".decode("utf-8", "surrogateescape")
    assert len(SessionHasher("k").hash(undecodable)) == 64
    with pytest.raises(InvalidInput) as refused:
        SessionHasher("k").hash("\ud800")
    assert refused.value.field == "sessionId"


def test_context_is_copied() -> None:
    _, program = build("1")
    context = {"tags": ["a"]}
    scan = program.record_scan(program.issue_code("1", "x").code, "s", context).scan
    context["tags"].append("b")
    assert scan is not None and scan.context == {"tags": ["a"]}


def _nested(depth: int) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for _ in range(depth - 1):
        out = {"k": out}
    return out


def test_context_must_be_json() -> None:
    _, program = build("1")
    loop: dict[str, Any] = {}
    loop["me"] = loop
    for bad in ({"x": object()}, {"x": math.nan}, {"x": math.inf}, {"x": "\ud800"}, {"x": {1}}, loop, _nested(513)):
        with pytest.raises(InvalidInput, match="must be JSON-encodable") as refused:
            program.record_scan("nope", "s", bad)
        assert refused.value.field == "context"
    assert program.record_scan("nope", "s", _nested(512)).status == "unknown_code"


# --- text that has no UTF-8 form ---


def test_lone_surrogates_are_refused() -> None:
    _, program = build("a", "b", authorize_correction=lambda request: True)
    for bad in ("\ud800", ["\ud800"]):
        with pytest.raises(InvalidInput) as refused:
            scope_key(bad)
        assert refused.value.field == "scope"
    for reason, actor, field in (("x\ud800", "admin", "reason"), ("x", "admin\udc00", "actorId")):
        with pytest.raises(InvalidInput) as refused:
            program.correct_sponsor("a", "b", reason, actor)
        assert refused.value.field == field
    assert normalize_code("\ud800" * 12) is None


# --- corrections ---


def test_a_correction_is_stamped_and_the_authorizer_sees_the_whole_request() -> None:
    asked: list[SponsorCorrectionRequest] = []

    def authorize(request: SponsorCorrectionRequest) -> bool:
        asked.append(request)
        return True

    store, program = build("a", "b", authorize_correction=authorize)
    store.add_member("m", "a")
    row = program.correct_sponsor("m", "b", " ticket 1 ", "admin")
    assert row == SponsorCorrection("1", "m", "a", "b", "ticket 1", "admin", AT)
    assert asked == [SponsorCorrectionRequest("m", "b", "ticket 1", "admin")]
    assert program.sponsor_corrections("m") == [row]


@pytest.mark.filterwarnings("ignore:coroutine")
def test_an_async_authorizer_authorizes_nothing() -> None:
    async def authorize(request: SponsorCorrectionRequest) -> bool:
        return True

    store, program = build("a", "b", authorize_correction=authorize)
    store.add_member("m", "a")
    with pytest.raises(CorrectionUnauthorized):
        program.correct_sponsor("m", "b", "ticket", "admin")
    assert store.sponsor_of("m") == "a"


def test_an_authorizer_that_raises_aborts() -> None:
    def authorize(request: SponsorCorrectionRequest) -> bool:
        raise LookupError("policy down")

    store, program = build("a", "b", authorize_correction=authorize)
    store.add_member("m", "a")
    with pytest.raises(LookupError):
        program.correct_sponsor("m", "b", "ticket", "admin")
    assert store.sponsor_of("m") == "a"


def test_a_store_without_corrections_still_does_everything_else() -> None:
    inner = ArrayAttributionStore().add_member("a").add_member("m")

    class Plain:
        def __getattr__(self, name: str) -> Any:
            if "correction" in name:
                raise AttributeError(name)
            return getattr(inner, name)

    program = ReferralProgram(Plain(), SessionHasher("k"), authorize_correction=lambda request: True)
    program.assign_sponsor("m", "a")
    assert program.sponsor_corrections("m") == []
    with pytest.raises(TypeError, match="SponsorCorrectionStore"):
        program.correct_sponsor("m", "a", "ticket", "admin")


# --- the in-memory store ---


def test_the_store_itself_keeps_a_sponsor_permanent() -> None:
    store = ArrayAttributionStore().add_member("m", "a")
    with pytest.raises(SponsorImmutable):
        store.assign_sponsor("m", "b")
    stale = SponsorCorrection(None, "m", "b", "c", "r", "admin", AT)
    with pytest.raises(SponsorImmutable):
        store.apply_sponsor_correction(stale)
    assert (store.sponsor_of("m"), store.sponsor_corrections("m")) == ("a", [])

    record = Attribution("m", "a", "c", "x", None, "first_touch", AT)
    store.save_attribution_record(record)
    with pytest.raises(SponsorImmutable):
        store.save_attribution_record(record)


def test_a_failed_transaction_leaves_nothing_behind() -> None:
    store = ArrayAttributionStore().add_member("m").add_member("n", "a")

    def work() -> None:
        store.assign_sponsor("m", "a")
        store.save_attribution_record(Attribution("m", "a", "c", "x", None, "first_touch", AT))
        store.apply_sponsor_correction(SponsorCorrection(None, "n", "a", "b", "r", "admin", AT))
        raise LookupError

    with pytest.raises(LookupError):
        store.transaction(work)
    assert (store.sponsor_of("m"), store.sponsor_of("n")) == (None, "a")
    assert store.attribution_for("m") is None
    assert store.sponsor_corrections("n") == []


def test_racing_threads_cannot_both_set_a_sponsor() -> None:
    for _ in range(30):
        store = ArrayAttributionStore().add_member("m")
        gate = threading.Barrier(8)
        won: list[str] = []

        def race(name: str, store: Any = store, gate: Any = gate, won: list[str] = won) -> None:
            gate.wait()
            try:
                store.assign_sponsor("m", name)
                won.append(name)
            except SponsorImmutable:
                pass

        threads = [threading.Thread(target=race, args=(f"s{i}",)) for i in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert won == [store.sponsor_of("m")]


# --- rewards ---


def test_each_reward_has_its_own_context() -> None:
    members = ArrayMemberRepository([Member("o", "a"), Member("a", "b")]).add(Member("b"))
    plan = CompensationPlan("m", [1, 1])
    first, second = ReferralEngine(plan, members, CollectingRewardSink()).distribute("o", 10, {"sale": 1})
    assert first.context is not second.context
    assert type(first.amount) is float


def test_nothing_is_paid_when_nothing_is_due() -> None:
    sink = CollectingRewardSink()
    engine = ReferralEngine(CompensationPlan("m", [1.0]), ArrayMemberRepository([Member("o", "a"), Member("a")]), sink)
    assert engine.distribute("ghost", 10.0) == engine.distribute("o", 0.0) == engine.distribute("o", -1.0) == []
    assert sink.paid == []


def test_a_plan_survives_json() -> None:
    plan = CompensationPlan("m", [1.0, 0.1], {"gold": Tier("gold", 1.5, "Gold")}, False, "gold", "matrix", 4)
    assert CompensationPlan.from_array(json.loads(json.dumps(plan.to_array()))) == plan


def test_a_wrong_shape_is_refused_rather_than_written_as_text() -> None:
    with pytest.raises(TypeError):
        CompensationPlan.from_array({"metric": ["a"]})
    with pytest.raises(TypeError):
        AttributionPolicy.from_array({"model": {"a": 1}})


# --- the package ---


def test_the_in_memory_classes_fit_the_protocols() -> None:
    assert isinstance(ArrayMemberRepository(), MemberRepository)
    assert isinstance(CollectingRewardSink(), RewardSink)
    assert isinstance(ArrayAttributionStore(), SponsorCorrectionStore)


def test_corrections_offer_no_update_or_delete() -> None:
    names = [*dir(ArrayAttributionStore), *dir(ReferralProgram)]
    assert not [n for n in names if "correction" in n and any(w in n for w in ("update", "delete", "remove", "prune"))]


def test_records_cannot_be_changed() -> None:
    scan = Scan("1", "c", "m", "x", "h", AT)
    with pytest.raises(AttributeError):
        scan.member_id = "other"  # type: ignore[misc]


def test_everything_exported_exists() -> None:
    assert all(hasattr(fancy_mlm, name) for name in fancy_mlm.__all__)
