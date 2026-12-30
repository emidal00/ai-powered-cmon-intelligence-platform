"""Intelligence-first portal data (Sprint 1, contracts.md section 4).

``GET /portal`` serves ``portal.html`` with this module's boot payload. The portal shows
three views owned by other modules, read through the contract signatures:

* ``cmon.progressive.progressive_view(report, reference)`` (Omar, section 1);
* ``cmon.kb.kb_view(reference, load_proposals(FIX, CC), alert_resources=...)`` (Dev-2, section 2);
* ``cmon.intake.dry_run_request(body, country, nbytes)`` and ``intake_samples(country)`` (Dev-2, section 3).

A view whose module is not installed yet is reported as ``{"available": false, ...}`` and the
page says so; nothing is invented in its place.

What this module adds is presentation over existing objects only: the card order (S1-8), the
reconciliation line (S1-10), the contacts and full R9.11 evidence per situation (S1-5, S1-6),
operator label text (S1-7) and the with/without-Knowledge-Base counts (S1-17). It never
changes a group, situation, recommendation, tier or escalation. Standard library only; no
network; no model.
"""

from __future__ import annotations

import importlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from importlib import resources
from typing import Any, Callable, Mapping

from cmon.labels import OPERATOR_TEXT, Label

REC_ORDER = {"call_administrator": 0, "monitor": 1, "no_action": 2}
LABELS = {lbl.value: OPERATOR_TEXT[lbl].rstrip(":") for lbl in Label}  # S1-7: "Unknown", not "Unknown:"
INTAKE_MAX_BODY = 2 * 1024 * 1024  # the server refuses larger bodies before parsing (413); dry_run_request checks again
KB_FIXTURES = resources.files("cmon").joinpath("fixtures", "kb")  # optional <CC>/proposals.json (INFERRED, never used)
NOT_MERGED = "not available in this build: {module} is not installed yet"


def _provider(module: str, name: str) -> Callable[..., Any] | None:
    try:
        return getattr(importlib.import_module(module), name)
    except (ImportError, AttributeError):
        return None


def default_providers() -> dict[str, Callable[..., Any] | None]:
    """Contract functions, resolved when the data is built, so a merged module is picked up unchanged."""
    return {
        "progressive_view": _provider("cmon.progressive", "progressive_view"),
        "kb_comparison": _provider("cmon.progressive", "kb_comparison"),
        # WS1: Omar's detection engine (cmon.noise/1 findings, summary, capabilities) when merged.
        "noise_view": _provider("cmon.noise", "assess"),
        # WS2: Dev-2's Alert Gap engine over the bundled Defined Alerts (mobile datasets).
        "sample_alert_gaps": _provider("cmon.alert_gaps", "sample_alert_gaps"),
        "raw_alert_gaps": _provider("cmon.alert_gaps", "raw_alert_gaps"),
        "kb_view": _provider("cmon.kb", "kb_view"),
        "load_proposals": _provider("cmon.kb", "load_proposals"),
        "sample_enrichment": _provider("cmon.kb", "sample_enrichment"),
        "dry_run_request": _provider("cmon.intake", "dry_run_request"),
        "intake_samples": _provider("cmon.intake", "intake_samples"),
    }


def with_operator_labels(value: Any) -> Any:
    """Copy of a JSON value where every statement-like dict also carries ``operator_label`` (R3.18)."""
    if isinstance(value, list):
        return [with_operator_labels(v) for v in value]
    if isinstance(value, dict):
        out = {k: with_operator_labels(v) for k, v in value.items()}
        if isinstance(value.get("label"), str) and value["label"] in LABELS and "text" in value:
            out["operator_label"] = LABELS[value["label"]]
        return out
    return value


def storage_namespace(page: str, dataset: str, country: str | None, snapshot: str | None = None,
                      variant: str | None = None) -> str:
    """Browser storage prefix ``cmon:<page>:<dataset>:<country>:<snapshot>:<variant>`` (contracts section 4)."""
    return ":".join(["cmon", page, dataset or "-", country or "-", snapshot or "-", variant or "-"])


