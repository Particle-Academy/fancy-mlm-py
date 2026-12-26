# Changelog

All notable changes to `fancy-mlm` (the Python twin) are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

> **Pre-1.0: breaking changes land in MINOR releases.** Read this file before
> upgrading a minor.

## [Unreleased]

### Changed

- Tests: the fancy-conformance pin moved from 0.70.0 to 0.71.0 (dev-only). No runtime change; nothing to do.
- Tests: the fancy-conformance pin moved from 0.64.0 to 0.70.0 (dev-only). No runtime change; nothing to do.
- **Docs:** the README and `AGENTS.md` say this package is on the Fancy MCP catalog
  server, which it now is. No code changed; nothing to do.

## [0.1.0] - 2026-12-21

First release.

### Added

- **`CompensationPlan` and `ReferralEngine`**, which pay a reward up a
  `unilevel`, `binary` or `matrix` tree, with tier multipliers, compression and
  a loop guard. The plan JSON is the one the PHP and Node packages read.
- **`amount_as_int`**, which rounds a reward half away from zero and refuses one
  that does not fit a 64-bit integer.
- **`MemberRepository` and `RewardSink`**, the two ports to your own data, with
  `ArrayMemberRepository` and `CollectingRewardSink` in memory.
- **`ReferralProgram`**: referral codes, scan logging with a keyed session hash,
  scan-to-signup attribution, a permanent sponsor, audited corrections that are
  refused by default, stats and retention.
- **`AttributionStore` and `SponsorCorrectionStore`**, the storage ports, with
  `ArrayAttributionStore` in memory.
- **Parity as a test:** the two tables the PHP and Node packages carry, the
  rounding rows of fancy-conformance 0.64.0, 1,734 rows written by running
  `particle-academy/fancy-mlm`, and a 48-mutation sweep in CI.

### Dependencies

- **Runtime:** none.
- **Development:** `pytest`, `ruff` and `mypy`, as in every Python package of the
  kit.
