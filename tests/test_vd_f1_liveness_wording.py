"""VD-F1 (Lara, Low; rule by Abd): under R1.17 V2 any alert or heartbeat from a source on the resource is
a liveness report, except recovery alerts. The M6 "not reporting since" line names the last such report
instead of "no report on record". The blocker logic is unchanged (the blocker still applies)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

DEMO = Path(__file__).resolve().parents[1] / "docs/next-phase/vision-alignment/demo/run_demo.py"


def _demo():
    spec = importlib.util.spec_from_file_location("vd_run_demo", DEMO)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _m6(report, source):
    return [b.text for e in report.episodes for b in e.blockers if b.code == "M6" and b.text.startswith(source)]


def test_vd_f1_blocker_names_the_last_alert_from_the_source_not_no_report_on_record():
    d = _demo()
    rep = d.run(*d.load())
    lines = _m6(rep, "stor-mon not reporting")
    assert lines and not any("no report on record" in t for t in lines)
    # VD-16 at 09:06 is stor-mon's last problem alert on stor01; VD-26 at 09:14 is its recovery (state OK),
    # which never counts as a liveness report.
    assert any(t.startswith("stor-mon not reporting since 09:06") for t in lines), lines


def test_vd_f1_recovery_alerts_never_count_and_blocker_still_applies():
    d = _demo()
    ref, alerts, beats = d.load()
    rep = d.run(ref, alerts, beats)
    rec = {a.alert_id for e in rep.episodes for g in rep.groups if g.group_id in e.recovery_group_ids
           for a in g.alerts}
    for e in rep.episodes:
        for b in e.blockers:
            if b.code == "M6" and " not reporting since " in b.text:
                src = b.text.split(" not reporting since ")[0]
                shown = b.text.split(" since ")[1].split(" (")[0]
                for a in alerts:
                    if a.alert_id in rec and a.source == src and a.resource_id == e.resource_id:
                        assert not shown.startswith(a.timestamp.strftime("%H:%M:%S")) or any(
                            x.timestamp == a.timestamp and x.alert_id not in rec for x in alerts
                            if x.source == src and x.resource_id == e.resource_id)
    assert _m6(rep, "stor-mon not reporting")  # the blocker itself is still raised
