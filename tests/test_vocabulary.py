"""Interface I-2: Vocabulary, BASE_VOCABULARY and vocabulary-aware tokens.

Criteria covered (docs/next-phase/requirements.md):
- R7.6 canonical condition order: code, then largest token pattern, then lowest ID;
  categories restrict a condition.
- R7.7 without reference data the tokens (and so grouping) are identical to PR #1.
- Dictionary schema section 6 step 3 (state-stripped tokens) and the BASE v1
  phrase table, which classify (R1.16 negation) builds on.
All titles are synthetic.
"""

from __future__ import annotations

import re
from dataclasses import FrozenInstanceError, replace

import pytest

from cmon.models import Category
from cmon.similarity import (
    EXACT_PREFIX,
    NOISE_WORDS,
    SYNONYMS,
    condition_tokens,
    match_phrases,
    matched_prefix,
    raw_tokens,
    state_stripped_tokens,
    title_similarity,
)
from cmon.synthetic import generate_dataset
from cmon.vocabulary import BASE_VOCABULARY, ConditionDef, Phrase, Vocabulary

# --- frozen copy of the PR #1 algorithm, used as the parity oracle ----------------

_TOK = re.compile(r"[a-z]+")
_NON = re.compile(r"[^a-z0-9]+")


def _pr1_condition_tokens(title: str, resource_id: str = "") -> frozenset[str]:
    text = title.lower()
    rid = resource_id.strip().lower()
    if rid:
        text = re.sub(r"(?<![a-z0-9])" + re.escape(rid) + r"(?![a-z0-9])", " ", text)
    tokens = set()
    for raw in _TOK.findall(text):
        token = SYNONYMS.get(raw, raw)
        if token in NOISE_WORDS or raw in NOISE_WORDS:
            continue
        tokens.add(token)
    if not tokens:
        return frozenset({EXACT_PREFIX + _NON.sub(" ", text).strip()})
    return frozenset(tokens)


def _vocab(**changes) -> Vocabulary:
    return replace(BASE_VOCABULARY, **changes)


def _cond(cid, tokens, codes=(), categories=(), cls="other", hint="neutral") -> ConditionDef:
    return ConditionDef(
        condition_id=cid,
        name=cid.replace("_", " "),
        condition_class=cls,
        cause_hint=hint,
        match_tokens=tuple(frozenset(t) for t in tokens),
        codes=tuple(codes),
        categories=tuple(categories),
        hint_overridden=False,
        source_ref="DICT-ZZ-TEST v1",
    )


# --- R7.7: PR #1 parity --------------------------------------------------------------

PARITY_TITLES = [
    ("CPU utilization high on web01", "web01"),
    ("High CPU usage", "web01"),
    ("CRITICAL ALERT 95%", "db7"),
    ("webhook failures on web", "web"),
    ("DB connections exhausted", "orders-db"),
    ("Recovered: response time high", "api-1"),
    ("", ""),
    ("Disk full on /var", "srv9"),
]


@pytest.mark.parametrize("title,rid", PARITY_TITLES)
def test_r7_7_condition_tokens_default_vocab_identical_to_pr1(title, rid):
    expected = _pr1_condition_tokens(title, rid)
    assert condition_tokens(title, rid) == expected
    assert condition_tokens(title, rid, None) == expected
    assert condition_tokens(title, rid, BASE_VOCABULARY) == expected


def test_r7_7_condition_tokens_identical_to_pr1_on_generated_dataset():
    ds = generate_dataset(incidents=60, seed=7, related_ratio=0.3)
    assert ds.alerts
    for alert in ds.alerts:
        assert condition_tokens(alert.title, alert.resource_id, BASE_VOCABULARY) == _pr1_condition_tokens(
            alert.title, alert.resource_id
        )


def test_r7_7_base_vocabulary_holds_pr1_synonyms_and_noise():
    assert dict(BASE_VOCABULARY.synonyms) == SYNONYMS
    assert BASE_VOCABULARY.noise_words == NOISE_WORDS
    assert BASE_VOCABULARY.conditions == ()
    assert BASE_VOCABULARY.has_application_dictionary is False
    assert BASE_VOCABULARY.provenance == ("BASE v1",)


# --- BASE v1 phrase table (dictionary schema section 6) ------------------------------


