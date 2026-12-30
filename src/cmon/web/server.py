"""Local analyst web app: ``python -m cmon.web``.

Standard library only (``http.server``): no third-party packages, no external
network calls, no LLM. The page loads no external fonts or scripts in this mode.

By default it listens on 127.0.0.1 only. ``--host 0.0.0.0`` makes it reachable
from other devices on the same network (for example a phone on office Wi-Fi);
there is no login, so only do that on a trusted network with synthetic data.

``--export FILE`` writes a self-contained HTML preview instead of serving. The
preview embeds the briefing and runs the same workflow rules in the browser,
keeping its incidents in that browser only. It calls nothing unless
``--web-fonts`` is given, which loads the typeface from Google Fonts.

Names are typed in, not authenticated: the four-eyes check compares names and
is a workflow aid for this prototype, not an access control.

``GET /api/incidents/<id>/ledger`` returns the incident's decision-ledger
entries and the verification result of its country's hash chain
(tamper-evident, not tamper-proof). No route changes or deletes ledger
entries: ``PUT``, ``PATCH`` and ``DELETE`` on any incident route, and ``POST``
to a ledger route, get 405 and are recorded in the ledger as ``access_denied``
by "unauthenticated request" (at most one logged per incident per minute; the
rest are counted into the next logged entry). Every write route requires
``Content-Type: application/json``; other requests get 415 and are not logged.

Country scope (R10.3, R10.9, SEG-2). ``--dataset mobile`` needs ``--country``
and serves that one country's report (``cmon.mobile_scenario.load_bundle`` and
``cmon.intelligence.analyse``). Any dataset can be limited with ``--country``.
A country-scoped server answers ``/api/state`` only with ``?country=`` (400
without it). An ID that belongs to another country gets the same 404 as an
unknown ID, and the attempt is logged as ``access_denied`` in that country's
chain; an ID that exists in no country is not logged. ``--export`` of the
mobile dataset needs ``--country`` and contains only that country.
"""

from __future__ import annotations

import argparse
import json
import re
import threading
from collections import OrderedDict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timedelta, timezone
from importlib import resources
from typing import Any, Mapping
from urllib.parse import parse_qs, unquote

from cmon.briefing import Briefing, build_briefing
from cmon.grouping import group_alerts
from cmon.ledger import LedgerImmutableError
from cmon.models import Alert
from cmon.gcpause import paused
from cmon.ledger import chain_version
from cmon.window import wants_window
from cmon.workflow import IncidentStore, WorkflowError

MAX_BODY = 64 * 1024
_INCIDENT_PATH = re.compile(
    r"^/api/incidents/(INC-[0-9A-F]{8})/(review|review-group|review-class|submit|decision|call|follow-up|remove-groups)$")
# The key may arrive percent-encoded (the browser encodes ":" as %3A, W10-01); it is
# decoded once and must then be a plain situation key.
_SITUATION_PATH = re.compile(r"^/api/situations/([A-Za-z0-9_.:%-]{1,240})/open$")
_SITUATION_KEY = re.compile(r"[A-Za-z0-9_.:-]{1,80}")
_LEDGER_PATH = re.compile(r"^/api/incidents/(INC-[0-9A-F]{8})/ledger(?:/([0-9]{1,9}))?$")
# Any route under one incident: a change attempt here is recorded before it is refused.
_ANY_INCIDENT_PATH = re.compile(r"^/api/incidents/(INC-[0-9A-F]{8})(?:/.*)?$")
MUTATING = ("PUT", "PATCH", "DELETE")
# Sprint 1 portal routes and their one allowed method (contracts sections 2-4; /api/progressive is Omar's).
PORTAL_ROUTES = {"/api/kb": "GET", "/api/intake/samples": "GET", "/api/intake/dry-run": "POST",
                 "/api/noise.csv": "GET"}
FONT_LINK = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
             '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
             'family=Schibsted+Grotesk:wght@400;500;700&display=swap">')


def load_alerts(dataset: str, seed: int = 42, incidents: int = 40, related_ratio: float = 0.3) -> list[Alert]:
    if dataset == "shift":
        from cmon.scenario import shift_alerts
        return shift_alerts()
    if dataset == "demo":
        from cmon.demo import demo_alerts
        return demo_alerts()
    if dataset == "synthetic":
        from cmon.synthetic import generate_dataset
        return generate_dataset(incidents, seed=seed, related_ratio=related_ratio).alerts
    raise ValueError(f"unknown dataset: {dataset}")


@paused
def raw_briefing(alerts: list[Alert]) -> Briefing:
    """The briefing of a raw-alert dataset (shift, demo, synthetic) from ``analyse()`` with no reference
    data (EX-3, P2-3): per country, then in the briefing order (recommendation, first seen, group ID).
    Its groups, IDs, lead alerts and recommendations equal ``build_briefing(group_alerts(alerts))``
    (tests/test_progressive.py)."""
    from cmon.intelligence import analyse
    if not alerts:
        return build_briefing(group_alerts(alerts))
    reports = analyse(alerts)
    items = sorted((i for r in reports.values() for i in r.briefing.items),
                   key=lambda i: (i.recommendation.priority, i.group.first_seen, i.group.group_id))
    first = next(iter(reports.values())).briefing
    return Briefing(items=tuple(items), total_alerts=sum(r.briefing.total_alerts for r in reports.values()),
                    config=first.config)


def make_store(alerts: list[Alert] | None = None, *, buffer: Any = None, source: Any = None,
               **kwargs: Any) -> IncidentStore:
    """A raw-alert store. Uploaded mode (default, ``buffer=None``): every alert is analysed, as before.
    Operational mode (O5, ``buffer`` a cmon.buffer.BufferConfig): only each country's buffer (its operational
    horizon) is loaded and analysed; older alerts stay in their source (``source``: a re-readable callable, e.g.
    cmon.buffer.jsonl_source; default the given list) and are read only by historical requests."""
    if buffer is None:
        return IncidentStore(raw_briefing(list(alerts if alerts is not None else source())), **kwargs)
    from cmon.buffer import operational
    src = source if source is not None else (lambda: alerts)
    return buffered_store(*operational(src, buffer), buffer, **kwargs)


def buffered_store(buf: list[Alert], history: Any, buffer: Any, **kwargs: Any) -> IncidentStore:
    """An operational store from a buffer and its history (cmon.buffer.operational or jsonl_operational)."""
    store = IncidentStore(raw_briefing(buf), **kwargs)
    store.history, store.buffer_config = history, buffer
    return store


# O5: historical requests (a window starting before an operational buffer) read the history source; at most
# one runs at a time, so they cannot pile up. Operational requests never wait on it.
_HISTORICAL = threading.BoundedSemaphore(1)


STREAM_OVER = 8 * 1024 * 1024  # P-2: a JSON body larger than this is streamed, not built whole


def _json_parts(v: Any, depth: int = 0) -> Any:
    """``json.dumps(v)`` in pieces: the top two levels of dicts (string keys) and lists are walked here and every
    deeper value is encoded whole by json.dumps (the C encoder), so the joined pieces are byte-for-byte the same."""
    if depth < 2 and isinstance(v, dict) and all(type(k) is str for k in v):
        yield "{"
        for i, (k, x) in enumerate(v.items()):
            yield (", " if i else "") + json.dumps(k) + ": "
            yield from _json_parts(x, depth + 1)
        yield "}"
    elif depth < 2 and type(v) in (list, tuple):
        yield "["
        for i, x in enumerate(v):
            if i:
                yield ", "
            yield from _json_parts(x, depth + 1)
        yield "]"
    else:
        yield json.dumps(v)


