"""The two ports a host implements to run the reward engine on its own data."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from fancy_mlm.member import Member
from fancy_mlm.reward import RewardComputation


@runtime_checkable
class MemberRepository(Protocol):
    """Reads the network, however it is stored."""

    def find(self, member_id: str, /) -> Member | None: ...


@runtime_checkable
class RewardSink(Protocol):
    """Receives each computed reward and decides what paying means: points, a ledger row, a job."""

    def pay(self, reward: RewardComputation, /) -> None: ...
