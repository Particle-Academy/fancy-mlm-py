"""The few PHP conversions a compensation plan and a referral code depend on.

`particle-academy/fancy-mlm` is PHP, and its casts decide what a plan written in
JSON means: `(float) "1.5x"` is 1.5, `(bool) "0"` is false, `trim()` is
ASCII-only. Python's own versions differ, so they live here, in one place, and
the fixtures pin them.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Any

# PHP's trim() set: space, tab, LF, CR, NUL, vertical tab. Not form feed, and
# not Unicode whitespace.
_TRIM = " \t\n\r\0\x0b"

_ASCII_LOWER = {c: c + 32 for c in range(ord("A"), ord("Z") + 1)}

_LEADING_NUMBER = re.compile(r"[ \t\n\r\v\f]*([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)")

_INT_MAX = 2**63 - 1
_INT_MIN = -(2**63)


def trim(value: str) -> str:
    return value.strip(_TRIM)


def lower(value: str) -> str:
    """ASCII-only lowercase, as PHP 8's strtolower(). KELVIN SIGN stays itself."""
    return value.translate(_ASCII_LOWER)


def _scalar(value: Any) -> Any:
    """A JSON integer too big for 64 bits is a float in PHP."""
    if isinstance(value, int) and not _INT_MIN <= value <= _INT_MAX:
        try:
            return float(value)
        except OverflowError:
            return math.inf if value > 0 else -math.inf
    return value


def to_string(value: Any) -> str:
    """PHP's `(string)` cast for any JSON scalar, at PHP's default `precision` of 14."""
    value = _scalar(value)
    if isinstance(value, str):
        return value
    if value is None or value is False:
        return ""
    if value is True:
        return "1"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return _float_to_string(value)
    raise TypeError(f"expected text or a number, got {type(value).__name__}")


def _float_to_string(value: float) -> str:
    if math.isnan(value):
        return "NAN"
    if math.isinf(value):
        return "INF" if value > 0 else "-INF"
    text = "%.14G" % value  # noqa: UP031 - the printf conversion IS the specification
    mantissa, mark, exponent = text.partition("E")
    if not mark:
        return mantissa
    if "." not in mantissa:
        mantissa += ".0"
    return f"{mantissa}E{exponent[0]}{exponent[1:].lstrip('0')}"


def to_float(value: Any) -> float:
    """PHP's `(float)` cast: reads a leading number from text, 0.0 when there is none."""
    value = _scalar(value)
    if value is None:
        return 0.0
    if isinstance(value, (bool, int, float)):
        return float(value)
    if isinstance(value, str):
        match = _LEADING_NUMBER.match(value)
        return float(match.group(1)) if match else 0.0
    if isinstance(value, (list, tuple, Mapping)):
        return 1.0 if value else 0.0
    raise TypeError(f"expected a number, got {type(value).__name__}")


def to_int(value: Any) -> int:
    """PHP's `(int)` cast: truncates, wraps a float past 64 bits, caps text past 64 bits."""
    value = _scalar(value)
    if value is None:
        return 0
    if isinstance(value, (bool, int)):
        return int(value)
    if isinstance(value, float):
        return float_to_int(value)
    if isinstance(value, str):
        match = _LEADING_NUMBER.match(value)
        if match is None:
            return 0
        number = match.group(1)
        if any(c in number for c in ".eE"):
            as_float = float(number)
            if not math.isfinite(as_float):
                return 0
            return max(_INT_MIN, min(_INT_MAX, int(as_float)))
        # Never hand int() an unbounded digit string: Python refuses past 4300 digits.
        if len(number.lstrip("+-").lstrip("0")) > 19:
            return _INT_MIN if number.startswith("-") else _INT_MAX
        return max(_INT_MIN, min(_INT_MAX, int(number)))
    if isinstance(value, (list, tuple, Mapping)):
        return 1 if value else 0
    raise TypeError(f"expected a number, got {type(value).__name__}")


def float_to_int(value: float) -> int:
    """`(int) $float`: toward zero, 0 for INF and NAN, modulo 2^64 past the integer range."""
    if not math.isfinite(value):
        return 0
    return (int(value) + 2**63) % 2**64 - 2**63


def to_bool(value: Any) -> bool:
    """PHP's `(bool)` cast: the text "0" is false, "false" is true."""
    if value == "0" and isinstance(value, str):
        return False
    return bool(value)


def to_map(value: Any) -> dict[str, Any]:
    """PHP's `(array)` cast, with every key as text: a list is keyed "0", "1", ..."""
    if value is None:
        return {}
    if isinstance(value, Mapping):
        return {str(k): v for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return {str(i): v for i, v in enumerate(value)}
    return {"0": value}


def pick(data: Mapping[str, Any], key: str, default: Any) -> Any:
    """`$data[$key] ?? $default`. A null counts as absent."""
    value = data.get(key)
    return default if value is None else value
