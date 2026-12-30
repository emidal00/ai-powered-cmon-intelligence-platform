"""I-1 evidence labels (R3.6): Label, OPERATOR_TEXT, Statement and the label rule."""

import dataclasses

import pytest

from cmon.labels import OPERATOR_TEXT, Label, Statement, label_rule_problems, statement_from_dict


def test_r3_6_four_labels_with_operator_text():
    assert [l.value for l in Label] == ["OBSERVED", "DERIVED", "INFERRED", "UNKNOWN"]
    assert dict(OPERATOR_TEXT) == {Label.OBSERVED: "Seen in alerts", Label.DERIVED: "Calculated by rule",
                                   Label.INFERRED: "Inferred, not confirmed", Label.UNKNOWN: "Unknown"}
    assert Label.DERIVED.operator_text == "Calculated by rule"
    with pytest.raises(TypeError):
        OPERATOR_TEXT[Label.UNKNOWN] = "x"


def test_r3_6_statement_carries_exactly_one_label_and_is_immutable():
    s = Statement("OBSERVED", "Pool exhausted on db01", ["JO-1001", "JO-1002"], code="F1")
    assert s.label is Label.OBSERVED and s.refs == ("JO-1001", "JO-1002") and s.code == "F1"
    assert s.operator_text == "Seen in alerts"
    assert s.render() == "[OBSERVED] Pool exhausted on db01 (JO-1001, JO-1002)"
    assert Statement(Label.UNKNOWN, "Customer impact").render() == "[UNKNOWN] Customer impact"
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.label = Label.UNKNOWN
    hash(s)


@pytest.mark.parametrize("kwargs,err", [
    (dict(label="GUESSED", text="x"), ValueError),
    (dict(label=Label.OBSERVED, text="  "), ValueError),
    (dict(label=Label.OBSERVED, text="x", refs="JO-1001"), TypeError),
    (dict(label=Label.OBSERVED, text="x", refs=("JO-1001", "")), ValueError),
    (dict(label=Label.OBSERVED, text="x", refs=(1,)), ValueError),
    (dict(label=Label.OBSERVED, text="x", code=None), TypeError),
])
def test_r3_6_invalid_statements_are_rejected(kwargs, err):
    with pytest.raises(err):
        Statement(**kwargs)


def test_r3_6_label_rule_requires_citations_except_for_unknown():
    good = [Statement(Label.OBSERVED, "seen", ("JO-1001",)), Statement(Label.DERIVED, "rule fired", ("Rule 1",)),
            Statement(Label.INFERRED, "may be affected", ("F3", "XA-CAT-1")),
            Statement(Label.UNKNOWN, "Customer impact unknown: no impact field")]
    assert label_rule_problems(good) == []
    bad = [Statement(Label.OBSERVED, "seen"), Statement(Label.DERIVED, "rule", code="RULE1"), "text"]
    problems = label_rule_problems(bad)
    assert len(problems) == 3 and "OBSERVED" in problems[0] and "RULE1" in problems[1] and "not a Statement" in problems[2]


def test_statement_dict_round_trip():
    s = Statement(Label.INFERRED, "Candidate", ("F1", "F3"), "C4")
    assert s.to_dict() == {"label": "INFERRED", "text": "Candidate", "refs": ["F1", "F3"], "code": "C4"}
    assert statement_from_dict(s.to_dict()) == s