def _n(count: int, noun: str) -> str:
    """'1 alert', '2 alerts': no "(s)" on the portal (Lara S-4)."""
    return f"{count} {noun}{'' if count == 1 else 's'}"


def reconciliation(totals: Mapping[str, int]) -> dict[str, Any]:
    """S1-10: problem alerts -> groups -> situations, and the two identities it must satisfy."""
    t = dict(totals)
    groups, problem, recovery = t.get("groups", 0), t.get("problem_groups", 0), t.get("recovery_groups", 0)
    call, mon, none = (t.get("groups_call_administrator", 0), t.get("groups_monitor", 0),
                       t.get("groups_no_action", 0))
    return {
        "problem_alerts": t.get("problem_alerts", 0), "groups": groups, "problem_groups": problem,
        "recovery_groups": recovery, "situations": t.get("situations", 0),
        "call": call, "monitor": mon, "no_action": none,
        "groups_add_up": groups == problem + recovery, "recommendations_add_up": call + mon + none == problem,
        "text": f"{_n(t.get('problem_alerts', 0), 'problem alert')} \u2192 {_n(groups, 'group')} ({problem} problem + "
                f"{recovery} recovery) \u2192 {_n(t.get('situations', 0), 'situation')}",
        # Omar's EX-2 legend wording (index.html header): problem groups by recommendation, recovery apart.
        "legend": f"{_n(problem, 'problem group')}: {call} call administrator, {mon} monitor, {none} no action "
                  f"\u00b7 {_n(recovery, 'recovery group')} (no recommendation)",
        "tag": t.get("tag", "synthetic test result"),
    }


def _report_counts(d: Mapping[str, Any]) -> dict[str, int]:
    """S1-17 counts from one ``report_to_dict``: situations, linked groups, ranked candidates,
    affected applications, missing-information items."""
    sits = d["situations"]
    return {
        "situations": len(sits),
        "linked_groups": sum(len(s["group_ids"]) for s in sits if s["links"]),
        "ranked_candidates": sum(len(s["candidates"]) for s in sits),
        "affected_applications": len({a["application_id"] for s in sits
                                      for a in s["snapshot"]["affected_application_details"]}),
        "missing_information_items": sum(len(h["statements"]) for s in sits for h in s["headings"]
                                         if h["title"] == "Missing information"),
    }


def _heading(view_sit: Mapping[str, Any], title: str) -> list[dict]:
    return next((h["statements"] for h in view_sit["headings"] if h["title"].startswith(title)), [])


def _answers(s: Mapping[str, Any], v: Mapping[str, Any]) -> dict[str, Any]:
    """The six card answers read from the existing report (R9.11), for use until
    ``progressive_view`` is installed; the page prefers that view's ``overview`` entry."""
    lead = next((c for c in s["candidates"] if c["role"] == "leading"), None)
    rc = _heading(v, "Probable root cause")
    affected = [{"kind": "application", "id": a["application_id"], "name": a["name"],
                 "criticality": a["criticality"], "customer_facing": a["customer_facing"]}
                for a in s["snapshot"]["affected_application_details"]]
    unmapped = [st for st in _heading(v, "Affected applications") if st.get("code") == "MAP" and st["label"] == "UNKNOWN"]
    impact = with_operator_labels(s["customer_impact"])
    return {
        "what_happened": next(iter(_heading(v, "What happened")), None),
        "affected": affected, "unmapped": unmapped,
        "root_cause": {"resource_id": lead["resource_id"] if lead else None, "score": lead["score"] if lead else None,
                       "statement": rc[0] if rc else None, "method": "RULE-BASED"},
        "customer_impact": {"state": "OBSERVED" if impact["label"] == "OBSERVED" else "UNKNOWN", "statement": impact},
        "monitoring_gaps": [st for st in _heading(v, "Missing information") if st.get("code") in ("M2", "M3")],
        "missing_knowledge": [st for st in _heading(v, "Missing information") if st.get("code") not in ("M2", "M3")],
    }


def _hm(dt: datetime) -> str:
    return dt.strftime("%H:%M")


