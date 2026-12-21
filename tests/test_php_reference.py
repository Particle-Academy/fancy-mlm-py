"""Replay what the PHP package answered. See scripts/generate_fixtures.php.

Floats are compared by their IEEE 754 bits, so "nearly equal" is a failure: a
reward that differs in the last bit can round to a different whole number.
"""

from __future__ import annotations

import json
import math
import re
import struct
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from fancy_mlm import (
    ArrayAttributionStore,
    ArrayMemberRepository,
    AttributionError,
    AttributionPolicy,
    CollectingRewardSink,
    CompensationPlan,
    InvalidInput,
    Member,
    ReferralCode,
    ReferralEngine,
    ReferralProgram,
    RewardComputation,
    Scan,
    SessionHasher,
    StatRow,
    amount_as_int,
    assert_correction_actor,
    generate_code,
    merge_stats,
    normalize_code,
    normalize_correction_reason,
    scope_key,
    tree_for,
)

REFERENCE = json.loads((Path(__file__).parent / "fixtures" / "php-reference.json").read_text(encoding="utf-8"))
EXPECTED_COUNTS = {
    "plans": 179,
    "rounding": 592,
    "distribute": 420,
    "programs": 246,
    "scope": 42,
    "code": 155,
    "reason": 24,
    "actor": 24,
    "policy": 28,
    "session": 11,
    "codeLength": 7,
    "merge": 6,
}


def bits(value: float) -> str:
    return "nan" if math.isnan(value) else struct.pack(">d", value).hex()


def unbits(text: str) -> float:
    return math.nan if text == "nan" else struct.unpack(">d", bytes.fromhex(text))[0]


def attempt(fn: Any) -> dict[str, Any]:
    try:
        return {"value": fn()}
    except InvalidInput as refused:
        return {"error": "InvalidInput", "field": refused.field, "message": str(refused)}
    except AttributionError as refused:
        return {"error": type(refused).__name__, "message": str(refused)}


def test_the_reference_is_complete_and_says_where_it_came_from() -> None:
    counts = {key: len(REFERENCE[key]) for key in ("plans", "rounding", "distribute", "programs")}
    counts |= {key: len(rows) for key, rows in REFERENCE["text"].items()}
    assert counts == EXPECTED_COUNTS
    assert re.fullmatch(r"particle-academy/fancy-mlm@[0-9a-f]{40}", REFERENCE["reference"])


@pytest.mark.parametrize("row", REFERENCE["plans"], ids=lambda row: row["plan"][:70])
def test_plan(row: dict[str, Any]) -> None:
    plan = CompensationPlan.from_array(json.loads(row["plan"]))
    expected = row["expected"]
    array = plan.to_array()
    got = {
        "keys": list(array),
        "metric": array["metric"],
        "levelFactors": [bits(f) for f in array["levelFactors"]],
        "tiers": [[key, bits(tier["multiplier"]), tier["label"]] for key, tier in array["tiers"].items()],
        "compression": array["compression"],
        "defaultTier": array["defaultTier"],
        "tree": array["tree"],
        "width": array["width"],
        "levels": plan.levels(),
        "levelFactor": [[level, bits(plan.level_factor(level))] for level, _ in expected["levelFactor"]],
        "tierMultiplier": [[key, bits(plan.tier_multiplier(key))] for key, _ in expected["tierMultiplier"]],
        "treeKey": tree_for(plan).key,
        "frontlineCap": tree_for(plan).frontline_cap(plan),
    }
    assert got == expected
    assert got["compression"] is expected["compression"]


def as_int(reward: RewardComputation) -> int | None:
    """None for an amount that is refused, as the generator writes it."""
    try:
        return amount_as_int(reward)
    except ValueError:
        return None


def test_rounding() -> None:
    wrong = []
    for amount, expected in REFERENCE["rounding"]:
        got = as_int(RewardComputation("o", "r", 1, "m", 1.0, "default", 1.0, 1.0, unbits(amount)))
        if got != expected or type(got) is not type(expected):
            wrong.append((unbits(amount), got, expected))
    assert not wrong


@pytest.mark.parametrize("row", REFERENCE["distribute"], ids=range(len(REFERENCE["distribute"])))
def test_distribute(row: dict[str, Any]) -> None:
    sink = CollectingRewardSink()
    members = ArrayMemberRepository(Member(*member) for member in row["members"])
    engine = ReferralEngine(CompensationPlan.from_array(json.loads(row["plan"])), members, sink)
    rewards = engine.distribute(row["origin"], unbits(row["base"]), row["context"])

    got = []
    for reward in rewards:
        array = reward.to_array()
        for name in ("baseAmount", "tierMultiplier", "levelFactor", "amount"):
            array[name] = bits(array[name])
        got.append({**array, "asInt": as_int(reward)})
    assert got == row["expected"]
    assert sink.paid == rewards


TEXT = REFERENCE["text"]


@pytest.mark.parametrize(("scope", "expected"), TEXT["scope"], ids=range(len(TEXT["scope"])))
def test_scope(scope: Any, expected: dict[str, Any]) -> None:
    assert attempt(lambda: scope_key(scope)) == expected


