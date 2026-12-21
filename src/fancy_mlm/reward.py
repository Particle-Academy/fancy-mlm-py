"""One reward for one upline member, with every factor that produced it."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

_INT_MAX = 2**63 - 1
_INT_MIN = -(2**63)


@dataclass(frozen=True, slots=True)
class RewardComputation:
    """Traced back to the member who acted (`origin_member_id`), the level and the exact factors."""

    origin_member_id: str
    recipient_member_id: str
    level: int
    metric: str
    base_amount: float
    tier: str
    tier_multiplier: float
    level_factor: float
    amount: float
    context: Mapping[str, Any] = field(default_factory=dict)

    def to_array(self) -> dict[str, Any]:
        """The camelCase shape the PHP and Node packages use."""
        return {
            "originMemberId": self.origin_member_id,
            "recipientMemberId": self.recipient_member_id,
            "level": self.level,
            "metric": self.metric,
            "baseAmount": self.base_amount,
            "tier": self.tier,
            "tierMultiplier": self.tier_multiplier,
            "levelFactor": self.level_factor,
            "amount": self.amount,
            "context": dict(self.context),
        }


def amount_as_int(reward: RewardComputation) -> int:
    """The reward as whole points or cents, half away from zero: 2.5 is 3 and -2.5 is -3.

    Not Python's `round()`, which sends 2.5 to 2. Raises `ValueError` for an
    amount that is NaN, infinite or past 64 bits, as the PHP package refuses it.
    """
    magnitude = abs(reward.amount)
    if not math.isfinite(magnitude):
        raise ValueError(f"a reward of {reward.amount} does not fit an integer")
    whole = math.floor(magnitude)
    # Compare the fraction, never `magnitude + 0.5`: that sum rounds up on its own
    # for 0.49999999999999994.
    if magnitude - whole >= 0.5:
        whole += 1
    result = -whole if reward.amount < 0 else whole
    if not _INT_MIN <= result <= _INT_MAX:
        raise ValueError(f"a reward of {reward.amount} does not fit an integer")
    return result