def _headline(groups: list) -> dict[str, Any]:
    """A plain-language "what happened" line from the situation's groups (DERIVED, rule-based): how many
    problem alerts on which components and layers, when, where it started, and how many recovered.
    Used on the card until the progressive view's ``what_happened`` is plain language (it is the
    report's group-count line today); the report's own line stays in Evidence."""
    problem = [g for g in groups if not g.is_recovery]
    if not problem:
        rec = [g for g in groups if g.is_recovery]
        text = (f"Only recovery messages: {_n(sum(len(g.alerts) for g in rec), 'recovery alert')} on "
                f"{', '.join(sorted({g.resource_id for g in rec}))}, with no matching problem in this input.")
        return {"label": "OBSERVED", "text": text, "refs": [], "code": "HEADLINE", "method": "RULE-BASED",
                "operator_label": LABELS["OBSERVED"]}
    alerts = sorted((a for g in problem for a in g.problem_alerts), key=lambda a: (a.timestamp, a.alert_id))
    resources = sorted({g.resource_id for g in problem})
    layers = sorted({g.category.value for g in problem})
    first = alerts[0]
    span = _hm(first.timestamp) if alerts[-1].timestamp == first.timestamp else \
        f"{_hm(first.timestamp)}\u2013{_hm(alerts[-1].timestamp)}"
    where = (f"on {resources[0]}" if len(resources) == 1
             else f"on {len(resources)} components across {_n(len(layers), 'layer')} ({', '.join(layers)})")
    text = f"{_n(len(alerts), 'problem alert')} {where}, {span} UTC."
    if len(resources) > 1:
        text += f" It started on {first.resource_id}: \u201c{first.title}\u201d."
    else:
        text += f" \u201c{first.title}\u201d."
    recovered = sum(1 for g in groups if g.is_recovery)
    if recovered:
        text += f" {_n(recovered, 'recovery message')} since."
    return {"label": "DERIVED", "text": text, "refs": [], "code": "HEADLINE", "method": "RULE-BASED",
            "operator_label": LABELS["DERIVED"]}


