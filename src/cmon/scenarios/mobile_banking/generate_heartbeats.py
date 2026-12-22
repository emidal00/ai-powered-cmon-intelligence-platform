"""Regenerate heartbeats.json from heartbeat_spec.json (deterministic, standard library only).

Run from anywhere:  python src/cmon/scenarios/mobile_banking/generate_heartbeats.py

For each (country, source, resource) series in the spec there is one heartbeat
at ``last_report``, ``last_report - interval``, ... down to and including the
first time at or after ``start``. ``healthy`` and ``condition_id`` are null.
The scenario data lives in the JSON spec; this script holds no scenario names.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _ts(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def generate(spec: dict) -> list[dict]:
    start = _ts(spec["start"])
    out = []
    for series in spec["series"]:
        step = timedelta(minutes=series["interval_minutes"])
        for resource in series["resources"]:
            t = _ts(series["last_report"])
            while t >= start:
                out.append({"country": series["country"], "resource_id": resource, "source": series["source"],
                            "timestamp": _iso(t), "healthy": None, "condition_id": None})
                t -= step
    out.sort(key=lambda h: (h["country"], h["resource_id"], h["source"], h["timestamp"]))
    return out


def main() -> None:
    spec = json.loads((HERE / "heartbeat_spec.json").read_text(encoding="utf-8"))
    beats = generate(spec)
    (HERE / "heartbeats.json").write_text(json.dumps(beats, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(beats)} heartbeats")


if __name__ == "__main__":
    main()
