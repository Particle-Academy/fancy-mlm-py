"""Distribute a referral reward up the tree a plan configures."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fancy_mlm.contracts import MemberRepository, RewardSink
from fancy_mlm.plan import CompensationPlan
from fancy_mlm.reward import RewardComputation
from fancy_mlm.tree import tree_for


class ReferralEngine:
    """Pays every upline a plan rewards. What "paying" means is the sink's business.

    If paying a reward triggers another `distribute`, the recursion guard is
    yours to write.
    """

    def __init__(self, plan: CompensationPlan, members: MemberRepository, sink: RewardSink) -> None:
        self._plan = plan
        self._members = members
        self._sink = sink

    def distribute(
        self, origin_member_id: str, base_amount: float, context: Mapping[str, Any] | None = None
    ) -> list[RewardComputation]:
        """Hand each reward to the sink, nearest upline first, and return them all.

        An unknown member, or an amount of zero or less, pays nobody.
        """
        origin = self._members.find(origin_member_id)
        if origin is None or base_amount <= 0:
            return []
        rewards = tree_for(self._plan).distribute(origin, base_amount, self._plan, self._members, context or {})
        for reward in rewards:
            self._sink.pay(reward)
        return rewards
