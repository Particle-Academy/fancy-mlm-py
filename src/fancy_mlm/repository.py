"""In-memory implementations of the two ports, for tests and small static networks."""

from __future__ import annotations

from collections.abc import Iterable

from fancy_mlm.member import Member
from fancy_mlm.reward import RewardComputation


class ArrayMemberRepository:
    """Members in a dict. A later member with the same id replaces the earlier one."""

    def __init__(self, members: Iterable[Member] = ()) -> None:
        self._by_id = {member.id: member for member in members}

    def add(self, member: Member) -> ArrayMemberRepository:
        self._by_id[member.id] = member
        return self

    def find(self, member_id: str) -> Member | None:
        return self._by_id.get(member_id)


class CollectingRewardSink:
    """Keeps every reward in `paid`."""

    def __init__(self) -> None:
        self.paid: list[RewardComputation] = []

    def pay(self, reward: RewardComputation) -> None:
        self.paid.append(reward)
