import subprocess
import sys

from cmon.demo import demo_alerts
from cmon.grouping import group_alerts


def test_demo_produces_three_groups_with_counts_3_1_1():
    alerts = demo_alerts()
    groups = group_alerts(alerts)
    assert sorted((g.count for g in groups), reverse=True) == [3, 1, 1]
    assert sorted(i for g in groups for i in g.alert_ids) == sorted(a.alert_id for a in alerts)
    by_key = {(g.country, g.resource_id): g.alert_ids for g in groups}
    assert by_key == {
        ("JO", "jo-amm-db01"): ("JO-1001", "JO-1002", "JO-1003"),
        ("IQ", "jo-amm-db01"): ("IQ-2001",),
        ("JO", "jo-amm-db02"): ("JO-1004",),
    }


def test_demo_runs_as_module():
    out = subprocess.run([sys.executable, "-m", "cmon.demo"], capture_output=True, text=True,
                         check=True).stdout
    assert "5 alerts -> 3 groups" in out
    assert "All alert IDs accounted for (5/5)" in out
