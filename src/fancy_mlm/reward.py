"""One reward for one upline member, with every factor that produced it."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from fancy_mlm._php import float_to_int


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

    Not Python's `round()`, which sends 2.5 to 2. An amount past the 64-bit
    integer range wraps, as it does in PHP; keep amounts inside it.
    """
    magnitude = abs(reward.amount)
    if not math.isfinite(magnitude):
        return 0
    whole = math.floor(magnitude)
    # Compare the fraction, never `magnitude + 0.5`: that sum rounds up on its own
    # for 0.49999999999999994.
    if magnitude - whole >= 0.5:
        whole += 1
    return float_to_int(math.copysign(whole, reward.amount))
