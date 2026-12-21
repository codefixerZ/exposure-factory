"""Ecosystem version parsing, ordering and range containment for stage 2.

Only the Python 3.12 standard library is used.  This module is dependency free
so that the planner, the HTTP layer and the tests can import it directly.
"""
from __future__ import annotations

import functools
import re
from typing import Any

ECOSYSTEMS = ("plain", "wren", "heron", "crane")


class ApiError(Exception):
    """An error that maps directly onto the HTTP error envelope."""

    def __init__(self, status: int, code: str, message: str | None = None):
        super().__init__(code)
        self.status = int(status)
        self.code = str(code)
        self.message = message or self.code

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"ApiError(status={self.status!r}, code={self.code!r}, message={self.message!r})"


def _fail(message: str = "validation_failed") -> ApiError:
    return ApiError(422, "validation_failed", message)


def validate_ecosystem(value: Any) -> str:
    if not isinstance(value, str) or value not in ECOSYSTEMS:
        raise _fail("invalid ecosystem")
    return value


_LONGEST = 64
_N = r"(?:0|[1-9][0-9]{0,8})"
_PLAIN = re.compile(rf"({_N})\.({_N})\.({_N})")
_WREN = re.compile(
    rf"({_N})\.({_N})\.({_N})"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)
_HERON = re.compile(
    rf"(?:({_N})!)?({_N}(?:\.{_N}){{0,4}})"
    rf"(?:(a|b|rc)({_N})|\.(post|dev)({_N}))?"
)
_CRANE = re.compile(rf"(?:({_N}):)?([0-9][0-9A-Za-z.+~]*)(?:-([0-9A-Za-z.+~]+))?")
_LONG_DIGITS = re.compile(r"[0-9]{10}")
_HERON_RANK = {"dev": 0, "a": 1, "b": 2, "rc": 3, None: 4, "post": 5}
_END = ((0,), 0)


def _parse_plain(text: str) -> tuple:
    found = _PLAIN.fullmatch(text)
    if not found:
        raise _fail("invalid plain version")
    return tuple(int(part) for part in found.groups())


def _parse_wren(text: str) -> tuple:
    found = _WREN.fullmatch(text)
    if not found:
        raise _fail("invalid wren version")
    core = tuple(int(part) for part in found.groups()[:3])
    pre = found.group(4)
    if pre is None:
        return (core, 1, ())
    identifiers: list[tuple[int, Any]] = []
    for identifier in pre.split("."):
        if identifier.isdigit():
            if not re.fullmatch(_N, identifier):
                raise _fail("invalid wren pre-release identifier")
            identifiers.append((1, int(identifier)))
        else:
            identifiers.append((0, identifier))
    return (core, 0, tuple(identifiers))


def _parse_heron(text: str) -> tuple:
    found = _HERON.fullmatch(text)
    if not found:
        raise _fail("invalid heron version")
    epoch, release, pre, pre_n, other, other_n = found.groups()
    numbers = [int(part) for part in release.split(".")]
    while numbers and numbers[-1] == 0:
        numbers.pop()
    kind, number = (pre, pre_n) if pre else (other, other_n)
    return (int(epoch or 0), tuple(numbers), _HERON_RANK[kind], int(number or 0))


def _crane_char_weight(char: str) -> int:
    return {"~": -1, ".": 300, "+": 301}.get(char, ord(char))


def _crane_part(text: str) -> tuple:
    runs = []
    for letters, digits in re.findall(r"([^0-9]*)([0-9]*)", text):
        if not letters and not digits:
            continue
        weights = tuple(_crane_char_weight(char) for char in letters) + (0,)
        runs.append((weights, int(digits or 0)))
    return (*runs, _END)


def _parse_crane(text: str) -> tuple:
    found = _CRANE.fullmatch(text)
    if not found or _LONG_DIGITS.search(text):
        raise _fail("invalid crane version")
    epoch, upstream, revision = found.groups()
    return (int(epoch or 0), _crane_part(upstream), _crane_part(revision or "0"))


_PARSERS = {"plain": _parse_plain, "wren": _parse_wren,
            "heron": _parse_heron, "crane": _parse_crane}


@functools.lru_cache(maxsize=65536)
def _parse_cached(ecosystem: str, text: str) -> tuple:
    return _PARSERS[ecosystem](text)


def parse_version(ecosystem: str, text: Any) -> tuple:
    ecosystem = validate_ecosystem(ecosystem)
    if not isinstance(text, str) or not text.isascii() or len(text) > _LONGEST:
        raise _fail("invalid version")
    return _parse_cached(ecosystem, text)


def compare_versions(ecosystem: str, left: str, right: str) -> int:
    left_key = parse_version(ecosystem, left)
    right_key = parse_version(ecosystem, right)
    if left_key < right_key:
        return -1
    if left_key > right_key:
        return 1
    return 0


def version_older(ecosystem: str, left: str, right: str) -> bool:
    return compare_versions(ecosystem, left, right) < 0


def same_version(ecosystem: str, left: str, right: str) -> bool:
    return compare_versions(ecosystem, left, right) == 0


def validate_range(ecosystem: str, one: Any) -> dict:
    ecosystem = validate_ecosystem(ecosystem)
    if not isinstance(one, dict) or set(one) != {"introduced", "fixed"}:
        raise _fail("invalid range")
    introduced = one["introduced"]
    fixed = one["fixed"]
    if introduced is not None:
        parse_version(ecosystem, introduced)
    if fixed is not None:
        parse_version(ecosystem, fixed)
    if introduced is not None and fixed is not None:
        if compare_versions(ecosystem, introduced, fixed) >= 0:
            raise _fail("introduced must be older than fixed")
    return {"introduced": introduced, "fixed": fixed}


def covered(ecosystem: str, version: str, ranges: list[dict]) -> bool:
    at = parse_version(ecosystem, version)
    for one in ranges:
        introduced = one.get("introduced")
        fixed = one.get("fixed")
        if introduced is not None and at < parse_version(ecosystem, introduced):
            continue
        if fixed is not None and at >= parse_version(ecosystem, fixed):
            continue
        return True
    return False


def sort_versions(ecosystem: str, versions: list[str]) -> list[str]:
    ecosystem = validate_ecosystem(ecosystem)
    return sorted(versions, key=lambda text: parse_version(ecosystem, text))