@pytest.mark.parametrize(("code", "expected"), TEXT["code"], ids=range(len(TEXT["code"])))
def test_code(code: str, expected: str | None) -> None:
    assert normalize_code(code) == expected


@pytest.mark.parametrize(("text", "expected"), TEXT["reason"], ids=range(len(TEXT["reason"])))
def test_reason(text: str, expected: dict[str, Any]) -> None:
    assert attempt(lambda: normalize_correction_reason(text)) == expected


@pytest.mark.parametrize(("text", "expected"), TEXT["actor"], ids=range(len(TEXT["actor"])))
def test_actor(text: str, expected: dict[str, Any]) -> None:
    assert attempt(lambda: assert_correction_actor(text)) == expected


@pytest.mark.parametrize(("data", "expected"), TEXT["policy"], ids=[row[0] for row in TEXT["policy"]])
def test_policy(data: str, expected: dict[str, Any]) -> None:
    def build() -> list[Any]:
        policy = AttributionPolicy.from_array(json.loads(data))
        return [policy.model, policy.window_seconds, policy.dedupe_seconds]

    assert attempt(build) == expected


@pytest.mark.parametrize(("pair", "expected"), TEXT["session"], ids=range(len(TEXT["session"])))
def test_session_hash(pair: list[str], expected: dict[str, Any]) -> None:
    assert attempt(lambda: SessionHasher(pair[0]).hash(pair[1])) == expected


@pytest.mark.parametrize(("length", "expected"), TEXT["codeLength"])
def test_code_length(length: int, expected: dict[str, Any]) -> None:
    assert attempt(lambda: len(generate_code(length))) == expected


def _stat(row: StatRow) -> dict[str, Any]:
    array = row.to_array()
    return {**array, "conversionRate": bits(array["conversionRate"])}


@pytest.mark.parametrize(("given", "expected"), TEXT["merge"], ids=range(len(TEXT["merge"])))
def test_merge_stats(given: list[Any], expected: list[Any]) -> None:
    scans = {key: {"scans": counts[0], "sessions": counts[1]} for key, counts in given[0].items()}
    assert [_stat(row) for row in merge_stats(scans, given[1])] == expected


def _when(at: datetime) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")


def _scan(scan: Scan | None) -> list[Any] | None:
    if scan is None:
        return None
    return [
        scan.id,
        scan.code,
        scan.member_id,
        scan.scope,
        scan.session_hash,
        _when(scan.scanned_at),
        dict(scan.context),
    ]


def _step(program: ReferralProgram, step: list[Any]) -> Any:
    at = datetime.fromisoformat
    match step:
        case ["scan", code, session, context, when]:
            result = program.record_scan(code, session, context, at(when))
            return [result.status, _scan(result.scan)]
        case ["signup", member, session, when]:
            return program.attribute_signup(member, session, at(when)).to_array()
        case ["assign", member, sponsor]:
            return program.assign_sponsor(member, sponsor)
        case ["correct", member, sponsor, reason, actor]:
            c = program.correct_sponsor(member, sponsor, reason, actor)
            return [
                c.id,
                c.member_id,
                c.from_sponsor_id,
                c.to_sponsor_id,
                c.reason,
                c.actor_id,
                _when(c.corrected_at),
            ]
        case ["revoke", code]:
            return program.revoke_code(code)
        case ["stats", group_by, start, end, wanted]:
            return [_stat(row) for row in program.stats(group_by, at(start), at(end), wanted)]
        case ["prune", retention, now]:
            return program.prune_scans(retention, at(now))
    raise AssertionError(step)


@pytest.mark.parametrize("scenario", REFERENCE["programs"], ids=range(len(REFERENCE["programs"])))
def test_program(scenario: dict[str, Any]) -> None:
    store = ArrayAttributionStore()
    for member, sponsor in scenario["members"]:
        store.add_member(member, sponsor)
    for code, member, scope, status, expires in scenario["codes"]:
        store.save_code(ReferralCode(code, member, scope, status, expires and datetime.fromisoformat(expires)))
    program = ReferralProgram(
        store,
        SessionHasher("fixture-key"),
        AttributionPolicy.from_array(scenario["policy"]),
        clock=lambda: datetime.fromisoformat(scenario["clock"]),
        authorize_correction=lambda request: scenario["authorize"],
    )

    for number, row in enumerate(scenario["steps"]):
        expected = row["expected"]
        if "message" in expected:  # it names the method to call, which Python spells its own way
            expected = {**expected, "message": expected["message"].replace("assignSponsor()", "assign_sponsor()")}
        assert attempt(lambda step=row["step"]: _step(program, step)) == expected, (number, row["step"])

    end = scenario["end"]
    assert store.scan_count() == end["scans"]
    assert [[member, store.sponsor_of(member)] for member, _ in end["sponsors"]] == end["sponsors"]
    attributions = [store.attribution_for(member) for member, _ in end["sponsors"]]
    assert [
        a and [a.member_id, a.sponsor_member_id, a.code, a.scope, a.scan_id, a.model, _when(a.attributed_at)]
        for a in attributions
    ] == end["attributions"]
    assert [len(store.sponsor_corrections(member)) for member, _ in end["sponsors"]] == end["corrections"]
