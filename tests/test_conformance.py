"""Run this package against fancy-conformance `shared/decimal`.

Its `roundMoney` rows are `amount_as_int`: the rounding of a reward before it is
paid. The other functions in that table belong to other packages and are listed,
never silently dropped. A missing checkout is a failure, not a skip: the loader
raises.
"""

from __future__ import annotations

import re
from pathlib import Path

import fancy_conformance as loader
import pytest

from fancy_mlm import RewardComputation, amount_as_int

# The tag CI checks out (.github/workflows/ci.yml). Move the two together, after
# re-running the tables against the new checkout; test_ci_ref_is_the_pin fails
# otherwise.
PINNED_SUITE_VERSION = "0.64.0"
REPO = Path(__file__).resolve().parent.parent


def test_the_pinned_fixture_version_is_the_one_on_disk(capsys: pytest.CaptureFixture[str]) -> None:
    with capsys.disabled():
        print(f"\nfancy-conformance {loader.version()} at {loader.suites_root()}")
    assert loader.version() == PINNED_SUITE_VERSION


def test_ci_ref_is_the_pin() -> None:
    ci = (REPO / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    refs = re.findall(r"repository: Particle-Academy/fancy-conformance\s+ref: (\S+)", ci)
    assert refs and set(refs) == {f"v{PINNED_SUITE_VERSION}"}


def test_round_money(capsys: pytest.CaptureFixture[str]) -> None:
    rows = loader.cases("shared/decimal")
    ours = [row for row in rows if row["fn"] == "roundMoney"]
    others = sorted({row["fn"] for row in rows} - {"roundMoney"})
    with capsys.disabled():
        print(f"\nshared/decimal: {len(ours)} roundMoney rows run; not this package's: {', '.join(others)}")

    def paid(value: float) -> int:
        return amount_as_int(RewardComputation("o", "r", 1, "m", 1.0, "default", 1.0, 1.0, float(value)))

    failures = [
        (row["id"], got, row["expected"])
        for row in ours
        if not loader.equals(got := paid(row["input"]["value"]), row["expected"])
    ]
    assert not failures
    assert len(ours) == 6
