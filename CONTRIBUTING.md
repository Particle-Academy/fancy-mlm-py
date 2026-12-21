# Contributing to fancy-mlm (Python)

Notes for anyone, human or agent, working ON this package's code. How to USE the
package is in [AGENTS.md](./AGENTS.md); what it is, is in [README.md](./README.md).
`CLAUDE.md` is a symlink to this file, so Claude Code reads these notes when it
works in this repo.

The Python twin of `particle-academy/fancy-mlm` (PHP, the reference) and
`@particle-academy/fancy-mlm` (Node). Process rules live in the envelope's
`RULES.md` and are not repeated here.

## Where things are

- `plan.py`, `tree.py`, `engine.py`, `reward.py`, `member.py`: the reward engine.
  `contracts.py` holds the two ports, `repository.py` their in-memory versions.
- `attribution/`: codes, scopes, session hashes, the pure rules (`rules.py`), the
  store port and its in-memory version (`store.py`), and `program.py` over them.
- `_php.py`: the PHP casts that decide what a plan means. Use them for anything
  that comes from a config. Python's own versions differ.
- `_time.py`: whole seconds and the time zone check.
- `scripts/generate_fixtures.php` writes `tests/fixtures/php-reference.json`.

## Invariants a change must keep

- **PHP is the reference.** Where the Node twin disagrees, follow PHP.
- **Never write an expected value by hand or from this port.** Add the input to
  the generator, run it, and commit both files:

  ```bash
  php scripts/generate_fixtures.php ../fancy-mlm-php
  ```

  The file records the PHP commit it came from. Update `EXPECTED_COUNTS` too.
- **`tests/fixtures/referral-attribution.json` and `sponsor-correction.json` are
  the twins' files.** All three packages assert the same SHA-256. Change them in
  all three or in none.
- **`base * factor * multiplier`, in that order.** Floats do not associate, and
  the tests compare bits.
- **`amount_as_int` compares the fraction.** Adding 0.5 and rounding down is
  wrong for 0.49999999999999994.
- **The check order in `correct_sponsor` is a contract.** Authorization comes
  before existence, so an unauthorized caller learns nothing about who exists.
- **Zero runtime dependencies**, proven by a CI job.

## Where this port leaves PHP, on purpose

- A datetime without a time zone is refused. PHP cannot make one.
- Text with a lone surrogate has no UTF-8 form, so scopes, reasons and actor ids
  refuse it. PHP strings are bytes, and a tuple scope there encodes any byte.
- A list or an object where a plan or policy wants text raises `TypeError`. PHP
  warns and writes the word `Array`.
- `ArrayAttributionStore` has a lock, because Python has threads.

## Testing

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -e . --group dev
pytest
python tests/sabotage.py    # 48 mutations, every one must be caught
ruff check . && ruff format --check . && mypy
```

`tests/test_conformance.py` needs a fancy-conformance checkout at the pinned tag.
In the envelope the sibling checkout is found on its own. Elsewhere, set
`FANCY_CONFORMANCE_ROOT` to the checkout and put its `python/src` on
`PYTHONPATH`. Without it the suite fails; it does not skip.

## Changelog

Update `CHANGELOG.md` in the same commit as the change.
