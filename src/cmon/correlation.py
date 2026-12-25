"""Cross-source correlation and probable-root-cause ranking (interface I-9).

Implements docs/next-phase/correlation-strategy.md sections 2-4 as transparent
rules over the country's catalogue and dictionaries:

* situations: episodes linked by L1-L3, recovery groups placed, IDs and keys;
* candidates: features F1-F7, deterministic order, roles;
* supporting notes P and R, conflicting evidence C1-C12;
* confidence wording, the timing sensitivity line and the shared-infrastructure flag.

Nothing here knows any scenario: every conclusion comes from the alerts, the
episodes, the reference data and the configured thresholds. No network, no model.
The interpretation of a ranking is always INFERRED, never stated as a fact.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Iterable, Mapping, Sequence

from cmon.labels import Label, Statement
from cmon.models import Severity
from cmon.reference import Dependency, ReferenceData, render_path

ROOT_CAUSE_HEADING = "Probable root cause candidates (INFERRED, not a verified cause)"
FORBIDDEN_PHRASES = ("root cause is", "caused by", "confirmed cause", "customer impact confirmed", "tamper-proof")

SINGLE = "Single affected component; ranking not informative."
STRONG = "Leading candidate with strong rule support."
MODERATE = "Leading candidate with moderate rule support; check the alternatives."
# R8.4 / W10-08: used when no candidate has the alternative role (correlation-strategy 3.5 sentence pending).
MODERATE_NO_ALTERNATIVE = "Leading candidate with moderate rule support."  # the NOALT line follows in the report
NO_ALTERNATIVE = "No alternative candidate under the configured rules"

ROLE_LEADING = "leading"
ROLE_ALTERNATIVE = "alternative"
ROLE_SYMPTOM = "probable_symptom"
ROLE_UNEXPLAINED = "unexplained"
ROLE_TEXT = {ROLE_LEADING: "leading candidate", ROLE_ALTERNATIVE: "alternative",
             ROLE_SYMPTOM: "probable symptom", ROLE_UNEXPLAINED: "unexplained"}


@dataclass(frozen=True)
class CorrelationConfig:
    """Defaults from correlation-strategy.md section 7 (weights pending D18)."""

    correlation_window: timedelta = timedelta(minutes=10)
    max_hops: int = 2
    min_severity: Severity = Severity.WARNING
    lead_tolerance: timedelta = timedelta(seconds=60)
    w_f1: int = 3
    f2_cap: int = 3
    w_f3: int = 2
    w_f4: int = 1
    w_f5: int = 1
    w_f6: int = 1
    w_f7: int = -2
    alternative_margin: int = 2
    strong_margin: int = 3
    max_situation_span: timedelta = timedelta(minutes=60)

    def __post_init__(self) -> None:
        object.__setattr__(self, "min_severity", Severity.parse(self.min_severity))
        if self.correlation_window < timedelta(0) or self.lead_tolerance < timedelta(0):
            raise ValueError("correlation_window and lead_tolerance must not be negative")
        if self.max_hops < 0 or self.f2_cap < 0:
            raise ValueError("max_hops and f2_cap must not be negative")

    def describe(self) -> str:
        return (f"window {_dur(self.correlation_window)}, max_hops {self.max_hops}, min_severity "
                f"{self.min_severity.name}, lead_tolerance {_dur(self.lead_tolerance)}, weights F1 {self.w_f1} "
                f"F2 cap {self.f2_cap} F3 {self.w_f3} F4 ±{self.w_f4} F5 {self.w_f5} F6 {self.w_f6} F7 {self.w_f7} "
                f"(pending D18), alternative_margin {self.alternative_margin}, strong_margin {self.strong_margin}, "
                f"max_situation_span {_dur(self.max_situation_span)}")


@dataclass(frozen=True)
class Link:
    episode_a: str
    episode_b: str
    path: tuple[Dependency, ...]
    catalogue_ref: str


@dataclass(frozen=True)
class Feature:
    code: str
    points: int
    statement: Statement


@dataclass(frozen=True)
class Candidate:
    resource_id: str
    rank: int
    score: int
    features: tuple[Feature, ...]
    explained: tuple[str, ...]
    affected_providers: tuple[str, ...]
    role: str
    supporting: tuple[Statement, ...]
    conflicting: tuple[Statement, ...]
    # Additive (9.10.3): why this candidate is not leading (RCWHY statements); empty for the leader.
    why_not: tuple[Statement, ...] = ()


def feature_names(cfg: "CorrelationConfig") -> dict[str, str]:
    """Operator names for F1-F7 (9.10.3, Nour's Q9 with Abd's F4/F7 wording); F7 uses ``lead_tolerance``."""
    return {"F1": "Deepest affected component", "F2": "Explains other affected components", "F3": "Earliest problem",
            "F4": "Condition type hint (inferred)", "F5": "Two or more sources", "F6": "Highest severity",
            "F7": f"A dependant started earlier (more than {int(cfg.lead_tolerance.total_seconds())} s)"}


@dataclass(frozen=True)
class Situation:
    situation_id: str
    situation_key: str
    country: str
    group_ids: tuple[str, ...]
    episode_ids: tuple[str, ...]
    links: tuple[Link, ...]
    candidates: tuple[Candidate, ...]
    confidence: Statement
    sensitivity: Statement | None
    mapped: bool
    long_running: bool
    shared_infrastructure: Statement | None


# --------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------


def _dur(td: timedelta) -> str:
    s = int(td.total_seconds())
    if s % 60 == 0:
        return f"{s // 60} min"
    if s < 60:
        return f"{s} s"
    return f"{s // 60} min {s % 60} s"


def _hms(dt: datetime) -> str:
    return dt.strftime("%H:%M:%S")


def _sha(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def _problem_alerts(group: Any) -> tuple:
    return tuple(group.alerts)


def _is_recovery(group: Any) -> bool:
    return getattr(group, "kind", "problem") == "recovery"


def _first_ts(group: Any) -> datetime:
    return min(a.timestamp for a in group.alerts)


def _anchor_id(group: Any) -> str:
    return min(group.alerts, key=lambda a: (a.timestamp, a.alert_id)).alert_id


def _check_country(country: str, items: Iterable[Any], what: str) -> None:
    for it in items:
        if it.country != country:
            raise ValueError(f"{what} from country {it.country} passed to a {country} correlation (one country only)")


class _UnionFind:
    def __init__(self, items: Sequence[str]) -> None:
        self.parent = {i: i for i in items}
        self.order = {i: n for n, i in enumerate(items)}

    def find(self, x: str) -> str:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.order[rb] < self.order[ra]:
            ra, rb = rb, ra
        self.parent[rb] = ra


def situation_id_for(country: str, group_ids: Iterable[str]) -> str:
    return "SIT-" + _sha(country, *sorted(group_ids))[:12]


def activity(episodes: Iterable[Any]) -> tuple[datetime, datetime] | None:
    eps = list(episodes)
    if not eps:
        return None
    return min(e.first_problem_at for e in eps), max(e.last_problem_at for e in eps)


def concurrent_unmapped_groups(window: tuple[datetime, datetime] | None, groups: Iterable[Any],
                               reference: ReferenceData, config: CorrelationConfig,
                               exclude: Iterable[str] = ()) -> tuple[Any, ...]:
    """Same-country unmapped problem groups >= min_severity within W of ``window`` (generator M1, C12)."""
    if window is None:
        return ()
    lo, hi = window
    w = config.correlation_window
    skip = set(exclude)
    out = []
    for g in groups:
        if _is_recovery(g) or g.group_id in skip or reference.is_mapped(g.resource_id):
            continue
        if g.max_severity < config.min_severity:
            continue
        first, last = _first_ts(g), max(a.timestamp for a in g.alerts)
        if first <= hi + w and lo <= last + w:
            out.append(g)
    return tuple(sorted(out, key=lambda g: (_first_ts(g), g.group_id)))


# --------------------------------------------------------------------------------------
# Situations
# --------------------------------------------------------------------------------------


def build_situations(groups: Iterable[Any], episodes: Iterable[Any], reference: ReferenceData, as_of: datetime,
                     config: CorrelationConfig | None = None, *, heartbeats: Iterable[Any] = ()) -> list[Situation]:
    """Situations for one country, in ``(first activity, situation_key)`` order.

    ``heartbeats`` (keyword, optional) feeds conflict item C10 (a ``healthy=True``
    report during an open episode); without it only alerts are used.
    """
    cfg = config or CorrelationConfig()
    groups = list(groups)
    episodes = list(episodes)
    country = reference.country
    _check_country(country, groups, "group")
    _check_country(country, episodes, "episode")
    heartbeats = [h for h in heartbeats if h.country == country and h.timestamp <= as_of]
    cat = reference.catalogue
    w = cfg.correlation_window

    gmap = {g.group_id: g for g in groups}
    ep_sorted = sorted(episodes, key=lambda e: (e.first_problem_at, min(e.problem_group_ids)))
    ep_of_group = {gid: e for e in ep_sorted for gid in e.problem_group_ids}

    # Performance (D-10): eligibility is computed once per episode, not once per use.
    is_elig = {e.episode_id: reference.is_mapped(e.resource_id) and e.max_severity >= cfg.min_severity
               for e in ep_sorted}

    def eligible(e: Any) -> bool:
        return is_elig[e.episode_id]

    elig = [e for e in ep_sorted if eligible(e)]
    uf = _UnionFind([e.episode_id for e in elig])
    links: list[Link] = []
    for i, e in enumerate(elig):
        for f in elig[i + 1:]:
            # elig is sorted by first problem time, so f starts no earlier than e and the first half of the
            # overlap test always holds; once f starts beyond e's last problem + W, no later f can overlap.
            if f.first_problem_at > e.last_problem_at + w:
                break
            if not (e.first_problem_at <= f.last_problem_at + w and f.first_problem_at <= e.last_problem_at + w):
                continue
            path: tuple[Dependency, ...] | None
            if e.resource_id == f.resource_id:
                path = ()
            else:
                p1 = cat.path(e.resource_id, f.resource_id, cfg.max_hops)
                p2 = cat.path(f.resource_id, e.resource_id, cfg.max_hops)
                options = [p for p in (p1, p2) if p is not None]
                path = min(options, key=len) if options else None
            if path is None:
                continue
            links.append(Link(e.episode_id, f.episode_id, path, cat.ref))
            uf.union(e.episode_id, f.episode_id)

    # Members: eligible components, then ineligible episodes alone.
    members: dict[str, list[Any]] = {}
    for e in elig:
        members.setdefault(uf.find(e.episode_id), []).append(e)
    clusters: list[list[Any]] = list(members.values())
    for e in ep_sorted:
        if not eligible(e):
            clusters.append([e])

    cluster_groups: list[list[str]] = [[gid for e in cl for gid in e.problem_group_ids] for cl in clusters]
    # Problem groups that have no episode (defensive): own situation.
    covered = {gid for gl in cluster_groups for gid in gl}
    for g in sorted((g for g in groups if not _is_recovery(g) and g.group_id not in covered),
                    key=lambda g: (_first_ts(g), g.group_id)):
        clusters.append([])
        cluster_groups.append([g.group_id])

    index_of_group = {gid: n for n, gl in enumerate(cluster_groups) for gid in gl}
    # D-10: the eligible clusters holding an episode on each resource, in cluster order, so an unlinked
    # recovery looks only at those instead of every cluster (same first match per cluster, same best key).
    clusters_on: dict[str, list[int]] = {}
    for n, cl in enumerate(clusters):
        if cl and eligible(cl[0]):
            for rid in dict.fromkeys(e.resource_id for e in cl):
                clusters_on.setdefault(rid, []).append(n)
    orphans: list[Any] = []
    for g in sorted((g for g in groups if _is_recovery(g)), key=lambda g: (_first_ts(g), g.group_id)):
        linked = getattr(g, "linked_group_id", None)
        if linked is not None and linked in index_of_group:
            cluster_groups[index_of_group[linked]].append(g.group_id)
            continue
        r = _first_ts(g)
        best: int | None = None
        best_key: tuple | None = None
        for n in clusters_on.get(g.resource_id, ()):
            cl = clusters[n]
            for e in cl:
                if e.resource_id == g.resource_id and e.first_problem_at - w <= r <= e.last_problem_at + w:
                    act = activity(cl)
                    key = (act[0], min(cluster_groups[n]))
                    if best_key is None or key < best_key:
                        best, best_key = n, key
                    break
        if best is None:
            orphans.append(g)
        else:
            cluster_groups[best].append(g.group_id)
    for g in orphans:
        clusters.append([])
        cluster_groups.append([g.group_id])

    situations = []
    links_from: dict[str, list[Link]] = {}  # D-10: links by their first episode, instead of a scan per situation
    for l in links:
        links_from.setdefault(l.episode_a, []).append(l)
    for cl, gids in zip(clusters, cluster_groups):
        sit_links = tuple(sorted((l for e in cl for l in links_from.get(e.episode_id, ())),
                                 key=lambda l: (l.episode_a, l.episode_b)))
        situations.append(_assemble(country, cl, [gmap[g] for g in gids], sit_links, groups, heartbeats,
                                    reference, as_of, cfg))
    situations.sort(key=lambda s: (s.situation_key, s.situation_id))
    first_of = {}
    for s in situations:
        gs = [gmap[g] for g in s.group_ids]
        first_of[s.situation_id] = min(_first_ts(g) for g in gs)
    situations.sort(key=lambda s: (first_of[s.situation_id], s.situation_key))
    return situations


def _assemble(country: str, episodes: list[Any], sit_groups: list[Any], links: tuple[Link, ...],
              all_groups: list[Any], heartbeats: list[Any], reference: ReferenceData, as_of: datetime,
              cfg: CorrelationConfig) -> Situation:
    gids = tuple(sorted(g.group_id for g in sit_groups))
    problem_groups = sorted((g for g in sit_groups if not _is_recovery(g)), key=lambda g: (_first_ts(g), g.group_id))
    key_group = problem_groups[0] if problem_groups else min(sit_groups, key=lambda g: (_first_ts(g), g.group_id))
    situation_key = f"{country}:{_anchor_id(key_group)}"
    eps = sorted(episodes, key=lambda e: (e.first_problem_at, e.episode_id))
    act = activity(eps)
    long_running = act is not None and (act[1] - act[0]) > cfg.max_situation_span
    mapped = all(reference.is_mapped(g.resource_id) for g in sit_groups)
    ranking = _rank(country, eps, sit_groups, all_groups, heartbeats, reference, as_of, cfg) \
        if eps and all(reference.is_mapped(e.resource_id) for e in eps) else None
    if ranking is None:
        why = ("Not in catalogue; application and criticality UNKNOWN; not correlated or ranked"
               if not mapped else "No problem episode in this situation; nothing to rank")
        cat_ref = reference.catalogue.ref if reference.catalogue else f"no catalogue for {country}"
        confidence = Statement(Label.UNKNOWN, why, (cat_ref,), "CONF")
        return Situation(situation_id_for(country, gids), situation_key, country, gids,
                         tuple(e.episode_id for e in eps), links, (), confidence, None, mapped, long_running, None)
    candidates, confidence, sensitivity, shared = ranking
    return Situation(situation_id_for(country, gids), situation_key, country, gids,
                     tuple(e.episode_id for e in eps), links, candidates, confidence, sensitivity, mapped,
                     long_running, shared)


# --------------------------------------------------------------------------------------
# Ranking
# --------------------------------------------------------------------------------------


@dataclass
class _Comp:
    rid: str
    episodes: list[Any]
    first: datetime
    first_alert: str
    problem_alerts: list[Any]
    sources: tuple[str, ...]
    max_sev: Severity
    recovery: datetime | None
    recovery_alert: str | None
    conditions: tuple[str, ...]
    explained: frozenset[str] = frozenset()
    providers: frozenset[str] = frozenset()
    features: list[Feature] = field(default_factory=list)
    score: int = 0


def _rank(country: str, eps: list[Any], sit_groups: list[Any], all_groups: list[Any], heartbeats: list[Any],
          reference: ReferenceData, as_of: datetime, cfg: CorrelationConfig):
    cat = reference.catalogue
    gmap = {g.group_id: g for g in sit_groups}
    comps: dict[str, _Comp] = {}
    eps_on: dict[str, list[Any]] = {}  # D-10: episodes per resource, in eps order
    for e in eps:
        eps_on.setdefault(e.resource_id, []).append(e)
    for rid in sorted(eps_on):
        mine = eps_on[rid]
        palerts = sorted((a for e in mine for gid in e.problem_group_ids if gid in gmap for a in gmap[gid].alerts),
                         key=lambda a: (a.timestamp, a.alert_id))
        first_alert = palerts[0] if palerts else None
        recs = [(e.recovery_at, (e.recovery_alert_ids or ("",))[0]) for e in mine if e.recovery_at is not None]
        rec = min(recs) if recs else (None, None)
        comps[rid] = _Comp(
            rid=rid, episodes=mine, first=min(e.first_problem_at for e in mine),
            first_alert=first_alert.alert_id if first_alert else "", problem_alerts=palerts,
            sources=tuple(sorted({s for e in mine for s in e.problem_sources})),
            max_sev=max(e.max_severity for e in mine), recovery=rec[0], recovery_alert=rec[1] or None,
            conditions=tuple(sorted({e.condition_id for e in mine if e.condition_id is not None})))
    affected = set(comps)
    sit_first = min(c.first for c in comps.values())
    sit_max = max(c.max_sev for c in comps.values())
    tol = cfg.lead_tolerance
    cref = cat.ref

    for c in comps.values():
        others = affected - {c.rid}
        scc = cat.scc(c.rid)
        c.providers = frozenset((cat.transitive_providers(c.rid) | (scc - {c.rid})) & others)
        c.explained = frozenset((cat.transitive_dependants(c.rid) & others) - scc)

    single = len(comps) == 1
    for c in comps.values():
        c.features = [] if single else _features(c, comps, sit_first, sit_max, reference, cfg)
        c.score = sum(f.points for f in c.features)

    def order(c: _Comp, timing: bool = True) -> tuple:
        score = c.score if timing else sum(f.points for f in c.features if f.code not in ("F3", "F7"))
        return (-score, -len(c.explained), c.first, c.rid)

    ranked = sorted(comps.values(), key=order)
    leading = ranked[0]
    lead_dependants = cat.transitive_dependants(leading.rid)
    roles: dict[str, str] = {leading.rid: ROLE_LEADING}
    for c in ranked[1:]:
        f1 = any(f.code == "F1" and f.points > 0 for f in c.features)
        if f1 or c.score >= leading.score - cfg.alternative_margin:
            roles[c.rid] = ROLE_ALTERNATIVE
        elif c.rid in lead_dependants:
            roles[c.rid] = ROLE_SYMPTOM
        else:
            roles[c.rid] = ROLE_UNEXPLAINED
    if single:
        roles = {leading.rid: ROLE_LEADING}

    shared, shared_x = (None, None) if single else _shared_infrastructure(list(comps), reference)
    m1 = concurrent_unmapped_groups(activity(eps), all_groups, reference, cfg) if len(comps) >= 2 else ()
    unexplained = [c.rid for c in ranked if roles[c.rid] == ROLE_UNEXPLAINED]
    other_eps = {c.rid: [e for e in eps if e.resource_id != c.rid] for c in ranked}

    candidates = []
    for rank, c in enumerate(ranked, start=1):
        role = roles[c.rid]
        supporting = [f.statement for f in c.features if f.points > 0]
        supporting += _role_statement(c, role, leading, comps, reference, cfg)
        supporting += _propagation_notes(c, comps, cref)
        conflicting = _conflicts(c, role, comps, roles, ranked, other_eps[c.rid], all_groups, heartbeats,
                                 reference, as_of, cfg, unexplained, shared, shared_x, m1)
        candidates.append(Candidate(
            resource_id=c.rid, rank=rank, score=c.score, features=tuple(c.features),
            explained=tuple(sorted(c.explained)), affected_providers=tuple(sorted(c.providers)), role=role,
            supporting=tuple(supporting), conflicting=tuple(conflicting),
            why_not=() if rank == 1 else _why_not(c, leading, role, supporting, cref)))

    basis = (cref, "F1-F7", "pending D18")
    if single:
        confidence = Statement(Label.INFERRED, SINGLE, (cref,), "CONF")
    else:
        second = ranked[1]
        margin = leading.score - second.score
        lead_cand = candidates[0]
        lead_f2 = next((f.points for f in leading.features if f.code == "F2"), 0)
        if margin == 0:
            tied = [c.rid for c in ranked if c.score == leading.score]
            text = f"No single leading candidate: tie between {' and '.join(tied)}."
        elif margin >= cfg.strong_margin and not lead_cand.conflicting and lead_f2 >= 2:
            text = STRONG
        elif any(c.role == ROLE_ALTERNATIVE for c in candidates):
            text = MODERATE
        else:
            text = MODERATE_NO_ALTERNATIVE
        confidence = Statement(Label.INFERRED, f"{text} Margin {margin} point(s) over {second.rid}.", basis, "CONF")

    sensitivity = None
    if not single:
        alt_leader = sorted(comps.values(), key=lambda c: order(c, timing=False))[0]
        if alt_leader.rid != leading.rid:
            sensitivity = Statement(
                Label.DERIVED,
                f"Without the timing features (F3, F7) the leading candidate would be {alt_leader.rid}; clock "
                f"differences between tools could change this ranking.", ("F3", "F7", cref), "SENS")
    return tuple(candidates), confidence, sensitivity, shared


def _features(c: _Comp, comps: Mapping[str, _Comp], sit_first: datetime, sit_max: Severity,
              reference: ReferenceData, cfg: CorrelationConfig) -> list[Feature]:
    cref = reference.catalogue.ref
    tol = cfg.lead_tolerance
    out = []
    # F1
    if not c.providers:
        out.append(Feature("F1", cfg.w_f1, Statement(
            Label.DERIVED, f"No affected component that {c.rid} depends on", (cref,), "F1")))
    else:
        out.append(Feature("F1", 0, Statement(
            Label.DERIVED, f"{c.rid} depends on affected component(s) {', '.join(sorted(c.providers))}",
            (cref,), "F1")))
    # F2
    n = len(c.explained)
    pts = min(n, cfg.f2_cap)
    text = (f"{n} affected component(s) depend on {c.rid}: {', '.join(sorted(c.explained))}" if n
            else f"No other affected component depends on {c.rid}")
    out.append(Feature("F2", pts, Statement(Label.DERIVED, text, (cref,), "F2")))
    # F3
    delta = c.first - sit_first
    if delta <= tol:
        text = (f"First problem {_hms(c.first)}, the earliest" if delta == timedelta(0)
                else f"First problem {_hms(c.first)}, within {_dur(tol)} of the earliest ({_hms(sit_first)})")
        out.append(Feature("F3", cfg.w_f3, Statement(Label.DERIVED, text, (c.first_alert, "lead_tolerance"), "F3")))
    else:
        out.append(Feature("F3", 0, Statement(
            Label.DERIVED, f"First problem {_hms(c.first)}, {_dur(delta)} after the earliest ({_hms(sit_first)})",
            (c.first_alert, "lead_tolerance"), "F3")))
    # F4
    defs = [reference.condition(c.rid, cid) for cid in c.conditions]
    defs = [d for d in defs if d is not None]
    hints = [d.cause_hint for d in defs]
    refs = tuple(sorted({d.source_ref for d in defs})) or ("no dictionary condition",)
    names = "; ".join(f"{d.name} is usually a {d.cause_hint}-type signal"
                      + (f" (hint overridden in {d.source_ref})" if d.hint_overridden else "") for d in defs)
    if "cause" in hints:
        f4 = cfg.w_f4
    elif hints and all(h == "symptom" for h in hints):
        f4 = -cfg.w_f4
    else:
        f4 = 0
    text = names if defs else f"No matched dictionary condition on {c.rid}; no class hint"
    out.append(Feature("F4", f4, Statement(Label.INFERRED, text, refs, "F4")))
    # F5
    src_alerts = {}
    for a in c.problem_alerts:
        src_alerts.setdefault(a.source, a.alert_id)
    alert_refs = tuple(src_alerts[s] for s in sorted(src_alerts)) or (c.first_alert,)
    if len(c.sources) >= 2:
        out.append(Feature("F5", cfg.w_f5, Statement(
            Label.OBSERVED, f"Reported by {' and '.join(c.sources)}", alert_refs, "F5")))
    else:
        out.append(Feature("F5", 0, Statement(
            Label.OBSERVED, f"Reported by one source only ({', '.join(c.sources) or 'none'})", alert_refs, "F5")))
    # F6
    top = max(c.problem_alerts, key=lambda a: (int(a.severity), -a.timestamp.timestamp()), default=None)
    top_ref = (top.alert_id,) if top else (c.first_alert,)
    if c.max_sev == sit_max:
        out.append(Feature("F6", cfg.w_f6, Statement(
            Label.OBSERVED, f"{c.max_sev.name}, the highest in the situation", top_ref, "F6")))
    else:
        out.append(Feature("F6", 0, Statement(
            Label.OBSERVED, f"{c.max_sev.name}; the situation's highest is {sit_max.name}", top_ref, "F6")))
    # F7
    early = sorted((m for m in c.explained if comps[m].first < c.first - tol), key=lambda m: (comps[m].first, m))
    if early:
        parts = [f"{m} alerted {_dur(c.first - comps[m].first)} before {c.rid}" for m in early]
        refs7 = (cref,) + tuple(comps[m].first_alert for m in early)
        out.append(Feature("F7", cfg.w_f7, Statement(
            Label.DERIVED, f"{'; '.join(parts)}, which depend(s) on it", refs7, "F7")))
    else:
        out.append(Feature("F7", 0, Statement(
            Label.DERIVED, f"No dependant of {c.rid} started more than {_dur(tol)} before it", (cref,), "F7")))
    return out


def _role_statement(c: _Comp, role: str, leading: _Comp, comps: Mapping[str, _Comp], reference: ReferenceData,
                    cfg: CorrelationConfig) -> list[Statement]:
    cat = reference.catalogue
    cref = cat.ref
    if role == ROLE_LEADING:
        return [Statement(Label.INFERRED, f"{c.rid}: leading probable candidate (score {c.score})",
                          (cref, "F1-F7"), "ROLE")]
    if role == ROLE_ALTERNATIVE:
        note = (" (depends on the leading candidate; may be its symptom or an independent fault)"
                if c.rid in cat.transitive_dependants(leading.rid) else "")
        return [Statement(Label.INFERRED, f"{c.rid}: alternative probable candidate{note}", (cref, "F1-F7"), "ROLE")]
    if role == ROLE_SYMPTOM:
        earlier = sorted((p for p in c.providers if comps[p].first < c.first), key=lambda p: (comps[p].first, p))
        if earlier:
            p = comps[earlier[0]]
            text = (f"{c.rid}: probable symptom; it depends on {p.rid}, whose problem started earlier "
                    f"({p.first_alert}, {_hms(p.first)})")
            refs = (cref, p.first_alert)
        else:
            text = (f"{c.rid}: probable symptom; it depends on {leading.rid}, whose problem did not start earlier")
            refs = (cref, leading.first_alert)
        return [Statement(Label.INFERRED, text, refs, "ROLE")]
    return [Statement(Label.INFERRED, f"{c.rid}: not explained by the leading candidate or the alternatives",
                      (cref, "F1-F7"), "ROLE")]


def _propagation_notes(c: _Comp, comps: Mapping[str, _Comp], cref: str) -> list[Statement]:
    out = []
    if not c.explained:
        return out
    members = sorted(c.explained)
    if all(comps[m].first > c.first for m in members):
        out.append(Statement(Label.INFERRED, f"Propagation order: every component that depends on {c.rid} "
                                             f"started after it ({', '.join(members)})",
                             (cref, c.first_alert), "P"))
    if c.recovery is not None:
        with_rec = [m for m in members if comps[m].recovery is not None]
        if all(comps[m].recovery > c.recovery for m in with_rec):
            none = [m for m in members if comps[m].recovery is None]
            tail = f"; no recovery yet: {', '.join(none)}" if none else ""
            refs = (cref,) + ((c.recovery_alert,) if c.recovery_alert else ())
            later = f" ({', '.join(with_rec)})" if with_rec else ""
            out.append(Statement(Label.INFERRED, f"Recovery order: {c.rid} recovered at {_hms(c.recovery)}, and "
                                                 f"the dependants that recovered did so later{later}{tail}",
                                 refs, "R"))
    return out


# Performance (S3, KB path): C10/C11 used to sort every group and heartbeat of the country for each candidate
# component. The per-resource lists below are built once per input list (identity and length checked) and keep
# the same order: groups by (first alert, group ID), heartbeats by (timestamp, source), stable as before.
_INDEX_CACHE: dict[str, list] = {"groups": [None, -1, {}], "beats": [None, -1, {}]}


def _cached(slot: str, items: Any, build: Any) -> dict:
    entry = _INDEX_CACHE[slot]
    if isinstance(items, (list, tuple)) and entry[0] is items and entry[1] == len(items):
        return entry[2]
    index = build(items)
    if isinstance(items, (list, tuple)):
        _INDEX_CACHE[slot] = [items, len(items), index]
    return index


def _unlinked_recoveries(all_groups: Any) -> dict[str, list[Any]]:
    def build(groups: Any) -> dict[str, list[Any]]:
        out: dict[str, list[Any]] = {}
        for g in sorted(groups, key=lambda g: (_first_ts(g), g.group_id)):
            if _is_recovery(g) and getattr(g, "linked_group_id", None) is None:
                out.setdefault(g.resource_id, []).append(g)
        return out
    return _cached("groups", all_groups, build)


def _healthy_beats(heartbeats: Any) -> dict[str, list[Any]]:
    def build(beats: Any) -> dict[str, list[Any]]:
        out: dict[str, list[Any]] = {}
        for h in sorted(beats, key=lambda h: (h.timestamp, h.source)):
            if h.healthy is True:
                out.setdefault(h.resource_id, []).append(h)
        return out
    return _cached("beats", heartbeats, build)


def _conflicts(c: _Comp, role: str, comps: Mapping[str, _Comp], roles: Mapping[str, str], ranked: list[_Comp],
               other_eps: list[Any], all_groups: list[Any], heartbeats: list[Any], reference: ReferenceData,
               as_of: datetime, cfg: CorrelationConfig, unexplained: list[str], shared: Statement | None,
               shared_x: str | None, m1: tuple[Any, ...]) -> list[Statement]:
    cat = reference.catalogue
    cref = cat.ref
    tol = cfg.lead_tolerance
    out: list[Statement] = []
    feats = {f.code: f for f in c.features}
    if "F4" in feats and feats["F4"].points < 0:
        out.append(Statement(Label.INFERRED, f"Every classified condition on {c.rid} is a symptom-type signal",
                             feats["F4"].statement.refs, "C1"))
    if len(c.sources) <= 1:
        out.append(Statement(Label.INFERRED, f"Only one source reported a problem on {c.rid} "
                                             f"({', '.join(c.sources) or 'none'})", (c.first_alert,), "C2"))
    if "F7" in feats and feats["F7"].points < 0:
        out.append(Statement(Label.INFERRED, f"Started after a dependant: {feats['F7'].statement.text}",
                             feats["F7"].statement.refs, "C3"))
    if role in (ROLE_LEADING, ROLE_ALTERNATIVE):
        for d in ranked:
            if d.rid == c.rid or roles[d.rid] not in (ROLE_LEADING, ROLE_ALTERNATIVE):
                continue
            shared_ex = sorted(c.explained & d.explained)
            if shared_ex:
                out.append(Statement(Label.INFERRED, f"{d.rid} ({ROLE_TEXT[roles[d.rid]]}) also explains "
                                                     f"{', '.join(shared_ex)}", (cref,), "C4"))
    if role == ROLE_LEADING and unexplained:
        out.append(Statement(Label.INFERRED, f"Affected component(s) not explained by the ranking: "
                                             f"{', '.join(unexplained)}", (cref,), "C5"))
    if shared is not None and shared_x == c.rid:
        out.append(Statement(Label.INFERRED, f"{c.rid} is the shared component that links otherwise unrelated "
                                             f"applications; it ranks high by construction", shared.refs, "C5"))
    if c.explained:
        early_rec = sorted(m for m in c.explained if comps[m].recovery is not None
                           and (c.recovery is None or comps[m].recovery < c.recovery))
        if early_rec:
            refs = (cref,) + tuple(comps[m].recovery_alert for m in early_rec if comps[m].recovery_alert)
            what = "before it" if c.recovery is not None else f"while {c.rid} has no recovery"
            out.append(Statement(Label.INFERRED, f"Dependant(s) recovered {what}: {', '.join(early_rec)}", refs, "C6"))
    higher = sorted((d for d in ranked if d.max_sev > c.max_sev), key=lambda d: (-int(d.max_sev), d.rid))
    if higher:
        d = higher[0]
        top = max(d.problem_alerts, key=lambda a: (int(a.severity), -a.timestamp.timestamp()))
        out.append(Statement(Label.INFERRED, f"A higher severity is on another candidate: {d.max_sev.name} on "
                                             f"{d.rid}", (top.alert_id,), "C7"))
    scc = cat.scc(c.rid)
    joined = sorted((scc & set(comps)) - {c.rid})
    if joined:
        out.append(Statement(Label.INFERRED, f"A dependency cycle joins {c.rid} with affected component(s) "
                                             f"{', '.join(joined)}; the topology cannot order them", (cref,), "C8"))
    if other_eps and all(c.first < e.first_problem_at - cfg.correlation_window for e in other_eps):
        out.append(Statement(Label.INFERRED, f"{c.rid} started more than {_dur(cfg.correlation_window)} before every "
                                             f"other episode (possibly a pre-existing condition)",
                             (c.first_alert,), "C9"))
    # C10 / C11: unlinked recoveries and healthy checks on c.
    end = c.recovery or as_of
    for g in _unlinked_recoveries(all_groups).get(c.rid, ()):
        for a in sorted(g.alerts, key=lambda a: (a.timestamp, a.alert_id)):
            if c.first <= a.timestamp <= end:
                out.append(Statement(Label.INFERRED, f"{a.source} reported a recovery ({a.title!r}) at "
                                                     f"{_hms(a.timestamp)} while the problem on {c.rid} was open",
                                     (a.alert_id,), "C10"))
            elif c.first - tol <= a.timestamp < c.first:
                out.append(Statement(Label.INFERRED, f"A recovery from {a.source} at {_hms(a.timestamp)} precedes the "
                                                     f"first problem on {c.rid} by {_dur(c.first - a.timestamp)} "
                                                     f"(possible clock skew)", (a.alert_id,), "C11"))
    for h in _healthy_beats(heartbeats).get(c.rid, ()):
        if h.source not in c.sources and c.first <= h.timestamp <= end:
            out.append(Statement(Label.INFERRED, f"{h.source} reported healthy at {_hms(h.timestamp)} while the "
                                                 f"problem on {c.rid} was open",
                                 (f"heartbeat {h.source} {c.rid} {h.timestamp.isoformat()}",), "C10"))
    if role in (ROLE_LEADING, ROLE_ALTERNATIVE):  # C13 (9.10.3, B-21): no score change
        for pid in sorted(c.providers):
            p = comps[pid]
            if roles.get(pid) == ROLE_ALTERNATIVE and c.first - p.first > tol:
                out.append(Statement(Label.INFERRED, f"{c.rid} depends on alternative {pid}, whose problem started "
                                                     f"{_dur(c.first - p.first)} earlier", (cref, p.first_alert), "C13"))
    if role == ROLE_LEADING and m1:
        for g in m1:
            out.append(Statement(Label.INFERRED, f"A concurrent unmapped alert ({_anchor_id(g)}, {g.resource_id}) could "
                                                 f"also explain affected components; it cannot be placed in the "
                                                 f"dependency graph", (_anchor_id(g),), "C12"))
    return out


def _why_not(c: "_Comp", leading: "_Comp", role: str, supporting: list[Statement], cref: str) -> tuple[Statement, ...]:
    """9.10.3: DERIVED lines (code RCWHY). With different scores, the gap, then every feature where the two
    differ, in F order, so the differences add up to the gap; with equal scores, the deciding tie-break of
    the ranking order (explained count, first problem, resource ID)."""
    base = (cref, "F1-F7")
    out: list[Statement] = []
    if c.score != leading.score:
        gap = leading.score - c.score
        out.append(Statement(Label.DERIVED, f"Not leading: {gap} point(s) below {leading.rid}", base, "RCWHY"))
        lead_f = {f.code: f for f in leading.features}
        for f in sorted(c.features, key=lambda f: f.code):
            lf = lead_f.get(f.code)
            lp = lf.points if lf else 0
            if lp != f.points:
                out.append(Statement(Label.DERIVED, f"{f.code} {f.points:+d} vs {lp:+d}: {f.statement.text}",
                                     tuple(f.statement.refs) or base, "RCWHY"))
    else:
        if len(c.explained) != len(leading.explained):
            why = f"explains fewer affected components ({len(c.explained)} vs {len(leading.explained)})"
        elif c.first != leading.first:
            why = f"first problem later ({_hms(c.first)} vs {_hms(leading.first)})"
        else:
            why = "resource ID order"
        out.append(Statement(Label.DERIVED, f"Not leading: equal score with {leading.rid}; {why}", base, "RCWHY"))
    if role in (ROLE_SYMPTOM, ROLE_UNEXPLAINED):
        out += [s for s in supporting if s.code == "ROLE"]
    return tuple(out)


def _shared_infrastructure(candidates: list[str], reference: ReferenceData) -> tuple[Statement | None, str | None]:
    """Two candidates with no common application, connected only through one multi-application component."""
    cat = reference.catalogue
    adj: dict[str, set[str]] = {c.resource_id: set() for c in cat.components()}
    for d in cat.dependencies():
        adj[d.from_id].add(d.to_id)
        adj[d.to_id].add(d.from_id)

    def connected(a: str, b: str, without: str | None) -> bool:
        seen = {a}
        stack = [a]
        while stack:
            n = stack.pop()
            if n == b:
                return True
            for m in adj[n]:
                if m != without and m not in seen:
                    seen.add(m)
                    stack.append(m)
        return False

    shared_comps = [c.resource_id for c in cat.components() if len(c.application_ids) >= 2]
    for i, a in enumerate(sorted(candidates)):
        for b in sorted(candidates)[i + 1:]:
            apps_a = set(cat.component(a).application_ids)
            apps_b = set(cat.component(b).application_ids)
            if apps_a & apps_b or not connected(a, b, None):
                continue
            for x in shared_comps:
                if x in (a, b):
                    continue
                if not connected(a, b, x):
                    names = sorted(apps_a | apps_b)
                    return Statement(Label.DERIVED,
                                     f"Applications {', '.join(names)} are linked only through shared infrastructure "
                                     f"{x}; {x} ranks high by construction",
                                     (cat.ref,), "SHARED"), x
    return None, None


def render_link(link: Link) -> str:
    return render_path(link.path) if link.path else "same component"
