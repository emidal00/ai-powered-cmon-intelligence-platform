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
