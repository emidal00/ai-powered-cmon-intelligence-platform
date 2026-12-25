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

import functools
import re

from cmon.vocabulary import (
    BASE_VOCABULARY,
    NOISE_WORDS as _BASE_NOISE_WORDS,
    SYNONYMS as _BASE_SYNONYMS,
    Phrase,
    Vocabulary,
)

_TOKEN_RE = re.compile(r"[a-z]+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

# Prefix of the single fallback token used for vague titles (see module docstring).
EXACT_PREFIX = "exact:"

# PR #1 names, kept importable from here.
SYNONYMS = _BASE_SYNONYMS
NOISE_WORDS = _BASE_NOISE_WORDS


def raw_tokens(title: str, resource_id: str = "") -> tuple[str, ...]:
    """``[a-z]+`` tokens of the lower-cased title, in order, with the whole-word
    resource ID removed. No synonyms, no noise removal."""
    return tuple(_TOKEN_RE.findall(_remove_resource_id(title.lower(), resource_id)))


def condition_tokens(title: str, resource_id: str = "", vocab: Vocabulary | None = None) -> frozenset[str]:
    """Return the normalised set of tokens that describe the alert condition.

    ``vocab`` defaults to ``BASE_VOCABULARY``, which gives exactly the PR #1 result.
    """
    v = BASE_VOCABULARY if vocab is None else vocab
    synonyms, noise = v.synonyms, v.noise_words
    text = _remove_resource_id(title.lower(), resource_id)
    tokens = set()
    for raw in _TOKEN_RE.findall(text):
        token = synonyms.get(raw, raw)
        if token in noise or raw in noise:
            continue
        tokens.add(token)
    if not tokens:
        # Vague title: fall back to its exact normalised wording, so it only
        # matches an identical title rather than every other vague title.
        return frozenset({EXACT_PREFIX + _NON_ALNUM_RE.sub(" ", text).strip()})
    return frozenset(tokens)


def _applicable(phrases: tuple[Phrase, ...], source: str | None) -> list[Phrase]:
    return [p for p in phrases if p.applies_to(source)]


def _contains_run(tokens: tuple[str, ...], words: tuple[str, ...]) -> bool:
    n = len(words)
    return any(tokens[i : i + n] == words for i in range(len(tokens) - n + 1))


def matched_prefix(title: str, phrases: tuple[Phrase, ...], source: str | None = None) -> Phrase | None:
    """The longest applicable ``prefix`` phrase the title starts with, if any.

    The title is lower-cased and leading whitespace is ignored. Ties on length
    go to the alphabetically first text, so the result is deterministic.
    """
    head = title.lower().lstrip()
    hits = [p for p in _applicable(phrases, source) if p.match == "prefix" and head.startswith(p.text)]
    if not hits:
        return None
    return sorted(hits, key=lambda p: (-len(p.text), p.text))[0]


def match_phrases(
    phrases: tuple[Phrase, ...], title: str, resource_id: str = "", source: str | None = None
) -> tuple[Phrase, ...]:
    """All applicable phrases that occur in the title, in their given order.

    A ``prefix`` phrase matches at the start of the title; a ``tokens`` phrase
    matches a contiguous run of :func:`raw_tokens` (before synonyms and noise).
    A phrase with ``sources`` applies only when ``source`` is one of them.
    """
    toks = raw_tokens(title, resource_id)
    head = title.lower().lstrip()
    out = []
    for p in _applicable(phrases, source):
        if p.match == "prefix":
            if head.startswith(p.text):
                out.append(p)
        elif _contains_run(toks, p.words):
            out.append(p)
    return tuple(out)


# Performance: the phrase plan depends only on the vocabulary and the source, so it is built once per
# (vocabulary object, source) instead of per alert. Entries hold the vocabulary itself, so an id is never
# reused while cached; the cache is cleared when it grows past _PLAN_MAX entries.
_PLAN_CACHE: dict[tuple[int, str | None], tuple[Vocabulary, tuple, frozenset]] = {}
_PLAN_MAX = 512


def _stripping_plan(vocab: Vocabulary, source: str | None) -> tuple[tuple[tuple[str, ...], ...], frozenset[str]]:
    """(token phrase words, longest first then alphabetical; canonical single-word problem phrases)."""
    hit = _PLAN_CACHE.get((id(vocab), source))
    if hit is not None and hit[0] is vocab:
        return hit[1], hit[2]
    token_phrases = [
        p
        for p in _applicable(vocab.recovery_phrases + vocab.problem_phrases + vocab.negation_phrases, source)
        if p.match == "tokens"
    ]
    words = tuple(sorted({p.words for p in token_phrases}, key=lambda w: (-len(w), w)))
    canon = frozenset(
        vocab.canonical(p.words[0])
        for p in _applicable(vocab.problem_phrases, source)
        if p.match == "tokens" and len(p.words) == 1
    )
    if len(_PLAN_CACHE) >= _PLAN_MAX:
        _PLAN_CACHE.clear()
    _PLAN_CACHE[(id(vocab), source)] = (vocab, words, canon)
    return words, canon


def state_stripped_tokens(
    title: str, resource_id: str, vocab: Vocabulary, *, source: str | None = None
) -> frozenset[str]:
    """Condition tokens with the state wording removed (dictionary schema section 6 step 3).

    1. Remove a matched recovery ``prefix`` phrase from the start of the title.
    2. On the raw tokens, remove every occurrence of every applicable token
       phrase (recovery, problem and negation), longest phrase first, then
       single words. Removed positions are not re-joined, so a phrase cannot
       match across a gap left by another phrase.
    3. Apply synonyms and noise words as in :func:`condition_tokens`.
    4. Drop any token whose canonical form equals the canonical form of a
       single-word applicable problem phrase (``offline`` -> ``down``).

    Unlike :func:`condition_tokens` there is no exact-wording fallback: a title
    with nothing left returns an empty set.
    """
    key = (title, resource_id, id(vocab), source)  # P-2: a storm repeats the same titles on many resources
    hit = _STRIP_CACHE.get(key)
    if hit is not None and hit[0] is vocab:
        return hit[1]
    out = _state_stripped_tokens(title, resource_id, vocab, source)
    if len(_STRIP_CACHE) >= _STRIP_MAX:
        _STRIP_CACHE.clear()
    _STRIP_CACHE[key] = (vocab, out)
    return out


# Pure in (title, resource ID, vocabulary, source). Entries hold the vocabulary, so an id is never reused
# while cached (as _PLAN_CACHE); cleared when it grows past _STRIP_MAX entries.
_STRIP_CACHE: dict[tuple[str, str, int, str | None], tuple[Vocabulary, frozenset[str]]] = {}
_STRIP_MAX = 65536


def _state_stripped_tokens(title: str, resource_id: str, vocab: Vocabulary, source: str | None) -> frozenset[str]:
    text = title.lower().lstrip()
    prefix = matched_prefix(title, vocab.recovery_phrases, source)
    if prefix is not None:
        text = text[len(prefix.text) :]
    slots: list[str | None] = list(_TOKEN_RE.findall(_remove_resource_id(text, resource_id)))

    phrase_words, problem_canon = _stripping_plan(vocab, source)
    for words in phrase_words:
        n = len(words)
        i = 0
        while i <= len(slots) - n:
            if tuple(slots[i : i + n]) == words:
                for j in range(i, i + n):
                    slots[j] = None
                i += n
            else:
                i += 1

    out = set()
    for raw in slots:
        if raw is None:
            continue
        token = vocab.canonical(raw)
        if token in vocab.noise_words or raw in vocab.noise_words:
            continue
        if token in problem_canon:
            continue
        out.add(token)
    return frozenset(out)


# B-7 (Abd, sc-11): identifier tokens keep titles apart. ``[a-z]+`` matching drops digits and slashes, so
# "Interface Gi1/0/1 down" and "Interface Gi1/0/2 down", or "/var" and "/var/log", read as one condition.
# Identifiers are taken from the lower-cased title with the resource ID removed:
#   - a path: "/" not preceded by a letter or digit, segments of [a-z0-9_.-] with a letter in the first
#     ("/var", "/var/log", "/u01/app"); "I/O" and "5xx/min" are not paths;
#   - a port or interface name: letters, digits, then one or more [/:.]digits ("gi1/0/1", "eth0/1", "te1:2").
# Plain numbers and thresholds ("90%") are never identifiers, so "above 85%" and "above 90%" still match.
_IDENT_RE = re.compile(
    r"(?<![a-z0-9])(?:/[a-z0-9_.\-]*[a-z][a-z0-9_.\-]*(?:/[a-z0-9_.\-]+)*|[a-z]+\d+(?:[/:.]\d+)+)")


def identifier_tokens(title: str, resource_id: str = "") -> frozenset[str]:
    """The title's identifier tokens (paths and port or interface names, B-7); empty when it has none."""
    text = _remove_resource_id(title.lower(), resource_id)
    return frozenset(m.rstrip(".-") for m in _IDENT_RE.findall(text))


def identifiers_differ(a: frozenset[str], b: frozenset[str]) -> bool:
    """B-7: two titles that both name identifiers, and not the same ones, describe different conditions.
    When either names none, matching is unchanged (no identifier evidence either way)."""
    return bool(a) and bool(b) and a != b


def _remove_resource_id(text: str, resource_id: str) -> str:
    """Remove whole-word mentions of the resource ID from lower-cased text."""
    rid = resource_id.strip().lower()
    if not rid:
        return text
    return _resource_id_pattern(rid).sub(" ", text)


@functools.lru_cache(maxsize=8192)
def _resource_id_pattern(rid: str) -> "re.Pattern[str]":
    """Compiled once per resource ID (performance: re's own cache holds 512 and thrashes at scale)."""
    return re.compile(r"(?<![a-z0-9])" + re.escape(rid) + r"(?![a-z0-9])")


# D-8: state antonyms for recovery pairing only (deterministic word lists, no model). Tokens are in
# canonical form (vocabulary synonyms already applied, so "unreachable" and "failed" read "down").
PROBLEM_STATE_WORDS: frozenset[str] = frozenset({
    "down", "unreachable", "unavailable", "offline", "failed", "failure", "timeout", "timed", "error",
    "critical", "unhealthy", "degraded", "lost", "stopped"})
RECOVERY_STATE_WORDS: frozenset[str] = frozenset({
    "up", "reachable", "available", "online", "ok", "normal", "restored", "recovered", "resolved",
    "cleared", "healthy", "success", "successful", "succeeded", "running", "started"})


def antonym_stripped(problem_tokens: frozenset[str], recovery_tokens: frozenset[str]) -> tuple[
        frozenset[str], frozenset[str]] | None:
    """The two pairing-token sets with their opposite state words removed (down/up, unreachable/reachable,
    timeout/OK, failed/OK, critical/normal ...), or None when the recovery names no recovery state word,
    so the antonym rule does not apply."""
    if not recovery_tokens & RECOVERY_STATE_WORDS:
        return None
    return problem_tokens - PROBLEM_STATE_WORDS, recovery_tokens - RECOVERY_STATE_WORDS


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    """Jaccard similarity; an empty set never matches anything."""
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def title_similarity(
    title_a: str, title_b: str, resource_id: str = "", vocab: Vocabulary | None = None
) -> float:
    """Similarity in [0, 1] between two titles for the same resource."""
    return jaccard(condition_tokens(title_a, resource_id, vocab), condition_tokens(title_b, resource_id, vocab))
