"""The configurable rules of a referral program."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from fancy_mlm._php import pick, to_bool, to_float, to_int, to_map, to_string
from fancy_mlm.member import Tier

TREE_UNILEVEL: Final = "unilevel"
TREE_BINARY: Final = "binary"
TREE_MATRIX: Final = "matrix"


@dataclass(frozen=True, slots=True)
class CompensationPlan:
    """The shared artifact: one plan JSON pays the same rewards from Python, PHP and Node.

    Each level pays `base * level_factor(level) * tier_multiplier(upline tier)`.
    `level_factors[0]` is level 1, the direct parent. With `compression` an
    inactive upline is skipped without using up a level; without it, an inactive
    upline ends the climb.

    `tree` is `unilevel` (climbs `sponsor_id`), `binary` or `matrix` (climb
    `placement_id`, falling back to `sponsor_id`). An unknown value is kept as
    given and climbs like `unilevel`. `width` is the matrix frontline.
    """

    metric: str
    level_factors: Sequence[float]
    tiers: Mapping[str, Tier] = field(default_factory=dict)
    compression: bool = True
    default_tier: str = "default"
    tree: str = TREE_UNILEVEL
    width: int = 0

    def levels(self) -> int:
        """Number of upline levels this plan rewards."""
        return len(self.level_factors)

    def level_factor(self, level: int) -> float:
        """Factor for a 1-based level; 0.0 outside the configured depth."""
        return float(self.level_factors[level - 1]) if 1 <= level <= len(self.level_factors) else 0.0

    def tier_multiplier(self, tier_key: str) -> float:
        """Multiplier for a tier key, falling back to the default tier, then 1.0."""
        tier = self.tiers.get(tier_key) or self.tiers.get(self.default_tier)
        return 1.0 if tier is None else float(tier.multiplier)

    @classmethod
    def from_array(cls, data: Mapping[str, Any]) -> CompensationPlan:
        """Build from the shared plan JSON (`json.loads` output), camelCase keys included.

        `tiers` takes a plain multiplier (`{"gold": 1.5}`) or an object
        (`{"gold": {"multiplier": 1.5, "label": "Gold"}}`).
        """
        tiers = {}
        for key, value in to_map(data.get("tiers")).items():
            if isinstance(value, (Mapping, list, tuple)):
                fields = to_map(value)
                label = fields.get("label")
                tiers[key] = Tier(
                    key,
                    to_float(pick(fields, "multiplier", 1.0)),
                    None if label is None else to_string(label),
                )
            else:
                tiers[key] = Tier(key, to_float(value))

        return cls(
            metric=to_string(pick(data, "metric", "referral-bonus")),
            level_factors=[to_float(f) for f in to_map(pick(data, "levelFactors", [1.0])).values()],
            tiers=tiers,
            compression=to_bool(pick(data, "compression", True)),
            default_tier=to_string(pick(data, "defaultTier", "default")),
            tree=to_string(pick(data, "tree", TREE_UNILEVEL)),
            width=to_int(pick(data, "width", 0)),
        )

    def to_array(self) -> dict[str, Any]:
        """The shared plan JSON, ready for `json.dumps`."""
        return {
            "metric": self.metric,
            "levelFactors": list(self.level_factors),
            "tiers": {key: {"multiplier": t.multiplier, "label": t.label} for key, t in self.tiers.items()},
            "compression": self.compression,
            "defaultTier": self.default_tier,
            "tree": self.tree,
            "width": self.width,
        }