def json_body(data: Any, limit: int = STREAM_OVER) -> tuple[bytes, Any]:
    """The bytes of ``json.dumps(data)`` (UTF-8): (whole body, None) when it is at most ``limit`` bytes, else
    (the first part, an iterator over the rest in about 1 MB chunks), so a storm-sized payload is never held as
    one string plus its bytes. Same bytes either way (the output is ASCII)."""
    chunks = _json_parts(data)
    head: list[str] = []
    size = 0
    for part in chunks:
        head.append(part)
        size += len(part)
        if size > limit:
            def rest() -> Any:
                buf, n = [], 0
                for p in chunks:
                    buf.append(p)
                    n += len(p)
                    if n >= 1 << 20:
                        yield "".join(buf).encode("utf-8")
                        buf, n = [], 0
                if buf:
                    yield "".join(buf).encode("utf-8")
            return "".join(head).encode("utf-8"), rest()
    return "".join(head).encode("utf-8"), None


def _fork_available() -> bool:
    import multiprocessing as mp
    import sys
    return sys.platform.startswith("linux") and "fork" in mp.get_all_start_methods()


def run_historical(fn: Any, *args: Any) -> Any:
    """Run ``fn(*args)`` for a historical request in a forked, lower-priority child process (R-4: history
    never slows operations; a thread would share the interpreter lock with the operational requests). The child
    reads the store copy-on-write and returns the result through a pipe. One historical request at a time.
    Where fork is not available (not Linux), the call runs in this thread, still one at a time."""
    if not _fork_available():
        with _HISTORICAL:
            return fn(*args)
    import multiprocessing as mp
    import os
    import warnings
    ctx = mp.get_context("fork")
    with _HISTORICAL:
        recv, send = ctx.Pipe(duplex=False)

        def child() -> None:
            global _HISTORICAL
            from cmon import gcpause, intelligence
            _HISTORICAL = threading.BoundedSemaphore(1)  # locks other threads held at fork time are not ours
            intelligence._ANALYSE_LOCK = threading.Lock()
            gcpause._lock, gcpause._depth, gcpause._restore = threading.Lock(), 0, False
            try:
                os.nice(10)
            except OSError:
                pass
            try:
                send.send(("ok", fn(*args)))
            except BaseException as exc:  # noqa: BLE001 - reported to the parent, which raises it
                send.send(("error", f"{type(exc).__name__}: {exc}"))

        with warnings.catch_warnings():  # the server is threaded; the child touches only its own locks above
            warnings.filterwarnings("ignore", message=".*fork.*", category=DeprecationWarning)
            proc = ctx.Process(target=child, daemon=True)
            proc.start()
        send.close()
        try:
            kind, value = recv.recv()
        except EOFError:
            kind, value = "error", "the historical worker ended without a result"
        finally:
            recv.close()
            proc.join()
    if kind == "error":
        raise RuntimeError(value)
    return value


def is_historical(store: IncidentStore, country: str | None, query: Mapping[str, str]) -> bool:
    """True when ``query`` asks an operational buffer for a window that starts before the buffer (O5)."""
    history = getattr(store, "history", None)
    if history is None or country is None or history.cut.get(country) is None or not wants_window(query):
        return False
    from cmon.window import WindowError, parse_window
    idx = country_index(store, country)
    if idx.as_of is None:
        return False
    try:
        win = parse_window({k: query[k] for k in ("window", "from", "to", "as_of") if k in query}, idx.as_of)
    except (WindowError, ValueError):
        return False  # the route answers 400
    return win.start < history.cut[country] and history.counts.get(country) != 0


@paused
def load_mobile(snapshot: str = "T2", variant: str = "base") -> dict[str, Any]:
    """The mobile-banking scenario analysed per country (Dev-2's load_bundle and analyse, I-11, I-15)."""
    from cmon.intelligence import analyse
    from cmon.mobile_scenario import load_bundle
    b = load_bundle(snapshot, variant)
    return analyse(b.alerts, b.heartbeats, reference=b.reference, as_of=b.as_of,
                   coverage_start=getattr(b, "coverage_start", None))  # SD-3 K3 (W6d-Q7)


def make_country_store(reports: dict[str, Any], country: str, roles: dict[str, Any] | None = None,
                       **kwargs: Any) -> IncidentStore:
    if country not in reports:
        raise ValueError(f"no data for country {country!r}; available: {', '.join(sorted(reports))}")
    return IncidentStore.from_report(reports[country], roles=roles or {"*": {country}}, **kwargs)


UNSCOPED_BANNER = "Multi-country demonstration view: not country-segregated (prototype only)"  # R10.10


def page_boot(app: "App") -> dict[str, Any]:
    """Boot data of the served page; an unscoped server carries the R10.10 banner."""
    boot: dict[str, Any] = {"mode": "server", "dataset": app.dataset, "country": app.country,
                            **getattr(app.store, "scenario", {}), **situations_boot(app.store)}
    if app.country is None:
        boot["banner"] = UNSCOPED_BANNER
    return boot


def situations_boot(store: IncidentStore) -> dict[str, Any]:
    """The read-only Situations view data (Dev-2's situations_view) for a report store, one country."""
    if store.report is None:
        return {}
    from cmon.intelligence import situations_view
    return {"situations": situations_view(store.report)}


def progressive_payload(store: IncidentStore, country: str) -> dict[str, Any] | None:
    """The cmon.progressive/1 view of one country. A mobile store reloads its scenario's reference
    data and heartbeats (``store.scenario``); a raw-alert store is analysed with no reference data."""
    from cmon.progressive import progressive_for_store
    reference, heartbeats = None, ()
    if store.report is not None and getattr(store, "scenario", None):
        from cmon.mobile_scenario import load_bundle
        b = load_bundle(store.scenario["snapshot"], store.scenario["variant"])
        reference = (b.reference or {}).get(country)
        heartbeats = [h for h in b.heartbeats if h.country == country]
    return progressive_for_store(store, country, reference, heartbeats)


def analysis_inputs(store: IncidentStore, country: str) -> dict[str, Any]:
    """The inputs behind a store, for a windowed re-analysis: alerts, heartbeats, reference data,
    as_of and coverage start. A mobile store reloads its scenario; a raw-alert store uses its briefing's
    alerts with no reference data, as of its last alert. ValueError when they cannot be rebuilt."""
    from cmon.progressive import briefing_alerts
    if store.report is not None:
        if not getattr(store, "scenario", None):
            raise ValueError("this report store has no scenario to re-analyse")
        from cmon.mobile_scenario import load_bundle
        b = load_bundle(store.scenario["snapshot"], store.scenario["variant"])
        return {"alerts": [a for a in b.alerts if a.country == country],
                "heartbeats": [h for h in b.heartbeats if h.country == country],
                "reference": (b.reference or {}).get(country), "as_of": b.as_of[country],
                "coverage_start": (b.coverage_start or {}).get(country)}
    mine = [a for a in briefing_alerts(store.briefing.items) if a.country == country]
    return {"alerts": mine, "heartbeats": [], "reference": None,
            "as_of": max((a.timestamp for a in mine), default=None), "coverage_start": None}


