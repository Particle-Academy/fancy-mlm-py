"""Mutation sweep: break one rule at a time and require the suite to notice.

A mutation that SURVIVES (the suite still passes) is a gap in the suite. Many
of these are what the Node twin does or what plain Python does, which is where a
port drifts when nobody is looking.

    python tests/sabotage.py

Each file is restored in a `finally`. The suite's output goes to a file and the
verdict is read from the exit code, never through a pipe.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "fancy_mlm"

# (name, file, find, replace). `find` must occur exactly once.
MUTATIONS = [
    # money
    (
        "rounds half to even, as Python does",
        "reward.py",
        "result = -whole if reward.amount < 0 else whole",
        "result = round(reward.amount)",
    ),
    (
        "rounds half toward +infinity, as Math.round does",
        "reward.py",
        "result = -whole if reward.amount < 0 else whole",
        "result = math.floor(reward.amount + 0.5)",
    ),
    (
        "adds 0.5 and floors",
        "reward.py",
        "    if magnitude - whole >= 0.5:\n        whole += 1\n",
        "    whole = math.floor(magnitude + 0.5)\n",
    ),
    ("does not wrap past 64 bits", "_php.py", "return (int(value) + 2**63) % 2**64 - 2**63", "return int(value)"),
    ("an amount past 64 bits is not refused", "reward.py", "if not _INT_MIN <= result <= _INT_MAX:", "if False:"),
    ("refuses the smallest integer", "reward.py", "_INT_MIN = -(2**63)", "_INT_MIN = 1 - 2**63"),
    (
        "multiplies in another order",
        "tree.py",
        "amount = base * factor * multiplier",
        "amount = base * (factor * multiplier)",
    ),
    ("pays negative rewards", "tree.py", "if amount > 0.0:", "if amount != 0.0:"),
    (
        "a zero tier multiplier falls back to the default",
        "plan.py",
        "return 1.0 if tier is None else float(tier.multiplier)",
        "return 1.0 if tier is None else float(tier.multiplier or 1.0)",
    ),
    (
        "level 0 reads the last factor",
        "plan.py",
        "if 1 <= level <= len(self.level_factors) else 0.0",
        "if level <= len(self.level_factors) else 0.0",
    ),
    # the climb
    (
        "climbs the sponsor tree for binary",
        "tree.py",
        "return member.sponsor_id if member.placement_id is None else member.placement_id",
        "return member.sponsor_id",
    ),
    (
        "an empty placement falls back to the sponsor",
        "tree.py",
        "return member.sponsor_id if member.placement_id is None else member.placement_id",
        "return member.placement_id or member.sponsor_id",
    ),
    (
        "a skipped member uses up a level",
        "tree.py",
        "                current = self._parent_id(upline)  # skipped",
        "                level += 1\n                current = self._parent_id(upline)  # skipped",
    ),
    ("ignores compression: false", "tree.py", "if not plan.compression:", "if False:"),
    ("the origin can be paid through a loop", "tree.py", "visited = {origin.id}", "visited: set[str] = set()"),
    ("pays inactive members", "tree.py", "if not upline.active:", "if False:"),
    ("a matrix defaults to two wide", "tree.py", "else 3", "else 2"),
    ("rewards share the caller's context", "tree.py", "context=dict(context)", "context=context"),
    # reading a plan
    ('"0" is true', "_php.py", 'if value == "0" and isinstance(value, str):', "if False:"),
    (
        "a null key counts as set",
        "_php.py",
        "return default if value is None else value",
        "return value if key in data else default",
    ),
    (
        "text with a trailing unit is 0",
        "_php.py",
        "return float(match.group(1)) if match else 0.0",
        "return float(match.group(1)) if match and match.end() == len(value) else 0.0",
    ),
    (
        "an unknown tree becomes unilevel",
        "plan.py",
        'tree=to_string(pick(data, "tree", TREE_UNILEVEL)),',
        'tree=str(data.get("tree")) if data.get("tree") in ("binary", "matrix") else TREE_UNILEVEL,',
    ),
    (
        "width is not truncated",
        "plan.py",
        'width=to_int(pick(data, "width", 0)),',
        'width=to_float(pick(data, "width", 0)),  # type: ignore[arg-type]',
    ),
    (
        "sorts the tiers",
        "plan.py",
        'in to_map(data.get("tiers")).items():',
        'in sorted(to_map(data.get("tiers")).items()):',
    ),
    # codes, scopes, hashes
    ("trims Unicode whitespace", "_php.py", "return value.strip(_TRIM)", "return value.strip()"),
    ("lowercases Unicode", "_php.py", "return value.translate(_ASCII_LOWER)", "return value.lower()"),
    (
        "the scope limit counts characters",
        "attribution/scope.py",
        "size = len(key.encode())",
        "size = len(key.encode()) and len(key)",
    ),
    ("leaves a slash unencoded", "attribution/scope.py", 'quote(part, safe="")', "quote(part)"),
    (
        "the reason limit counts characters",
        "attribution/correction.py",
        "return len(value.encode())",
        "return len(value.encode()) and len(value)",
    ),
    (
        "a bare hash instead of an HMAC",
        "attribution/hash.py",
        "hmac.new(self.__key, message, hashlib.sha256)",
        "hashlib.sha256(message)",
    ),
    ("codes favour half the alphabet", "attribution/codes.py", "byte & 31", "(byte >> 1) & 31 | byte & 1"),
    # attribution
    ("the window excludes its first second", "attribution/rules.py", "if earliest <= (when", "if earliest < (when"),
    (
        "a code expiring now is still usable",
        "attribution/rules.py",
        'at < aware(code.expires_at, "expiresAt")',
        'at <= aware(code.expires_at, "expiresAt")',
    ),
    (
        "last touch takes the earlier of a tie",
        "attribution/rules.py",
        "        in_window.reverse()",
        "        in_window.sort(key=lambda entry: -entry[0])",
    ),
    (
        "the reason is the last rejection",
        "attribution/rules.py",
        "first_rejection = first_rejection or rejection",
        "first_rejection = rejection",
    ),
    ("a cycle is not a rejection", "attribution/rules.py", 'return "cycle"', "return None"),
    (
        "dedupes the last second twice",
        "attribution/program.py",
        "> seconds(when) - self.policy.dedupe_seconds",
        ">= seconds(when) - self.policy.dedupe_seconds",
    ),
    (
        "seconds round toward zero",
        "_time.py",
        "return (when - _EPOCH) // timedelta(seconds=1)",
        "return int((when - _EPOCH) / timedelta(seconds=1))",
    ),
    (
        "the window start keeps its fraction",
        "attribution/program.py",
        "start = from_seconds(seconds(when) - self.policy.window_seconds)",
        "start = from_seconds(seconds(when) - self.policy.window_seconds).replace(microsecond=when.microsecond)",
    ),
    # sponsors
    (
        "a sponsor can be replaced",
        "attribution/store.py",
        "if current is not None and current != sponsor_id:",
        "if False:",
    ),
    (
        "a truthy answer authorizes",
        "attribution/program.py",
        "self._authorize_correction(request) is not True",
        "not self._authorize_correction(request)",
    ),
    (
        "existence is checked before authorization",
        "attribution/program.py",
        "        request = SponsorCorrectionRequest(",
        "        if not store.member_exists(member_id):\n            raise UnknownMember.for_member(member_id)\n        request = SponsorCorrectionRequest(",
    ),
    (
        "a failed transaction keeps its writes",
        "attribution/store.py",
        "                self._members, self._attributions, self._corrections = before\n",
        "",
    ),
    ("a naive datetime is let through", "_time.py", "if when.utcoffset() is None:", "if False:"),
    # stats
    (
        "the range includes its end",
        "attribution/store.py",
        "if not start <= when < end:",
        "if not start <= when <= end:",
    ),
    ("counts every scan as a session", "attribution/store.py", "if (key, scan.session_hash) not in seen:", "if True:"),
    (
        "prunes the scan exactly at the limit",
        "attribution/store.py",
        "if scan.scanned_at >= before]",
        "if scan.scanned_at > before]",
    ),
    (
        "a retention shorter than the window is allowed",
        "attribution/program.py",
        "if retention_seconds < self.policy.window_seconds:",
        "if False:",
    ),
]


def run_suite() -> int:
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as log:
        path = log.name
    with open(path, "w", encoding="utf-8") as out:
        code = subprocess.call(
            [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"],
            cwd=ROOT,
            stdout=out,
            stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"},
        )
    os.unlink(path)
    return code


def main() -> int:
    if run_suite() != 0:
        print("The unmutated suite fails; fix that before reading any mutation result.")
        return 1
    survived = []
    for name, file, find, replace in MUTATIONS:
        target = SRC / file
        original = target.read_bytes()
        source = original.decode("utf-8")
        if source.count(find) != 1:
            print(f"STALE  {name}: the text to mutate occurs {source.count(find)} times in {file}")
            survived.append(name)
            continue
        try:
            target.write_bytes(source.replace(find, replace).encode("utf-8"))
            code = run_suite()
        finally:
            target.write_bytes(original)
        # 1 is "tests failed". Anything else (a collection error) proves nothing.
        caught = code == 1
        print(f"{'caught' if caught else f'SURVIVED ({code})':8} {name}")
        if not caught:
            survived.append(name)
    print(f"\n{len(MUTATIONS) - len(survived)} of {len(MUTATIONS)} mutations caught")
    return 1 if survived else 0


if __name__ == "__main__":
    raise SystemExit(main())
