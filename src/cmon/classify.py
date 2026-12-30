"""Event classification: PROBLEM, RECOVERY or UNCLASSIFIED (interface I-5).

Order (architecture section 3.1, dictionary schema section 6, QA-D-01):

1. A source ``state`` field decides. OK, RESOLVED, CLEARED or RECOVERED gives
   RECOVERY; PROBLEM gives PROBLEM. Label OBSERVED.
2. Otherwise, if a recovery prefix ("Recovered:") or a token recovery phrase
   ("back to normal") matches:
   - a negation phrase anywhere in the title gives UNCLASSIFIED (``negated``),
     so "Queue depth not back to normal" is not a recovery;
   - a severity above ``recovery_severity_ceiling`` (default INFO) gives
     UNCLASSIFIED (``severity_guard``);
   - a token recovery phrase together with a problem phrase gives UNCLASSIFIED
     (``both_phrases``);
   - otherwise RECOVERY, labelled DERIVED.
3. Otherwise PROBLEM (``default``).

UNCLASSIFIED alerts are grouped and decided as PROBLEM, and flagged.

The canonical condition is looked up on the state-stripped tokens: an alert
attribute ``condition_code`` first, then the largest matching token pattern.
Pure functions of the alert and the vocabulary; no network, no model.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from cmon.labels import Label
from cmon.models import Alert, Severity
from cmon.similarity import (antonym_stripped, identifier_tokens, identifiers_differ, jaccard, match_phrases,
                              matched_prefix, state_stripped_tokens)
from cmon.vocabulary import Vocabulary


class EventType(str, Enum):
    PROBLEM = "problem"
    RECOVERY = "recovery"
    UNCLASSIFIED = "unclassified"

    @property
    def counts_as_problem(self) -> bool:
        return self is not EventType.RECOVERY


@dataclass(frozen=True)
class ClassifyConfig:
    recovery_severity_ceiling: Severity = Severity.INFO

    def __post_init__(self) -> None:
        object.__setattr__(self, "recovery_severity_ceiling", Severity.parse(self.recovery_severity_ceiling))


@dataclass(frozen=True)
class Classification:
    alert_id: str
    event_type: EventType
    # "source_state" | "recovery_prefix" | "recovery_phrase" | "both_phrases" | "negated" | "severity_guard" | "default"
    basis: str
    matched: str | None          # the state value or phrase text that decided it
    label: Label
    condition_id: str | None
    condition_class: str         # "unknown" when no condition matched
    cause_hint: str              # "neutral" when no condition matched
    condition_basis: str | None  # "code" | "tokens" | None
    pairing_tokens: frozenset[str]
    vocabulary: tuple[str, ...]  # provenance of the vocabulary used
    identifiers: frozenset[str] = frozenset()  # B-7: paths and port names in the title (not serialised)

    @property
    def flagged(self) -> bool:
        return self.event_type is EventType.UNCLASSIFIED

    def describe(self) -> str:
        """Short operator text, e.g. 'recovery (phrase "back to normal")'."""
        what = {"source_state": "source state", "recovery_prefix": "prefix", "recovery_phrase": "phrase",
                "both_phrases": "recovery and problem phrases", "negated": "recovery phrase with negation",
                "severity_guard": "recovery phrase above the recovery severity ceiling",
                "default": "no recovery wording"}[self.basis]
        return f"{self.event_type.value} ({what}" + (f' "{self.matched}")' if self.matched else ")")


def classify(alert: Alert, vocab: Vocabulary, config: ClassifyConfig | None = None) -> Classification:
    cfg = config or ClassifyConfig()
    src, title, rid = alert.source, alert.title, alert.resource_id

    if alert.state is not None:
        event = EventType.RECOVERY if alert.state.is_clear else EventType.PROBLEM
        basis, matched, label = "source_state", alert.state.value, Label.OBSERVED
    else:
        prefix = matched_prefix(title, vocab.recovery_phrases, src)
        token_rec = [p for p in match_phrases(vocab.recovery_phrases, title, rid, src) if p.match == "tokens"]
        label = Label.DERIVED
        if prefix is None and not token_rec:
            event, basis, matched = EventType.PROBLEM, "default", None
        else:
            longest = lambda ps: min(ps, key=lambda p: (-len(p.words), p.text)).text
            matched = prefix.text if prefix is not None else longest(token_rec)
            negations = match_phrases(vocab.negation_phrases, title, rid, src)
            problems = [p for p in match_phrases(vocab.problem_phrases, title, rid, src)]
            if negations:
                event, basis, matched = EventType.UNCLASSIFIED, "negated", longest(negations)
            elif alert.severity > cfg.recovery_severity_ceiling:
                event, basis = EventType.UNCLASSIFIED, "severity_guard"
            elif prefix is None and problems:
                event, basis = EventType.UNCLASSIFIED, "both_phrases"
            else:
                event = EventType.RECOVERY
                basis = "recovery_prefix" if prefix is not None else "recovery_phrase"

    stripped = state_stripped_tokens(title, rid, vocab, source=src)
    cond, cond_basis = vocab.match_condition(stripped, alert.category, alert.attribute("condition_code"))
    return Classification(
        alert_id=alert.alert_id, event_type=event, basis=basis, matched=matched, label=label,
        condition_id=cond.condition_id if cond else None,
        condition_class=cond.condition_class if cond else "unknown",
        cause_hint=cond.cause_hint if cond else "neutral",
        condition_basis=cond_basis, pairing_tokens=stripped, vocabulary=vocab.provenance,
        identifiers=identifier_tokens(title, rid),
    )


def same_condition(a: Classification, b: Classification, threshold: float) -> tuple[bool, float, str]:
    """Do two classified alerts describe the same condition?

    Both with a canonical condition: equal IDs match (1.0, "condition"), and
    different IDs never match, with no token fallback. Otherwise the Jaccard
    similarity of the state-stripped tokens must reach ``threshold``
    ("tokens"). Two empty token sets match on the grouping key alone
    (0.0, "key_only").
    """
    if identifiers_differ(a.identifiers, b.identifiers):  # B-7: Gi1/0/1 is not Gi1/0/2, /var is not /var/log
        return False, 0.0, "identifier"
    if a.condition_id is not None and b.condition_id is not None:
        same = a.condition_id == b.condition_id
        return same, 1.0 if same else 0.0, "condition"
    if not a.pairing_tokens and not b.pairing_tokens:
        return True, 0.0, "key_only"
    score = jaccard(a.pairing_tokens, b.pairing_tokens)
    return score >= threshold, score, "tokens"


def same_condition_antonym(recovery: Classification, problem: Classification,
                           threshold: float) -> tuple[bool, float, str]:
    """D-8 fallback for pairing a state-OK recovery with a problem whose title uses the opposite word
    ("Database instance down" / "Database instance up", "connection timeout" / "connection OK").
    Applies only without a canonical condition on both sides and only when the recovery is reported by
    the source as cleared (state OK, RESOLVED, CLEARED or RECOVERED). The state words are removed from
    both token sets, then the usual rule applies (Jaccard >= threshold, or both empty: key only)."""
    if recovery.condition_id is not None and problem.condition_id is not None:
        return False, 0.0, "condition"
    if identifiers_differ(recovery.identifiers, problem.identifiers):  # B-7
        return False, 0.0, "identifier"
    if recovery.basis != "source_state":
        return False, 0.0, "antonym"
    pair = antonym_stripped(problem.pairing_tokens, recovery.pairing_tokens)
    if pair is None:
        return False, 0.0, "antonym"
    p, r = pair
    if not p and not r:
        return True, 0.0, "antonym"
    score = jaccard(p, r)
    return score >= threshold, score, "antonym"
