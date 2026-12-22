"""Event classification (I-5): R1.1, R1.2, R1.3, R1.16 and QA-D-01 guards."""

from dataclasses import replace

import pytest

from cmon.classify import ClassifyConfig, EventType, classify, same_condition
from cmon.labels import Label
from cmon.models import Category
from cmon.scenario import shift_alerts
from cmon.synthetic import generate_dataset
from cmon.vocabulary import BASE_VOCABULARY, ConditionDef, Phrase

from dev1_stubs import alert


def kind(title, severity="INFO", **kw):
    return classify(alert("A1", 0, title, severity, **kw), BASE_VOCABULARY)


# R1.1: a source state field decides, labelled OBSERVED
@pytest.mark.parametrize("state,expected", [("OK", EventType.RECOVERY), ("RESOLVED", EventType.RECOVERY),
                                            ("CLEARED", EventType.RECOVERY), ("RECOVERED", EventType.RECOVERY),
                                            ("PROBLEM", EventType.PROBLEM)])
def test_r1_1_source_state_decides_and_is_observed(state, expected):
    c = kind("Response time high", severity="CRITICAL", state=state)
    assert (c.event_type, c.basis, c.label, c.matched) == (expected, "source_state", Label.OBSERVED, state)


def test_r1_1_state_beats_wording():
    assert kind("Recovered: pool back to normal", state="PROBLEM").event_type is EventType.PROBLEM


# R1.2: recovery wording gives RECOVERY, labelled DERIVED, with the matched phrase
@pytest.mark.parametrize("title,basis,matched", [
    ("Recovered: connection pool", "recovery_prefix", "recovered:"),
    ("[OK] disk usage", "recovery_prefix", "[ok]"),
    ("Response time back to normal", "recovery_phrase", "back to normal"),
    ("Replication restored", "recovery_phrase", "restored"),
])
def test_r1_2_recovery_wording_is_derived(title, basis, matched):
    c = kind(title)
    assert (c.event_type, c.basis, c.label, c.matched) == (EventType.RECOVERY, basis, Label.DERIVED, matched)
    assert matched in c.describe()


def test_r1_2_no_recovery_wording_is_problem_default():
    c = kind("Connection pool exhausted", "MAJOR")
    assert (c.event_type, c.basis, c.label) == (EventType.PROBLEM, "default", Label.DERIVED)
    assert not c.flagged


# R1.3 / QA-D-01: negation, severity guard and mixed wording give UNCLASSIFIED, decided as problem
def test_r1_3_negated_recovery_is_unclassified():
    c = kind("Connection pool not back to normal")
    assert (c.event_type, c.basis, c.matched) == (EventType.UNCLASSIFIED, "negated", "not")
    assert c.flagged and c.event_type.counts_as_problem


def test_r1_3_still_not_restored_is_unclassified():
    assert kind("Service still not restored").basis == "negated"


def test_r1_3_severity_guard_recovery_wording_above_ceiling():
    c = kind("Response time back to normal", "MAJOR")
    assert (c.event_type, c.basis) == (EventType.UNCLASSIFIED, "severity_guard")


def test_r1_3_severity_guard_ceiling_is_configurable():
    c = classify(alert("A1", 0, "Response time back to normal", "WARNING"), BASE_VOCABULARY,
                 ClassifyConfig(recovery_severity_ceiling="WARNING"))
    assert c.event_type is EventType.RECOVERY


def test_r1_3_recovery_and_problem_phrase_is_unclassified():
    c = kind("Latency normal but error rate high")
    assert (c.event_type, c.basis) == (EventType.UNCLASSIFIED, "both_phrases")


def test_r1_3_prefix_with_problem_word_is_still_recovery():
    # A prefix is explicit; "high" after "Recovered:" names the condition that recovered.
    assert kind("Recovered: response time high").event_type is EventType.RECOVERY


# R1.16: the canonical condition comes from the vocabulary: condition_code first, then tokens
def _vocab():
    cond = ConditionDef(condition_id="COND-POOL", name="Connection pool exhausted", condition_class="capacity",
                        cause_hint="effect", match_tokens=(frozenset({"connection", "pool"}),),
                        codes=("DB-POOL-01",), categories=(Category.DATABASE,), hint_overridden=False,
                        source_ref="DICT-TEST v1")
    return replace(BASE_VOCABULARY, conditions=(cond,), has_application_dictionary=True,
                   provenance=BASE_VOCABULARY.provenance + ("DICT-TEST v1",))


def test_r1_16_condition_by_code_then_tokens():
    v = _vocab()
    by_code = classify(alert("A1", 0, "Something odd", category="database", condition_code="DB-POOL-01"), v)
    by_tokens = classify(alert("A2", 0, "Connection pool exhausted", category="database"), v)
    none = classify(alert("A3", 0, "Disk full", category="database"), v)
    assert (by_code.condition_id, by_code.condition_basis) == ("COND-POOL", "code")
    assert (by_tokens.condition_id, by_tokens.condition_basis) == ("COND-POOL", "tokens")
    assert (none.condition_id, none.condition_class, none.cause_hint) == (None, "unknown", "neutral")
    assert by_tokens.vocabulary[-1] == "DICT-TEST v1"


def test_r1_16_recovery_and_problem_share_condition_after_state_stripping():
    v = _vocab()
    p = alert("A1", 0, "Connection pool exhausted", "MAJOR", category="database")
    r = alert("A2", 5, "Connection pool back to normal", "INFO", category="database")
    assert classify(p, v).condition_id == classify(r, v).condition_id == "COND-POOL"
    assert same_condition(classify(p, v), classify(r, v), 0.5)[0]


def test_same_condition_key_only_when_both_empty():
    a, b = kind("Recovered:"), kind("[ok]")
    assert same_condition(a, b, 0.5) == (True, 0.0, "key_only")


def test_classification_does_not_change_existing_data():
    # Every PR #1 alert is a problem under BASE, so grouping and briefings are unchanged.
    alerts = list(shift_alerts()) + list(generate_dataset(incidents=40, seed=7, related_ratio=0.3).alerts)
    kinds = {classify(a, BASE_VOCABULARY).event_type for a in alerts}
    assert kinds == {EventType.PROBLEM}


def test_classify_is_deterministic_and_pure():
    a = alert("A1", 0, "Pool not back to normal", "CRITICAL")
    assert classify(a, BASE_VOCABULARY) == classify(a, BASE_VOCABULARY)


def test_source_restricted_phrase_applies_only_to_that_source():
    v = replace(BASE_VOCABULARY, recovery_phrases=BASE_VOCABULARY.recovery_phrases
                + (Phrase("green", "tokens", ("probe",)),))
    assert classify(alert("A1", 0, "Checkout green", "INFO", source="probe"), v).event_type is EventType.RECOVERY
    assert classify(alert("A2", 0, "Checkout green", "INFO", source="apm"), v).event_type is EventType.PROBLEM