class CountryIndex:
    """O3: one country's analysis inputs, time-sorted once, so a window is a bisect, not a scan of the
    whole store. Alerts by (timestamp, alert_id) and heartbeats by timestamp; analyse() does not depend on
    input order, so the windowed report is the same as from the unsorted list."""

    def __init__(self, inp: dict[str, Any]) -> None:
        import bisect
        self._bisect = bisect
        self.alerts = sorted(inp["alerts"], key=lambda a: (a.timestamp, a.alert_id))
        self.times = [a.timestamp for a in self.alerts]
        self.heartbeats = sorted(inp["heartbeats"], key=lambda h: h.timestamp)
        self.beat_times = [h.timestamp for h in self.heartbeats]
        self.reference, self.as_of = inp["reference"], inp["as_of"]
        self.coverage_start = inp["coverage_start"]
        self.by_resource: dict[str, list[Alert]] = {}
        for a in self.alerts:
            self.by_resource.setdefault(a.resource_id, []).append(a)
        self.resource_times = {r: [a.timestamp for a in v] for r, v in self.by_resource.items()}

    def supplied(self) -> dict[str, Any]:
        """Item 6: the supplied knowledge over the whole country dataset (cached), for knowledge_basis and
        capabilities that do not change with the window's contents."""
        if getattr(self, "_supplied", None) is None:
            from cmon.noise import supplied_knowledge
            rids = set(self.by_resource) | getattr(self, "history_resources", set())  # O5: the whole dataset
            self._supplied = supplied_knowledge(self.reference, rids, bool(self.heartbeats))
        return self._supplied

    def _span(self, times: list, start: datetime, end: datetime) -> tuple[int, int]:
        return self._bisect.bisect_left(times, start), self._bisect.bisect_right(times, end)

    def window(self, win: Any) -> tuple[list[Alert], list[Any]]:
        lo, hi = self._span(self.times, win.start, win.end)
        blo, bhi = self._span(self.beat_times, win.start, win.end)
        return self.alerts[lo:hi], self.heartbeats[blo:bhi]

    def before(self, start: datetime, resources: set) -> list[Alert]:
        """For S2-10: the alerts earlier than ``start`` on the given (country, resource) pairs, walking back
        from ``start`` and stopping at the first one the engine reads as a problem (BASE vocabulary, as
        outside_window_recoveries groups them). That alert alone decides whether the resource had a problem
        before the window, so older history is never read."""
        from cmon.classify import EventType, classify
        from cmon.vocabulary import BASE_VOCABULARY
        out: list[Alert] = []
        history = getattr(self, "first_problem", None) or {}
        for _, rid in sorted(resources):
            mine = self.by_resource.get(rid) or []
            found = False
            for i in range(self._bisect.bisect_left(self.resource_times[rid], start) - 1, -1, -1) if mine else ():
                out.append(mine[i])
                if classify(mine[i], BASE_VOCABULARY).event_type is not EventType.RECOVERY:
                    found = True
                    break
            old = history.get(rid)  # O5: no problem in the buffer; the resource's earliest one in history
            if not found and old is not None and old.timestamp < start:
                out.append(old)
        return out


def country_index(store: IncidentStore, country: str) -> CountryIndex:
    """The store's CountryIndex for ``country``, built on first use and kept on the store. It is rebuilt
    when the store's briefing (raw upload) or scenario (mobile) changes."""
    scenario = tuple(sorted((getattr(store, "scenario", None) or {}).items()))
    cache = store.__dict__.setdefault("_country_index", {})
    hit = cache.get(country)
    if hit is None or hit[0] is not store.briefing or hit[1] != scenario:
        hit = cache[country] = (store.briefing, scenario, CountryIndex(analysis_inputs(store, country)))
        history = getattr(store, "history", None)  # O5: history problems for S2-10, from the start-up index
        hit[2].first_problem = history.first_problem.get(country, {}) if history is not None else {}
        hit[2].history_resources = history.resources(country) if history is not None else set()
    return hit[2]


def _as_of_source(store: IncidentStore, query: Mapping[str, str]) -> str:
    """Which reference time the analysis used (echoed): an explicit ``as_of`` or ``to`` from the request,
    the scenario's declared as_of, or, for a raw upload, its latest alert."""
    if "to" in query:
        return "request (to)"
    if "as_of" in query:
        return "request (as_of)"
    return "scenario as_of" if store.report is not None else "latest alert in the dataset"


@paused
def windowed(store: IncidentStore, country: str, query: dict[str, str]) -> dict[str, Any]:
    """The analysis of one country restricted to the requested window (cmon.window): alerts are filtered
    by timestamp before analyse(), which runs as of the window end. Read-only: the result never touches
    the store, its incidents or its ledger. Returns {window, report or None, reference, heartbeats, store}."""
    from cmon.intelligence import analyse
    from cmon.window import outside_window_recoveries, parse_window
    idx = country_index(store, country)  # O3: bisect the time-sorted index instead of scanning the store
    if idx.as_of is None:
        raise ValueError("no alerts to analyse")
    win = parse_window(query, idx.as_of)
    kept, beats = idx.window(win)
    history = getattr(store, "history", None)
    older = []
    if history is not None and history.cut.get(country) is not None and win.start < history.cut[country] \
            and history.counts.get(country) != 0:  # None: not counted (no partition index), so read
        older = list(history.alerts(country, win.start, win.end))  # O5: an explicit historical window
        kept = older + list(kept)
    total = len(idx.alerts) + ((history.counts.get(country) or 0) if history is not None else 0)
    meta = win.to_dict(total, len(kept))
    meta["as_of_source"] = _as_of_source(store, query)
    if history is not None:  # O5: which alerts the answer read (only operational stores have a history)
        meta["source"] = "buffer and history" if older or is_historical(store, country, query) else "buffer"
        meta["buffer"] = {**store.buffer_config.to_dict(), **history.describe(country), "buffer_alerts": len(idx.alerts)}
    meta["recoveries_problem_outside_window"] = []
    if not kept:
        return {"window": meta, "report": None, "reference": idx.reference, "heartbeats": beats,
                "store": IncidentStore(build_briefing(group_alerts([])))}
    ref = {country: idx.reference} if idx.reference is not None else None
    cov = idx.coverage_start
    report = analyse(kept, beats, ref, {country: win.end},
                     coverage_start={country: max(cov, win.start) if cov else win.start})[country]
    wanted = {(g.country, g.resource_id) for g in report.groups if g.is_recovery and g.linked_group_id is None}
    meta["recoveries_problem_outside_window"] = (
        outside_window_recoveries(report.groups, idx.before(win.start, wanted), win) if wanted else [])
    view_store = (IncidentStore.from_report(report, roles={"*": {country}}) if store.report is not None
                  else IncidentStore(report.briefing))
    return {"window": meta, "report": report, "reference": idx.reference, "heartbeats": beats,
            "store": view_store}


@paused
def noise_payload(store: IncidentStore, country: str, dataset: str, query: dict[str, str]) -> dict[str, Any]:
    """cmon.noise/1 (contracts 7.2). With no window parameter the dataset's declared mode applies
    (operational: last 2 h before as_of; uploaded: the whole dataset) and the echo says ``defaulted``."""
    return noise_with_groups(store, country, dataset, query)[0]