def test_base_phrases_match_schema_table():
    rec = {(p.match, p.text) for p in BASE_VOCABULARY.recovery_phrases}
    assert rec == {
        ("prefix", t) for t in ("recovered:", "resolved:", "ok:", "cleared:", "recovery:", "[ok]")
    } | {("tokens", t) for t in ("normal", "back to normal", "recovered", "resolved", "cleared", "restored")}
    assert {p.text for p in BASE_VOCABULARY.problem_phrases} == {
        "high", "down", "exhausted", "full", "saturated", "depleted", "failed", "failure",
        "critical", "exceeded", "above", "unreachable", "unavailable", "lost",
    }
    assert {p.text for p in BASE_VOCABULARY.negation_phrases} == {
        "not", "no", "never", "unable", "cannot", "failed to", "still not",
    }
    assert "up" not in {p.text for p in BASE_VOCABULARY.recovery_phrases}


# --- immutability --------------------------------------------------------------------


def test_vocabulary_is_immutable_and_hashable():
    with pytest.raises(FrozenInstanceError):
        BASE_VOCABULARY.noise_words = frozenset()  # type: ignore[misc]
    with pytest.raises(TypeError):
        BASE_VOCABULARY.synonyms["db"] = "x"  # type: ignore[index]
    assert hash(BASE_VOCABULARY) == hash(_vocab())
    assert BASE_VOCABULARY == _vocab()


def test_vocabulary_copies_caller_synonyms():
    syn = {"lag": "lag"}
    v = _vocab(synonyms=syn)
    syn["lag"] = "changed"
    assert v.synonyms["lag"] == "lag"


@pytest.mark.parametrize(
    "text,match",
    [("Recovered:", "prefix"), ("ok", "prefix"), ("back  to normal", "tokens"), ("5xx", "tokens"), ("x", "regex")],
)
def test_phrase_validation_rejects_bad_phrases(text, match):
    with pytest.raises(ValueError):
        Phrase(text=text, match=match)


# --- dictionary vocabulary changes the tokens -----------------------------------------


def test_dictionary_synonym_override_changes_tokens_and_variant_reverts():
    title = "Volume latency high"
    assert condition_tokens(title, "st1") == {"filesystem", "latency"}
    storage = _vocab(synonyms={**SYNONYMS, "volume": "volume"})
    assert condition_tokens(title, "st1", storage) == {"volume", "latency"}
    # Variant: same override but a different title wording is unaffected.
    assert condition_tokens("Disk latency high", "st1", storage) == {"filesystem", "latency"}


def test_dictionary_noise_words_extend_base():
    v = _vocab(noise_words=NOISE_WORDS | {"gateway"})
    assert condition_tokens("Gateway timeout rate", "gw", v) == {"timeout", "rate"}
    assert title_similarity("Gateway timeout rate", "timeout rate", "gw", v) == 1.0
    assert title_similarity("Gateway timeout rate", "timeout rate", "gw") < 1.0


# --- raw tokens and phrases ----------------------------------------------------------


def test_raw_tokens_keep_order_and_remove_whole_word_resource_only():
    assert raw_tokens("Webhook DOWN on web, web slow", "web") == ("webhook", "down", "on", "slow")
    assert raw_tokens("Recovered: Disk FULL 95%") == ("recovered", "disk", "full")


def test_match_phrases_prefix_tokens_and_sources():
    rec = BASE_VOCABULARY.recovery_phrases
    hits = {p.text for p in match_phrases(rec, "  RECOVERED: response time back to normal", "api")}
    assert hits == {"recovered:", "recovered", "back to normal", "normal"}
    assert matched_prefix("[OK] queue depth", rec).text == "[ok]"
    assert matched_prefix("queue ok: depth", rec) is None
    neg = match_phrases(BASE_VOCABULARY.negation_phrases, "Connection pool still not back to normal")
    assert {p.text for p in neg} == {"not", "still not"}

    only_tool = Phrase(text="link up", match="tokens", sources=("netwatch",))
    assert match_phrases((only_tool,), "Link up on edge1", "edge1", source="netwatch") == (only_tool,)
    assert match_phrases((only_tool,), "Link up on edge1", "edge1", source="othertool") == ()
    assert match_phrases((only_tool,), "Link up on edge1", "edge1") == ()


# --- state-stripped tokens (schema section 6 step 3) ---------------------------------


def test_state_stripped_recovery_and_problem_pair_on_same_tokens():
    problem = state_stripped_tokens("Response time high on api-1", "api-1", BASE_VOCABULARY)
    recovery = state_stripped_tokens("Recovered: response time high", "api-1", BASE_VOCABULARY)
    tokens_rec = state_stripped_tokens("Response time back to normal", "api-1", BASE_VOCABULARY)
    assert problem == recovery == tokens_rec == {"response", "time"}


