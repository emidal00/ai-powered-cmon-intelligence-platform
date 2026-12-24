"""cmon.finding/1 schema helpers (contracts 7.1)."""

import pytest

from cmon import findings as F

W2 = {"preset": "2h", "from": "2026-03-10T07:45:00Z", "to": "2026-03-10T09:45:00Z", "as_of": "2026-03-10T09:45:00Z"}
W1 = {**W2, "preset": "1h", "from": "2026-03-10T08:45:00Z"}


def _f(window=W2, **k):
    args = dict(module="noise", type_="DUPLICATE", country="xa", scope_={"resource_ids": ["r2", "r1"]},
                title="t", evidence_=[F.evidence("alert", "A-1")], method="RULE-BASED", confidence="HIGH",
                recommendation_=F.recommendation("dedupe at source s", "consolidate"), window=window,
                knowledge_basis="NONE", rule_version="noise-v1")
    args.update(k)
    return F.make_finding(**args)


def test_finding_key_stable_across_windows_and_id_per_window():
    a, b = _f(), _f(window=W1)
    assert a["finding_key"] == b["finding_key"] and a["finding_id"] != b["finding_id"]
    assert a["scope"]["resource_ids"] == ["r1", "r2"] and a["country"] == "XA"
    assert a["recommendation"]["automatic"] is False


def test_finding_key_changes_with_scope_type_country_or_rule_version():
    base = _f()["finding_key"]
    assert len({base, _f(type_="REPETITIVE")["finding_key"], _f(country="XB")["finding_key"],
                _f(rule_version="noise-v2")["finding_key"], _f(scope_={"resource_ids": ["r1"]})["finding_key"]}) == 5


@pytest.mark.parametrize("bad", [dict(evidence_=[]), dict(method="ML"), dict(confidence="SURE"),
                                 dict(evidence_=[F.evidence("kb", "XA-CAT-1")]),
                                 dict(assessment_class="CONFIRMED_GAP"),
                                 dict(module="alert-gaps")])
def test_finding_validation_rejects_rule_breaks(bad):
    with pytest.raises(ValueError):
        _f(**bad)


def test_finding_alert_gaps_needs_assessment_class_and_sort_order():
    g = _f(module="alert-gaps", assessment_class="INSUFFICIENT_EVIDENCE", type_="RULE_SILENT")
    lo = _f(confidence="LOW", scope_={"resource_ids": ["r9"]})
    hi = _f()
    assert [x["finding_key"] for x in F.sort_findings([g, lo, hi])] == [hi["finding_key"], lo["finding_key"],
                                                                        g["finding_key"]]
    with pytest.raises(ValueError):
        F.recommendation("x", "suppress")


def test_capability_key_is_analysis_contracts_7_2():
    c = F.capability("STORM", "limited", "window 15m")
    assert c == {"analysis": "STORM", "status": "limited", "reason": "window 15m"} and "name" not in c