def noise_with_groups(store: IncidentStore, country: str, dataset: str,
                      query: dict[str, str]) -> tuple[dict[str, Any], list[Any]]:
    """:func:`noise_payload` and the analysed groups behind it (for the CSV severity filter, L-2)."""
    from cmon import noise
    from cmon.intelligence import analyse
    from cmon.window import default_query, scenario_mode, wants_window
    q = {k: query[k] for k in ("window", "from", "to", "as_of") if k in query}
    defaulted = not wants_window(q)
    if defaulted:
        try:
            mode = scenario_mode(dataset, (getattr(store, "scenario", None) or {}).get("variant"))
        except KeyError:  # contracts 3.6: the mode is declared, never guessed
            raise ValueError(f"dataset {dataset!r} declares no mode (operational or uploaded); "
                             f"pass window=<preset> or from= and to=") from None
        explicit = q.get("as_of")
        q = default_query(mode)
        if q and explicit:  # operational default (2 h) counted back from the requested reference time
            q["as_of"] = explicit
        elif explicit:  # uploaded: whole dataset up to the requested reference time
            q = {"as_of": explicit}
    if wants_window(q):
        w = windowed(store, country, q)
        win = {**w["window"], "defaulted": defaulted}
        echo = {k: win.pop(k) for k in ("source", "buffer") if k in win}  # O5: once, on the payload's window
        supplied = country_index(store, country).supplied()
        if w["report"] is None:
            out, groups = noise.empty(country, win, reference=w["reference"], supplied=supplied), []
        else:
            out = noise.assess(w["report"], w["reference"], heartbeats=w["heartbeats"], window=win,
                               ledger=store.ledger.entries(country), supplied=supplied)
            groups = list(w["report"].groups)
        if echo and isinstance(out.get("window"), dict):
            out["window"] = {**out["window"], **echo}
        return out, groups
    inp = analysis_inputs(store, country)  # uploaded dataset, whole range
    total = len(inp["alerts"])
    if "as_of" in q:  # explicit reference time for an upload: alerts after it do not exist yet
        from cmon.window import parse_time
        inp["as_of"] = parse_time("as_of", q["as_of"])
        inp["alerts"] = [a for a in inp["alerts"] if a.timestamp <= inp["as_of"]]
        inp["heartbeats"] = [h for h in inp["heartbeats"] if h.timestamp <= inp["as_of"]]
    supplied = country_index(store, country).supplied()
    if not inp["alerts"]:
        return noise.empty(country, None, reference=inp["reference"], supplied=supplied), []
    first = min(a.timestamp for a in inp["alerts"])
    ref = {country: inp["reference"]} if inp["reference"] is not None else None
    report = analyse(inp["alerts"], inp["heartbeats"], ref, {country: inp["as_of"]},
                     coverage_start={country: inp["coverage_start"]} if inp["coverage_start"] else None)[country]
    iso = lambda t: t.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")  # noqa: E731
    win = {"preset": None, "from": iso(first), "to": iso(inp["as_of"]), "as_of": iso(inp["as_of"]),
           "kind": "full", "defaulted": True, "alerts_total": total,
           "alerts_in_window": len(inp["alerts"]), "alerts_excluded": total - len(inp["alerts"]),
           "excluded_outside_window": total - len(inp["alerts"]), "as_of_source": _as_of_source(store, q),
           "recoveries_problem_outside_window": [], "note": "whole dataset (uploaded mode)"
           + ("" if total == len(inp["alerts"]) else "; alerts after the requested as_of are not included")}
    return noise.assess(report, inp["reference"], heartbeats=inp["heartbeats"] or None, window=win,
                        ledger=store.ledger.entries(country), supplied=supplied), list(report.groups)


def alert_gaps_payload(store: IncidentStore, country: str, query: dict[str, str],
                       dataset: str | None = None) -> dict[str, Any] | None:
    """cmon.alert-gaps/1. A mobile store: the scenario's alerts, reference data, heartbeats and the bundled
    Defined Alerts / location samples (Dev-2, alert_gaps.sample_alert_gaps). A raw-alert store (an upload):
    the same inputs and as_of as /api/noise (analysis_inputs: the last alert) and whatever Intake supplies for
    the country; with nothing supplied, a 200 payload whose capabilities are all unavailable. None only for a
    report store without its scenario. Raises ValueError for a malformed window (400)."""
    q = {k: query[k] for k in ("window", "from", "to", "as_of") if k in query}  # an empty value is a 400, as noise
    if store.report is not None and getattr(store, "scenario", None):
        from cmon.alert_gaps import sample_alert_gaps
        return sample_alert_gaps(country, q, snapshot=store.scenario["snapshot"], variant=store.scenario["variant"])
    if store.report is not None:
        return None
    from cmon.alert_gaps import raw_alert_gaps
    from cmon.window import UPLOADED, scenario_mode
    try:
        mode = scenario_mode(dataset or "", None)
    except KeyError:
        mode = UPLOADED  # an upload with no declared mode: the whole dataset, as PortalData.mode()
    hist = gap_history(store, country)  # O5-gaps: the cached time-sorted index; only the window is read
    idx = country_index(store, country)
    out = raw_alert_gaps(country, hist, (), idx.as_of, q, reference=idx.reference, mode=mode)
    history = getattr(store, "history", None)
    w = out.get("window")
    if history is not None and isinstance(w, dict):  # O5: which alerts the answer read
        w["source"] = "buffer and history" if is_historical(store, country, q) else "buffer"
        w["buffer"] = {**store.buffer_config.to_dict(), **history.describe(country), "buffer_alerts": len(idx.alerts)}
    return out


def gap_history(store: IncidentStore, country: str) -> Any:
    """The alert_gaps.GapHistory behind /api/alert-gaps (Dev-2, O5-gaps), cached on the CountryIndex. On an
    operational buffer (O5) its whole-dataset facts (total, earliest alert, which tools alerted on which
    resource) cover the history too, from the start-up summaries; history alerts are read only by a window that
    starts before the buffer. Elsewhere (uploaded) it is GapHistory.of(index): every stored alert."""
    from cmon.alert_gaps import GapHistory
    idx = country_index(store, country)
    history = getattr(store, "history", None)
    if history is None:
        return GapHistory.of(idx, country)
    hit = getattr(idx, "_gap_history", None)
    if not getattr(hit, "o5_buffered", False) or hit.country != country:
        hit = idx._gap_history = _buffered_gap_history_class()(country, idx, history)
    return hit


_BUFFERED_GAP_HISTORY: list[type] = []


def _buffered_gap_history_class() -> type:
    if _BUFFERED_GAP_HISTORY:
        return _BUFFERED_GAP_HISTORY[0]
    from cmon.alert_gaps import GapHistory

    class BufferedGapHistory(GapHistory):
        """GapHistory over an operational buffer plus its history (O5)."""

        o5_buffered = True

        def __init__(self, country: str, idx: "CountryIndex", history: Any) -> None:
            super().__init__(country, idx.alerts, idx.heartbeats, presorted=True)
            self.history, self.cut = history, history.cut.get(country)
            self.total = len(self.alerts) + (history.counts.get(country) or 0)
            first = history.first.get(country)
            if first is not None and (self.earliest is None or first < self.earliest):
                self.earliest = first
            self.seen = history.seen_all(country, self.alerts)

        def window(self, start: datetime, end: datetime) -> tuple[list[Any], list[Any]]:
            kept, beats = super().window(start, end)
            if self.cut is not None and start < self.cut and self.history.counts.get(self.country) != 0:
                older = sorted(self.history.alerts(self.country, start, end),
                               key=lambda a: (a.timestamp, a.alert_id))
                kept = older + kept
            return kept, beats

    _BUFFERED_GAP_HISTORY.append(BufferedGapHistory)
    return BufferedGapHistory


def render_page(boot: dict[str, Any], external_fonts: bool = False) -> str:
    html = resources.files("cmon.web").joinpath("index.html").read_text(encoding="utf-8")
    payload = json.dumps(boot, separators=(",", ":")).replace("</", "<\\/")
    tag = f'<script id="cmon-boot" type="application/json">{payload}</script>'
    html = html.replace("<!--CMON_BOOT-->", tag + (FONT_LINK if external_fonts else ""), 1)
    return html


def export_preview(store: IncidentStore, dataset: str, web_fonts: bool = False, country: str | None = None) -> str:
    """Self-contained preview. With ``web_fonts`` it loads the typeface from Google Fonts
    (a third-party request); without it, it uses the system font and calls nothing.
    Every export is country-scoped and contains only that country (R10.3 d)."""
    if not country:
        raise ValueError(f"--export of the {dataset} dataset needs --country (exports are country-scoped, R10.3)")
    foreign = sorted({i.group.country for i in store.briefing.items} - {country})
    if foreign:
        raise ValueError(f"the store holds other countries ({', '.join(foreign)}); build it with --country")
    return render_page({"mode": "preview", "dataset": dataset, "country": country, **getattr(store, "scenario", {}),
                        "state": store.to_state(), **situations_boot(store)}, external_fonts=web_fonts)


