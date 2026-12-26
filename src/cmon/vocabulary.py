"""Deterministic vocabularies: synonyms, noise words, phrases and conditions.

Interface I-2 of the delivery plan (docs/next-phase/sprint-plan.md, section 3).

A :class:`Vocabulary` is what the core uses to read an alert title. The built-in
``BASE_VOCABULARY`` (version ``BASE v1``) holds the PR #1 synonyms and noise
words plus the base recovery, problem and negation phrases from
docs/next-phase/application-dictionary-schema.md, section 6. It has no
conditions. Application dictionaries (loaded by ``cmon.reference``) extend it.

Everything here is plain data and simple rules: no model, no network.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping

from cmon.models import Category

BASE_VERSION = "BASE v1"

PHRASE_MATCH_KINDS = ("tokens", "prefix")

_TOKEN_PHRASE_RE = re.compile(r"^[a-z]+( [a-z]+)*$")

# PR #1 vocabulary (moved here from similarity.py, which re-exports both names).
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


@dataclass(frozen=True)
class Phrase:
    """A recovery, problem or negation phrase.

    ``match == "tokens"``: ``text`` is one or more ``[a-z]+`` words separated by
    single spaces, matched as a contiguous run of raw title tokens.
    ``match == "prefix"``: ``text`` is lower-case, ends in ``:`` or ``]`` and is
    matched at the start of the lower-cased, left-stripped title.
    ``sources``: if non-empty, the phrase applies only to alerts from those sources.
    """

    text: str
    match: str
    sources: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.match not in PHRASE_MATCH_KINDS:
            raise ValueError(f"phrase {self.text!r}: match must be 'tokens' or 'prefix', got {self.match!r}")
        if self.match == "tokens":
            if not _TOKEN_PHRASE_RE.match(self.text):
                raise ValueError(
                    f"token phrase {self.text!r}: use [a-z]+ words separated by single spaces"
                )
        else:
            if self.text != self.text.lower() or not self.text or self.text[-1] not in ":]":
                raise ValueError(f"prefix phrase {self.text!r}: must be lower-case and end in ':' or ']'")
        if not isinstance(self.sources, tuple):
            raise TypeError("Phrase.sources must be a tuple")

    @property
    def words(self) -> tuple[str, ...]:
        """Raw words of a token phrase (empty for a prefix phrase)."""
        return tuple(self.text.split(" ")) if self.match == "tokens" else ()

    def applies_to(self, source: str | None) -> bool:
        """True if the phrase applies to an alert from ``source``.

        A phrase without ``sources`` applies to every alert. A phrase with
        ``sources`` applies only when ``source`` is one of them; if the source is
        not known (``None`` or empty), a source-restricted phrase does not apply.
        """
        if not self.sources:
            return True
        return bool(source) and source in self.sources


@dataclass(frozen=True)
class ConditionDef:
    """A canonical condition from an application dictionary."""

    condition_id: str
    name: str
    condition_class: str
    cause_hint: str
    match_tokens: tuple[frozenset[str], ...]
    codes: tuple[str, ...]
    categories: tuple[Category, ...]
    hint_overridden: bool
    source_ref: str  # e.g. "DICT-ZZ-APP v1"

    def allows_category(self, category: Category) -> bool:
        return not self.categories or category in self.categories


@dataclass(frozen=True)
class Vocabulary:
    """Merged vocabulary used to read alert titles for one resource."""

    synonyms: Mapping[str, str]
    noise_words: frozenset[str]
    recovery_phrases: tuple[Phrase, ...]
    problem_phrases: tuple[Phrase, ...]
    negation_phrases: tuple[Phrase, ...]
    conditions: tuple[ConditionDef, ...]
    has_application_dictionary: bool
    provenance: tuple[str, ...] = field(default=(BASE_VERSION,))

    def __post_init__(self) -> None:
        # Freeze the synonyms so a shared vocabulary cannot be changed by a caller.
        if not isinstance(self.synonyms, MappingProxyType):
            object.__setattr__(self, "synonyms", MappingProxyType(dict(self.synonyms)))
        if not isinstance(self.noise_words, frozenset):
            object.__setattr__(self, "noise_words", frozenset(self.noise_words))
        for name in ("recovery_phrases", "problem_phrases", "negation_phrases", "conditions", "provenance"):
            if not isinstance(getattr(self, name), tuple):
                raise TypeError(f"Vocabulary.{name} must be a tuple")

    def __hash__(self) -> int:
        return hash(
            (
                tuple(sorted(self.synonyms.items())),
                self.noise_words,
                self.recovery_phrases,
                self.problem_phrases,
                self.negation_phrases,
                self.conditions,
                self.has_application_dictionary,
                self.provenance,
            )
        )

    def canonical(self, raw: str) -> str:
        """Map one raw token through the synonyms."""
        return self.synonyms.get(raw, raw)

    def match_condition(
        self, stripped: frozenset[str], category: Category, code: str | None
    ) -> tuple[ConditionDef | None, str | None]:
        """Find the canonical condition for state-stripped tokens.

        Returns ``(condition, basis)`` where basis is ``"code"``, ``"tokens"`` or
        ``None``. Order (dictionary schema section 6 step 4):

        1. ``code`` equals one of a condition's ``codes`` (lowest ``condition_id``
           if several share it);
        2. otherwise the condition with the largest ``match_tokens`` alternative
           that is a subset of ``stripped``, then the lowest ``condition_id``.

        ``categories``, when given, restrict a condition to those categories in
        both steps.
        """
        allowed = [c for c in self.conditions if c.allows_category(category)]
        if code:
            by_code = sorted((c for c in allowed if code in c.codes), key=lambda c: c.condition_id)
            if by_code:
                return by_code[0], "code"
        best: tuple[int, str] | None = None
        best_cond: ConditionDef | None = None
        for cond in allowed:
            sizes = [len(alt) for alt in cond.match_tokens if alt and alt <= stripped]
            if not sizes:
                continue
            key = (-max(sizes), cond.condition_id)
            if best is None or key < best:
                best, best_cond = key, cond
        if best_cond is not None:
            return best_cond, "tokens"
        return None, None


def _phrases(kind: str, texts: tuple[str, ...]) -> tuple[Phrase, ...]:
    return tuple(Phrase(text=t, match=kind) for t in texts)


BASE_RECOVERY_PHRASES: tuple[Phrase, ...] = _phrases(
    "prefix", ("recovered:", "resolved:", "ok:", "cleared:", "recovery:", "[ok]")
) + _phrases("tokens", ("normal", "back to normal", "recovered", "resolved", "cleared", "restored"))

BASE_PROBLEM_PHRASES: tuple[Phrase, ...] = _phrases(
    "tokens",
    (
        "high", "down", "exhausted", "full", "saturated", "depleted", "failed", "failure",
        "critical", "exceeded", "above", "unreachable", "unavailable", "lost",
    ),
)

BASE_NEGATION_PHRASES: tuple[Phrase, ...] = _phrases(
    "tokens", ("not", "no", "never", "unable", "cannot", "failed to", "still not")
)

BASE_VOCABULARY: Vocabulary = Vocabulary(
    synonyms=SYNONYMS,
    noise_words=NOISE_WORDS,
    recovery_phrases=BASE_RECOVERY_PHRASES,
    problem_phrases=BASE_PROBLEM_PHRASES,
    negation_phrases=BASE_NEGATION_PHRASES,
    conditions=(),
    has_application_dictionary=False,
    provenance=(BASE_VERSION,),
)
