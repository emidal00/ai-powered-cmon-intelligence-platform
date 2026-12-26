"""Identifier normalisation and merge-proposal scoring (kb-contract v2 section 3, business rules R-1..R-5).

- I-1: identifiers are stored as written. For matching only they are NFKC-normalised, trimmed, whitespace
  collapsed and case-folded; for host names the first FQDN label is also tried.
- Punctuation and digits are kept: ``Gi1/0/1`` is not ``Gi1/0/2``, ``/var`` is not ``/var/log``,
  ``ORA_PRD1`` is not ``ORA_PRD2``.
- I-2a: an IP address is never an identity key and never proposes a merge on its own.
- I-2b: no proposals across countries (the caller compares within one country only).
- I-2c / R-4: no proposals between numbered or indexed siblings (``api01``/``api02``, ``db-a``/``db-b``), across a
  different path, a different country prefix or a different word. With the default threshold (1.0) only
  formatting variants are proposed (separators, case, token order); a lower threshold allows token-Jaccard
  proposals, still under those guards.
"""
from __future__ import annotations

import hashlib
import ipaddress
import re
import unicodedata

_WS = re.compile(r"\s+")
_DIGITS = re.compile(r"\d+")
_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
_COUNTRY_PREFIX = re.compile(r"^([a-z]{2})[-_.\s]")
_HOSTLIKE = re.compile(r"^[a-z][a-z0-9-]*(\.[a-z0-9-]+)+$")
DEFAULT_PROPOSAL_THRESHOLD = 1.0


def norm_text(value: object) -> str:
    """Trimmed NFKC text with whitespace runs collapsed (case kept): how identifiers and values are stored."""
    return _WS.sub(" ", unicodedata.normalize("NFKC", str(value))).strip()


def norm_id(identifier: object) -> str:
    """The matching key of an identifier (I-1): NFKC, trimmed, whitespace collapsed, case-folded."""
    return norm_text(identifier).casefold()


_IPISH = re.compile(r"^[0-9a-fA-F:.]+(%\w+)?$")


def is_ip(key: str) -> bool:
    if not _IPISH.match(key) or (":" not in key and key.count(".") != 3):
        return False
    try:
        ipaddress.ip_address(key)
        return True
    except ValueError:
        return False


def first_label(key: str) -> str | None:
    """The first label of a host-like FQDN key (``xa-x01.xa.example`` -> ``xa-x01``), else None. Never for an IP."""
    return key.split(".", 1)[0] if _HOSTLIKE.match(key) and not is_ip(key) else None


def norm_key(name: object) -> str:
    """snake_case key for attribute names and relationship types: 'Depends On' -> 'depends_on'."""
    return re.sub(r"[^0-9a-z]+", "_", norm_text(name).casefold()).strip("_")


def short_hash(*parts: object, n: int = 16) -> str:
    return hashlib.sha256("|".join("" if p is None else str(p) for p in parts).encode()).hexdigest()[:n]


def _segments(s: str) -> list[str]:
    return [p for p in re.split(r"[/\\]", s) if p]


def proposal_block(key: str) -> str:
    """A necessary condition for any proposal (KB-D4: candidates come from an index, not a scan): the same
    digit runs and the same country prefix. Two keys with different blocks never get a proposal."""
    p = _COUNTRY_PREFIX.match(key)
    return (p.group(1) if p else "") + "|" + ",".join(_DIGITS.findall(key))


def proposal_score(a: str, b: str, threshold: float = DEFAULT_PROPOSAL_THRESHOLD) -> tuple[float, str] | None:
    """``(score, basis)`` when two matching keys of the same type and country may name one thing, else None.
    Never for an exact match (that is I-2, not a proposal), never for an IP, never across a different number,
    index letter, path, country prefix or word."""
    if a == b or not a or not b or is_ip(a) or is_ip(b):
        return None
    if _DIGITS.findall(a) != _DIGITS.findall(b):
        return None  # api01 / api02, Gi1/0/1 / Gi1/0/2, and also 01 / 1 (kept as written)
    if ("/" in a or "\\" in a or "/" in b or "\\" in b) and _segments(a) != _segments(b):
        return None
    pa, pb = _COUNTRY_PREFIX.match(a), _COUNTRY_PREFIX.match(b)
    if (pa or pb) and (pa.group(1) if pa else None) != (pb.group(1) if pb else None):
        return None
    la, lb = _TOKEN.findall(a), _TOKEN.findall(b)
    if not la or not lb:
        return None
    if "".join(la) == "".join(lb):
        return 1.0, "same identifier apart from separators or case"
    ta, tb = set(la), set(lb)
    if ta == tb:
        return 1.0, "same tokens in another order"
    diff = ta ^ tb
    if all(len(t) == 1 or t.isdigit() for t in diff):
        return None  # db-a / db-b: indexed siblings
    score = len(ta & tb) / len(ta | tb)
    if score < threshold:
        return None
    return round(score, 3), f"token Jaccard {score:.2f} >= {threshold:.2f}"
