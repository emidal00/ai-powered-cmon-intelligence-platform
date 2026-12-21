"""Decide whether two alert titles describe the same condition.

The rule is deliberately transparent so an operator can see why alerts were
merged:

1. Lower-case the title, split on anything that is not a letter.
2. Map common synonyms and abbreviations to one word (``db`` -> ``database``,
   ``utilization`` -> ``usage``).
3. Drop *noise words*: severity and threshold wording (``high``, ``critical``,
   ``exceeded``) and filler words. These differ between monitoring sources
   without changing the condition. Numbers are dropped by step 1, and any
   literal mention of the resource ID is removed first (the resource is already
   part of the grouping key).
4. Compare the remaining token sets with Jaccard similarity.

Alerts are the same condition when similarity >= the configured threshold.

Two safeguards keep unrelated alerts apart:

* The resource ID is removed only where it stands as a whole word, so a short
  ID such as ``web`` does not cut ``webhook`` down to ``hook``.
* A *vague* title that has no meaningful words left after step 3 (for example
  ``CRITICAL ALERT 95%``) is not treated as matching every other vague title.
  It matches only a title that is identical apart from letter case,
  punctuation, spacing, and the resource ID.
"""

from __future__ import annotations

import re

_TOKEN_RE = re.compile(r"[a-z]+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

# Prefix of the single fallback token used for vague titles (see module docstring).
EXACT_PREFIX = "exact:"

SYNONYMS: dict[str, str] = {
    "db": "database",
    "dbs": "database",
    "databases": "database",
    "conn": "connection",
    "connections": "connection",
    "processor": "cpu",
    "utilization": "usage",
    "utilisation": "usage",
    "util": "usage",
    "mem": "memory",
    "ram": "memory",
    "fs": "filesystem",
    "filesystems": "filesystem",
    "disk": "filesystem",
    "volume": "filesystem",
    "unreachable": "down",
    "unavailable": "down",
    "unresponsive": "down",
    "offline": "down",
    "failed": "down",
    "failure": "down",
    "slow": "latency",
    "delay": "latency",
    "replica": "replication",
    "replicas": "replication",
    "lagging": "lag",
    "behind": "lag",
    "queues": "queue",
    "depth": "backlog",
    "full": "exhausted",
    "saturated": "exhausted",
    "depleted": "exhausted",
    "cert": "certificate",
    "tls": "certificate",
    "ssl": "certificate",
    "expiring": "expiry",
    "expires": "expiry",
    "expire": "expiry",
    "errors": "error",
    "packets": "packet",
    "interface": "link",
    "port": "link",
    "iface": "link",
    "responses": "response",
}

NOISE_WORDS: frozenset[str] = frozenset(
    {
        # severity / threshold wording that varies by source
        "high", "higher", "very", "critical", "crit", "major", "minor",
        "warning", "warn", "alert", "alarm", "threshold", "exceeded", "exceeds",
        "over", "above", "breach", "breached", "detected", "reported", "state",
        "status", "is", "are", "was", "has", "have", "been", "event",
        # filler
        "a", "an", "the", "on", "in", "at", "of", "for", "to", "from", "by",
        "with", "and", "or", "host", "server", "node", "instance", "service",
        "pct", "percent", "ms", "sec", "seconds", "s", "min", "minutes",
    }
)


def condition_tokens(title: str, resource_id: str = "") -> frozenset[str]:
    """Return the normalised set of tokens that describe the alert condition."""
    text = _remove_resource_id(title.lower(), resource_id)
    tokens = set()
    for raw in _TOKEN_RE.findall(text):
        token = SYNONYMS.get(raw, raw)
        if token in NOISE_WORDS or raw in NOISE_WORDS:
            continue
        tokens.add(token)
    if not tokens:
        # Vague title: fall back to its exact normalised wording, so it only
        # matches an identical title rather than every other vague title.
        return frozenset({EXACT_PREFIX + _NON_ALNUM_RE.sub(" ", text).strip()})
    return frozenset(tokens)


def _remove_resource_id(text: str, resource_id: str) -> str:
    """Remove whole-word mentions of the resource ID from lower-cased text."""
    rid = resource_id.strip().lower()
    if not rid:
        return text
    pattern = r"(?<![a-z0-9])" + re.escape(rid) + r"(?![a-z0-9])"
    return re.sub(pattern, " ", text)


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    """Jaccard similarity; an empty set never matches anything."""
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def title_similarity(title_a: str, title_b: str, resource_id: str = "") -> float:
    """Similarity in [0, 1] between two titles for the same resource."""
    return jaccard(condition_tokens(title_a, resource_id), condition_tokens(title_b, resource_id))
