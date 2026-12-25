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
from datetime import datetime, timezone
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


def make_store(alerts: list[Alert], **kwargs: Any) -> IncidentStore:
    return IncidentStore(raw_briefing(alerts), **kwargs)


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
            self._supplied = supplied_knowledge(self.reference, self.by_resource, bool(self.heartbeats))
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
        for _, rid in sorted(resources):
            mine = self.by_resource.get(rid)
            if not mine:
                continue
            for i in range(self._bisect.bisect_left(self.resource_times[rid], start) - 1, -1, -1):
                out.append(mine[i])
                if classify(mine[i], BASE_VOCABULARY).event_type is not EventType.RECOVERY:
                    break
        return out


def country_index(store: IncidentStore, country: str) -> CountryIndex:
    """The store's CountryIndex for ``country``, built on first use and kept on the store. It is rebuilt
    when the store's briefing (raw upload) or scenario (mobile) changes."""
    scenario = tuple(sorted((getattr(store, "scenario", None) or {}).items()))
    cache = store.__dict__.setdefault("_country_index", {})
    hit = cache.get(country)
    if hit is None or hit[0] is not store.briefing or hit[1] != scenario:
        hit = cache[country] = (store.briefing, scenario, CountryIndex(analysis_inputs(store, country)))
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
    meta = win.to_dict(len(idx.alerts), len(kept))
    meta["as_of_source"] = _as_of_source(store, query)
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
        supplied = country_index(store, country).supplied()
        if w["report"] is None:
            return noise.empty(country, win, reference=w["reference"], supplied=supplied)
        return noise.assess(w["report"], w["reference"], heartbeats=w["heartbeats"], window=win,
                            ledger=store.ledger.entries(country), supplied=supplied)
    inp = analysis_inputs(store, country)  # uploaded dataset, whole range
    total = len(inp["alerts"])
    if "as_of" in q:  # explicit reference time for an upload: alerts after it do not exist yet
        from cmon.window import parse_time
        inp["as_of"] = parse_time("as_of", q["as_of"])
        inp["alerts"] = [a for a in inp["alerts"] if a.timestamp <= inp["as_of"]]
        inp["heartbeats"] = [h for h in inp["heartbeats"] if h.timestamp <= inp["as_of"]]
    supplied = country_index(store, country).supplied()
    if not inp["alerts"]:
        return noise.empty(country, None, reference=inp["reference"], supplied=supplied)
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
                        ledger=store.ledger.entries(country), supplied=supplied)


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
    from cmon.alert_gaps import GapHistory
    idx = country_index(store, country)  # O5-gaps: the cached time-sorted index; only the window is read
    return raw_alert_gaps(country, GapHistory.of(idx, country), (), idx.as_of, q, reference=idx.reference,
                          mode=mode)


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
    ANALYSIS_ROUTES = frozenset({"/api/noise", "/api/alert-gaps", "/api/alert-gaps.csv"})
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
                                 "co_occurrence": [], "recurrence": [], "window": w["window"]}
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
        if self.country is None or self.portal is None:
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
                payload = self.portal.noise({k: v for k, v in query.items() if k != "country" and k not in export.NOISE_FILTERS},
                                            ledger=self.store.ledger.entries(self.country))
            except ValueError as exc:  # WindowError, a bad savings assumption or an unknown parameter
                return 400, {"error": str(exc)}
            rows = export.noise_filter(payload["findings"], query, {g["group_id"]: g["severity"] for g in payload["groups"]})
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

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self' 'unsafe-inline'; img-src 'self' data:")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, data: dict[str, Any]) -> None:
            self._send(status, json.dumps(data).encode("utf-8"), "application/json")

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
    portal = build_portal(args, store)
    httpd = serve(store, args.dataset, args.host, args.port, country, others, portal)
    scope = f", country {country}" if country else ""
    print(f"CMON analyst app ({args.dataset} data{scope}): http://{args.host}:{httpd.server_port}/")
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
