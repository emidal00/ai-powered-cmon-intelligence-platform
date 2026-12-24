"""Performance work (O1-O4, contracts sprint-3 architecture) must not change output. A seeded synthetic
JO-heavy shift (12 countries, recoveries, heartbeats, storms) is analysed and its report_to_dict hash is
compared with the hash recorded before the optimisations (commit 6f8cce6, before O1). Synthetic data only."""

from __future__ import annotations

import hashlib
import json
import random
from datetime import datetime, timedelta, timezone

from cmon.intelligence import analyse, report_to_dict
from cmon.models import alert_from_dict, heartbeat_from_dict

END = datetime(2026, 5, 4, 12, 0, tzinfo=timezone.utc)
TITLES = [("database", "DB connection pool exhausted", "DB connection pool OK"),
          ("server", "CPU usage above 90%", "CPU usage normal"),
          ("server", "Filesystem /var above 85%", "Filesystem /var OK"),
          ("network", "Interface Gi0/1 down", "Interface Gi0/1 up"),
          ("application", "HTTP 5xx rate high", "HTTP 5xx rate normal"),
          ("middleware", "Queue depth high", "Queue depth normal")]


def shift(n=2500, seed=11, hours=6):
    rnd = random.Random(seed)
    out, beats = [], []
    for i in range(n):
        c = "JO" if rnd.random() < 0.8 else rnd.choice(["AE", "SA", "EG", "KW", "QA", "BH", "OM", "LB", "IQ", "MA", "TN"])
        cat, prob, rec = rnd.choice(TITLES)
        res = f"{c.lower()}-{cat[:3]}-{rnd.randrange(120 if c == 'JO' else 15):03d}"
        t = END - timedelta(seconds=rnd.random() * hours * 3600)
        if i % 400 < 40:  # storms: bursts in one 4-minute span
            t = END - timedelta(hours=1, seconds=rnd.random() * 240)
        src = rnd.choice(["infra-mon", "apm", "db-mon"])
        sev = rnd.choice(["minor", "major", "warning", "critical"])
        out.append({"alert_id": f"P{i:05d}", "timestamp": t.isoformat(), "country": c, "resource_id": res,
                    "source": src, "category": cat, "severity": sev, "title": prob, "state": "PROBLEM"})
        if rnd.random() < 0.4:
            r = min(t + timedelta(minutes=rnd.randrange(1, 40)), END)
            out.append({"alert_id": f"R{i:05d}", "timestamp": r.isoformat(), "country": c, "resource_id": res,
                        "source": src, "category": cat, "severity": sev, "title": rec, "state": "OK"})
        if rnd.random() < 0.2:
            beats.append({"timestamp": (t + timedelta(minutes=rnd.randrange(0, 30))).isoformat() if
                          t + timedelta(minutes=30) <= END else t.isoformat(), "country": c, "resource_id": res,
                          "source": src, "healthy": rnd.choice([True, True, False, None])})
    return [alert_from_dict(a) for a in out], [heartbeat_from_dict(h) for h in beats]


def digest() -> str:
    alerts, beats = shift()
    reps = analyse(alerts, beats, None, {c: END for c in {a.country for a in alerts}})
    blob = json.dumps({c: report_to_dict(r) for c, r in reps.items()}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


EXPECTED = "a65d94e8760dfb3039db515fe883a34b6b662ef771b22d6f9f951e324b0184c2"


def test_optimised_analyse_output_is_byte_identical_to_before():
    assert digest() == EXPECTED
