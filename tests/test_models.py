import json
from datetime import datetime, timedelta, timezone

import pytest

from cmon.models import Alert, Category, Severity, alert_from_dict, alerts_to_json, load_alerts_json


def base(**overrides):
    data = dict(
        alert_id="A1",
        timestamp=datetime(2026, 1, 15, 8, 0, tzinfo=timezone.utc),
        country="JO",
        resource_id="jo-amm-db01",
        source="infra-monitor",
        category=Category.DATABASE,
        severity=Severity.MAJOR,
        title="Database connection pool exhausted",
    )
    data.update(overrides)
    return data


def test_alert_has_all_required_fields():
    a = Alert(**base(description="d", location="Amman"))
    assert (a.alert_id, a.country, a.resource_id, a.source) == ("A1", "JO", "jo-amm-db01", "infra-monitor")
    assert a.category is Category.DATABASE and a.severity is Severity.MAJOR
    assert a.location == "Amman"


def test_country_is_normalised_and_validated():
    assert Alert(**base(country=" jo ")).country == "JO"
    for bad in ("JOR", "J", "1Q", ""):
        with pytest.raises(ValueError):
            Alert(**base(country=bad))


def test_timestamp_must_be_timezone_aware_and_is_stored_in_utc():
    with pytest.raises(ValueError):
        Alert(**base(timestamp=datetime(2026, 1, 15, 8, 0)))
    amman = timezone(timedelta(hours=3))
    a = Alert(**base(timestamp=datetime(2026, 1, 15, 11, 0, tzinfo=amman)))
    assert a.timestamp == datetime(2026, 1, 15, 8, 0, tzinfo=timezone.utc)
    assert a.timestamp.utcoffset() == timedelta(0)


@pytest.mark.parametrize("field", ["alert_id", "resource_id", "source", "title"])
def test_required_text_fields_reject_blank(field):
    with pytest.raises(ValueError):
        Alert(**base(**{field: "  "}))


def test_category_and_severity_accept_strings():
    a = Alert(**base(category="storage", severity="critical"))
    assert a.category is Category.STORAGE and a.severity is Severity.CRITICAL
    with pytest.raises(ValueError):
        Alert(**base(category="mainframe"))
    with pytest.raises(ValueError):
        Alert(**base(severity="urgent"))


def test_all_six_cmon_categories_exist():
    assert {c.value for c in Category} == {
        "application", "database", "middleware", "network", "server", "storage"}


def test_json_round_trip(tmp_path):
    alerts = [Alert(**base()), Alert(**base(alert_id="A2", location="Amman"))]
    path = tmp_path / "alerts.json"
    path.write_text(alerts_to_json(alerts))
    assert load_alerts_json(path) == alerts


def test_alert_from_dict_accepts_z_suffix():
    a = alert_from_dict({**base(category="network", severity="minor"), "timestamp": "2026-01-15T08:00:00Z"})
    assert a.timestamp == datetime(2026, 1, 15, 8, 0, tzinfo=timezone.utc)


def test_load_rejects_non_list(tmp_path):
    path = tmp_path / "x.json"
    path.write_text(json.dumps({"alert_id": "A1"}))
    with pytest.raises(ValueError):
        load_alerts_json(path)


# --- I-3: source state, attributes, heartbeats (R1.1, R4.3) ------------------

from cmon.models import (Heartbeat, SourceState, heartbeat_from_dict, load_heartbeats_json)  # noqa: E402


def mk(**overrides):
    return Alert(**base(**overrides))


@pytest.mark.parametrize("raw,expected", [("ok", SourceState.OK), (" Resolved ", SourceState.RESOLVED),
                                          ("CLEARED", SourceState.CLEARED), ("recovered", SourceState.RECOVERED),
                                          ("Problem", SourceState.PROBLEM), (None, None), ("", None),
                                          (SourceState.OK, SourceState.OK)])
def test_r1_1_source_state_is_parsed_case_insensitively(raw, expected):
    assert mk(state=raw).state is expected


@pytest.mark.parametrize("raw", ["DOWN", "okay", 1, True])
def test_r1_1_unknown_source_state_is_rejected(raw):
    with pytest.raises(ValueError, match="unknown source state"):
        mk(state=raw)


