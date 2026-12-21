# fancy-mlm

A multi-level **referral engine**: a compensation plan that pays a reward up a
unilevel, binary or matrix tree, plus referral codes, scan logging and
scan-to-signup attribution with a **permanent, audited sponsor**.

Python twin of `particle-academy/fancy-mlm` (PHP) and
`@particle-academy/fancy-mlm` (Node). One plan JSON pays the same rewards in all
three. Standard library only, fully typed, no framework.

```python
from fancy_mlm import ArrayMemberRepository, CollectingRewardSink, CompensationPlan, Member, ReferralEngine

plan = CompensationPlan.from_array(
    {
        "metric": "referral-bonus",
        "levelFactors": [1.0, 0.5, 0.25],  # level 1 earns 100%, level 2 50%, level 3 25%
        "tiers": {"default": 1.0, "silver": 1.25, "gold": 1.5},
        "compression": True,
    }
)
members = ArrayMemberRepository(
    [
        Member("origin", sponsor_id="s1"),
        Member("s1", sponsor_id="s2", tier="gold"),
        Member("s2", tier="silver"),
    ]
)

rewards = ReferralEngine(plan, members, CollectingRewardSink()).distribute("origin", 100.0)
print([(r.recipient_member_id, r.amount) for r in rewards])
# [('s1', 150.0), ('s2', 62.5)]
```

<!-- fancy-agents-note:start -->
> **For agents.** This package is not listed on the Fancy MCP catalog server
> yet. The server, `https://ui.particle.academy/mcp` (streamable HTTP, no API key; MCP id
> `fancy-ui`), lists the released Fancy packages with install commands and
> docs. How an agent installs and uses this package is in [AGENTS.md](https://github.com/Particle-Academy/fancy-mlm-py/blob/main/AGENTS.md).
<!-- fancy-agents-note:end -->

## Install

```bash
pip install fancy-mlm
```

Python 3.11 or newer. No dependencies.

## Rewards

Each level pays `base * level factor * tier multiplier`. With `compression` an
inactive member is skipped and the next active one takes that level; without it,
an inactive member ends the climb. A loop in your data ends the climb too.

| `tree` | Climbs | Frontline |
|---|---|---|
| `unilevel` | `sponsor_id` | unlimited |
| `binary` | `placement_id`, or `sponsor_id` when there is none | 2 |
| `matrix` | `placement_id`, or `sponsor_id` when there is none | `width`, or 3 |

Implement `MemberRepository` (`find(member_id)`) and `RewardSink`
(`pay(reward)`) on your own data: award points, write a ledger row, queue a job.

`amount_as_int(reward)` rounds to whole points or cents, half away from zero, so
a reward and its clawback cancel exactly.

## Referral codes and attribution

```python
from fancy_mlm import ArrayAttributionStore, AttributionPolicy, ReferralProgram, SessionHasher

store = ArrayAttributionStore().add_member("1").add_member("2")
referrals = ReferralProgram(
    store,
    SessionHasher("a long random secret"),  # required: hashes are never unkeyed
    AttributionPolicy(model="first_touch", window_seconds=30 * 86400, dedupe_seconds=1800),
)

# The scope is yours: a string, or a tuple encoded into one.
code = referrals.issue_code("1", ("region-7", "team-12")).code

# On a scan or click, with your own visitor id:
referrals.record_scan(code, "visitor-1")  # recorded, duplicate, code_inactive or unknown_code

# When member "2" signs up from that visitor:
decision = referrals.attribute_signup("2", "visitor-1")
print(decision.reason, decision.sponsor_member_id)  # attributed 1
```

- **Codes** are 16 characters (80 bits) from the system's secure random source,
  over an alphabet without i, l, o and u.
- **Scans store** the code, its owner and scope, the time, an HMAC-SHA256 of the
  visitor id, and only the `context` you pass. Never an IP, a user agent or a
  raw session id.
- **Attribution** is first touch by default. The code must be active and
  unexpired at signup. Self-referral and cycles are refused.
- **The sponsor is permanent.** `assign_sponsor` sets it once and raises
  `SponsorImmutable` on any change.
- **`stats(group_by, start, end)`** gives scans, unique sessions, signups and
  conversion per code, scope or member.
- **`prune_scans(retention_seconds)`** refuses a retention shorter than the
  attribution window.

`ArrayAttributionStore` keeps everything in memory. For a database, implement
`AttributionStore`.

## Correcting a sponsor

One separate method changes a sponsor that is already set, after a support
ticket or a fraud finding. It needs a reason, an actor, and an authorizer you
write. Without an authorizer every correction is refused, and only exactly
`True` authorizes.

```python
program = ReferralProgram(store, SessionHasher("a long random secret"), authorize_correction=is_support_lead)
program.correct_sponsor("2", "3", "Ticket 4411: wrong link", "admin-7")
program.sponsor_corrections("2")  # the audit history, oldest first
```

Audit rows are append-only: no method updates or deletes one.

## Parity

The suite runs the two tables the PHP and Node packages carry (74 rows), the
money rounding rows of fancy-conformance, and 1,734 rows written by running the
PHP package, with floats compared bit for bit. Where the PHP and Node packages
differ, this one follows PHP.

MIT.
