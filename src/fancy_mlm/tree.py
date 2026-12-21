"""The downline shapes. Each one picks the parent a reward climbs to and the frontline cap."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any, Protocol

from fancy_mlm.contracts import MemberRepository
from fancy_mlm.member import Member
from fancy_mlm.plan import TREE_BINARY, TREE_MATRIX, TREE_UNILEVEL, CompensationPlan
from fancy_mlm.reward import RewardComputation


class TreeStrategy(Protocol):
    @property
    def key(self) -> str: ...

    def frontline_cap(self, plan: CompensationPlan) -> int:
        """Most direct members under one node; 0 is unlimited."""
        ...

    def distribute(
        self,
        origin: Member,
        base_amount: float,
        plan: CompensationPlan,
        members: MemberRepository,
        context: Mapping[str, Any],
    ) -> list[RewardComputation]: ...


class _UpwardTree(ABC):
    """The one upward walk every tree shares; subclasses only choose the parent and the cap."""

    key: str

    @abstractmethod
    def _parent_id(self, member: Member) -> str | None: ...

    def frontline_cap(self, plan: CompensationPlan) -> int:
        return 0

    def distribute(
        self,
        origin: Member,
        base_amount: float,
        plan: CompensationPlan,
        members: MemberRepository,
        context: Mapping[str, Any],
    ) -> list[RewardComputation]:
        rewards: list[RewardComputation] = []
        base = float(base_amount)
        visited = {origin.id}
        current = self._parent_id(origin)
        level = 0

        while current is not None and level < plan.levels():
            if current in visited:
                break  # a loop in the data: stop rather than climb forever
            visited.add(current)

            upline = members.find(current)
            if upline is None:
                break

            if not upline.active:
                if not plan.compression:
                    break
                current = self._parent_id(upline)  # skipped, and no level used
                continue

            level += 1
            factor = plan.level_factor(level)
            multiplier = plan.tier_multiplier(upline.tier)
            # This order of operations is part of the contract: floats do not
            # associate, and both twins multiply left to right.
            amount = base * factor * multiplier
            if amount > 0.0:
                rewards.append(
                    RewardComputation(
                        origin_member_id=origin.id,
                        recipient_member_id=upline.id,
                        level=level,
                        metric=plan.metric,
                        base_amount=base,
                        tier=upline.tier,
                        tier_multiplier=multiplier,
                        level_factor=factor,
                        amount=amount,
                        context=dict(context),
                    )
                )
            current = self._parent_id(upline)

        return rewards


class UnilevelTree(_UpwardTree):
    """Unlimited frontline; climbs `sponsor_id`."""

    key = TREE_UNILEVEL

    def _parent_id(self, member: Member) -> str | None:
        return member.sponsor_id


class _PlacementTree(_UpwardTree):
    def _parent_id(self, member: Member) -> str | None:
        return member.sponsor_id if member.placement_id is None else member.placement_id


class BinaryTree(_PlacementTree):
    """Two legs per node; climbs `placement_id`, falling back to `sponsor_id`."""

    key = TREE_BINARY

    def frontline_cap(self, plan: CompensationPlan) -> int:
        return 2


class MatrixTree(_PlacementTree):
    """A forced matrix, `plan.width` wide (3 when unset); climbs like `BinaryTree`."""

    key = TREE_MATRIX

    def frontline_cap(self, plan: CompensationPlan) -> int:
        return plan.width if plan.width > 0 else 3


def tree_for(plan: CompensationPlan) -> TreeStrategy:
    """The strategy for a plan's tree. Anything that is not `binary` or `matrix` is unilevel."""
    if plan.tree == TREE_BINARY:
        return BinaryTree()
    if plan.tree == TREE_MATRIX:
        return MatrixTree()
    return UnilevelTree()