class App:
    def __init__(self, store: IncidentStore, dataset: str, country: str | None = None,
                 other_ids: dict[str, str] | None = None, portal: Any = None) -> None:
        """``country``: the one country served (None for a legacy multi-country view).
        ``other_ids``: group, situation and record IDs of the other countries -> country,
        so attempts on them can be logged in the owner's chain (W5b-3)."""
        self.store, self.dataset, self.lock = store, dataset, threading.Lock()
        self.country, self.other_ids = country, dict(other_ids or {})
        self.portal = portal  # cmon.web.portal.PortalData for this country, or None (contracts section 4)
        self.countries = sorted(set(self.other_ids.values()) | ({country} if country else set()))
        if country is None and store.report is not None:
            raise ValueError("intelligence data is served only by country-scoped servers (R10.11); add --country")

    def _foreign(self, any_id: str, attempted: str, actor: str = "") -> tuple[int, dict[str, Any]] | None:
        """Same 404 as an unknown ID for another country's ID, logged in that country's chain."""
        owner = self.other_ids.get(any_id)
        if owner is None:
            for e in self.store.ledger.entries(incident_id=any_id):
                if e.action == "opened" and e.country != self.country:
                    owner = e.country
                    break
        if owner is None or owner == self.country:
            return None
        from cmon.workflow import UNAUTHENTICATED, clean_name
        who = clean_name(actor) if isinstance(actor, str) and clean_name(actor) else UNAUTHENTICATED
        role = "unknown" if who == UNAUTHENTICATED else "analyst"
        reason = f"outside this server's country scope ({self.country})"
        if self.country:  # A-4: this server does not hold the target chain
            self.store.record_out_of_scope(self.country, owner, who, role, attempted, reason, [self.country], [any_id])
        else:
            self.store.record_scope_refusal(owner, any_id, who, role, attempted, reason, [])
        return 404, {"error": f"unknown incident: {any_id}" if any_id.startswith("INC-") else "not found"}

    def _foreign_open(self, group_ids: list[str], situation_key: str | None, attempted: str,
                      actor: str = "") -> None:
        """A refused open of another country's situation or groups: one entry per refusal in the
        owner's chain, under the pseudo-record "open-attempt", with the situation key and the
        requested group IDs (R2.8 b, O-6; W10b2-03). Unknown IDs are not logged."""
        owners: dict[str, None] = {}
        for any_id in ([situation_key] if situation_key else []) + list(group_ids):
            owner = self.other_ids.get(any_id)
            if owner is not None and owner != self.country:
                owners.setdefault(owner, None)
        if not owners:
            return
        from cmon.workflow import OPEN_ATTEMPT, UNAUTHENTICATED, clean_name
        who = clean_name(actor) if isinstance(actor, str) and clean_name(actor) else UNAUTHENTICATED
        role = "unknown" if who == UNAUTHENTICATED else "analyst"
        for owner in owners:
            if self.country:  # A-4: logged in the serving chain, foreign IDs hashed
                ids = ([situation_key] if situation_key and self.other_ids.get(situation_key) == owner else []) + \
                    [g for g in group_ids if self.other_ids.get(g) == owner]
                self.store.record_out_of_scope(self.country, owner, who, role, attempted,
                                               f"outside this server's country scope ({self.country})",
                                               [self.country], ids)
                continue
            self.store.record_open_refusal(
                owner, who, role, attempted, f"outside this server's country scope ({self.country})",
                [self.country] if self.country else [],
                [g for g in group_ids if self.other_ids.get(g) == owner], situation_key)

    # O4: read-only analysis views (a valid same-country GET) run outside the request lock, so a portal poll
    # never blocks the incident screens, and their responses are cached per query and store state: the
    # briefing and report objects, the portal data and the country's ledger version (any workflow write
    # changes it). Refusals, ledger reads and every write still run under the lock, unchanged.
    ANALYSIS_ROUTES = frozenset({"/api/noise", "/api/alert-gaps", "/api/alert-gaps.csv", "/api/noise.csv"})
    WINDOWED_ROUTES = frozenset({"/api/state", "/api/situations", "/api/progressive"})
    CACHE_SIZE = 32

    def _analysis_key(self, method: str, path: str, query: dict[str, str]) -> tuple | None:
        if method != "GET" or self.country is None or query.get("country", "").upper() != self.country:
            return None
        if path not in self.ANALYSIS_ROUTES and not (path in self.WINDOWED_ROUTES and wants_window(query)):
            return None
        st = self.store
        return (path, tuple(sorted(query.items())), id(st.briefing), id(st.report), id(self.portal),
                chain_version(st.ledger, self.country))

    def handle(self, method: str, path: str, body: dict[str, Any] | None,
               query: dict[str, str] | None = None) -> tuple[int, dict[str, Any]]:
        query = query or {}
        key = self._analysis_key(method, path, query)
        if key is None:
            with self.lock:
                return self._route(method, path, body, query)
        cache = self.__dict__.setdefault("_analysis_cache", OrderedDict())
        with self.lock:  # only the cache bookkeeping is under the lock
            hit = cache.get(key)
            if hit is not None:
                cache.move_to_end(key)
                return hit[0], dict(hit[1])
        if is_historical(self.store, self.country, query):  # O5: never in the operational process's threads
            status, data = run_historical(self._route, method, path, body, query)
        else:
            status, data = self._route(method, path, body, query)
        if status == 200:
            with self.lock:
                cache[key] = (status, data)
                while len(cache) > self.CACHE_SIZE:
                    cache.popitem(last=False)
        return status, dict(data) if status == 200 else data

    def _route(self, method: str, path: str, body: dict[str, Any] | None,
               query: dict[str, str]) -> tuple[int, dict[str, Any]]:
        st = self.store
        if self.country is None and (_LEDGER_PATH.match(path) or _SITUATION_PATH.match(path)):
            # R10.11: no ledger reads, situations or intelligence-record routes without --country.
            return 404, {"error": "not found"}
        if path in PORTAL_ROUTES:  # Sprint 1 portal views (contracts sections 1-4), read-only
            return self._portal_route(method, path, body, query)
        if method == "GET" and path == "/api/state":
            if self.country is not None:
                want = query.get("country", "").upper()
                if not want:
                    return 400, {"error": "add ?country=<code>; this server holds one country's data"}
                if want != self.country:
                    if want in self.countries:  # A-4: in the serving chain
                        self.store.record_out_of_scope(self.country, want, "unauthenticated request", "unknown",
                                                       f"GET /api/state?country={want}",
                                                       f"outside this server's country scope ({self.country})",
                                                       [self.country], [])
                    return 404, {"error": "not found"}
            if self.country is not None and wants_window(query):  # read-only windowed view
                try:
                    w = windowed(st, self.country, query)
                except ValueError as exc:  # WindowError (a bad parameter) or no inputs to re-analyse
                    return 400, {"error": str(exc)}
                return 200, {**w["store"].to_state(), "dataset": self.dataset, "country": self.country,
                             "window": w["window"], "read_only": True}
            return 200, {**st.to_state(), "dataset": self.dataset, "country": self.country}
        if method == "GET" and path == "/api/situations":  # R16 (G-7, sprint-plan 9.10.6)
            if self.country is None or st.report is None:  # R10.11: country-scoped report servers only
                return 404, {"error": "not found"}
            want = query.get("country", "").upper()
            if not want:
                return 400, {"error": "add ?country=<code>; this server holds one country's data"}
            if want != self.country:
                if want in self.countries:  # A-4: logged in the serving chain
                    self.store.record_out_of_scope(self.country, want, "unauthenticated request", "unknown",
                                                   f"GET /api/situations?country={want}",
                                                   f"outside this server's country scope ({self.country})",
                                                   [self.country], [])
                return 404, {"error": "not found"}
            if wants_window(query):
                try:
                    w = windowed(st, self.country, query)
                except ValueError as exc:  # WindowError (a bad parameter) or no inputs to re-analyse
                    return 400, {"error": str(exc)}
                if w["report"] is None:
                    return 200, {"country": self.country, "situations": [], "groups": [], "window": w["window"]}
                return 200, {**w["store"].situations_payload(), "window": w["window"]}
            return 200, st.situations_payload()
        if method == "GET" and path == "/api/noise":  # cmon.noise/1 (contracts 7.2), read-only
            if self.country is None:
                return 404, {"error": "not found"}
            want = query.get("country", "").upper()
            if not want:
                return 400, {"error": "add ?country=<code>; this server holds one country's data"}
            if want != self.country:
                if want in self.countries:  # A-4: logged in the serving chain
                    self.store.record_out_of_scope(self.country, want, "unauthenticated request", "unknown",
                                                   f"GET /api/noise?country={want}",
                                                   f"outside this server's country scope ({self.country})",
                                                   [self.country], [])
                return 404, {"error": "not found"}
            try:  # with portal data: Omar's assess() plus breakdowns and savings (Tala, contracts 7.3)
                if self.portal is not None:
                    return 200, self.portal.noise({k: v for k, v in query.items() if k != "country"},
                                                  ledger=st.ledger.entries(self.country))
                return 200, noise_payload(st, self.country, self.dataset, query)
            except ValueError as exc:  # WindowError: a bad parameter
                return 400, {"error": str(exc)}
        if method == "GET" and path == "/api/progressive":  # cmon.progressive/1 (contracts section 1)
            if self.country is None:
                return 404, {"error": "not found"}
            want = query.get("country", "").upper()
            if not want:
                return 400, {"error": "add ?country=<code>; this server holds one country's data"}
            if want != self.country:
                if want in self.countries:  # A-4: logged in the serving chain
                    self.store.record_out_of_scope(self.country, want, "unauthenticated request", "unknown",
                                                   f"GET /api/progressive?country={want}",
                                                   f"outside this server's country scope ({self.country})",
                                                   [self.country], [])
                return 404, {"error": "not found"}
            if wants_window(query):
                from cmon.progressive import progressive_view
                try:
                    w = windowed(st, self.country, query)
                except ValueError as exc:  # WindowError (a bad parameter) or no inputs to re-analyse
                    return 400, {"error": str(exc)}
                if w["report"] is None:
                    return 200, {"schema": "cmon.progressive/1", "country": self.country, "overview": [],
                                 "co_occurrence": [], "co_occurrence_total": 0, "co_occurrence_truncated": False,
                                 "co_occurrence_note": "showing all 0 co-occurring pairs; supporting context only, "
                                                       "not evidence", "recurrence": [], "window": w["window"]}
                return 200, progressive_view(w["report"], w["reference"], heartbeats=w["heartbeats"],
                                             window=w["window"])
            try:
                view = progressive_payload(st, self.country)
            except ValueError:  # a report store built without its scenario: no reference data to show
                view = None
            return (200, view) if view is not None else (404, {"error": "not found"})
        if method == "GET" and path in ("/api/alert-gaps", "/api/alert-gaps.csv"):  # cmon.alert-gaps/1 (WS2)
            if self.country is None:
                return 404, {"error": "not found"}
            want = query.get("country", "").upper()
            if not want:
                return 400, {"error": "add ?country=<code>; this server holds one country's data"}
            if want != self.country:
                if want in self.countries:  # A-4: logged in the serving chain
                    self.store.record_out_of_scope(self.country, want, "unauthenticated request", "unknown",
                                                   f"GET /api/alert-gaps?country={want}",
                                                   f"outside this server's country scope ({self.country})",
                                                   [self.country], [])
                return 404, {"error": "not found"}
            from cmon import export
            try:
                if path.endswith(".csv"):  # D-9: filters are honoured and stated; an unknown parameter is a 400
                    export.check_params(query, ("country", "window", "from", "to", "as_of", *export.GAP_FILTERS))
                view = alert_gaps_payload(st, self.country, query, self.dataset)
                rows = export.gap_filter(view["findings"], query) if (view is not None and path.endswith(".csv")) else None
            except ValueError as exc:
                return 400, {"error": str(exc)}  # same text as /api/noise (cmon.window)
            if view is not None and path.endswith(".csv"):  # Tala's export.py: same guard and window row
                from cmon.alert_gaps import to_csv
                note = export.filter_comment(query, export.GAP_FILTERS, len(rows), len(view["findings"]))
                return 200, {"_csv": to_csv({**view, "findings": rows}, note), "_filename": f"cmon-alert-gaps-{self.country}.csv"}
            return (200, view) if view is not None else (404, {"error": "not found"})
        if method == "GET" and path == "/api/ledger/out-of-scope":  # R17 (A-4, G-8)
            if self.country is None:
                return 404, {"error": "not found"}
            want = query.get("country", "").upper()
            if not want:
                return 400, {"error": "add ?country=<code>; this server holds one country's data"}
            if want != self.country:
                if want in self.countries:
                    self.store.record_out_of_scope(self.country, want, "unauthenticated request", "unknown",
                                                   f"GET /api/ledger/out-of-scope?country={want}",
                                                   f"outside this server's country scope ({self.country})",
                                                   [self.country], [])
                return 404, {"error": "not found"}
            return 200, st.out_of_scope_ledger(self.country)
        ledger = _LEDGER_PATH.match(path)
        if method == "GET" and ledger and ledger.group(2) is None:
            if not st.has_incident(ledger.group(1)):
                return self._foreign(ledger.group(1), f"GET {path}") or (
                    404, {"error": f"unknown incident: {ledger.group(1)}"})
            return 200, st.incident_ledger(ledger.group(1))
        target = _ANY_INCIDENT_PATH.match(path)
        if (method in MUTATING or (method == "POST" and ledger)) and target:
            return self._refuse(method, path, target.group(1), ledger)
        if method in MUTATING:
            return 405, {"error": "method not allowed"}
        if method != "POST":
            return 404, {"error": "not found"}
        body = body or {}
        if path == "/api/incidents":
            gids = body.get("group_ids", [])
            if isinstance(gids, list):  # logged once under "open-attempt" if foreign; same error
                self._foreign_open([g for g in gids if isinstance(g, str) and g not in st.items],
                                   None, "POST /api/incidents", body.get("analyst", ""))
            inc = st.open_incident(gids, body.get("analyst", ""))
            return 201, st.incident_to_dict(inc)
        sit = _SITUATION_PATH.match(path)
        if sit:
            key = unquote(sit.group(1), errors="replace")  # an invalid escape cannot match the key rule
            if not _SITUATION_KEY.fullmatch(key):
                return 404, {"error": "not found"}
            if not st.has_situation(key):  # same error as unknown; logged under "open-attempt"
                acc = body.get("accepted_group_ids", [])
                self._foreign_open([g for g in acc if isinstance(g, str)] if isinstance(acc, list) else [],
                                   key, f"POST {path}", body.get("analyst", ""))
            inc = st.open_from_situation(key, body.get("accepted_group_ids", []), body.get("analyst", ""))
            return 201, st.incident_to_dict(inc)
        m = _INCIDENT_PATH.match(path)
        if not m:
            return 404, {"error": "not found"}
        incident_id, action = m.groups()
        if not st.has_incident(incident_id):
            # Log it if another country owns the ID; the response is the same
            # "unknown incident" either way (raised by the store below).
            self._foreign(incident_id, f"POST {path}", body.get("approver" if action == "decision"
                                                                 else "analyst", ""))
        if action == "review":
            inc = st.review(incident_id, body.get("alert_ids", []), body.get("analyst", ""),
                            reviewed=body.get("reviewed", True))
        elif action == "review-group":
            inc = st.review_group(incident_id, body.get("group_id", ""), body.get("shown_alert_ids", []),
                                  body.get("analyst", ""))
        elif action == "review-class":  # R13 (W7c): refusals are 400 and not logged (9.7.5 Q2)
            inc = st.review_class(incident_id, body.get("group_id", ""), body.get("class_key", ""),
                                  body.get("chunk_index", -1), body.get("shown_alert_ids", []),
                                  body.get("analyst", ""))
        elif action == "submit":
            inc = st.submit(incident_id, body.get("analyst", ""), body.get("recommendation", ""),
                            body.get("justification", ""), body.get("note", ""))
        elif action == "call":
            at = body.get("at")
            if at is not None:
                try:
                    at = datetime.fromisoformat(at) if isinstance(at, str) else None
                except ValueError:
                    at = None
                if at is None:
                    raise WorkflowError("the call time must be an ISO 8601 time with a UTC offset")
            inc = st.record_call(incident_id, body.get("analyst", ""), at, body.get("note", ""))
        elif action == "remove-groups":
            inc = st.remove_groups(incident_id, body.get("group_ids", []), body.get("analyst", ""),
                                   body.get("reason", ""))
        elif action == "follow-up":
            inc = st.follow_up_complete(incident_id, body.get("analyst", ""), body.get("external_ref", ""))
        else:
            inc = st.decide(incident_id, body.get("approver", ""), body.get("approve"),
                            body.get("comment", ""))
        return 200, st.incident_to_dict(inc)

    def _portal_route(self, method: str, path: str, body: dict[str, Any] | None,
                      query: dict[str, str]) -> tuple[int, dict[str, Any]]:
        """GET /api/kb, /api/intake/samples; POST /api/intake/dry-run. Country-scoped
        servers only (R10.11); another country's code is logged and gets the same 404 as /api/situations."""
        raw_csv = path == "/api/noise.csv" and self.portal is None  # L-2: a raw store serves the CSV too
        if self.country is None or (self.portal is None and not raw_csv):
            return 404, {"error": "not found"}
        if method != PORTAL_ROUTES[path]:  # S1-32: the views are read-only; a write attempt changes nothing
            return 405, {"error": "method not allowed"}
        want = query.get("country", "").upper()
        if not want:
            return 400, {"error": "add ?country=<code>; this server holds one country's data"}
        if want != self.country:
            if want in self.countries:
                self.store.record_out_of_scope(self.country, want, "unauthenticated request", "unknown",
                                               f"{method} {path}?country={want}",
                                               f"outside this server's country scope ({self.country})",
                                               [self.country], [])
            return 404, {"error": "not found"}
        if path == "/api/noise.csv":  # WS1 (contracts 7.2, 7.4): read-only, country-scoped
            from cmon import export
            try:  # D-9: source, severity and application are honoured and stated; an unknown parameter is a 400
                export.check_params(query, ("country", "window", "from", "to", "as_of", "minutes_per_alert_review",
                                            "cost_per_hour", "currency", *export.NOISE_FILTERS))
                if raw_csv:  # L-2: the same cmon.noise/1 payload as /api/noise on this store (no savings block)
                    payload, groups = noise_with_groups(self.store, self.country, self.dataset, query)
                    severity = {g.group_id: g.lead_alert.severity.name for g in groups}
                else:
                    payload = self.portal.noise({k: v for k, v in query.items() if k != "country" and k not in export.NOISE_FILTERS},
                                                ledger=self.store.ledger.entries(self.country))
                    severity = {g["group_id"]: g["severity"] for g in payload["groups"]}
            except ValueError as exc:  # WindowError, a bad savings assumption or an unknown parameter
                return 400, {"error": str(exc)}
            rows = export.noise_filter(payload["findings"], query, severity)
            note = export.filter_comment(query, export.NOISE_FILTERS, len(rows), len(payload["findings"]))
            return 200, {"_csv": export.rows_csv(export.FINDING_COLUMNS, (export._row(f) for f in rows),
                                                 export.window_comment(self.country, payload["window"]) + "; " + note),
                         "_filename": f"cmon-noise-{self.country}.csv"}
        if path == "/api/kb":
            return 200, self.portal.kb()
        if path == "/api/intake/samples":
            return 200, self.portal.samples()
        return self.portal.dry_run(body or {})  # body size is capped at 2 MB before parsing (_write)

    def _refuse(self, method: str, path: str, incident_id: str,
                ledger: re.Match[str] | None) -> tuple[int, dict[str, Any]]:
        if not self.store.has_incident(incident_id):
            return self._foreign(incident_id, f"{method} {path}") or (
                404, {"error": f"unknown incident: {incident_id}"})
        seq = int(ledger.group(2)) if ledger and ledger.group(2) else None
        try:
            self.store.refuse_ledger_change(incident_id, f"{method} {path}", seq)
        except LedgerImmutableError as exc:
            return 405, {"error": str(exc)}
        return 405, {"error": "method not allowed"}  # not reached: refuse_ledger_change always raises