def test_state_stripped_drops_canonical_problem_words():
    # offline -> down, and down is a single-word problem phrase.
    assert state_stripped_tokens("Node offline", "n1", BASE_VOCABULARY) == frozenset()
    assert state_stripped_tokens("DB connection pool exhausted", "db1", BASE_VOCABULARY) == {
        "database", "connection", "pool",
    }
    assert state_stripped_tokens("DB connection pool restored", "db1", BASE_VOCABULARY) == {
        "database", "connection", "pool",
    }


def test_state_stripped_removes_negation_and_has_no_exact_fallback():
    assert state_stripped_tokens("Connection pool not back to normal", "x", BASE_VOCABULARY) == {
        "connection", "pool",
    }
    assert state_stripped_tokens("CRITICAL ALERT 95%", "x", BASE_VOCABULARY) == frozenset()
    assert condition_tokens("CRITICAL ALERT 95%", "x") == {EXACT_PREFIX + "critical alert 95"}


def test_state_stripped_longest_phrase_first_without_rejoining():
    v = _vocab(recovery_phrases=BASE_VOCABULARY.recovery_phrases + (Phrase("sync restored", "tokens"),))
    # "sync restored" is removed whole; with BASE only, "sync" survives.
    assert state_stripped_tokens("Replica sync restored", "r", v) == {"replication"}
    assert state_stripped_tokens("Replica sync restored", "r", BASE_VOCABULARY) == {"replication", "sync"}


def test_state_stripped_source_restricted_phrase():
    v = _vocab(recovery_phrases=BASE_VOCABULARY.recovery_phrases + (Phrase("link up", "tokens", ("netwatch",)),))
    assert state_stripped_tokens("Uplink link up", "e1", v, source="netwatch") == {"uplink"}
    assert state_stripped_tokens("Uplink link up", "e1", v, source="other") == {"uplink", "link", "up"}


# --- R7.6: canonical condition ------------------------------------------------------


POOL = _cond("pool_exhausted", [{"connection", "pool"}], codes=("JDBC-POOL",), cls="resource_exhaustion", hint="cause")
POOL_WAIT = _cond("pool_wait", [{"connection", "pool", "wait"}], cls="latency", hint="symptom")
CONN = _cond("connection_issue", [{"connection"}], cls="connectivity")
DB_ONLY = _cond("aaa_db_pool", [{"connection", "pool"}], categories=(Category.DATABASE,))


def test_r7_6_code_match_wins_over_tokens():
    v = _vocab(conditions=(POOL, POOL_WAIT, CONN), has_application_dictionary=True)
    cond, basis = v.match_condition(frozenset({"connection", "pool", "wait"}), Category.APPLICATION, "JDBC-POOL")
    assert (cond.condition_id, basis) == ("pool_exhausted", "code")
    # Variant: unknown code falls back to the largest token pattern.
    cond, basis = v.match_condition(frozenset({"connection", "pool", "wait"}), Category.APPLICATION, "OTHER")
    assert (cond.condition_id, basis) == ("pool_wait", "tokens")


def test_r7_6_largest_pattern_then_lowest_condition_id():
    v = _vocab(conditions=(CONN, POOL, POOL_WAIT))
    assert v.match_condition(frozenset({"connection", "pool"}), Category.APPLICATION, None)[0] is POOL
    assert v.match_condition(frozenset({"connection", "reset"}), Category.APPLICATION, None)[0] is CONN
    twin = _cond("aaa_pool", [{"pool", "connection"}])
    v2 = _vocab(conditions=(POOL, twin))
    assert v2.match_condition(frozenset({"connection", "pool"}), Category.APPLICATION, None)[0] is twin


def test_r7_6_order_of_conditions_does_not_change_result():
    stripped = frozenset({"connection", "pool", "wait"})
    a = _vocab(conditions=(CONN, POOL, POOL_WAIT)).match_condition(stripped, Category.APPLICATION, None)
    b = _vocab(conditions=(POOL_WAIT, CONN, POOL)).match_condition(stripped, Category.APPLICATION, None)
    assert a == b


def test_r7_6_categories_restrict_condition():
    v = _vocab(conditions=(POOL, DB_ONLY))
    assert v.match_condition(frozenset({"connection", "pool"}), Category.DATABASE, None)[0] is DB_ONLY
    assert v.match_condition(frozenset({"connection", "pool"}), Category.APPLICATION, None)[0] is POOL


def test_r7_6_no_match_returns_none():
    assert BASE_VOCABULARY.match_condition(frozenset({"connection", "pool"}), Category.APPLICATION, None) == (None, None)
    v = _vocab(conditions=(POOL,))
    assert v.match_condition(frozenset({"queue", "backlog"}), Category.MIDDLEWARE, None) == (None, None)
    assert v.match_condition(frozenset(), Category.MIDDLEWARE, "") == (None, None)
