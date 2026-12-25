"""Bounded operational buffer (O5, Adam's operational-vs-historical architecture, rule R-3).

An operational store loads and analyses only the operational horizon of each country: the longest operational
window (24 h by default, pending the Owner's decision), plus the recovery-link horizon (24 h) and the flap
window (60 min), counted back from the country's latest alert. Older alerts are history: they stay in their
source untouched and are read only by an explicit historical request (a window that starts before the buffer,
or the whole dataset). Uploaded datasets are never buffered: they keep full-range analysis (contracts 3.6).

Building the buffer streams the alerts once and keeps only the horizon in memory, so start-up time and memory
depend on the horizon, not on how much history is stored. The cut is inclusive: an alert at exactly
``latest - horizon`` is in the buffer. Standard library only; no network, no clock.
"""

from __future__ import annotations

import heapq
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from collections.abc import Sequence
from typing import Any, Callable, Iterable, Iterator

from cmon.models import Alert, alert_from_dict


@dataclass(frozen=True)
class BufferConfig:
    """``max_window``: the longest operational window (24 h; a config value until the Owner decides).
    ``recovery_link_horizon`` and ``flap_window`` are the engine's own margins (GroupingConfig, LifecycleConfig),
    so a recovery or a flap that started before the oldest operational window is still seen."""

    max_window: timedelta = timedelta(hours=24)
    recovery_link_horizon: timedelta = timedelta(hours=24)
    flap_window: timedelta = timedelta(minutes=60)

    def __post_init__(self) -> None:
        for name in ("max_window", "recovery_link_horizon", "flap_window"):
            if getattr(self, name) <= timedelta(0):
                raise ValueError(f"{name} must be positive")

    @property
    def horizon(self) -> timedelta:
        return self.max_window + self.recovery_link_horizon + self.flap_window

    def to_dict(self) -> dict[str, Any]:
        mins = lambda t: int(t.total_seconds() // 60)  # noqa: E731
        return {"max_window_minutes": mins(self.max_window),
                "recovery_link_horizon_minutes": mins(self.recovery_link_horizon),
                "flap_window_minutes": mins(self.flap_window), "horizon_minutes": mins(self.horizon)}


def is_problem(alert: Alert) -> bool:
    """The S2-10 test (server.CountryIndex.before): the engine does not read the alert as a recovery."""
    from cmon.classify import EventType, classify
    from cmon.vocabulary import BASE_VOCABULARY
    return classify(alert, BASE_VOCABULARY).event_type is not EventType.RECOVERY


def _keep_first_problem(fp: dict[str, Alert], a: Alert) -> None:
    cur = fp.get(a.resource_id)
    if (cur is None or (a.timestamp, a.alert_id) < (cur.timestamp, cur.alert_id)) and is_problem(a):
        fp[a.resource_id] = a


class History:
    """The alerts older than each country's buffer, read only on request. ``source`` returns a fresh iterable of
    every alert (the same one the buffer was streamed from); nothing of the history is kept in memory here."""

    def __init__(self, source: Callable[[], Iterable[Alert]], cut: dict[str, datetime], counts: dict[str, Any],
                 first: dict[str, datetime | None], first_problem: dict[str, dict[str, Alert]] | None = None,
                 seen: dict[str, dict[str, dict[str, Any]]] | None = None, seen_includes_buffer: bool = False) -> None:
        self._source, self.cut, self.counts, self.first = source, dict(cut), dict(counts), dict(first)
        # Gap analysis (Dev-2's GapHistory.seen): which sources alerted on which resource, with the alert IDs.
        # In-memory and file sources hold the history's; a partition store's index holds every stored alert's.
        self.seen = seen or {}
        self.seen_includes_buffer = seen_includes_buffer
        # S2-10 without reading history: per country and resource, the earliest history alert the engine reads
        # as a problem. "A problem before the window" holds exactly when that alert is before the window start.
        self.first_problem = {c: dict(v) for c, v in (first_problem or {}).items()}

    def seen_all(self, country: str, buffer: Iterable[Alert]) -> dict[str, dict[str, Any]]:
        """{resource: {source: alert IDs}} over the whole stored dataset of ``country`` (history and buffer)."""
        out = {rid: dict(by) for rid, by in self.seen.get(country, {}).items()}
        if not self.seen_includes_buffer:
            extra: dict[str, dict[str, list[str]]] = {}
            for a in buffer:
                if a.country == country:
                    extra.setdefault(a.resource_id, {}).setdefault(a.source, []).append(a.alert_id)
            for rid, by in extra.items():
                mine = out.setdefault(rid, {})
                for src, ids in by.items():
                    mine[src] = [*mine[src], *ids] if src in mine else ids
        return out

    def resources(self, country: str) -> set[str]:
        """The resources the history alerted on (for the knowledge basis over the whole dataset)."""
        return set(self.seen.get(country, {}))

    def alerts(self, country: str, start: datetime | None = None, end: datetime | None = None) -> Iterator[Alert]:
        """``country``'s history alerts (older than its buffer) within [start, end], in source order."""
        cut = self.cut.get(country)
        if cut is None or self.counts.get(country) == 0:
            return iter(())
        return (a for a in self._source() if a.country == country and a.timestamp < cut
                and (start is None or a.timestamp >= start) and (end is None or a.timestamp <= end))

    def describe(self, country: str) -> dict[str, Any]:
        first, cut = self.first.get(country), self.cut.get(country)
        iso = lambda t: None if t is None else t.isoformat().replace("+00:00", "Z")  # noqa: E731
        return {"history_alerts": self.counts.get(country, 0), "history_from": iso(first), "buffer_from": iso(cut)}


def split(alerts: Iterable[Alert], config: BufferConfig | None = None) -> tuple[list[Alert], dict[str, datetime], "_Facts"]:
    """Stream ``alerts`` once: (buffer alerts, per-country cut, history facts). The buffer holds every alert at
    or after ``latest - horizon`` of its own country, in (timestamp, alert_id) order; only the buffer is kept in
    memory, with a few facts about the rest."""
    cfg = config or BufferConfig()
    h = cfg.horizon
    heaps: dict[str, list[tuple[datetime, str, int, Alert]]] = {}
    latest: dict[str, datetime] = {}
    facts = _Facts()
    seq = 0
    for a in alerts:
        c = a.country
        if c not in latest or a.timestamp > latest[c]:
            latest[c] = a.timestamp
        heap = heaps.setdefault(c, [])
        heapq.heappush(heap, (a.timestamp, a.alert_id, seq, a))
        seq += 1
        floor = latest[c] - h
        while heap and heap[0][0] < floor:  # older than the horizon of the latest alert seen: history
            facts.add(c, heapq.heappop(heap)[3])
    cut = {c: latest[c] - h for c in latest}
    buffer = [x[3] for c in sorted(heaps) for x in sorted(heaps[c])]
    return buffer, cut, facts


def jsonl_source(paths: Iterable[str | Path]) -> Callable[[], Iterator[Alert]]:
    """A re-readable alert source over JSON Lines files (one alert object per line), for :class:`History`."""
    files = [Path(p) for p in paths]

    def read() -> Iterator[Alert]:
        for p in files:
            with open(p, encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        yield alert_from_dict(json.loads(line))
    return read


def _field(line: str, key: str) -> str | None:
    """The string value of ``"key":"..."`` in a compact JSON line, or None (then the caller parses the line)."""
    i = line.find(f'"{key}":"')
    if i < 0:
        return None
    i += len(key) + 4
    j = line.find('"', i)
    return line[i:j] if j > i else None


def _z(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class _Facts:
    """Per-country history facts gathered while streaming: count, exact first alert time, earliest problem per
    resource (S2-10) and which sources alerted on which resource, with their alert IDs (gap analysis)."""

    def __init__(self) -> None:
        self.count: dict[str, int] = {}
        self.first: dict[str, datetime] = {}
        self.first_s: dict[str, str] = {}  # the first time truncated to seconds, for a cheap string test
        self.fp: dict[str, dict[str, Alert]] = {}
        self.seen: dict[str, dict[str, dict[str, list[str]]]] = {}
        self.fp_line: dict[str, dict[str, str]] = {}  # the source line of each earliest problem (ingest)

    def add(self, c: str, a: Alert, line: str | None = None) -> None:
        self.count[c] = self.count.get(c, 0) + 1
        if c not in self.first or a.timestamp < self.first[c]:
            self.first[c], self.first_s[c] = a.timestamp, _z(a.timestamp)
        mine = self.fp.setdefault(c, {})
        before = mine.get(a.resource_id)
        _keep_first_problem(mine, a)
        if line is not None and mine.get(a.resource_id) is not before:
            self.fp_line.setdefault(c, {})[a.resource_id] = line.rstrip("\n")
        self.seen.setdefault(c, {}).setdefault(a.resource_id, {}).setdefault(a.source, []).append(a.alert_id)

    def add_line(self, c: str, ts: str, line: str) -> None:
        """A plain ...Z line, parsed only when it can change the first time or a resource's earliest problem."""
        rid, src, aid = _field(line, "resource_id"), _field(line, "source"), _field(line, "alert_id")
        cur = self.fp.get(c, {}).get(rid) if rid is not None else None
        if None in (rid, src, aid) or ts <= self.first_s.get(c, "~") or cur is None or ts <= _z(cur.timestamp):
            self.add(c, alert_from_dict(json.loads(line)), line)
            return
        self.count[c] = self.count.get(c, 0) + 1
        self.seen.setdefault(c, {}).setdefault(rid, {}).setdefault(src, []).append(aid)


def jsonl_operational(paths: Iterable[str | Path], config: BufferConfig | None = None,
                      country: str | None = None) -> tuple[list[Alert], History]:
    """:func:`operational` over JSON Lines files, parsing as little of the history as possible. One streaming pass
    reads each line's ``country`` and ``timestamp`` strings; a plain UTC ``...Z`` line that sorts before the
    running floor is history (its facts are read from the line's strings). Other lines are kept raw, then parsed
    and cut exactly as :func:`split` does (an unusual time format is parsed, never guessed). ``country``: keep
    only that country's alerts. History alerts are re-read from the files only by a historical request."""
    cfg = config or BufferConfig()
    h = cfg.horizon
    files = [Path(p) for p in paths]
    latest_s: dict[str, str] = {}
    floor: dict[str, tuple[str, str]] = {}  # per country: (floor as a Z string, the minute it was set from)
    raw: dict[str, list[str]] = {}
    facts = _Facts()
    for p in files:
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                c, ts = _field(line, "country"), _field(line, "timestamp")
                parsed = None
                if c is None or ts is None or len(ts) != 20 or not ts.endswith("Z"):  # parse it: nothing guessed
                    parsed = alert_from_dict(json.loads(line))
                    c, ts = parsed.country, _z(parsed.timestamp)  # truncated: a lower bound, so the cut test is safe
                if country is not None and c != country:
                    continue
                f = floor.get(c)
                if f is not None and ts < f[0]:  # ts <= floor - 1 s, so the alert is before the final cut
                    if parsed is None:
                        facts.add_line(c, ts, line)
                    else:
                        facts.add(c, parsed)
                    continue
                if ts > latest_s.get(c, ""):
                    latest_s[c] = ts
                    # The floor moves at most once per minute of data; a floor up to a minute low keeps a few more
                    # lines, never fewer, and the exact cut comes last.
                    if f is None or ts[:16] != f[1]:
                        t = datetime.strptime(ts[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
                        floor[c] = (_z(t - h), ts[:16])
                raw.setdefault(c, []).append(line)
    buffer: list[Alert] = []
    cut: dict[str, datetime] = {}
    for c in sorted(raw):
        parsed_all = [alert_from_dict(json.loads(line)) for line in raw[c]]
        cut[c] = max(a.timestamp for a in parsed_all) - h
        kept = []
        for a in parsed_all:
            if a.timestamp >= cut[c]:
                kept.append(a)
            else:
                facts.add(c, a)
        buffer.extend(sorted(kept, key=lambda a: (a.timestamp, a.alert_id)))
    src = jsonl_source(files)
    source = src if country is None else (lambda: (a for a in src() if a.country == country))
    return buffer, History(source, cut, {c: facts.count.get(c, 0) for c in cut},
                           {c: facts.first.get(c) for c in cut}, facts.fp, facts.seen)


def operational(source: Callable[[], Iterable[Alert]], config: BufferConfig | None = None
                ) -> tuple[list[Alert], History]:
    """The buffer and the history of a re-readable source (one streaming pass at start-up)."""
    buffer, cut, facts = split(source(), config)
    return buffer, History(source, cut, {c: facts.count.get(c, 0) for c in cut}, {c: facts.first.get(c) for c in cut},
                           facts.fp, facts.seen)


# --- History store: per-country daily partitions (Adam's target design, R-2/R-3) ----------------------------
# <root>/<CC>/<YYYY-MM-DD>.jsonl holds the alerts of country CC whose UTC timestamp falls on that day, in any
# order; <root>/<CC>/index.json counts them per day. A country's directory is never read for another country.

_ISO_Z = "%Y-%m-%dT%H:%M:%SZ"


def _safe_country(c: str) -> str:
    if not c or not c.isalnum():
        raise ValueError(f"country code {c!r} cannot name a partition directory")
    return c


class IdList(Sequence):
    """Alert IDs stored as one ';'-joined string, split on first use (a year of IDs costs one string per
    resource and source until a gap finding cites them)."""

    __slots__ = ("_s", "_n", "_v")

    def __init__(self, joined: str, n: int | None = None) -> None:
        self._s, self._n, self._v = joined, n, None

    def _ids(self) -> list[str]:
        if self._v is None:
            self._v = self._s.split(";") if self._s else []
        return self._v

    def __len__(self) -> int:
        return self._n if self._n is not None and self._v is None else len(self._ids())

    def __getitem__(self, i: Any) -> Any:
        return self._ids()[i]

    def __iter__(self) -> Iterator[str]:
        return iter(self._ids())

    def __eq__(self, other: object) -> bool:
        return list(self) == list(other) if isinstance(other, (list, IdList)) else NotImplemented

    def __repr__(self) -> str:
        return f"IdList({len(self)} ids)"


def _read_json(path: Path, default: Any) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _write_json(path: Path, value: Any) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=0, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def ingest(paths: Iterable[str | Path], root: str | Path, country: str | None = None) -> dict[str, int]:
    """Append JSON Lines alert files to the history store under ``root`` (one-off or incremental). Returns the
    number of alerts added per country. Lines are copied unchanged; nothing is dropped or deduplicated here.
    Per country it keeps, next to the day files: ``index.json`` (alerts per day), ``meta.json`` (the first alert
    time), ``problems.json`` (each resource's earliest problem alert, for S2-10) and ``seen.json`` (which sources
    alerted on which resource, with the alert IDs, for gap analysis), so start-up never reads the history."""
    root = Path(root)
    added: dict[str, dict[str, int]] = {}
    handles: dict[tuple[str, str], Any] = {}
    facts = _Facts()
    try:
        for p in paths:
            with open(p, encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    c, ts = _field(line, "country"), _field(line, "timestamp")
                    if c is None or ts is None or len(ts) != 20 or not ts.endswith("Z"):
                        a = alert_from_dict(json.loads(line))
                        c, day = a.country, a.timestamp.astimezone(timezone.utc).strftime("%Y-%m-%d")
                        if country is not None and c != country:
                            continue
                        facts.add(_safe_country(c), a, line)
                    else:
                        day = ts[:10]
                        if country is not None and c != country:
                            continue
                        facts.add_line(_safe_country(c), ts, line)
                    key = (c, day)
                    out = handles.get(key)
                    if out is None:
                        if len(handles) >= 64:  # bounded open files
                            for h in handles.values():
                                h.close()
                            handles.clear()
                        (root / c).mkdir(parents=True, exist_ok=True)
                        out = handles[key] = open(root / c / f"{day}.jsonl", "a", encoding="utf-8")
                    out.write(line if line.endswith("\n") else line + "\n")
                    days = added.setdefault(c, {})
                    days[day] = days.get(day, 0) + 1
    finally:
        for h in handles.values():
            h.close()
    for c, days in added.items():
        d = root / c
        idx = _read_json(d / "index.json", {})
        for day, n in days.items():
            idx[day] = idx.get(day, 0) + n
        _write_json(d / "index.json", idx)
        meta = _read_json(d / "meta.json", {})
        first = facts.first.get(c)
        if first is not None and ("first" not in meta or first < _parse_iso(meta["first"])):
            meta["first"] = first.astimezone(timezone.utc).isoformat()
        _write_json(d / "meta.json", meta)
        known = _read_json(d / "problems.json", {})
        for rid, a in facts.fp.get(c, {}).items():
            cur = _alert_line(known[rid]) if rid in known else None
            if cur is None or (a.timestamp, a.alert_id) < (cur.timestamp, cur.alert_id):
                known[rid] = facts.fp_line[c][rid]
        _write_json(d / "problems.json", known)
        seen = _read_json(d / "seen.json", {})
        for rid, by in facts.seen.get(c, {}).items():
            mine = seen.setdefault(rid, {})
            for src, ids in by.items():
                mine[src] = ";".join([mine[src], *ids]) if mine.get(src) else ";".join(ids)
        _write_json(d / "seen.json", seen)
    return {c: sum(d.values()) for c, d in sorted(added.items())}


def _parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _alert_line(line: str) -> Alert:
    return alert_from_dict(json.loads(line))


class PartitionStore:
    """One country's daily partitions (read-only). Start-up reads only the days that overlap the buffer."""

    def __init__(self, root: str | Path, country: str) -> None:
        self.dir = Path(root) / _safe_country(country)
        self.country = country
        self.days = sorted(p.stem for p in self.dir.glob("*.jsonl")) if self.dir.is_dir() else []
        idx_path = self.dir / "index.json"
        self.index: dict[str, int] | None = (json.loads(idx_path.read_text(encoding="utf-8"))
                                             if idx_path.exists() else None)

    def _read(self, days: Iterable[str]) -> Iterator[Alert]:
        for d in days:
            with open(self.dir / f"{d}.jsonl", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        a = alert_from_dict(json.loads(line))
                        if a.country == self.country:
                            yield a

    def operational(self, config: BufferConfig | None = None) -> tuple[list[Alert], History]:
        """The buffer (exactly as :func:`split` would cut it) and the history of this country."""
        cfg = config or BufferConfig()
        latest: datetime | None = None
        for d in reversed(self.days):  # the newest non-empty day holds the latest alert
            for a in self._read([d]):
                if latest is None or a.timestamp > latest:
                    latest = a.timestamp
            if latest is not None:
                break
        if latest is None:
            return [], History(lambda: iter(()), {}, {}, {})
        cut = latest - cfg.horizon
        first_day = cut.astimezone(timezone.utc).strftime("%Y-%m-%d")
        recent = [d for d in self.days if d >= first_day]
        buf, older_in_recent = [], 0
        for a in self._read(recent):
            if a.timestamp >= cut:
                buf.append(a)
            else:
                older_in_recent += 1
        buf.sort(key=lambda a: (a.timestamp, a.alert_id))
        older_days = [d for d in self.days if d < first_day]
        count = (None if self.index is None
                 else sum(self.index.get(d, 0) for d in older_days) + older_in_recent)
        c = self.country
        meta = _read_json(self.dir / "meta.json", {})
        first = _parse_iso(meta["first"]) if "first" in meta and count != 0 else None  # exact (ingest)
        fp = {}  # the earliest problem per resource; one before the cut is a history problem (S2-10)
        for rid, line in _read_json(self.dir / "problems.json", {}).items():
            a = _alert_line(line)
            if a.timestamp < cut:
                fp[rid] = a
        seen = {rid: {src: IdList(ids) for src, ids in by.items()}  # every stored alert's, buffer included
                for rid, by in _read_json(self.dir / "seen.json", {}).items()}
        return buf, PartitionHistory(self, {c: cut}, {c: count}, {c: first}, {c: fp}, {c: seen})


class PartitionHistory(History):
    """History read from daily partitions: a historical window reads only the days it overlaps."""

    def __init__(self, store: PartitionStore, cut: dict[str, datetime], counts: dict[str, Any],
                 first: dict[str, datetime | None], first_problem: dict[str, dict[str, Alert]],
                 seen: dict[str, dict[str, dict[str, Any]]]) -> None:
        super().__init__(lambda: store._read(store.days), cut, counts, first, first_problem, seen,
                         seen_includes_buffer=True)
        self.store = store

    def alerts(self, country: str, start: datetime | None = None, end: datetime | None = None) -> Iterator[Alert]:
        cut = self.cut.get(country)
        if cut is None or country != self.store.country:
            return iter(())
        lo = start.astimezone(timezone.utc).strftime("%Y-%m-%d") if start is not None else ""
        hi = min(cut, end).astimezone(timezone.utc).strftime("%Y-%m-%d") if end is not None else cut.strftime("%Y-%m-%d")
        days = [d for d in self.store.days if lo <= d <= hi]
        return (a for a in self.store._read(days) if a.timestamp < cut
                and (start is None or a.timestamp >= start) and (end is None or a.timestamp <= end))


def main(argv: list[str] | None = None) -> None:
    import argparse
    p = argparse.ArgumentParser(description="CMON history store: ingest synthetic JSON Lines alert files into "
                                            "per-country daily partitions (for python -m cmon.web --store).")
    p.add_argument("store", help="history store directory")
    p.add_argument("files", nargs="+", help="JSON Lines alert files")
    p.add_argument("--country", help="ingest this country only")
    a = p.parse_args(argv)
    print(json.dumps(ingest(a.files, a.store, a.country.upper() if a.country else None)))


if __name__ == "__main__":
    main()