def make_handler(app: App) -> type[BaseHTTPRequestHandler]:
    page = render_page(page_boot(app))
    portal_page = None
    if app.portal is not None:
        from cmon.web.portal import render_portal
        portal_page = render_portal(app.portal.boot(mode="server", app_href="/"))

    class Handler(BaseHTTPRequestHandler):
        server_version = "CMON"

        def log_message(self, fmt: str, *args: Any) -> None:  # keep the console quiet
            pass

        def _send(self, status: int, body: bytes | None, content_type: str, rest: Any = None) -> None:
            """``rest``: further byte chunks after ``body`` (a streamed body, sent without Content-Length; the
            HTTP/1.0 connection closes after it)."""
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            if rest is None:
                self.send_header("Content-Length", str(len(body or b"")))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self' 'unsafe-inline'; img-src 'self' data:")
            self.end_headers()
            self.wfile.write(body or b"")
            for chunk in rest or ():
                self.wfile.write(chunk)

        def _json(self, status: int, data: dict[str, Any]) -> None:
            head, rest = json_body(data)
            self._send(status, head, "application/json", rest)

        def do_GET(self) -> None:
            path, _, qs = self.path.partition("?")
            if path in ("/", "/index.html"):
                self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            elif path == "/portal" and portal_page is not None:
                self._send(200, portal_page.encode("utf-8"), "text/html; charset=utf-8")
            elif path == "/gaps":  # WS2 v1 page: fetches /api/alert-gaps (Dev-2)
                html = resources.files("cmon.web").joinpath("gaps.html").read_text(encoding="utf-8")
                self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
            else:
                query = {k: v[-1] for k, v in parse_qs(qs, max_num_fields=10).items()}
                status, data = app.handle("GET", path, None, query)
                if status == 200 and isinstance(data, dict) and "_csv" in data:  # /api/noise.csv, /api/alert-gaps.csv
                    return self._send(200, data["_csv"].encode("utf-8"), "text/csv; charset=utf-8")
                self._json(status, data)

        def do_PUT(self) -> None:
            self._write("PUT")

        def do_PATCH(self) -> None:
            self._write("PATCH")

        def do_DELETE(self) -> None:
            self._write("DELETE")

        def do_POST(self) -> None:
            self._write("POST")

        def _write(self, method: str) -> None:
            path, _, qs = self.path.partition("?")
            query = {k: v[-1] for k, v in parse_qs(qs, max_num_fields=10).items()}
            # JSON only, on every write route including the always-refused ones: a
            # cross-site form post cannot set this without a CORS preflight. Requests
            # rejected here are not logged, so other sites cannot fill the ledger.
            if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                return self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "send application/json"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._json(400, {"error": "invalid Content-Length"})
            if length < 0:
                return self._json(400, {"error": "invalid Content-Length"})
            from cmon.web.portal import INTAKE_MAX_BODY
            if length > (INTAKE_MAX_BODY if path == "/api/intake/dry-run" else MAX_BODY):
                return self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "request too large"})
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("expected a JSON object")
            except ValueError as exc:
                return self._json(400, {"error": f"invalid JSON: {exc}"})
            try:
                self._json(*app.handle(method, path, body, query))
            except WorkflowError as exc:
                self._json(400, {"error": str(exc)})

    return Handler


