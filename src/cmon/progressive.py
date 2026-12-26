"""Progressive analysis view, ``cmon.progressive/1`` (Sprint 1 contracts section 1; P2-3).

Standard library only, no network, no model. :func:`progressive_view` is a pure function over a
finished :class:`cmon.intelligence.CountryReport` and its reference data. It never changes a group,
a situation, a recommendation, a review tier or a trigger; ``analyse()`` and ``report_to_dict()``
output stay byte-identical.

It works at every knowledge level:

- **NONE** (no catalogue): raw alerts give duplicates, groups, episodes, flapping, recurrence (PI-1)
  and alerts occurring at the same time. Those carry ``linked: false`` and a reason (VA-5) and are
  never put in one situation, ranked or given an affected application (R7.11, R8.7).
- **PARTIAL / FULL**: the catalogue adds application context, dependencies, ranked candidates and
  impact, exactly as the existing report does. What is absent is listed ("Knowledge missing").

Method labels: ``RULE-BASED`` (AIR T1) or ``STATISTICAL`` (T2). Nothing here is ML or generative.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Iterable, Mapping

from cmon.similarity import identifier_tokens

SCHEMA = "cmon.progressive/1"
RULE_BASED, STATISTICAL = "RULE-BASED", "STATISTICAL"
KNOWLEDGE_MISSING = "Knowledge missing"  # S1-14
CO_OCCURRENCE_TITLE = "Occurring at the same time, not linked (no knowledge)"  # S1-13
# What each absent source would add (S1-14).
WOULD_ADD = {
    "catalogue": ("application context", "dependencies", "root cause", "impact"),
    "dictionary": ("defined conditions instead of title words", "recovery linked by condition"),
    "sources": ("monitoring availability", "validated recovery"),
    "heartbeats": ("validated recovery", "silent-source detection"),
}
_SOURCE_NAME = {"catalogue": "Catalogue (applications, components, dependencies)", "dictionary": "Alert dictionary",
                "sources": "Source registry", "heartbeats": "Heartbeats"}
_REC = {"call_administrator": "CALL", "monitor": "MONITOR", "no_action": "NO ACTION"}
_GAP_CODES = ("M2", "M3")


def _stmt(label: str, text: str, refs: Iterable[str], code: str, method: str = RULE_BASED) -> dict[str, Any]:
    return {"label": label, "text": text, "refs": list(refs), "code": code, "method": method}


def _with_method(st: Any, method: str = RULE_BASED) -> dict[str, Any]:
    return {**st.to_dict(), "method": method}


def _gap(st: Any) -> dict[str, Any]:
    """D-7: an empty ``monitored_by`` is missing knowledge, not a confirmed fact that nothing monitors the
    provider (Alert gaps reads it the same way). The engine statement is reworded for display only."""
    d = _with_method(st)
    m = _m2_parts(d.get("text", "")) if d.get("code") == "M2" else None
    if m:
        p, r, ref = m
        d["text"] = (f"{p} (provider of {r}): no monitoring recorded in catalogue {ref} and no "
                     f"Defined Alerts supplied for it; monitoring not confirmed (missing knowledge)")
        d["assessment"] = "MISSING_KNOWLEDGE"
    return d


def _m2_parts(text: str) -> tuple[str, str, str] | None:
    """(provider, resource, catalogue ref) from the engine's M2 wording, or None if it differs."""
    head, sep, rest = text.partition(", a direct provider of ")
    rid, sep2, tail = rest.partition(", is not monitored (monitored_by is empty in ")
    ref, sep3, end = tail.partition("); its state is UNKNOWN")
    if not (sep and sep2 and sep3) or end or " " in head or " " in rid or not ref:
        return None
    return head, rid, ref


def _missing_stmt(source: str, subject: str | None = None) -> dict[str, Any]:
    adds = WOULD_ADD[source]
    return _stmt("UNKNOWN", f"{subject or _SOURCE_NAME[source]}: absent; it would add {', '.join(adds)}", (),
                 "KMISS")


def _mapped(reference: Any, resource_id: str) -> bool:
    return reference is not None and reference.is_mapped(resource_id)