@dataclass
class PortalData:
    """One country's portal inputs: the analysed report, its reference data and the raw inputs
    (the raw inputs are needed only for the no-Knowledge-Base comparison run)."""

    report: Any  # cmon.intelligence.CountryReport
    reference: Any  # cmon.reference.ReferenceData
    dataset: str
    country: str
    alerts: tuple = ()
    heartbeats: tuple = ()
    as_of: datetime | None = None
    coverage_start: datetime | None = None
    snapshot: str | None = None
    variant: str | None = None
    providers: dict[str, Callable[..., Any] | None] = field(default_factory=default_providers)

    @classmethod
    def from_mobile(cls, snapshot: str, variant: str, country: str, report: Any | None = None,
                    **kw: Any) -> "PortalData":
        from cmon.intelligence import analyse
        from cmon.mobile_scenario import load_bundle
        from cmon.reference import empty_reference
        b = load_bundle(snapshot, variant)
        if report is None:
            report = analyse(b.alerts, b.heartbeats, b.reference, b.as_of, coverage_start=b.coverage_start)[country]
        mine = tuple(a for a in b.alerts if a.country == country)
        ref = b.reference.get(country) or empty_reference(country)
        return cls(report, ref, "mobile", country, mine, tuple(b.heartbeats), b.as_of.get(country),
                   (b.coverage_start or {}).get(country), snapshot, variant, **kw)

    @classmethod
    def from_alerts(cls, alerts: list, dataset: str, country: str, **kw: Any) -> "PortalData":
        """Raw alerts, as of the last alert. With an active Knowledge Base for the country (SD-14), analysed with
        the KB-first reference (``cmon.kb.consolidate.kb_reference``); with none, with the empty reference."""
        from cmon.intelligence import analyse
        from cmon.kb.consolidate import kb_reference
        from cmon.reference import empty_reference
        mine = tuple(a for a in alerts if a.country == country)
        if not mine:
            raise ValueError(f"no {dataset} alerts for country {country}")
        as_of = max(a.timestamp for a in mine)
        ref = kb_reference(country)
        if ref is not None:
            report = analyse(mine, (), {country: ref}, {country: as_of})[country]
            return cls(report, ref, dataset, country, mine, (), as_of, None, **kw)
        report = analyse(mine, (), None, {country: as_of})[country]
        return cls(report, empty_reference(country), dataset, country, mine, (), as_of, None, **kw)

    def _unavailable(self, schema: str, module: str) -> dict[str, Any]:
        return {"schema": schema, "available": False, "country": self.country,
                "reason": NOT_MERGED.format(module=module)}

    def progressive(self) -> dict[str, Any]:
        fn = self.providers.get("progressive_view")
        if fn is None:
            return self._unavailable("cmon.progressive/1", "cmon.progressive")
        view = fn(self.report, self.reference, heartbeats=self.heartbeats)
        return {**with_operator_labels(view), "available": True}

    def kb(self) -> dict[str, Any]:
        fn, props = self.providers.get("kb_view"), self.providers.get("load_proposals")
        if fn is None:
            return self._unavailable("cmon.kb/1", "cmon.kb")
        proposals = props(KB_FIXTURES, self.country) if props is not None else None
        kw: dict[str, Any] = {"alert_resources": sorted({a.resource_id for a in self.alerts})}
        # Dev-2's enrichment (assets, locations, defined alerts) at its default phase. lifecycle_preview is
        # never passed: the EOL preview is not approved by the Owner.
        enrich = self.providers.get("sample_enrichment")
        if enrich is not None and self.as_of is not None:
            extra = enrich(self.country, self.as_of)
            if extra is not None:
                kw["enrichment"] = extra
        return {**fn(self.reference, proposals, **kw), "available": True}

    def samples(self) -> dict[str, Any]:
        fn = self.providers.get("intake_samples")
        if fn is None:
            return {**self._unavailable("cmon.intake-samples/1", "cmon.intake"), "samples": []}
        out = fn(self.country)
        return {**out, "samples": [self._own_rows(smp) for smp in out.get("samples", [])], "available": True}

    def _own_rows(self, smp: Mapping[str, Any]) -> dict[str, Any]:
        """Country scope (R10.3): rows whose mapped country column names another country are withheld
        from this country's page; the count is stated so nothing is silently lost."""
        cols = [f.get("source_field", "").split("!")[-1] for f in (smp.get("mapping") or {}).get("fields", ())
                if f.get("cmon_field") == "country" and f.get("source_field")]
        if not cols:
            return dict(smp)
        keep = [r for r in smp.get("rows", ()) if all(str(r.get(c) or self.country).strip().upper() == self.country
                                                      for c in cols)]
        return {**smp, "rows": keep, "withheld_other_country_rows": len(smp.get("rows", ())) - len(keep)}

    def dry_run(self, body: Any, nbytes: int = 0) -> tuple[int, dict[str, Any]]:
        """POST /api/intake/dry-run: Dev-2's ``dry_run_request`` (200 report, 400 mapping error or another
        country's mapping, 413 over 2 MB or 10,000 rows). Nothing is stored."""
        fn = self.providers.get("dry_run_request")
        if fn is None:
            return 501, {"error": NOT_MERGED.format(module="cmon.intake")}
        return fn(body, self.country, nbytes)

    def cards(self) -> list[dict[str, Any]]:
        """Per situation, in S1-8 order (CALL, MONITOR, NO ACTION; then first alert time, then
        situation ID): recommendation, CRITICAL flag, contacts (S1-5) and the full R9.11 report
        for the Evidence drill-down (S1-6)."""
        from cmon.intelligence import report_to_dict, situations_view
        d = report_to_dict(self.report)
        view = {s["situation_key"]: s for s in situations_view(self.report)["situations"]}
        alerts = {a.alert_id: a for g in self.report.groups for a in g.alerts}
        problem = {g.group_id for g in self.report.groups if not getattr(g, "is_recovery", False)}
        groups = {g.group_id: g for g in self.report.groups}
        out = []
        for s in d["situations"]:
            ids = [i for i in s["snapshot"]["alert_ids"] if i in alerts]
            first = min((alerts[i].timestamp for i in ids), default=None)
            sgroups = [groups[g] for g in s["group_ids"] if g in groups]
            n_problem = sum(len(g.problem_alerts) for g in sgroups)
            out.append({
                "situation_key": s["situation_key"], "situation_id": s["situation_id"],
                "recommendation": s["recommendation"],
                "first_alert": first.isoformat() if first else None,
                "critical": any(alerts[i].severity.name == "CRITICAL" for i in ids),
                "alerts": len(ids), "groups": len(s["group_ids"]),
                "counts_text": f"{n_problem} problem + {len(ids) - n_problem} recovery alerts, "
                               f"{_n(len(s['group_ids']), 'group')}" if len(ids) > n_problem
                else f"{_n(n_problem, 'problem alert')}, {_n(len(s['group_ids']), 'group')}",
                "headline": _headline(sgroups),
                # Presentation inputs for the components (timeline, layer lanes); copies, nothing recomputed.
                "times": {"problem": sorted(a.timestamp.isoformat() for g in sgroups for a in g.problem_alerts),
                          "recovery": sorted(a.timestamp.isoformat() for g in sgroups if g.is_recovery
                                             for a in g.alerts)},
                "graph": view[s["situation_key"]].get("dependency_graph"),
                "contacts": [{k: c.get(k) for k in ("resource_id", "role", "owner_team", "oncall_ref", "label")}
                             for c in s["contacts"]],
                "evidence": view[s["situation_key"]]["headings"],
                "review_tier_text": view[s["situation_key"]]["review_tier_text"],
                "answers": _answers(s, view[s["situation_key"]]),
                # S1-33: the existing screen for this situation. A report-backed app shows Situations;
                # a raw-alert app (no report in its store) shows the alert group screen.
                "workflow_hash": ("situations/" + s["situation_key"]) if self.dataset == "mobile"
                else "group-" + next((g for g in s["group_ids"] if g in problem), s["group_ids"][0]),
            })
        out.sort(key=lambda c: (REC_ORDER.get(c["recommendation"], 9), c["first_alert"] or "", c["situation_id"]))
        return out

    def comparison(self) -> dict[str, Any]:
        """S1-17: the same alerts with this Knowledge Base and with none, as counts (Omar's ``kb_comparison``)."""
        from cmon.intelligence import analyse
        fn = self.providers.get("kb_comparison")
        if fn is None:
            return {"available": False, "reason": NOT_MERGED.format(module="cmon.progressive")}
        has_kb = getattr(self.reference, "catalogue", None) is not None
        if not has_kb or not self.alerts or self.as_of is None:
            return {**fn(self.report, self.report), "available": False,
                    "reason": "No Knowledge Base is loaded for this dataset, so only the without-KB column applies."}
        cov = {self.country: self.coverage_start} if self.coverage_start else None
        bare = analyse(self.alerts, self.heartbeats, None, {self.country: self.as_of}, coverage_start=cov)
        return {**fn(bare[self.country], self.report), "available": True}

    def boot(self, mode: str = "server", app_href: str = "/") -> dict[str, Any]:
        """Boot payload of portal.html. A preview (``mode="preview"``) also embeds the sample dry runs."""
        samples = self.samples()
        if mode == "preview" and samples.get("available"):
            embedded = []
            for smp in samples["samples"]:
                status, rep = self.dry_run({"mapping": smp["mapping"], "rows": smp["rows"],
                                            "source_name": " + ".join(x["file"] for x in smp.get("sources", []))})
                embedded.append({**smp, "report": rep if status == 200 else None,
                                 "error": None if status == 200 else rep.get("error")})
            samples = {**samples, "samples": embedded}
        return {
            "mode": mode, "page": "portal", "dataset": self.dataset, "country": self.country,
            "snapshot": self.snapshot, "variant": self.variant, "as_of": self.report.as_of.isoformat(),
            "environment": self.report.environment, "reference_versions": list(self.report.reference_versions),
            "storage_ns": storage_namespace("portal", self.dataset, self.country, self.snapshot, self.variant),
            "app_href": app_href, "labels": LABELS,
            "reconciliation": {**reconciliation(self.report.totals), "alerts": self.report.totals.get("alerts", 0),
                               "episodes": len(self.report.episodes)},
            "cards": self.cards(), "comparison": self.comparison(),
            "progressive": self.progressive(), "kb": self.kb(), "samples": samples,
            "previous": self.previous(), "data_mode": self.mode(),
            "noise": self.noise_presets() if mode == "preview" else None,
            "gaps": self.gaps_presets() if mode == "preview" else None,
            "gaps_available": self.providers.get("sample_alert_gaps" if self.dataset == "mobile" else
                                                 "raw_alert_gaps") is not None,
        }

    # ---------- WS1 noise module (contracts 7, ws1-noise-spec) ----------
    def mode(self) -> str:
        from cmon.window import UPLOADED, scenario_mode
        try:
            return scenario_mode(self.dataset, self.variant)
        except KeyError:
            return UPLOADED

    def noise(self, query: Mapping[str, str] | None = None, ledger: Any = None) -> dict[str, Any]:
        """GET /api/noise: cmon.noise/1 over the analysis window. No window parameter applies the mode
        default (operational 2h, uploaded the whole dataset; ``window=full`` asks for the whole dataset)
        and says so with ``defaulted``. Findings, summary and capabilities come from Omar's engine when it
        is merged; breakdowns (cmon.breakdown) and the savings estimate (cmon.savings) are added here.
        Raises ValueError (WindowError) for a bad window or assumption: the route answers 400."""
        from cmon.breakdown import aggregate
        from cmon.intelligence import analyse
        from cmon.savings import estimate, excluded_duplicates
        from cmon.window import apply, default_query, wants_window
        q = dict(query or {})
        assume = {k: q.pop(k) for k in ("minutes_per_alert_review", "cost_per_hour", "currency") if k in q}
        defaulted = not wants_window(q)
        if defaulted:
            q = default_query(self.mode())
        if q.get("window") == "full":
            q = {}
        win_q = {k: q[k] for k in ("window", "from", "to", "as_of") if k in q}
        alerts, beats, echo = apply(self.alerts, self.heartbeats, win_q or None, self.as_of)
        if echo is not None:
            echo["defaulted"] = defaulted
        end = datetime.fromisoformat(echo["to"].replace("Z", "+00:00")) if echo else self.as_of
        has_kb = getattr(self.reference, "catalogue", None) is not None
        kb = self.kb() if has_kb else None
        report = None
        if alerts:
            cc = self.country
            cov = None
            if echo:
                start = datetime.fromisoformat(echo["from"].replace("Z", "+00:00"))
                cov = {cc: max(self.coverage_start, start) if self.coverage_start else start}
            elif self.coverage_start:
                cov = {cc: self.coverage_start}
            report = analyse(alerts, beats, {cc: self.reference} if has_kb else None, {cc: end}, coverage_start=cov)[cc]
        engine = self.providers.get("noise_view")
        base: dict[str, Any] = {}
        if engine is not None and report is not None:
            kw = {"ledger": ledger} if ledger is not None else {}
            base = dict(engine(report, self.reference if has_kb else None, heartbeats=beats, window=echo, **kw))
        prog = self.providers.get("progressive_view")
        pv = prog(report, self.reference if has_kb else None, heartbeats=beats) if (prog and report is not None) else {}
        findings = list(base.get("findings", []))
        groups = list(report.groups) if report is not None else []
        basis = (pv.get("knowledge") or {}).get("basis", "FULL" if has_kb else "NONE")
        # Adam: both halves from one aggregate over the same groups, with the KB and with kb=None.
        b_with = aggregate(findings, groups, kb) if (has_kb and basis != "NONE") else None
        b_without = aggregate(findings, groups, None)
        totals = b_without["totals"]
        caps = list(base.get("capabilities") or self._noise_capabilities(engine is not None, has_kb, echo))
        have = {str(c.get("analysis") or c.get("name")).lower() for c in caps}
        for c in self._noise_capabilities(engine is not None, has_kb, echo):
            if c["analysis"].startswith(("BREAKDOWN_COUNTRY", "SAVINGS")) and c["analysis"].lower() not in have:
                caps.append({"analysis": c["analysis"].replace("_", " ").lower(), "status": c["status"], "reason": c["reason"]})
        caps.sort(key=lambda c: str(c.get("analysis") or c.get("name")))
        appmap = {c["resource_id"]: c.get("application_ids") or [] for c in (kb or {}).get("components", ())}
        drill = [{"group_id": g.group_id, "kind": g.kind, "resource_id": g.resource_id, "category": g.category.value,
                  "source": g.lead_alert.source, "severity": g.lead_alert.severity.name, "title": g.lead_alert.title,
                  "alerts": len(g.alerts), "first": min(a.timestamp for a in g.alerts).isoformat(),
                  "last": max(a.timestamp for a in g.alerts).isoformat(),
                  "applications": appmap.get(g.resource_id) or ["UNMAPPED"],
                  "alert_ids": sorted(a.alert_id for a in g.alerts)}
                 for g in sorted(groups, key=lambda g: (min(a.timestamp for a in g.alerts), g.group_id))]
        return {
            "schema": "cmon.noise/1", "country": self.country, "mode": self.mode(), "window": echo,
            "window_defaulted": defaulted,
            "knowledge_basis": basis,
            "summary": base.get("summary") or {**(pv.get("noise") or {}), "alerts": len(alerts),
                                               "findings_by_type": {}, "source": "progressive_view noise counts"},
            "breakdowns": {"with_kb": b_with, "without_kb": b_without},
            "savings": estimate({"problem_alerts": totals["problem_alerts"], "problem_groups": totals["problem_groups"],
                                 **excluded_duplicates(findings, {g.group_id: len(g.problem_alerts) for g in groups if not g.is_recovery})},
                                assume),
            "findings": findings, "engine": "merged" if engine is not None else NOT_MERGED.format(module="cmon.noise (Omar)"),
            "capabilities": caps, "missing_knowledge": base.get("missing_knowledge", pv.get("missing_knowledge", [])),
            "groups": drill, "empty": not alerts, "message": "No alerts in window" if not alerts else "",
        }

    @staticmethod
    def _noise_capabilities(engine: bool, has_kb: bool, echo: Mapping[str, Any] | None) -> list[dict[str, str]]:
        """Shown until Omar's engine supplies its own list (contracts 7.2, sorted by analysis)."""
        why = "" if engine else "detection engine not in this build yet (Omar, cmon.noise)"
        caps = [{"analysis": t, "status": "available" if engine else "unavailable", "reason": why}
                for t in ("DUPLICATE", "REPETITIVE", "STORM", "FLAPPING", "SELF_RECOVERED", "FALSE_POSITIVE_CANDIDATE")]
        caps += [{"analysis": "BREAKDOWN_APPLICATION", "status": "available" if has_kb else "unavailable",
                  "reason": "" if has_kb else "needs catalogue (Knowledge Base)"},
                 {"analysis": "BREAKDOWN_COUNTRY_COMPONENT_SOURCE_SEVERITY", "status": "available", "reason": ""},
                 {"analysis": "SAVINGS_ESTIMATE", "status": "limited",
                  "reason": "placeholder minutes per alert review; replace with the D10 baseline"}]
        return sorted(caps, key=lambda c: c["analysis"])

    def gaps(self, query: Mapping[str, str] | None = None) -> dict[str, Any]:
        """cmon.alert-gaps/1 from Dev-2's engine (the same call as /api/alert-gaps); unavailable, with the
        reason, for a dataset that has no Defined Alerts sample. ``window=full`` asks for the whole dataset."""
        fn = self.providers.get("sample_alert_gaps")
        if fn is None:
            return self._unavailable("cmon.alert-gaps/1", "cmon.alert_gaps")
        # window=full is passed through: the engine reads it as the whole dataset (Nour D-3), like noise()
        q = {k: v for k, v in (query or {}).items() if k in ("window", "from", "to", "as_of")}
        if self.dataset != "mobile":  # a raw upload (Dev-2 S3-1): runs on whatever Intake supplies, else unavailable
            raw = self.providers.get("raw_alert_gaps")
            if raw is None:
                return self._unavailable("cmon.alert-gaps/1", "cmon.alert_gaps")
            ref = self.reference if getattr(self.reference, "catalogue", None) is not None else None
            return raw(self.country, self._gap_history(), (), self.as_of, q, reference=ref, mode=self.mode())
        return {**fn(self.country, q, snapshot=self.snapshot, variant=self.variant), "available": True}

    def _gap_history(self) -> Any:
        """O5-gaps: the time-sorted history the gaps engine reads by window, built once per alert list."""
        from cmon.alert_gaps import GapHistory
        key = (id(self.alerts), len(self.alerts), id(self.heartbeats), len(self.heartbeats))
        hit = self.__dict__.get("_gaps_hist")
        if hit is None or hit[0] != key:
            hit = self.__dict__["_gaps_hist"] = (key, GapHistory(self.country, self.alerts, self.heartbeats))
        return hit[1]

    def gaps_presets(self) -> dict[str, Any]:
        out = {"default": self.gaps({})}
        if out["default"].get("available"):
            for w in ("full", "15m", "30m", "1h", "2h", "24h"):
                out[w] = self.gaps({"window": w})
        return out

    def noise_presets(self) -> dict[str, Any]:
        """Preview only: the noise payload for every preset, so the static file's selector works offline."""
        out = {"default": self.noise({})}
        for w in ("full", "15m", "30m", "1h", "2h", "24h"):
            out[w] = self.noise({"window": w})
        return out

    def previous(self) -> dict[str, Any] | None:
        """The earlier snapshot of the same scenario (mobile T2 -> T1), for "what changed": KPI counts and,
        per situation, recommendation, leading candidate, impact state and alert count. None otherwise."""
        if self.dataset != "mobile" or self.snapshot != "T2":
            return None
        try:
            old = PortalData.from_mobile("T1", self.variant, self.country, providers=self.providers)
        except Exception:  # no such variant at T1
            return None
        prog = old.progressive()
        n = prog.get("noise") or {}
        r = reconciliation(old.report.totals)
        kpis = {"alerts": n.get("alerts", old.report.totals.get("alerts", 0)),
                "problem": n.get("problem_alerts", r.get("problem_alerts")),
                "situations": n.get("situations", r.get("situations"))}
        sits = {}
        for c in old.cards():
            o = next((x for x in prog.get("overview", []) if x["situation_key"] == c["situation_key"]), {})
            sits[c["situation_key"]] = {"recommendation": c["recommendation"], "alerts": c["alerts"],
                                        "leading": (o.get("root_cause") or {}).get("resource_id"),
                                        "impact": (o.get("customer_impact") or {}).get("state")}
        return {"snapshot": "T1", "as_of": old.report.as_of.isoformat(), "kpis": kpis, "situations": sits}


def render_portal(boot: Mapping[str, Any]) -> str:
    html = resources.files("cmon.web").joinpath("portal.html").read_text(encoding="utf-8")
    payload = json.dumps(boot, separators=(",", ":"), sort_keys=True).replace("</", "<\\/")
    comp = resources.files("cmon.web").joinpath("components.js").read_text(encoding="utf-8").replace("</", "<\\/")
    html = html.replace("<!--CMON_COMPONENTS-->", f'<script id="cmon-components">{comp}</script>', 1)
    return html.replace("<!--CMON_BOOT-->", f'<script id="cmon-boot" type="application/json">{payload}</script>', 1)


def export_portal(data: PortalData, app_href: str = "") -> str:
    """Self-contained portal preview for one country: payloads embedded, nothing fetched.
    ``app_href`` is the file name of the matching app preview, for the links to the workflow screens."""
    if not data.country:
        raise ValueError("the portal export needs --country (exports are country-scoped, R10.3)")
    return render_portal(data.boot(mode="preview", app_href=app_href))
