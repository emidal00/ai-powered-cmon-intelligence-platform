"""Abd R-6 (business-validation §6b): FP candidates also presented per key. Detection, by_type, counts, safety
rules and the per-episode export are unchanged; the per-key lines are additive. Synthetic data only."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from cmon.models import alert_from_dict
from cmon.web import server as srv

T0 = datetime(2026, 3, 2, 0, 0, tzinfo=timezone.utc)


def _alerts(extra_low: int = 0):
    """xa-app-001: 4 transient episodes (MEDIUM key); xa-app-002: 2 (+extra_low) (LOW key). Each problem is MINOR
    and recovers after 3 + i minutes; episodes are 2 h apart, so nothing flaps."""
    out, n = [], 0
    for rid, count in (("xa-app-001", 4), ("xa-app-002", 2 + extra_low)):
        for i in range(count):
            t = T0 + timedelta(hours=2 * i, minutes=7 if rid.endswith("2") else 0)
            for state, title, dt in (("PROBLEM", "Response time degraded", 0), ("OK", "Response time normal", 3 + i)):
                n += 1
                out.append(alert_from_dict({"alert_id": f"XA-R6-{n:03d}", "country": "XA", "resource_id": rid,
                                            "timestamp": (t + timedelta(minutes=dt)).isoformat(), "source": "apm",
                                            "category": "application", "severity": "MINOR", "title": title,
                                            "state": state}))
    return out


def _noise(alerts):
    store = srv.make_store(alerts, roles={"*": {"XA"}})
    code, body = srv.App(store, "upload", country="XA", other_ids={}).handle("GET", "/api/noise", None, {"country": "XA"})
    assert code == 200
    return body


def test_r6_fp_candidates_are_listed_per_key_with_episodes_median_level_and_finding_ids():
    body = _noise(_alerts())
    fps = [f for f in body["findings"] if f["type"] == "FALSE_POSITIVE_CANDIDATE"]
    keys = body["fp_candidate_keys"]
    assert len(fps) == body["summary"]["by_type"]["FALSE_POSITIVE_CANDIDATE"] == 6  # still per episode
    assert [k["resource_id"] for k in keys] == ["xa-app-001", "xa-app-002"]  # MEDIUM first
    med, low = keys
    assert (med["episodes"], med["level"], low["episodes"], low["level"]) == (4, "MEDIUM", 2, "LOW")
    assert med["median_recovery_min"] == 4.5 and low["median_recovery_min"] == 3.5  # 3,4,5,6 and 3,4 minutes
    assert med["sources"] == ["apm"] and med["country"] == "XA" and med["title"] == low["title"]
    by_id = {f["finding_id"]: f for f in fps}
    assert sorted(i for k in keys for i in k["finding_ids"]) == sorted(by_id)  # every FP finding on one key
    for k in keys:
        for i in k["finding_ids"]:
            assert by_id[i]["confidence"] == k["level"] and by_id[i]["episodes_on_key"] == k["episodes"]
            assert by_id[i]["scope"]["resource_ids"] == [k["resource_id"]]
    assert med["text"] == (f"Review whether {med['title']} on xa-app-001 from apm needs action: "
                           f"4 transient episodes, median 4.5 min")
    assert body["summary"]["fp_candidate_keys_medium"] == 1


def test_r6_one_more_episode_moves_the_low_key_to_medium_and_nothing_else_changes():
    a, b = _noise(_alerts()), _noise(_alerts(extra_low=1))
    assert a["summary"]["fp_candidate_keys_medium"] == 1 and b["summary"]["fp_candidate_keys_medium"] == 2
    assert {k["resource_id"]: k["level"] for k in b["fp_candidate_keys"]} == {"xa-app-001": "MEDIUM",
                                                                             "xa-app-002": "MEDIUM"}
    assert b["summary"]["by_type"]["FALSE_POSITIVE_CANDIDATE"] == a["summary"]["by_type"]["FALSE_POSITIVE_CANDIDATE"] + 1


def test_r6_is_additive_the_rest_of_the_payload_and_the_csv_are_unchanged(monkeypatch):
    from cmon import noise
    body = _noise(_alerts())
    monkeypatch.setattr(noise, "_fp_candidate_keys", lambda *a, **k: [])
    plain = _noise(_alerts())
    strip = lambda d: {k: v for k, v in d.items() if k != "fp_candidate_keys"}  # noqa: E731
    assert strip(body) | {"summary": {k: v for k, v in body["summary"].items() if k != "fp_candidate_keys_medium"}} \
        == strip(plain) | {"summary": {k: v for k, v in plain["summary"].items() if k != "fp_candidate_keys_medium"}}
    store = srv.make_store(_alerts(), roles={"*": {"XA"}})
    csv = srv.App(store, "upload", country="XA", other_ids={}).handle("GET", "/api/noise.csv", None, {"country": "XA"})[1]
    rows = [r for r in csv["_csv"].splitlines() if r and not r.startswith("#")]
    assert len(rows) == 1 + len(body["findings"])  # the export stays one row per finding (per episode)


def test_r6_an_empty_window_has_no_keys():
    from cmon import noise
    e = noise.empty("XA", None)
    assert e["fp_candidate_keys"] == [] and e["summary"]["fp_candidate_keys_medium"] == 0
