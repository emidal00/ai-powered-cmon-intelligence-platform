"""SD-7 group acknowledgement: review-profile resolution and equivalence classes (sprint-plan 9.7.1).

Pure logic, no I/O, no network. One mechanism for every tier: one acknowledgement action covers one
**eligible** equivalence class of one group. Omar's store, ledger and UI use this module through
``cmon.review``; this module never decides workflow state.

- :func:`resolve_profile`: the application's own profile, otherwise the global profile; if a component
  serves several applications, the strictest setting of each field applies.
- :func:`equivalence_classes`: signature parts 1-10, eligibility (with operator reasons), chunks by size
  and span, and a per-member difference list against the representative.
- :func:`classes_to_dict`: canonical-JSON-safe form for the report, the snapshot and the export.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Any, Iterable, Sequence

from cmon.models import Alert, Severity
from cmon.reference import ImpactField, ReviewProfile, ReviewProfiles, impact_value_exceeds, parse_impact_value

__all__ = [
    "FollowUpThresholds", "ResolvedProfile", "MemberDifference", "EvidenceClass", "resolve_profile",
    "equivalence_classes", "classes_to_dict", "review_action_count", "SIGNATURE_PARTS", "OPERATOR_SENTENCE",
    "profile_for_group", "impact_fields_for_group", "classes_for_group",
]

# The sentence shown to operators (9.7.1).
OPERATOR_SENTENCE = ("The application's own profile applies, otherwise the global profile. If a component serves "
                     "several applications, the strictest setting of each field applies.")

SIGNATURE_PARTS = ("event_type", "source", "severity", "condition", "title", "customer_impact", "state",
                   "description", "location", "attributes")

_UNCLASSIFIED = "unclassified"


# --------------------------------------------------------------------------------------
# Resolution
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FollowUpThresholds:
    """Per-application materiality thresholds for SD-8 (9.7.2), resolved strictest-wins."""
    severity_step: int = 1
    recurrence_count: int = 5
    recurrence_window_minutes: int = 60
    impact_step_items: tuple[tuple[str, str], ...] = ()
    profiles: tuple[tuple[str, int], ...] = ()

    @property
    def impact_step(self) -> dict[str, str]:
        return dict(self.impact_step_items)

    def to_dict(self) -> dict:
        return {"severity_step": self.severity_step,
                "recurrence": {"count": self.recurrence_count, "window_minutes": self.recurrence_window_minutes},
                "impact_step": dict(self.impact_step_items),
                "profiles": [[pid, v] for pid, v in self.profiles]}


@dataclass(frozen=True)
class ResolvedProfile:
    enabled: bool
    max_severity: Severity
    never_class_conditions: frozenset[str]
    max_class_size: int
    max_class_span_minutes: int
    require_impact_evidence: bool
    signature_attributes: tuple[str, ...]
    follow_up: FollowUpThresholds
    profiles: tuple[tuple[str, int], ...]
    sources: tuple[tuple[str, str], ...]  # (field, "RP-... vN[, RP-... vN]") of the deciding profile(s)
    condition_sources: tuple[tuple[str, str], ...] = ()  # (condition_id, refs listing it)

    def source_of(self, field_name: str) -> str:
        return dict(self.sources).get(field_name, "")

    def condition_source(self, condition_id: str) -> str:
        return dict(self.condition_sources).get(condition_id, self.source_of("never_class_conditions"))


def _pick(profiles: Sequence[ReviewProfile], attr: str, strictest) -> tuple[Any, str]:
    """Strictest value of ``attr`` and the refs of the profiles that hold it."""
    values = [getattr(p, attr) for p in profiles]
    best = strictest(values)
    refs = sorted(p.ref for p in profiles if getattr(p, attr) == best)
    return best, refs[0]


def resolve_profile(profiles: ReviewProfiles, application_ids: Iterable[str]) -> ResolvedProfile:
    """Pure; order-independent. ``application_ids`` empty (unmapped component) gives the global profile."""
    apps = sorted(set(application_ids))
    chosen = sorted({profiles.for_application(a) for a in apps} or {profiles.global_profile},
                    key=lambda p: (p.profile_id, p.version))
    src: list[tuple[str, str]] = []

    def pick(attr: str, strictest):
        v, ref = _pick(chosen, attr, strictest)
        src.append((attr, ref))
        return v

    enabled = pick("enabled", lambda vs: all(vs))
    max_sev = pick("max_severity", min)
    size = pick("max_class_size", min)
    span = pick("max_class_span_minutes", min)
    req = pick("require_impact_evidence", lambda vs: any(vs))
    never = frozenset().union(*(p.never_class_conditions for p in chosen))
    src.append(("never_class_conditions", ", ".join(p.ref for p in chosen if p.never_class_conditions)))
    cond_src = tuple((cid, ", ".join(p.ref for p in chosen if cid in p.never_class_conditions)) for cid in sorted(never))
    attrs = tuple(sorted(set().union(*(p.signature_attributes for p in chosen))))
    step = pick("severity_step", min)
    rcount = pick("recurrence_count", min)
    rwin = pick("recurrence_window_minutes", max)
    impact: dict[str, Decimal] = {}
    raw: dict[str, str] = {}
    for p in chosen:
        for f, v in p.impact_step_items:
            if f not in impact or Decimal(v) < impact[f]:
                impact[f], raw[f] = Decimal(v), v
    refs = tuple((p.profile_id, p.version) for p in chosen)
    fu = FollowUpThresholds(step, rcount, rwin, tuple(sorted(raw.items())), refs)
    return ResolvedProfile(enabled, max_sev, never, size, span, req, attrs, fu, refs, tuple(src), cond_src)


# --------------------------------------------------------------------------------------
# Equivalence classes
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class MemberDifference:
    alert_id: str
    field: str  # "title", "description", "location", "attribute <name>"
    value: str | None
    representative_value: str | None

    @property
    def text(self) -> str:
        if self.field.startswith("attribute "):
            fmt = lambda v: "absent" if v is None else v
        else:
            fmt = lambda v: "absent" if v is None else repr(v)
        return f"{self.alert_id}: {self.field} {fmt(self.value)}, representative {fmt(self.representative_value)}"


@dataclass(frozen=True)
class EvidenceClass:
    group_id: str
    class_key: str  # canonical JSON of the signature; equal for every chunk of one signature
    chunk_index: int
    representative_alert_id: str
    member_alert_ids: tuple[str, ...]  # sorted by (timestamp, alert_id)
    eligible: bool
    ineligible_reasons: tuple[str, ...]
    member_differences: tuple[MemberDifference, ...]
    signature: tuple[tuple[str, Any], ...] = ()


def _norm(text: str | None) -> str:
    """Lower-cased, whitespace runs collapsed, digits kept."""
    return " ".join((text or "").lower().split())


def _impact_status(alert: Alert, f: ImpactField) -> str:
    raw = alert.attribute(f.field)
    if raw is None:
        return "absent"
    v = parse_impact_value(raw)
    if v is None:
        return "not numeric"
    return "above threshold" if impact_value_exceeds(v, f.threshold, f.comparison) else "at or below threshold"


def _signature(alert: Alert, cls: Any, impact: Sequence[ImpactField], attrs: Sequence[str]) -> tuple:
    event = getattr(getattr(cls, "event_type", None), "value", None) or _UNCLASSIFIED
    if cls is not None and cls.condition_id:
        condition = cls.condition_id
    else:
        tokens = sorted(getattr(cls, "pairing_tokens", ()) or ())
        condition = "tokens:" + " ".join(tokens)
    state = getattr(alert.state, "value", None) if alert.state is not None else None
    return (
        ("event_type", event),
        ("source", alert.source),
        ("severity", alert.severity.name),
        ("condition", condition),
        ("title", _norm(alert.title)),
        ("customer_impact", tuple((f.field, _impact_status(alert, f)) for f in sorted(impact, key=lambda f: f.field))),
        ("state", state),
        ("description", _norm(alert.description)),
        ("location", alert.location),
        ("attributes", tuple((n, alert.attribute(n)) for n in attrs)),
    )


def _key(sig: tuple) -> str:
    return json.dumps([[k, v] for k, v in sig], sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _reasons(sig: dict, members: Sequence[Alert], profile: ResolvedProfile, impact: Sequence[ImpactField],
             cls_of: dict[str, Any]) -> list[str]:
    out = []
    if sig["event_type"] == _UNCLASSIFIED:
        out.append("reviewed individually: UNCLASSIFIED alert (never equivalent)")
    if not profile.enabled:
        out.append(f"reviewed individually: acknowledgement disabled ({profile.source_of('enabled')})")
    sev = members[0].severity
    if sev > profile.max_severity:
        out.append(f"reviewed individually: severity {sev.name} above {profile.max_severity.name} "
                   f"({profile.source_of('max_severity')})")
    cid = getattr(cls_of.get(members[0].alert_id), "condition_id", None)
    if cid and cid in profile.never_class_conditions:
        out.append(f"reviewed individually: condition {cid} is always reviewed individually "
                   f"({profile.condition_source(cid)})")
    if profile.require_impact_evidence:
        cite = profile.source_of("require_impact_evidence")
        if not impact:
            out.append(f"reviewed individually: impact evidence required but no customer-impact field configured "
                       f"({cite})")
        else:
            bad = sorted({f"{f.field} {st}" for f in impact for a in members
                          if (st := _impact_status(a, f)) != "at or below threshold"})
            if bad:
                out.append(f"reviewed individually: impact evidence required: {', '.join(bad)} ({cite})")
    return out


def _differences(rep: Alert, members: Sequence[Alert]) -> tuple[MemberDifference, ...]:
    out = []
    rep_attrs = dict(rep.attributes)
    for a in members:
        if a.alert_id == rep.alert_id:
            continue
        for name in ("title", "description", "location"):
            v, rv = getattr(a, name), getattr(rep, name)
            if name == "description":
                v, rv = v or None, rv or None
            if v != rv:
                out.append(MemberDifference(a.alert_id, name, v, rv))
        attrs = dict(a.attributes)
        for n in sorted(set(attrs) | set(rep_attrs)):
            if attrs.get(n) != rep_attrs.get(n):
                out.append(MemberDifference(a.alert_id, f"attribute {n}", attrs.get(n), rep_attrs.get(n)))
    return tuple(out)


def equivalence_classes(group: Any, profile: ResolvedProfile,
                        impact_config: Iterable[ImpactField] = ()) -> tuple[EvidenceClass, ...]:
    """Classes of one group: pure, order-independent, sorted by the representative's (timestamp, alert_id).

    ``impact_config``: the configured customer-impact fields of the group's applications (signature part 6).
    Every alert is in exactly one class. An ineligible class becomes classes of one, each with its reasons.
    """
    impact = tuple(sorted(set(impact_config), key=lambda f: f.field))
    alerts = sorted(group.alerts, key=lambda a: (a.timestamp, a.alert_id))
    cls_of = {c.alert_id: c for c in getattr(group, "classifications", ()) or ()}
    by_key: dict[str, list[Alert]] = {}
    sigs: dict[str, tuple] = {}
    for a in alerts:
        sig = _signature(a, cls_of.get(a.alert_id), impact, profile.signature_attributes)
        k = _key(sig)
        by_key.setdefault(k, []).append(a)
        sigs[k] = sig
    span = timedelta(minutes=profile.max_class_span_minutes)
    out: list[EvidenceClass] = []
    for k, members in by_key.items():
        sig = sigs[k]
        reasons = _reasons(dict(sig), members, profile, impact, cls_of)
        if reasons:
            chunks = [[a] for a in members]
        else:
            chunks, cur = [], []
            for a in members:
                if cur and (len(cur) >= profile.max_class_size or a.timestamp > cur[0].timestamp + span):
                    chunks.append(cur)
                    cur = []
                cur.append(a)
            chunks.append(cur)
        for i, chunk in enumerate(chunks):
            rep = chunk[0]
            out.append(EvidenceClass(
                group_id=group.group_id, class_key=k, chunk_index=i, representative_alert_id=rep.alert_id,
                member_alert_ids=tuple(a.alert_id for a in chunk), eligible=not reasons,
                ineligible_reasons=tuple(reasons), member_differences=_differences(rep, chunk), signature=sig))
    first = {a.alert_id: (a.timestamp, a.alert_id) for a in alerts}
    out.sort(key=lambda c: first[c.representative_alert_id])
    return tuple(out)


def review_action_count(classes: Iterable[EvidenceClass]) -> int:
    """Acknowledgement actions needed: one per class (an ineligible alert is its own class)."""
    return sum(1 for _ in classes)


def classes_to_dict(classes: Iterable[EvidenceClass]) -> list[dict]:
    """Canonical-JSON-safe form, in class order."""
    return [{
        "group_id": c.group_id, "class_key": c.class_key, "chunk_index": c.chunk_index,
        "representative_alert_id": c.representative_alert_id, "member_alert_ids": list(c.member_alert_ids),
        "eligible": c.eligible, "ineligible_reasons": list(c.ineligible_reasons),
        "member_differences": [d.text for d in c.member_differences],
        "signature": [[k, [list(x) for x in v] if isinstance(v, tuple) else v] for k, v in c.signature],
    } for c in classes]


def profile_for_group(group: Any, reference: Any) -> ResolvedProfile:
    """The resolved profile for a group's component (its applications plus its dependants'; RP-GLOBAL if unmapped)."""
    return resolve_profile(reference.review_profiles, reference.profile_applications(group.resource_id))


def impact_fields_for_group(group: Any, reference: Any) -> tuple[ImpactField, ...]:
    """The configured customer-impact fields of the component's own applications (R9.9 scope)."""
    cat = reference.catalogue
    if cat is None:
        return ()
    fields = {f for a in cat.applications_of(group.resource_id) for f in a.customer_impact_evidence_fields}
    return tuple(sorted(fields, key=lambda f: (f.field, f.threshold, f.comparison)))


def classes_for_group(group: Any, reference: Any) -> tuple[EvidenceClass, ...]:
    """:func:`equivalence_classes` with the profile and impact fields taken from one country's reference data."""
    if group.country != reference.country:
        raise ValueError(f"group {group.group_id} is in {group.country}, reference data is for {reference.country}")
    return equivalence_classes(group, profile_for_group(group, reference), impact_fields_for_group(group, reference))
