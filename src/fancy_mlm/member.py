"""The people in the network, and the ranks they hold."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Member:
    """A participant in the network. Map your own record onto it in a `MemberRepository`.

    Two parent pointers, so one model serves every tree: `sponsor_id` is who
    referred this member, `placement_id` is where they sit in a binary or matrix
    payout tree. An inactive member earns nothing and is compressed past.

    Ids are text. An integer id never equals its text form.
    """

    id: str
    sponsor_id: str | None = None
    tier: str = "default"
    active: bool = True
    placement_id: str | None = None
    meta: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Tier:
    """A rank whose `multiplier` scales the reward a member at this tier earns."""

    key: str
    multiplier: float = 1.0
    label: str | None = None