def test_r1_1_clear_states():
    assert [s.value for s in SourceState if s.is_clear] == ["OK", "RESOLVED", "CLEARED", "RECOVERED"]


def test_r4_3_attributes_are_sorted_validated_and_readable():
    a = mk(attributes={"zone": "b", "business_txn_failure_rate": 12})
    assert a.attributes == (("business_txn_failure_rate", "12"), ("zone", "b"))
    assert a.attribute("business_txn_failure_rate") == "12" and a.attribute("missing") is None
    assert mk(attributes=[("x", "1")]).attributes == (("x", "1"),)
    assert mk(attributes={"rate": 0.5}).attribute("rate") == "0.5"
    hash(a)  # still hashable (frozen, tuples only)


@pytest.mark.parametrize("attrs,msg", [
    ({"Bad": "1"}, "invalid attribute name"),
    ({"1x": "1"}, "invalid attribute name"),
    ({"a" * 65: "1"}, "invalid attribute name"),
    ([("k", "1"), ("k", "2")], "duplicate attribute"),
    ({f"k{i}": "v" for i in range(33)}, "at most 32"),
    ({"k": True}, "string or number"),
    ({"k": None}, "string or number"),
    ({"k": "x" * 1025}, "longer than 1024"),
    ([("k",)], "pairs"),
])
def test_r4_3_invalid_attributes_are_rejected(attrs, msg):
    with pytest.raises(ValueError, match=msg):
        mk(attributes=attrs)


def test_state_and_attributes_round_trip_and_are_omitted_when_unset():
    plain = mk()
    assert "state" not in plain.to_dict() and "attributes" not in plain.to_dict()
    assert list(plain.to_dict()) == ["alert_id", "timestamp", "country", "resource_id", "source", "category",
                                     "severity", "title", "description", "location"]  # PR #1 output unchanged
    rich = mk(state="ok", attributes={"business_txn_failure_rate": "12"})
    d = rich.to_dict()
    assert d["state"] == "OK" and d["attributes"] == {"business_txn_failure_rate": "12"}
    assert alert_from_dict(json.loads(json.dumps(d))) == rich


def test_heartbeat_validation_and_json_loading(tmp_path):
    ts = datetime(2026, 1, 15, 9, 0, tzinfo=timezone(timedelta(hours=3)))
    hb = Heartbeat(country="xa", resource_id="r-01", source="mon", timestamp=ts)
    assert hb.country == "XA" and hb.timestamp.utcoffset() == timedelta(0) and hb.healthy is None
    assert hb.condition_id is None
    checked = Heartbeat(country="XA", resource_id="r-01", source="mon", timestamp=ts, healthy=True,
                        condition_id="COND-5XX")
    path = tmp_path / "hb.json"
    path.write_text(json.dumps([hb.to_dict(), checked.to_dict(),
                                {"country": "XA", "resource_id": "r-01", "source": "mon",
                                 "timestamp": "2026-01-15T06:01:00Z", "healthy": False}]))
    loaded = load_heartbeats_json(path)
    assert loaded[:2] == [hb, checked] and loaded[2].healthy is False and loaded[2].condition_id is None


@pytest.mark.parametrize("bad,msg", [
    (dict(country="XAX"), "alpha-2"),
    (dict(resource_id=" "), "resource_id"),
    (dict(source=""), "source"),
    (dict(timestamp=datetime(2026, 1, 15, 9, 0)), "timezone-aware"),
    (dict(healthy="yes"), "healthy"),
    (dict(condition_id=""), "condition_id"),
])
def test_heartbeat_rejects_invalid_fields(bad, msg):
    data = dict(country="XA", resource_id="r-01", source="mon", timestamp=datetime(2026, 1, 15, tzinfo=timezone.utc))
    data.update(bad)
    with pytest.raises(ValueError, match=msg):
        Heartbeat(**data)


def test_heartbeats_json_must_be_a_list(tmp_path):
    path = tmp_path / "hb.json"
    path.write_text("{}")
    with pytest.raises(ValueError, match="list of heartbeats"):
        load_heartbeats_json(path)
    assert heartbeat_from_dict({"country": "XA", "resource_id": "r", "source": "s",
                                "timestamp": "2026-01-15T09:00:00+00:00"}).healthy is None
