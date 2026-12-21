"""The two tables the PHP and Node packages carry byte for byte.

Each package asserts the file's SHA-256, so an edit in one of them goes red
there until all three carry it.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from fancy_mlm import (
    ArrayAttributionStore,
    Attribution,
    AttributionError,
    AttributionPolicy,
    InvalidInput,
    ReferralCode,
    ReferralProgram,
    Scan,
    SessionHasher,
    decide_attribution,
    normalize_code,
    scope_key,
)

FIXTURES = Path(__file__).parent / "fixtures"
ATTRIBUTION_SHA256 = "4a79b16adf4307a97628d0193c83535097778a1996ea9e4e1983d60664fb7750"
CORRECTION_SHA256 = "570358bbf1f390f247cde2bcc8366be46fe03c803e5bd4959f00ee2eb7ab8301"

ATTRIBUTION = json.loads((FIXTURES / "referral-attribution.json").read_text(encoding="utf-8"))
CORRECTION = json.loads((FIXTURES / "sponsor-correction.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("name", "digest"),
    [("referral-attribution.json", ATTRIBUTION_SHA256), ("sponsor-correction.json", CORRECTION_SHA256)],
)
def test_the_copy_is_the_one_the_twins_carry(name: str, digest: str) -> None:
    data = (FIXTURES / name).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(data).hexdigest() == digest


def test_no_row_went_missing() -> None:
    assert (len(ATTRIBUTION["cases"]), len(CORRECTION["cases"])) == (51, 23)
    assert {case["fn"] for case in ATTRIBUTION["cases"]} == {
        "decide",
        "hashSession",
        "normalizeCode",
        "scanSequence",
        "scopeKey",
        "stats",
    }


def _at(iso: str | None) -> datetime | None:
    return None if iso is None else datetime.fromisoformat(iso)


def _code(row: dict[str, Any], owner: str) -> ReferralCode:
    return ReferralCode(row["code"], row[owner], row["scope"], row["status"], _at(row["expiresAt"]))


def _run(case: dict[str, Any]) -> dict[str, Any]:
    given = case["input"]
    match case["fn"]:
        case "hashSession":
            return {"hash": SessionHasher(given["key"]).hash(given["sessionId"])}
        case "scopeKey":
            return {"key": scope_key(given["scope"])}
        case "normalizeCode":
            return {"code": normalize_code(given["code"])}
        case "decide":
            candidates = [
                (
                    Scan(c["scanId"], c["code"], c["codeMemberId"], c["scope"], "h", _at(c["scannedAt"])),
                    _code(c, "codeMemberId"),
                )
                for c in given["candidates"]
            ]
            decision = decide_attribution(
                candidates,
                given["memberId"],
                _at(given["signupAt"]),
                AttributionPolicy.from_array(given["policy"]),
                given["sponsors"].get,
            ).to_array()
            return {key: decision[key] for key in ("attributed", "sponsorMemberId", "code", "scanId", "reason")}
        case "scanSequence":
            store = ArrayAttributionStore()
            for row in given["codes"]:
                store.save_code(_code(row, "memberId"))
            program = ReferralProgram(
                store, SessionHasher("fixture-key"), AttributionPolicy(dedupe_seconds=given["dedupeSeconds"])
            )
            return {
                "results": [
                    program.record_scan(step["code"], step["sessionId"], at=_at(step["at"])).status
                    for step in given["steps"]
                ]
            }
        case "stats":
            store = ArrayAttributionStore()
            for s in ATTRIBUTION["statsData"]["scans"]:
                store.save_scan(Scan(None, s["code"], s["memberId"], s["scope"], s["sessionHash"], _at(s["scannedAt"])))
            for a in ATTRIBUTION["statsData"]["attributions"]:
                store.save_attribution_record(
                    Attribution(
                        a["memberId"],
                        a["sponsorMemberId"],
                        a["code"],
                        a["scope"],
                        a["scanId"],
                        a["model"],
                        _at(a["attributedAt"]),
                    )
                )
            rows = store.stats(given["groupBy"], _at(given["from"]), _at(given["to"]), given["filter"])
            return {"rows": [row.to_array() for row in rows]}
    raise AssertionError(f"no runner for {case['fn']}")


@pytest.mark.parametrize("case", ATTRIBUTION["cases"], ids=lambda case: case["id"])
def test_referral_attribution(case: dict[str, Any]) -> None:
    try:
        got = _run(case)
    except InvalidInput as refused:
        got = {"refused": refused.field}
    assert got == case["expected"]


def _text(value: Any) -> str:
    return value if isinstance(value, str) else value["repeat"] * value["times"] + value["then"]


AUTHORIZERS: dict[str, Any] = {
    "absent": None,
    "allow": lambda request: True,
    "deny": lambda request: False,
    "truthy": lambda request: 1,
}


@pytest.mark.parametrize("case", CORRECTION["cases"], ids=lambda case: case["id"])
def test_sponsor_correction(case: dict[str, Any]) -> None:
    given = case["input"]
    store = ArrayAttributionStore()
    for member, sponsor in given["members"].items():
        store.add_member(member, sponsor)
    program = ReferralProgram(store, SessionHasher("fixture-key"), authorize_correction=AUTHORIZERS[given["authorize"]])

    outcomes = []
    for step in given["steps"]:
        try:
            program.correct_sponsor(
                step["memberId"], step["toSponsorId"], _text(step["reason"]), _text(step["actorId"])
            )
            outcomes.append("corrected")
        except InvalidInput as refused:
            outcomes.append(f"refused:{refused.field}")
        except AttributionError as refused:
            outcomes.append(type(refused).__name__)

    audit = [
        {
            "memberId": row.member_id,
            "fromSponsorId": row.from_sponsor_id,
            "toSponsorId": row.to_sponsor_id,
            "reason": row.reason,
            "actorId": row.actor_id,
        }
        for member in given["members"]
        for row in store.sponsor_corrections(member)
    ]
    expected = case["expected"]
    assert outcomes == expected["outcomes"]
    assert {member: store.sponsor_of(member) for member in given["members"]} == expected["sponsors"]
    assert audit == [
        {**row, "reason": _text(row["reason"]), "actorId": _text(row["actorId"])} for row in expected["audit"]
    ]