def knowledge(report: Any, reference: Any, heartbeats: bool | None = None) -> dict[str, Any]:
    """basis: NONE without a catalogue; FULL with one and no unmapped problem group; else PARTIAL."""
    cat = getattr(reference, "catalogue", None)
    problem = [g for g in report.groups if not g.is_recovery]
    unmapped = sum(1 for g in problem if not _mapped(reference, g.resource_id))
    basis = "NONE" if cat is None else ("FULL" if unmapped == 0 else "PARTIAL")
    return {"basis": basis, "catalogue_ref": cat.ref if cat is not None else None,
            "dictionaries": sorted(getattr(reference, "dictionaries", None) or {}),
            "sources": getattr(reference, "sources", None) is not None,
            "heartbeats": None if heartbeats is None else bool(heartbeats),  # None: the caller did not say
            "mapped_problem_groups": len(problem) - unmapped, "unmapped_problem_groups": unmapped}


def _missing_knowledge(report: Any, reference: Any, kb: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    if kb["catalogue_ref"] is None:
        out.append(_missing_stmt("catalogue"))
    else:
        off = sorted({g.resource_id for g in report.groups if not g.is_recovery
                      and not _mapped(reference, g.resource_id)})
        if off:
            out.append(_missing_stmt("catalogue", f"Catalogue entries for {', '.join(off)}"))
    if not kb["dictionaries"]:
        out.append(_missing_stmt("dictionary"))
    if not kb["sources"]:
        out.append(_missing_stmt("sources"))
    if kb["heartbeats"] is False:
        out.append(_missing_stmt("heartbeats"))
    return out


def episode_key_map(report_dict: dict[str, Any]) -> dict[str, tuple[str, str]]:
    """episode_id -> (resource, condition key), with the engine's recurrence key (PI-1 alert_index).
    The key needs no dictionary: without one it is the engine's title-derived condition key."""
    ckey = {r["alert_id"]: r["condition_key"] for s in report_dict["situations"]
            for r in s["snapshot"]["alert_index"]}
    lead = {g["group_id"]: g["lead_alert_id"] for g in report_dict["groups"] if g["kind"] != "recovery"}
    titles = {g["group_id"]: g.get("lead_title", "") for g in report_dict["groups"] if g["kind"] != "recovery"}
    out = {}
    for e in report_dict["episodes"]:
        first = e["problem_group_ids"][0] if e["problem_group_ids"] else ""
        key = ckey.get(lead.get(first, ""), "")
        # B-7: the engine's condition key is built from words only, so "Gi1/0/1 down" and "Gi1/0/2 down"
        # share it; the lead title's identifier tokens (paths, port names) are appended so they do not.
        ids = identifier_tokens(titles.get(first, ""), e["resource_id"])
        out[e["episode_id"]] = (e["resource_id"], key + ("|ids:" + ",".join(sorted(ids)) if ids else ""))
    return out


def _episode_keys(report_dict: dict[str, Any]) -> dict[tuple[str, str], int]:
    """(resource, condition key) -> episodes, as noise-baseline/run_baseline.py counts them."""
    keys: dict[tuple[str, str], int] = {}
    for k in episode_key_map(report_dict).values():
        keys[k] = keys.get(k, 0) + 1
    return keys


def noise(report_dict: dict[str, Any], basis: str) -> dict[str, Any]:
    """The noise counts (PB-12) with the noise baseline definitions. ``items`` (additive) gives each
    count with its method label and confidence; ``reduction_ratio`` is STATISTICAL (descriptive)."""
    groups, episodes, sits = report_dict["groups"], report_dict["episodes"], report_dict["situations"]
    problem = [g for g in groups if g["kind"] != "recovery"]
    n_problem = sum(g["problem_count"] for g in groups)
    ep_res = {e["episode_id"]: e["resource_id"] for e in episodes}
    c = {
        "alerts": sum(len(g["alert_ids"]) for g in groups), "problem_alerts": n_problem,
        "problem_groups": len(problem), "recovery_groups": len(groups) - len(problem),
        "episodes": len(episodes), "situations": len(sits),
        "duplicates_collapsed": n_problem - len(problem),
        "cross_source_groups": sum(1 for g in problem if len(g["sources"]) > 1),
        "repetitive_episodes": sum(1 for e in episodes if len(e["problem_group_ids"]) > 1),
        "flapping_episodes": sum(1 for e in episodes if e["flapping"]),
        "multi_component_situations": sum(1 for s in sits if len({ep_res.get(x) for x in s["episode_ids"]}) > 1),
    }
    repeated = sum(1 for v in _episode_keys(report_dict).values() if v > 1)
    # Only situations with a problem alert count (recovery-only situations would push the ratio below 0).
    kinds = {g["group_id"]: g["kind"] for g in groups}
    c["problem_situations"] = sum(1 for s in sits if any(kinds.get(x) != "recovery" for x in s["group_ids"]))
    ratio = round(1 - c["problem_situations"] / n_problem, 3) if n_problem else None
    cascade = {"NONE": ("UNKNOWN", "needs the catalogue: unmapped resources are never linked (R7.11, R8.7)"),
               "PARTIAL": ("MEDIUM", "only along dependency paths whose components are all catalogued"),
               "FULL": ("HIGH", "catalogue topology, at most 2 hops within the correlation window (L1-L3)")}[basis]
    items = [
        ("duplicates_collapsed", c["duplicates_collapsed"], RULE_BASED, "HIGH",
         "same resource, category and country; similar title within the grouping window"),
        ("cross_source_groups", c["cross_source_groups"], RULE_BASED, "HIGH", "the grouping key excludes the source"),
        ("repetitive_episodes", c["repetitive_episodes"], RULE_BASED, "HIGH",
         "groups on one resource chained within the episode gap"),
        ("repeated_keys", repeated, RULE_BASED, "HIGH", "same resource and condition key in more than one episode"),
        ("flapping_episodes", c["flapping_episodes"], RULE_BASED, "HIGH",
         "3 or more problem-recovery cycles in the 60 min before as_of (R1.20)"),
        ("multi_component_situations", c["multi_component_situations"], RULE_BASED, cascade[0], cascade[1]),
        ("reduction_ratio", ratio, STATISTICAL, "HIGH",
         "1 - situations with a problem alert / problem alerts; descriptive count, synthetic test result"
         if n_problem else "n/a: no problem alerts in the window"),
    ]
    return {**c, "method": RULE_BASED, "repeated_keys": repeated, "reduction_ratio": ratio,
            "line": f"{n_problem} problem alerts -> {len(problem)} groups -> {len(sits)} situations",
            "tag": "synthetic test result",
            "items": [{"name": n, "value": v, "method": m, "confidence": conf, "basis": b}
                      for n, v, m, conf, b in items]}


def _confidence(sit: Any) -> str:
    """Mapped from the existing CONF statement constants (correlation.py); nothing is recomputed."""
    from cmon import correlation as c
    if not sit.candidates:
        return "NONE"
    text = sit.confidence.text
    for prefix, name in ((c.SINGLE, "SINGLE"), ("No single leading candidate", "TIE"), (c.STRONG, "STRONG"),
                         (c.MODERATE, "MODERATE"), (c.MODERATE_NO_ALTERNATIVE, "MODERATE_NO_ALTERNATIVE")):
        if text.startswith(prefix):
            return name
    return "NONE"


def _hm(t: Any) -> str:
    return t.strftime("%H:%M")


def _plain_what_happened(a: Any, groups: dict[str, Any]) -> dict[str, Any]:
    """One plain sentence from the situation's own groups (no rule IDs): how many alerts, on what,
    the number of sources, when, how severe, and the earliest problem's title. ``detail`` keeps the
    report's first "What happened" line. Counts and times are calculated from the alerts: DERIVED."""
    gs = [groups[g] for g in a.situation.group_ids if g in groups]
    problem = [g for g in gs if not g.is_recovery]
    alerts = sorted((x for g in problem for x in g.alerts), key=lambda x: (x.timestamp, x.alert_id))
    detail = a.what_happened[0].to_dict() if a.what_happened else None
    if not alerts:
        rec = sum(len(g.alerts) for g in gs)
        text = f"{rec} recovery alert{'s' if rec != 1 else ''}; no problem alert in this situation."
        return {**_stmt("DERIVED", text, (), "WHAT"), "detail": detail}
    res = sorted({g.resource_id for g in problem})
    srcs = sorted({x.source for x in alerts})
    first = min(problem, key=lambda g: (g.lead_alert.timestamp, g.group_id))
    on = (f"{res[0]} ({first.category.value})" if len(res) == 1
          else f"{len(res)} components ({', '.join(res[:3])}{', ...' if len(res) > 3 else ''})")
    t0, t1 = alerts[0].timestamp, alerts[-1].timestamp
    when = f"at {_hm(t0)}" if _hm(t0) == _hm(t1) else f"between {_hm(t0)} and {_hm(t1)}"
    worst = max(x.severity for x in alerts).name
    n = len(alerts)
    if n == 1:
        text = f"1 alert on {on} from {srcs[0]} {when}, {worst}: \"{first.lead_alert.title}\"."
    else:
        text = (f"{n} alerts on {on} from {len(srcs)} source{'s' if len(srcs) != 1 else ''} {when}, highest "
                f"{worst}. First: \"{first.lead_alert.title}\".")
    return {**_stmt("DERIVED", text, (first.lead_alert.alert_id,), "WHAT"), "detail": detail}


def _card(a: Any, groups: dict[str, Any], reference: Any, kb: dict[str, Any]) -> dict[str, Any]:
    from cmon.correlation import ROLE_LEADING
    sit = a.situation
    resources = sorted({groups[g].resource_id for g in sit.group_ids if g in groups})
    if any(link.path for link in sit.links):
        basis = "TOPOLOGY"
    elif any(_mapped(reference, r) for r in resources):
        basis = "COMPONENT"
    else:
        basis = "NONE"
    affected = [{"kind": "application", "id": d["application_id"], "name": d["name"],
                 "criticality": d["criticality"]} for d in a.affected_application_details]
    affected += [{"kind": "component", "id": r, "name": r, "criticality": "UNKNOWN"}
                 for r in resources if not _mapped(reference, r)]
    lead = next((c for c in sit.candidates if c.role == ROLE_LEADING), None)
    if lead is not None:
        root = {"resource_id": lead.resource_id, "score": lead.score, "confidence": _confidence(sit),
                "statement": sit.confidence.to_dict(), "method": RULE_BASED}
    else:
        root = {"resource_id": None, "score": 0, "confidence": "NONE", "method": RULE_BASED,
                "statement": {"label": "UNKNOWN", "text": "Unknown: no catalogued component with a problem episode "
                                                          "in this situation", "refs": [], "code": "EVID"}}
    expl = a.explainability
    missing = [_with_method(st) for st in a.missing_information if st.code not in _GAP_CODES]
    if basis == "NONE":
        missing.append(_missing_stmt("catalogue", f"Catalogue entries for {', '.join(resources)}")
                       if kb["catalogue_ref"] else _missing_stmt("catalogue"))
    return {
        "situation_id": sit.situation_id, "situation_key": sit.situation_key, "knowledge_basis": basis,
        "what_happened": _plain_what_happened(a, groups),
        "affected": affected, "root_cause": root,
        "customer_impact": {"state": "OBSERVED" if a.customer_impact.label.value == "OBSERVED" else "UNKNOWN",
                            "statement": a.customer_impact.to_dict()},
        "recommendation": _REC.get(a.recommendation.value, a.recommendation.value),
        "rule": expl.rule if expl is not None and expl.rule else (a.situation_rule or ""),
        "monitoring_gaps": [_gap(st) for st in a.missing_information if st.code in _GAP_CODES],
        "missing_knowledge": missing,
        "drill": {"situation_key": sit.situation_key, "group_ids": list(sit.group_ids)},
    }


_ROLE = {"leading": "probable_cause", "alternative": "alternative"}


def co_pair_index(co_pairs: list[dict[str, Any]]) -> dict[str, list[int]]:
    """group_id -> positions in ``co_pairs`` (built once per view)."""
    idx: dict[str, list[int]] = {}
    for i, p in enumerate(co_pairs):
        for g in p["group_ids"]:
            idx.setdefault(g, []).append(i)
    return idx


def correlation_graph(report: Any, a: Any, groups: dict[str, Any], co_pairs: list[dict[str, Any]],
                      reference: Any = None, co_index: dict[str, list[int]] | None = None) -> dict[str, Any]:
    """Graph data for the root-cause and dependency views of one situation (additive). Built only from
    the existing ``dependency_graph`` (W8f), the situation's links and candidates, and the time-only
    pairs. Nothing is recomputed or inferred here.

    - ``nodes``: component, name, layer, problem alert count, max severity and role: probable_cause,
      alternative, affected (in the situation, catalogued), unmapped (in the situation, not catalogued)
      or context (shown by the dependency view, not in the situation).
    - ``edges``: catalogue dependencies, status DOCUMENTED, ``used`` when a situation link runs over
      the edge, ``on_cause_path`` as in the dependency view, ``source`` the catalogue reference.
    - ``time_only``: this situation's co-occurrence pairs, ``linked`` false.
    - ``cause_path``: the ranked candidates with their features in plain words, and the edges of the
      leading candidate's path. Probable cause candidates are INFERRED, not a verified cause."""
    from cmon.correlation import feature_names
    sit = a.situation
    dg = a.dependency_graph or {}
    probs = [groups[g] for g in sit.group_ids if g in groups and not groups[g].is_recovery]
    count: dict[str, int] = {}
    worst: dict[str, Any] = {}
    for g in probs:
        count[g.resource_id] = count.get(g.resource_id, 0) + len(g.alerts)
        sev = max(x.severity for x in g.alerts)
        worst[g.resource_id] = max(worst.get(g.resource_id, sev), sev)
    in_sit = {groups[x].resource_id for x in sit.group_ids if x in groups}
    nodes: dict[str, dict[str, Any]] = {}
    for n in dg.get("nodes", ()):
        if n.get("kind") != "component":
            continue
        rid = n["id"]
        if not n.get("mapped"):
            role = "unmapped"
        elif n.get("in_situation") or rid in in_sit:
            role = _ROLE.get(n.get("candidate_role"), "affected")
        else:
            role = "context"
        nodes[rid] = {"id": rid, "name": n.get("name", rid), "category": n.get("category"),
                      "layer": n.get("layer"), "alerts": count.get(rid, 0),
                      "max_severity": worst[rid].name if rid in worst else None, "role": role,
                      "rank": n.get("candidate_rank"), "criticality": n.get("criticality", "UNKNOWN"),
                      "in_situation": rid in in_sit}
    for rid in sorted(in_sit - set(nodes)):  # a component the dependency view did not list
        nodes[rid] = {"id": rid, "name": rid, "category": None, "layer": None, "alerts": count.get(rid, 0),
                      "max_severity": worst[rid].name if rid in worst else None,
                      "role": "affected" if _mapped(reference, rid) else "unmapped", "rank": None,
                      "criticality": "UNKNOWN", "in_situation": True}
    used = {(d.from_id, d.to_id, d.type) for link in sit.links for d in link.path}
    cref = dg.get("catalogue_ref")
    edges = sorted(({"from": e["from"], "to": e["to"], "type": e.get("type"), "status": "DOCUMENTED",
                     "used": (e["from"], e["to"], e.get("type")) in used,
                     "on_cause_path": bool(e.get("on_leading_path")), "edge_class": e.get("edge_class"),
                     "source": cref, "method": RULE_BASED}
                    for e in dg.get("edges", ()) if e.get("kind") == "dependency"),
                   key=lambda e: (e["from"], e["to"], e["type"] or ""))
    if co_index is None:
        co_index = co_pair_index(co_pairs)
    # D-4: the pairs touching this situation via the group index, in co_pairs order (was a full scan).
    hits = sorted({i for g in set(sit.group_ids) for i in co_index.get(g, ())})
    time_only = [{"resource_ids": p["resource_ids"], "group_ids": p["group_ids"], "first": p["first"],
                  "last": p["last"], "linked": False, "method": RULE_BASED, "reason": p["reason"],
                  "text": p["text"]}
                 for p in (co_pairs[i] for i in hits)]
    names = feature_names(report.correlation_config) if report.correlation_config is not None else {}
    ranked = [{"rank": c.rank, "resource_id": c.resource_id, "role": c.role, "score": c.score,
               "features": [{"code": f.code, "points": f.points, "text": f"{names.get(f.code, f.code)}: "
                             f"{f.statement.text} ({'+' if f.points > 0 else ''}{f.points})"}
                            for f in c.features]}
              for c in sorted(sit.candidates, key=lambda c: (c.rank, c.resource_id))]
    return {
        "nodes": sorted(nodes.values(), key=lambda n: (99 if n["layer"] is None else n["layer"], n["id"])),
        "edges": edges,
        "time_only": time_only,
        "cause_path": {"leading": dg.get("leading"), "confidence": _confidence(sit),
                       "heading": "Probable root cause candidates (INFERRED, not a verified cause)",
                       "ranked": ranked, "edges": [e for e in edges if e["on_cause_path"]],
                       "method": RULE_BASED},
    }


CO_OCCURRENCE_TITLE_CATALOGUED = "Occurring at the same time, not linked (no dependency path)"  # VA-5


CO_OCCURRENCE_LIMIT = 500  # D-13: rows shown by progressive_view; the exact total is stated alongside


def co_occurrence(report: Any, reference: Any, limit: int | None = None) -> list[dict[str, Any]]:
    """Pairs of problem groups at or above the correlation minimum severity, in different situations,
    whose time spans overlap within the correlation window. Display only: ``linked`` is always false
    and no situation changes. Sorted by (first, group_ids).

    Each pair states why it is not linked (VA-5): ``unmapped`` when a resource has no catalogue entry,
    or, for two catalogued resources, ``no dependency path within <max_hops> hops (<catalogue>)``,
    checked against the catalogue in both directions as the topology rule (L1-L3) does.

    ``limit``: return only the first ``limit`` rows of that order (D-13); None returns every row."""
    return co_occurrence_view(report, reference, limit)[0]


def co_occurrence_view(report: Any, reference: Any, limit: int | None = CO_OCCURRENCE_LIMIT
                       ) -> tuple[list[dict[str, Any]], int]:
    """(the first ``limit`` rows of :func:`co_occurrence`, byte-identical to its full list's first rows; the exact
    number of rows). D-13: rows past the cap are counted, never built. Alert timestamps are stored in UTC, so a
    row's ``first`` (the start of the earlier-starting group) sorts as its datetime: rows come out block by block
    of equal start time, each block in group_id order, which is the (first, group_ids) order. The count per group
    is arithmetic: partners in its window (a bisection) minus those in its own situation (a bisection on that
    situation's positions)."""
    import bisect
    import heapq
    cfg = report.correlation_config
    window = getattr(cfg, "correlation_window", None) or timedelta(minutes=10)
    min_sev = getattr(cfg, "min_severity", None)
    hops = getattr(cfg, "max_hops", 2)
    cat = getattr(reference, "catalogue", None)
    sit_of = {g: a.situation.situation_key for a in report.assessments for g in a.situation.group_ids}
    problem = sorted((g for g in report.groups if not g.is_recovery and g.group_id in sit_of
                      and (min_sev is None or max(x.severity for x in g.alerts) >= min_sev)),
                     key=lambda g: g.group_id)
    span = {g.group_id: (min(x.timestamp for x in g.alerts), max(x.timestamp for x in g.alerts)) for g in problem}
    mins = int(window.total_seconds() // 60)
    linked_paths: dict[tuple[str, str], bool] = {}  # D-10: one catalogue path check per resource pair

    def has_path(ra: str, rb: str) -> bool:
        k = (ra, rb)
        if k not in linked_paths:
            linked_paths[k] = cat.path(ra, rb, hops) is not None or cat.path(rb, ra, hops) is not None
        return linked_paths[k]

    # D-4: sweep in start order; a later-starting group can only pair while it starts within the window
    # after the earlier one ends. Each pair is built with the lower group_id first.
    by_start = sorted(problem, key=lambda g: (span[g.group_id][0], g.group_id))
    n = len(by_start)
    starts = [span[g.group_id][0] for g in by_start]
    sits = [sit_of[g.group_id] for g in by_start]
    pos_by_sit: dict[str, list[int]] = {}
    for i, sk in enumerate(sits):
        pos_by_sit.setdefault(sk, []).append(i)
    mapped = {g.resource_id: _mapped(reference, g.resource_id) for g in problem}  # D-10: once per resource
    iso = {t: t.isoformat() for sp in span.values() for t in sp}
    window_s = int(window.total_seconds())
    unmapped_text = f"Occurred within {mins} min; no documented dependency; not linked"
    texts: dict[str, str] = {}

    def row(ga: Any, gb: Any) -> dict[str, Any]:
        (a0, a1), (b0, b1) = span[ga.group_id], span[gb.group_id]
        off = sorted({r for r in (ga.resource_id, gb.resource_id) if not mapped[r]})
        r = {"group_ids": [ga.group_id, gb.group_id], "resource_ids": sorted({ga.resource_id, gb.resource_id}),
             "situation_keys": [sit_of[ga.group_id], sit_of[gb.group_id]],
             "first": iso[min(a0, b0)], "last": iso[max(a1, b1)],
             "window_s": window_s, "linked": False, "label": "OBSERVED", "method": RULE_BASED, "confidence": "LOW"}
        if off:
            r.update(catalogued=False, reason=f"unmapped: {', '.join(off)}", title=CO_OCCURRENCE_TITLE,
                     text=unmapped_text)
        else:
            if ga.resource_id == gb.resource_id or has_path(ga.resource_id, gb.resource_id):
                reason = f"dependency path within {hops} hops exists ({cat.ref}); not joined by L1-L3"
            else:
                reason = f"catalogued, no dependency path within {hops} hops ({cat.ref})"
            text = texts.get(reason)
            if text is None:
                text = texts[reason] = f"Occurred within {mins} min; {reason}; not linked"
            r.update(catalogued=True, reason=reason, title=CO_OCCURRENCE_TITLE_CATALOGUED, text=text)
        return r

    out: list[dict[str, Any]] = []
    total = 0
    i = 0
    while i < n:
        j = i  # one block: the groups that start at the same time (their rows share ``first``)
        while j < n and starts[j] == starts[i]:
            j += 1
        ends = []
        for x in range(i, j):
            end = bisect.bisect_right(starts, span[by_start[x].group_id][1] + window, x + 1)  # start - window <= x1
            same = pos_by_sit[sits[x]]
            total += (end - x - 1) - (bisect.bisect_left(same, end) - bisect.bisect_right(same, x))
            ends.append(end)
        need = None if limit is None else limit - len(out)
        if need is None or need > 0:
            pairs = ((min(by_start[x].group_id, by_start[y].group_id), max(by_start[x].group_id, by_start[y].group_id),
                      x, y) for x, end in zip(range(i, j), ends) for y in range(x + 1, end) if sits[y] != sits[x])
            take = sorted(pairs) if need is None else heapq.nsmallest(need, pairs)  # only the rows shown
            for ida, _, x, y in take:
                gx, gy = by_start[x], by_start[y]
                out.append(row(gx, gy) if gx.group_id == ida else row(gy, gx))
        i = j
    return out, total


def recurrence(report: Any, report_dict: dict[str, Any]) -> list[dict[str, Any]]:
    """PI-1 recurrence watch data only (intelligence._recurrence_watch), one entry per key."""
    keys = _episode_keys(report_dict)
    seen: dict[str, dict[str, Any]] = {}
    for a in report.assessments:
        for w in (a.forecast or {}).get("recurrence_watch", ()):
            k = f"{w['resource_id']}|{w['condition_key']}"
            seen.setdefault(k, {"key": k, "episodes": keys.get((w["resource_id"], w["condition_key"]), 0),
                                "alerts": w["count"], "status": w["status"],
                                "statement": dict(w["statement"]), "method": RULE_BASED})
    return [seen[k] for k in sorted(seen)]


def progressive_view(report: Any, reference: Any = None, *,
                     heartbeats: Iterable[Any] | None = None,
                     window: Mapping[str, Any] | None = None,
                     report_dict: dict[str, Any] | None = None,
                     co_occurrence_limit: int | None = CO_OCCURRENCE_LIMIT) -> dict[str, Any]:
    """``cmon.progressive/1`` for one country. ``report_dict``: ``report_to_dict(report)`` when the caller
    already has it (D-10, read only here); otherwise it is built. ``reference``: the country's ReferenceData (None: no
    reference data, as ``empty_reference``). ``heartbeats``: the heartbeats supplied with the alerts;
    when not given, ``knowledge.heartbeats`` is null and no heartbeat line is claimed either way.
    ``window``: the analysis window the report was built from (cmon.window); echoed as ``window``.
    Without it the view has no ``window`` key and is unchanged."""
    from cmon.intelligence import report_to_dict
    kv = knowledge_view(report, reference, heartbeats=heartbeats)
    d = report_dict if report_dict is not None else report_to_dict(report)
    kb = kv["knowledge"]
    groups = {g.group_id: g for g in report.groups}
    by_key = {a.situation.situation_key: a for a in report.assessments}
    co, co_total = co_occurrence_view(report, reference, co_occurrence_limit)
    co_idx = co_pair_index(co)
    view = {
        "schema": SCHEMA, "country": report.country, "as_of": d["as_of"],
        "knowledge": kb,
        "noise": noise(d, kb["basis"]),
        "overview": [{**_card(by_key[s["situation_key"]], groups, reference, kb),
                      "correlation_graph": correlation_graph(report, by_key[s["situation_key"]], groups, co,
                                                             reference, co_idx)}
                     for s in d["situations"]],
        "co_occurrence": co,
        "co_occurrence_total": co_total,  # D-13: exact; rows past the cap are counted, not listed
        "co_occurrence_truncated": co_total > len(co),
        "co_occurrence_note": (f"showing the first {len(co)} of {co_total} co-occurring pairs; supporting context "
                               f"only, not evidence" if co_total > len(co) else
                               f"showing all {co_total} co-occurring pairs; supporting context only, not evidence"),
        "recurrence": recurrence(report, d),
        "missing_knowledge_title": KNOWLEDGE_MISSING,
        "missing_knowledge": kv["missing_knowledge"],
    }
    if window is not None:
        view["window"] = dict(window)
    return view


def knowledge_view(report: Any, reference: Any = None, *, heartbeats: Iterable[Any] | None = None) -> dict[str, Any]:
    """The ``knowledge`` and ``missing_knowledge`` blocks of :func:`progressive_view` alone, with the same
    checks (D-10: the noise engine needs only these, not the overview and co-occurrence pairs)."""
    if reference is not None and reference.country != report.country:
        raise ValueError(f"reference for {reference.country} given with the {report.country} report")
    if reference is None and any(v.startswith("catalogue ") and not v.startswith("catalogue none")
                                 for v in report.reference_versions):
        raise ValueError(f"the {report.country} report used a catalogue; pass its reference data")
    # Only this country's heartbeats count (a caller may pass every country's, as the mobile bundle has).
    own = None if heartbeats is None else any(getattr(h, "country", report.country) == report.country
                                              for h in heartbeats)
    kb = knowledge(report, reference, own)
    return {"knowledge": kb, "missing_knowledge": _missing_knowledge(report, reference, kb)}


def kb_comparison(without: Any, with_kb: Any) -> dict[str, Any]:
    """S1-16 and S1-17: one country's report without and with the Knowledge Base, side by side, as
    counts (synthetic test result). ``group_differences`` lists every group ID found in only one of the
    two, with its lead alert; removing only the catalogue gives none."""
    if without.country != with_kb.country:
        raise ValueError("kb_comparison compares two reports of one country")

    def counts(r: Any) -> dict[str, int]:
        return {"situations": len(r.assessments),
                "linked_groups": sum(len(a.situation.group_ids) for a in r.assessments if a.situation.links),
                "ranked_candidates": sum(len(a.situation.candidates) for a in r.assessments),
                "affected_applications": len({x["application_id"] for a in r.assessments
                                              for x in a.affected_application_details}),
                "missing_information_items": sum(len(a.missing_information) for a in r.assessments)}

    a = {g.group_id: g for g in without.groups}
    b = {g.group_id: g for g in with_kb.groups}
    diff = [{"group_id": gid, "only_in": side, "lead_alert_id": src[gid].lead_alert.alert_id,
             "alert_ids": sorted(x.alert_id for x in src[gid].alerts)}
            for side, src, other in (("without", a, b), ("with", b, a)) for gid in sorted(set(src) - set(other))]
    ca, cb = counts(without), counts(with_kb)
    return {"country": without.country, "rows": [{"name": k, "without": ca[k], "with": cb[k]} for k in ca],
            "group_differences": diff, "method": RULE_BASED, "tag": "synthetic test result"}


def briefing_alerts(items: Iterable[Any]) -> list[Any]:
    """Every alert of a briefing, once: the input for analysing a raw-alert store."""
    seen: dict[str, Any] = {}
    for it in items:
        for al in it.group.alerts:
            seen.setdefault(al.alert_id, al)
    return list(seen.values())


def progressive_for_store(store: Any, country: str, reference: Any = None,
                          heartbeats: Iterable[Any] = ()) -> dict[str, Any] | None:
    """The view for one country of a web store. A report store uses its report; a raw-alert store
    (shift, demo, synthetic) is analysed with ``analyse()`` and no reference data; its groups, IDs, lead
    alerts and recommendations equal the briefing's (tests/test_progressive.py). None when the store
    holds nothing for ``country``."""
    from cmon.intelligence import analyse
    if store.report is not None:
        if store.report.country != country:
            return None
        return progressive_view(store.report, reference, heartbeats=heartbeats)
    mine = [a for a in briefing_alerts(store.briefing.items) if a.country == country]
    if not mine:
        return None
    return progressive_view(analyse(mine)[country], None)