def serve(store: IncidentStore, dataset: str, host: str = "127.0.0.1", port: int = 8765,
          country: str | None = None, other_ids: dict[str, str] | None = None,
          portal: Any = None) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(App(store, dataset, country, other_ids, portal)))


def build_portal(args: argparse.Namespace, store: IncidentStore) -> Any:
    """The portal data for a country-scoped server or export (None without --country, R10.11)."""
    from cmon.web.portal import PortalData
    country = args.country.upper() if args.country else None
    if country is None:
        return None
    if args.dataset == "mobile":
        return PortalData.from_mobile(args.snapshot, args.variant, country, store.report)
    return PortalData.from_alerts(load_alerts(args.dataset, args.seed, args.incidents), args.dataset, country)


def build(args: argparse.Namespace) -> tuple[IncidentStore, dict[str, str]]:
    """The store for the chosen dataset and country, plus the other countries' IDs."""
    country = args.country.upper() if args.country else None
    roles = None
    if args.roles:
        with open(args.roles, encoding="utf-8") as fh:
            roles = {k: set(v) for k, v in json.load(fh).items()}
    if args.dataset == "mobile":
        if not country:
            raise SystemExit("--dataset mobile needs --country (one country per server, SEG-2)")
        try:
            reports = load_mobile(args.snapshot, args.variant)
        except ImportError as exc:
            raise SystemExit(f"the mobile dataset needs cmon.mobile_scenario and cmon.intelligence ({exc})") from None
        others: dict[str, str] = {}
        for c, r in reports.items():
            if c == country:
                continue
            others.update({g.group_id: c for g in r.groups})
            others.update({a.situation.situation_key: c for a in r.assessments})
        store = make_country_store(reports, country, roles)
        store.scenario = {"snapshot": args.snapshot, "variant": args.variant}  # storage scope (S1-36)
        return store, others
    if getattr(args, "store", None):  # O5: a history store (cmon.buffer daily partitions), operational mode
        if not country:
            raise SystemExit("--store needs --country (one country per server)")
        from cmon.buffer import BufferConfig, PartitionStore
        cfg = BufferConfig(max_window=timedelta(hours=args.horizon_hours))
        part = PartitionStore(args.store, country)
        if not part.days:
            raise SystemExit(f"no alerts for country {country} in the history store {args.store}")
        return buffered_store(*part.operational(cfg), cfg, roles=roles or {"*": {country}}), {}
    if getattr(args, "alerts", None):  # O5: alert files (JSON Lines); one country per server
        if not country:
            raise SystemExit("--alerts needs --country (one country per server)")
        from cmon.buffer import BufferConfig, jsonl_operational, jsonl_source
        src = jsonl_source(args.alerts)
        mine_src = lambda: (a for a in src() if a.country == country)  # noqa: E731
        if args.mode == "operational":
            cfg = BufferConfig(max_window=timedelta(hours=args.horizon_hours))
            store = buffered_store(*jsonl_operational(args.alerts, cfg, country), cfg, roles=roles or {"*": {country}})
        else:  # uploaded (default, approved): the whole dataset, as before
            store = make_store(source=mine_src, roles=roles or {"*": {country}})
        return store, {}
    alerts = load_alerts(args.dataset, args.seed, args.incidents)
    if country is None:
        return make_store(alerts), {}
    mine = [a for a in alerts if a.country == country]
    if not mine:
        raise SystemExit(f"no {args.dataset} alerts for country {country}")
    others = {g.group_id: g.country for g in group_alerts([a for a in alerts if a.country != country])}
    return make_store(mine, roles=roles or {"*": {country}}), others


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="CMON analyst web app (synthetic data only).")
    p.add_argument("--dataset", choices=["shift", "demo", "synthetic", "mobile"], default="shift")
    p.add_argument("--alerts", nargs="+", metavar="FILE",
                   help="serve these JSON Lines alert files instead of a bundled dataset (needs --country)")
    p.add_argument("--store", metavar="DIR",
                   help="serve one country from a history store (python -m cmon.buffer DIR FILE...) in operational "
                        "mode: start-up reads only the operational buffer's days (needs --country)")
    p.add_argument("--mode", choices=["uploaded", "operational"], default="uploaded",
                   help="with --alerts: uploaded (default) analyses the whole dataset; operational loads only "
                        "the operational buffer (O5) and reads older alerts only for historical windows")
    p.add_argument("--horizon-hours", type=float, default=24.0,
                   help="with --mode operational: the longest operational window (default 24, pending the "
                        "Owner's decision); the buffer adds the recovery-link horizon and the flap window")
    p.add_argument("--country", help="serve or export one country only (mandatory for mobile)")
    p.add_argument("--snapshot", default="T2", help="mobile dataset snapshot (T1 or T2)")
    p.add_argument("--variant", default="base", help="mobile dataset variant")
    p.add_argument("--roles", metavar="FILE",
                   help="JSON {name: [countries]} of synthetic country scopes (default: anyone, this country)")
    p.add_argument("--seed", type=int, default=42, help="synthetic dataset seed")
    p.add_argument("--incidents", type=int, default=40, help="synthetic dataset size")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--export", metavar="FILE", help="write a self-contained HTML preview and exit")
    p.add_argument("--page", choices=["app", "portal"], default="app",
                   help="with --export: the app (default) or the intelligence portal")
    p.add_argument("--app-href", default="",
                   help="with --export --page portal: file name of the matching app preview, for workflow links")
    p.add_argument("--web-fonts", action="store_true",
                   help="with --export: load the typeface from Google Fonts (a third-party request)")
    args = p.parse_args(argv)

    store, others = build(args)
    country = args.country.upper() if args.country else None
    if args.export:
        try:
            if args.page == "portal":
                from cmon.web.portal import export_portal
                if not country:
                    raise ValueError("the portal export needs --country (exports are country-scoped, R10.3)")
                html = export_portal(build_portal(args, store), app_href=args.app_href)
            else:
                html = export_preview(store, args.dataset, web_fonts=args.web_fonts, country=country)
        except ValueError as exc:  # a clean one-line message, not a traceback (W10b2-05)
            raise SystemExit(str(exc)) from None
        with open(args.export, "w", encoding="utf-8") as fh:
            fh.write(html)
        print(f"Wrote preview to {args.export}")
        return
    dataset = args.dataset
    if args.alerts or args.store:  # O5: the raw-store routes (no portal, which would load the whole dataset)
        dataset, portal = ("feed" if args.store or args.mode == "operational" else "upload"), None
    else:
        portal = build_portal(args, store)
    httpd = serve(store, dataset, args.host, args.port, country, others, portal)
    scope = f", country {country}" if country else ""
    print(f"CMON analyst app ({dataset} data{scope}): http://{args.host}:{httpd.server_port}/")
    if portal is not None:
        print(f"Intelligence portal: http://{args.host}:{httpd.server_port}/portal")
    if args.host not in ("127.0.0.1", "localhost"):
        print("Warning: reachable from other devices, with no login. Synthetic data only.")
    print("Press Ctrl+C to stop.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
