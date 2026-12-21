"""Multi-level referral engine: compensation plans, downline trees, referral codes and attribution.

The Python twin of `particle-academy/fancy-mlm` (PHP) and
`@particle-academy/fancy-mlm` (Node). The same plan JSON pays the same rewards
in all three.
"""

from fancy_mlm.attribution.codes import (
    CODE_ALPHABET,
    CODE_DEFAULT_LENGTH,
    CODE_MAX_LENGTH,
    CODE_MIN_LENGTH,
    generate_code,
    normalize_code,
)
from fancy_mlm.attribution.correction import (
    CORRECTION_ACTOR_MAX_BYTES,
    CORRECTION_REASON_MAX_BYTES,
    assert_correction_actor,
    normalize_correction_reason,
)
from fancy_mlm.attribution.errors import (
    AttributionError,
    CorrectionUnauthorized,
    InvalidInput,
    SelfReferral,
    SponsorCycle,
    SponsorImmutable,
    UnknownMember,
)
from fancy_mlm.attribution.hash import SessionHasher
from fancy_mlm.attribution.program import ReferralProgram
from fancy_mlm.attribution.rules import (
    SponsorLookup,
    assert_sponsor_assignable,
    code_usable_at,
    decide_attribution,
    would_cycle,
)
from fancy_mlm.attribution.scope import SCOPE_MAX_BYTES, scope_key
from fancy_mlm.attribution.store import (
    ArrayAttributionStore,
    AttributionStore,
    SponsorCorrectionStore,
    merge_stats,
)
from fancy_mlm.attribution.types import (
    Attribution,
    AttributionDecision,
    AttributionPolicy,
    ReferralCode,
    Scan,
    ScanAggregate,
    ScanResult,
    SponsorCorrection,
    SponsorCorrectionAuthorizer,
    SponsorCorrectionRequest,
    StatRow,
    StatsFilter,
)
from fancy_mlm.contracts import MemberRepository, RewardSink
from fancy_mlm.engine import ReferralEngine
from fancy_mlm.member import Member, Tier
from fancy_mlm.plan import CompensationPlan
from fancy_mlm.repository import ArrayMemberRepository, CollectingRewardSink
from fancy_mlm.reward import RewardComputation, amount_as_int
from fancy_mlm.tree import BinaryTree, MatrixTree, TreeStrategy, UnilevelTree, tree_for

__version__ = "0.1.0"

__all__ = [
    "CODE_ALPHABET",
    "CODE_DEFAULT_LENGTH",
    "CODE_MAX_LENGTH",
    "CODE_MIN_LENGTH",
    "CORRECTION_ACTOR_MAX_BYTES",
    "CORRECTION_REASON_MAX_BYTES",
    "SCOPE_MAX_BYTES",
    "ArrayAttributionStore",
    "ArrayMemberRepository",
    "Attribution",
    "AttributionDecision",
    "AttributionError",
    "AttributionPolicy",
    "AttributionStore",
    "BinaryTree",
    "CollectingRewardSink",
    "CompensationPlan",
    "CorrectionUnauthorized",
    "InvalidInput",
    "MatrixTree",
    "Member",
    "MemberRepository",
    "ReferralCode",
    "ReferralEngine",
    "ReferralProgram",
    "RewardComputation",
    "RewardSink",
    "Scan",
    "ScanAggregate",
    "ScanResult",
    "SelfReferral",
    "SessionHasher",
    "SponsorCorrection",
    "SponsorCorrectionAuthorizer",
    "SponsorCorrectionRequest",
    "SponsorCorrectionStore",
    "SponsorCycle",
    "SponsorImmutable",
    "SponsorLookup",
    "StatRow",
    "StatsFilter",
    "Tier",
    "TreeStrategy",
    "UnilevelTree",
    "UnknownMember",
    "__version__",
    "amount_as_int",
    "assert_correction_actor",
    "assert_sponsor_assignable",
    "code_usable_at",
    "decide_attribution",
    "generate_code",
    "merge_stats",
    "normalize_code",
    "normalize_correction_reason",
    "scope_key",
    "tree_for",
    "would_cycle",
]
